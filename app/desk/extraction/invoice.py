"""Evidence-based field selection and decimal reconciliation of signed printed amounts."""
import re
from datetime import datetime
from decimal import Decimal

from .blocks import warn
from .tables import NUMBER, numeric


DATE = r"\b(?:\d{1,2}[ /.-](?:[A-Za-z]{3,9}|\d{1,2})[ /.-]\d{4}|\d{4}-\d{2}-\d{2})\b"
CURRENCY = r"\b(?:INR|GBP|USD|EUR|CAD|AUD|AED|JPY)\b|[₹$€£]"
FIELDS = ("seller", "buyer", "manufacturer", "registrant", "seller_gstin", "buyer_gstin",
          "registrant_gstin", "invoice_number", "original_reference", "date", "currency",
          "subtotal", "total")
PARTY = {"seller": r"(?:supplier|seller|billed from|vendor|sold by|from)",
         "buyer": r"(?:buyer|bill(?:ed)? to|customer|purchaser)",
         "registrant": r"(?:registrant(?: profile)?|registered person)",
         "manufacturer": r"(?:manufacturer|manufactured by)"}
LABELS = {
    "total": r"(?:printed |grand |invoice |net )?total(?: due| amount| payable)?|amount (?:due|payable)(?: as printed)?|balance due",
    "subtotal": r"sub[ -]?total|net taxable(?: value)?|taxable value",
    "tax": r"(?:[ics]?gst|vat|tax(?: total)?|sales tax)(?: on taxable rows)?(?:\s*@?\s*[\d.]+%)?",
    "adjustment": r"(?:handling|shipping|freight|discount|round[ -]?off|surcharge|delivery)(?: charges?| fee)?",
}
TOLERANCE = Decimal("0.01")


def date_value(raw):
    clean = re.sub(r"[-./]", " ", raw)
    for fmt in ("%d %b %Y", "%d %B %Y", "%d %m %Y", "%Y %m %d"):
        try:
            return datetime.strptime(clean, fmt).date().isoformat()
        except ValueError:
            pass
    return None


def money(result, block):
    text = block["text"].replace(" | ", " ")
    for kind, label in LABELS.items():
        match = re.fullmatch(rf"({label})\s*:?\s*(?:{CURRENCY})?\s*({NUMBER})", text, re.I)
        if not match:
            continue
        last = block["cells"][-1]
        amount = numeric(result, dict(last, raw=match[2]))
        amount.update(label=match[1], block=block["id"])
        if kind in ("total", "subtotal"):
            result["fields"][kind] = amount
        else:
            if match[1].lower().startswith("discount") and amount["value"] is not None:
                amount["value"] = str(-abs(Decimal(amount["value"])))
            result["taxes" if kind == "tax" else "adjustments"].append(amount)
        return


