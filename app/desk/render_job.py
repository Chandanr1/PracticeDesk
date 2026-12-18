"""Isolated native rendering subprocess. No database connection or public entry point."""
import hashlib
import json
import os
import sys
from pathlib import Path

from .extraction import ExtractionError, extract
from .extraction.pages import MAX_BYTES


def render(source, output, document_id, digest, models):
    def preview(n, image):
        with (output/f"{n}.png").open("xb") as stream:
            image.save(stream, format="PNG")
            stream.flush()
            os.fsync(stream.fileno())

    with source.open("rb") as stream:
        data = stream.read(MAX_BYTES+1)
    if hashlib.sha256(data).hexdigest() != digest:
        return "storage_integrity"
    result = extract(data, document_id, model_dir=models, preview=preview)
    (output/"result.json").write_text(json.dumps(result, allow_nan=False), encoding="utf8")
    return "ok"


if __name__ == "__main__":
    try:
        code = render(Path(sys.argv[1]), Path(sys.argv[2]), *sys.argv[3:])
    except ExtractionError as exc:
        code = str(exc)
    except OSError:
        code = "storage_error"
    except Exception:
        code = "extract_error"
    print(code)
