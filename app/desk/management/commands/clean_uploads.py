from django.core.management.base import BaseCommand

from desk.uploads import sweep


class Command(BaseCommand):
    help = "Remove unreferenced generated files older than one hour."

    def handle(self, *args, **options):
        self.stdout.write(f"Removed {sweep()} unreferenced files.")
