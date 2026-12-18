import secrets
import tempfile
from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth.models import User
from django.core.management import call_command
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.db import IntegrityError, transaction
from django.test import Client, TestCase
from django.utils import timezone

from .models import Firm, HealthJob, Membership
from .probes import check_path, process_one, verify_file


class PracticeTests(TestCase):
    def setUp(self):
        self.password = secrets.token_urlsafe(18)
        self.form = dict(username="FirstOwner", firm_name="First Practice",
                         password1=self.password, password2=self.password)

    def register(self):
        self.assertRedirects(self.client.post("/signup/", self.form), "/workspace/")
        return Membership.objects.get(user__username="firstowner")

    def test_signup_creates_isolated_owner_even_with_injected_firm(self):
        first = self.register()
        self.assertEqual(first.role, "owner")
        self.assertTrue(first.active)
        self.assertTrue(first.user.check_password(self.password))
        other = Client()
        response = other.post("/signup/", {**self.form, "username": "secondowner",
                              "firm_name": "Second Practice", "firm_id": str(first.firm_id)})
        self.assertEqual(response.status_code, 302)
        self.assertEqual((User.objects.count(), Firm.objects.count(), Membership.objects.count()), (2, 2, 2))
        self.assertNotContains(other.get("/workspace/"), "First Practice")
        self.assertContains(other.get("/workspace/"), "Second Practice")
        self.assertFalse(Membership.objects.exclude(user=first.user).filter(firm=first.firm).exists())

    def test_membership_failure_rolls_back_signup(self):
        with patch.object(Membership.objects, "create", side_effect=IntegrityError):
            self.assertContains(self.client.post("/signup/", self.form), "Account creation failed")
        self.assertFalse(User.objects.exists())
        self.assertFalse(Firm.objects.exists())

    def test_validation_and_uniqueness(self):
        for invalid in ({"username": "x!"}, {"firm_name": " "}, {"password2": "different"},
                        {"password1": "1", "password2": "1"}):
            self.assertEqual(self.client.post("/signup/", {**self.form, **invalid}).status_code, 200)
        self.assertFalse(User.objects.exists())
        member = self.register()
        duplicate = Client().post("/signup/", {**self.form, "username": "FIRSTOWNER"})
        self.assertContains(duplicate, "Choose another username")
        self.assertEqual(Firm.objects.count(), 1)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Membership.objects.create(user=member.user, firm=member.firm, role="owner")

    def test_sessions_csrf_and_revocation(self):
        self.assertEqual(self.client.get("/workspace/").status_code, 302)
        self.assertEqual(self.client.post("/checks/").status_code, 302)
        self.assertEqual(Client(enforce_csrf_checks=True).post("/signup/", self.form).status_code, 403)
        member = self.register()
        self.assertEqual(self.client.get("/logout/").status_code, 405)
        self.assertEqual(self.client.get("/checks/").status_code, 405)
        old = self.client.session.session_key
        self.assertRedirects(self.client.post("/logout/"), "/login/")
        self.assertEqual(self.client.get("/workspace/").status_code, 302)
        self.assertRedirects(self.client.post("/login/", {"username": "FirstOwner",
                             "password": self.password, "next": "https://example.invalid/"}), "/workspace/")
        self.assertNotEqual(old, self.client.session.session_key)
        self.assertIn("no-store", self.client.get("/workspace/")["Cache-Control"])
        member.active = False
        member.save()
        self.assertEqual(self.client.get("/workspace/").status_code, 404)
        self.assertEqual(self.client.post("/checks/").status_code, 404)
        self.assertFalse(HealthJob.objects.exists())

    def test_health_and_private_paths(self):
        self.assertEqual(self.client.get("/healthz/").json(), {"status": "ok"})
        self.assertEqual(self.client.get("/healthz/", HTTP_HOST="wrong.invalid").status_code, 400)
        self.register()
        for path in ("/_private/inputs/brief.txt", "/.env", "/AGENTS.md", "/media/", "/storage/"):
            self.assertEqual(self.client.get(path).status_code, 404)

    def test_upload_storage_has_no_served_route(self):
        self.register()
        with tempfile.TemporaryDirectory() as directory, self.settings(MEDIA_ROOT=directory):
            key = default_storage.save("uploads/example.txt", ContentFile(b"synthetic probe"))
            with default_storage.open(key) as stored:
                self.assertEqual(stored.read(), b"synthetic probe")
            for prefix in ["/", "/media/", "/storage/", "/static/"]:
                self.assertEqual(self.client.get(prefix + key).status_code, 404)

    def test_real_queued_job_private_file_and_integrity(self):
        self.register()
        with tempfile.TemporaryDirectory() as directory, self.settings(MEDIA_ROOT=directory):
            for _ in range(2):
                self.assertRedirects(self.client.post("/checks/"), "/workspace/")
            job = HealthJob.objects.get()
            self.assertEqual(job.state, "queued")
            self.assertIsNone(job.completed_at)
            self.assertFalse(check_path(job).exists())
            call_command("worker", once=True)
            job.refresh_from_db()
            self.assertEqual(job.state, "completed", job.error_code)
            self.assertLessEqual(job.queued_at, job.started_at)
            self.assertLessEqual(job.started_at, job.completed_at)
            self.assertTrue(verify_file(job))
            self.assertTrue(check_path(job).read_bytes().startswith(b"%PDF"))
            self.assertContains(self.client.get("/workspace/"), "matches the worker")
            self.assertEqual(self.client.get(f"/media/checks/{job.pk}.pdf").status_code, 404)
            self.assertFalse(process_one())
            check_path(job).write_bytes(b"tampered")
            self.assertContains(self.client.get("/workspace/"), "missing or has changed")

    def test_job_ownership_and_revocation(self):
        member = self.register()
        self.client.post("/checks/")
        job = HealthJob.objects.get()
        other = Client()
        other.post("/signup/", {**self.form, "username": "anotheruser"})
        self.assertNotContains(other.get("/workspace/"), str(job.pk))
        member.active = False
        member.save()
        self.assertTrue(process_one())
        job.refresh_from_db()
        self.assertEqual((job.state, job.error_code), ("failed", "access"))

    def test_worker_failure_and_expiry_are_visible(self):
        member = self.register()
        self.client.post("/checks/")
        with patch("desk.probes.render_and_read", side_effect=RuntimeError("private diagnostic")):
            self.assertTrue(process_one())
        self.assertEqual(HealthJob.objects.get().error_code, "render_or_ocr")
        self.assertNotContains(self.client.get("/workspace/"), "private diagnostic")
        stale = HealthJob.objects.create(membership=member, state="running",
                                         started_at=timezone.now()-timedelta(minutes=3))
        self.assertFalse(process_one())
        stale.refresh_from_db()
        self.assertEqual((stale.state, stale.error_code), ("failed", "interrupted"))
