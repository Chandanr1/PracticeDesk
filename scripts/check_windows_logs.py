"""Regression check for client names in the native launcher's PostgreSQL logs."""
import os
import secrets
import sys
import time
from pathlib import Path

import django

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "app"))
os.environ["DJANGO_SETTINGS_MODULE"] = "config.settings"
django.setup()

from django.conf import settings
from django.db import IntegrityError, connection, transaction


def check():
    db = settings.DATABASES["default"]
    if settings.PUBLIC_HOST or (db["HOST"], str(db["PORT"])) != ("127.0.0.1", "55432"):
        sys.exit("Run only on the Windows quickstart stack.")
    log = ROOT / "data/postgres.log"
    offset = log.stat().st_size
    marker = "test-" + secrets.token_hex(12)
    with connection.cursor() as cursor:
        cursor.execute("CREATE TEMP TABLE desk_log_probe (name text UNIQUE)")
        try:
            with transaction.atomic():
                cursor.execute("INSERT INTO desk_log_probe VALUES (%s), (%s)", (marker, marker))
        except IntegrityError as exc:
            if getattr(exc.__cause__, "sqlstate", None) != "23505":
                raise
        else:
            sys.exit("Expected a duplicate-key error.")
    # Require a positive control so an empty or unrelated log cannot pass.
    for _ in range(40):
        time.sleep(0.1)
        with log.open("rb") as stream:
            stream.seek(offset)
            tail = stream.read()
        if marker.encode() in tail:
            sys.exit("FAIL synthetic value visible in database logs.")
        if b"desk_log_probe_name_key" in tail:
            print("PASS database recorded the constraint without the synthetic name.")
            return
    sys.exit("Missing database log event. Check that the native stack is running.")


if __name__ == "__main__":
    check()
