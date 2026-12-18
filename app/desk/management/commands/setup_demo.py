"""Provision synthetic principals only. Read credentials exclusively from a protected pipe."""
import json
import re
import sys
import uuid

from django.contrib.auth.models import User
from django.core.management.base import BaseCommand, CommandError
from django.db import IntegrityError, transaction

from desk.access import create_client, set_assignment
from desk.models import Firm, Membership


Role = Membership.Role
# Alias, firm, display name, role. Aliases are never used to authenticate.
PEOPLE = {
    "owner_a": ("A", "Asha Shah", Role.OWNER),
    "admin_a": ("A", "Kabir Das", Role.ADMIN),
    "both": ("A", "Mira Roy", Role.ACCOUNTANT),
    "juniper": ("A", "Rohan Sen", Role.ACCOUNTANT),
    "meridian": ("A", "Nina Rao", Role.ACCOUNTANT),
    "unassigned": ("A", "Dev Singh", Role.ACCOUNTANT),
    "client": ("A", "Zara Khan", Role.CLIENT),
    "owner_b": ("B", "Meera Nair", Role.OWNER),
    "cedar": ("B", "Sam Paul", Role.ACCOUNTANT),
}
CLIENTS = [
    ("A", "Juniper Transit", ["admin_a", "both", "juniper", "client"]),
    ("A", "Meridian Venue Works", ["admin_a", "both", "meridian"]),
    ("B", "Cedar Fulfilment", ["cedar"]),
]


def credentials():
    if sys.stdin.isatty():
        raise CommandError("Supply a protected credential pipe. See the demo setup instructions.")
    try:
        items = json.loads(sys.stdin.read(16385))
        if not isinstance(items, dict) or items.keys() != PEOPLE.keys():
            raise ValueError
        for item in items.values():
            if not isinstance(item, dict) or set(item) != {"username", "password"}:
                raise ValueError
            if not re.fullmatch(r"[a-z0-9_.-]{3,40}", item["username"]):
                raise ValueError
            if not isinstance(item["password"], str) or not 24 <= len(item["password"]) <= 128:
                raise ValueError
        for key in ("username", "password"):
            if len({v[key] for v in items.values()}) != len(PEOPLE):
                raise ValueError
        return items
    except (ValueError, TypeError, UnicodeError):
        raise CommandError("Invalid demo credential set. No changes made.") from None


@transaction.atomic
def provision(items):
    # Reserved UUIDs identify this installation even when another practice has the same name.
    keys = {k: uuid.uuid5(uuid.NAMESPACE_URL, "urn:practicedesk:demo:v1:" + k) for k in ("A", "B")}
    if Firm.objects.filter(pk__in=keys.values()).exists():
        for alias, (key, _, role) in PEOPLE.items():
            account = items[alias]
            member = Membership.objects.select_related("user").filter(
                firm_id=keys[key], role=role, user__username=account["username"]
            ).first()
            if not member or not member.user.check_password(account["password"]):
                raise CommandError("Existing demo does not match. No changes made.")
        # Never re-enable a revoked member or overwrite assignments on rerun.
        return False

    firms = {k: Firm.objects.create(id=pk, name="Firm " + k) for k, pk in keys.items()}
    members = {}
    for alias, (key, name, role) in PEOPLE.items():
        user = User.objects.create_user(**items[alias], first_name=name)
        members[alias] = Membership.objects.create(user=user, role=role, firm=firms[key])
    for key, name, grants in CLIENTS:
        owner = members["owner_" + key.lower()].user
        client = create_client(owner, firms[key].pk, name)
        for alias in grants:
            set_assignment(owner, client.firm_id, client.pk, members[alias].pk, grant=True)
    return True


class Command(BaseCommand):
    help = "Create two isolated synthetic practices once. Supply secret JSON on stdin."

    def handle(self, *args, **options):
        try:
            created = provision(credentials())
        except IntegrityError:
            raise CommandError("A demo identifier is already taken. No changes made.") from None
        self.stdout.write("Demo practices created." if created else "Demo already exists. No changes made.")
