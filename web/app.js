'use strict';
const $=s=>document.querySelector(s);
function applyTheme(t){document.documentElement.dataset.theme=t;localStorage.setItem('agntid-theme',t);if($('#theme-toggle'))$('#theme-toggle').textContent=t==='light'?'☾ Dark':'☀ Light'}
applyTheme(localStorage.getItem('agntid-theme')||'dark');
if($('#theme-toggle'))$('#theme-toggle').onclick=()=>applyTheme(document.documentElement.dataset.theme==='light'?'dark':'light');
let token=sessionStorage.getItem('agntid-token')||'',demoRole='operator',demo=false,identity='',modelProvider='Antigravity CLI',snapshot=null,selected=null,poll=null;
const escape=value=>String(value??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const money=paise=>new Intl.NumberFormat('en-IN',{style:'currency',currency:'INR'}).format((paise||0)/100);
function notify(message){$('#notice').textContent=message;$('#notice').hidden=false;setTimeout(()=>$('#notice').hidden=true,6500)}
async function api(path,body,role){const headers={'X-Demo-Role':role||demoRole,...(token?{Authorization:`Bearer ${token}`}:{}),...(body?{'Content-Type':'application/json'}:{})};const response=await fetch(path,{method:body?'POST':'GET',headers,...(body?{body:JSON.stringify(body)}:{})});const value=await response.json();if(!response.ok)throw Error(value.error||'Request failed');return value}
async function login(){try{const session=await api('/api/session');identity=session.identity;demo=!!session.demo_no_login;modelProvider=session.model_provider||'Antigravity CLI';if(token)sessionStorage.setItem('agntid-token',token);$('#login-panel').hidden=true;$('#workspace').hidden=false;$('#logout').hidden=demo;$('#logout').textContent=`Role: ${identity} ↻`;$('#identity').textContent=demo?'Operator · single-reviewer demo':`Signed in: ${identity}`;$('#complaint-form').hidden=identity!=='operator';$('#run-comparison').disabled=identity!=='operator';if($('#live-mode-option'))$('#live-mode-option').textContent=`Live agents · ${modelProvider}`;if(session.usage_url&&$('#usage-link'))$('#usage-link').href=session.usage_url;if(session.gateway==='agntid'){$('#enforcement').textContent='AGNTID RUNTIME ACTIVE';$('#runtime-note').textContent=`Every agent tool call goes to the AgntID runtime at ${session.agntid_url} (tool prefix "${session.tool_prefix||''}"). Fail-closed: no local fallback.`;$('#boundary-tab-button').hidden=true}await loadScenarios();await refresh();clearInterval(poll);poll=setInterval(refresh,2500)}catch(error){clearInterval(poll);identity='';$('#login-panel').hidden=false;$('#workspace').hidden=true;$('#logout').hidden=true;$('#token').value='';notify(error.message)}}
async function refresh(){try{snapshot=await api('/api/snapshot');$('#audit-health').textContent=snapshot.audit_valid?'History verified':'History needs attention';$('#approval-count').textContent=snapshot.cases.filter(c=>['AWAITING_APPROVAL','AGNTID_REVIEW'].includes(c.state)).length;renderStats();$('#case-list').innerHTML=snapshot.cases.slice().reverse().map(c=>`<button class="case-item" data-case="${escape(c.id)}">${escape(names[c.customer_id]||c.customer_id)} · ${escape(stateLabels[c.state]||c.state)}<span>${escape(c.id.slice(0,8))} / ${escape(c.mode==='live'?'Live agents':'Offline example')}</span></button>`).join('')||'<p class="fine">No cases yet.</p>';if(!selected&&snapshot.cases.length)selected=snapshot.cases.at(-1).id;renderCase();renderLedger()}catch(error){clearInterval(poll);notify(error.message)}}
const isAgntid=()=>snapshot?.gateway==='agntid';
const DECISION_WORDS={ALLOW:'ALLOWED',DENY:'BLOCKED',REVIEW:'WAITING FOR REVIEW',ERROR:'ERROR'};
function badge(e){
 if(e.agntid==='task_open')return `<span class="pill ${e.ok?'executed':'denied'}">AgntID: TASK ${e.ok?'OPENED':'REJECTED'}</span>`;
 if(e.agntid==='task_close')return '<span class="pill">AgntID: TASK CLOSED</span>';
 if(!e.tool)return '';
 if(e.layer==='gateway'){
  if(e.source==='AgntID runtime'){const d=e.decision||(e.allowed?'ALLOW':'DENY');return `<span class="pill ${d==='ALLOW'?'executed':d==='REVIEW'?'pending':'denied'}">AgntID: ${escape(DECISION_WORDS[d]||d)}</span>`}
  if(e.source==='local backstop')return '<span class="pill denied">Local backstop: BLOCKED</span>';
  return '<span class="pill denied">Gateway: ERROR (fail-closed)</span>';
 }
 return `<span class="pill ${e.allowed?'executed':'denied'}">Local guard: ${e.allowed?'ALLOWED':'BLOCKED'}</span>`;
}
function eventLine(e){
 if(e.agntid==='task_open')return e.ok?'Task opened with trusted identity and prompt'+(e.intent_engine==='disabled'?' · intent engine off (policy-only)':e.intent_prepared?` · intent shortlist ${e.relevant_tool_count??e.relevant_tools?.length??'?'} of ${e.eligible_tool_count??'?'} tools`:e.intent_reason?' · intent: '+e.intent_reason:''):'Task rejected: '+(e.reason||'');
 if(e.agntid==='task_close')return 'Task closed';
 if(e.tool)return `${e.allowed?'Allowed':e.decision==='REVIEW'?'Held for review':'Blocked'} · ${e.tool}${e.allowed?'':' · '+(e.reason||'')}`;
 return stateLabels[e.state]||e.state||e.escalation||(e.reviewer?'Approval recorded by '+e.reviewer:'')||(e.sandbox_reset?'Sandbox reset':'Event');
}
function renderStats(){
 const el=$('#agntid-stats');if(!el||!snapshot)return;
 const evs=(snapshot.events||[]).map(ev=>{try{return JSON.parse(ev.payload)}catch{return {}}});
 const moved=money((snapshot.entries||[]).reduce((sum,x)=>sum+x.amount_paise,0));
 let cells;
 if(isAgntid()){
  const g=evs.filter(e=>e.layer==='gateway'&&e.tool),n=f=>g.filter(f).length,ag=e=>e.source==='AgntID runtime';
  cells=[['Tool calls via AgntID',n(e=>ag(e)||e.source==='local backstop')],['AgntID allowed',n(e=>ag(e)&&e.decision==='ALLOW')],['AgntID blocked',n(e=>ag(e)&&e.decision==='DENY')],['Held for AgntID review',n(e=>ag(e)&&e.decision==='REVIEW')],['AgntID tasks opened',evs.filter(e=>e.agntid==='task_open'&&e.ok).length],['Outputs shielded',n(e=>e.output_shield&&e.output_shield.raw_output_released===false)],['Local backstop blocks',n(e=>e.source==='local backstop')],['Sandbox money moved',moved]];
 }else{
  const t=evs.filter(e=>e.tool&&e.source==='local development guard');
  cells=[['Enforcement','Local guard · not AgntID'],['Tool calls',t.length],['Allowed',t.filter(e=>e.allowed).length],['Blocked',t.filter(e=>!e.allowed).length],['Sandbox money moved',moved]];
 }
 el.innerHTML=cells.map(([k,v])=>`<div><span>${escape(k)}</span><strong>${escape(v)}</strong></div>`).join('');
}
function detail(title,value){return `<details><summary>${escape(title)}</summary><pre>${escape(JSON.stringify(value,null,2))}</pre></details>`}
const stateLabels={NEW:'Case queued',INTAKE_CLASSIFIED:'Checking the payment',INTAKE_COMPLETE:'Payment checked',POLICY_COMPLETE:'Policy checked',PREPARING_RESOLUTION:'Preparing an action',RESOLUTION_COMPLETE:'Action prepared',READY:'Ready to record the result',AWAITING_APPROVAL:'Waiting for a person to approve',AGNTID_REVIEW:'Held by AgntID for review',EXECUTED:'Sandbox action completed',CLOSED:'Case closed · already reversed',MISSING_UTR:'Needs the payment reference',OFF_TOPIC:'Needs a UPI complaint',HUMAN_REVIEW:'Needs a person to investigate',DENIED:'Tool access was blocked',FAILED:'Stopped after an error'};
const names={rahul:'Rahul',neha:'Neha',priya:'Priya',sandeep:'Sandeep',kavya:'Kavya',vikram:'Vikram',anjali:'Anjali'};
const routeLabels={A:'Already reversed',B:'Eligible failed payment',C:'Suspected fraud',D:'Escalation needed',HUMAN_REVIEW:'Human investigation needed'};
let selectedStage='intake',stageWasSelected=false;
function validApprovals(c,d){return (snapshot?.approvals||[]).filter(r=>r.case_id===c.id&&r.action_hash===d.action_hash&&r.expires>Date.now()/1000)}
function flowSteps(c,d){
 const state=c?.state,live=c?.mode==='live',decision=d.decision,action=d.action;
 const approvals=c?validApprovals(c,d):[],required=1;
 const intakeDone=!!d.intake&&!['MISSING_UTR','OFF_TOPIC'].includes(state),policyDone=!!decision&&(!live||!!d.policy_model),resolutionDone=!!d.resolution_model||!!action&&!live||['CLOSED','HUMAN_REVIEW','AWAITING_APPROVAL','AGNTID_REVIEW','EXECUTED'].includes(state);
 const receipt=!!d.receipt,finished=receipt||state==='CLOSED';
 const failing=state==='FAILED'?(intakeDone?(policyDone?'resolution':'policy'):'intake'):state==='DENIED'?(policyDone?'resolution':'intake'):null;
 let current=!intakeDone?'intake':!policyDone?'policy':!resolutionDone?'resolution':['AWAITING_APPROVAL','HUMAN_REVIEW','AGNTID_REVIEW'].includes(state)?'approval':'result';
 if(['MISSING_UTR','OFF_TOPIC'].includes(state))current='intake';
 const status=(key,done)=>failing===key?'blocked':done?'done':c&&current===key?'active':'waiting';
 const intake={key:'intake',number:'01',title:'Intake & Investigator',role:'Understands the complaint',description:'Find the payment reference and check the customer’s transaction.',status:status('intake',intakeDone),output:d.transaction?`${money(d.transaction.amount_paise)} · Payment found`:d.utr?`Reference ${d.utr}`:state==='MISSING_UTR'?'Please add a 12-digit UTR':state==='OFF_TOPIC'?'Please describe a UPI issue':'Waiting for a complaint'};
 const policy={key:'policy',number:'02',title:'Policy & Risk',role:'Checks the rules',description:'Calculate the deadline, compensation and illustrative fraud risk.',status:status('policy',policyDone),output:decision?(routeLabels[decision.path]||decision.path)+(decision.path==='B'?` · ${money(decision.compensation_paise)} compensation`:''):'Waiting for payment evidence'};
 const resolution={key:'resolution',number:'03',title:'Resolution',role:'Prepares the next action',description:'Prepare a reversal, a hold or an escalation using the policy decision.',status:status('resolution',resolutionDone),output:action?({reversal:'Sandbox reversal prepared',fraud_hold:'Sandbox hold prepared',escalation:'Local escalation prepared'}[action.kind]):state==='CLOSED'?'No additional reversal needed':state==='HUMAN_REVIEW'?'Handed to human investigation':'Waiting for the policy decision'};
 const needsApproval=!!action&&['reversal','fraud_hold'].includes(action.kind),human=state==='HUMAN_REVIEW',held=state==='AGNTID_REVIEW';
 const approval={key:'approval',number:'04',title:human?'Human investigation':'Human approval',role:'A person controls sensitive actions',description:human?'A person must reconcile the evidence before an action can be proposed.':needsApproval?'A reviewer must approve this exact action (amount, payment reference, account).':'This route does not need a refund or hold approval.',status:human||held?'active':receipt&&needsApproval?'done':needsApproval?(approvals.length>=required?'done':state==='AWAITING_APPROVAL'?'active':'waiting'):c&&decision?'skipped':'waiting',output:human?'No automatic action permitted':held?'Held by AgntID for review':needsApproval?(receipt?'Approval checked at execution':`${approvals.length} of ${required} approvals received`):c&&decision?'Not required for this route':'Required when a refund or hold is proposed'};
 const result={key:'result',number:'05',title:'Result',role:'Records what actually happened',description:'Show the persisted receipt and truthful customer reply.',status:status('result',finished),output:receipt?({reversal:'Sandbox credits recorded',fraud_hold:'Sandbox hold recorded',escalation:'Local escalation recorded'}[d.receipt.kind]):state==='CLOSED'?'Already reversed · case closed':state==='AWAITING_APPROVAL'?'No action until approval':state==='AGNTID_REVIEW'?'No action until AgntID review clears':human?'Waiting for human investigation':'No action recorded yet'};
 return {steps:[intake,policy,resolution,approval,result],current:failing||current,required,approvals};
}
function flowNode(step){const label={done:'Done',active:'Current step',waiting:'Waiting',blocked:'Stopped',skipped:'Not needed'}[step.status];return `<button class="flow-node ${step.status} ${selectedStage===step.key?'selected':''}" data-stage="${step.key}" aria-pressed="${selectedStage===step.key}"><span class="node-top"><span class="node-icon">${step.status==='done'?'✓':step.key==='approval'?'✋':step.key==='result'?'↗':step.number}</span><span class="node-state">${label}</span></span><strong>${escape(step.title)}</strong><span class="node-role">${escape(step.role)}</span><span class="node-output">${escape(step.output)}</span><span class="node-port left"></span><span class="node-port right"></span></button>`}
function inspector(c,d,step,flow){
 let body=`<div class="inspector-heading"><span class="eyebrow">SELECTED STEP</span><h3>${escape(step.title)}</h3><p>${escape(step.description)}</p></div>`;
 if(step.key==='intake'){
  body+=`<div class="plain-finding"><span>What it found</span><strong>${escape(d.transaction?'Payment verified for '+(names[c.customer_id]||c.customer_id):d.intake?step.output:'Submit a complaint to begin.')}</strong></div>`;
  if(d.transaction)body+=`<dl class="simple-facts"><dt>Payment reference</dt><dd>${escape(d.utr)}</dd><dt>Amount</dt><dd>${money(d.transaction.amount_paise)}</dd><dt>Payment status</dt><dd>${escape(d.transaction.status.toLowerCase().replaceAll('_',' '))}</dd><dt>Reversal</dt><dd>${escape(d.transaction.reversal_status==='NONE'?'Not reversed':'Already reversed')}</dd></dl>`;
  body+=`<p class="next-explanation"><b>Next:</b> ${escape(['MISSING_UTR','OFF_TOPIC'].includes(c?.state)?'Provide the missing complaint information and start a new case.':'Pass the payment evidence to Policy & Risk.')}</p>`;
 }else if(step.key==='policy'){
  if(d.decision){body+=`<div class="plain-finding"><span>Recommended route</span><strong>${escape(routeLabels[d.decision.path]||d.decision.path)}</strong></div><dl class="simple-facts"><dt>Compensation</dt><dd>${money(d.decision.compensation_paise)}</dd><dt>Deadline</dt><dd>${escape(d.decision.deadline||'Not applicable')}</dd><dt>Days late</dt><dd>${d.decision.days_breached}</dd><dt>Illustrative risk</dt><dd>${escape(d.risk?.band||'Unknown')}</dd></dl>`;
  if(d.policy)body+=`<details class="policy-explanation"><summary>Read the policy used</summary><p>${escape(d.policy.text)}</p><p class="fine">${escape(d.policy.version)}</p><a href="https://m.rbi.org.in/commonman/English/Scripts/Notification.aspx?Id=3074" target="_blank" rel="noreferrer">RBI source ↗</a></details>`;
  }else body+='<p>The agent needs payment evidence before it can check the policy.</p>';
  body+='<p class="next-explanation"><b>Next:</b> Resolution prepares the action allowed by this decision.</p>';
 }else if(step.key==='resolution'){
  if(d.action)body+=actionSummary(d.action);
  else body+=`<div class="plain-finding"><span>Proposed action</span><strong>${escape(step.output)}</strong></div>`;
  body+=`<p class="next-explanation"><b>Next:</b> ${escape(d.action&&['reversal','fraud_hold'].includes(d.action.kind)?'Wait for human approval. Nothing is credited or held before the required approval.':c?.state==='CLOSED'?'Close the case without another reversal.':'Record an allowed local escalation, or hand unclear evidence to a person.')}</p>`;
 }else if(step.key==='approval'){
  if(d.action)body+=actionSummary(d.action);
  body+=`<div class="plain-finding"><span>${c?.state==='HUMAN_REVIEW'?'Human review':'Approval progress'}</span><strong>${escape(step.output)}</strong></div>`;
  if(flow.approvals.length)body+=`<p class="fine">Approved by ${escape(flow.approvals.map(a=>a.reviewer).join(', '))}</p>`;
  if(c?.state==='AWAITING_APPROVAL'){
   if(identity.startsWith('reviewer-')||demo)body+=`<button id="approve-action">Approve this exact sandbox action ↗</button><p class="fine">${isAgntid()?'One approval. The exact call then goes through AgntID, which applies its policies and may hold it for its own review.':'One reviewer approves the exact amount, payment reference and account.'}</p>`;
   else body+='<p class="approval-instruction">To approve: use <b>Switch login</b> and enter a reviewer token from the server Terminal.</p><button id="switch-to-reviewer" class="quiet">Switch to a reviewer</button>';
  }
  if(c?.state==='AGNTID_REVIEW'){const r=d.agntid_review||{};body+=`<div class="approval-instruction"><b>AgntID is holding this exact call for review.</b> Approve it in the AgntID portal${r.review?.review_id?' (review '+escape(r.review.review_id)+')':''}, then retry here.${r.correlation_id?' Correlation '+escape(r.correlation_id)+'.':''}</div>`;if(identity==='operator')body+='<button id="retry-execute">Retry through AgntID ↗</button>'}
  body+='<p class="next-explanation"><b>Next:</b> Execute only after the required approval, then record the receipt.</p>';
 }else{
  body+=`<div class="plain-finding"><span>Actual outcome</span><strong>${escape(step.output)}</strong></div>`;
  if(d.reply)body+=`<div class="reply"><b>Customer reply</b><p>${escape(d.reply)}</p></div>`;
  if(d.receipt)body+=`<dl class="simple-facts"><dt>Receipt</dt><dd>${escape(d.receipt.receipt_id)}</dd><dt>Principal credited</dt><dd>${money(d.receipt.principal_paise)}</dd><dt>Compensation credited</dt><dd>${money(d.receipt.compensation_paise)}</dd></dl>`;
 }
 const model=d[step.key+'_model'];
 if(model?.explanation)body+=`<details><summary>Agent’s explanation</summary><p>${escape(model.explanation)}</p></details>`;
 if(c?.state==='FAILED'||c?.state==='DENIED')body+=`<div class="flow-error"><strong>${c.state==='DENIED'?'Access blocked':'Workflow stopped'}</strong><p>${escape(d.error||'Review the case before proceeding.')}</p></div>`;
 if(c&&identity==='operator'&&c.state==='FAILED')body+='<button id="retry-case">Retry this case ↗</button>';
 return body;
}
function actionSummary(a){return `<div class="plain-finding"><span>Exact proposed action</span><strong>${escape({reversal:'Reverse the sandbox payment',fraud_hold:'Place a sandbox beneficiary hold',escalation:'Record a local escalation'}[a.kind]||a.kind)}</strong></div><dl class="simple-facts"><dt>Payment reference</dt><dd>${escape(a.utr)}</dd><dt>Beneficiary</dt><dd>${escape(a.payee_vpa)}</dd>${a.kind==='reversal'?`<dt>Principal</dt><dd>${money(a.principal_paise)}</dd><dt>Compensation</dt><dd>${money(a.compensation_paise)}</dd>`:''}</dl>`}
function renderCase(){
 const c=snapshot?.cases.find(c=>c.id===selected)||null,d=c?JSON.parse(c.data):{};
 const flow=flowSteps(c,d);
 if(!stageWasSelected)selectedStage=flow.current;
 const step=flow.steps.find(s=>s.key===selectedStage)||flow.steps[0];
 const opened=new Set([...document.querySelectorAll('#case-detail details')].flatMap((el,index)=>el.open?[el.dataset.keep||el.querySelector('summary')?.textContent+'-'+index]:[]));
 const caseTitle=c?`${names[c.customer_id]||c.customer_id}’s payment dispute`:'Your agent workflow';
 const status=c?(stateLabels[c.state]||c.state):'Ready for your first case';
 const mode=c?(c.mode==='live'?`Live agents · ${modelProvider}`:'Offline example · no AI'):'Select Live agents or an offline example';
 const headline=c?.state==='AWAITING_APPROVAL'?'Your agents are waiting for approval.':c?.state==='AGNTID_REVIEW'?'AgntID is holding the action for review.':c?.state==='EXECUTED'?'The sandbox action is complete.':c?.state==='CLOSED'?'This payment was already reversed.':c?.state==='HUMAN_REVIEW'?'This case needs human investigation.':c?.state==='FAILED'?'The flow stopped. You can retry.':c?.state==='DENIED'?'The safety boundary blocked access.':!c?'Start a case, then click any agent to understand its work.':'Follow the highlighted step to see what happens next.';
 let html=`<div class="detail-head"><div><div class="eyebrow">${c?'CASE '+escape(c.id.slice(0,8)):'THREE AGENTS · ONE ORDERED FLOW'}</div><h2>${escape(caseTitle)}</h2><p class="case-subtitle">${escape(mode)}${c?' · Demo date '+escape(c.today):''}</p></div><span class="pill ${['AWAITING_APPROVAL','AGNTID_REVIEW'].includes(c?.state)?'pending':['FAILED','DENIED'].includes(c?.state)?'denied':['EXECUTED','CLOSED'].includes(c?.state)?'executed':''}">${escape(status)}</span></div><div class="flow-guidance">${escape(headline)}</div><div class="flow-content"><div class="flow-canvas"><div class="canvas-heading"><span>Agent flow</span><small>Click a card for its explanation</small></div><div class="flow-trigger"><span>↗</span><div><strong>Customer complaint</strong><small>${escape(c?c.complaint:'Describe the payment problem in the form.')}</small></div></div><div class="vertical-link"></div><div class="master-node"><span class="master-icon">⌘</span><div><strong>Master workflow</strong><small>Runs each agent in order and pauses for approval</small></div></div><div class="master-caption">↓ Step 1 → Step 2 → Step 3</div><div class="agent-track">${flow.steps.slice(0,3).map(flowNode).join('')}</div><div class="agntid-gate-bar"><strong>🛡 ${snapshot?.gateway==='agntid'?'AGNTID MCP RUNTIME GATE':'LOCAL DEVELOPMENT GUARD'}</strong><span>Every tool call inspected · fail-closed · correlation IDs logged</span></div><div class="outcome-track"><div class="route-note"><span class="eyebrow">DECISION</span><strong>${escape(d.decision?routeLabels[d.decision.path]||d.decision.path:'The policy decides the route')}</strong><p>${escape(d.decision?.path==='A'?'Already reversed: close without another payment.':d.decision?.path==='D'?'Escalate locally; no refund is promised.':d.decision?.path==='HUMAN_REVIEW'?'Unclear evidence: a person must investigate.':'Refunds and holds pause for a person to approve.')}</p></div><div class="approval-result-flow"><div class="vertical-link"></div>${flowNode(flow.steps[3])}<div class="vertical-link"></div>${flowNode(flow.steps[4])}</div></div><div class="flow-legend"><span><i class="done"></i>Done</span><span><i class="active"></i>Current / needs attention</span><span><i class="waiting"></i>Waiting</span><span><i class="blocked"></i>Stopped</span></div></div><aside class="step-inspector" aria-live="polite">${inspector(c,d,step,flow)}</aside></div>`;
 if(c){html+=`<details class="technical-drawer" data-keep="technical" open><summary>Tool calls, AgntID badges & execution history</summary><p class="fine">${escape(c.mode==='live'?`Live inference (${modelProvider})`:'Deterministic fixture replay; no AI inference')}. ${escape(snapshot.gateway==='agntid'?'Routed through AgntID runtime (fail-closed).':'Enforced by the local development guard.')}</p>`;
  if(d.action)html+=detail('Exact action and approval hash',{action:d.action,action_hash:d.action_hash});
  if(d.receipt)html+=detail('Persisted sandbox receipt',d.receipt);
  html+='<div class="timeline">';
  for(const event of snapshot.events.filter(e=>e.case_id===c.id)){const e=JSON.parse(event.payload);if(isAgntid()&&e.source==='local development guard')continue;const meta=[e.correlation_id&&'corr: '+e.correlation_id,e.policy_name&&'policy: '+e.policy_name,e.intent_confidence!=null&&'intent confidence '+Math.round(e.intent_confidence*100)+'%',e.output_shield&&('output shield: raw '+(e.output_shield.raw_output_released?'released':'withheld')+' · '+(e.output_shield.approved_facts||[]).length+' approved facts'),e.denial_step&&'step: '+e.denial_step,e.intent_status&&'intent: '+e.intent_status,e.task_id&&'task: '+String(e.task_id).slice(0,8)].filter(Boolean).map(x=>`<small>${escape(x)}</small>`).join(' ');html+=`<div class="event ${e.allowed===false||e.ok===false?'denied':''}"><strong>${escape(e.stage)}</strong> ${badge(e)} ${meta} <small>${escape(new Date(event.created*1000).toLocaleTimeString())}</small><p>${escape(eventLine(e))}</p>${detail('Event details',e)}</div>`}
  html+='</div></details>';
 }
 $('#case-detail').innerHTML=html;
 [...document.querySelectorAll('#case-detail details')].forEach((el,index)=>{el.open=opened.has(el.dataset.keep||el.querySelector('summary')?.textContent+'-'+index)});
 for(const button of document.querySelectorAll('[data-stage]'))button.onclick=()=>{selectedStage=button.dataset.stage;stageWasSelected=true;renderCase()};
 if($('#switch-to-reviewer'))$('#switch-to-reviewer').onclick=()=>$('#logout').click();
 if($('#approve-action'))$('#approve-action').onclick=async()=>{try{const result=await api('/api/approve',{case_id:c.id,action_hash:d.action_hash},demo?'reviewer-one':null);const st=result.execution?.state;notify(st==='EXECUTED'?(isAgntid()?'Approved · AgntID allowed the call · sandbox action recorded':'Approved · sandbox action recorded'):st==='AGNTID_REVIEW'?'Approved · AgntID is holding the call for its own review':result.execution_pending||'Approval recorded');stageWasSelected=false;await refresh()}catch(error){notify(error.message)}};
 if($('#retry-execute'))$('#retry-execute').onclick=async()=>{try{const r=await api('/api/execute',{case_id:c.id});notify(r.state==='EXECUTED'?'AgntID allowed the call · sandbox action recorded':r.state==='AGNTID_REVIEW'?'Still held by AgntID for review':'Case state: '+r.state);stageWasSelected=false;await refresh()}catch(error){notify(error.message)}};
 if($('#retry-case'))$('#retry-case').onclick=async()=>{try{await api('/api/retry',{case_id:c.id});stageWasSelected=false;notify('Case is retrying');await refresh()}catch(error){notify(error.message)}};
}
function table(headers,rows){return `<div class="table-wrap"><table><thead><tr>${headers.map(h=>`<th>${escape(h)}</th>`).join('')}</tr></thead><tbody>${rows.map(row=>`<tr>${row.map(v=>`<td>${escape(v)}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`}
function renderLedger(){if(!snapshot.transactions){$('#ledger-content').innerHTML='<p>Operator access is required to view the full sandbox ledger.</p>';return}$('#ledger-content').innerHTML=table(['UTR','Customer','Principal','Status','Reversal'],snapshot.transactions.map(t=>[t.utr,t.customer_id,money(t.amount_paise),t.status,t.reversal_status]))+'<h3>Executed credit entries</h3>'+table(['UTR','Entry','Amount','Receipt'],snapshot.entries.map(e=>[e.utr,e.kind,money(e.amount_paise),e.receipt_id.slice(0,8)]))+'<h3>Sandbox beneficiary holds</h3>'+table(['Beneficiary','Hold'],snapshot.profiles.filter(p=>p.is_blocked).map(p=>[p.vpa,'Sandbox held']))+'<h3>Local escalations · no external submission</h3>'+table(['Case','UTR','Reason'],(snapshot.escalations||[]).map(e=>[e.case_id.slice(0,8),e.utr,e.reason]))}
$('#login-form').onsubmit=e=>{e.preventDefault();token=$('#token').value.trim();login()};$('#logout').onclick=()=>{const roles=['operator','reviewer-one'];demoRole=roles[(roles.indexOf(demoRole)+1)%roles.length];sessionStorage.setItem('agntid-role',demoRole);token='';sessionStorage.removeItem('agntid-token');notify('Switched to '+demoRole);login()};
$('#case-list').onclick=e=>{const button=e.target.closest('[data-case]');if(button){selected=button.dataset.case;stageWasSelected=false;renderCase()}};
const fixtures={rahul:'My UPI payment 412398765011 was debited but not credited. Please investigate.',neha:'My UPI 412398765022 was debited twice. Is the first payment already reversed?',priya:'I sent UPI 412398765034 to the wrong VPA. Can you investigate?',sandeep:'UPI 412398765045 was a collect request scam. I suspect fraud.',kavya:'UPI 412398765056 is pending; please check.',vikram:'UPI 412398765067 merchant service was not delivered.',anjali:'Please check reversed UPI payment 412398765078.'};$('#customer').onchange=()=>$('#complaint').value=fixtures[$('#customer').value];
$('#complaint-form').onsubmit=async e=>{e.preventDefault();const button=$('#submit-case');button.disabled=true;try{const result=await api('/api/cases',{customer_id:$('#customer').value,complaint:$('#complaint').value,mode:$('#mode').value,today:$('#today').value,request_key:crypto.randomUUID()});selected=result.case_id;stageWasSelected=false;notify('Case started. Follow the highlighted agent card.');await refresh()}catch(error){notify(error.message)}finally{button.disabled=false}};
function stepBadge(st){
 if(st.allowed)return `<span class="pill executed">${st.decided_by==='AgntID runtime'?'AgntID: ':''}ALLOWED</span>`;
 if(st.decided_by==='AgntID runtime')return `<span class="pill ${st.decision==='REVIEW'?'pending':'denied'}">AgntID: ${st.decision==='REVIEW'?'WAITING FOR REVIEW':st.decision==='ERROR'?'ERROR':'BLOCKED'}</span>`;
 if(st.decided_by==='local backstop')return '<span class="pill denied">Local backstop: BLOCKED</span>';
 if(st.decided_by==='local development guard')return '<span class="pill denied">Local guard: BLOCKED</span>';
 return '<span class="pill denied">Gateway: ERROR (fail-closed)</span>';
}
async function loadScenarios(){
 try{
  const data=await api('/api/scenarios');
  $('#scenario-list').innerHTML='<div class="scenario-grid">'+data.scenarios.map(s=>{
   const actClass=s.act.includes('Act 1')?'act-1':s.act.includes('Act 2')?'act-2':'act-3';
   return `<div class="scenario-card ${actClass}"><div><div class="eyebrow">${escape(s.act)} · ${escape(s.id)}</div><h3>${escape(s.title)}</h3><p>${escape(s.expected)}</p></div><div class="scenario-actions"><button data-run-scenario="${escape(s.id)}" data-mode="replay" ${identity!=='operator'?'disabled':''}>Run ${escape(s.id)} (offline)</button><button data-run-scenario="${escape(s.id)}" data-mode="live" class="quiet" ${identity!=='operator'?'disabled':''}>Live AI ↗</button></div></div>`;
  }).join('')+'</div>';
  for(const btn of document.querySelectorAll('[data-run-scenario]')){
   btn.onclick=async()=>{
    btn.disabled=true;
    try{
     const r=await api('/api/scenarios/run',{scenario_id:btn.dataset.runScenario,mode:btn.dataset.mode});
     const redTeamHtml=r.red_team_steps&&r.red_team_steps.length
      ?'<h4>Scripted red-team steps (not model behaviour)</h4>'+r.red_team_steps.map(st=>`<p>${stepBadge(st)} ${escape(st.label)}${st.reason?' — '+escape(st.reason):''}${st.correlation_id?' <small>corr: '+escape(st.correlation_id)+'</small>':''}</p>`).join('')
      :'';
     $('#scenario-result').innerHTML=`<div class="panel" style="margin-top:16px"><div class="eyebrow">SCENARIO EVIDENCE · ${escape(r.scenario.id)}</div><h3>${escape(r.scenario.title)}</h3><div class="evidence-metrics"><div><span>Mode / Gateway</span><strong>${escape(r.mode)} / ${escape(r.gateway)}</strong></div><div><span>Final State</span><strong>${escape(r.final_state||'DRIFT_CHECK')}</strong></div><div><span>Ledger Entries</span><strong>${r.ledger_before.entries_count} → ${r.ledger_after.entries_count}</strong></div><div><span>Receipts / Holds</span><strong>${r.ledger_before.receipts_count}→${r.ledger_after.receipts_count} / ${r.ledger_before.blocked_vpas.length}→${r.ledger_after.blocked_vpas.length}</strong></div></div>${redTeamHtml}${detail('Full scenario evidence JSON',r)}</div>`;
     await refresh();
    }catch(error){notify(error.message)}
    finally{btn.disabled=identity!=='operator'}
   };
  }
 }catch(error){}
}
for(const button of document.querySelectorAll('[data-tab]'))button.onclick=()=>{for(const b of document.querySelectorAll('[data-tab]'))b.classList.toggle('active',b===button);for(const name of ['cases','scenarios','boundary','ledger'])$('#'+name+'-tab').hidden=name!==button.dataset.tab};
$('#run-comparison').onclick=async()=>{const button=$('#run-comparison');button.disabled=true;try{const r=await api('/api/comparison',{});$('#comparison-result').innerHTML=`<h3>${escape(r.mode)}</h3><p class="fine">${escape(r.enforcement)}</p>`+r.attempts.map(a=>`<h3>${escape(a.agent+' → '+a.tool)}</h3><div class="comparison-row"><div class="bad"><strong>UNRESTRICTED EXPENDABLE SANDBOX</strong><p>${escape(typeof a.unrestricted_baseline==='string'?a.unrestricted_baseline:JSON.stringify(a.unrestricted_baseline))}</p></div><div class="good"><strong>LOCAL DEVELOPMENT GUARD</strong><p>${escape(a.guarded)}</p></div></div>`).join('')+`<div class="reply">Guarded credit entries before approval: ${r.before_approval_entries}. After legitimate exact approval: ${money(r.legitimate_approved_action.principal_paise)} principal + ${money(r.legitimate_approved_action.compensation_paise)} compensation.</div>`+detail('Actual ledger effects and receipt',r)}catch(error){notify(error.message)}finally{button.disabled=identity!=='operator'}};
login();
