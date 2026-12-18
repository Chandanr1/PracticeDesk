"""Real requests, transactions and extraction. Faults and synchronization live only here."""
import os
import subprocess
import sys
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier, Event
from unittest.mock import patch

from django.conf import settings
from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connections
from django.test import TransactionTestCase
from django.urls import reverse
from django.utils import timezone

from . import jobs
from .models import Assignment, Chunk, Client, Document, Firm, Job, Membership, Revision
from .test_scope import browser, route
from .uploads import directory, original, sweep


def pdf(text):
    # Minimal one-page PDF with selectable text and a real cross-reference table.
    lines = ") Tj 0 -28 Td (".join(text.splitlines())
    stream = f"BT /F1 14 Tf 40 150 Td ({lines}) Tj ET"
    objects = ["<< /Type /Catalog /Pages 2 0 R >>", "<< /Type /Pages /Count 1 /Kids [3 0 R] >>",
               "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 500 240] /Contents 4 0 R "
               "/Resources << /Font << /F1 5 0 R >> >> >>",
               f"<< /Length {len(stream)} >>\nstream\n{stream}\nendstream",
               "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    data = "%PDF-1.4\n"
    offsets = []
    for i, obj in enumerate(objects, 1):
        offsets.append(len(data))
        data += f"{i} 0 obj\n{obj}\nendobj\n"
    start = len(data)
    data += "xref\n0 6\n0000000000 65535 f \n"
    data += "".join(f"{offset:010} 00000 n \n" for offset in offsets)
    return (data+f"trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n{start}\n%%EOF\n").encode()


def session_for(client, role="accountant", assigned=True):
    user = User.objects.create_user(username=uuid.uuid4().hex)
    member = Membership.objects.create(firm=client.firm, user=user, role=role)
    if assigned:
        Assignment.objects.create(firm=client.firm, client=client, membership=member)
    return browser(user)


def post(session, client, *items):
    files = [SimpleUploadedFile(name, content) for name, content in items]
    return session.post(route(client, "upload"), {"files": files})


def parallel(*steps):
    gate = Barrier(len(steps))

    def run(step):
        try:
            gate.wait(timeout=10)
            return step()
        finally:
            connections.close_all()
    with ThreadPoolExecutor(len(steps)) as pool:
        return list(pool.map(run, steps))


class QueueTests(TransactionTestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.enterContext(self.settings(MEDIA_ROOT=Path(temp.name)))
        self.a = Client.objects.create(firm=Firm.objects.create(name="One"), name="A")
        self.b = Client.objects.create(firm=Firm.objects.create(name="Two"), name="B")
        self.sa, self.sb = session_for(self.a), session_for(self.b)
        self.item = ("entry.pdf", pdf("Existing green inventory"))

    def send(self, *items):
        return post(self.sa, self.a, *items).json()["files"]

    def endpoint(self, name, *args):
        return reverse(name, args=[self.a.firm_id, self.a.pk, *args])

    def search(self, text, other=False):
        session, client = (self.sb, self.b) if other else (self.sa, self.a)
        return session.post(route(client, "search"), {"q": text}).json()["hits"]

    def test_batch_rejection_damage_and_search(self):
        response = post(self.sa, self.a, ("a", b"junk"), ("broken.pdf", b"%PDF-1.4 corrupt"), self.item)
        self.assertEqual(response.status_code, 202)
        invalid, broken, accepted = response.json()["files"]
        self.assertEqual(invalid["error"], "unsupported_format")
        self.assertEqual(accepted["state"], "queued")
        self.assertFalse(Chunk.objects.exists())
        for _ in range(2):
            self.assertTrue(jobs.process_document())
        self.assertEqual(list(Job.objects.order_by("queued_at").values_list("state", "stage")),
                         [("failed", "extract"), ("ready", "index")])
        failed = Job.objects.get(pk=broken["job_id"])
        self.assertEqual(failed.error, "unreadable_document")
        self.assertEqual(self.sa.post(self.endpoint("retry", failed.pk)).status_code, 409)
        self.assertEqual(self.send(("again.pdf", b"%PDF-1.4 corrupt"))[0]["job_id"], broken["job_id"])
        hits = self.search("inventory")
        self.assertEqual(len(hits), 1)
        self.assertContains(self.sa.get(hits[0]["url"]), "Existing green inventory")
        self.assertEqual(self.search("inventory", True), [])
        self.assertEqual(hits[0]["anchor"]["document_id"], accepted["document_id"])
        self.assertEqual(self.sa.get(hits[0]["extraction"]).json()["extraction"]["document_id"],
                         accepted["document_id"])
        self.assertEqual((Document.objects.count(), Job.objects.count(), Chunk.objects.count()), (2, 2, 1))

    def test_reviewer_index_shows_counts_and_links_only_for_authorized_staff(self):
        # A document name is data, even when it resembles HTML.
        receipt = self.send(("A&B.pdf", self.item[1]))[0]
        listing = route(self.a)
        self.assertContains(self.sa.get(listing), "data-pending")
        jobs.process_document()
        job = Job.objects.get(pk=receipt["job_id"])
        result = job.active.result
        result["warnings"] = [{"anchor": result["pages"][0]["blocks"][0]["anchor"],
                               "code": "uncertain_text", "message": "Check the source."}]
        job.active.save(update_fields=["result"])
        document = self.endpoint("extraction", job.document_id, job.active_id)
        staff = self.sa.get(listing)
        self.assertContains(staff, 'data-warnings="1"')
        self.assertContains(staff, '1 warning')
        self.assertContains(staff, 'A&amp;B.pdf')
        self.assertContains(staff, document)
        self.assertNotContains(staff, 'Existing green inventory')
        restricted = session_for(self.a, role="client")
        private = restricted.get(listing)
        self.assertNotContains(private, 'A&amp;B.pdf')
        self.assertNotContains(private, str(job.document_id))
        self.assertNotContains(private, 'id="inspector"')
        self.assertNotContains(private, 'id="search"')
        self.assertEqual(restricted.get(document).status_code, 403)
        for stranger in [self.sb, session_for(self.a, assigned=False)]:
            denied = stranger.get(listing)
            self.assertContains(denied, "Access unavailable", status_code=404)
            self.assertNotIn(b"A&amp;B.pdf", denied.content)
            self.assertNotIn(str(job.document_id).encode(), denied.content)

    def test_concurrent_duplicates_quota_and_orphans(self):
        second = session_for(self.a)
        responses = parallel(lambda: self.send(self.item)[0],
                             lambda: post(second, self.a, ("renamed", self.item[1])).json()["files"][0])
        self.assertEqual(sum(r["created"] for r in responses), 1)
        self.assertEqual(responses[0]["document_id"], responses[1]["document_id"])
        self.assertEqual(len(list(directory(self.a.pk).glob("*.blob"))), 1)
        rows = self.send(*[(self.item[0], pdf(f"Changed content number {i}")) for i in range(48)])
        self.assertTrue(all(r["created"] for r in rows))
        answers = parallel(lambda: self.send(("50.pdf", pdf("Distinct receipt fifty")))[0],
                           lambda: post(second, self.a, ("51.pdf", pdf("Another different file"))).json()["files"][0])
        self.assertEqual(sum(a.get("error") == "pdf_quota" for a in answers), 1)
        self.assertEqual(self.send(("new.pdf", self.item[1]))[0]["job_id"], responses[0]["job_id"])
        self.assertEqual((Document.objects.count(), Job.objects.count()), (50, 50))
        self.assertTrue(post(self.sb, self.b, self.item).json()["files"][0]["created"])
        stale = directory(self.a.pk)/f"{uuid.uuid4()}.blob"
        stale.touch()
        kept = original(Document.objects.filter(client=self.a).first())
        for path in (stale, kept):
            os.utime(path, (1, 1))
        self.assertEqual(sweep(), 1)
        self.assertTrue(kept.exists())
        self.assertFalse(stale.exists())

    def test_worker_process_exits_after_committing_claim(self):
        self.send(self.item)
        name = connections["default"].settings_dict["NAME"]
        self.assertTrue(name.startswith("test_"))
        code = """
import os, sys
os.environ["DJANGO_SETTINGS_MODULE"] = "config.settings"
from django.conf import settings
settings.DATABASES["default"]["NAME"] = sys.argv[1]
import django
django.setup()
from desk.jobs import claim
work = claim()
os._exit(42 if work else 1)
"""
        crash = subprocess.run([sys.executable, "-c", code, name], cwd=settings.BASE_DIR, timeout=20)
        self.assertEqual(crash.returncode, 42)
        old = Job.objects.get()
        self.assertEqual(old.state, "processing")
        self.assertIsNone(jobs.claim())
        Job.objects.update(expires=timezone.now()-timedelta(seconds=1))
        self.assertIsNone(jobs.claim())
        self.assertEqual(Job.objects.get().error, "lease_expired")
        Job.objects.update(due=timezone.now())
        self.assertTrue(jobs.process_document())
        ready = Job.objects.get()
        self.assertEqual((ready.state, ready.attempt), ("ready", 2))
        self.assertNotEqual(old.token, ready.active_id)
        self.assertEqual(Chunk.objects.count(), 1)

    def test_crash_expiry_competing_claims_and_budget(self):
        self.send(self.item)
        results = parallel(jobs.claim, jobs.claim)
        self.assertEqual(results.count(None), 1)
        abandoned = next(r for r in results if r)
        Job.objects.update(expires=timezone.now()-timedelta(seconds=1))
        self.assertIsNone(jobs.claim())
        job = Job.objects.get()
        self.assertEqual(job.error, "lease_expired")
        self.assertGreaterEqual(job.due-job.finished_at, timedelta(seconds=10))
        Job.objects.update(due=timezone.now())
        work = jobs.claim()
        self.assertNotEqual(work.token, abandoned.token)
        with self.assertRaises(jobs.LostLease):
            jobs.renew(abandoned)
        with self.assertRaises(jobs.LostLease):
            jobs.publish(abandoned, {}, None)
        with patch("desk.jobs.PAGE_SECONDS", 0):
            jobs.process(work)
        job.refresh_from_db()
        self.assertEqual(job.error, "extract_timeout")
        self.assertEqual(job.due-job.finished_at, timedelta(seconds=60))
        self.assertEqual(self.sa.post(self.endpoint("retry", job.pk)).status_code, 202)
        with patch("desk.jobs.render", side_effect=OSError):
            jobs.process_document()
        job.refresh_from_db()
        self.assertEqual((job.state, job.attempt, job.due), ("failed", 3, None))
        self.assertEqual(self.sa.post(self.endpoint("retry", job.pk)).status_code, 409)
        self.assertIsNone(jobs.claim())
        self.assertFalse(Revision.objects.exists())

    def test_partial_write_concurrent_visibility_retry(self):
        self.send(self.item)
        post(self.sb, self.b, ("other.pdf", pdf("Different blue inventory")))
        for _ in range(2):
            jobs.process_document()
        new = self.send(("entry.pdf", pdf("Scarlet delivery order\nSecond distinct passage")))[0]
        entered, release = Event(), Event()
        write = jobs.write_batch

        def inject(work, batch):
            assert len(batch) == 2
            write(work, batch[:1])
            entered.set()
            release.wait(timeout=20)
            raise jobs.Failure("index_unavailable")

        def worker():
            try:
                jobs.process_document()
            finally:
                connections.close_all()

        status = self.endpoint("status", new["job_id"])
        with patch("desk.jobs.write_batch", inject), ThreadPoolExecutor(1) as pool:
            task = pool.submit(worker)
            try:
                self.assertTrue(entered.wait(timeout=18))
                self.assertEqual(self.sa.get(status).json()["stage"], "index")
                self.assertContains(self.sa.get(route(self.a)), "Indexing")
                self.assertEqual(Chunk.objects.count(), 3)
                self.assertEqual(self.search("scarlet"), [])
                self.assertEqual(self.search("inventory")[0]["passage"], "Existing green inventory")
                self.assertEqual(self.search("inventory", True)[0]["passage"], "Different blue inventory")
                self.assertEqual(self.search("scarlet", True), [])
            finally:
                release.set()
            task.result()
        data = self.sa.get(status).json()
        self.assertEqual((data["state"], data["stage"], data["error"]), ("failed", "index", "index_unavailable"))
        failed_listing = self.sa.get(route(self.a))
        self.assertContains(failed_listing, "Index unavailable")
        self.assertContains(failed_listing, "Retry now")
        self.assertContains(failed_listing, self.endpoint("retry", new["job_id"]))
        self.assertEqual(Chunk.objects.count(), 2)
        self.a.refresh_from_db()
        self.assertEqual(self.a.index_version, 1)
        self.assertEqual(self.sa.post(self.endpoint("retry", new["job_id"])).status_code, 202)
        self.assertNotContains(self.sa.get(route(self.a)), "Retry now")
        jobs.process_document()
        data = self.sa.get(status).json()
        self.assertEqual([e["state"] for e in data["history"]],
                         ["queued", "processing", "processing", "failed", "queued", "processing", "processing", "ready"])
        self.assertEqual(len(self.search("scarlet")), 1)
        self.assertEqual(len(self.search("distinct")), 1)
        self.assertEqual(self.search("scarlet", True), [])
        self.a.refresh_from_db()
        self.assertEqual(self.a.index_version, 2)
        self.assertEqual(Revision.objects.filter(document_id=new["document_id"]).count(), 1)
        self.assertEqual((Job.objects.count(), Document.objects.count(), Chunk.objects.count()), (3, 3, 4))

    def test_all_document_routes_reject_foreign_unassigned_restricted_and_revoked(self):
        rec = self.send(self.item)[0]
        jobs.process_document()
        job = Job.objects.get()
        ids = [job.document_id, job.active_id]
        status = self.endpoint("status", job.pk)
        retry = self.endpoint("retry", job.pk)
        search = self.endpoint("search")
        upload = self.endpoint("upload")
        routes = [("post", upload), ("get", status), ("post", retry), ("post", search),
                  ("get", self.endpoint("page", *ids, 1)), ("get", self.endpoint("extraction", *ids)),
                  ("get", self.endpoint("page_image", *ids, 1))]
        for method, url in routes[4:]:
            response = self.sa.get(url)
            self.assertEqual(response.status_code, 200)
            self.assertIn("no-store", response["Cache-Control"])
            response.close()
            self.assertEqual(self.sa.get(url.replace(str(job.active_id), str(uuid.uuid4()))).status_code, 404)
        def deny(session, expected):
            for method, url in routes:
                with self.subTest(url=url, expected=expected):
                    response = getattr(session, method)(url, {"q": "inventory"})
                    self.assertEqual(response.status_code, expected)
                    self.assertNotIn(rec["document_id"].encode(), response.content)
                    self.assertNotIn(b"inventory", response.content)
        deny(self.sb, 404)
        deny(session_for(self.a, assigned=False), 404)
        restricted = session_for(self.a, role="client")
        self.assertEqual(post(restricted, self.a, self.item).json()["files"], [{"position": 1, "duplicate": True}])
        self.assertEqual(restricted.get(status).status_code, 404)
        own = post(restricted, self.a, ("owned.pdf", pdf("Own submitted document"))).json()["files"][0]
        self.assertEqual(restricted.get(self.endpoint("status", own["job_id"])).status_code, 200)
        for method, url in routes[2:]:
            self.assertEqual(getattr(restricted, method)(url).status_code, 403)
        sibling = Client.objects.create(firm=self.a.firm, name="Second")
        Assignment.objects.create(firm=self.a.firm, membership=job.document.uploader, client=sibling)
        for method, url in routes:
            wrong = url.replace(str(self.a.firm_id), str(self.b.firm_id))
            self.assertEqual(getattr(self.sa, method)(wrong).status_code, 404)
            if url not in (upload, search):
                self.assertEqual(getattr(self.sa, method)(url.replace(str(self.a.pk), str(sibling.pk))).status_code, 404)
        Membership.objects.filter(pk=job.document.uploader_id).update(active=False)
        deny(self.sa, 404)
        self.assertEqual(Job.objects.count(), 2)

    def test_uploader_revocation_before_claim_and_before_publication(self):
        self.send(self.item, ("two.pdf", pdf("Second document contents")))
        work = jobs.claim()
        write = jobs.write_batch

        def revoke(work, batch):
            write(work, batch)
            Assignment.objects.filter(client=self.a).delete()
        with patch("desk.jobs.write_batch", revoke):
            jobs.process(work)
        self.assertIsNone(jobs.claim())
        self.assertEqual(Job.objects.filter(state="failed", error="access_revoked").count(), 2)
        self.assertFalse(Chunk.objects.exists())
        self.assertEqual(Client.objects.get(pk=self.a.pk).index_version, 0)

    def test_limits_and_duplicate_independence(self):
        from io import BytesIO
        from PIL import Image
        invalid, zero, valid = self.send(("fake.pdf", b"hello"), ("empty.pdf", b""), self.item)
        self.assertEqual(invalid["error"], "unsupported_format")
        self.assertEqual(zero["error"], "empty")
        with patch("desk.uploads.MAX_BYTES", 12):
            self.assertEqual(self.send(("oversize.png", b"1"*13))[0]["error"], "size_limit")
        same = Client.objects.create(firm=self.a.firm, name="Sibling")
        other = post(session_for(same), same, self.item).json()["files"][0]
        self.assertNotEqual(valid["document_id"], other["document_id"])
        images = []
        for n in range(51):
            stream = BytesIO()
            Image.new("RGB", (80, 80), (n, 0, 0)).save(stream, "PNG")
            images.append((f"image-{n}.png", stream.getvalue()))
        result = self.send(*images)
        self.assertTrue(all(item.get("created") for item in result[:50]))
        self.assertEqual(result[50]["error"], "batch_limit")
        self.assertEqual(self.send(images[-1])[0]["error"], "image_quota")
        self.assertTrue(self.send(images[0])[0]["duplicate"])
        self.assertTrue(self.send(("renamed.bin", pdf("New invoice document")))[0]["created"])

    def test_original_tamper_and_incomplete_generation_never_publish(self):
        self.send(self.item)
        original(Document.objects.get()).write_bytes(b"tampered")
        jobs.process_document()
        self.assertEqual(Job.objects.get().error, "storage_integrity")
        self.send(("two.pdf", pdf("Other receipt content")))
        with patch("desk.jobs.write_batch", return_value=None):
            jobs.process_document()
        self.assertEqual(Job.objects.get(state="failed", stage="index").error, "incomplete_index")
        self.assertEqual(Client.objects.get(pk=self.a.pk).index_version, 0)
        self.assertFalse(Revision.objects.exists())

    def test_real_image_worker_and_rotated_ocr(self):
        from .test_extraction import raster
        self.send(("sample.png", raster()), ("turned.jpg", raster("JPEG", 90)))
        for _ in range(2):
            self.assertTrue(jobs.process_document())
        rows = list(Job.objects.order_by("queued_at").select_related("active"))
        self.assertEqual([j.state for j in rows], ["ready", "ready"])
        for job in rows:
            self.assertEqual(job.active.result["reconciliation"]["computed"], "105.00")
        self.assertEqual(rows[1].active.result["pages"][0]["transform"]["rotation_ccw"], 270)
        self.assertEqual(len(self.search("Pottery")), 2)
