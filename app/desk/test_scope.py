"""Exercise the HTTP policy and PostgreSQL constraints with synthetic accounts."""
import json
import secrets
import uuid
from concurrent.futures import ThreadPoolExecutor
from io import StringIO
from threading import Barrier
from unittest.mock import patch

from django.contrib.auth.models import User
from django.core.exceptions import PermissionDenied
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import IntegrityError, connections, transaction
from django.test import Client as Browser, TestCase, TransactionTestCase
from django.urls import reverse

from .access import client_scope
from .management.commands.setup_demo import PEOPLE
from .models import Assignment, Client, Firm, HealthJob, Membership


def secret_set():
    return {k: {"username": secrets.token_hex(8), "password": secrets.token_urlsafe(30)}
            for k in PEOPLE}


def setup_demo(accounts):
    out = StringIO()
    with patch("sys.stdin", StringIO(json.dumps(accounts))):
        call_command("setup_demo", stdout=out)
    return out.getvalue()


def route(client, name="client"):
    return reverse(name, args=[client.firm_id, client.pk])


def browser(user):
    session = Browser()
    session.force_login(user)
    return session


class ScopeTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.accounts = secret_set()
        cls.receipt = setup_demo(cls.accounts)
        cls.members = {key: Membership.objects.select_related("user", "firm").get(
            user__username=account["username"]) for key, account in cls.accounts.items()}
        cls.j = Client.objects.get(name="Juniper Transit")
        cls.m = Client.objects.get(name="Meridian Venue Works")
        cls.c = Client.objects.get(name="Cedar Fulfilment")
        cls.manage = reverse("manage_clients", args=[cls.j.firm_id])

    def as_user(self, alias):
        return browser(self.members[alias].user)

    def change(self, actor, client, alias, change):
        return actor.post(route(client, "manage_access"),
                          {"member_id": self.members[alias].pk, "change": change})

    def test_same_link_separate_sessions_and_unrelated_lists(self):
        a, only_m, none, other = [self.as_user(k) for k in ("juniper", "meridian", "unassigned", "cedar")]
        self.assertRedirects(self.client.get(route(self.j)), "/login/?next=" + route(self.j),
                             fetch_redirect_response=False)
        response = a.get(route(self.j))
        self.assertContains(response, "Juniper Transit")
        self.assertContains(response, "Accountant")
        self.assertContains(response, "Firm A")
        self.assertNotContains(response, self.m.name)
        self.assertIn("no-store", response["Cache-Control"])
        for session in (only_m, none, other):
            denied = session.get(route(self.j))
            self.assertEqual(denied.status_code, 404)
            self.assertNotIn(self.j.name.encode(), denied.content)
            self.assertNotIn(b"Firm A", denied.content)
            self.assertNotContains(session.get("/workspace/"), self.j.name)
        self.assertContains(other.get(route(self.c)), "Cedar Fulfilment")
        self.assertContains(none.get("/workspace/"), "No workspaces assigned")
        self.assertEqual(other.get(reverse("practice", args=[self.j.firm_id])).status_code, 404)
        self.assertEqual(a.get(route(self.m)).status_code, 404)
        self.assertEqual(a.get(route(self.c)).status_code, 404)

    def test_switch_does_not_store_a_global_selection(self):
        session = self.as_user("both")
        self.assertContains(session.get("/workspace/"), self.m.name)
        for client in [self.j, self.m, self.j]:
            response = session.get(route(client), {"client_id": self.c.pk, "firm_id": self.c.firm_id})
            self.assertContains(response, f"<h1>{client.name}</h1>", html=True)
            self.assertEqual(response.context["client"], client)
            self.assertNotContains(response, self.c.name)
            self.assertNotContains(response, str(self.c.pk))
        self.assertFalse(any("client" in key or "firm" in key for key in session.session.keys()))

    def test_owner_and_admin_create_and_change_live_assignments(self):
        for alias in ("owner_a", "admin_a"):
            manager = self.as_user(alias)
            session = self.as_user("unassigned")
            name = f"New {alias}  Trading"
            response = manager.post(self.manage, {"name": name, "firm_id": self.c.firm_id})
            client = Client.objects.get(name=" ".join(name.split()))
            self.assertEqual(client.firm_id, self.j.firm_id)
            self.assertRedirects(response, route(client, "manage_access"))
            self.assertEqual(manager.get(route(client)).status_code, 200)
            self.assertEqual(session.get(route(client)).status_code, 404)
            for action, status in [("assign", 200), ("assign", 200), ("remove", 404), ("remove", 404)]:
                self.assertRedirects(self.change(manager, client, "unassigned", action),
                                     route(client, "manage_access"))
                self.assertEqual(session.get(route(client)).status_code, status)
            self.assertContains(manager.post(self.manage, {"name": name.upper()}), "already has")
            self.assertContains(manager.post(self.manage, {"name": " "}), "required")
            self.assertEqual(Client.objects.filter(firm=self.c.firm).count(), 1)

    def test_management_does_not_grant_client_data(self):
        admin = self.as_user("admin_a")
        self.change(self.as_user("owner_a"), self.j, "admin_a", "remove")
        self.assertContains(admin.get(self.manage), self.j.name)
        self.assertNotContains(admin.get("/workspace/"), self.j.name)
        self.assertEqual(admin.get(route(self.j)).status_code, 404)
        self.assertNotContains(admin.get(route(self.j, "manage_access")), "Open workspace")

    def test_mismatched_parents_foreign_members_and_invalid_post(self):
        owner = self.as_user("owner_a")
        before = Assignment.objects.count()
        for name in ("client", "manage_access"):
            mixed = reverse(name, args=[self.j.firm_id, self.c.pk])
            self.assertEqual(owner.get(mixed).status_code, 404)
            self.assertEqual(owner.get(reverse(name, args=[self.c.firm_id, self.j.pk])).status_code, 404)
        self.assertEqual(owner.post(mixed, {"member_id": self.members["both"].pk,
                                            "change": "assign"}).status_code, 404)
        self.assertEqual(self.change(owner, self.j, "cedar", "assign").status_code, 404)
        self.assertEqual(self.change(owner, self.c, "both", "assign").status_code, 404)
        self.assertEqual(self.change(owner, self.j, "both", "promote").status_code, 404)
        self.assertEqual(owner.get(reverse("manage_clients", args=[self.c.firm_id])).status_code, 404)
        for value in ["bogus", "9" * 40, "0"]:
            self.assertEqual(owner.post(route(self.j, "manage_access"),
                                        {"member_id": value, "change": "assign"}).status_code, 404)
        self.assertEqual(Assignment.objects.count(), before)
        self.assertNotContains(owner.get(route(self.j, "manage_access")), self.members["cedar"].user.first_name)

    def test_no_management_check_or_csrf_bypass(self):
        for alias in ("both", "client", "unassigned"):
            session = self.as_user(alias)
            for url in [self.manage, route(self.j, "manage_access")]:
                self.assertEqual(session.get(url).status_code, 403)
                self.assertEqual(session.post(url, {"name": "Injected"}).status_code, 403)
            self.assertEqual(session.post("/checks/").status_code, 403)
            self.assertEqual(session.post(reverse("practice_check", args=[self.j.firm_id])).status_code, 403)
            self.assertNotContains(session.get("/workspace/"), "System check")
        csrf = Browser(enforce_csrf_checks=True)
        csrf.force_login(self.members["owner_a"].user)
        self.assertEqual(csrf.post(self.manage, {"name": "Injected"}).status_code, 403)
        self.assertEqual(self.change(csrf, self.j, "unassigned", "assign").status_code, 403)
        self.assertEqual(Client.objects.count(), 3)
        self.assertFalse(HealthJob.objects.exists())

    def test_client_user_is_single_workspace_and_self_service_only(self):
        member = self.members["client"]
        session = self.as_user("client")
        response = session.get(route(self.j))
        self.assertContains(response, "Client user")
        self.assertNotContains(response, self.m.name)
        self.assertNotContains(response, "Manage access")
        self.assertEqual(session.get(route(self.m)).status_code, 404)
        self.assertEqual(self.change(self.as_user("admin_a"), self.m, "client", "assign").status_code, 409)
        scope = client_scope(member.user, self.j.firm_id, self.j.pk, "open")
        with self.assertRaises(PermissionDenied):
            scope.children(Assignment.objects.all())
        for action in ["open", "upload", "chat", "own_evidence", "own_status", "own_history"]:
            self.assertEqual(client_scope(member.user, self.j.firm_id, self.j.pk, action).client, self.j)
        for action in ["inspect", "browse", "original", "export", "status", "evidence", "retry", "unknown"]:
            with self.assertRaises(PermissionDenied):
                client_scope(member.user, self.j.firm_id, self.j.pk, action)
        # Even a grant bypassing the write service cannot broaden the restricted account.
        Assignment.objects.create(firm=self.m.firm, client=self.m, membership=member)
        for client in (self.j, self.m):
            self.assertEqual(session.get(route(client)).status_code, 404)

    def test_scoped_children_and_database_constraints(self):
        scope = client_scope(self.members["both"].user, self.j.firm_id, self.j.pk, "inspect")
        children = scope.children(Assignment.objects.all())
        self.assertTrue(children.exists())
        self.assertEqual(set(children.values_list("client_id", flat=True)), {self.j.pk})
        for firm, client, alias in [(self.j.firm, self.j, "cedar"), (self.j.firm, self.c, "both"),
                                    (self.j.firm, self.j, "both")]:
            with self.assertRaises(IntegrityError), transaction.atomic():
                Assignment.objects.create(firm=firm, client=client, membership=self.members[alias])

    def test_membership_revocation_and_role_downgrade(self):
        admin = self.as_user("admin_a")
        member = self.members["admin_a"]
        self.assertEqual(admin.get(route(self.j)).status_code, 200)
        member.role = "accountant"
        member.save()
        self.assertEqual(admin.get(self.manage).status_code, 403)
        self.assertEqual(admin.get(route(self.j)).status_code, 200)
        member.active = False
        member.save()
        for url in ["/workspace/", route(self.j), self.manage, route(self.j, "manage_access")]:
            self.assertEqual(admin.get(url).status_code, 404)
        self.assertEqual(self.change(self.as_user("owner_a"), self.j, "admin_a", "assign").status_code, 404)
        self.assertEqual(admin.post("/checks/").status_code, 404)

    def test_signup_cannot_join_and_multiple_firm_selection_is_explicit(self):
        password = secrets.token_urlsafe(30)
        response = self.client.post("/signup/", dict(username=secrets.token_hex(8), firm_name="Firm A",
            password1=password, password2=password, firm_id=self.j.firm_id, client_id=self.j.pk, role="admin"))
        self.assertRedirects(response, "/workspace/")
        new = Membership.objects.get(user_id=self.client.session["_auth_user_id"])
        self.assertNotIn(new.firm_id, [self.j.firm_id, self.c.firm_id])
        for client in (self.j, self.m, self.c):
            self.assertEqual(self.client.get(route(client)).status_code, 404)
            self.assertEqual(self.client.get(reverse("practice", args=[client.firm_id])).status_code, 404)
            self.assertNotContains(self.client.get("/workspace/"), client.name)
        self.assertContains(self.client.get("/workspace/"), "Add a client")
        self.client.post(reverse("manage_clients", args=[new.firm_id]), {"name": self.j.name})
        self.assertTrue(Assignment.objects.filter(membership=new, client__firm_id=new.firm_id).exists())
        Membership.objects.create(firm=self.c.firm, user=new.user, role="accountant")
        self.assertContains(self.client.get("/workspace/"), "Choose a practice")
        self.assertEqual(self.client.post("/checks/").status_code, 404)
        self.assertEqual(self.client.get(route(self.c)).status_code, 404)
        self.assertEqual(self.client.get(reverse("practice", args=[new.firm_id])).status_code, 200)

    def test_seed_is_idempotent_and_never_restores_a_grant_or_prints_logins(self):
        self.change(self.as_user("admin_a"), self.j, "juniper", "remove")
        receipt = setup_demo(self.accounts)
        self.assertIn("No changes", receipt)
        self.assertEqual((Firm.objects.count(), Client.objects.count(), User.objects.count()), (2, 3, 9))
        self.assertEqual(self.as_user("juniper").get(route(self.j)).status_code, 404)
        for values in self.accounts.values():
            for value in values.values():
                self.assertNotIn(value, receipt + self.receipt)
        with self.assertRaises(CommandError):
            setup_demo(secret_set())
        with self.assertRaises(CommandError):
            setup_demo({})


