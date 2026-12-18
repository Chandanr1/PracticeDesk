"""Real database, worker and HTTP policy with an in-memory Storage transport."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from django.test import TransactionTestCase
from django.urls import reverse

from . import jobs, storage
from .models import Client, Document, Firm, Job
from .test_jobs import post, session_for
from .test_review import invoice
from .test_scope import route


class PrivateObjectsTests(TransactionTestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(self.settings(MEDIA_ROOT=self.root, SUPABASE_URL="https://example.invalid"))
        self.space = Client.objects.create(firm=Firm.objects.create(name="Demo"), name="Workshop")
        self.staff = session_for(self.space)
        self.objects = {}
        self.transport = self.enterContext(patch("desk.storage.request", side_effect=self.exchange))

    def exchange(self, method, route, data=None, mime=None):
        key = route.replace("object/authenticated/", "object/")
        self.assertTrue(key.startswith(f"object/documents/documents/{self.space.pk}/"))
        if method == "POST":
            self.assertNotIn(key, self.objects)
            self.assertIn(mime, ("application/pdf", "image/png"))
            self.objects[key] = data
        elif method == "DELETE":
            del self.objects[key]
        else:
            self.assertEqual(method, "GET")
            return self.objects[key]

    def send(self):
        return post(self.staff, self.space, ("invoice.pdf", invoice())).json()["files"][0]

    def test_remote_original_page_and_crop_without_local_files(self):
        first = self.send()
        self.assertEqual(self.send()["job_id"], first["job_id"])
        self.assertEqual(len(self.objects), 1)
        self.assertTrue(jobs.process_document())
        job = Job.objects.get(state="ready")
        self.assertFalse(any(p.is_file() for p in self.root.rglob("*")))
        self.assertEqual(len(self.objects), 2)
        page = reverse("page_image", args=[self.space.firm_id, self.space.pk,
                                          job.document_id, job.active_id, 1])
        self.assertTrue(b"".join(self.staff.get(page).streaming_content).startswith(b"\x89PNG"))
        limited = session_for(self.space, role="client")
        turn = limited.post(route(self.space, "chat"),
                            {"document": "all", "question": "Who supplied copper spacers?"}).json()
        crop = turn["claims"][0]["citations"][0]["url"]
        self.assertTrue(limited.get(crop).content.startswith(b"\x89PNG"))
        self.transport.reset_mock()
        self.assertEqual(limited.get(page).status_code, 403)
        other = session_for(Client.objects.create(firm=Firm.objects.create(name="B"), name="B"))
        for denied in (other, session_for(self.space, assigned=False)):
            for url in (page, crop):
                self.assertEqual(denied.get(url).status_code, 404)
        self.transport.assert_not_called()

    def test_outage_cannot_publish_or_acknowledge(self):
        self.transport.side_effect = OSError()
        self.assertEqual(self.send()["error"], "storage_error")
        self.assertFalse(Document.objects.exists())
        self.transport.side_effect = self.exchange
        self.send()
        self.transport.side_effect = OSError()
        jobs.process_document()
        job = Job.objects.get()
        self.assertEqual((job.state, job.error, job.active_id), ("failed", "storage_error", None))
        self.assertIsNotNone(job.due)

    def test_public_bucket_rejected(self):
        self.transport.side_effect = None
        self.transport.return_value = b'{"public":true}'
        with self.assertRaises(OSError):
            storage.check_bucket()
