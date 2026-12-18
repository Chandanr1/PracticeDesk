"""Build transcription and source anchors. Offsets use Python Unicode code points."""
import re

from .layout import merge, original_box


def warn(result, code, anchor, message):
    result["warnings"].append({"code": code, "anchor": anchor, "message": message})


def add_page(result, rows, transform, method):
    number = len(result["pages"])+1
    page = {"page": number, "method": method, "transform": transform, "blocks": [], "text": ""}
    result["pages"].append(page)
    matrix = transform["to_original"]

    def anchor(span, start, end):
        return {"document_id": result["document_id"], "page": number, "start": start,
                "end": end, "box": original_box(span.box, matrix)}

    section = result["sections"][-1]["number"] if result["sections"] else None
    previous = None
    pieces = []
    pos = 0
    for row in rows:
        for s in row:
            if not s.text:
                warn(result, "illegible_mark", anchor(s, None, None),
                     "Unresolved ink or crossed-out mark. Inspect the source.")
        row = [s for s in row if s.text]
        if not row:
            continue
        full = merge(row, " | ")
        if pieces:
            pos += 1
        block_id = f"p{number}b{len(pieces)+1}"
        location = anchor(full, pos, pos+len(full.text))
        pieces.append(full.text)
        title = re.match(r"^(?:§\s*)?(\d{1,3}(?:\.\d+)+|\d{1,3}\.)\s+([A-Za-z].*)$", full.text)
        separated = previous is None or full.y - previous.y > previous.height * 1.65
        if title and len(row) == 1 and len(full.text) < 160 and (separated or "." in title[1].rstrip(".")):
            section = title[1].rstrip(".")
            result["sections"].append({"number": section, "title": title[2], "block": block_id,
                                       "anchor": location})
        block = {"id": block_id, "section": section, "text": full.text, "method": full.method,
                 "anchor": location, "confidence": full.confidence, "review": full.review, "cells": []}
        page["blocks"].append(block)
        previous = full
        for i, span in enumerate(row):
            if i:
                pos += 3
            ref = anchor(span, pos, pos + len(span.text))
            block["cells"].append({"raw": span.text, "value": " ".join(span.text.split()),
                                   "method": span.method, "confidence": span.confidence,
                                   "review": span.review, "anchor": ref,
                                   "x": round(span.x/transform["aligned_size"][0], 6)})
            if span.review:
                warn(result, "uncertain_text", ref, "Recognition is uncertain. Check the highlighted region.")
            pos += len(span.text)
    page["text"] = "\n".join(pieces)
