"use strict";
const $ = id => document.getElementById(id);
const modes = [
  {id:"general", icon:"✳",title:"General AI",desc:"Explore ideas and get clear answers.",prompt:"Help me organize my goals for this week."},
  {id:"study",icon:"▤",title:"Study tutor",desc:"Learn concepts with simple examples.",prompt:"Explain binary search step by step."},
  {id:"coding",icon:"‹/›",title:"Coding mentor",desc:"Solve problems and improve your code.",prompt:"Teach me the BFS algorithm with Python."},
  {id:"writing",icon:"✎",title:"Writing partner",desc:"Draft and polish your communication.",prompt:"Help me write a professional internship introduction."}
];
let config={}, me=null, current=null, chatList=[], attachment=null, busy=false, signup=false;
let loadingChat=false, changingMode=false, syncing=false, loadedCount=0, listSignature="", refreshSeq=0, loadSeq=0;
async function api(path, opts={}){
  const headers={...(opts.headers||{})}; let body=opts.body;
  if(body && !(body instanceof Blob)){headers["Content-Type"]="application/json";body=JSON.stringify(body);}
  const r=await fetch(path,{method:opts.method||"GET",headers,body,credentials:"same-origin"});
  const data=await r.json().catch(()=>({detail:"Server returned an unexpected response."}));
  if(!r.ok){const detail=typeof data.detail==="string"?data.detail:"Please check your input and try again.";throw new Error(detail);}
  return data;
}
function element(tag,cls,text){const node=document.createElement(tag);if(cls)node.className=cls;if(text!==undefined)node.textContent=text;return node;}
function notice(text=""){$("notice").textContent=text;$("notice").hidden=!text;}
function updateAuth(){
  $("auth-title").textContent=signup?"Create your account.":"Welcome back.";
  $("auth-sub").textContent=signup?"Set up your personal workspace.":"Sign in to your conversations.";
  $("auth-submit").textContent=signup?"Create account":"Sign in";
  $("auth-switch-text").textContent=signup?"Already registered?":"New here?";
  $("auth-switch").textContent=signup?"Sign in":"Create account";
  $("invite-field").hidden=!(signup&&config.invite_required);
  $("invite").required=signup&&config.invite_required;
  $("password").autocomplete=signup?"new-password":"current-password";
  $("auth-error").textContent="";
}
$("auth-switch").onclick=()=>{signup=!signup;updateAuth();};
$("auth-form").onsubmit=async e=>{
  e.preventDefault();$("auth-submit").disabled=true;$("auth-error").textContent="";
  try{
    await api(signup?"/api/register":"/api/login",{method:"POST",body:{username:$("username").value,password:$("password").value,access_code:$("invite").value}});
    $("password").value="";$("invite").value="";await enter();
  }catch(err){$("auth-error").textContent=err.message;}
  finally{$("auth-submit").disabled=false;}
};
async function enter(){
  me=await api("/api/me");
  $("auth").hidden=true;$("workspace").hidden=false;$("account-name").textContent=me.username;$("avatar").textContent=me.username[0].toUpperCase();
  $("model-badge").lastChild.textContent=config.demo?" Demo mode":" Live AI";
  updateTelegram();
  await refresh();
  if(chatList.length)await loadChat(chatList[0].id);else await newChat();
}
function updateTelegram(){
  $("telegram-status").textContent=me?.telegram_linked?"Connected":config.telegram_enabled?"Not connected":"Disabled on server";
  $("unlink").hidden=!me?.telegram_linked;
  $("generate-code").disabled=!config.telegram_enabled;
  $("telegram-description").textContent=!config.telegram_enabled?"Set TELEGRAM_MODE=polling and configure your token on the server to enable the bot.":me?.telegram_linked?"Connected. Telegram conversations appear in your history.":"Link your account to continue conversations from your Telegram bot.";
}
async function refresh(){
  const seq=++refreshSeq;
  const data=await api("/api/chats");
  if(seq!==refreshSeq)return;
  chatList=data;
  const nextSignature=JSON.stringify([current?.id,chatList]);
  if(nextSignature===listSignature)return;
  listSignature=nextSignature;
  const list=$("chat-list"), previousScroll=list.scrollTop;list.replaceChildren();
  if(!chatList.length)list.append(element("div","empty-side","Your conversations will appear here."));
  for(const chat of chatList){
    const button=element("button","chat-row"+(current?.id===chat.id?" selected":""));
    button.disabled=busy;button.title=chat.title;
    button.append(element("span","chat-symbol",chat.origin==="telegram"?"↗":"▤"),element("span","chat-name",chat.title));
    button.onclick=()=>{if(!busy)loadChat(chat.id).catch(err=>notice(err.message));};
    list.append(button);
  }
  list.scrollTop=previousScroll;
}
async function newChat(mode="general"){
  if(busy)return;
  const chat=await api("/api/chats",{method:"POST",body:{mode}});
  await loadChat(chat.id);
}
function clearAttachment(){attachment=null;$("attachment").hidden=true;$("file").value="";}
async function loadChat(id,clear=true){
  const seq=++loadSeq;
  loadingChat=true;
  try{
    const data=await api("/api/chats/"+id);
    if(seq!==loadSeq)return;
    current=data.chat;loadedCount=data.messages.length;
    if(clear){clearAttachment();$("question").value="";}
    updateChatHeader();
    renderMessages(data.messages);
    $("sidebar").classList.remove("open");await refresh();
  }finally{if(seq===loadSeq)loadingChat=false;}
}
function updateChatHeader(){
  $("mode").value=current.mode;
  $("active-title").textContent=current.title;
  $("active-subtitle").textContent=current.origin==="telegram"?"Telegram · auto-sync":"Web conversation";
  $("export").disabled=busy;$("rename").disabled=busy;$("delete").disabled=busy;
}
async function autoSync(){
  if(!me||!config.telegram_enabled||busy||loadingChat||changingMode||syncing||document.hidden)return;
  syncing=true;const seq=loadSeq;
  try{
    const account=await api("/api/me");
    if(account.telegram_linked!==me.telegram_linked){me=account;updateTelegram();}
    if(!me.telegram_linked)return;
    await refresh();
    if(busy||loadingChat||changingMode||seq!==loadSeq||current?.origin!=="telegram")return;
    const newer=chatList.find(chat=>chat.id===current.id);
    if(!newer)return;
    if(newer.message_count===loadedCount&&newer.updated===current.updated&&newer.mode===current.mode&&newer.title===current.title)return;
    const id=current.id,data=await api("/api/chats/"+id);
    if(busy||loadingChat||changingMode||seq!==loadSeq||current?.id!==id)return;
    const list=$("messages"), oldTop=list.scrollTop, nearBottom=list.scrollHeight-list.clientHeight-oldTop<100;
    const messageChanged=data.messages.length!==loadedCount;
    current=data.chat;loadedCount=data.messages.length;updateChatHeader();
    if(messageChanged){renderMessages(data.messages);if(!nearBottom)list.scrollTop=oldTop;}
  }catch{/* Keep the current conversation available during a temporary connection error. */}
  finally{syncing=false;}
}
setInterval(autoSync,5000);
document.addEventListener("visibilitychange",()=>{if(!document.hidden)autoSync();});
function renderMessages(messages){
  const list=$("messages");list.replaceChildren();
  if(messages.length===0){
    const welcome=element("div","welcome");
    welcome.append(element("div","welcome-logo","V"),element("h1","",`How can I help, ${me.username}?`),element("p","","Choose an assistant mode or start with a question."));
    const grid=element("div","mode-grid");
    for(const mode of modes){
      const tile=element("button","mode-card"+(current.mode===mode.id?" active":""));
      tile.append(element("span","tile-icon",mode.icon),element("strong","",mode.title),element("small","",mode.desc));
      tile.onclick=async()=>{if(busy)return;try{await changeMode(mode.id);$("question").value=mode.prompt;$("question").focus();}catch(err){notice(err.message);}};
      grid.append(tile);
    }
    welcome.append(grid);list.append(welcome);list.scrollTop=0;return;
  }
  for(const m of messages) appendMessage(m.role,m.content,!!m.attachment);
  list.scrollTop=list.scrollHeight;
}
function appendMessage(role,content,hasFile=false){
  const list=$("messages"),welcome=list.querySelector(".welcome");if(welcome)welcome.remove();
  const row=element("div","message "+role);const bubble=element("div","bubble");
  if(role==="assistant")row.append(element("div","message-avatar","V"));
  bubble.append(element("span","message-label",role==="assistant"?"Veltrix":"You"));
  if(hasFile)bubble.append(element("span","message-attachment","▤ Document attached"));
  const formatted=element("div","message-content");
  if(role==="assistant"&&window.VeltrixMarkdown)window.VeltrixMarkdown.render(formatted,content);
  else formatted.textContent=content;
  bubble.append(formatted);
  if(role==="assistant"){const copy=element("button","copy-reply","Copy answer");copy.onclick=async()=>{try{await navigator.clipboard.writeText(content);copy.textContent="Copied";}catch(e){notice("Clipboard unavailable. Select and copy the text manually.");}};bubble.append(copy);}
  row.append(bubble);list.append(row);list.scrollTop=list.scrollHeight;return row;
}
async function changeMode(mode){
  if(!current||busy||changingMode)return;
  const id=current.id;changingMode=true;
  try{
    await api("/api/chats/"+id,{method:"PATCH",body:{mode}});
    if(current?.id!==id)return;
    current.mode=mode;$("mode").value=mode;
    document.querySelectorAll(".mode-card").forEach((tile,i)=>tile.classList.toggle("active",modes[i].id===mode));
  }finally{changingMode=false;}
}
$("mode").onchange=()=>changeMode($("mode").value).catch(err=>notice(err.message));
$("new-chat").onclick=()=>newChat().catch(err=>notice(err.message));
$("refresh").onclick=async()=>{if(busy)return;try{await refresh();if(current)await loadChat(current.id,false);else if(chatList.length)await loadChat(chatList[0].id);}catch(err){notice(err.message);}};
$("logout").onclick=async()=>{if(busy)return;try{await api("/api/logout",{method:"POST"});location.reload();}catch(err){notice(err.message);}};
$("open-menu").onclick=()=>$("sidebar").classList.add("open");
$("close-menu").onclick=()=>$("sidebar").classList.remove("open");
$("attach").onclick=()=>$("file").click();
$("remove-file").onclick=clearAttachment;
$("file").onchange=async()=>{
  const file=$("file").files[0], target=current?.id;if(!file||busy)return;notice();$("attach").disabled=true;
  try{
    if(file.size>3*1024*1024)throw new Error("File exceeds 3 MB.");
    const uploaded=await api("/api/document",{method:"POST",headers:{"X-Filename":encodeURIComponent(file.name)},body:file});
    if(current?.id!==target)return;attachment=uploaded;
    $("attachment-name").textContent=attachment.filename;$("attachment").hidden=false;
    if(!$("question").value)$("question").value="Summarize this document and highlight the key points.";
  }catch(err){notice(err.message);$("file").value="";}
  finally{$("attach").disabled=busy;}
};
function setBusy(value){
  busy=value;for(const id of ["send","new-chat","mode","attach","remove-file","rename","delete","export","logout","refresh","question"])$(id).disabled=value;
  document.querySelectorAll(".chat-row").forEach(btn=>btn.disabled=value);
}
$("composer").onsubmit=async e=>{
  e.preventDefault();if(busy||!current)return;
  const text=$("question").value.trim();if(!text)return;
  const doc=attachment?.text||"";
  notice();setBusy(true);
  appendMessage("user",text,!!doc);
  const loading=appendMessage("assistant",config.demo?"Preparing demo response…":"Thinking…");
  try{
    await api("/api/chats/"+current.id+"/ask",{method:"POST",body:{text,attachment:doc}});
    $("question").value="";clearAttachment();await loadChat(current.id,false);
  }catch(err){loading.remove();await loadChat(current.id,false).catch(()=>{});notice(err.message);}
  finally{setBusy(false);$("question").focus();}
};
$("question").onkeydown=e=>{if(e.key==="Enter"&&!e.shiftKey&&!e.isComposing){e.preventDefault();$("composer").requestSubmit();}};
$("rename").onclick=async()=>{if(!current||busy)return;const title=prompt("Conversation name",current.title);if(!title?.trim())return;try{await api("/api/chats/"+current.id,{method:"PATCH",body:{title:title.trim()}});await loadChat(current.id,false);}catch(err){notice(err.message);}};
$("delete").onclick=async()=>{if(!current||busy||!confirm("Delete this conversation and all of its messages?"))return;try{await api("/api/chats/"+current.id,{method:"DELETE"});current=null;await refresh();if(chatList.length)await loadChat(chatList[0].id);else await newChat();}catch(err){notice(err.message);}};
$("export").onclick=async()=>{if(!current||busy)return;try{
  const {chat,messages}=await api("/api/chats/"+current.id);
  const lines=[chat.title,`Mode: ${chat.mode} | Origin: ${chat.origin}`,"",...messages.map(m=>`${m.role.toUpperCase()}:\n${m.content}${m.attachment?"\n\n[Attached document text]\n"+m.attachment:""}\n`)];
  const url=URL.createObjectURL(new Blob([lines.join("\n")],{type:"text/plain;charset=utf-8"}));
  const anchor=element("a");anchor.href=url;anchor.download="veltrix-conversation-"+chat.id+".txt";anchor.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
}catch(err){notice(err.message);}};
$("telegram").onclick=()=>{$("telegram-error").textContent="";$("link-code").hidden=true;updateTelegram();$("telegram-dialog").showModal();};
$("close-dialog").onclick=()=>$("telegram-dialog").close();
$("generate-code").onclick=async()=>{try{const data=await api("/api/telegram/link",{method:"POST"});$("code-text").textContent="/link "+data.code;$("link-code").hidden=false;$("telegram-error").textContent="";}catch(err){$("telegram-error").textContent=err.message;}};
$("copy-code").onclick=async()=>{try{await navigator.clipboard.writeText($("code-text").textContent);$("copy-code").textContent="Copied";}catch(err){$("telegram-error").textContent="Select and copy the command manually.";}};
$("check-link").onclick=async()=>{try{me=await api("/api/me");updateTelegram();if(!busy)await refresh();$("telegram-error").textContent=me.telegram_linked?"Connected successfully.":"Waiting for the bot to receive your linking command.";}catch(err){$("telegram-error").textContent=err.message;}};
$("unlink").onclick=async()=>{try{await api("/api/telegram/unlink",{method:"POST"});me=await api("/api/me");updateTelegram();$("link-code").hidden=true;$("telegram-error").textContent="Disconnected.";}catch(err){$("telegram-error").textContent=err.message;}};
(async()=>{try{config=await api("/api/config");$("auth-demo").hidden=!config.demo;await enter();}catch(err){$("auth").hidden=false;$("workspace").hidden=true;updateAuth();if(err.message!=="Sign in to continue.")$("auth-error").textContent=err.message;}})();
