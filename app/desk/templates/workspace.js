const $=id=>document.getElementById(id);
const desk=$("desk"), scope=$("scope"), receipt=$("receipt");
const requests=new Map();
let leaving=false, timer;
function add(parent,tag,text="",cls=""){
  const el=document.createElement(tag);
  el.textContent=text;
  if(cls)el.className=cls;
  parent.append(el);
  return el;
}
function action(parent,text,fn,cls="plain"){
  const element=add(parent,"button",text,cls);
  element.type="button";
  element.onclick=fn;
  return element;
}
function cancel(key){
  requests.get(key)?.abort();
  requests.delete(key);
}
function leave(message){
  if(leaving)return;
  leaving=true;
  clearTimeout(timer);
  for(const key of requests.keys())cancel(key);
  closeSource();
  document.title="Practice Desk";
  document.body.replaceChildren();
  const page=add(document.body,"main","","workspace");
  add(page,"h1",message);
  add(page,"a","Return to workspace","primary").href="{% url 'workspace' %}";
}
window.addEventListener("pagehide",()=>leave("Leaving workspace…"));
document.addEventListener("click",event=>{
  const link=event.target.closest(".menu a,.brand");
  if(!link||event.ctrlKey||event.metaKey||event.shiftKey||event.altKey||event.button!==0)return;
  event.preventDefault();
  const url=link.href;
  leave("Opening workspace…");
  location.assign(url);
});
function problem(target,text,retry){
  const note=add(target,"div",text,"problem");
  if(retry)action(note,"Try again",retry);
}
// One live operation per panel. Re-check identity after downloading the body too.
async function request(key,url,target,done,{body,format="json",retry,finallyDo,timeout=20000}={}){
  if(leaving)return;
  cancel(key);
  const control=new AbortController();
  requests.set(key,control);
  const current=()=>requests.get(key)===control;
  const alarm=setTimeout(()=>control.abort(),timeout);
  try{
    const response=await fetch(url,{method:body?"POST":"GET",body,signal:control.signal,cache:"no-store"});
    if(!current())return;
    if(response.redirected||[401,403,404].includes(response.status)){
      leave("Access unavailable. Sign in or check your assignment.");
      return;
    }
    if(!response.ok && format!=="json")throw Error();
    const result=await response[format]();
    if(!current())return;
    if(result.error){
      target.replaceChildren();
      problem(target,result.error.replaceAll("_"," "),retry);
    }else if(!response.ok)throw Error();
    else done(result);
  }catch(error){
    if(!current())return;
    target.replaceChildren();
    const note=control.signal.aborted?"Request timed out.":"Could not load this request.";
    problem(target,note+(key==="upload"?" Check the document list before retrying.":""),retry);
    if(key==="upload")refresh();
  }finally{
    clearTimeout(alarm);
    if(current()){
      requests.delete(key);
      finallyDo?.();
    }
  }
}
function view(id){
  if(id!=="inspector")closeSource();
  for(const pane of $("work").children)pane.hidden=pane.id!==id;
  for(const button of desk.querySelectorAll("[data-view]"))
    button.setAttribute("aria-pressed",button.dataset.view===(id==="inspector"?"library":id));
}
for(const button of desk.querySelectorAll("[data-view]"))
  button.onclick=()=>view(button.dataset.view);

function filter(){
  const term=$("filter").value.toLowerCase().trim(),status=$("state").value;
  const rows=desk.querySelectorAll(".entry-row");
  let count=0;
  for(const row of rows){
    const match=!status||row.dataset.state===status||(status==="pending"&&row.hasAttribute("data-pending"))
                ||(status==="flags"&&Number(row.dataset.warnings)>0);
    row.hidden=!(match&&row.querySelector(".filename").textContent.toLowerCase().includes(term));
    if(!row.hidden)count++;
  }
  $("nothing").hidden=!rows.length||count!==0;
  $("count").textContent=count+" of "+rows.length+" files";
}
$("filter").oninput=filter;
$("state").onchange=filter;
filter();

