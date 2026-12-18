"""Session-authorized upload, inspection and initial keyword search."""
from django.contrib.auth.decorators import login_required
from django.contrib.postgres.search import SearchQuery, SearchVector
from django.db import transaction
from django.db.models import F
from django.http import FileResponse, Http404, JsonResponse
from django.shortcuts import get_object_or_404, render
from django.urls import path, reverse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_POST

from .access import client_scope
from . import storage
from .models import Chunk, Document, Job, Membership
from .uploads import BATCH_BYTES, directory, event, receive


def visible(scope):
    docs = Document.objects.filter(client=scope.client, client__firm_id=scope.member.firm_id)
    if scope.member.role == Membership.Role.CLIENT:
        return docs.filter(uploader=scope.member)
    return scope.children(docs)


@never_cache
@login_required
@require_POST
def upload(request, firm_id, client_id):
    scope = client_scope(request.user, firm_id, client_id, "upload")
    files = request.FILES.getlist("files") + request.FILES.getlist("files[]")
    if not files:
        return JsonResponse({"error": "missing_files"}, status=400)
    entries = []
    remaining = BATCH_BYTES
    for i, file in enumerate(files):
        if i >= 50 or file.size > remaining:
            item = {"error": "batch_limit"}
        else:
            remaining -= file.size
            try:
                item = receive(scope, file)
            except OSError:
                item = {"error": "storage_error"}
        entries.append({"position": i+1, **item})
    return JsonResponse({"files": entries}, status=202 if any(e.get("created") for e in entries) else 200)


def status_data(job):
    return dict(job_id=job.pk, document_id=job.document_id, state=job.state, stage=job.stage,
                attempt=job.attempt, queued_at=job.queued_at, started_at=job.started_at,
                finished_at=job.finished_at, error=job.error, revision=job.active_id,
                retry_at=job.due if job.state == "failed" else None,
                history=list(job.events.order_by("pk").values("at", "state", "stage", "attempt", "error")))


@never_cache
@login_required
@require_GET
def status(request, firm_id, client_id, job_id):
    scope = client_scope(request.user, firm_id, client_id, "own_status")
    doc = get_object_or_404(visible(scope).select_related("job"), job__pk=job_id)
    return JsonResponse(status_data(doc.job))


@never_cache
@login_required
@require_POST
@transaction.atomic
def retry(request, firm_id, client_id, job_id):
    scope = client_scope(request.user, firm_id, client_id, "retry")
    job = get_object_or_404(Job.objects.select_for_update(), pk=job_id, document__in=visible(scope))
    if job.state != "failed" or job.due is None:
        return JsonResponse({"error": "not_retryable"}, status=409)
    job.state, job.due, job.finished_at, job.error = "queued", timezone.now(), None, ""
    job.stage = "extract"
    job.save()
    event(job)
    return JsonResponse(status_data(job), status=202)


def published(scope, document_id, revision_id):
    docs = visible(scope).select_related("job__active")
    return get_object_or_404(docs, pk=document_id, job__active_id=revision_id,
                             job__active__document_id=document_id, job__state="ready")


@never_cache
@login_required
@require_GET
def extraction(request, firm_id, client_id, document_id, revision_id):
    scope = client_scope(request.user, firm_id, client_id, "export")
    doc = published(scope, document_id, revision_id)
    return JsonResponse({"revision": revision_id, "extraction": doc.job.active.result})


@never_cache
@login_required
@require_GET
def page(request, firm_id, client_id, document_id, revision_id, number, image=False):
    scope = client_scope(request.user, firm_id, client_id, "evidence")
    doc = published(scope, document_id, revision_id)
    result = doc.job.active.result
    size = len(result["pages"])
    if not 1 <= number <= size:
        raise Http404
    if image:
        try:
            stream = storage.read(directory(client_id)/str(revision_id)/f"{number}.png")
        except OSError:
            raise Http404
        return FileResponse(stream, content_type="image/png")
    current = result["pages"][number-1]
    focus = request.GET.get("block")
    if focus and not any(b["id"] == focus for b in current["blocks"]):
        raise Http404
    return render(request, "page.html", dict(member=scope.member, client=scope.client, doc=doc,
                  revision=revision_id, page=current, focus=focus, pages=range(1, size+1),
                  warnings=[w for w in result["warnings"] if w["anchor"]["page"] == number]))


@never_cache
@login_required
@require_POST
def search(request, firm_id, client_id):
    scope = client_scope(request.user, firm_id, client_id, "browse")
    text = request.POST.get("q", "").strip()
    if not 1 <= len(text) <= 180:
        return JsonResponse({"error": "invalid_query"}, status=400)
    docs = visible(scope).filter(job__state="ready")
    chunks = Chunk.objects.filter(revision__document__in=docs,
                                  revision_id=F("revision__document__job__active_id"))
    hits = (chunks.annotate(keyword_vector=SearchVector("passage", config="simple"))
            .filter(keyword_vector=SearchQuery(text, config="simple"))
            .select_related("revision__document").defer("revision__result")
            .order_by("revision_id", "ordinal")[:30])
    results = []
    for hit in hits:
        doc = hit.revision.document
        url = reverse("page", args=[firm_id, client_id, doc.pk, hit.revision_id, hit.page])
        results.append(dict(document_id=doc.pk, name=doc.name, revision=hit.revision_id, page=hit.page,
                            section=hit.section, passage=hit.passage, anchor=hit.anchor,
                            extraction=reverse("extraction", args=[firm_id, client_id, doc.pk, hit.revision_id]),
                            url=url+"?block="+hit.anchor["block"]))
    return JsonResponse({"hits": results})


prefix = "documents/<uuid:document_id>/<uuid:revision_id>/"
urlpatterns = [
    path("uploads/", upload, name="upload"),
    path("jobs/<uuid:job_id>/", status, name="status"),
    path("jobs/<uuid:job_id>/retry/", retry, name="retry"),
    path("search/", search, name="search"),
    path(prefix+"extraction/", extraction, name="extraction"),
    path(prefix+"pages/<int:number>/", page, name="page"),
    path(prefix+"pages/<int:number>/image/", page, {"image": True}, name="page_image"),
]
