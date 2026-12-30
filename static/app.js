"use strict";
const $=id=>document.getElementById(id);
const h=value=>String(value??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const badge=s=>'<span class="badge '+h(String(s).replaceAll(" ","-"))+'">'+h(s)+'</span>';
let state=null, view="overview", selected=null, filter="overdue", grouping="projects", query="", project="", stage="", busy=false;
let toastTimer;
const titles={overview:"Overview",queue:"Reminder queue",quality:"Data quality",evaluation:"AI evaluation",settings:"Settings"};
async function api(path,method="GET",data){
 const options={method};
 if(data instanceof FormData)options.body=data;else if(data!==undefined){options.headers={"Content-Type":"application/json"};options.body=JSON.stringify(data)}
 const res=await fetch("/api/"+path,options);
 if(!res.ok){let msg;try{msg=(await res.json()).detail}catch{msg=res.statusText}throw Error(typeof msg==="string"?msg:JSON.stringify(msg))}
 return res.json();
}
function notify(msg,error=false){clearTimeout(toastTimer);$("toast").textContent=msg;$("toast").className="toast"+(error?" error":"");$("toast").hidden=false;toastTimer=setTimeout(()=>$("toast").hidden=true,6500)}
async function action(fn,msg,button){
 if(busy)return;busy=true;
 const label=button?.innerHTML;if(button){button.disabled=true;button.innerHTML='<span class="loader"></span> Working…'}
 try{const next=await fn();if(next!==undefined){state=next;render()}if(msg)notify(msg)}
 catch(e){notify(e.message,true)}
 finally{busy=false;if(button?.isConnected){button.disabled=false;button.innerHTML=label}}
}
function go(v){view=v;document.querySelectorAll(".nav").forEach(b=>b.classList.toggle("active",b.dataset.view===v));render()}
document.querySelectorAll(".nav").forEach(b=>b.addEventListener("click",()=>go(b.dataset.view)));
$("import-btn").onclick=()=>{if(!state||confirm("Importing a workbook replaces the current local workspace and drafts. Continue?"))$("file").click()};
function importedWorkspace(data){
 selected=null;filter="overdue";query="";project="";stage="";grouping="projects";
 state=data;go("overview");
}
$("file").onchange=()=>{const file=$("file").files[0];if(!file)return;const fd=new FormData();fd.append("file",file);action(async()=>{const data=await api("import","POST",fd);importedWorkspace(data)},"Workbook imported.");$("file").value=""};
$("close-modal").onclick=()=>$("modal").hidden=true;
$("modal").onclick=e=>{if(e.target===$("modal"))$("modal").hidden=true};
document.addEventListener("keydown",e=>{if(e.key==="Escape")$("modal").hidden=true});
function heading(title,desc,actions=""){return '<div class="heading"><div><h1>'+h(title)+'</h1><p>'+h(desc)+'</p></div><div class="heading-actions">'+actions+'</div></div>'}
function bind(id,fn){const el=$(id);if(el)el.onclick=fn}
function render(){
 $("crumb").textContent=titles[view];$("nav-count").textContent=state?.stats.contacts??0;$("reference-date").textContent=state?"Reference date · "+state.settings.today:"No workbook loaded";
 if(!state){$("content").innerHTML=heading("Your follow-up workspace","Track overdue construction items, draft reminders and review before approval.")+'<div class="panel empty"><h2>Start with your register</h2><p>Import the supplied Excel workbook. ChaserIQ reads Register, Contacts and Settings, then calculates the follow-up queue.</p><div class="row-flex" style="justify-content:center"><button class="btn primary" id="start-import">Import .xlsx</button><button class="btn secondary" id="load-sample">Load supplied sample</button></div></div>';bind("start-import",()=>$("file").click());bind("load-sample",e=>action(async()=>{importedWorkspace(await api("sample","POST"))},"Supplied workbook loaded.",e.target));return}
 ({overview:overview,queue:queue,quality:quality,evaluation:evaluation,settings:settings})[view]();
}
function metric(label,value,detail,symbol,style=""){return '<div class="metric '+style+'"><div>'+h(label)+'<span class="metric-symbol">'+h(symbol)+'</span></div><strong>'+h(value)+'</strong><small>'+h(detail)+'</small></div>'}
function countBy(arr,k){const counts=new Map();for(const r of arr){const key=r[k]||"Unassigned";counts.set(key,(counts.get(key)||0)+1)}return [...counts].sort((a,b)=>b[1]-a[1]||a[0].localeCompare(b[0]))}
function overview(){
 const s=state.stats, rows=state.items, counts=countBy(rows.filter(r=>r.overdue),grouping==="projects"?"Project":"Owed by");
 const max=Math.max(1,...counts.map(x=>x[1]));
 $("content").innerHTML=heading("Project overview","A live view of overdue deliverables and follow-ups.",'<a class="btn secondary" href="/api/export" style="text-decoration:none">↓ Export register</a><button class="btn primary" id="open-queue">Review reminders →</button>')+
 '<div class="metrics">'+metric("Open items",s.open,s.total+" total register items","▦")+metric("Overdue items",s.overdue,s.wait+" waiting for the next reminder","◷","warning")+metric("Reminder-ready",s.eligible,s.contacts+" consolidated recipients","✉")+metric("Data exceptions",s.exceptions,s.blocked+" recipient groups blocked","!","critical")+'</div>'+
 '<div class="split"><section class="panel"><div class="panel-head"><h2>Overdue by '+(grouping==="projects"?"project":"person")+'</h2><div class="seg"><button id="grp-projects" class="'+(grouping==="projects"?"selected":"")+'">Projects</button><button id="grp-people" class="'+(grouping==="people"?"selected":"")+'">People</button></div></div><div class="panel-body">'+(counts.length?counts.map(([name,n])=>'<div class="chart-row"><span title="'+h(name)+'">'+h(name)+'</span><div class="bar-track"><div class="bar" style="width:'+n/max*100+'%"></div></div><b>'+n+'</b></div>').join(""):'<div class="empty">No overdue items</div>')+'</div></section>'+
 '<section class="panel"><div class="panel-head"><h2>Follow-up stage</h2><span class="subtle">Item level</span></div><div class="panel-body">'+["Friendly","Firm","Escalation","Wait"].map(stage=>'<div class="stage-line"><span class="stage-dot '+stage+'"></span>'+stage+'<b>'+rows.filter(r=>r.classification===stage).length+'</b></div>').join("")+'<div class="notice">'+s.due_soon+' open items due within the heads-up window. '+s.approved+' recipient drafts approved.</div></div></section></div>'+
 '<section class="panel"><div class="panel-head"><h2>Outstanding register</h2><span class="subtle" id="row-count"></span></div><div class="filterbar"><div class="seg"><button id="f-overdue" class="'+(filter==="overdue"?"selected":"")+'">Overdue</button><button id="f-all" class="'+(filter==="all"?"selected":"")+'">All items</button></div><input type="search" id="search" placeholder="Search item, person, project…" value="'+h(query)+'"><select id="project-filter"><option value="">All projects</option>'+[...new Set(rows.map(r=>r.Project))].sort().map(p=>'<option '+(p===project?"selected":"")+'>'+h(p)+'</option>').join("")+'</select><select id="stage-filter"><option value="">All stages</option>'+["Friendly","Firm","Escalation","Wait","Needs data","Due soon","Not overdue","Closed"].map(p=>'<option '+(p===stage?"selected":"")+'>'+h(p)+'</option>').join("")+'</select></div><div id="register-table"></div></section>';
 bind("open-queue",()=>go("queue"));bind("grp-projects",()=>{grouping="projects";overview()});bind("grp-people",()=>{grouping="people";overview()});bind("f-overdue",()=>{filter="overdue";overview()});bind("f-all",()=>{filter="all";overview()});
 $("search").oninput=e=>{query=e.target.value;drawTable()};$("project-filter").onchange=e=>{project=e.target.value;drawTable()};$("stage-filter").onchange=e=>{stage=e.target.value;drawTable()};drawTable();
}
function drawTable(){
 const rows=state.items.filter(r=>(filter==="all"||r.overdue)&&(!project||r.Project===project)&&(!stage||r.classification===stage)&&(!query||[r.Item,r.Project,r["Owed by"],r["Item ID"]].join(" ").toLowerCase().includes(query.toLowerCase()))).sort((a,b)=>(b.days_overdue??-999)-(a.days_overdue??-999));
 $("row-count").textContent=rows.length+" items";
 $("register-table").innerHTML=rows.length?'<div class="table-wrap"><table><thead><tr><th>Deliverable</th><th>Project</th><th>Owed by</th><th>Due date</th><th>Stage</th><th>Action</th></tr></thead><tbody>'+rows.map(r=>'<tr><td class="item-name"><span class="primary-text">'+h(r.Item)+'</span><span class="secondary-text">'+h(r["Item ID"])+' · '+h(r.Priority)+(r.Blocking?' · '+h(r.Blocking):'')+'</span></td><td>'+h(r.Project)+'</td><td>'+h(r["Owed by"])+'</td><td>'+h(r["Date due"]||"Missing")+(r.overdue?'<span class="secondary-text">'+r.days_overdue+' days late</span>':'')+'</td><td>'+badge(r.classification)+'</td><td>'+(r.Status==="Open"?'<button class="btn small secondary" data-receive="'+r._row+'">Mark received</button>':badge(r.Status))+'</td></tr>').join("")+'</tbody></table></div>':'<div class="empty">No matching items.</div>';
 document.querySelectorAll("[data-receive]").forEach(b=>b.onclick=()=>receive(Number(b.dataset.receive),b));
}
function receive(row,button){
 const r=state.items.find(i=>i._row===row);
 if(confirm("Mark "+r["Item ID"]+" as received on "+state.settings.today+"? Its reminder will be recalculated."))action(()=>api("receive","POST",{row}),"Item received. Queue recalculated.",button)
}
function queue(){
 const q=state.queue;if(!q.some(g=>g.key===selected))selected=q[0]?.key??null;
 const g=q.find(x=>x.key===selected);
 $("content").innerHTML=heading("Reminder queue","One consolidated draft per recipient. Review every email before approval.",'<span class="subtle">'+state.stats.approved+' approved · '+state.stats.blocked+' blocked</span>')+
 (q.length?'<div class="queue-layout"><section class="panel"><div class="panel-head"><h2>Recipients</h2><span class="subtle">'+q.length+'</span></div><div class="queue-list">'+q.map(x=>'<button class="person '+(x.key===selected?"active":"")+'" data-person="'+h(x.key)+'"><span class="avatar">'+h(x.recipient.split(" ").map(n=>n[0]).slice(0,2).join(""))+'</span><span class="person-info"><strong>'+h(x.recipient)+'</strong><small>'+x.items.length+' item'+(x.items.length===1?'':'s')+(x.blocked?' · needs review':'')+'</small></span>'+badge(x.draft?.status||x.stage)+'</button>').join("")+'</div></section><section class="panel" id="draft-panel"></section></div><div id="comparison"></div>':'<section class="panel empty"><h2>Nothing to chase</h2><p>There are no eligible reminder items.</p></section>');
 document.querySelectorAll("[data-person]").forEach(b=>b.onclick=()=>{selected=b.dataset.person;queue()});
 if(g){draftPanel(g);comparison()}
}
function draftPanel(g){
 const d=g.draft;
 const checks=d?Object.entries(d.checks).map(([label,pass])=>'<div class="check-row"><span>'+h(label)+'</span>'+badge(pass?"pass":"fail")+'</div>').join(""):"";
 $("draft-panel").innerHTML='<div class="draft-head"><div class="row-flex" style="justify-content:space-between"><h2>'+h(g.recipient)+'</h2>'+badge(g.stage)+'</div><div class="subtle">'+h(g.email)+' · '+g.items.length+' eligible item(s)</div></div><div class="draft-body">'+
 (g.warnings.length?'<div class="callout">'+g.warnings.map(x=>'<div>⚠ '+h(x)+'</div>').join("")+(g.blocked?'<button class="btn ghost small" id="resolve">Review source issues →</button>':'')+'</div>':'')+
 '<h2>Source items</h2><ul class="source-list">'+g.items.map(r=>'<li><div class="row-flex" style="justify-content:space-between"><strong>'+h(r["Item ID"])+' · '+h(r.Project)+'</strong>'+badge(r.stage)+'</div><p>'+h(r.Item)+'</p><small>Due '+h(r["Date due"])+' · '+r.days_overdue+' days late · Requested by '+h(r["Requested by"])+(r.Blocking?' · Blocking '+h(r.Blocking):'')+'</small></li>').join("")+'</ul>'+
 '<div class="field"><label for="sender">Draft sender (source requester)</label><select id="sender">'+g.requesters.map(r=>'<option '+(d?.sender===r?"selected":"")+'>'+h(r)+'</option>').join("")+'</select></div><button class="btn primary" id="generate">'+(d?"↻ Regenerate AI draft":"✦ Generate AI draft")+'</button>'+
 (d?'<hr style="border:0;border-top:1px solid var(--border);margin:22px 0"><div class="row-flex" style="justify-content:space-between;margin-bottom:12px"><h2>Draft review</h2><span id="review-status">'+badge(d.status)+'</span></div><div class="mail-meta"><div><span>To</span> '+h(g.email)+'</div><div><span>CC</span> '+h(g.cc.join(", ")||"None")+'</div><div><span>From</span> '+h(d.sender)+'</div></div><div class="panel" style="padding:12px;margin-bottom:14px"><h2 style="font-size:14px">AI output checks</h2>'+checks+'<p class="notice">The source ledger is inserted by code. These checks do not prove every sentence is accurate; human review is required.</p></div>'+
 (d.valid?'<div class="field"><label for="subject">Subject</label><input id="subject" maxlength="200" value="'+h(d.subject)+'"></div><div class="field"><label for="body">Email draft (editable)</label><textarea id="body" rows="12">'+h(d.body)+'</textarea></div><h2 style="font-size:14px">Requester review</h2>'+g.requesters.map(r=>'<label class="checkbox-row"><input type="checkbox" data-review="'+h(r)+'" '+(d.reviewed.includes(r)?"checked":"")+'>'+h(r)+' reviewed the draft</label>').join("")+'<div class="row-flex" style="margin-top:15px"><button class="btn primary" id="approve" '+(g.blocked?"disabled":"")+'>✓ Approve draft</button><button class="btn secondary" id="skip">Skip</button>'+((d.status==="Approved")?'<span id="approval-note" class="subtle">Approved locally. No email sent.</span>':'')+'</div><p class="notice">Approval records a simulated sign-off only. It does not increase reminder counts or send mail.</p>':'<div class="callout">The model output did not pass validation. Regenerate to try again. No unsafe draft can be approved.</div>'):'<p class="notice">AI creates the wording; the item IDs, due dates, CC and blocking details are taken directly from the workbook.</p>')+'</div>';
 if(d?.status==="Approved"){
  $("subject").oninput=$("body").oninput=()=>{
   $("review-status").textContent="Unsaved changes";
   $("approval-note").textContent="Edited draft requires renewed requester review and approval.";
   document.querySelectorAll("[data-review]").forEach(box=>box.checked=false);
   document.querySelector(".person.active .badge").textContent="Editing";
  };
 }
 bind("resolve",()=>go("quality"));
 bind("generate",e=>action(()=>api("draft","POST",{key:g.key,sender:$("sender").value}),"AI request completed; inspect the checks.",e.target));
 for(const [id,decision] of [["approve","Approved"],["skip","Skipped"]])bind(id,e=>action(()=>api("decision","POST",{key:g.key,decision,subject:$("subject").value,body:$("body").value,reviewed:[...document.querySelectorAll("[data-review]:checked")].map(x=>x.dataset.review),fingerprint:d.fingerprint}),decision+" locally. No email sent.",e.target));
}
function comparison(){
 const ready=state.queue.filter(g=>g.draft?.valid);
 const a=ready.find(g=>g.stage==="Friendly"),b=ready.find(g=>g.stage==="Firm");
 $("comparison").innerHTML='<section class="panel compare"><div class="panel-head"><h2>Tone comparison</h2><button id="compare-generate" class="btn secondary small">Generate friendly + firm</button></div><div class="panel-body"><div class="compare-grid">'+[a,b].map((g,i)=>g?'<div class="email-card">'+badge(g.stage)+'<p><strong>'+h(g.draft.subject)+'</strong></p><pre>'+h(g.draft.body)+'</pre></div>':'<div class="email-card"><p>'+ (i?"Firm":"Friendly")+' draft not generated yet.</p><span class="subtle">Only genuine AI output appears here.</span></div>').join("")+'</div></div></section>';
 bind("compare-generate",e=>action(async()=>{let result=state;const pair=["Friendly","Firm"].map(stage=>state.queue.find(g=>g.stage===stage&&!g.blocked));for(const g of pair.filter(Boolean)){if(!g.draft?.valid){result=await api("draft","POST",{key:g.key,sender:g.requesters[0]});state=result}}return result},"Tone comparison updated.",e.target));
}
function quality(){
 const rows=state.items.filter(r=>r.errors.length||r.warnings.length);
 $("content").innerHTML=heading("Data quality","Resolve incomplete or inconsistent source records. The tool never guesses missing facts.")+
 '<div class="metrics">'+metric("Flagged rows",rows.length,"Errors or escalation warnings","!","critical")+metric("Blocked groups",state.stats.blocked,"Escalation or identity issues","◇","warning")+metric("Overdue but blocked",state.items.filter(r=>r.overdue&&r.errors.length).length,"Overdue items with data errors","◷")+metric("Total rows",state.stats.total,"All source rows preserved","▦")+'</div>'+
 '<section class="panel"><div class="panel-head"><h2>Review exceptions</h2></div><div class="table-wrap"><table><thead><tr><th>Item</th><th>Issue</th><th>Action</th></tr></thead><tbody>'+rows.map(r=>'<tr><td><strong>'+h(r["Item ID"])+' · '+h(r.Item)+'</strong><span class="secondary-text">'+h(r["Owed by"])+' · '+h(r.Project)+'</span></td><td>'+[...r.errors,...r.warnings].map(x=>'<div>'+h(x)+'</div>').join("")+'</td><td>'+(r.Status==="Open"?'<button class="btn secondary small" data-correct="'+r._row+'">Review / correct</button>':'Check source')+'</td></tr>').join("")+'</tbody></table></div>'+(rows.length?'':'<div class="empty">No exceptions found.</div>')+'</section><p class="notice">Other validation errors can be corrected in the source workbook and reimported. All contact corrections must be made-up addresses ending in .example.</p>';
 document.querySelectorAll("[data-correct]").forEach(b=>b.onclick=()=>correctModal(Number(b.dataset.correct)));
}
function correctModal(row){
 const r=state.items.find(x=>x._row===row);$("modal-title").textContent="Review "+r["Item ID"];
 const canDate=r.errors.some(x=>x.includes("due date")||x.includes("Due date"));
 const canEmail=r.errors.some(x=>x.includes("recipient email")||x.includes("emails disagree"));
 const canEsc=r.warnings.some(x=>x.includes("Missing escalation"));
 $("modal-body").innerHTML='<p>'+h(r.Item)+'</p><div class="callout">'+[...r.errors,...r.warnings].map(h).join("<br>")+'</div>'+ (canDate?'<div class="field"><label for="fix-due">Correct due date</label><input type="date" id="fix-due"></div>':'')+(canEmail?'<div class="field"><label for="fix-email">Made-up contact email (.example)</label><input type="email" id="fix-email"></div>':'')+(canEsc?'<div class="field"><label for="fix-name">Made-up escalation contact</label><input id="fix-name"></div><div class="field"><label for="fix-esc">Made-up escalation email (.example)</label><input type="email" id="fix-esc"></div>':'')+
 ((canDate||canEmail||canEsc)?'<button id="save-fix" class="btn primary">Save explicit correction</button>':'<p>Correct the source workbook and reimport.</p>');
 $("modal").hidden=false;bind("save-fix",e=>action(async()=>{const payload={row};if(canDate)payload.due=$("fix-due").value;if(canEmail)payload.email=$("fix-email").value;if(canEsc){payload.escalation_name=$("fix-name").value;payload.escalation_email=$("fix-esc").value}const data=await api("correct","POST",payload);$("modal").hidden=true;return data},"Correction saved; queue recalculated.",e.target));
}
function evaluation(){
 const result=state.evaluation;
 $("content").innerHTML=heading("AI evaluation","Measure actual model output against the source data and rule engine.",'<button class="btn primary" id="run-eval">▶ Run live test set</button>')+
 '<div class="callout info">The evaluation calls the configured model for friendly, firm, escalation and blocked-recipient scenarios. It checks structure, item coverage, tone label and obvious unsupported dates or addresses. It does not score semantic tone or guarantee factual accuracy.</div>'+
 '<section class="panel"><div class="panel-head"><h2>Live evaluation results</h2>'+(result?'<span class="subtle">'+h(new Date(result.checked_at).toLocaleString())+'</span>':'')+'</div><div class="panel-body">'+(result?'<div class="big-stat">'+result.passed+' / '+result.total+'</div><p class="subtle">Cases passed all automated checks.</p><div class="table-wrap"><table><thead><tr><th>Recipient</th><th>Stage</th><th>Items</th><th>Checks</th><th>Result</th></tr></thead><tbody>'+result.cases.map(c=>'<tr><td>'+h(c.recipient)+'</td><td>'+badge(c.stage)+'</td><td>'+c.item_count+'</td><td>'+Object.entries(c.checks).map(([k,v])=>'<div>'+ (v?'✓ ':'✗ ')+h(k)+'</div>').join("")+'</td><td>'+badge(c.passed?"pass":"fail")+'</td></tr>').join("")+'</tbody></table></div>'+(result.negative_control?'<div class="callout info" style="margin-top:16px"><strong>Validator challenge (deliberately injected test, not a model mistake)</strong><p>'+h(result.negative_control.description)+'</p>'+badge(result.negative_control.rejected?'pass':'fail')+' · Unsupported deadline '+(result.negative_control.rejected?'rejected':'not caught')+'</div>':''):'<div class="empty"><h2>No live results yet</h2><p>Run the test set with a configured API key to produce measured results. No mock responses or prefilled scores are used here.</p></div>')+'</div></section>';
 bind("run-eval",e=>action(()=>api("evaluate","POST"),"Live evaluation completed.",e.target));
}
function settings(){
 const s=state.settings;
 $("content").innerHTML=heading("Reminder policy","Change the workbook settings and recalculate the queue. Useful for the finalist live modification.")+
 '<section class="panel"><div class="panel-head"><h2>Policy settings</h2></div><div class="panel-body"><form id="policy-form"><div class="field-grid"><div class="field"><label for="today">Reference date</label><input id="today" type="date" value="'+h(s.today)+'" required></div><div class="field"><label for="interval">Days between reminders</label><input id="interval" type="number" min="1" step="1" value="'+s.interval+'" required></div><div class="field"><label for="escalate">Reminders before escalation</label><input id="escalate" type="number" min="1" step="1" value="'+s.escalate_after+'" required></div><div class="field"><label for="heads">Heads-up window (days)</label><input id="heads" type="number" min="0" step="1" value="'+s.heads_up+'" required></div></div><button class="btn primary" type="submit">Apply policy & recalculate</button></form><p class="notice">Drafts are invalidated automatically if the eligible source items, CC, or stage changes.</p></div></section>'+
 '<section class="panel" style="margin-top:20px"><div class="panel-head"><h2>Activity trail</h2></div><div class="panel-body">'+(state.events.length?state.events.slice().reverse().map(e=>'<div class="event"><div>'+h(e.message)+'</div><span class="subtle">'+h(new Date(e.time).toLocaleString())+'</span></div>').join(""):'<p class="subtle">No activity yet.</p>')+'</div></section>';
 $("policy-form").onsubmit=e=>{e.preventDefault();action(()=>api("settings","PUT",{today:$("today").value,interval:Number($("interval").value),escalate_after:Number($("escalate").value),heads_up:Number($("heads").value)}),"Policy saved. Queue recalculated.",e.submitter)};
}
api("state").then(data=>{state=data;render()}).catch(e=>{notify(e.message,true);render()});
