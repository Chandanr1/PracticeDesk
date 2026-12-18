"""Durable leases. Only short state transitions and individual index batches hold locks."""
import json
import os
import re
import shutil
import subprocess
import sys
import time
import uuid
from datetime import timedelta
from pathlib import Path

from django.conf import settings
from django.core.exceptions import PermissionDenied
from django.db import DatabaseError, transaction
from django.db.models import Exists, F, OuterRef, Subquery
from django.http import Http404
from django.utils import timezone

from .access import client_scope, current_member
from . import storage
from .extraction import ExtractionError, validate
from .models import Chunk, Client, Job, Revision
from .passages import passages
from .uploads import directory, event, original

LEASE = 90
BACKOFF = (10, 60)
MAX_ATTEMPTS = len(BACKOFF)+1
PAGE_SECONDS = 45
DOCUMENT_SECONDS = 300
INDEX_SECONDS = 60


class LostLease(Exception):
    pass


class Failure(Exception):
    def __init__(self, code, transient=True):
        self.code = code
        self.transient = transient


def authorize(doc):
    member = doc.uploader
    if doc.client.firm_id != member.firm_id:
        raise PermissionDenied
    current_member(member.user, member.firm_id, lock=True)
    scope = client_scope(member.user, member.firm_id, doc.client_id, "upload")
    if scope.member.pk != member.pk:
        raise PermissionDenied


def fail_locked(job, code, transient):
    job.state, job.error = "failed", code
    job.finished_at = timezone.now()
    job.due = None
    if transient and job.attempt < MAX_ATTEMPTS:
        job.due = job.finished_at + timedelta(seconds=BACKOFF[job.attempt-1])
    token = job.token
    job.token = job.expires = None
    job.save()
    event(job)
    Revision.objects.filter(pk=token, document=job.document_id).delete()


@transaction.atomic
def claim():
    now = timezone.now()
    locked = Job.objects.select_for_update(skip_locked=True, of=("self",))
    abandoned = locked.filter(state="processing", expires__lte=now).order_by("expires").first()
    if abandoned:
        fail_locked(abandoned, "lease_expired", True)
    # Prefer the practice least recently served. Competing pollers skip a locked firm.
    same_firm = Job.objects.filter(document__client__firm_id=OuterRef("document__client__firm_id"))
    last = same_firm.exclude(started_at=None).order_by("-started_at").values("started_at")[:1]
    eligible = (Job.objects.filter(state__in=["queued", "failed"], due__lte=now, attempt__lt=MAX_ATTEMPTS)
                .filter(~Exists(same_firm.filter(state="processing")))
                .annotate(last=Subquery(last)).order_by(F("last").asc(nulls_first=True), "due", "pk")
                .select_related("document__client__firm", "document__uploader__user"))
    job = eligible.select_for_update(skip_locked=True, of=("self", "document__client__firm")).first()
    if not job:
        return None
    if Job.objects.filter(document__client__firm=job.document.client.firm, state="processing").exists():
        return None
    job.attempt += 1
    job.started_at = now
    job.finished_at = job.due = None
    job.state, job.stage, job.error = "processing", "extract", ""
    job.token = uuid.uuid4()
    job.expires = now + timedelta(seconds=LEASE)
    try:
        authorize(job.document)
    except (Http404, PermissionDenied):
        fail_locked(job, "access_revoked", False)
        return None
    job.save()
    event(job)
    return job


def owned(work):
    job = Job.objects.select_for_update().get(pk=work.pk)
    if (job.state != "processing" or job.token != work.token or job.expires <= timezone.now()
            or job.document_id != work.document_id):
        raise LostLease
    return job


@transaction.atomic
def renew(work):
    job = owned(work)
    authorize(job.document)
    job.expires = timezone.now()+timedelta(seconds=LEASE)
    job.save(update_fields=["expires"])
    if path := os.getenv("WORKER_HEARTBEAT"):
        Path(path).touch()


