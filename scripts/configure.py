"""Generate local credentials once. Does not print or overwrite them."""
import os
import secrets
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def configure():
    env = ROOT / ".env"
    if not env.exists():
        with os.fdopen(os.open(env, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as out:
            for name in ("DJANGO_SECRET_KEY", "DB_PASSWORD", "PG_ADMIN_PASSWORD"):
                out.write(f"{name}={secrets.token_urlsafe(48)}\n")
            out.write("PUBLIC_HOST=\n")
        print("Created .env with random local secrets.")


if __name__ == "__main__":
    configure()
