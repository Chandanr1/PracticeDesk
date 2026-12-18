"""Independent synthetic inputs through the upload, worker, chat and evidence routes."""
import uuid
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from django.core.cache import cache
from django.test import TransactionTestCase
from django.urls import reverse

from . import jobs, retrieval
from .answers import MISSING
from .models import Assignment, Chunk, Client, Document, Firm, Membership, Turn
from .test_jobs import pdf, post, session_for
from .test_scope import route


def contract(*pages):
    """Compose actual separate pages with no fixture dependencies."""
    objects = ["<< /Type /Catalog /Pages 2 0 R >>",
               f"<< /Type /Pages /Count {len(pages)} /Kids [" +
               " ".join(f"{4+2*i} 0 R" for i in range(len(pages))) + "] >>",
               "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    for page in pages:
        if isinstance(page, str):
            page = [(20, 490-20*i, line) for i, line in enumerate(page.splitlines())]
        stream = "\n".join(f"BT /F1 11 Tf {x} {y} Td <{line.encode('ascii').hex()}> Tj ET"
                           for x, y, line in page)
        objects.extend(["<< /Type /Page /Parent 2 0 R /MediaBox [0 0 820 540] "
                        f"/Contents {len(objects)+2} 0 R /Resources << /Font << /F1 3 0 R >> >> >> >>",
                        f"<< /Length {len(stream)} >>\nstream\n{stream}\nendstream"])
    data = "%PDF-1.4\n"
    offsets = []
    for i, obj in enumerate(objects, 1):
        offsets.append(len(data))
        data += f"{i} 0 obj\n{obj}\nendobj\n"
    start = len(data)
    data += f"xref\n0 {len(objects)+1}\n0000000000 65535 f \n"
    data += "".join(f"{pos:010} 00000 n \n" for pos in offsets)
    return (data+f"trailer\n<< /Size {len(objects)+1} /Root 1 0 R >>\nstartxref\n{start}\n%%EOF\n").encode()


def text(data):
    return " ".join(claim["text"] for claim in data["claims"])


class ChatTests(TransactionTestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.enterContext(self.settings(MEDIA_ROOT=Path(folder.name)))
        cache.clear()
        self.a = Client.objects.create(name="West", firm=Firm.objects.create(name="Practice"))
        self.b = Client.objects.create(name="East", firm=Firm.objects.create(name="Separate practice"))
        self.sa = session_for(self.a)
        self.member = Membership.objects.get()
        self.sb = session_for(self.b)
        self.chat = route(self.a, "chat")
        self.history = route(self.a, "history")

    def put(self, data, other=False, process=True):
        session, client = (self.sb, self.b) if other else (self.sa, self.a)
        item = post(session, client, ("test.pdf", data)).json()["files"][0]
        if process:
            self.assertTrue(jobs.process_document())
            self.assertTrue(Document.objects.filter(pk=item["document_id"], job__state="ready").exists())
        return item["document_id"]

    def ask(self, q, selected="all", session=None):
        return (session or self.sa).post(self.chat, {"document": selected, "question": q}).json()

    def test_unknown_scope_never_broadens_and_cached_absence_expires_on_publish(self):
        q = "What is the vaccine claim deadline?"
        self.put(pdf("Vaccine incident notice. No filing deadline is specified."))
        cold = self.ask(q)
        self.assertIn(MISSING, text(cold))
        self.assertEqual(cold["cache"], "MISS")
        with patch.object(retrieval, "rank", side_effect=AssertionError):
            self.assertEqual(self.ask(q.upper())["cache"], "HIT")
        pending = self.put(pdf("Vaccine claims must arrive within 6 days."), process=False)
        self.assertEqual(self.ask(q)["pending"], 1)
        self.assertEqual(self.sa.post(self.chat, {"document": pending, "question": q}).status_code, 409)
        for field, code in [("", 400), ("invalid", 404), (str(uuid.uuid4()), 404), (["all", pending], 400)]:
            self.assertEqual(self.sa.post(self.chat, {"document": field, "question": q}).status_code, code)
        self.assertEqual(self.sa.post(self.chat, {"question": q}).status_code, 400)
        jobs.process_document()
        fresh = self.ask(q)
        self.assertEqual(fresh["cache"], "MISS")
        self.assertEqual(fresh["version"], cold["version"]+1)
        self.assertIn("6 days", text(fresh))
        self.assertEqual(self.ask(q, pending)["cache"], "MISS")
        self.assertEqual(self.ask(q, pending)["cache"], "HIT")

    def test_index_changes_after_ranking_before_return(self):
        self.put(pdf("Transit crates are amber."), process=False)
        original = retrieval.rank
        def race(pool, question):
            ids = original(pool, question)
            if not ids:
                jobs.process_document()
            return ids
        with patch.object(retrieval, "rank", side_effect=race) as ranked:
            result = self.ask("Transit crates")
            self.assertEqual(ranked.call_count, 2)
        self.assertIn("amber", text(result))
        self.assertEqual(result["version"], 1)
        self.assertEqual(Turn.objects.count(), 1)

    def test_separate_sessions_owned_history_crops_and_denial_before_cache(self):
        doc = self.put(pdf("Quartz containers are blue.\nUnrelated internal memo."))
        foreign = self.put(pdf("Quartz containers are scarlet."), other=True)
        restricted = session_for(self.a, role="client")
        other = session_for(self.a)
        nobody = session_for(self.a, assigned=False)
        q = "Quartz containers"
        self.assertIn("blue", text(self.ask(q)))
        self.assertEqual(self.ask(q)["cache"], "HIT")
        self.assertEqual(self.ask(q, session=other)["cache"], "MISS")
        self.assertEqual(self.ask(q, session=restricted)["cache"], "MISS")
        restricted_result = self.ask(q, session=restricted)
        self.assertNotIn("extraction", restricted_result["claims"][0]["citations"][0])
        crop = restricted_result["claims"][0]["citations"][0]["url"]
        self.assertEqual(restricted.get(crop)["Content-Type"], "image/png")
        self.assertEqual(self.sa.get(crop).status_code, 404)
        forged = crop.rstrip("/").rsplit("/", 1)[0]+f"/{Chunk.objects.last().pk}/"
        self.assertEqual(restricted.get(forged).status_code, 404)
        self.assertEqual(restricted.post(self.chat, {"question": q, "document":doc}).status_code, 404)
        turn = self.sa.get(self.history).json()["items"][0]["url"]
        self.assertEqual(other.get(turn).status_code, 404)
        self.assertEqual(self.sa.get(turn).status_code, 200)
        self.assertEqual(self.sa.post(self.chat, {"question": q, "document":foreign}).status_code, 404)
        self.assertIn("scarlet", text(self.sb.post(route(self.b, "chat"), {"question":q,"document":"all"}).json()))
        sibling = Client.objects.create(name="Third", firm=self.a.firm)
        Assignment.objects.create(client=sibling, membership=self.member, firm=self.a.firm)
        self.assertEqual(self.sa.get(turn.replace(str(self.a.pk), str(sibling.pk))).status_code, 404)
        self.assertEqual(self.sa.get(route(sibling, "history")).json()["items"], [])
        self.assertIn(MISSING, text(self.sa.post(route(sibling,"chat"), {"question": q,"document":"all"}).json()))
        Assignment.objects.filter(client=self.a, membership=self.member).delete()
        with patch.object(retrieval, "retrieve", side_effect=AssertionError):
            for session in [nobody, self.sb, self.sa]:
                self.assertEqual(session.post(self.chat, {"question":q,"document":"all"}).status_code, 404)
                for url in [turn, self.history, crop]:
                    self.assertEqual(session.get(url).status_code, 404)
        Assignment.objects.create(client=self.a, membership=self.member, firm=self.a.firm)
        self.assertEqual(self.ask(q)["cache"], "MISS")
        self.assertEqual(self.sa.get(turn).status_code, 404)
        Membership.objects.filter(role="client").update(active=False)
        self.assertEqual(restricted.get(crop).status_code, 404)

    def test_unseen_exception_explicit_precedence_and_verified_quotes(self):
        doc = self.put(contract("1. Standard terms\n1.1 Reporting\nStandard cargo claims must arrive within 40 days.",
                                "2. Delivery forms\nNo forms are kept at the depot.",
                                "3. Special handling\n3.4 Glassware\nGlassware claims must arrive within 7 working days. "
                                "This provision supersedes Section 1.1."))
        result = self.ask("What is the claim deadline for glassware?")
        self.assertIn("7 working days", text(result))
        self.assertIn("40 days", text(result))
        self.assertIn("overrides", text(result))
        refs = [c["citations"][0] for c in result["claims"]]
        self.assertEqual([r["page"] for r in refs], [3, 1])
        self.assertEqual(refs[0]["section"], "3.4")
        for ref in refs:
            self.assertEqual(ref["document"], doc)
            self.assertContains(self.sa.get(ref["url"]), ref["quote"])
            result = self.sa.get(ref["extraction"]).json()["extraction"]
            self.assertEqual(result["document_id"], ref["document"])
            self.assertIn(ref["quote"], result["pages"][ref["page"]-1]["text"])
            self.assertEqual(self.sb.get(ref["extraction"]).status_code, 404)
        self.assertEqual(self.ask("What is the insurance policy number?")["claims"], [
            {"text": MISSING, "citations": []}])
        turn = self.sa.get(self.history).json()["items"][1]["url"]
        row = Chunk.objects.get(pk=refs[0]["id"])
        row.meta["quote"] = "Injected claim"
        row.save()
        self.assertEqual(self.sa.get(turn).status_code, 404)

    def test_conflict_model_change_and_expiry(self):
        for n in (5, 9):
            self.put(pdf(f"Glassware claims must arrive within {n} days."))
        q = "What is the claim deadline for glassware?"
        cold = self.ask(q)
        self.assertIn("unresolved", text(cold))
        self.assertIn("5 days", text(cold))
        self.assertIn("9 days", text(cold))
        self.assertEqual(self.ask(q)["cache"], "HIT")
        with patch.object(retrieval, "VERSION", "alternate"):
            self.assertEqual(self.ask(q)["cache"], "MISS")
        self.assertEqual(cache.default_timeout, 120)
        self.assertEqual(cache._max_entries, 256)
        with patch("django.core.cache.backends.locmem.time.time", return_value=9999999999):
            self.assertEqual(self.ask(q)["cache"], "MISS")

    def test_legal_link_requires_more_than_matching_trade_name_or_merchant(self):
        bill = self.put(contract("Invoice No. ABC-77\nVendor: Elm Trading\nGSTIN: ELM3344\n"
                                 "Customer: Bay Services\nManufacturer: Valley Mills\nTotal: USD 53.00"))
        reg = self.put(contract("GST Registration\nRegistrant: Shore Manufacturing\n"
                                "Trade name: Valley Mills\nGSTIN: SHORE2000"))
        q = "Who manufactured it and what is the manufacturer GSTIN?"
        before = self.ask(q)
        self.assertIn("Valley Mills", text(before))
        self.assertIn(MISSING, text(before))
        self.assertNotIn("ELM3344", text(before))
        self.assertNotIn("SHORE2000", text(before))
        self.assertIn("Shore Manufacturing", text(self.ask("Registrant and trade name", reg)))
        self.assertIn("Bay Services", text(self.ask("Who was billed?", bill)))
        partial = self.ask("Who was billed? What is the insurance policy number?", bill)
        self.assertIn("Bay Services", text(partial))
        self.assertIn(MISSING, text(partial))
        self.assertIn("53.00", text(self.ask("Total for invoice ABC-77")))
        self.put(contract("GST Registration\nRegistrant: Valley Mills\nGSTIN: VALLEY4567"))
        after = self.ask(q)
        self.assertIn("VALLEY4567", text(after))
        self.assertNotIn("ELM3344", text(self.ask("What GSTIN belongs to Valley Mills?")))
        self.assertIn(MISSING, text(self.ask(q, bill)))
        self.assertEqual(len({r["document"] for r in after["claims"][-1]["citations"]}), 2)

    def test_role_change_and_revoke_while_ranking(self):
        self.put(pdf("Orange containers belong to fleet A."))
        question = "Orange containers"
        self.ask(question)
        self.assertEqual(self.ask(question)["cache"], "HIT")
        Membership.objects.filter(pk=self.member.pk).update(role="admin")
        self.assertEqual(self.ask(question)["cache"], "MISS")
        original = retrieval.retrieve
        def revoke(*args):
            result = original(*args)
            Assignment.objects.filter(membership=self.member).delete()
            return result
        with patch.object(retrieval, "retrieve", side_effect=revoke):
            response = self.sa.post(self.chat, {"document": "all", "question": question})
        self.assertEqual(response.status_code, 404)
        self.assertFalse(Turn.objects.exists())
