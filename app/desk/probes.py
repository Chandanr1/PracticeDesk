"""A synthetic PDF round trip. No fixture, customer data or outbound request."""
import hashlib
import os
from datetime import timedelta
from io import BytesIO
from pathlib import Path

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from .access import MANAGERS
from . import storage
from .models import HealthJob, Membership


def check_path(job):
    return Path(settings.MEDIA_ROOT) / "checks" / f"{job.pk}.pdf"


def verify_file(job):
    try:
        with storage.read(check_path(job)) as file:
            return hashlib.file_digest(file, "sha256").hexdigest() == job.checksum
    except OSError:
        return False


def render_and_read():
    import pypdfium2 as pdfium
    import tesserocr
    from PIL import Image, ImageDraw, ImageFont

    text = "PRACTICE 123"
    page = Image.new("RGB", (600, 140), "white")
    ImageDraw.Draw(page).text((45, 25), text, font=ImageFont.load_default(size=66), fill="black")
    stream = BytesIO()
    page.save(stream, format="PDF", quality=95)
    pdf = stream.getvalue()
    with pdfium.PdfDocument(pdf) as document:
        image = document[0].render(scale=1.5).to_pil().copy()
    with tesserocr.PyTessBaseAPI(path=str(settings.TESSDATA), lang="eng",
                                 psm=tesserocr.PSM.SINGLE_LINE) as api:
        api.SetImage(image)
        if api.GetUTF8Text().strip() != text:
            raise ValueError("Synthetic OCR verification failed")
    return pdf


def process_one():
    now = timezone.now()
    # These short probes are disposable. Do not leave interrupted requests stuck.
    HealthJob.objects.filter(state="running", started_at__lt=now - timedelta(minutes=2)).update(
        state="failed", completed_at=now, error_code="interrupted")
    with transaction.atomic():
        job = (HealthJob.objects.select_for_update(skip_locked=True)
               .filter(state="queued").order_by("queued_at", "pk").first())
        if not job:
            return False
        job.state = HealthJob.State.RUNNING
        job.started_at = timezone.now()
        job.save(update_fields=["state", "started_at"])

    stage = "access"
    checksum = ""
    try:
        if not Membership.objects.filter(pk=job.membership_id, role__in=MANAGERS,
                                         active=True, user__is_active=True).exists():
            raise PermissionError
        stage = "render_or_ocr"
        pdf = render_and_read()
        stage = "storage"
        path = check_path(job)
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        temp = path.with_suffix(".tmp")
        with temp.open("wb") as file:
            file.write(pdf)
            file.flush()
            os.fsync(file.fileno())
        os.replace(temp, path)
        storage.store(path, "application/pdf")
        if settings.SUPABASE_URL:
            path.unlink()
        checksum = hashlib.sha256(pdf).hexdigest()
        job.checksum = checksum
        if not verify_file(job):
            raise OSError
    except Exception:
        state = HealthJob.State.FAILED
        checksum = ""
    else:
        state = HealthJob.State.COMPLETED
        stage = ""
    HealthJob.objects.filter(pk=job.pk, state="running").update(
        state=state, completed_at=timezone.now(), checksum=checksum, error_code=stage)
    return True
