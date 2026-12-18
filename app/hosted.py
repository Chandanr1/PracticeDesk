"""Run the web and worker processes together on one Render Free service."""
import os
import re
import signal
import subprocess
import sys
import time


def prepare():
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
    import django
    django.setup()
    from django.conf import settings
    from django.core.management import call_command
    from django.db import connection
    from desk.storage import check_bucket

    if not settings.SUPABASE_URL or not settings.PUBLIC_HOST:
        raise RuntimeError("Missing hosted settings")
    check_bucket()
    print("Private bucket confirmed", flush=True)
    with connection.cursor() as cursor:
        cursor.execute("CREATE SCHEMA IF NOT EXISTS practicedesk")
        cursor.execute("SELECT current_schema()")
        if cursor.fetchone()[0] != "practicedesk":
            raise RuntimeError("Invalid database schema")
    print("Session pooler connected", flush=True)
    call_command("migrate", interactive=False, verbosity=0)
    demo = os.environ.pop("DEMO_ACCOUNTS", "")
    if demo:
        from io import StringIO
        previous = sys.stdin
        try:
            sys.stdin = StringIO(demo)
            call_command("setup_demo")
        finally:
            sys.stdin = previous
    connection.close()
    print("Migrations applied", flush=True)


def run():
    children = []
    commit = os.getenv("RENDER_GIT_COMMIT", "")
    if re.fullmatch("[0-9a-f]{40}", commit):
        print("Web and worker image revision", commit, flush=True)

    def stop(*args):
        raise SystemExit(0)

    signal.signal(signal.SIGTERM, stop)
    try:
        children.append(subprocess.Popen([sys.executable, "manage.py", "worker"]))
        children.append(subprocess.Popen([
            "gunicorn", "--bind", "0.0.0.0:" + os.environ.get("PORT", "10000"),
            "--workers", "1", "--threads", "3", "--timeout", "120", "config.wsgi:application",
        ]))
        while all(child.poll() is None for child in children):
            time.sleep(1)
        raise SystemExit("Service process stopped")
    finally:
        for child in children:
            if child.poll() is None:
                child.terminate()
        for child in children:
            try:
                child.wait(timeout=8)
            except subprocess.TimeoutExpired:
                child.kill()


if __name__ == "__main__":
    try:
        prepare()
    except Exception as exc:
        sys.exit("Hosted startup failed. Check environment, storage and database. " + type(exc).__name__)
    if "--prepare-only" not in sys.argv:
        run()
