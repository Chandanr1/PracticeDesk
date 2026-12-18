"""Independent questions with private history, live authorization and validated evidence."""
import time
import uuid
from io import BytesIO

from django.contrib.auth.decorators import login_required
from django.core.cache import cache
from django.db import transaction
from django.db.models import F, Q
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404
from django.urls import path, reverse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_POST
from PIL import Image

from . import retrieval
from . import storage
from .access import client_scope, current_member
from .answers import answer
from .models import Assignment, Client, Document, Membership, Revision, Turn
from .uploads import directory


def authorized(user, firm_id, client_id, action, lock=False):
    if lock:
        current_member(user, firm_id, lock=True)
        get_object_or_404(Client.objects.select_for_update(), pk=client_id, firm_id=firm_id)
    scope = client_scope(user, firm_id, client_id, action)
    grant = get_object_or_404(Assignment, membership=scope.member, firm_id=firm_id, client_id=client_id)
    return scope, grant


def corpus(scope, selected):
    docs = Document.objects.filter(client_id=scope.client.pk, client__firm_id=scope.member.firm_id)
    if selected != "all":
        try:
            key = uuid.UUID(selected)
        except (ValueError, TypeError, AttributeError):
            raise Http404
        if scope.member.role == Membership.Role.CLIENT:
            docs = docs.filter(uploader=scope.member)
        get_object_or_404(docs, pk=key)
        docs = docs.filter(pk=key)
    return docs.filter(job__state="ready", job__active__document_id=F("pk"))


def snapshot(scope, grant, selected, question):
    docs = corpus(scope, selected)
    versions = tuple(docs.order_by("pk").values_list("pk", "job__active_id"))
    return docs, versions, retrieval.key(scope, grant.pk, selected, question)


def evidence(rows):
    """Retrieve only cited pages. Match IDs, boxes, offsets, quote and raw fields."""
    pages = {}
    checked = {}
    for row in rows:
        key = row.revision_id, row.page
        if key not in pages:
            pages[key] = Revision.objects.values_list(f"result__pages__{row.page-1}", flat=True).get(
                pk=row.revision_id, document_id=row.revision.document_id)
        page = pages[key]
        blocks = {b["id"]: b for b in page["blocks"]}
        refs = [blocks.get(k) for k in row.meta["blocks"]]
        if not all(refs) or not refs or page["page"] != row.page:
            raise Http404
        start, end = refs[0]["anchor"]["start"], refs[-1]["anchor"]["end"]
        quote = page["text"][start:end]
        if (quote != row.meta["quote"] or quote != "\n".join(b["text"] for b in refs)
                or row.anchor != dict(refs[0]["anchor"], block=refs[0]["id"])
                or any(b["anchor"]["page"] != row.page or
                       b["anchor"]["document_id"] != str(row.revision.document_id) for b in refs)
                or (row.meta["description"] and row.meta["description"] not in quote)
                or any(raw not in quote for raw in row.meta["fields"].values())):
            raise Http404
        boxes = [b["anchor"]["box"] for b in refs]
        box = [fn(b[i] for b in boxes) for i, fn in enumerate((min, min, max, max))]
        checked[row.pk] = dict(id=row.pk, document=str(row.revision.document_id),
                               name=row.revision.document.name, revision=str(row.revision_id),
                               page=row.page, section=row.section, context=row.meta["context"],
                               quote=quote, box=box, block=row.anchor["block"])
    return checked


def present(scope, turn, docs):
    ids = {i for item in turn.claims for i in item["ids"]}
    rows = retrieval.passages(docs).filter(pk__in=ids)
    verified = evidence(rows)
    if set(verified) != ids:
        raise Http404
    args = [scope.member.firm_id, scope.client.pk]
    for ref in verified.values():
        ref["url"] = reverse("citation", args=[*args, turn.pk, ref["id"]])
        if scope.member.role != Membership.Role.CLIENT:
            ref["extraction"] = reverse("extraction", args=[*args, ref["document"], ref["revision"]])
            ref["url"] = reverse("page", args=[*args, ref["document"], ref["revision"], ref["page"]])
            ref["url"] += "?block="+ref["block"]
    return dict(id=turn.pk, question=turn.question, created=turn.created, version=turn.version,
                document=turn.document_id or "all", claims=[
                    dict(text=item["text"], citations=[verified[i] for i in item["ids"]])
                    for item in turn.claims])


