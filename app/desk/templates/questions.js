const chat=$("chat"), answers=$("answers"), recent=$("recent"), historyButton=$("history");
const ask=chat.querySelector("button"), search=$("search");
function hideHistory(){
  recent.hidden=true;
  recent.replaceChildren();
  historyButton.setAttribute("aria-expanded","false");
}
function resetChat(){
  cancel("chat");
  hideHistory();
  answers.replaceChildren();
  ask.disabled=false;
  chat.elements.question.value="";
  closeSource();
}
scope.onchange=resetChat;
function showAnswer(data){
  answers.replaceChildren();
  const article=add(answers,"article","","answer");
  add(article,"h3",data.question);
  const label=data.cache?"Ranking "+data.cache+" · "+data.elapsed_ms+" ms total · "+data.ready+" Ready · "+data.pending+" pending"
                        :"Saved "+new Date(data.created).toLocaleString();
  add(article,"small",label+" · Index v"+data.version);
  for(const item of data.claims){
    add(article,"p",item.text);
    let extra;
    for(const [i,ref] of item.citations.entries()){
      if(i===1){
        extra=add(article,"details");
        add(extra,"summary","More evidence ("+(item.citations.length-1)+")");
      }
      const block=add(i?extra:article,"blockquote");
      cite(block,ref,ref.name+" · p. "+ref.page+(ref.section?" · §"+ref.section:""));
      add(block,"div",ref.quote.length>340?ref.quote.slice(0,337)+"…":ref.quote);
      add(block,"small",ref.context);
    }
  }
}
chat.onsubmit=e=>{
  e.preventDefault();
  closeSource();
  hideHistory();
  ask.disabled=true;
  const question=chat.elements.question.value;
  answers.textContent="Checking Ready documents…";
  request("chat",chat.action,answers,data=>{
    if(chat.elements.question.value===question)chat.elements.question.value="";
    showAnswer(data);
  },{body:new FormData(chat),retry:()=>chat.requestSubmit(),finallyDo:()=>ask.disabled=false});
};
historyButton.onclick=()=>{
  if(!recent.hidden){
    cancel("chat");
    hideHistory();
    return;
  }
  resetChat();
  recent.hidden=false;
  historyButton.setAttribute("aria-expanded","true");
  recent.textContent="Loading history…";
  request("chat",historyButton.dataset.url,recent,data=>{
    recent.replaceChildren();
    if(!data.items.length)add(recent,"small","No questions yet for this client.");
    for(const turn of data.items){
      const openTurn=()=>{
        resetChat();
        answers.textContent="Checking saved evidence…";
        request("chat",turn.url,answers,data=>{
          scope.value=data.document;
          if(!scope.value){leave("Selection unavailable. Reopen your workspace.");return}
          showAnswer(data);
        },{retry:openTurn});
      };
      action(recent,turn.question+" · v"+turn.version,openTurn);
    }
  },{retry:()=>{hideHistory();historyButton.click()}});
};
if(search)search.onsubmit=e=>{
  e.preventDefault();
  closeSource();
  const results=$("results");
  results.textContent="Finding matching passages…";
  request("search",search.action,results,data=>{
    results.textContent=data.hits.length?"Showing up to 30 matching passages.":"No matches in Ready documents.";
    for(const hit of data.hits){
      cite(results,hit,hit.name+" · p. "+hit.page+(hit.section?" · §"+hit.section:""));
      add(results,"div",hit.passage);
    }
  },{body:new FormData(search),retry:()=>search.requestSubmit()});
};
