"""Local extractive answers. Claims refer to stored chunk keys, never model-created links."""
import re
from collections import defaultdict

from .passages import normalize, tokens
from .retrieval import DURATION, OVERRIDE, ROLES, passages, words

MISSING = "Not found in the indexed documents"


def claim(text, *sources):
    return {"text": text, "ids": list(dict.fromkeys(c.pk for c in sources if c))}


def compact(text, limit=310):
    text = " ".join(text.split())
    if len(text) <= limit:
        return text
    end = text.rfind(". ", 0, limit)
    return text[:end+1] if end > 45 else text[:limit]+"…"


def products(question):
    match = re.search(r"\b(?:supplied|manufactured|sold|provided|made|supplier of|seller of|manufacturer of|"
                      r"supplier for|vendor for|supplies|produced)\s+([^?.;]+)", question, re.I)
    if not match:
        return []
    parts = re.split(r",|\band\b|&", match[1], flags=re.I)
    groups = []
    for part in parts:
        # A second item may repeat the verb. Keep its qualifiers, including
        # items that have no evidence and need their own absence message.
        part = re.sub(r"^\s*(?:who\s+)?(?:supplied|sold|provided|manufactured|made|produced)\s+",
                      "", part, flags=re.I)
        terms = words(part)-{"stock", "goods", "items", "materials", "product", "products"}
        if terms & (ROLES | {"invoice", "contract"}) or not terms:
            continue
        groups.append(terms)
    return groups


def grouped_fields(docs):
    fields = defaultdict(dict)
    for row in passages(docs).filter(terms__contains="fieldvalue").order_by("pk"):
        for k, val in row.meta["fields"].items():
            fields[row.revision_id][k] = (val, row)
    return fields


