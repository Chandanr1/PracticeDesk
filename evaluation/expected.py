"""Reviewer expectations only. Never on the Django import path."""
import re
from decimal import Decimal

import pypdfium2 as pdfium

FILES = {
    "steel": "01_steel_tax_invoice.pdf",
    "timber": "02_timber_handwritten_scan.pdf",
    "shoes": "03_safety_footwear_invoice.pdf",
    "bill": "01_steel_distributor_invoice.pdf",
    "credit": "02_credit_note_with_original_reference.pdf",
    "reg": "03_manufacturer_registration_scan.pdf",
    "register": "04_GST_sectionwise_invoice_register.pdf",
    "notice": "01_cold_chain_service_notice.pdf",
    "agreement": "02_vendor_agreement_24_pages.pdf",
    "log": "03_mixed_packet_handwritten_receiving_log.pdf",
    "text": "01_text_invoice.pdf",
    "scan": "03_scanned_invoice.png",
    "broken": "corrupted_invoice_expected_failure.pdf",
    "png": "timber_invoice_handwritten_page.png",
    "rotated": "timber_invoice_handwritten_rotated.jpg",
}
PAGES = dict(zip(FILES, (2, 2, 1, 2, 1, 1, 7, 2, 24, 2, 1, 1, 0, 1, 1), strict=True))

BILLS = {
    "steel": ("NST-441", "Northforge Steelworks", "Juniper Transit", "2026-12-02", "112406.80"),
    "timber": ("CT-205", "Cedarline Timber Company", "Juniper Transit", "2026-12-02", "273877.48"),
    "shoes": ("DS-119", "Dockstep Industrial Footwear", "Juniper Transit", "2026-12-02", "432575.02"),
    "bill": ("RM-071", "Rivetlane Metals Distribution", "Meridian Venue Works", "2026-12-02", "102288.30"),
    "credit": ("CN-RM-071", "Rivetlane Metals Distribution", "Meridian Venue Works", "2026-12-02", "-2102.76"),
    "text": ("JT-2026-014", "Northbay Supplies", "Juniper Transit", "2026-12-02", "11890.00"),
    "scan": ("QP-2026-031", "Quartz Paper Co.", "Pine Studio", "2026-12-04", "3250.00"),
}
EXTRA = [
    ("timber", "seller_gstin", "05DEMOX0205T1ZX"), ("bill", "seller_gstin", "05DEMOX0071R1ZX"),
    ("bill", "manufacturer", "Arcbeam Rolling Works"), ("reg", "registrant", "Arcbeam Rolling Works"),
    ("reg", "registrant_gstin", "05DEMOX0105A1ZX"), ("credit", "original_reference", "RM-071"),
]
QUESTIONS = {
    "J": "Who supplied our steel stock, timber and safety shoes? What GSTIN is listed for the timber supplier?",
    "J2": "Who sold us steel, lumber and safety footwear? Which GSTIN belongs to the lumber vendor?",
    "M": "Who supplied our steel, who manufactured it, and what GSTIN belongs to the manufacturer?",
    "M2": "Who sold the steel and who made it? What is the maker's GSTIN?",
    "C": "What is the claim deadline for a delayed temperature-controlled shipment? "
         "Does the service notice state a different deadline, or does the agreement supply it?",
    "C2": "How long do we have to file a claim for late refrigerated cargo?",
    "missing": "What is the insurer's policy number?",
    "steel": "Who supplied our steel?",
    "log": "Temperature loggers",
}
MISSING = "Not found in the indexed documents"
# Each expected assertion has its own allowed (input, page) set.
J = [(BILLS[k][1], {(k, 1)}) for k in ("steel", "timber", "shoes")] + [("05DEMOX0205T1ZX", {("timber", 1)})]
M = [(BILLS["bill"][1], {("bill", 1)}), ("Arcbeam Rolling Works", {("bill", 1)}),
     ("05DEMOX0105A1ZX", {("bill", 1), ("reg", 1)})]
BILL_ONLY = M[:2] + [(MISSING, {("bill", 1)})]
NOTICE = [("does not change or state the filing deadline", {("notice", 1)})]
C = [("14 calendar days after the scheduled delivery date", {("agreement", 13)}),
     ("30 calendar days", {("agreement", 1)})] + NOTICE


def native_rows(data, register=False):
    # Direct PDF text stream, independent of app geometry, cells and grouping.
    pattern = r"^\d+ (B2B|B2C|AMEND|CREDIT) " if register else r"^[A-Z]+-\d+\s.+\d+% -?[\d,.]+$"
    with pdfium.PdfDocument(data) as doc:
        return [(i, line) for i, page in enumerate(doc, 1)
                for line in page.get_textpage().get_text_bounded().splitlines() if re.match(pattern, line)]


def val(cells, key):
    return (cells.get(key) or {}).get("value")


def timber():
    quantities = [10,17,3,41,30,13,46,9,49,43,24,7,16,19,5,22,40,13,37,45,48,29,47,5]
    prices = [353,688,198,293,365,700,192,287,359,694,204,299] * 2
    names = ["Kiln-dried pine board", "Structural plywood sheet", "Timber brace tapered", "Hardwood pallet runner"]
    return [(f"CT-{i+1:03}", f"{names[i%4]} / lot {i+7:02}", str(q), "EA", f"{p}.00", "18%", f"{p*q}.00")
            for i, (q, p) in enumerate(zip(quantities, prices, strict=True))]


