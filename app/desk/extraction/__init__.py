"""Local extraction. Only pass bytes already authorized for processing."""
from pathlib import Path

import pypdfium2 as pdf
from PIL import Image

from .blocks import add_page
from .invoice import invoice
from .pages import ExtractionError, analyze, sources
from .schema import VERSION, validate
from .tables import tables


def extract(data, document_id, *, model_dir=None, preview=None):
    """Return a validated JSON-compatible dict. No file lookup by document ID or name."""
    if model_dir is None:
        from django.conf import settings
        model_dir = settings.TESSDATA
    result = {"schema": VERSION, "document_id": str(document_id), "pages": [], "tables": [],
              "sections": [], "warnings": []}
    try:
        for source in sources(data):
            rows, transform, route = analyze(source, Path(model_dir))
            add_page(result, rows, transform, route)
            if preview:
                preview(len(result["pages"]), source[0])
        tables(result)
        invoice(result)
        validate(result)
    except ExtractionError:
        raise
    except (Image.DecompressionBombError, pdf.PdfiumError, OSError, EOFError) as exc:
        raise ExtractionError("unreadable_document") from exc
    except ValueError as exc:
        raise ExtractionError("invalid_extraction") from exc
    return result