function toggleJob(button){
  const panel=$(button.getAttribute("aria-controls"));
  panel.hidden=!panel.hidden;
  button.setAttribute("aria-expanded",String(!panel.hidden));
}
function poll(){
  if(!leaving&&desk.querySelector("[data-pending]"))timer=setTimeout(refresh,2200);
}
function refresh(){
  clearTimeout(timer);
  const sync=$("sync");
  sync.textContent="Updating status…";
  request("list",location.href,sync,html=>{
    const fresh=new DOMParser().parseFromString(html,"text/html");
    if(fresh.getElementById("desk")?.dataset.role!==desk.dataset.role){
      leave("Permissions changed. Reopen your workspace.");
      return;
    }
    const details=Array.from(desk.querySelectorAll(".job-info:not([hidden])"),el=>el.id);
    const focused=document.activeElement.closest(".entry-row");
    const focusClass=document.activeElement.classList.contains("job-toggle")?".job-toggle":"a.filename";
    $("jobs").replaceWith(fresh.getElementById("jobs"));
    filter();
    for(const id of details)if($(id))toggleJob(desk.querySelector('[aria-controls="'+id+'"]'));
    if(focused)desk.querySelector('[data-id="'+focused.dataset.id+'"] '+focusClass)?.focus({preventScroll:true});
    const selected=scope.value;
    scope.replaceChildren(...fresh.getElementById("scope").options);
    scope.value=selected;
    if(!scope.value){leave("Selection unavailable. Reopen your workspace.");return}
    sync.replaceChildren();
    poll();
  },{format:"text",retry:refresh});
}
$("refresh").onclick=refresh;
poll();

const intake=$("intake"), upload=$("upload"),files=$("files"),drop=$("drop");
function choose(){
  intake.showModal();
  files.focus();
}
$("add").onclick=choose;
$("cancel").onclick=()=>intake.close();
files.onchange=()=>{
  $("selection").replaceChildren();
  for(const file of files.files)add($("selection"),"small",file.name);
};
drop.ondragover=e=>{e.preventDefault();drop.classList.add("over")};
drop.ondragleave=()=>drop.classList.remove("over");
drop.ondrop=e=>{
  e.preventDefault();
  drop.classList.remove("over");
  if(e.dataTransfer.files.length){files.files=e.dataTransfer.files;files.onchange()}
};
desk.addEventListener("click",event=>{
  const target=event.target.closest("button,a");
  if(!target)return;
  if(target.matches(".replace"))choose();
  if(target.matches(".job-toggle"))toggleJob(target);
  if(target.matches("a.filename,.flag")&&!event.ctrlKey&&!event.metaKey&&!event.shiftKey){
    event.preventDefault();
    const link=target.closest(".entry-row").querySelector("a.filename");
    inspect(link,target);
  }
});
function receiptLine(file,result,error=false){
  const line=add(receipt,"small","",error?"warning":"");
  add(line,"bdi",file.name);
  add(line,"strong",result);
}
upload.onsubmit=event=>{
  event.preventDefault();
  const batch=Array.from(files.files);
  const body=new FormData(upload);
  intake.close();
  view("library");
  $("filter").value=$("state").value="";
  filter();
  receipt.replaceChildren();
  for(const file of batch)receiptLine(file,"Uploading…");
  $("add").disabled=true;
  upload.querySelector("button").disabled=true;
  request("upload",upload.action,receipt,data=>{
    receipt.replaceChildren();
    for(const entry of data.files){
      const reason=entry.error?.replaceAll("_"," ");
      receiptLine(batch[entry.position-1],reason||(entry.duplicate?"Already submitted":"Accepted"),!!reason);
    }
    action(receipt,"Dismiss",()=>receipt.replaceChildren());
    upload.reset();
    files.onchange();
    refresh();
  },{body,timeout:120000,retry:choose,finallyDo:()=>{
    $("add").disabled=false;
    upload.querySelector("button").disabled=false;
  }});
};
$("library").addEventListener("submit",e=>{
  e.preventDefault();
  const form=e.target,button=form.querySelector("button");
  button.disabled=true;
  request("retry-"+form.action,form.action,receipt,refresh,{body:new FormData(form),retry:refresh,
    finallyDo:()=>button.disabled=false});
});
