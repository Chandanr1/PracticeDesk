import os
import time
from pathlib import Path

from django.core.management.base import BaseCommand
from django.db import DatabaseError, close_old_connections, connection

from desk.probes import process_one
from desk.jobs import process_document


class Command(BaseCommand):
    help = "Process queued document jobs and health checks."

    def add_arguments(self, parser):
        parser.add_argument("--once", action="store_true", help="Claim at most one job and exit.")

    def handle(self, *args, **options):
        self.stdout.write("Worker ready")
        heartbeat = os.getenv("WORKER_HEARTBEAT")
        while True:
            try:
                with connection.cursor() as cursor:
                    cursor.execute("SET statement_timeout = '30s'")
                worked = process_one()
                if not worked or not options["once"]:
                    worked = process_document() or worked
            except DatabaseError:
                if options["once"]:
                    raise
                connection.close()
                self.stderr.write("Database unavailable. Reconnecting.")
                time.sleep(3)
                continue
            if options["once"]:
                return
            close_old_connections()
            if heartbeat:
                Path(heartbeat).touch()
            if not worked:
                time.sleep(1)