class ConcurrentTests(TransactionTestCase):
    def test_demo_collision_cannot_adopt_a_signup(self):
        credentials = secret_set()
        existing = User.objects.create_user(username=credentials["admin_a"]["username"])
        with self.assertRaises(CommandError):
            setup_demo(credentials)
        self.assertEqual(list(User.objects.all()), [existing])
        self.assertFalse(Firm.objects.exists())
        self.assertFalse(Membership.objects.exists())

    def test_simultaneous_sessions_and_single_client_grant_race(self):
        firm = Firm.objects.create(name="Test practice")
        clients = [Client.objects.create(firm=firm, name=name) for name in ("East", "West")]
        external = Membership.objects.create(firm=firm, role="client",
            user=User.objects.create_user(username=uuid.uuid4().hex))
        sessions = []
        for role in ["owner", "admin"]:
            user = User.objects.create_user(username=uuid.uuid4().hex)
            member = Membership.objects.create(firm=firm, role=role, user=user)
            for client in clients:
                Assignment.objects.create(membership=member, firm=firm, client=client)
            sessions.append(browser(user))
        start = Barrier(2, timeout=12)

        def exercise(index):
            try:
                session, client = sessions[index], clients[index]
                start.wait()
                result = session.get(route(client))
                self.assertContains(result, f"<h1>{client.name}</h1>", html=True)
                start.wait()
                return session.post(route(client, "manage_access"), {
                    "member_id": external.pk, "change": "assign"
                }).status_code
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(sorted(pool.map(exercise, [0, 1])), [302, 409])
        self.assertEqual(Assignment.objects.filter(membership=external).count(), 1)
