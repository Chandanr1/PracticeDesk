from django import forms
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView
from django.core.exceptions import ValidationError
from django.db import DatabaseError, IntegrityError, connection, transaction
from django.db.models import Func, IntegerField
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from . import access
from .accounts import SignInForm, SignupForm
from .models import Client, HealthJob
from .probes import verify_file


@never_cache
@require_GET
def health(request):
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
    except DatabaseError:
        return JsonResponse({"status": "unavailable"}, status=503)
    return JsonResponse({"status": "ok"})


class SignIn(LoginView):
    template_name = "auth.html"
    authentication_form = SignInForm
    redirect_authenticated_user = True


@never_cache
@require_http_methods(["GET", "POST"])
def signup(request):
    if request.user.is_authenticated:
        return redirect("workspace")
    form = SignupForm(request.POST if request.method == "POST" else None)
    if form.is_valid():
        try:
            user = form.create_practice()
        except IntegrityError:
            form.add_error(None, "Account creation failed. Check your username and try again.")
        else:
            login(request, user)
            return redirect("workspace")
    return render(request, "auth.html", {"form": form, "signup": True})


class ClientForm(forms.Form):
    name = forms.CharField(label="Client name", max_length=100)


class AssignmentForm(forms.Form):
    member_id = forms.IntegerField(min_value=1, max_value=2**63-1)
    change = forms.ChoiceField(choices=[("assign", "Assign"), ("remove", "Remove")])


def practice_context(member):
    return {"member": member, "can_manage": member.role in access.MANAGERS,
            "practices": access.memberships(member.user),
            "clients": access.assigned_clients(member)}


@never_cache
@login_required
@require_GET
def workspace(request, firm_id=None):
    if firm_id is None:
        memberships = list(access.memberships(request.user))
        if not memberships:
            raise Http404
        if len(memberships) > 1:
            return render(request, "firms.html", {"memberships": memberships})
        member = memberships[0]
    else:
        member = access.current_member(request.user, firm_id)
    context = practice_context(member)
    if context["can_manage"]:
        job = HealthJob.objects.filter(membership=member).order_by("-queued_at").first()
        context.update(job=job, pending=job and job.state in ("queued", "running"),
                       verified=job and job.state == "completed" and verify_file(job))
    return render(request, "workspace.html", context)


@never_cache
@login_required
@require_POST
@transaction.atomic
def queue_check(request, firm_id=None):
    member = access.manager(request.user, firm_id, lock=True)
    if not HealthJob.objects.filter(membership=member, state__in=["queued", "running"]).exists():
        HealthJob.objects.create(membership=member)
    return redirect("practice", firm_id) if firm_id else redirect("workspace")


@never_cache
@login_required
@require_GET
def client_workspace(request, firm_id, client_id):
    from .documents import visible
    scope = access.client_scope(request.user, firm_id, client_id, "open")
    docs = visible(scope).select_related("job").order_by("-job__queued_at")
    if scope.member.role != access.Role.CLIENT:
        # Return counts only. Fetch structured data on demand through the export policy.
        docs = docs.annotate(warning_count=Func(
            "job__active__result__warnings", function="jsonb_array_length", output_field=IntegerField()))
    for doc in docs:
        doc.failure_label = doc.job.error.replace("_", " ").capitalize()
    return render(request, "client.html", {**practice_context(scope.member), "client": scope.client,
                                            "documents": docs})


@never_cache
@login_required
@require_http_methods(["GET", "POST"])
def manage_clients(request, firm_id):
    actor = access.manager(request.user, firm_id)
    form = ClientForm(request.POST if request.method == "POST" else None)
    if form.is_valid():
        try:
            client = access.create_client(request.user, firm_id, form.cleaned_data["name"])
        except IntegrityError as exc:
            diag = getattr(exc.__cause__, "diag", None)
            if getattr(diag, "constraint_name", None) != "unique_client_name_in_firm":
                raise
            form.add_error("name", "This practice already has a client with that name.")
        else:
            return redirect("manage_access", firm_id, client.pk)
    return render(request, "manage.html", {
        "member": actor, "form": form, "managed": Client.objects.filter(firm_id=actor.firm_id),
    })


@never_cache
@login_required
@require_http_methods(["GET", "POST"])
def manage_access(request, firm_id, client_id):
    actor = access.manager(request.user, firm_id)
    client = get_object_or_404(Client, firm_id=actor.firm_id, pk=client_id)
    error = None
    if request.method == "POST":
        form = AssignmentForm(request.POST)
        if not form.is_valid():
            raise Http404
        try:
            access.set_assignment(request.user, firm_id, client_id, form.cleaned_data["member_id"],
                                  grant=form.cleaned_data["change"] == "assign")
        except ValidationError as exc:
            error = exc.messages[0]
        else:
            return redirect("manage_access", firm_id, client.pk)
    return render(request, "access.html", {
        "member": actor, "client": client, "roster": access.roster(actor, client),
        "can_open": access.assigned_clients(actor).filter(pk=client.pk).exists(), "error": error,
    }, status=409 if error else 200)