def render(work, folder):
    doc = work.document
    folder.mkdir(mode=0o700, parents=True)
    source = original(doc)
    if settings.SUPABASE_URL:
        source = folder/"source.blob"
        with storage.read(original(doc)) as stream:
            source.write_bytes(stream.read())
        renew(work)
    command = [sys.executable, "-m", "desk.render_job", str(source), str(folder),
               str(doc.pk), doc.digest, str(settings.TESSDATA)]
    start = page_start = renewed = time.monotonic()
    page = 1
    # The renderer has no need for web or database credentials.
    env = {key: os.environ[key] for key in ("PATH", "SYSTEMROOT", "TMP", "TEMP", "LANG",
                                           "LD_LIBRARY_PATH", "WINDIR") if key in os.environ}
    env.update(OMP_THREAD_LIMIT="1", OPENBLAS_NUM_THREADS="1", PYTHONDONTWRITEBYTECODE="1")
    with subprocess.Popen(command, cwd=settings.BASE_DIR, env=env, stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL) as child:
        try:
            while child.poll() is None:
                now = time.monotonic()
                if (folder/f"{page}.png").is_file():
                    page += 1
                    page_start = now
                if now-start > DOCUMENT_SECONDS or now-page_start > PAGE_SECONDS:
                    raise Failure("extract_timeout")
                if now-renewed >= 15:
                    renew(work)
                    renewed = now
                try:
                    child.wait(timeout=.5)
                except subprocess.TimeoutExpired:
                    pass
            if time.monotonic()-start > DOCUMENT_SECONDS or time.monotonic()-page_start > PAGE_SECONDS:
                raise Failure("extract_timeout")
            code = child.stdout.read().strip().decode("ascii", errors="ignore")
        finally:
            if child.poll() is None:
                child.kill()
                child.wait()
    if child.returncode or not re.fullmatch("[a-z_]{1,48}", code):
        raise Failure("extract_crash")
    if code != "ok":
        raise Failure(code, code in {"storage_error", "ocr_unavailable", "extract_error"})
    data = (folder/"result.json").read_text(encoding="utf8")
    (folder/"result.json").unlink()
    result = json.loads(data)
    validate(result)
    if result["document_id"] != str(doc.pk):
        raise Failure("wrong_document", False)
    return result


def write_batch(work, batch):
    with transaction.atomic():
        owned(work)
        Chunk.objects.bulk_create(batch)


def stage(work, result):
    start = time.monotonic()
    with transaction.atomic():
        job = owned(work)
        authorize(job.document)
        job.stage = "index"
        job.expires = timezone.now()+timedelta(seconds=LEASE)
        job.save()
        event(job)
    with transaction.atomic():
        owned(work)
        Revision.objects.create(pk=work.token, document_id=work.document_id, result=result)
    batch = []
    count = 0
    enriched = dict(passages(result))
    for page in result["pages"]:
        for block in page["blocks"]:
            count += 1
            terms, meta = enriched[block["id"]]
            batch.append(Chunk(revision_id=work.token, ordinal=count, page=page["page"],
                               terms=terms, meta=meta,
                               section=block["section"], anchor=dict(block["anchor"], block=block["id"]),
                               passage=block["text"]))
        if len(batch) >= 200 or page["page"] == len(result["pages"]):
            if time.monotonic()-start > INDEX_SECONDS:
                raise Failure("index_timeout")
            write_batch(work, batch)
            batch = []
    if time.monotonic()-start > INDEX_SECONDS:
        raise Failure("index_timeout")


@transaction.atomic
def publish(work, result, folder):
    job = owned(work)
    if job.stage != "index":
        raise LostLease
    authorize(job.document)
    client = Client.objects.select_for_update().get(pk=job.document.client_id)
    revision = Revision.objects.only("id").get(pk=work.token, document_id=job.document_id)
    enriched = dict(passages(result))
    expected = [(page["page"], b["text"], b["section"], dict(b["anchor"], block=b["id"]), *enriched[b["id"]])
                for page in result["pages"] for b in page["blocks"]]
    observed = revision.chunk_set.order_by("ordinal").values_list(
        "page", "passage", "section", "anchor", "terms", "meta")
    if (not expected or list(observed) != expected or
            any(not (folder/f"{page['page']}.png").stat().st_size for page in result["pages"])):
        raise Failure("incomplete_index")
    if job.expires <= timezone.now():
        raise LostLease
    job.active = revision
    job.state, job.finished_at = "ready", timezone.now()
    job.expires = job.token = None
    job.save()
    event(job)
    Client.objects.filter(pk=client.pk).update(index_version=F("index_version")+1)


def process(work):
    folder = directory(work.document.client_id)/str(work.token)
    try:
        result = render(work, folder)
        if settings.SUPABASE_URL:
            for page in result["pages"]:
                renew(work)
                storage.store(folder/f"{page['page']}.png", "image/png")
        stage(work, result)
        publish(work, result, folder)
        return
    except LostLease:
        return
    except (PermissionDenied, Http404):
        failure = Failure("access_revoked", False)
    except Failure as exc:
        failure = exc
    except ExtractionError:
        failure = Failure("invalid_schema", False)
    except OSError:
        failure = Failure("storage_error")
    except DatabaseError:
        failure = Failure("database_error")
    except Exception:
        failure = Failure("processing_error")
    finally:
        if settings.SUPABASE_URL:
            # Attempt UUID isolates this worker's disposable files.
            shutil.rmtree(folder, ignore_errors=True)
    try:
        with transaction.atomic():
            fail_locked(owned(work), failure.code, failure.transient)
    except LostLease:
        pass


def process_document():
    work = claim()
    if work:
        process(work)
    return bool(work)
