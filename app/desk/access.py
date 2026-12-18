"""Request-scoped permissions. A URL identifies a resource, never a grant."""
from dataclasses import dataclass

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import Exists, OuterRef
from django.http import Http404
from django.shortcuts import get_object_or_404

from .models import Assignment, Client, Membership


Role = Membership.Role
MANAGERS = {Role.OWNER, Role.ADMIN}
# Own status/history/evidence additionally require an object owned by this user.
SELF_SERVICE = {"open", "upload", "own_status", "chat", "own_history", "own_evidence"}
STAFF = SELF_SERVICE | {"browse", "inspect", "export", "original", "retry", "status", "evidence"}
CLIENT_ACTIONS = {
    Role.OWNER: STAFF, Role.ADMIN: STAFF, Role.ACCOUNTANT: STAFF, Role.CLIENT: SELF_SERVICE,
}


def memberships(user):
    return Membership.objects.filter(
        user=user, active=True, user__is_active=True, role__in=CLIENT_ACTIONS
    ).select_related("firm").order_by("firm__name", "firm_id")


def current_member(user, firm_id, *, lock=False):
    rows = memberships(user)
    if lock:
        rows = rows.select_for_update(of=("self",))
    if firm_id is None:
        # Legacy /checks/ is unambiguous only for a single active practice.
        choices = list(rows[:2])
        if len(choices) != 1:
            raise Http404
        return choices[0]
    return get_object_or_404(rows, firm_id=firm_id)


def manager(user, firm_id, *, lock=False):
    member = current_member(user, firm_id, lock=lock)
    if member.role not in MANAGERS:
        raise PermissionDenied
    return member


def assigned_clients(member):
    clients = Client.objects.filter(
        firm_id=member.firm_id, assignment__membership=member,
        assignment__firm_id=member.firm_id, assignment__membership__active=True,
        assignment__membership__user__is_active=True,
    )
    if member.role == Role.CLIENT:
        # Fail closed even if inconsistent grants were written outside the service.
        other = Assignment.objects.filter(membership=member).exclude(client_id=OuterRef("pk"))
        clients = clients.filter(~Exists(other))
    return clients


@dataclass(frozen=True)
class ClientScope:
    member: Membership
    client: Client

    def children(self, queryset):
        """Scope a staff listing. Restricted users need a separate ownership check."""
        if self.member.role not in MANAGERS | {Role.ACCOUNTANT}:
            raise PermissionDenied
        return queryset.filter(client_id=self.client.pk, client__firm_id=self.member.firm_id)


def client_scope(user, firm_id, client_id, action):
    member = current_member(user, firm_id)
    client = get_object_or_404(assigned_clients(member), pk=client_id)
    if action not in CLIENT_ACTIONS.get(member.role, ()):
        raise PermissionDenied
    return ClientScope(member, client)


def roster(member, client):
    if member.role not in MANAGERS or client.firm_id != member.firm_id:
        raise PermissionDenied
    grants = Assignment.objects.filter(firm_id=member.firm_id, membership_id=OuterRef("pk"))
    return Membership.objects.filter(
        firm_id=member.firm_id, active=True, user__is_active=True
    ).select_related("user").annotate(
        assigned=Exists(grants.filter(client=client)),
        has_other=Exists(grants.exclude(client=client)),
    ).order_by("user__first_name", "pk")


@transaction.atomic
def create_client(user, firm_id, name):
    member = manager(user, firm_id, lock=True)
    client = Client(firm_id=member.firm_id, name=" ".join(name.split()))
    client.full_clean(validate_constraints=False)
    client.save()
    Assignment.objects.create(firm_id=member.firm_id, membership=member, client=client)
    return client


@transaction.atomic
def set_assignment(user, firm_id, client_id, member_id, *, grant):
    actor = manager(user, firm_id)
    client = get_object_or_404(Client, firm_id=actor.firm_id, pk=client_id)
    # Lock in a fixed order. Recheck the manager after waiting on another write.
    rows = Membership.objects.filter(
        firm_id=actor.firm_id, pk__in=[actor.pk, member_id], active=True, user__is_active=True
    ).order_by("pk").select_for_update(of=("self",))
    locked = {row.pk: row for row in rows}
    if actor.pk not in locked or member_id not in locked:
        raise Http404
    if locked[actor.pk].role not in MANAGERS or locked[actor.pk].user_id != user.pk:
        raise PermissionDenied
    target = locked[member_id]
    grants = Assignment.objects.filter(membership=target, firm_id=actor.firm_id)
    if grant:
        if target.role == Role.CLIENT and grants.exclude(client=client).exists():
            raise ValidationError("Remove the client user's existing assignment first.")
        Assignment.objects.get_or_create(membership=target, firm_id=actor.firm_id, client=client)
    else:
        grants.filter(client=client).delete()