def invoice(result):
    fields = result["fields"] = dict.fromkeys(FIELDS)
    result.update(taxes=[], adjustments=[], reconciliation=None)
    blocks = [b for p in result["pages"] for b in p["blocks"]]
    heading = " ".join(b["text"] for b in blocks[:3])
    items = [t for t in result["tables"] if t["kind"] == "items"]
    if re.search(r"\bcredit (?:note|memo)\b", heading, re.I):
        kind = "credit_note"
    elif any(t["kind"] == "register" for t in result["tables"]):
        kind = "register"
    elif items or re.search(r"\binvoice\b", heading, re.I):
        kind = "invoice"
    elif re.search(r"registr(?:ation|ant)", heading, re.I):
        kind = "registration"
    else:
        kind = "document"
    result["kind"] = kind
    if kind not in ("invoice", "credit_note", "registration"):
        return

    def put(name, raw, cell, value=None):
        if raw and fields[name] is None:
            fields[name] = dict(cell, raw=raw, value=value if value is not None else raw)

    party = awaiting = None
    for block in blocks:
        if "table" in block:
            awaiting = party = None
            if block["id"] not in [h for t in items for h in t["headers"]]:
                continue
        if kind != "registration":
            money(result, block)
        for cell in block["cells"]:
            raw = cell["value"]
            if kind != "registration":
                if match := re.search(CURRENCY, raw):
                    put("currency", match[0], cell, {"₹": "INR", "€": "EUR", "£": "GBP"}.get(match[0]))
                if match := re.search(DATE, raw):
                    if not re.search(r"due date|delivery date", raw, re.I) and date_value(match[0]):
                        put("date", match[0], cell, date_value(match[0]))
                if match := re.match(r"^(?:tax )?(?:document|invoice|credit (?:memo|note))"
                                      r"(?:\s*(?:no\.?|number|id|#))?\s*[:#-]?\s*"
                                      r"((?=[\w/-]*\d)[\w/-]+)\b", raw, re.I):
                    put("invoice_number", match[1], cell)
                if kind == "credit_note":
                    original = re.match(r"^(?:po\s*/\s*)?(?:original invoice|against invoice|reference)"
                                        r"(?: no\.?)?\s*[:#-]?\s*([\w/-]+)$", raw, re.I)
                    if original:
                        put("original_reference", original[1], cell)
            matched = False
            for role, label in PARTY.items():
                if re.fullmatch(label+r"(?:\s*/\s*[^:]+)?\s*:?", raw, re.I):
                    party = awaiting = role
                    matched = True
                    break
                if match := re.match(rf"^{label}(?: name)?\s*:\s*(.+)", raw, re.I):
                    put(role, match[1], cell)
                    party, awaiting = role, None
                    matched = True
                    break
            if matched:
                continue
            if re.match(r"(?:consignee|ship to|reference /|dispatch|terms\b)", raw, re.I):
                party = awaiting = None
            if party and (gst := re.match(r"^GSTIN(?: sample)?\s*:?\s*([\w-]+)", raw, re.I)):
                if party+"_gstin" in fields:
                    put(party+"_gstin", gst[1], cell)
            elif awaiting:
                name = re.sub(r"^(?:legal )?name\s*:\s*", "", raw, flags=re.I)
                if ":" not in name and re.search(r"[a-z]", name, re.I):
                    put(awaiting, name, cell)
                awaiting = None
    if kind != "registration":
        reconcile(result, [row for table in items for row in table["rows"]])


def reconcile(result, rows):
    total = result["fields"]["total"]
    amounts = [row["cells"]["amount"] for row in rows]
    extras = result["taxes"] + result["adjustments"]
    operands = amounts + extras
    summary = result["reconciliation"] = {
        "printed": total and total["value"], "computed": None, "difference": None,
        "row_sum": None, "tolerance": str(TOLERANCE), "status": "incomplete",
        "operands": [c["anchor"] for c in operands if c], "printed_anchor": total and total["anchor"],
    }
    if not rows or any(not c or c["value"] is None for c in operands):
        warn(result, "missing_amount", (total or result["pages"][0]["blocks"][0])["anchor"],
             "Incomplete line amounts. No total comparison.")
        return
    subtotal = sum(Decimal(entry["value"]) for entry in amounts)
    summary["row_sum"] = str(subtotal)
    if not total or total["value"] is None:
        warn(result, "missing_total", rows[-1]["anchor"], "No printed final total on the supplied pages.")
        return
    net = result["fields"]["subtotal"]
    if net and net["value"] and abs(subtotal-Decimal(net["value"])) > TOLERANCE:
        warn(result, "subtotal_difference", net["anchor"], "Displayed subtotal differs from row sum.")
    computed = subtotal+sum(Decimal(c["value"]) for c in extras)
    diff = Decimal(total["value"])-computed
    mismatch = abs(diff) > TOLERANCE
    summary.update(computed=str(computed), difference=str(diff), status="mismatch" if mismatch else "balanced")
    if mismatch:
        warn(result, "total_difference", total["anchor"],
             "Printed total differs from rows plus explicit taxes and adjustments.")
