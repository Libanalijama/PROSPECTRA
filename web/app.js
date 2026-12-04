"use strict";

const $ = selector => document.querySelector(selector);
const VIEWS = {discover:"Discover",review:"Projects",finder:"Lead finder",saved:"Shortlist",settings:"Settings"};
const MODES = {research:"Lead research",catalog:"UK source guide",scan:"Company website",directory:"Directory",registry:"UK register"};
const ANIMATION_DIRECTORY = "https://animstudios.org/";
const DEMO_DIRECTORY = "https://directory.prospectra.example/members";
const PAGE_SIZE = 30;
const CHANNELS = ["Company inbox","Department inbox","Company phone","Named work email","Predicted work email","Direct business phone","Unconfirmed business email","Unconfirmed phone","Business form","Professional profile"];
const ICONS = {
  discover:'<circle cx="12" cy="12" r="9"/><path d="m16.4 7.6-2.8 6-6 2.8 2.8-6z"/>',
  review:'<path d="m3 13 3-7h12l3 7v5H3z"/><path d="M3 13h5l1.5 2h5L16 13h5"/>',
  finder:'<rect x="4" y="4" width="16" height="16" rx="2"/><path d="M8 9h2m3 0h3m-8 5h2m3 0h3"/>',
  saved:'<path d="M6 4h12v16l-6-4-6 4z"/>',
  settings:'<path d="M4 8h16M4 16h16"/><circle cx="9" cy="8" r="2" fill="currentColor"/><circle cx="15" cy="16" r="2" fill="currentColor"/>',
  upload:'<path d="M12 15V4m-4 4 4-4 4 4M4 15v5h16v-5"/>',
  download:'<path d="M12 4v11m-4-4 4 4 4-4M4 16v4h16v-4"/>',
  search:'<circle cx="10" cy="10" r="6"/><path d="m15 15 5 5"/>',
  globe:'<circle cx="12" cy="12" r="9"/><ellipse cx="12" cy="12" rx="4" ry="9"/><path d="M3 12h18"/>',
  grid:'<rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/><rect x="14" y="14" width="7" height="7" rx="1"/>',
  company:'<path d="M3 21h18M5 21V4h11v17m0-13h3v13M8 8h1m3 0h1m-5 4h1m3 0h1m-5 4h1m3 0h1"/>',
  person:'<circle cx="12" cy="8" r="3.5"/><path d="M5 20a7 7 0 0 1 14 0"/>',
  directory:'<path d="M3 5h7l2 2h9v12H3z"/>',
  book:'<path d="M12 5c-3-2-6-2-9-1v14c3-1 6-1 9 1 3-2 6-2 9-1V4c-3-1-6-1-9 1zm0 0v14"/>',
  arrow:'<path d="M4 12h15m-6-6 6 6-6 6"/>',
  external:'<path d="M13 4h7v7m-8 1 8-8M9 6H5v13h13v-4"/>',
  play:'<path d="M8 4v16l12-8z"/>',
  clock:'<circle cx="12" cy="12" r="9"/><path d="M12 7v6l4 2"/>',
  edit:'<path d="m4 16 11-11 4 4L8 20H4zm9-9 4 4"/>',
  database:'<ellipse cx="12" cy="5" rx="8" ry="3"/><path d="M4 5v13c0 4 16 4 16 0V5M4 11c0 4 16 4 16 0"/>',
  check:'<path d="m4 12 5 5L20 6"/>', close:'<path d="m6 6 12 12M6 18 18 6"/>',
  refresh:'<path d="M20 10a8 8 0 1 0-1 7m2-14v7h-7"/>',
  shield:'<path d="m12 3 8 3v6c0 5-5 8-8 9-3-1-8-4-8-9V6z"/><path d="m8 12 3 3 5-6"/>',
  filter:'<path d="M3 5h18l-7 8v6l-4 2v-8z"/>'
};
const modeIcons={research:"search",catalog:"book",scan:"globe",directory:"directory",registry:"company"};
function icon(name){return `<svg class="ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${ICONS[name]||""}</svg>`;}
function escape(value){return String(value??"").replace(/[&<>"']/g,ch=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"})[ch]);}
function safeLink(value,label,cls="source-link"){
  if(!value)return "";
  try{
    const url=new URL(value);
    if(!["https:","http:"].includes(url.protocol)||url.username||url.password||!url.hostname.includes("."))return "";
    const demoHost=["northline-studios.example","directory.prospectra.example"].includes(url.hostname);
    const dest=demoHost?"/demo-source?url="+encodeURIComponent(url.href):url.href;
    return `<a class="${cls}" href="${escape(dest)}" target="_blank" rel="noopener noreferrer" title="${escape(url.href)}">${escape(label||url.hostname)} ${icon("external")}</a>`;
  }catch{return "";}
}
function button(label,action,variant="",opts={}){
  return `<button type="button" class="btn ${variant}" data-action="${action}"${opts.id!=null?` data-id="${escape(opts.id)}"`:""}${opts.disabled?" disabled":""}>${opts.icon?icon(opts.icon):""}${escape(label)}</button>`;
}
function field(label,name,value="",placeholder="",options={}){
  return `<label class="field ${options.wide?"wide":""}">${escape(label)}<input type="${options.type||"text"}" name="${escape(name)}" value="${escape(value)}" placeholder="${escape(placeholder)}" ${options.required?"required":""} ${options.secret?'autocomplete="off" spellcheck="false"':""} maxlength="${options.max||512}"></label>`;
}
function option(value,label,chosen){return `<option value="${escape(value)}"${value===chosen?" selected":""}>${escape(label)}</option>`;}
function chip(label,cls=""){return `<span class="chip ${cls}">${escape(label)}</span>`;}
function tile(name){return `<span class="tile-icon">${icon(name)}</span>`;}
function heading(title,description,actions=""){return `<div class="page-head"><div><h1>${escape(title)}</h1><p>${escape(description)}</p></div>${actions?`<div class="actions">${actions}</div>`:""}</div>`;}
function empty(name,title,description,action=""){return `<div class="empty">${tile(name)}<h3>${escape(title)}</h3><p>${escape(description)}</p>${action?`<div class="actions">${action}</div>`:""}</div>`;}
function dateLabel(value){
  if(!value)return "";
  const date=new Date(value.length===10?value+"T12:00:00":value);
  return isNaN(date.getTime())?value:date.toLocaleDateString(undefined,{month:"short",day:"numeric",year:"numeric"});
}
const route=()=>location.hash.slice(1).split("/");
let view=Object.hasOwn(VIEWS,route()[0])?route()[0]:"discover";
let demo=sessionStorage.getItem("prospectra.mode")==="demo";
let state={leads:[],review:[],runs:[],history:[]};
let projectId=view==="review"?route()[1]||"":"", projectRows=null, reviewContactFilter="";
let ready=false,mode="research",liveJob=null,jobBusy=false,epoch=0,toastTimer,registryConfigured=false,firecrawlAvailable=false,codexAvailable=false;
let importCSV="",importTitle="",restoreBackup=null,activeDrawer=null;
let filters={},selected=new Set(),page=0;
let searchScope="working";
const searchParams={research:{},catalog:{},scan:{},directory:{},registry:{}};
function jobKey(){return "prospectra.job."+(demo?"demo":"private");}
function busy(){return jobBusy||["queued","running"].includes(liveJob?.status);}
async function api(path,payload){
  const options={headers:{"X-Prospectra-Workspace":demo?"demo":"private"}};
  if(payload!==undefined){options.method="POST";options.headers["Content-Type"]="application/json";options.body=JSON.stringify(payload);}
  let response;
  try{response=await fetch("/api/"+path,options);}catch{throw Error("The local service is unavailable. Reopen PROSPECTRA, then retry.");}
  let data;try{data=await response.json();}catch{throw Error("The local service returned an unreadable response.");}
  if(!response.ok)throw Error(data.error||"The request could not be completed.");
  return data;
}
const action=(name,payload)=>api("workspace/"+name,payload);
async function refresh(){
  const token=epoch,update=await api("workspace");
  if(token!==epoch)return;
  state=update;ready=true;
  if(view==="review"&&projectId){
    if(state.runs.some(run=>run.id===projectId)){await loadProject(projectId);return;}
    projectId="";projectRows=null;navigate("review");return;
  }
  render();
}
function notice(message,error=false){
  if(error&&$("#modal").open){let el=$("#modal .modal-error");if(el){el.textContent=message;el.scrollIntoView({block:"nearest"});return;}}
  const el=$("#toast");el.textContent=message;el.classList.add("visible");clearTimeout(toastTimer);toastTimer=setTimeout(()=>el.classList.remove("visible"),error?9000:4200);
}
function navigate(dest){
  if(!Object.hasOwn(VIEWS,dest))return;
  const changed=dest!==view;
  view=dest;page=0;selected.clear();
  if(changed)window.scrollTo(0,0);
  const hash=dest+(dest==="review"&&projectId?"/"+projectId:"");
  if(location.hash.slice(1)!==hash)history.replaceState(null,"","#"+hash);
  render();
}
function syncShell(){
  $("#primary-nav").innerHTML=["discover","review","finder","saved"].map(key=>`<button class="nav" data-view="${key}">${icon(key)}<span>${VIEWS[key]}</span>${key==="review"||key==="saved"?`<span class="count">${key==="review"?state.runs.length:state.leads.filter(r=>r.saved).length}</span>`:""}</button>`).join("");
  document.querySelectorAll(".nav[data-view]").forEach(el=>{const active=view===el.dataset.view;el.classList.toggle("active",active);if(active)el.setAttribute("aria-current","page");else el.removeAttribute("aria-current");});
  $("#crumb").textContent=VIEWS[view];
  $("#workspace-name").textContent=demo?"Demo workspace":"Private workspace";
  $("#mode-banner").innerHTML=demo?`<span>Synthetic demo workspace</span><button class="text-btn" data-action="leave-demo">Return to my workspace</button>`:"";
}
function modal(title,sub,body,foot="",drawer=false){
  const el=$("#modal");el.className=drawer?"drawer":"";
  el.innerHTML=`<div class="dialog-head"><div><h2 id="dialog-title">${escape(title)}</h2>${sub?`<p>${escape(sub)}</p>`:""}</div><button class="icon-btn" data-action="close" aria-label="Close dialog">${icon("close")}</button></div><div class="modal-error note error" role="alert"></div><div class="dialog-body">${body}</div>${foot?`<div class="dialog-foot">${foot}</div>`:""}`;
  if(!el.open)el.showModal();el.scrollTop=0;
}
function download(name,contents,type){
  const native=window.webkit?.messageHandlers?.saveFile;
  if(native){native.postMessage({name,text:contents});return;}
  const url=URL.createObjectURL(new Blob([contents],{type}));
  const a=document.createElement("a");a.href=url;a.download=name;document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),3000);
}
function readHistory(){
  const entries=state.history.slice(0,5);
  if(!entries.length)return `<div class="small-empty">${tile("clock")}<div><strong>No activity yet</strong><p class="small">Completed research and review actions will appear here.</p></div></div>`;
  return entries.map(h=>`<div class="history-line">${tile("clock")}<div class="grow"><strong>${escape(h.action||h.kind||"Workspace update")}</strong>${h.detail||h.summary?`<div class="meta">${escape(h.detail||h.summary)}</div>`:""}</div><time>${escape(dateLabel(h.date||h.created_at||h.timestamp||h.time||""))}</time></div>`).join("");
}
function readerControl(value){
  if(demo||!firecrawlAvailable)return "";
  return `<label class="field">Website reader<select name="reader">${option("firecrawl","Built-in + Firecrawl Local",value||"firecrawl")}${option("builtin","Built-in reader",value||"firecrawl")}</select></label>`;
}
const discoveryHelp={
  web:"Sends search terms to Firecrawl. Add a Firecrawl API key in Search options for larger searches.",
  codex:"Uses your Codex sign-in and sends market keywords to OpenAI.",
  local:"Searches the built-in guide and any directory you specify."
};
function discoverForm(){
  const values=searchParams[mode];let fields="",help="",submit="",extras="",advanced="";
  if(mode==="research"){
    const source=values.discovery==="codex"&&!codexAvailable?"web":values.discovery||(codexAvailable?"codex":"web");
    const saved="people_search" in values;
    const people=saved?(values.people_search==="deep"&&!codexAvailable?"registry":values.people_search):(codexAvailable?"deep":"registry");
    const checkEmail=saved?values.check_email==="on":true;
    const aiReview=saved?values.ai_review==="on":true;
    fields=`<label class="field wide">What do you sell?<textarea rows="3" name="product" required maxlength="1000" placeholder="e.g. Scheduling software for animation studios managing several productions">${escape(values.product||"")}</textarea></label>`+
      field("Location (optional)","location",values.location,"e.g. United Kingdom")+
      `<label class="field">Websites to check<select name="max_sites">${[10,20,40,100,200,300].map(n=>option(String(n),`Up to ${n}`,values.max_sites||"100")).join("")}</select><span class="meta">Results save as each batch finishes.</span></label>`+
      `<label class="field wide">Discovery source<select name="discovery" aria-describedby="discovery-help">${option("web","Web search with Firecrawl",source)}${codexAvailable?option("codex","Web search with Codex",source):""}${option("local","UK guide and directories",source)}</select><span id="discovery-help" class="meta">${escape(discoveryHelp[source])}</span></label>`+
      `<label class="field wide">Find decision-makers<select name="people_search">${codexAvailable?option("deep","Deep web search, Companies House and websites",people):""}${option("registry","Companies House and company websites",people)}${option("","Company contacts only",people)}</select><span class="meta">Deep search uses your Codex sign-in. Every name, email and number links to the page that published it.</span></label>`+
      (codexAvailable?`<label class="field wide check-field"><input type="checkbox" name="ai_review"${aiReview?" checked":""}> Read each website with AI to judge fit and find the team<span class="meta">Sends the text of pages already read to OpenAI through your Codex sign-in. Every match quotes the page.</span></label>`:"")+
      `<label class="field wide check-field"><input type="checkbox" name="check_email"${checkEmail?" checked":""}> Check predicted work emails with each company's mail server<span class="meta">Confirms the mailbox exists without sending a message.</span></label>`;
    advanced=field("Target industry (optional)","industry",values.industry,"e.g. Digital marketing agencies")+
      field("Decision-maker role (optional)","role",values.role,"Inferred from your brief")+field("Buying signal (optional)","signals",values.signals,"e.g. Hiring a CRM specialist")+
      field("Project name (optional)","title",values.title,"e.g. UK CRM agencies",{wide:true})+
      field("Trade directory URL (optional)","url",values.url,"https://association.org/members",{wide:true})+
      `<div class="wide firecrawl-key" ${source==="web"?"":"hidden"}>${field("Firecrawl API key (optional)","firecrawl_key","","For larger web searches",{type:"password",secret:true,wide:true})}</div>`+
      (codexAvailable?`<label class="field wide">Research planner<select name="planner" aria-describedby="planner-privacy">${option("codex","Codex CLI via ChatGPT",values.planner||"codex")}${option("local","On this Mac",values.planner||"codex")}</select><span id="planner-privacy" class="meta">Choosing Codex sends your brief and criteria to OpenAI. Your saved lead records and contact evidence stay on this Mac.</span></label>`:"");
    submit="Research leads";
  }else if(mode==="catalog"){
    fields=field("Industry or sector","sector",values.sector,"e.g. Film & TV")+field("Location","location",values.location,"e.g. Bristol")+field("Target role","role",values.role,"e.g. Producer")+field("Company keyword","query",values.query,"Company name");
    help="Search a small, curated guide to UK businesses by sector, location or team function.";submit="Find companies";
  }else if(mode==="scan"){
    fields=field("Official company website","site",values.site,"example.co.uk",{required:true})+field("Company name (optional)","company",values.company,"Name as published")+readerControl(values.reader);
    help="Scan public contact and team pages on the official domain. Check that the site permits this research.";submit="Scan website";
  }else if(mode==="directory"){
    fields=field("Public directory URL","url",values.url,"https://association.org/members",{required:true,wide:true});
    if(values.url===ANIMATION_DIRECTORY){
      fields+=field("Location","location",values.location,"e.g. United Kingdom")+field("Studio keyword","query",values.query,"e.g. stop motion");
      help="Search animation studio listings from AnimStudios.org (CC BY 4.0).";
    }else{
      extras=button("Use the animation directory","animation-directory","",{icon:"directory"});
      help="Use a trade directory that permits collection and links to company websites.";
    }
    submit="Find companies";
  }else{
    fields=field("Company keyword","query",values.query,"e.g. Production")+field("Registered location","location",values.location,"e.g. London")+`<label class="field">Industry<select name="sector">${option("","Any industry",values.sector)}${["Film & TV","Podcast & audio","Advertising","Software","Talent & management"].map(s=>option(s,s,values.sector)).join("")}</select></label>`+field(registryConfigured?"Override configured key (optional)":"Companies House REST API key","key","","Enter API key",{type:"password",secret:true,required:!registryConfigured});
    help="Find active UK legal entities. Confirm an official website to research their contacts.";submit="Search register";
  }
  return `<form id="discover-form" class="pad"><div class="form-grid">${fields}</div>${advanced?`<details class="form-help"><summary>Search options</summary><div class="form-grid form-help">${advanced}</div></details>`:""}${extras?`<div class="form-help">${extras}</div>`:""}<div class="form-foot">${help?`<p>${escape(help)}</p>`:""}<button type="submit" class="btn primary" ${busy()?"disabled":""}>${escape(submit)} ${icon("arrow")}</button></div></form>`;
}
function buyerProfile(plan){
  if(!plan)return "";
  const criteria=[["Likely buyers",plan.industry],["Location",plan.location],["Decision-makers",plan.role],
    ["Work they already do",plan.workflow],["Buying signals",plan.signal]];
  const warning=plan.planner_notice?`<p class="small" role="status">${escape(plan.planner_notice)}</p>`:"";
  return warning+`<details class="form-help"><summary>Buyer profile · ${escape(plan.mode)}</summary><dl>${criteria
    .filter(([,values])=>values?.length).map(([label,values])=>`<dt>${label}</dt><dd>${escape(values.join(", "))}</dd>`).join("")}</dl></details>`;
}
function jobPanel(){
  const j=liveJob;if(!j)return "";
  const pending=["running","queued"].includes(j.status),failed=j.status==="failed";
  const limited=Boolean(j.search_warning);
  const label=failed?"Research stopped":pending?(j.status==="queued"?"Research queued":"Research in progress"):limited?"Web search stopped early":"Research complete";
  const count=j.pending_count??j.count??0;
  const current=j.stats?.budget?`${j.stats.people||0} people with contacts · ${j.stats.checked} sites checked · ${j.stats.discovered} found · ${j.stats.outreach} outreach leads · ${j.stats.queries} searches`:"Checking the selected source…";
  const detail=failed?(j.error||"The source could not be read."):(pending?current:(j.summary||`${count} ${count===1?"candidate":"candidates"} sent to review.`));
  const actions=pending||failed?(j.checkpoints?button("View results so far","open-project","",{icon:"review",id:j.id}):""):
    button(limited?"Open partial results":"Open project","open-project","",{icon:"review",id:j.id});
  const otherSource=limited&&j.discovery==="web"&&codexAvailable?button("Use Codex web search","choose-codex-search","",{icon:"search"}):"";
  return `<article class="panel job-panel"><div class="job-row">${tile(pending?"clock":failed||limited?"shield":"check")}<div class="grow"><strong>${escape(label)}</strong><p class="small" role="status">${escape(detail)}</p>${buyerProfile(j.plan)}${j.pages?.length?`<details><summary>Recent source activity</summary><ul>${j.pages.slice(-35).map(p=>`<li>${p.url?safeLink(p.url,p.url)+" · ":""}${escape(p.status)}</li>`).join("")}</ul></details>`:""}</div><div class="actions">${actions}${otherSource}</div></div></article>`;
}
function discoverView(){
  return heading("Discover companies","Find organisations and research the business contacts they publish.")+
    `<section class="panel discovery-panel"><div class="discovery-band"><div class="topography" aria-hidden="true">${"<i></i>".repeat(10)}</div><h2>Start your research</h2><p>Choose a source to find companies or scan an official website.</p></div><div class="modes" role="group" aria-label="Research source">${Object.keys(MODES).filter(m=>m!=="research"||!demo).map(m=>`<button class="mode" data-mode="${m}" aria-pressed="${mode===m}">${icon(modeIcons[m])}${MODES[m]}</button>`).join("")}</div>${discoverForm()}</section>
    <div id="job-slot">${jobPanel()}</div>
    <section class="demo-card">${tile("play")}<div class="grow"><h3>${demo?"Replay the sample directory":"Try the sample workspace"}</h3><p>Follow a synthetic studio from directory listing to sourced shortlist.</p></div>${button(demo?"Discover sample studio":"Open demo",demo?"demo-run":"enter-demo","",{icon:"arrow",disabled:busy()})}</section>
    <div class="section-head"><h2>Recent activity</h2></div><section class="panel">${readHistory()}</section>`;
}
function rowById(rows,id){return rows.find(r=>String(r.id)===String(id));}
function describeLead(r){return [r.name?r.company:"Organisation",r.role,r.sector,r.location].filter(Boolean).join(" · ");}
function contacts(row){return Array.isArray(row.contacts)?row.contacts:[];}
function contactRoutes(entries){
  const groups=new Map();
  entries.forEach((contact,index)=>{
    const value=String(contact.value||"").trim();
    const key=contact.type+"|"+(/phone/i.test(contact.type)?value.replace(/[^0-9x]/gi,""):value.toLowerCase());
    const group=groups.get(key)||{contact,entries:[],indexes:[]};
    group.entries.push(contact);group.indexes.push(index);groups.set(key,group);
  });
  return Array.from(groups.values()).sort((a,b)=>contactOrder(a.contact)-contactOrder(b.contact));
}
function contactOrder(contact){
  if(/^(Named work email|Direct business phone)$/.test(contact.type))return 0;
  if(contact.type==="Predicted work email")return contact.confidence==="Verified"?0:1;
  if(/^(Company inbox|Department inbox|Company phone)$/.test(contact.type))return 2;
  return 3;
}
function confidenceChip(c){
  if(c.type!=="Predicted work email")return c.line==="Mobile"?chip("Mobile","green"):"";
  return chip(c.confidence||"Best guess",c.confidence==="Verified"?"green":"amber");
}
function routeLabel(route){
  const c=route.contact;
  if(c.type==="Predicted work email")return "Predicted from "+(c.confidence==="Company pattern"?"company pattern":"name");
  return officeLabels(route)||c.type;
}
function primaryEvidence(route){
  return route.entries.find(c=>c.office)||route.entries.find(c=>/\/(?:contact(?:-us)?|get-in-touch)(?:[/?#]|$)/i.test(c.url||""))||route.contact;
}
function officeLabels(route){
  return [...new Set(route.entries.map(c=>c.office).filter(Boolean))].map(office=>office+" office").join(" / ");
}
function signalDetails(c){
  const fields=[["Confidence",c.confidence],["Line",c.line],["Office",c.office],["Scope",c.scope],["Source type",c.source_type],["Format",c.format],["Ownership evidence",c.ownership],["Deliverability",c.deliverability],["Permitted use",c.permitted_use],["Licence scope",c.licence_scope]];
  return `<details><summary>Verification details</summary><dl>${fields.filter(([,value])=>value).map(([label,value])=>`<dt>${escape(label)}</dt><dd>${escape(value)}</dd>`).join("")}</dl></details>`;
}
function evidence(route,selectable){
  const c=primaryEvidence(route);
  const others=route.entries.filter(item=>item!==c);
  const additional=others.length?`<details><summary>${others.length} more ${others.length===1?"observation":"observations"}</summary>${others.map(item=>`<div class="role-claim"><div class="meta">${escape([item.source_type,dateLabel(item.date)].filter(Boolean).join(" · "))}</div>${item.excerpt&&item.type!=="Business form"?`<p>${escape(item.excerpt)}</p>`:""}${safeLink(item.url,"View source")}${signalDetails(item)}</div>`).join("")}</details>`:"";
  const clickable=c.type==="Business form"?safeLink(c.value,"Open enquiry form"):c.type==="Professional profile"?safeLink(c.value,"Open professional profile"):"";
  const excerpt=c.type==="Business form"?"":c.excerpt;
  return `<div class="evidence"><div class="evidence-line">${selectable?`<input class="candidate-channel" type="checkbox" value="${route.indexes.join(",")}" aria-label="Keep ${escape(c.type)} ${escape(c.value)}" checked>`:""}<div class="grow">${chip(c.type,/Named|Direct/.test(c.type)?"green":"")}${confidenceChip(c)}<strong>${clickable||escape(c.value)}</strong><div class="meta">${escape([officeLabels(route),c.status,dateLabel(c.date)].filter(Boolean).join(" · "))}</div>${excerpt?`<p>${escape(excerpt)}</p>`:""}${c.url?`<div class="meta">${safeLink(c.url,"View source")}</div>`:""}${signalDetails(c)}${additional}</div></div></div>`;
}
function evidenceList(routes,selectable){
  const forms=routes.filter(route=>route.contact.type==="Business form");
  const shown=routes.filter(route=>route.contact.type!=="Business form");
  if(!shown.length&&forms.length)shown.push(forms.shift());
  return shown.map(route=>evidence(route,selectable)).join("")+
    (forms.length?`<details class="form-help"><summary>${shown.some(r=>r.contact.type==="Business form")?"Other enquiry forms":"Enquiry forms"} (${forms.length})</summary>${forms.map(route=>evidence(route,selectable)).join("")}</details>`:"");
}
function leadFields(r){
  return field("Company name","company",r.company,"Company",{required:true})+field("Official website","website",r.website,"example.co.uk")+
    (r.name?field("Full name","name",r.name,"Name",{required:true})+field("Role","role",r.role,"Role as published"):"")+
    field("Sector","sector",r.sector,"Industry or sector")+field("Location","location",r.location,"City or region");
}
function matchFlag(match){
  return chip(({new:"New record",duplicate:"Existing match",conflict:"Resolve match",suppressed:"Suppressed",restricted:"Restricted"})[match]||match||"New record",match==="conflict"?"amber":"");
}
function fitCard(fit){
  if(!fit?.possible)return "";
  const matches=(fit.matches||[]).map(m=>`<div class="role-claim"><strong>${escape(m.criterion)}</strong><div class="meta">${escape(m.text)}</div>${safeLink(m.url,"View evidence")}</div>`).join("");
  return `<div class="group"><div class="row-head"><h3>Lead fit</h3>${chip(fit.score+" / "+fit.possible+" fit points","green")}</div><p>${escape(fit.mode||"Research")} · Based on matched source evidence.</p>${matches}</div>`;
}
function outreachContact(r){
  return Boolean(r.outreach?.length);
}
function runLabel(run){
  const kind={research:"Lead research",scan:"Website scan",directory:"Directory",catalog:"UK source guide",registry:"UK register",import:"CSV import"};
  if(!run.time)return "Findings from before search history";
  const time=new Date(run.time);
  return `${kind[run.kind]||"Research"} · ${time.toLocaleString(undefined,{month:"short",day:"numeric",hour:"2-digit",minute:"2-digit"})}`;
}
function projectTitle(run){return run.title||runLabel(run);}
function projectList(){
  const headingActions=button("New search","discover","primary",{icon:"search"});
  const list=state.runs.map(run=>`<button class="project-row" data-action="open-project" data-id="${escape(run.id)}">
    ${tile(run.kind==="research"?"search":run.kind==="scan"?"globe":"directory")}
    <span class="grow"><strong>${escape(projectTitle(run))}</strong>${run.title?`<span class="meta">${escape(runLabel(run))}</span>`:""}</span>
    <span class="meta project-count">${run.count} ${run.count===1?"result":"results"}</span>${icon("arrow")}</button>`).join("");
  return heading("Search projects","Open a search to review its results or download its CSV.",headingActions)+
    `<section class="panel" aria-label="Search projects">${list||empty("search","No search projects yet","Completed searches will appear here.")}</section>`;
}
async function loadProject(id){
  const token=epoch;
  try{
    const result=await action("project",{id});
    if(token===epoch&&projectId===id&&view==="review"){projectRows=result.rows;render();}
  }catch(error){
    if(token===epoch&&projectId===id&&view==="review"){
      projectRows=null;
      const body=$("#project-body");
      if(body)body.innerHTML=empty("review","Project unavailable",error.message,button("Retry","open-project","",{id}));
    }
  }
}
async function openProject(id){
  projectId=id;projectRows=null;reviewContactFilter="";
  navigate("review");window.scrollTo(0,0);
  if(state.runs.some(run=>run.id===id))await loadProject(id);
  else await refresh();
}
function showProjects(){
  projectId="";projectRows=null;reviewContactFilter="";
  navigate("review");window.scrollTo(0,0);
}
function contactCells(routes, kind){
  const cells=routes.filter(({contact})=>kind==="email"?/inbox|email/i.test(contact.type):/phone/i.test(contact.type));
  if(!cells.length)return '<span class="meta">—</span>';
  return cells.map(route=>`<div class="route-cell"><strong>${escape(route.contact.value)}</strong>${confidenceChip(route.contact)}<span class="meta">${escape(routeLabel(route))}</span></div>`).join("");
}
function tableSources(r,routes){
  const entries=new Map();
  const direct=routes.filter(route=>/inbox|email|phone/i.test(route.contact.type));
  const other=routes.filter(route=>!/inbox|email|phone/i.test(route.contact.type));
  for(const route of direct.length?direct:other){
    const c=primaryEvidence(route);
    if(c.type==="Business form"&&[...entries.values()].some(labels=>labels.has("Enquiry form")))continue;
    const url=c.url||(["Business form","Professional profile"].includes(c.type)?c.value:"");
    if(!url)continue;
    const kind=c.type==="Business form"?"Enquiry form":c.type==="Professional profile"?"Professional profile":c.type==="Predicted work email"?"Name source":/phone/i.test(c.type)?"Phone source":"Email source";
    if(!entries.has(url))entries.set(url,new Set());
    entries.get(url).add(kind);
  }
  if(r.name&&r.role_source_url){
    if(!entries.has(r.role_source_url))entries.set(r.role_source_url,new Set());
    entries.get(r.role_source_url).add("Role source");
  }
  if(!entries.size&&r.source_url)entries.set(r.source_url,new Set([r.name?"Role source":"Company source"]));
  return [...entries].slice(0,4).map(([url,labels])=>`<div>${safeLink(url,labels.has("Email source")&&labels.has("Phone source")?"Email and phone source":[...labels].join(" / "))}</div>`).join("")||
    '<span class="meta">No source link</span>';
}
function reviewView(){
  const group=state.runs.find(r=>r.id===projectId);
  if(!group)return projectList();
  const scoped=projectRows||[];
  const fallbackCount=scoped.filter(r=>!outreachContact(r)).length;
  const readyCount=scoped.length-fallbackCount;
  const peopleCount=scoped.filter(r=>r.name&&outreachContact(r)).length;
  const filter=reviewContactFilter||(["research","scan"].includes(group.kind)?(peopleCount?"people":"direct"):"all");
  const entries=scoped.filter(r=>filter==="all"||(filter==="named"?!!r.name:filter==="people"?r.name&&outreachContact(r):
    filter==="direct"?outreachContact(r):!outreachContact(r)));
  const rows=entries.map(r=>{
    const channels=filter==="direct"||filter==="people"?r.outreach:contacts(r);
    const routes=contactRoutes(channels);
    return `<tr class="review-row"><td><h3>${escape(r.company)}</h3><p class="meta">${escape(r.location||r.sector||"")}</p></td>
      <td>${r.name?`<strong>${escape(r.name)}</strong><p class="meta">${escape(r.role||"")}</p>`:'<span class="meta">Company contact</span>'}</td>
      <td>${contactCells(routes,"email")}</td><td>${contactCells(routes,"phone")}</td><td>${tableSources(r,routes)}</td>
      <td class="review-actions">${r.research_fit?.possible?chip(r.research_fit.score+" / "+r.research_fit.possible+" fit","green"):""}
      ${r.decision==="accepted"?button("Open lead","open","xs",{id:r.lead_id}):button("Review","inspect-review","xs",{id:r.id})}</td></tr>`;
  }).join("");
  const controls=`<div class="review-controls"><label class="field">Show<select id="review-contact-filter">
    ${option("people",`People to contact (${peopleCount})`,filter)}${option("direct",`All outreach leads (${readyCount})`,filter)}${option("other",`Research only (${fallbackCount})`,filter)}
    ${option("all","All findings",filter)}${option("named","Named people",filter)}</select></label>
    ${!["direct","people"].includes(filter)&&scoped.length?button("Download all findings CSV","project-research-export","",{id:group.id,icon:"download"}):""}</div>`;
  const actions=(group.id==="earlier"?"":button("Rename","rename-project","",{id:group.id,icon:"edit"}))+
    button("Download outreach CSV","project-export","primary",{id:group.id,icon:"download",disabled:!readyCount});
  const summary=group.kind==="research"&&!group.summary.includes("with no readable pages")?
    (group.summary.match(/^.*?Checked \d+ of \d+ company sites\./)?.[0]||""):group.summary;
  return `<div class="project-back">${button("All projects","projects","bare")}</div>`+
    heading(projectTitle(group),group.title?runLabel(group):"",actions)+
    `<section class="panel" id="project-body">${projectRows===null?'<p class="pad" role="status">Opening project…</p>':controls}${summary?`<p class="meta review-summary">${escape(summary)}</p>`:""}`+
    (rows?`<div class="table-scroll"><table class="review-table"><thead><tr><th>Company</th><th>Person / role</th><th>Email</th><th>Phone</th><th>Sources</th><th>Review</th></tr></thead><tbody>${rows}</tbody></table></div>`:
    projectRows===null?"":empty("review",filter==="people"?"No named people with contact details yet":filter==="direct"&&fallbackCount?"No outreach leads in this search":scoped.length?"No results in this view":"No results in this project",
      filter==="direct"&&fallbackCount?"Open Research only to see the findings and their sources.":scoped.length?"Choose another contact view.":""))+"</section>";
}
function openReview(id){
  const r=rowById(state.review,id);if(!r)return;
  activeDrawer={type:"review",id};
  const routes=contactRoutes(contacts(r));
  const matches=r.matches||[];
  let conflict="";
  if(r.match==="conflict")conflict=`<div class="group"><h3>Resolve identity</h3><div class="note warn">${escape(r.reason||"Multiple records could match. Choose how to keep this evidence.")}</div><label class="field form-help">Apply this finding to<select required name="resolution"><option value="">Choose a record</option><option value="separate">Keep as a separate record</option>${matches.map(m=>option("link:"+m.id,[m.name||m.company,m.name&&m.company,m.role].filter(Boolean).join(" · "),"")).join("")}</select></label></div>`;
  else if(r.match==="duplicate")conflict=`<div class="group"><div class="note">${escape(r.reason||"This finding matches an existing record. Accept it to add its evidence.")}</div></div>`;
  const lookup=!outreachContact(r)&&r.website?button("Research contacts","review-contact-scan","",{icon:"search",id,disabled:busy()}):"";
  const channels=`<div class="group"><div class="row-head"><h3>Contact evidence</h3>${lookup}</div>
    <p>${outreachContact(r)?"Keep the channels supported by the source.":"This finding has no source-backed email or phone."}</p>
    ${evidenceList(routes,true)}</div>`;
  const body=`<form id="review-form" data-id="${escape(id)}">${channels}<div class="group"><div class="row-head"><h3>Record source</h3>${matchFlag(r.match)}</div><p>${escape(r.source||"Local source")} ${r.observed?"· "+escape(dateLabel(r.observed)):""}</p>${safeLink(r.source_url,r.source_url)}</div>${fitCard(r.research_fit)}${conflict}<div class="group"><h3>Record details</h3><div class="form-grid">${leadFields(r)}</div></div></form>`;
  modal(r.name||r.company,"Review candidate · "+describeLead(r),body,
    button("Reject","reject","danger",{id})+`<button class="btn primary" type="submit" form="review-form">${icon("check")} Accept finding</button>`,true);
}
function visibleRows(){
  const query=(filters.query||"").trim().toLowerCase().split(/\s+/).filter(Boolean);
  return state.leads.filter(r=>{
    if(view==="saved"&&!r.saved)return false;
    if(view==="finder"&&((searchScope==="working"&&!r.usable)||(searchScope==="research"&&r.usable)))return false;
    if(["company","role","location","sector"].some(k=>filters[k]&&filters[k]!==r[k]))return false;
    if(filters.route&&!contacts(r).some(c=>c.type===filters.route))return false;
    const text=[r.company,r.name,r.website,r.role,r.sector,r.location].join(" ").toLowerCase();
    return query.every(k=>text.includes(k));
  });
}
function filterFor(key,label,values){
  return `<select aria-label="${escape(label)}" data-filter="${key}">${option("","All "+label.toLowerCase(),filters[key]||"")}${values.map(v=>option(v,v,filters[key])).join("")}</select>`;
}
function leadRow(r){
  const types=[...new Set(contacts(r).map(c=>c.type))];
  return `<tr><td><input type="checkbox" data-select-id="${escape(r.id)}" aria-label="Select ${escape(r.name||r.company)}"${selected.has(String(r.id))?" checked":""}${r.usable?"":" disabled"}></td><td><button class="lead-name" data-action="open" data-id="${escape(r.id)}">${escape(r.name||r.company)}</button><div class="meta">${escape(r.name?r.company:(r.website||r.location||"Organisation"))}</div></td><td>${escape(r.role||r.sector||"—")}<div class="meta">${escape(r.location||"")}</div></td><td><div class="chips">${types.length?types.map(t=>chip(t,/Named|Direct/.test(t)?"green":"")).join(""):chip("Research only","amber")}</div></td><td><button class="icon-btn" data-action="bookmark" data-id="${escape(r.id)}" aria-label="${r.saved?"Remove from shortlist":"Save to shortlist"}" title="${r.saved?"Remove from shortlist":"Save to shortlist"}" aria-pressed="${!!r.saved}"${!r.usable&&!r.saved?" disabled":""}>${icon("saved")}</button></td></tr>`;
}
function renderTable(){
  const section=$("#results");if(!section)return;
  const eligible=visibleRows(),exportable=eligible.filter(r=>r.usable);
  const endPage=Math.max(0,Math.ceil(eligible.length/PAGE_SIZE)-1);page=Math.min(Math.max(0,page),endPage);
  const chosen=new Set(exportable.map(r=>String(r.id)));selected=new Set([...selected].filter(id=>chosen.has(id)));
  const slice=eligible.slice(page*PAGE_SIZE,(page+1)*PAGE_SIZE);
  if(!eligible.length){
    const hasFilters=Object.values(filters).some(Boolean);
    let title=hasFilters?"No matches":view==="saved"?"Your shortlist is empty":searchScope==="research"?"No leads awaiting research":"No working leads yet";
    let desc=hasFilters?"Clear a filter or try a broader search.":view==="saved"?"Open a lead with a usable channel and choose Save to shortlist.":searchScope==="research"?"Accepted companies without a usable channel will appear here.":"Review published channels to build your working list.";
    let next=hasFilters?button("Clear filters","clear-filters"):view==="saved"?button("Open lead finder","finder"):button("Discover companies","discover","primary");
    if(!hasFilters&&view==="finder"&&searchScope==="working"&&state.leads.some(r=>!r.usable))next=button("Open research records","research","primary");
    section.innerHTML=empty("finder",title,desc,next);return;
  }
  const all=exportable.length>0&&selected.size===exportable.length;
  section.innerHTML=`<div class="list-toolbar"><label><input type="checkbox" id="select-all" aria-label="Select all filtered working leads"${all?" checked":""}${exportable.length?"":" disabled"}>${selected.size?selected.size+" selected":eligible.length+" records"}</label>${button(selected.size?"Export selected":"Export filtered","export","xs",{icon:"download",disabled:!exportable.length})}</div><div class="table-scroll"><table class="lead-table"><thead><tr><th aria-label="Select"></th><th>Lead</th><th>Role or sector</th><th>Contact channels</th><th aria-label="Shortlist"></th></tr></thead><tbody>${slice.map(leadRow).join("")}</tbody></table></div><div class="foot"><span>${page*PAGE_SIZE+1}–${Math.min((page+1)*PAGE_SIZE,eligible.length)} of ${eligible.length}</span><div class="actions">${button("Previous","prev","xs",{disabled:!page})}${button("Next","next","xs",{disabled:page>=endPage})}</div></div>`;
  $("#select-all").indeterminate=selected.size>0&&!all;
}
function finderView(){
  const saved=view==="saved",data=state.leads;
  const metric=(label,n)=>`<div class="metric"><span>${label}</span><strong>${n.toLocaleString()}</strong></div>`;
  const unique=k=>[...new Set(data.map(r=>r[k]).filter(Boolean))].sort((a,b)=>a.localeCompare(b));
  return heading(saved?"Shortlist":"Lead finder",saved?"Export selected or filtered leads with their source evidence.":"Search working leads or return to companies that still need contact research.")+
    (!saved?`<div class="metric-strip">${metric("Working leads",data.filter(r=>r.usable).length)}${metric("Research only",data.filter(r=>!r.usable).length)}${metric("Shortlisted",data.filter(r=>r.saved).length)}</div>`:"")+
    `<section class="panel">${saved?"":`<div class="modes" role="group" aria-label="Record scope">${[["working","Working leads"],["research","Research only"],["all","All records"]].map(([v,l])=>`<button class="mode" aria-pressed="${v===searchScope}" data-scope="${v}">${l}</button>`).join("")}</div>`}
    <div class="filters"><div class="search-field">${icon("search")}<input type="search" id="query" aria-label="Search leads" placeholder="Search name, company, role or location" value="${escape(filters.query||"")}"></div><div class="filter-row">${filterFor("company","Companies",unique("company"))}${filterFor("sector","Sectors",unique("sector"))}${filterFor("location","Locations",unique("location"))}${filterFor("role","Roles",unique("role"))}${filterFor("route","Channels",CHANNELS)}</div></div><div id="results"></div></section>`;
}
function openLead(id){
  const r=rowById(state.leads,id);if(!r)return;
  activeDrawer={type:"lead",id};
  const cs=contacts(r),org=cs.filter(c=>c.scope==="company"),personal=cs.filter(c=>c.scope!=="company");
  function list(label,items){return `<div class="group"><h3>${label}</h3>${items.length?evidenceList(contactRoutes(items),false):`<p>No ${label.toLowerCase()} on file.</p>`}</div>`;}
  const claims=r.claims||[];
  const fit=[...(r.record_sources||[])].reverse().find(s=>s.research_fit)?.research_fit;
  const claimSection=claims.length?`<div class="group"><h3>Role and employer evidence</h3>${claims.map(c=>`<div class="role-claim"><strong>${escape([c.role,c.company].filter(Boolean).join(" · ")||"Employer claim")}</strong><div class="meta">${escape([c.relationship,c.status,dateLabel(c.date)].filter(Boolean).join(" · "))}</div>${safeLink(c.url,"View source")}</div>`).join("")}</div>`:"";
  const body=`<div class="group"><div class="actions">${chip(r.usable?"Working lead":"Research only",r.usable?"green":"amber")}${r.saved?chip("Shortlisted","green"):""}</div><dl>${[["Organisation",r.company],["Sector",r.sector],["Location",r.location],["Registered number",r.registry_number],["Record source",r.source]].filter(([,v])=>v).map(([l,v])=>`<dt>${l}</dt><dd>${escape(v)}</dd>`).join("")}</dl><div class="actions form-help">${safeLink(r.website,"Official website")}${safeLink(r.source_url,"Record source")}</div></div>
    ${fitCard(fit)}${list("Company routes",org)}${r.name||personal.length?list("Individual routes",personal):""}${claimSection}
    <div class="group"><h3>Research this company</h3><p>Scan its official site and review any new evidence.</p><form id="lead-scan" data-id="${escape(r.id)}" class="stack form-help">${field("Official website","site",r.website,"example.co.uk",{required:true})}${readerControl()}<div><button type="submit" class="btn primary"${busy()?" disabled":""}>${icon("globe")} Scan website</button></div></form></div>`;
  modal(r.name||r.company,describeLead(r),body,button("Edit details","edit","",{id,icon:"edit"})+button(r.saved?"Remove from shortlist":"Save to shortlist","bookmark","primary",{id,icon:"saved",disabled:!r.usable&&!r.saved}),true);
}
function editLead(id){
  const r=rowById(state.leads,id);if(!r)return;
  activeDrawer={type:"edit",id};
  modal("Edit lead",r.name||r.company,`<form id="edit-form" data-id="${escape(id)}" class="form-grid">${leadFields(r)}</form>`,button("Cancel","open","",{id})+`<button type="submit" form="edit-form" class="btn primary">Save changes</button>`);
}
function settingsView(){
  const row=(ico,title,description,actions)=>`<div class="setting">${tile(ico)}<div class="grow"><h3>${title}</h3><p>${description}</p><div class="actions">${actions}</div></div></div>`;
  return heading("Workspace settings","Manage local imports, backups and contact restrictions.")+
    `<section class="panel">${row("database",demo?"Synthetic demo database":"Private database","This workspace stores leads and evidence in SQLite on this Mac. Backups and exports contain your selected data.",button("Back up workspace","backup","",{icon:"download"})+button("Restore backup","restore-file"))}
    ${row("upload","Import leads","Preview duplicates and ambiguous matches before opening the import project.",button("Import CSV","import","",{icon:"upload"})+button("Download CSV template","template"))}
    ${row("shield","Suppress a contact value","Remove a restricted email, number or profile from working records and block the same value on future imports and scans.",button("Suppress a value","suppress-form"))}
    ${!demo?row("globe","Firecrawl Local",firecrawlAvailable?"Available on this Mac for supplemental page reads.":"Install Firecrawl Local for supplemental page reads.",safeLink("https://docs.firecrawl.dev/quickstarts/firecrawl-local","Firecrawl Local setup")):""}
    ${!demo?row("search","Research planner",codexAvailable?
      "Codex CLI is installed. Choose it for web discovery or buyer planning in Lead research.":
      "The local planner uses Apple Intelligence when available. Install Codex CLI and sign in to add it as a planning option.",
      safeLink("https://developers.openai.com/codex/cli","Codex CLI documentation")):""}
    ${row("play","Synthetic demo","The sample directory and studio pages run offline in their own database.",button(demo?"Return to my workspace":"Open demo",demo?"leave-demo":"enter-demo"))}</section>`;
}
function render(){
  syncShell();if(!ready)return;
  document.title=VIEWS[view]+" · PROSPECTRA";$("#view").setAttribute("aria-busy","false");
  $("#view").innerHTML=view==="discover"?discoverView():view==="review"?reviewView():view==="settings"?settingsView():finderView();
  if(view==="finder"||view==="saved")renderTable();
}
function rememberForm(){
  const form=$("#discover-form");if(!form)return;
  const fields=Object.fromEntries(new FormData(form));delete fields.key;delete fields.firecrawl_key;searchParams[mode]=fields;
}
function updateJobPanel(){
  const slot=$("#job-slot");if(slot)slot.innerHTML=jobPanel();
}
async function watchJob(id,token){
  try{
    let failures=0;
    while(token===epoch){
      let j;
      try{j=await api("jobs/"+encodeURIComponent(id));failures=0;}
      catch(e){if(++failures>=3)throw e;await new Promise(done=>setTimeout(done,850));continue;}
      if(token!==epoch)return;
      const saved=(j.checkpoints||0)>(liveJob?.checkpoints||0);
      liveJob=j;updateJobPanel();
      if(!["queued","running"].includes(j.status)){
        sessionStorage.removeItem(jobKey());
        await refresh();
        if(view!=="discover")notice(j.status==="complete"?(j.summary||"Research complete. Open Projects."):j.error,j.status==="failed");
        return;
      }
      if(saved&&view==="review")await refresh();
      await new Promise(done=>setTimeout(done,600));
    }
  }catch(e){
    if(token!==epoch)return;
    liveJob={id,status:"failed",error:e.message};sessionStorage.removeItem(jobKey());render();notice(e.message,true);
  }
}
async function startJob(kind,params){
  if(busy()){notice("Research is already running. Open Discover to see its progress.");return;}
  const token=epoch;
  jobBusy=true;liveJob={status:"queued",count:0};render();
  try{
    const created=await api("jobs",{...params,kind});if(token!==epoch)return;
    liveJob={...created,count:0};sessionStorage.setItem(jobKey(),created.id);
    void watchJob(created.id,token);
  }catch(e){if(token===epoch){liveJob={status:"failed",error:e.message};render();}throw e;}
  finally{if(token===epoch){jobBusy=false;updateJobPanel();if(!busy())render();}}
}
async function scanCandidate(row,site,reader){
  if(!row||!site)return;
  if(busy()){notice("Research is already running. Open Discover to see its progress.");return;}
  $("#modal").close();
  mode="scan";searchParams.scan={site,company:row.company,reader};navigate("discover");
  await startJob("scan",{site,company:row.company,name:row.name,reader,sector:row.sector,
    location:row.location,registry_number:row.registry_number});
}
async function switchWorkspace(target){
  if(demo===target)return;
  epoch++;demo=target;sessionStorage.setItem("prospectra.mode",demo?"demo":"private");
  liveJob=null;jobBusy=false;ready=false;mode=target?"directory":"research";state={leads:[],review:[],runs:[],history:[]};activeDrawer=null;projectId="";projectRows=null;reviewContactFilter="";
  importCSV="";importTitle="";restoreBackup=null;filters={};searchScope="working";for(const k of Object.keys(searchParams))searchParams[k]={};
  $("#modal").close();navigate("discover");$("#view").innerHTML="<p>Opening your workspace…</p>";
  await refresh();
  const pending=sessionStorage.getItem(jobKey());
  if(pending){liveJob={id:pending,status:"running"};render();void watchJob(pending,epoch);return;}
  if(demo){
    if(state.review.length){navigate("review");return;}
    if(state.leads.some(r=>r.saved)){navigate("saved");return;}
    if(state.leads.length){searchScope="all";navigate("finder");return;}
    await runDemoDirectory();
  }
}
async function runDemoDirectory(){
  if(!demo)return;
  navigate("discover");mode="directory";searchParams.directory={url:DEMO_DIRECTORY};await startJob("directory",{url:DEMO_DIRECTORY});
}
async function accept(form){
  const id=form.dataset.id,r=rowById(state.review,id);if(!r)return;
  const data=Object.fromEntries(new FormData(form)),resolution=data.resolution||"";delete data.resolution;
  const edits=Object.fromEntries(Object.entries(data).filter(([key,value])=>value!==(r[key]||"")));
  const checked=new Set([...form.querySelectorAll(".candidate-channel:checked")].flatMap(el=>el.value.split(",").map(Number)));
  if(checked.size!==contacts(r).length)edits.contacts=contacts(r).filter((_,i)=>checked.has(i));
  const payload={id:r.id,decision:"accept",edits};
  if(resolution==="separate")payload.resolution="separate";
  else if(resolution.startsWith("link:")){payload.resolution="link";payload.target_id=resolution.slice(5);}
  const result=await action("review",payload);
  $("#modal").close();await refresh();
  const accepted=result.lead_id!=null&&rowById(state.leads,result.lead_id);
  if(accepted){openLead(accepted.id);}
  else notice("Finding accepted.");
}
async function bookmark(id){
  const r=rowById(state.leads,id);if(!r)return;
  const on=!r.saved;await action("save",{id:r.id,saved:on});await refresh();
  if($("#modal").open)openLead(id);
  else notice(on?"Lead saved to your shortlist.":"Lead removed from your shortlist.");
}
async function exportLeads(){
  const ids=visibleRows().filter(r=>r.usable&&(!selected.size||selected.has(String(r.id)))).map(r=>r.id);
  if(!ids.length)return;
  const result=await action("export",{ids});
  if(!result.count)throw Error("The selected leads have no exportable channels. Refresh your workspace.");
  download(demo?"PROSPECTRA_demo_shortlist.csv":`PROSPECTRA_${view==="saved"?"shortlist":"leads"}.csv`,result.csv,"text/csv;charset=utf-8");
}
async function exportProject(id,scope="outreach"){
  const run=state.runs.find(project=>project.id===id);
  if(!run)return;
  const result=await action("project-export",{id,scope});
  if(!result.count)throw Error("This project has no results to download in this export.");
  const filename=projectTitle(run).replace(/[^\p{L}\p{N}]+/gu,"-").replace(/^-|-$/g,"").slice(0,72)||"search";
  download(`PROSPECTRA_${filename}_${scope}_${run.id.slice(0,8)}.csv`,result.csv,"text/csv;charset=utf-8");
}
function renameProject(id){
  const run=state.runs.find(project=>project.id===id);
  if(!run||id==="earlier")return;
  modal("Rename project","",`<form id="project-name-form" data-id="${escape(id)}">${field("Project name","title",projectTitle(run),"",{required:true})}</form>`,
    `<button class="btn primary" type="submit" form="project-name-form">Save name</button>`);
}
async function previewImport(file){
  if(file.size>12_000_000)throw Error("Choose a CSV smaller than 12 MB.");
  const contents=await file.text(),preview=await action("import-preview",{csv:contents});importCSV=contents;importTitle=file.name.replace(/\.csv$/i,"");
  const rows=preview.rows||[];
  const counts=rows.reduce((n,r)=>{const k=r.match||"new";n[k]=(n[k]||0)+1;return n;},{});
  const body=`<div class="stack"><p>${escape(file.name)} · ${escape(preview.total)} rows</p><div class="chips">${Object.entries(counts).map(([k,n])=>chip(n+" "+({new:"new",duplicate:"existing matches",conflict:"ambiguous matches"}[k]||k),k==="conflict"?"amber":"")).join("")}</div><p class="small">Accept or reject each candidate in the import project.</p><div class="import-table"><table><thead><tr><th>Record</th><th>Match</th></tr></thead><tbody>${rows.slice(0,150).map(r=>`<tr><td><strong>${escape(r.name||r.company)}</strong><div class="meta">${escape(r.name?r.company:"")}</div></td><td>${matchFlag(r.match)}<div class="meta">${escape(r.reason||"")}</div></td></tr>`).join("")}</tbody></table></div>${rows.length>150?"<p class='small'>Showing the first 150 preview rows.</p>":""}</div>`;
  activeDrawer=null;modal("Preview CSV import","Review duplicate and identity matches",body,button("Cancel","close")+button("Send to review","import-confirm","primary",{disabled:!preview.total}));
}
function previewRestore(file,backup){
  if(!backup||typeof backup!=="object")throw Error("Choose a PROSPECTRA backup file.");
  restoreBackup=backup;activeDrawer=null;
  const legacy=backup.version===1;
  modal("Restore this backup?",file.name,`<p>${legacy?"Records from this prototype backup will be staged for review.":"This replaces the current workspace records, projects and shortlist. Existing suppressions continue to apply."}</p>`,button("Cancel","close")+button(legacy?"Stage records":"Restore workspace","restore-confirm","primary"));
}
function suppressForm(){
  activeDrawer=null;modal("Suppress a contact","This applies to the current workspace.",`<form id="suppress-form" class="stack">${field("Restricted email, number or profile","value","","Enter the exact value",{required:true,wide:true})}<div class="note warn">Suppression removes this value from contact fields and prevents it from reappearing in new findings and exports.</div></form>`,button("Cancel","close")+`<button class="btn danger" type="submit" form="suppress-form">Suppress value</button>`);
}
function focusSearch(){filters={};searchScope="all";navigate("finder");$("#query")?.focus();}
async function clickAction(el){
  const task=el.dataset.action,id=el.dataset.id;
  if(el.dataset.view){if(el.dataset.view==="review")showProjects();else navigate(el.dataset.view);return;}
  if(el.dataset.mode){rememberForm();mode=el.dataset.mode;render();return;}
  if(el.dataset.scope){searchScope=el.dataset.scope;page=0;selected.clear();render();return;}
  if(!task)return;
  if(task==="open-project"){await openProject(id);return;}
  if(task==="choose-codex-search"){
    rememberForm();mode="research";searchParams.research.discovery="codex";navigate("discover");
    $("#discover-form select[name=discovery]")?.focus();return;
  }
  if(task==="projects"){showProjects();return;}
  if(task==="rename-project"){renameProject(id);return;}
  if(task==="close"){$("#modal").close();return;}
  if(task==="animation-directory"){searchParams.directory={url:ANIMATION_DIRECTORY,location:"United Kingdom"};mode="directory";render();return;}
  if(task==="discover"||task==="review"||task==="finder"){navigate(task);return;}
  if(task==="search"){focusSearch();return;}
  if(task==="prev"||task==="next"){page+=task==="next"?1:-1;renderTable();return;}
  if(task==="clear-filters"){filters={};selected.clear();page=0;render();return;}
  if(task==="research"){searchScope="research";navigate("finder");return;}
  if(task==="open"){openLead(id);return;}
  if(task==="edit"){editLead(id);return;}
  if(task==="inspect-review"){openReview(id);return;}
  if(task==="review-contact-scan"){
    const row=rowById(state.review,id);
    await scanCandidate(row,row?.website,!demo&&firecrawlAvailable?"firecrawl":"builtin");
    return;
  }
  if(task==="import"){$("#import-file").click();return;}
  if(task==="restore-file"){$("#restore-file").click();return;}
  if(task==="suppress-form"){suppressForm();return;}
  if(task==="template"){
    download("PROSPECTRA_import_template.csv","company,name,role,website,location,sector,registry_number,company_email,company_phone,named_work_email,direct_business_phone,unconfirmed_phone,business_form,linkedin,source_url,source_id,suppressed\r\n","text/csv");return;
  }
  el.disabled=true;
  try{
    if(task==="enter-demo"||task==="leave-demo"){await switchWorkspace(task==="enter-demo");return;}
    if(task==="demo-run"){await runDemoDirectory();return;}
    if(task==="bookmark"){await bookmark(id);return;}
    if(task==="export"){await exportLeads();return;}
    if(task==="project-export"){await exportProject(id);return;}
    if(task==="project-research-export"){await exportProject(id,"research");return;}
    if(task==="retry"){await init();return;}
    if(task==="reject"){
      await action("review",{id:rowById(state.review,id)?.id,decision:"reject"});$("#modal").close();await refresh();notice("Finding rejected.");return;
    }
    if(task==="backup"){
      const result=await action("backup",{});download(`PROSPECTRA_${demo?"demo_":""}backup_${new Date().toISOString().slice(0,10)}.json`,JSON.stringify(result.backup,null,2),"application/json");return;
    }
    if(task==="import-confirm"){
      const result=await action("import",{csv:importCSV,title:importTitle});importCSV="";importTitle="";
      $("#modal").close();await refresh();await openProject(result.run_id);notice(`${result.count} records staged for review.`);return;
    }
    if(task==="restore-confirm"){
      await action("restore",{backup:restoreBackup});restoreBackup=null;$("#modal").close();showProjects();await refresh();notice("Workspace restored.");return;
    }
  }finally{if(el.isConnected)el.disabled=false;}
}
document.addEventListener("click",event=>{
  const button=event.target.closest("button");if(!button||(button.type==="submit"&&button.form)||button.disabled)return;
  void clickAction(button).catch(e=>notice(e.message,true));
});
document.addEventListener("input",event=>{
  if(event.target.id==="query"){filters.query=event.target.value;page=0;selected.clear();renderTable();}
});
document.addEventListener("change",async event=>{
  const el=event.target;
  if(el.name==="discovery"&&el.form?.id==="discover-form"){
    $("#discovery-help").textContent=discoveryHelp[el.value];
    $(".firecrawl-key").hidden=el.value!=="web";
    if(el.value!=="web")$(".firecrawl-key input").value="";
    return;
  }
  if(el.id==="review-contact-filter"){
    reviewContactFilter=el.value;
    render();document.getElementById(el.id)?.focus();return;
  }
  if(el.dataset.filter){filters[el.dataset.filter]=el.value;page=0;selected.clear();renderTable();return;}
  if(el.dataset.selectId!==undefined){if(el.checked)selected.add(el.dataset.selectId);else selected.delete(el.dataset.selectId);renderTable();return;}
  if(el.id==="select-all"){selected=el.checked?new Set(visibleRows().filter(r=>r.usable).map(r=>String(r.id))):new Set();renderTable();return;}
  if(!["import-file","restore-file"].includes(el.id)||!el.files?.length)return;
  const file=el.files[0];el.value="";
  try{
    if(el.id==="import-file"){await previewImport(file);return;}
    if(file.size>40_000_000)throw Error("Choose a backup smaller than 40 MB.");
    let backup;try{backup=JSON.parse(await file.text());}catch{throw Error("The backup is not valid JSON.");}
    previewRestore(file,backup);
  }catch(e){notice(e.message,true);}
});
document.addEventListener("submit",async event=>{
  event.preventDefault();const form=event.target;
  if(form.dataset.busy)return;form.dataset.busy="true";
  const submit=event.submitter;if(submit)submit.disabled=true;
  const values=Object.fromEntries(new FormData(form));
  try{
    if(form.id==="discover-form"){rememberForm();await startJob(mode,values);}
    else if(form.id==="review-form")await accept(form);
    else if(form.id==="project-name-form"){
      await action("project-rename",{id:form.dataset.id,title:values.title});$("#modal").close();await refresh();
    }
    else if(form.id==="edit-form"){
      const r=rowById(state.leads,form.dataset.id);
      await action("edit",{id:r.id,fields:values});await refresh();openLead(r.id);
    }else if(form.id==="lead-scan"){
      const r=rowById(state.leads,form.dataset.id);
      await scanCandidate(r,values.site,values.reader);
    }else if(form.id==="suppress-form"){
      await action("suppress",{value:values.value});$("#modal").close();await refresh();notice("Suppression applied.");
    }
  }catch(e){notice(e.message,true);}
  finally{delete form.dataset.busy;if(submit?.isConnected)submit.disabled=false;}
});
document.addEventListener("keydown",event=>{
  if((event.metaKey||event.ctrlKey)&&event.key.toLowerCase()==="k"&&!$("#modal").open){event.preventDefault();focusSearch();}
});
$("#modal").addEventListener("close",()=>{if(!$("#modal").open){activeDrawer=null;importCSV="";importTitle="";restoreBackup=null;}});
window.addEventListener("hashchange",()=>{
  const [next,id]=route();
  if(next==="review"){if(id)void openProject(id);else showProjects();}
  else if(Object.hasOwn(VIEWS,next)&&view!==next)navigate(next);
});
async function init(){
  try{
    const status=await api("status");registryConfigured=!!status.registry_key_configured;firecrawlAvailable=!!status.firecrawl_available;codexAvailable=!!status.codex_cli_available;await refresh();
    const id=sessionStorage.getItem(jobKey());if(id){liveJob={id,status:"running"};render();void watchJob(id,epoch);}
  }catch(e){$("#view").setAttribute("aria-busy","false");$("#view").innerHTML=`<div class="panel">${empty("database","Workspace unavailable",e.message,button("Try again","retry","primary"))}</div>`;}
}
document.querySelectorAll("[data-icon]").forEach(el=>{el.innerHTML=icon(el.dataset.icon);});
syncShell();void init();