def party_answers(docs, ranked, question):
    query = words(question)
    groups = products(question)
    rows = [r for r in ranked if r.meta["kind"] == "invoice" and r.meta["table"] == "items"]
    fields = grouped_fields(docs)
    bills = {key: data for key, data in fields.items() if "seller" in data
             and data["seller"][1].meta["kind"] == "invoice"}
    registrations = [f for f in fields.values() if "registrant" in f]
    claims = []
    chosen = {}
    qualifiers = query-ROLES-{"trade", "name", "legal", "invoice", "tax", "stock", "id",
                             "registration", "original", "reference", "gst", "company"}
    # A named GST request must match the named party, never any party on its bill.
    if "gstin" in query and not query & {"manufacturer", "seller", "buyer"} and qualifiers:
        for data in fields.values():
            for role in ("seller", "buyer", "registrant"):
                if role in data and qualifiers <= tokens(data[role][0]):
                    name, source = data[role]
                    number, ref = data.get(role+"_gstin", (MISSING, None))
                    claims.append(claim(f"{name} · {role.capitalize()} GSTIN — {number}", source, ref))
        return claims or [claim(MISSING)]
    if not groups:
        # Resolve an item mentioned before its role, e.g. "the copper supplier".
        # Partial overlap can silently turn a wire question into a spacer answer.
        if qualifiers and any(qualifiers <= tokens(row.meta["description"] or "") for row in rows):
            groups = [qualifiers]
    for group in groups:
        matches = {}
        for row in rows:
            desc = row.meta["description"] or ""
            if group <= tokens(desc) and row.revision_id in bills:
                # A component adjective (e.g. rubber-soled) alone is weak product evidence.
                if len(group) == 1 and re.search(r"\b"+re.escape(next(iter(group)))+r"-[a-z]", desc, re.I):
                    continue
                matches.setdefault(row.revision_id, row)
        if not matches:
            claims.append(claim(" ".join(sorted(group)).capitalize()+" — "+MISSING))
        for key, row in matches.items():
            chosen.setdefault(key, []).append(row)
    if not groups:
        for key, data in bills.items():
            identity = tokens(" ".join(v for v, _ in data.values()))
            if not qualifiers or qualifiers <= identity:
                chosen[key] = []
    for key, links in chosen.items():
        data = bills[key]
        seller, bill = data["seller"]
        label = data.get("invoice_number", ("Invoice", None))
        if "seller" in query:
            product = " · " + ", ".join(r.meta["description"] for r in links) if links else ""
            claims.append(claim(f"{label[0]}{product} · Seller — {seller}", bill, *links, label[1]))
        if "buyer" in query:
            buyer, ref = data.get("buyer", (MISSING, None))
            claims.append(claim(f"{label[0]} · Bill to — {buyer}", ref, label[1]))
        maker, maker_ref = data.get("manufacturer", (MISSING, None))
        if "manufacturer" in query:
            claims.append(claim(f"{label[0]} · Manufacturer — {maker}", maker_ref, *links, label[1]))
        if "gstin" not in query:
            continue
        target = re.split(r"\bgstin\b", question, flags=re.I)[-1]
        target_words = tokens(target)
        if "manufacturer" in target_words or ("manufacturer" in query and "seller" not in target_words):
            linked = [r for r in registrations if maker_ref and
                      normalize(r["registrant"][0]) == normalize(maker) and "registrant_gstin" in r]
            if not linked:
                claims.append(claim("Manufacturer GSTIN — "+MISSING, maker_ref))
            for reg in linked:
                number, ref = reg["registrant_gstin"]
                prefix = "Conflicting registrations · " if len({r["registrant_gstin"][0] for r in linked}) > 1 else ""
                claims.append(claim(f"{prefix}{maker} · Registered GSTIN — {number}",
                                    maker_ref, reg["registrant"][1], ref))
        else:
            target_items = target_words & set().union(*groups)
            if target_items and not any(target_items & tokens(r.meta["description"]) for r in links):
                continue
            role = "buyer" if "buyer" in target_words or ("buyer" in query and "seller" not in query) else "seller"
            number, ref = data.get(role+"_gstin", (MISSING, None))
            name, source = data.get(role, (label[0], label[1]))
            claims.append(claim(f"{name} · {role.capitalize()} GSTIN — {number}", source, ref))
    if ("registrant" in query or "trade" in query or (not chosen and "gstin" in query)) and not (
            query & {"manufacturer", "seller", "buyer"}):
        for reg in registrations:
            if not groups and qualifiers and not qualifiers <= tokens(" ".join(v for v, _ in reg.values())):
                continue
            for key in ("registrant", "trade_name", "registrant_gstin"):
                if key in reg:
                    value, row = reg[key]
                    claims.append(claim(key.replace("_", " ").capitalize().replace("gstin", "GSTIN")+" — "+value, row))
    return claims or [claim(MISSING)]


