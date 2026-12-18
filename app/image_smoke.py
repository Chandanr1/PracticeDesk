"""Verify the packaged Django app and OCR stack without a database or secrets."""
import os
import secrets


def main():
    os.environ.update(
        DJANGO_SETTINGS_MODULE="config.settings",
        DJANGO_SECRET_KEY=secrets.token_urlsafe(32),
        DB_PASSWORD=secrets.token_urlsafe(32),
    )
    import django
    import psycopg

    django.setup()
    from django.conf import settings
    from django.core.management import call_command
    from django.template.loader import get_template

    from desk.extraction.ocr import model
    from desk.probes import render_and_read

    call_command("check")
    for template in ("base.html", "client.html", "style.css", "workspace.js", "folder.svg"):
        get_template(template)
    assert os.access(settings.MEDIA_ROOT, os.W_OK), "Scratch directory is not writable"
    assert psycopg.pq.version() > 0
    assert render_and_read().startswith(b"%PDF-"), "PDF and Tesseract round trip failed"
    model(settings.TESSDATA)
    print("Image smoke test passed", flush=True)


if __name__ == "__main__":
    main()
