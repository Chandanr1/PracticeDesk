"""Build small retrieval units on the existing immutable block index."""
import re
import unicodedata
from collections import defaultdict

ALIASES = {
    "supplier seller supplies supplied supplying sold vendor provides provided": "seller",
    "manufacture manufactures manufacturer manufactured maker made producer produced": "manufacturer",
    "buy bought buyer customer purchaser billed": "buyer",
    "gstin gstins": "gstin",
    "registration registrant registered": "registrant",
    "credit credits": "credit",
    "freight shipment shipments cargo consignment consignments delivery deliveries": "shipment",
    "delayed late delay delays overdue": "delay",
    "controlled refrigerated chilled perishable cold temperature": "temperature",
    "remedy remedies claim claims": "claim",
    "deadline deadlines window cutoff limit file submit filing lodged lodge": "deadline",
    "agreement contract contractual": "contract",
    "overrides override supersedes supersede replaces amends amended amendment": "override",
    "footwear shoes shoe boots boot": "footwear",
    "timber lumber wood": "timber",
    "days day": "day",
    "hours hour": "hour",
    "invoices invoice bill": "invoice",
    "quantity qty many": "quantity",
    "sum total payable": "total",
}
LEXICON = {k: value for group, value in ALIASES.items() for k in group.split()}


def normalize(text):
    text = unicodedata.normalize("NFKC", text).casefold()
    text = re.sub(r"['’]s\b", "", text)
    return " ".join(re.findall(r"[^\W_]+", text))


def tokens(text):
    return {LEXICON.get(w, w) for w in normalize(text).split()}


def passages(result):
    fields = defaultdict(dict)
    for key, value in result["fields"].items():
        if value:
            ref = value["anchor"]
            fields[ref["page"], ref["start"]][key] = value["raw"]
    blocks = {b["id"]: b for p in result["pages"] for b in p["blocks"]}
    rows = {}
    for table in result["tables"]:
        for row in table["rows"]:
            desc = row["cells"].get("description")
            rows[row["block"]] = (table["kind"], blocks[row["header"]]["text"], desc and desc["raw"])
    headings = {s["block"]: s for s in result["sections"]}
    title = section = ""
    output = {}
    for page in result["pages"]:
        previous = None
        group = None
        for b in page["blocks"]:
            key = b["id"]
            text = b["text"]
            if key in headings:
                if "." in headings[key]["number"]:
                    section = text
                else:
                    title, section = text, ""
            facts = {}
            for cell in b["cells"]:
                facts.update(fields[page["page"], cell["anchor"]["start"]])
            trade = re.match(r"^trade name\s*:\s*(.+)", text, re.I)
            if trade and result["kind"] == "registration":
                facts["trade_name"] = trade[1]
            kind, header, description = rows.get(key, ("", "", None))
            context = " · ".join(filter(None, (title, section, header)))
            if not context:
                context = page["blocks"][0]["text"]
                if facts and previous and len(previous) < 75:
                    context += " · " + previous
            prose = (result["kind"] == "document" and not kind and not b.get("table") and
                     key not in headings and len(text) > 12 and not text.isupper())
            if (prose and group and group["context"] == context and len(group["quote"])+len(text) < 560
                    and len(group["blocks"]) < 5 and not re.search(r"[.!?]$", previous)
                    and not re.match(r"^\w[\w ]{0,24}:", text)
                    and (len(previous) >= 55 or text[:1].islower() or previous.endswith(","))):
                group["quote"] += "\n" + text
                group["blocks"].append(key)
                output[key] = {}
            else:
                meta = {"kind": result["kind"], "context": context[:320], "fields": facts,
                        "table": kind, "description": description, "blocks": [key], "quote": text}
                output[key] = meta
                group = meta if prose else None
            previous = text
    for key, meta in output.items():
        if not meta:
            yield key, ("", {})
            continue
        words = tokens(meta["quote"]+" "+meta["context"]+" "+" ".join(meta["fields"]))
        if meta["fields"]:
            words.add("fieldvalue")
        yield key, (" ".join(sorted(words)), meta)
