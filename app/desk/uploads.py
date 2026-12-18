"""Private originals. Client UUIDs are globally unique and bind the owning firm."""
import hashlib
import os
import re
import time
import uuid
from pathlib import Path

from django.conf import settings
from django.db import transaction
from django.http import JsonResponse

from .access import client_scope, current_member
from . import storage
from .models import Client, Document, Job, JobEvent, Membership

MAX_BYTES = 20*1024**2
BATCH_BYTES = 100*1024**2
SIGNATURES = {b"%PDF-": "pdf", b"\x89PNG\r\n\x1a\n": "png", b"\xff\xd8\xff": "jpeg"}


class UploadLimit:
    """Reject excessive declared bodies before CSRF triggers multipart parsing."""
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.method == "POST" and request.path_info.endswith("/uploads/"):
            try:
                size = int(request.META.get("CONTENT_LENGTH") or 0)
            except ValueError:
                return JsonResponse({"error": "invalid_length"}, status=400)
            if size > BATCH_BYTES + 2*1024**2:
                return JsonResponse({"error": "batch_limit"}, status=413)
        return self.get_response(request)


def directory(client_id):
    return Path(settings.MEDIA_ROOT) / "documents" / str(client_id)


def original(doc):
    return directory(doc.client_id) / f"{doc.pk}.blob"


def event(job):
    JobEvent.objects.create(job=job, state=job.state, stage=job.stage, attempt=job.attempt, error=job.error)


def receive(scope, upload):
    if not upload.size or upload.size > MAX_BYTES:
        return {"error": "empty" if not upload.size else "size_limit"}
    doc = Document(client=scope.client, uploader=scope.member, size=0,
                   name="".join(c for c in upload.name if c.isprintable())[:255] or "Document")
    path = original(doc)
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    digest = hashlib.sha256()
    with path.open("xb") as stream:
        for part in upload.chunks():
            doc.size += len(part)
            if doc.size > MAX_BYTES:
                break
            digest.update(part)
            stream.write(part)
        stream.flush()
        os.fsync(stream.fileno())
    with path.open("rb") as source:
        prefix = source.read(8)
    doc.kind = next((kind for sig, kind in SIGNATURES.items() if prefix.startswith(sig)), None)
    doc.digest = digest.hexdigest()
    if not doc.kind or doc.size != upload.size:
        result = {"error": "unsupported_format" if not doc.kind else "size_limit"}
    else:
        try:
            storage.store(path, {"pdf": "application/pdf", "png": "image/png", "jpeg": "image/jpeg"}[doc.kind])
            result = accept(scope, doc)
        finally:
            if settings.SUPABASE_URL:
                path.unlink(missing_ok=True)
        if not result.get("created"):
            storage.discard(path)
    # Unknown commit outcome or interrupted streams are left for the guarded sweeper.
    if not result.get("created"):
        path.unlink(missing_ok=True)
    return result


@transaction.atomic
def accept(scope, doc):
    member = current_member(scope.member.user, scope.client.firm_id, lock=True)
    Client.objects.select_for_update().get(pk=doc.client_id, firm_id=member.firm_id)
    client_scope(member.user, member.firm_id, doc.client_id, "upload")
    docs = Document.objects.filter(client_id=doc.client_id, client__firm_id=member.firm_id)
    existing = docs.filter(digest=doc.digest).select_related("job").first()
    if existing:
        if member.role == Membership.Role.CLIENT and existing.uploader_id != member.pk:
            return {"duplicate": True}
        job = existing.job
    else:
        quota = docs.exclude(job__state="failed", job__due=None)
        if doc.kind == "pdf" and quota.filter(kind="pdf").count() >= 50:
            return {"error": "pdf_quota"}
        if doc.kind != "pdf" and quota.exclude(kind="pdf").count() >= 50:
            return {"error": "image_quota"}
        if not original(doc).is_file():
            raise OSError
        doc.save(force_insert=True)
        job = Job.objects.create(document=doc)
        event(job)
    return {"created": not existing, "duplicate": bool(existing), "document_id": job.document_id,
            "job_id": job.pk, "state": job.state, "stage": job.stage}


def sweep():
    """Delete only old generated files, never a live original or current attempt."""
    root = Path(settings.MEDIA_ROOT) / "documents"
    removed = 0
    if not root.is_dir():
        return removed
    cutoff = time.time()-3600
    for folder in root.iterdir():
        if folder.is_symlink() or not folder.is_dir() or not re.fullmatch("[0-9a-f-]{36}", folder.name):
            continue
        try:
            client_id = uuid.UUID(folder.name)
        except ValueError:
            continue
        for path in folder.iterdir():
            try:
                if path.is_symlink() or path.stat().st_mtime > cutoff:
                    continue
                key = uuid.UUID(path.stem)
                if str(key) != path.stem:
                    continue
                with transaction.atomic():
                    if not Client.objects.select_for_update().filter(pk=client_id).exists():
                        continue
                    if path.suffix == ".blob" and not Document.objects.filter(pk=key, client_id=client_id).exists():
                        path.unlink(missing_ok=True)
                        removed += 1
                    elif not path.suffix and path.is_dir():
                        jobs = Job.objects.filter(document__client_id=client_id)
                        if jobs.filter(token=key).exists() or jobs.filter(active_id=key).exists():
                            continue
                        for item in path.iterdir():
                            if re.fullmatch(r"\d+\.png|result\.json", item.name) and not item.is_symlink():
                                item.unlink(missing_ok=True)
                                removed += 1
                        path.rmdir()
            except (ValueError, OSError):
                continue
    return removed
