"""Run from either the native environment or the shared Compose image."""
import os
import subprocess
import sys
from pathlib import Path

if __name__ == "__main__":
    os.chdir(Path(__file__).resolve().parent)
    from config.settings import BASE_DIR, MEDIA_ROOT, PUBLIC_HOST, SUPABASE_URL

    if PUBLIC_HOST or SUPABASE_URL:
        sys.exit("Run tests on a local stack, not the public database.")
    if MEDIA_ROOT.is_relative_to(BASE_DIR):
        sys.exit("Private storage must remain outside the app build context.")
    for path in BASE_DIR.rglob("*"):
        if path.is_symlink() or path.name in {"_private", "AGENTS.md", ".git", ".env", "storage"}:
            sys.exit("Unexpected private file or link under the app directory.")
    for args in (
        ["-m", "pip", "check"],
        ["manage.py", "check"],
        ["manage.py", "makemigrations", "--check", "--dry-run"],
        ["manage.py", "migrate", "--check"],
        ["manage.py", "test", "--noinput", "-v", "2"],
    ):
        subprocess.run([sys.executable, *args], check=True)
    print("PASS dependency, configuration, migration, account and worker checks")
