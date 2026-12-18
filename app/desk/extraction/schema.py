"""Reject broken links, malformed coordinates, missing headers and inconsistent math."""
import json
import math
from decimal import Decimal

from .invoice import FIELDS, TOLERANCE
from .pages import ExtractionError
from .tables import MONEY, decimal_text

VERSION = "practicedesk.extraction/1"


def require(condition):
    if not condition:
        raise ExtractionError("invalid_schema")


def validate(doc):
    try:
        check(doc)
        json.dumps(doc, allow_nan=False)
    except ExtractionError:
        raise
    except (KeyError, IndexError, TypeError, ValueError, ArithmeticError) as exc:
        raise ExtractionError("invalid_schema") from exc


def check(doc):
    require(doc["schema"] == VERSION and isinstance(doc["document_id"], str) and doc["document_id"])
    require(doc["kind"] in {"invoice", "credit_note", "document", "registration", "register"})
    pages = doc["pages"]
    require(1 <= len(pages) <= 100)
    blocks = {}

    def anchor(a, text=None, mark=False):
        require(a["document_id"] == doc["document_id"] and type(a["page"]) is int)
        require(1 <= a["page"] <= len(pages))
        x, y, r, b = a["box"]
        require(0 <= x < r <= 1 and 0 <= y < b <= 1)
        if mark and a["start"] is None:
            require(a["end"] is None)
            return
        source = pages[a["page"]-1]["text"]
        require(0 <= a["start"] < a["end"] <= len(source))
        if text is not None:
            require(text in source[a["start"]:a["end"]])

    def value(v):
        if v is None:
            return
        require(isinstance(v["raw"], str) and v["raw"] and v["method"])
        require(v["value"] is None or isinstance(v["value"], str))
        require(type(v["review"]) is bool and (v["confidence"] is None or 0 <= v["confidence"] <= 1))
        anchor(v["anchor"], v["raw"])

    for n, page in enumerate(pages, 1):
        require(n == page["page"] and page["blocks"] and page["method"] in {"native", "ocr", "mixed"})
        require(page["text"] == "\n".join(b["text"] for b in page["blocks"]))
        matrix = page["transform"]["to_original"]
        require(len(matrix) == 6 and all(math.isfinite(v) for v in matrix))
        for block in page["blocks"]:
            require(block["id"] not in blocks and block["anchor"]["page"] == n)
            anchor(block["anchor"], block["text"])
            blocks[block["id"]] = block
            for cell in block["cells"]:
                require(cell["anchor"]["page"] == n)
                value(cell)
    for section in doc["sections"]:
        require(blocks[section["block"]]["anchor"] == section["anchor"])
        anchor(section["anchor"], section["title"])
    positions = {key: i for i, key in enumerate(blocks)}
    used = set()
    for table in doc["tables"]:
        require(table["headers"] and table["columns"])
        for header in table["headers"]:
            require(blocks[header]["table"] == table["id"])
        for row in table["rows"]:
            require(row["header"] in table["headers"] and row["anchor"] == blocks[row["block"]]["anchor"])
            require(row["block"] not in used and row["block"] not in table["headers"])
            require(positions[row["header"]] < positions[row["block"]])
            used.add(row["block"])
            require(blocks[row["block"]]["table"] == table["id"])
            require(set(table["columns"]) <= row["cells"].keys())
            for key, cell in row["cells"].items():
                value(cell)
                if cell:
                    require(cell["anchor"]["page"] == row["anchor"]["page"])
                    require(row["anchor"]["start"] <= cell["anchor"]["start"]
                            and cell["anchor"]["end"] <= row["anchor"]["end"])
                    if key in MONEY:
                        require(cell["value"] == decimal_text(cell["raw"]))
    require(set(doc["fields"]) == set(FIELDS))
    for v in [*doc["fields"].values(), *doc["taxes"], *doc["adjustments"]]:
        value(v)
    for warning in doc["warnings"]:
        require(warning["message"] and warning["code"])
        anchor(warning["anchor"], mark=warning["code"] == "illegible_mark")
    summary = doc["reconciliation"]
    if doc["kind"] in ("invoice", "credit_note"):
        require(isinstance(summary, dict) and summary)
    else:
        require(summary is None)
    if summary is not None:
        total = doc["fields"]["total"]
        amounts = [row["cells"]["amount"] for t in doc["tables"] if t["kind"] == "items"
                   for row in t["rows"]]
        operands = amounts + doc["taxes"] + doc["adjustments"]
        for v in [total, doc["fields"]["subtotal"], *doc["taxes"], *doc["adjustments"]]:
            if v:
                expected = decimal_text(v["raw"])
                if expected is not None and v["label"].lower().startswith("discount"):
                    expected = str(-abs(Decimal(expected)))
                require(v["value"] == expected)
        require(summary["tolerance"] == str(TOLERANCE))
        require(summary["operands"] == [v["anchor"] for v in operands if v])
        require(summary["printed"] == (total and total["value"]))
        require(summary["printed_anchor"] == (total and total["anchor"]))
        complete = bool(amounts) and all(v and v["value"] is not None for v in operands)
        require(summary["row_sum"] == (str(sum(Decimal(v["value"]) for v in amounts)) if complete else None))
        if not complete or summary["printed"] is None:
            require(summary["status"] == "incomplete")
            require(summary["computed"] is None and summary["difference"] is None)
        else:
            computed = sum(Decimal(v["value"]) for v in operands)
            require(computed == Decimal(summary["computed"]))
            diff = Decimal(summary["printed"]) - computed
            require(diff == Decimal(summary["difference"]))
            require(summary["status"] == ("mismatch" if abs(diff) > TOLERANCE else "balanced"))
