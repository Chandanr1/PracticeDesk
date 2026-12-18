"""Bootstrap a separate, non-superuser Django role in the dedicated cluster."""
import os

import psycopg
from psycopg import sql


def provision():
    if any(len(os.environ[name]) < 32 for name in ("PG_ADMIN_PASSWORD", "DB_PASSWORD")):
        raise ValueError("Generate database credentials using scripts/configure.py.")
    with psycopg.connect(
        dbname="postgres", user="postgres", password=os.environ["PG_ADMIN_PASSWORD"],
        host=os.getenv("DB_HOST", "127.0.0.1"), port=os.getenv("DB_PORT", "55432"),
        autocommit=True, connect_timeout=5,
    ) as conn:
        if not conn.execute("SELECT 1 FROM pg_roles WHERE rolname='desk'").fetchone():
            conn.execute(sql.SQL("CREATE ROLE desk LOGIN PASSWORD {}").format(
                sql.Literal(os.environ["DB_PASSWORD"])
            ))
        if not conn.execute("SELECT 1 FROM pg_database WHERE datname='practicedesk'").fetchone():
            conn.execute("CREATE DATABASE practicedesk OWNER desk")
        # Django creates its own temporary test database only on the local stack.
        if os.getenv("PUBLIC_HOST"):
            conn.execute("ALTER ROLE desk NOCREATEDB")
        else:
            conn.execute("ALTER ROLE desk CREATEDB")


if __name__ == "__main__":
    provision()
