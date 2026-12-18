"""Local, offline inspection artifacts. All document and path strings are escaped."""
from html import escape
from PIL import Image, ImageDraw


STYLE = """
:root{color:#172f2a;background:#f6f7f3;font:16px/1.5 system-ui}
body{margin:0 auto;padding:25px 4%;max-width:1560px}
h1{font:36px Georgia,serif;overflow-wrap:anywhere;margin:.4em 0}
h2{font-size:18px;margin:22px 0 9px}
a{color:#175447;font-weight:600}p,small{color:#51645a}
section{background:white;padding:20px;border:1px solid #d7e0d9;border-radius:16px;min-width:0}
main{display:grid;grid-template-columns: 42% 1fr;gap:20px}
aside{align-self:start;position:sticky;top:12px}
figure{margin:10px 0;position:relative;width:fit-content;max-width:100%}
img{display:block;max-height:85vh;max-width:100%;box-shadow:0 4px 12px #132a201a}
#box{position:absolute;outline:2px solid #ca511c;background:#ffaa1430}
nav{display:flex;gap:14px;align-items:center;flex-wrap:wrap}
button{display:block;width:100%;font:inherit;font-size:14px;text-align:left;border:none;
border-top:1px solid #d7e0d9;cursor:pointer;background:white;color:#1b4338;padding:9px 5px;overflow-wrap:anywhere}
button:hover,button:focus{background:#e7f3ee}button span{float:right;color:#537069;margin-left:9px}
.warning{color:#91370a;background:#fff4e5}summary{padding:10px 0;cursor:pointer;font-weight:600}
table{width:100%;border-collapse:collapse;text-align:left}td,th{padding:11px;border-bottom:1px solid #d7e0d9}
@media(max-width:760px){main{display:flex;flex-direction:column-reverse}aside{position:static}}
"""


def html(title, body):
    return ('<!doctype html><html lang="en"><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<title>{escape(title)}</title><style>{STYLE}</style><body>{body}</body></html>')


def overlay(folder, doc, page):
    n = page["page"]
    with Image.open(folder/f"{n}.png") as source:
        draw = ImageDraw.Draw(source, "RGBA")

        def mark(anchor, color, thickness):
            if anchor["page"] == n:
                x, y, r, b = anchor["box"]
                draw.rectangle((x*source.width, y*source.height, r*source.width, b*source.height),
                               outline=color, width=thickness)

        for block in page["blocks"]:
            for cell in block["cells"]:
                mark(cell["anchor"], (15, 125, 128, 150), 1)
        for field in [*doc["fields"].values(), *doc["taxes"], *doc["adjustments"]]:
            if field:
                mark(field["anchor"], (24, 88, 215, 225), 2)
        for w in doc["warnings"]:
            mark(w["anchor"], (208, 65, 7, 235), 3)
        source.save(folder/f"overlay-{n}.png")


def jump(label, ref, warn=False):
    box = ",".join(map(str, ref["box"]))
    style = "warning" if warn else ""
    return (f'<button class="{style}" data-box="{box}" data-page="{ref["page"]}">'
            f'<span>p. {ref["page"]}</span>{escape(label)}</button>')


def review(folder, name, doc):
    for page in doc["pages"]:
        overlay(folder, doc, page)
    body = ['<nav><a href="../index.html">All files</a><a href="result.json">Validated JSON</a></nav>',
            f'<h1>{escape(name)}</h1><main><section><small>Choose any finding to see its source.</small>']
    totals = doc["reconciliation"]
    if totals:
        body.append(f'<h2>Reconciliation · {totals["status"]}</h2>')
        for key in ("printed", "row_sum", "computed", "difference"):
            body.append(f'<div>{key.replace("_", " ").capitalize()} &nbsp; <b>{totals[key] or "—"}</b></div>')
    for key, v in doc["fields"].items():
        if v:
            body.append(jump(f'{key.replace("_"," ").capitalize()} · {v["value"]}', v["anchor"]))
    for v in doc["taxes"] + doc["adjustments"]:
        body.append(jump(f'{v["label"]} · {v["value"]}', v["anchor"]))
    if doc["warnings"]:
        body.append("<h2>Review flags</h2>")
        for w in doc["warnings"]:
            body.append(jump(w["message"], w["anchor"], True))
    if doc["sections"]:
        body.append("<details><summary>Sections</summary>")
        for s in doc["sections"]:
            body.append(jump(s["number"]+" "+s["title"], s["anchor"]))
        body.append("</details>")
    for table in doc["tables"]:
        body.append(f'<details><summary>{table["kind"].capitalize()} · {len(table["rows"])} rows</summary>')
        body.append('<small>'+escape(" · ".join(table["columns"]))+'</small>')
        for row in table["rows"]:
            body.append(jump(" | ".join((v["value"] or "—") if v else "—"
                                        for v in row["cells"].values()), row["anchor"]))
        body.append("</details>")
    body.append("<h2>Page transcription</h2>")
    for p in doc["pages"]:
        body.append(f'<details><summary>Page {p["page"]} · {p["method"]}</summary>')
        for block in p["blocks"]:
            body.append(jump(block["text"], block["anchor"], block["review"]))
        body.append("</details>")
    options = "".join(f'<option>{p["page"]}</option>' for p in doc["pages"])
    body.append(f'</section><aside><nav><label>Page <select id="page">{options}</select></label>')
    body.append("""
    <a id="overlay" href="overlay-1.png">All boxes</a><a id="full" href="1.png">Original rendering</a>
    </nav><figure><img id="image" alt="Source page" src="1.png"><div id="box" hidden></div></figure>
    <small>All boxes · teal text · blue fields · orange review</small></aside></main>
    <script>
    const el=id=>document.getElementById(id);
    function show(n,box){
      el('page').value=n;
      el('overlay').href='overlay-'+n+'.png';
      el('image').src=el('full').href=n+'.png';
      el('box').hidden=!box;
      if(box){
        const [l,t,r,b]=box.split(',').map(Number);
        Object.assign(el('box').style,{left:l*100+'%',top:t*100+'%',width:(r-l)*100+'%',height:(b-t)*100+'%'});
        if(window.innerWidth<=760) el('image').scrollIntoView();
      }
    }
    el('page').onchange=e=>show(e.target.value);
    document.querySelectorAll('button').forEach(b=>b.onclick=()=>show(b.dataset.page,b.dataset.box));
    </script>""")
    (folder/"index.html").write_text(html(name, "".join(body)), encoding="utf8")


def index(folder, records):
    rows = []
    for record in records:
        label = escape(record["source"])
        if record["status"] == "validated":
            label = f'<a href="{record["id"]}/index.html">{label}</a>'
        rows.append(f'<tr><td>{label}</td><td>{record["status"]}</td><td>{record["pages"]}</td>'
                    f'<td>{record["rows"]}</td><td>{record["warnings"]}</td></tr>')
    body = ('<small>Practice Desk · Private evaluation</small><h1>Extraction review</h1>'
            '<p>Open a file to check its fields, rows, review flags and page images. Validation checks '
            'the data structure and arithmetic. Compare text against each source.</p><section><table>'
            '<tr><th>Input</th><th>Result</th><th>Pages</th><th>Rows</th><th>Flags</th></tr>'
            + "".join(rows) + '</table></section>')
    (folder/"index.html").write_text(html("Extraction review", body), encoding="utf8")
