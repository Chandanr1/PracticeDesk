"""Private, offline evaluation. The web application never runs this command."""
import hashlib
import json
import tempfile
import time
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from desk.extraction import ExtractionError, extract
from desk.extraction.pages import MAX_BYTES
from desk.extraction.review import index, review


class Command(BaseCommand):
    help = "Evaluate approved PDF/PNG/JPEG files or directories. Writes a new private report."
    requires_system_checks = []

    def add_arguments(self, parser):
        parser.add_argument("inputs", type=Path, nargs="+")
        parser.add_argument("--expect-rejections", type=int, default=0)

    def handle(self, *args, **options):
        if settings.PUBLIC_HOST:
            raise CommandError("Only run local evaluation on a private development machine.")
        candidates = []
        for source in options["inputs"]:
            if source.is_symlink() or not source.exists():
                raise CommandError("Input unavailable.")
            if source.is_dir():
                candidates.extend(sorted(p for p in source.rglob("*") if p.is_file() and not p.is_symlink()
                                         and p.suffix.lower() in (".pdf", ".png", ".jpg", ".jpeg")))
            else:
                candidates.append(source)
        if not candidates:
            raise CommandError("No input documents.")
        root = settings.ROOT / "artifacts" / "extraction"
        if not root.resolve().is_relative_to(settings.ROOT) or root.resolve().is_relative_to(settings.BASE_DIR):
            raise CommandError("Invalid output directory.")
        root.mkdir(mode=0o700, parents=True, exist_ok=True)
        folder = Path(tempfile.mkdtemp(prefix="run-", dir=root))
        self.stdout.write(f"Private report directory {folder.relative_to(settings.ROOT)}")
        records = []
        failures = 0
        for number, path in enumerate(candidates, 1):
            started = time.monotonic()
            record = {"source": path.name, "pages": 0, "rows": 0, "warnings": 0}
            try:
                if path.stat().st_size > MAX_BYTES:
                    raise ExtractionError("size_limit")
                with path.open("rb") as stream:
                    data = stream.read(MAX_BYTES+1)
                digest = hashlib.sha256(data).hexdigest()
                key = f"{number:03}-{digest[:12]}"
                target = folder/key
                record.update(id=key, sha256=digest)
                with tempfile.TemporaryDirectory(dir=folder) as scratch:
                    temp = Path(scratch)

                    def capture(page, image):
                        image.save(temp/f"{page}.png")

                    doc = extract(data, key, preview=capture)
                    (temp/"result.json").write_text(json.dumps(doc, indent=2, ensure_ascii=False,
                                                             allow_nan=False), encoding="utf8")
                    review(temp, path.name, doc)
                    temp.rename(target)
                record.update(status="validated", pages=len(doc["pages"]), warnings=len(doc["warnings"]),
                              rows=sum(len(t["rows"]) for t in doc["tables"]))
            except ExtractionError as exc:
                record.update(status=str(exc))
                failures += 1
            record["seconds"] = round(time.monotonic()-started, 3)
            self.stdout.write(f'{number}/{len(candidates)} {record["status"]} - {record["pages"]} pages')
            records.append(record)
        index(folder, records)
        (folder/"manifest.json").write_text(json.dumps(records, indent=2), encoding="utf8")
        self.stdout.write(f"{len(records)-failures} validated, {failures} rejected")
        if failures != options["expect_rejections"]:
            raise CommandError("Unexpected rejection count. Inspect the private report.")