def measure(docs, inputs, check):
    def values(k, keys):
        return [tuple(val(row["cells"], field) for field in keys)
                for row in docs[k]["tables"][-1]["rows"]]

    def page(k, n=1):
        return docs[k]["pages"][n-1]["text"]

    def warnings(k, code):
        return [w["anchor"] for w in docs[k]["warnings"] if w["code"] == code]

    fields = ("invoice_number", "seller", "buyer", "date", "total", "currency")
    targets = [(k, f, v) for k, vs in BILLS.items() for f, v in zip(fields, (*vs, "INR"), strict=True)] + EXTRA
    check("header values", [val(docs[k]["fields"], f) == v for k, f, v in targets])
    check("header locations", [docs[k]["fields"][f]["anchor"]["page"] ==
                               (2 if f == "total" and k in ("steel","timber","bill") else 1)
                               for k, f, _ in targets])
    rows = []
    for k, count in [("steel",30), ("shoes",14), ("bill",27), ("credit",12), ("register",173)]:
        truth = native_rows(inputs[k], k == "register")
        if len(truth) != count:
            raise ValueError("Unexpected native reference count for "+k)
        table = docs[k]["tables"][0]
        observed = [(r["anchor"]["page"], " ".join(r["cells"][c]["raw"] for c in table["columns"]))
                    for r in table["rows"]]
        check(k+" row count", [len(observed) == count])
        matches = [observed[i:i+1] == [target] for i, target in enumerate(truth)]
        if k != "register":
            rows.extend(matches)
            continue
        check("register exact lines", matches)
        check("register breaks", [matches[i] for b in range(25,151,25) for i in (b-1,b)])
        check("register numbering", [r[0] == str(n) for n,r in enumerate(values(k, ["number"]), 1)])
        check("register header links", [len(table["headers"]) == 7] + [
            r["header"] == table["headers"][r["anchor"]["page"]-1] for r in table["rows"]])
        amounts = values(k, ["section", "gross", "invoice_number"])
        check("register signs and repeats", [sum(Decimal(v)<0 for _,v,_ in amounts)==21,
              sum(s=="AMEND" for s,_,_ in amounts)==20, amounts[0][2]==amounts[1][2],
              all((Decimal(v)<0)==(s=="CREDIT") for s,v,_ in amounts)])
    check("native SKU lines", rows.copy())
    for k, count in [("timber",24), ("png",16), ("rotated",16)]:
        observed = values(k, ("sku","description","quantity","unit","unit_price","tax_rate","amount"))
        check(k+" row count", [len(observed)==count])
        exact = [observed[i:i+1]==[v] for i,v in enumerate(timber()[:count])]
        check(k+" normalized rows", exact)
        if k=="timber":
            rows.extend(exact)
        else:
            check(k+" incomplete copy", [val(docs[k]["fields"], "total") is None,
                                         docs[k]["reconciliation"]["status"]=="incomplete"])
    for k, items in {
        "text":[("Dock labels",3,1240,3720),("Cable trays",7,850,5950),("Safety tags",6,320,1920)],
        "scan":[("Receipt rolls",12,180,2160),("Packing sleeves",5,120,600),("Ink kits",2,240,480)],
    }.items():
        obs = values(k, ("description","quantity","unit_price","amount"))
        check(k+" row count", [len(obs)==3])
        rows.extend(obs[i:i+1]==[(desc,str(q),f"{p}.00",f"{a}.00")] for i,(desc,q,p,a) in enumerate(items))
    check("complete invoice and credit rows", rows)
    for k, expected in {"text":(11590,11890,11890,0), "scan":(3240,3240,3250,10),
                        "timber":(232036,"273802.48","273877.48",75),
                        "credit":(-1782,"-2102.76","-2102.76",0)}.items():
        rec = docs[k]["reconciliation"]
        check(k+" totals", [Decimal(rec[f])==Decimal(v) for f,v in zip(
            ("row_sum","computed","printed","difference"),expected,strict=True)] +
            [bool(warnings(k,"total_difference"))==bool(expected[-1])])
    check("adjustments and tax", [Decimal(docs["text"]["adjustments"][0]["value"])==300,
          Decimal(docs["timber"]["taxes"][0]["value"])==Decimal("41766.48"), not docs["timber"]["adjustments"]])
    check("rotation", [docs["rotated"]["pages"][0]["transform"]["rotation_ccw"]==270,
          docs["png"]["pages"][0]["transform"]["rotation_ccw"]==0])
    check("mixed log", [len(docs["log"]["tables"][-1]["rows"])==14,
          [p["method"] for p in docs["log"]["pages"]]==["native","ocr"],
          *[v in values("log", ("description","quantity","decision","remarks")) for v in
            [("Temperature loggers","4","review","1 file missing"),("Sealed sample cartons","8","accepted","Logged 09:52")]]])
    check("ink notes", ["Recheck freight" in page("scan"), "Manufacturer copy - not the seller" in page("reg"),
          "Cross-check logger before closing case. No deadline noted here." in page("log",2)] +
          ["Recheck freight - hold for review" in page(k,n) for k,n in [("timber",1),("timber",2),("png",1),("rotated",1)]])
    check("unreadable ink", [any(a["page"]==n and a["start"] is None and a["end"] is None
          for a in warnings(k,"illegible_mark")) for k,n in [("scan",1),("log",2)]])
    check("agreement subsections", [any(s["anchor"]["page"]==p and s["number"]==f"{p}.{n}"
          for s in docs["agreement"]["sections"]) for p in range(1,25) for n in range(1,6)])
    check("overlapping printed punctuation", ["support matching detached pages." in page(k)
                                               for k in ("timber","png","rotated")])
    check("small registration footer", ["Page 1 of 1" in page("reg")])