def deadline_answers(ranked, query):
    rules, disclaimers = [], []
    for row in ranked:
        text = " ".join(row.meta["quote"].split())
        terms = tokens(text)
        if re.search(r"\b(?:does not|doesn't|no)\b.{0,55}\b(?:deadline|time limit)\b", text, re.I):
            disclaimers.append(row)
        match = DURATION.search(text)
        if not match or not (terms & query - {"day", "hour", "deadline", "notice", "contract"}):
            continue
        if not re.search(r"\b(?:within|deadline|no later|must|shall|due|limit|period|expires?)\b", text, re.I):
            continue
        rules.append((row, match[0].lower(), terms, text))
    claims = []
    specific = query - {"day", "hour", "deadline", "notice", "contract", "service", "supply",
                        "seller", "claim", "shipment", "delay", "chain", "cold", "request", "quantity",
                        "apply", "applies", "rule", "rules", "calendar", "requests", "send", "received"}
    relevant = [r for r in rules if not specific or specific <= set(r[0].terms.split())]
    if "standard" in specific:
        relevant = [r for r in relevant if not OVERRIDE.search(r[3])]
    if relevant:
        top, amount, terms, text = relevant[0]
        others = [r for r in rules if r[1] != amount and
                  (r[2] & terms & query - {"deadline", "day", "hour", "notice", "contract"})]
        replaces = OVERRIDE.search(text) and not re.search(r"\b(?:not|never) (?:override|supersede|replace)", text, re.I)
        reference = re.search(r"(?:section|clause|§)\s*0*(\d+(?:\.\d+)?)", text, re.I)
        prior = []
        if replaces:
            for item in others:
                row, _, other_terms, _ = item
                section = (row.section or "").lstrip("0")
                if reference and not (row.revision_id == top.revision_id and
                                      (section == reference[1] or section.startswith(reference[1]+"."))):
                    continue
                if reference or (row.revision_id == top.revision_id and "standard" in other_terms):
                    prior.append(item)
        conflicts = [r for r in others if r in relevant and r not in prior]
        if prior:
            claims.append(claim("The specific rule expressly overrides the earlier rule. "+compact(text), top))
            claims.append(claim("Earlier rule — "+compact(prior[0][3], 215), prior[0][0]))
        if conflicts:
            claims.append(claim("Conflicting deadlines. Precedence is unresolved. "+compact(text), top))
            for row, _, _, body in conflicts[:2]:
                claims.append(claim("Other provision — "+compact(body), row))
        elif not prior:
            claims.append(claim(compact(text), top))
    else:
        claims.append(claim("Deadline — "+MISSING))
    for row in [r for r in disclaimers if not specific or specific & set(r.terms.split())][:1]:
        claims.append(claim(compact(row.meta["quote"]), row))
    return claims


def answer(docs, ranked, question):
    # Keep linked role/GST and deadline/notice questions together. Other
    # question sentences need independent evidence, even if one has no match.
    parts = [p.strip() for p in question.split("?") if p.strip()]
    if len(parts) > 1:
        groups = []
        for part in parts:
            topic = words(part)
            previous = words(groups[-1]) if groups else set()
            if (topic & ROLES and previous & ROLES) or (
                    topic & {"notice", "deadline", "contract"} and previous & {"deadline", "day", "claim"}):
                groups[-1] += "? "+part
            else:
                groups.append(part)
        if len(groups) > 1:
            if len(groups) > 5:
                return [claim("Please ask up to five questions at once.")]
            return [item for part in groups for item in answer_part(docs, ranked, part)]
    return answer_part(docs, ranked, question)


def answer_part(docs, ranked, question):
    query = words(question)
    if not query or not ranked:
        return [claim(MISSING)]
    if query & {"deadline", "day", "hour"} or ("claim" in query and "delay" in query):
        return deadline_answers(ranked, query)
    if query & ROLES or "trade name" in normalize(question):
        return party_answers(docs, ranked, question)
    requested = [f for f in ("total", "subtotal", "date", "currency") if f in query]
    if "original" in query and ("reference" in query or "invoice" in query):
        requested.append("original_reference")
    elif "invoice number" in normalize(question):
        requested.append("invoice_number")
    if requested:
        facts = []
        qualifiers = query - set(requested) - {"invoice", "amount", "printed", "grand", "due",
                                                 "credit", "note", "original", "reference", "issued"}
        for data in grouped_fields(docs).values():
            label, source = data.get("invoice_number", ("Invoice", None))
            if not source or not qualifiers <= tokens(label):
                continue
            for field in requested:
                val, row = data.get(field, (MISSING, None))
                facts.append(claim(f"{label} · {field.replace('_', ' ').capitalize()} — {val}", row, source))
        return facts[:12] or [claim(MISSING)]
    # Free-text fallback requires the distinguishing terms in a single source passage.
    for row in ranked:
        terms = set(row.terms.split())
        if query <= terms and query & tokens(row.meta["quote"]):
            return [claim(compact(row.meta["quote"]), row)]
    return [claim(MISSING)]