@never_cache
@login_required
@require_POST
def chat(request, firm_id, client_id):
    started = time.perf_counter()
    question = request.POST.get("question", "").strip()
    selected = request.POST.get("document")
    for _ in range(3):
        scope, grant = authorized(request.user, firm_id, client_id, "chat")
        if (not question or len(question) > 600 or "\0" in question or not selected
                or len(request.POST.getlist("document")) != 1):
            return JsonResponse({"error": "Choose a scope and enter a question up to 600 characters."}, status=400)
        docs, versions, key = snapshot(scope, grant, selected, question)
        if selected != "all" and not versions:
            return JsonResponse({"error": "Selected document is not Ready."}, status=409)
        ranked, state = retrieval.retrieve(docs, question, key)
        if ranked is None:
            continue
        claims = answer(docs, ranked, question)
        # Publication takes the same client lock. Restart if the snapshot changed
        # while ranking, including an empty result becoming answerable.
        with transaction.atomic():
            current, access = authorized(request.user, firm_id, client_id, "chat", lock=True)
            fresh, current_versions, fresh_key = snapshot(current, access, selected, question)
            if grant.pk != access.pk or scope.member.role != current.member.role:
                raise Http404
            if (versions, key) != (current_versions, fresh_key):
                continue
            turn = Turn(assignment=access, document_id=None if selected == "all" else versions[0][0],
                        question=question, claims=claims, version=current.client.index_version)
            result = present(current, turn, fresh)
            turn.save(force_insert=True)
            if state == "MISS":
                cache.set(key, [row.pk for row in ranked], timeout=120)
            pending = Document.objects.filter(client=current.client).filter(
                Q(job__state__in=["queued", "processing"]) | Q(job__state="failed", job__due__isnull=False))
            if current.member.role == Membership.Role.CLIENT:
                pending = pending.filter(uploader=current.member)
            result.update(cache=state, elapsed_ms=round((time.perf_counter()-started)*1000, 2),
                          pending=pending.count(), ready=len(versions))
            return JsonResponse(result)
    return JsonResponse({"error": "The index changed while searching. Please ask again."}, status=409)


@never_cache
@login_required
@require_GET
def history(request, firm_id, client_id, turn_id=None):
    scope, grant = authorized(request.user, firm_id, client_id, "own_history")
    turns = Turn.objects.filter(assignment=grant).order_by("-created")
    if turn_id:
        turn = get_object_or_404(turns, pk=turn_id)
        docs = corpus(scope, str(turn.document_id or "all"))
        return JsonResponse(present(scope, turn, docs))
    return JsonResponse({"items": [dict(question=t.question, version=t.version, created=t.created,
                                        url=reverse("turn", args=[firm_id, client_id, t.pk]))
                                   for t in turns[:20]]})


@never_cache
@login_required
@require_GET
def citation(request, firm_id, client_id, turn_id, chunk_id):
    scope, grant = authorized(request.user, firm_id, client_id, "own_evidence")
    turn = get_object_or_404(Turn, assignment=grant, pk=turn_id)
    if not any(chunk_id in claim["ids"] for claim in turn.claims):
        raise Http404
    docs = corpus(scope, str(turn.document_id or "all"))
    row = get_object_or_404(retrieval.passages(docs), pk=chunk_id)
    ref = evidence([row])[chunk_id]
    try:
        path = directory(client_id)/ref["revision"]/f"{row.page}.png"
        with storage.read(path) as stream, Image.open(stream) as image:
            left, top, right, bottom = ref["box"]
            box = (max(0, int(left*image.width)-3), max(0, int(top*image.height)-3),
                   min(image.width, int(right*image.width)+4), min(image.height, int(bottom*image.height)+4))
            data = BytesIO()
            image.crop(box).save(data, format="PNG")
    except OSError:
        raise Http404
    return HttpResponse(data.getvalue(), content_type="image/png")


urlpatterns = [
    path("chat/", chat, name="chat"),
    path("conversations/", history, name="history"),
    path("conversations/<uuid:turn_id>/", history, name="turn"),
    path("conversations/<uuid:turn_id>/citations/<int:chunk_id>/", citation, name="citation"),
]
