"""Identify header semantics and align rows to measured column starts."""
import re
from decimal import Decimal, InvalidOperation

from .blocks import warn

HEADINGS = {
    "description": r"description.*|item(?: name| description)?|product(?: name)?|particulars|service|details",
    "quantity": r"(qty|quantity|units)(?:\s*/\s*.*)?",
    "unit_price": r"price(?: per unit)?|unit (?:cost|price|rate)|rate|cost per unit",
    "unit": r"uom|unit|measure",
    "amount": r"amount|line (?:amount|total)|taxable(?: value)?|net(?: value| amount)?|value|total",
    "tax_rate": r"(?:gst|vat|tax)(?: rate| %)?",
    "sku": r"sku|item code|part no",
    "invoice_number": r"(?:document|invoice|doc) (?:number|no|#)",
    "date": r"(?:doc |invoice )?date",
    "gstin": r"gstin.*",
    "number": r"#|(?:s|sr) ?no|line|seq",
    "gross": r"gross(?: amount)?",
    "remarks": r"(?:operator )?remarks?|comments?|notes?",
}
MONEY = {"amount", "unit_price", "gross", "tax", "discount"}
NUMBER = r"[-+−]?\(?\d[\d,.]*\)?"


def decimal_text(raw):
    clean = raw.strip().replace("−", "-")
    clean = re.sub(r"^(?:INR|USD|EUR|GBP|Rs\.?|[₹$€£])\s*", "", clean, flags=re.I)
    if clean.startswith("(") and clean.endswith(")"):
        clean = "-" + clean[1:-1]
    if re.fullmatch(r"[-+]?\d{1,3}(?:\.\d{3})+\.\d{2}", clean):
        # OCR often sees a thousands comma as a full stop. Keep raw and flag the parse.
        part, cents = clean.rsplit(".", 1)
        clean = part.replace(".", "") + "." + cents
    if not re.fullmatch(r"[-+]?(?:\d+|\d{1,3}(?:,\d{2,3})*,\d{3})(?:\.\d+)?", clean):
        return None
    try:
        value = Decimal(clean.replace(",", ""))
        return format(value, "f") if len(value.as_tuple().digits) <= 18 else None
    except InvalidOperation:
        return None


def numeric(result, cell):
    raw = cell["raw"]
    value = decimal_text(raw)
    if value is None or raw.count(".") > 1:
        warn(result, "numeric_review", cell["anchor"],
             "Unparsed number." if value is None else "Check the OCR thousands separator.")
        return dict(cell, value=value, review=True)
    return dict(cell, value=value)


def column(raw):
    label = re.sub(r"\b(inr|usd|eur|gbp)\b|[.():₹$€£]", "", raw.lower()).strip()
    for key, pattern in HEADINGS.items():
        if re.fullmatch(pattern, label):
            return key
    return re.sub(r"\W+", "_", label).strip("_") or "column"


def header(cells):
    if len(cells) < 3:
        return None
    keys = [column(c["value"]) for c in cells]
    labels = set(keys)
    if {"invoice_number", "gross", "amount"} <= labels:
        kind = "register"
        keys = [{"tax_rate": "tax", "unit_price": "tax_rate"}.get(k, k) for k in keys]
    elif "description" in labels and "amount" in labels:
        kind = "items"
    elif {"description", "quantity"} <= labels:
        kind = "log"
    elif len(labels & {"control", "record_key", "classification", "remarks", "premises_role",
                       "code", "location_activity", "status", "evidence_item", "event", "recorded_by",
                       "record_status", "decision", "number", "time_ist"}) >= 2:
        kind = "table"
    else:
        return None
    unique = []
    for k in keys:
        key = k
        while key in unique:
            key += "_2"
        unique.append(key)
    return kind, unique


def align(cells, starts):
    if len(cells) == len(starts):
        return cells
    slots = [None]*len(starts)
    for cell in cells:
        k = min(range(len(starts)), key=lambda i: abs(cell["x"]-starts[i]))
        if slots[k] is not None:
            return None
        slots[k] = cell
    return slots


def parse_row(result, table, block, header_id, cells):
    values = dict(zip(table["columns"], cells))
    quantity = values.get("quantity")
    if quantity:
        parts = re.fullmatch(r"([-+]?\d[\d,.]*)\s*([^\d\s]+)?", quantity["value"])
        if parts:
            values["quantity"] = dict(quantity, value=decimal_text(parts[1]))
            if parts[2] and not values.get("unit"):
                values["unit"] = dict(quantity, value=parts[2])
        else:
            values["quantity"] = numeric(result, quantity)
    for key in MONEY:
        if values.get(key):
            values[key] = numeric(result, values[key])
    if table["kind"] == "items":
        for key in ("description", "quantity", "unit", "unit_price", "amount"):
            values.setdefault(key, None)
        terms = [values[k] and values[k]["value"] for k in ("quantity", "unit_price", "amount")]
        if None not in terms and abs(Decimal(terms[0])*Decimal(terms[1])-Decimal(terms[2])) > Decimal(".01"):
            warn(result, "line_difference", block["anchor"], "Quantity times rate differs from line amount.")
    record = {"block": block["id"], "header": header_id, "anchor": block["anchor"], "cells": values}
    table["rows"].append(record)
    block["table"] = table["id"]


def tables(result):
    active = None
    for page in result["pages"]:
        carry = active
        active = None
        for block in page["blocks"]:
            cells = block["cells"]
            detected = header(cells)
            if detected:
                kind, columns = detected
                if carry and columns == carry["columns"] and kind in ("register", "items", "log"):
                    active = carry
                else:
                    active = {"id": f"t{len(result['tables'])+1}", "kind": kind,
                              "columns": columns, "headers": [], "rows": []}
                    result["tables"].append(active)
                carry = active
                header_id = block["id"]
                active["headers"].append(header_id)
                block["table"] = active["id"]
                starts = [c["x"] for c in cells]
                continue
            if not active and carry and len(cells) == len(carry["columns"]) and any(
                    re.search(r"\d", c["value"]) for c in cells):
                active = carry
            if not active:
                continue
            if len(cells) < 2 or re.match(r"^(?:sub\s*total|page subtotal|total|balance|tax and|amount due|"
                                         r"grand total|handling|shipping|discount|[ics]?gst\b|vat\b|net taxable|"
                                         r"page \d+|fictional\b)", cells[0]["value"], re.I):
                active = None
                continue
            if active["kind"] in ("items", "register") and not any(re.search(r"\d", c["raw"]) for c in cells):
                active = None
                continue
            aligned = align(cells, starts)
            if aligned is None:
                warn(result, "row_alignment", block["anchor"], "Could not assign every cell to one column.")
                continue
            parse_row(result, active, block, header_id, aligned)
        active = carry if carry and carry["kind"] in ("items", "register", "log") else None
