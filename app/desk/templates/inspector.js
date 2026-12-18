const viewer=$("viewer"), paper=$("paper"), frame=$("frame"), scan=$("scan"), mark=$("mark");
const extracted=$("extracted"), inspector=$("inspector"), number=$("number");
const stacked=matchMedia("(max-width: 900px)");
let doc, pageUrl, sourceLink, page=1, zoom=1, angle=0, mode, objectUrl, selected, origin, listY, citationY;
function clearImage(){
  cancel("image");
  frame.hidden=true;
  mark.hidden=true;
  $("image-message").replaceChildren();
  scan.querySelector("img").removeAttribute("src");
  if(objectUrl)URL.revokeObjectURL(objectUrl);
  objectUrl=null;
}
function closeSource(){
  cancel("document");
  clearImage();
  viewer.hidden=true;
  $("review").classList.remove("split");
  selected?.classList.remove("selected");
  selected=doc=mode=null;
}
function returnFocus(element){
  if(!element?.isConnected)return;
  element.focus({preventScroll:true});
  element.scrollIntoView({block:"nearest",inline:"nearest"});
}
function back(){
  if(inspector&&!inspector.hidden){
    view("library");
    window.scrollTo(0,listY);
    returnFocus(desk.querySelector('[data-id="'+origin+'"] a.filename')||$("filter"));
  }else{
    const link=selected;
    closeSource();
    if(citationY!==undefined)window.scrollTo(0,citationY);
    returnFocus(link);
  }
}
if($("back"))$("back").onclick=back;
$("close-source").onclick=back;
$("return").onclick=()=>returnFocus(selected||$("filename"));
document.addEventListener("keydown",e=>{
  if(e.key==="Escape"&&!intake.open&&!e.target.closest(".picker")&&!viewer.hidden)back();
});
function position(){
  const img=scan.querySelector("img");
  if(!img.naturalWidth)return;
  const ratio=img.naturalWidth/img.naturalHeight, sideways=angle%180!==0;
  frame.style.width=zoom*100+"%";
  frame.style.aspectRatio=sideways?1/ratio:ratio;
  scan.style.width=(sideways?ratio:1)*100+"%";
  scan.style.height=(sideways?1/ratio:1)*100+"%";
  scan.style.transform="translate(-50%,-50%) rotate("+angle+"deg)";
  if(mark.hidden){paper.scrollTo(0,0);return}
  const box=mark.getBoundingClientRect(),parent=paper.getBoundingClientRect();
  paper.scrollBy(box.left+box.width/2-parent.left-parent.width/2,
                 box.top+box.height/2-parent.top-parent.height/2);
}
function adjust(){
  $("minus").disabled=zoom<=1;
  $("plus").disabled=zoom>=4;
  position();
}
$("minus").onclick=()=>{zoom=Math.max(1,zoom-.5);adjust()};
$("plus").onclick=()=>{zoom=Math.min(4,zoom+.5);adjust()};
$("rotate").onclick=()=>{angle=(angle+90)%360;position()};
function highlight(box){
  mark.hidden=!box;
  if(!box)return;
  const [x,y,r,b]=box;
  Object.assign(mark.style,{left:x*100+"%",top:y*100+"%",width:(r-x)*100+"%",height:(b-y)*100+"%"});
}
function display(n,box){
  const changed=page!==n;
  page=n;
  number.value=String(n);
  $("prev").disabled=n===1;
  $("next").disabled=!doc||n===doc.pages.length;
  if(changed&&mode==="Text")transcript();
  const url=doc?pageUrl(n):sourceLink;
  $("full").href=url;
  if(!changed&&objectUrl&&!frame.hidden){
    highlight(box);
    position();
    return;
  }
  clearImage();
  angle=doc?-doc.pages[n-1].transform.rotation_ccw:0;
  zoom=1;
  const message=$("image-message");
  message.textContent="Loading source…";
  request("image",doc?url+"image/":url,message,blob=>{
    const image=new Image();
    const src=objectUrl=URL.createObjectURL(blob);
    image.alt=doc?"Original page "+n:"Authorized supporting crop from page "+n;
    image.onload=()=>{
      if(objectUrl!==src)return;
      message.replaceChildren();
      frame.hidden=false;
      highlight(box);
      adjust();
    };
    image.onerror=()=>{
      if(objectUrl!==src)return;
      clearImage();
      problem(message,"Page unavailable.",()=>display(n,box));
    };
    scan.querySelector("img").replaceWith(image);
    image.src=src;
  },{format:"blob",retry:()=>display(n,box)});
}
function move(n){
  if(doc&&n>=1&&n<=doc.pages.length){
    selected?.classList.remove("selected");
    display(n,null);
  }
}
number.onchange=()=>move(Number(number.value));
$("next").onclick=()=>move(page+1);
$("prev").onclick=()=>move(page-1);
function selectSource(button,anchor){
  selected?.classList.remove("selected");
  selected=button;
  button.classList.add("selected");
  display(anchor.page,anchor.box);
  if(stacked.matches){
    $("return").focus({preventScroll:true});
    viewer.scrollIntoView({block:"start"});
  }
}
function startSource(name){
  closeSource();
  viewer.hidden=false;
  $("review").classList.add("split");
  $("source-name").textContent=name;
  $("image-message").textContent="Opening evidence…";
  viewer.querySelector(".controls").hidden=true;
  paper.hidden=true;
}
function controls(total,initial){
  number.replaceChildren();
  if(doc)for(let i=1;i<=total;i++)number.add(new Option(i,i));
  else number.add(new Option(initial,initial));
  number.disabled=!doc;
  $("of").textContent=doc?"of "+total:"· crop";
  viewer.querySelector(".controls").hidden=false;
  paper.hidden=false;
}
function loadDocument(url,id,target,ready,retry){
  request("document",url,target,response=>{
    doc=response.extraction;
    if(doc.document_id!==id)throw Error();
    pageUrl=n=>new URL("../pages/"+n+"/",new URL(url,location.href)).href;
    controls(doc.pages.length,1);
    ready();
  },{retry});
}
// Ordinary links still open the authorized standalone page in a new tab.
function cite(parent,ref,label){
  const link=add(parent,"a",label);
  link.href=ref.url;
  link.onclick=e=>{
    if(e.ctrlKey||e.metaKey||e.shiftKey||e.altKey)return;
    e.preventDefault();
    citationY=scrollY;
    startSource(ref.name);
    selected=link;
    const reveal=()=>{
      selectSource(link,{page:ref.page,box:doc?(ref.box||ref.anchor.box):null});
      if(!stacked.matches)link.scrollIntoView({block:"nearest"});
    };
    if(ref.extraction){
      loadDocument(ref.extraction,ref.document||ref.document_id,$("image-message"),reveal,()=>link.click());
    }else{
      sourceLink=ref.url;
      controls(1,ref.page);
      reveal();
    }
  };
}
function inspect(link,button){
  origin=link.closest(".entry-row").dataset.id;
  listY=scrollY;
  const name=link.textContent;
  startSource(name);
  view("inspector");
  $("filename").textContent=name;
  $("filename").focus({preventScroll:true});
  $("json").href=link.dataset.json;
  $("facts").textContent="Opening document…";
  $("modes").replaceChildren();
  extracted.replaceChildren();
  window.scrollTo(0,0);
  loadDocument(link.dataset.json,origin,$("image-message"),()=>{
    const rows=doc.tables.reduce((sum,t)=>sum+t.rows.length,0);
    $("facts").textContent=title(doc.kind)+" · "+doc.pages.length+" page"+(doc.pages.length===1?"":"s")+" · "+rows+" rows";
    for(const tab of ["Overview","Rows","Text","Review"]){
      const text=tab==="Review"?tab+" ("+doc.warnings.length+")":tab;
      action($("modes"),text,()=>showMode(tab),"").dataset.mode=tab;
    }
    display(1,null);
    showMode(button.matches(".flag")?"Review":"Overview");
    if(stacked.matches)inspector.scrollIntoView({block:"start"});
  },()=>{back();desk.querySelector('[data-id="'+origin+'"] a.filename')?.click()});
}
function title(value){
  return value.replaceAll("_"," ").replace(/^./,v=>v.toUpperCase()).replace(/gstin|sku|hsn|ist\b/gi,v=>v.toUpperCase());
}
function showMode(tab){
  mode=tab;
  for(const b of $("modes").children)b.setAttribute("aria-pressed",b.dataset.mode===mode);
  extracted.replaceChildren();
  ({Overview:summary,Rows:tables,Text:transcript,Review:warnings})[mode]();
}
function sourceButton(parent,anchor,text,cls="line"){
  const button=action(parent,"",()=>selectSource(button,anchor),cls);
  add(button,"span",text);
  add(button,"span","p. "+anchor.page,"page-chip");
  return button;
}
function missing(parent){
  add(parent,"span","Missing","missing");
}
function amount(value){
  return String(value).replace(/\B(?=(\d{3})+(?!\d))/g,",");
}
function summary(){
  const rec=doc.reconciliation,fields=doc.fields;
  if(rec){
    const head=add(extracted,"div","","heading");
    add(head,"h3","Reconciliation"+(fields.currency?.value?" · "+fields.currency.value:""));
    add(head,"span",title(rec.status),"badge "+(rec.status==="balanced"?"ready":"failed"));
    const totals=add(extracted,"div","","totals");
    for(const key of ["printed","computed","difference"]){
      const div=add(totals,"div");
      add(div,"small",title(key));
      if(rec[key]===null)missing(div);
      else if(key==="printed")sourceButton(div,rec.printed_anchor,amount(rec[key]),"printed");
      else add(div,"strong",amount(rec[key]),key==="difference"&&rec.status==="mismatch"?"delta":"");
    }
    add(extracted,"small","Difference = printed − computed. Computed includes row amounts, taxes and adjustments. Tolerance "+rec.tolerance+".");
  }
  add(extracted,"h3","Extracted fields");
  let count=0;
  function field(label,cell){
    count++;
    const line=add(extracted,"div","","field-row");
    add(line,"span",label);
    if(!cell)missing(line);
    else{
      const value=cell.value??cell.raw;
      const button=sourceButton(line,cell.anchor,cell.label?amount(value):value,"value");
      if(cell.review||cell.value===null)add(button,"em","Review");
      button.title="Source · "+cell.raw;
    }
  }
  const order=["invoice_number","original_reference","date","currency","seller","seller_gstin",
    "buyer","buyer_gstin","manufacturer","registrant","registrant_gstin","subtotal","total"];
  for(const key of order){
    const cell=fields[key];
    if(cell||(rec&&["invoice_number","date","seller","buyer","currency","total"].includes(key)))
      field(title(key),cell);
  }
  for(const cell of [...doc.taxes,...doc.adjustments])field(cell.label,cell);
  if(!count)add(extracted,"p","No labeled fields. Open Text to read the document or Rows to inspect its tables.");
  if(doc.warnings.length)action(extracted,"Review warnings ("+doc.warnings.length+")",()=>showMode("Review"),"flag");
}
function tables(){
  if(!doc.tables.length)add(extracted,"p","No tables detected. Select Text for the ordered transcription.");
  doc.tables.forEach((table,i)=>{
    const label="Table "+(i+1)+" · "+title(table.kind)+" · "+table.rows.length+" rows";
    add(extracted,"h3",label);
    add(extracted,"small","Choose a row to highlight it. Scroll across for more columns.");
    const pane=add(extracted,"div","","scroll-table");
    pane.tabIndex=0;
    pane.setAttribute("role","region");
    pane.setAttribute("aria-label",label+" · scroll to see all columns");
    const grid=add(pane,"table");
    const columns=[...table.columns];
    if(!columns.includes("unit")&&table.rows.some(row=>"unit" in row.cells))
      columns.splice(columns.indexOf("quantity")+1,0,"unit");
    const header=grid.createTHead().insertRow();
    for(const col of ["Source",...columns])add(header,"th",title(col)).scope="col";
    const body=grid.createTBody();
    table.rows.forEach((row,index)=>{
      const tr=body.insertRow();
      const link=sourceButton(tr.insertCell(),row.anchor,String(index+1),"row-link");
      link.setAttribute("aria-label","Row "+(index+1)+", page "+row.anchor.page);
      tr.onclick=e=>{if(!link.contains(e.target))link.click()};
      for(const col of columns){
        const td=tr.insertCell(), cell=row.cells[col];
        if(!cell||cell.value===null)missing(td);
        else{
          const numeric=/^(quantity|unit_price|amount|tax|gross|tax_rate)$/.test(col);
          td.textContent=numeric?amount(cell.value):cell.value;
          if(numeric)td.className="numeric";
        }
        if(cell){
          td.title="Source · "+cell.raw;
          if(cell.review||cell.value===null)add(td,"em","Review");
        }
      }
    });
  });
}
function transcript(){
  extracted.replaceChildren();
  const current=doc.pages[page-1];
  const heading=add(extracted,"div","","heading");
  add(heading,"h3","Page "+page+" · "+current.method);
  const pages=add(heading,"select");
  pages.setAttribute("aria-label","Transcription page");
  for(const p of doc.pages)pages.add(new Option("Page "+p.page,p.page));
  pages.value=page;
  pages.onchange=()=>{move(Number(pages.value));extracted.querySelector("select").focus()};
  for(const block of current.blocks){
    const line=sourceButton(extracted,block.anchor,block.text);
    if(block.review)add(line,"em","Review");
  }
}
function warnings(){
  if(!doc.warnings.length)add(extracted,"p","No extraction warnings for this document.");
  for(const warning of doc.warnings){
    const a=warning.anchor;
    const button=sourceButton(extracted,a,title(warning.code),"line review-line");
    add(button,"small",warning.message);
    if(a.start!==null){
      const chars=Array.from(doc.pages[a.page-1].text);
      add(button,"span",chars.slice(a.start,a.end).join(""),"excerpt");
    }
  }
}
