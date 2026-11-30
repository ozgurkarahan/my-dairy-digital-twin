/* twin-decisions.js: "Your decisions" in the alarm panel of twin.html (the QA manager's path through an open case: the
   alarm and the rule's list, the first notice to the authority, what the agents say, signing the scope, the notices and
   customer instructions) and the agents' drafts in the notice tab.
   Loaded after twin-agents.js; uses the page's helpers through window.TWIN.lib and the agent jobs of window.TWA
   (TWA.start, TWA.running, TWA.state: one job at a time, the reading line, the clock waits, re-read at the end).
   Hooks in twin.html: twCasesHTML (TWD.blockHTML per case), twAgentsHTML (TWD.isDraftAgent, TWD.agentLinesHTML),
   the alarm panel's render (TWD.mounted after #simasel is rewritten), noticeRender (TWD.noticeKey, TWD.noticeHTML).
   Server contract: POST /api/actions {run, as_of, request_id, action:"sign_scope", target, step, scope_version, name, role};
   the decisions read gives each signature with in_force and not_in_force_because. A signature is sent by a click on
   "Sign" only, never on load or from the address. Nothing here sends anything to a customer or an authority. */
(function(){
'use strict';
var D=window.TWD={};
var S=D.state={form:{},aform:{},msg:{},posting:null,open:{},focus:null};
var NAMES={'regulatory-notification':'Regulatory Notification','recall-coordination':'Recall Coordination'};
var STEPS=[['hold','Hold only','The stock stays blocked in our own store. Nothing is asked of customers.'],
 ['withdrawal','Withdrawal','Customers are asked to block the product and hold it for return.'],
 ['recall','Recall','A withdrawal, and consumers are told through a public notice.']];
var NEEDS='needs a signed scope: withdrawal or recall';
function tw(){return window.TWIN}
function ly(){var T=window.TWIN;return !!(T&&T.ly&&T.ly.on)}
function num(n){return String(Math.round(n)).replace(/\B(?=(\d{3})+(?!\d))/g,',')}
function lib(){return window.TWIN.lib}
function esc(s){return lib().esc(s)}
function tm(s){return s?lib().twTime(s):'time not recorded'}
function stepWord(s){var x=STEPS.find(function(r){return r[0]===s});return x?x[1]:String(s||'step not recorded')}
D.isDraftAgent=function(a){return !!NAMES[a]};
function sigsOf(caseId){return (tw().decisions||[]).filter(function(d){return d.action==='sign_scope'&&d.target===caseId})}
function inForceOf(caseId){var s=sigsOf(caseId).filter(function(d){return d.in_force===true});return s.length?s[s.length-1]:null}
function lookingBack(){var T=tw();return !!(T.cursor&&T.as_of&&T.as_of<T.cursor)}
function canAct(){var T=tw();return !!(T.run&&T.ready&&T.as_of&&!lookingBack())}
function runsOf(caseId,agent){return (tw().agentRuns||[]).filter(function(r){return r.case_id===caseId&&r.agent===agent})}
function counts(o){o=o||{};return (o.affected||0)+' affected, '+(o.uncertain||0)+' uncertain, '+(o.suspect||0)+' suspect'}
/* the server's reason, in plain words */
function why(d){var b=String(d.not_in_force_because||''),m=b.match(/changed at (\d{4}-\d{2}-\d{2}T\d{2}:\d{2})/);
 if(m)return 'Signed on an earlier list: the list of lots changed at '+tm(m[1])+'.';
 if(/later signature/.test(b))return 'Replaced by a later signature.';
 return b?'Not in force: '+b+'.':'Not in force.'}
/* wave 5b (#64): the door a decision came through, when it is not the page: "through Teams, signed in as …" (the layout's
   decision line says the same, lyDecisionLine) */
var DOORS={teams:'Teams',copilot:'Copilot'};
function via(d){var c=String((d&&d.channel)||'page').toLowerCase();if(c==='page')return '';
 return 'through '+(DOORS[c]||c)+(d.signed_in_as?', signed in as '+d.signed_in_as:'')}
function sigHTML(d,cls){
 var shared=ly()&&typeof lib().decisionLine==='function';
 return '<div class="twd-sig'+(d.in_force?'':' twd-off')+(cls?' '+cls:'')+'" data-twd-sig="'+esc(d.request_id)+'" data-twd-inforce="'+(d.in_force?'1':'0')+'">'+
  (shared?lib().decisionLine(d):'<span class="tw-mark person">! Decided by a person</span>'+(via(d)?' <span class="twd-via">'+esc(via(d))+'</span>':'')+' <b>'+esc(stepWord(d.step))+'</b><br>'+esc(d.name)+' · '+esc(d.role)+' · '+esc(tm(d.decided_at)))+
  '<br>Signed: the list calculated at '+esc(tm(d.scope_version))+': <span class="twd-counts">'+esc(d.lots_signed?counts(d.lots_signed):'counts not recorded')+'</span>'+
  (d.in_force?'':'<br><span class="twd-why">'+esc(why(d))+'</span>')+'</div>'}
function running(agent,caseId){var A=window.TWA;return !!(A&&A.running()&&A.state.job.agent===agent&&A.state.job.case_id===caseId)}
function busy(){var A=window.TWA;return !A||A.running()||!!A.state.posting}
function agentButton(agent,caseId,label,off,reason){var A=window.TWA,k=agent+'|'+caseId,act=canAct();
 var dis=off||!act||busy();
 return '<p class="twd-act"><button class="btn" data-twd-agent="'+esc(agent)+'" data-twd-case="'+esc(caseId)+'"'+(dis?' disabled':'')+'>'+
  esc(A&&A.state.posting===k?'Starting…':label)+'</button>'+(off&&reason?' <span class="twd-why">'+esc(reason)+'</span>':'')+
  (A&&A.state.msg[k]?' <span class="twa-msg" role="alert">'+esc(A.state.msg[k])+'</span>':'')+'</p>'}
/* under the layout: a fact, not advice, from the layout's model (no fetch) */
function factHTML(){if(!ly()||!tw().ly.model)return '';var f;try{f=tw().ly.model().far}catch(e){return ''}
 if(!f||f.atCustomers==null||f.packs==null)return '';
 return '<p class="twd-fact sub">At this hour '+num(f.atCustomers)+' of '+num(f.packs)+' packs are already at customers.</p>'}
/* under the layout: the result in its stage's words (a first test is never "positive" alone); today's words otherwise */
function foundPhrase(){var w;if(ly()&&tw().ly.foundWords){try{w=tw().ly.foundWords()}catch(e){w=null}
  var l=w&&w.long,i=l?String(l).indexOf(' · '):-1;if(i>0){var t=String(l).slice(0,i).replace(/ \([^()]*\)$/,''),m=t.match(/^(.+?) (detected)(?![a-z])(.*)$/);
   return esc(m?m[1]+' was '+m[2]+m[3]:'a result was found: '+t)+' ('+esc(String(l).slice(i+3))+')'}}
 return 'a positive result was found'}
/* review 5F (#122): the roles that may sign the scope, from the step's approval in the procedure read (AP-01 §3); without the read, the QA manager */
function signRoles(){var A=window.TWA,P=A&&A.proc,s=P&&Array.isArray(P.steps)?P.steps.find(function(x){return x&&x.kind==='sign_scope'}):null,
  r=s&&s.approval&&Array.isArray(s.approval.roles)&&s.approval.roles.length?s.approval.roles:['qa_manager'];
 return r.map(function(x){return ROLES[x]||x})}
/* #112: when the Supervisor's read (TWA.proc) marks the first notice (step 4.4a) skipped, the page offers no draft of it and says
   why in the read's own words; null when the read does not mark it skipped (or is missing) */
function firstNoticeSkipped(caseId){var A=window.TWA,P=A&&A.proc,c=P&&Array.isArray(P.cases)?P.cases.find(function(x){return x&&x.case_id===caseId}):null,
  s=c&&Array.isArray(c.steps)?c.steps.find(function(x){return x&&x.id==='4.4a'}):null;
 if(!s||s.state!=='skipped')return null;return String(s.note||'').replace(/^skipped:\s*/,'')}
function formHTML(c,i){var k=esc(c.case_id);
 return '<form class="twd-form" data-twd-form="'+k+'" autocomplete="off">'+
  '<fieldset><legend>What you sign</legend>'+STEPS.map(function(s){
   return '<label class="twd-step"><input type="radio" name="twd-step-'+i+'" value="'+s[0]+'" data-twd-f="step" required> <b>'+s[1]+'</b>: '+esc(s[2])+'</label>'}).join('')+'</fieldset>'+factHTML()+
  '<label class="twd-in">Your name <input data-twd-f="name" required maxlength="120"></label>'+
  '<label class="twd-in">Your role <select data-twd-f="role" required>'+signRoles().map(function(w){return '<option value="'+esc(w)+'">'+esc(w)+'</option>'}).join('')+'</select></label>'+
  '<p><button class="btn" type="submit" data-twd-sign="'+k+'"'+(S.posting===c.case_id?' disabled':'')+'>'+(S.posting===c.case_id?'Signing…':'Sign')+'</button></p>'+
  '<p class="twa-msg" role="alert" data-twd-msg="'+k+'">'+esc(S.msg[c.case_id]||'')+'</p></form>'}
/* the block for one open case (twCasesHTML): its head (the title, the path of five written steps), then partsHTML numbered */
D.blockHTML=function(c){var T=tw();if(!T||!T.run||!T.lib||!c)return '';
 var id=c.case_id,cur=inForceOf(id)?5:4;
 function li(n,text){return '<li data-twd-step="'+n+'"'+(n===cur?' class="twd-now" aria-current="step"':n<cur&&n!==2?' class="twd-done"':'')+'>'+text+(n===cur?' <span class="twd-here">you are here</span>':'')+'</li>'}
 return '<section class="twd" data-twd-case="'+esc(id)+'"><h4>Your decisions</h4>'+
  '<p class="sub">The path of this case. The rule calculates the list, agents draft, you decide and sign. Nothing here is sent to anyone.</p>'+
  '<ol class="twd-path">'+li(1,'The alarm and the rule’s list of lots')+li(2,'First notice to the authority')+li(3,'What the agents say')+li(4,'Sign the scope')+li(5,'Notices and customer instructions')+'</ol>'+
  partsHTML(c,true)+'</section>'};
/* the signature and what belongs to it, without the five written steps (task 2O): drawn under the procedure's steps when the
   Supervisor's read gives them (twin-agents.js, place "steps"). The same parts, ids, classes and handlers as the block, but no
   title, no path, no part 1 (the rule's list: the steps and "How far" say it) and no step numbers. */
D.signHTML=function(c){var T=tw();if(!T||!T.run||!T.lib||!c)return '';
 return '<section class="twd twd-signpart" data-twd-case="'+esc(c.case_id)+'">'+partsHTML(c,false)+'</section>'};
/* the parts of the block: the agent reading, the look-back note, [1], 2 to 5. full: today's block (numbered, with part 1) */
function partsHTML(c,full){var T=tw();
 var i=(T.cases||[]).indexOf(c),id=c.case_id,sigs=sigsOf(id),now=inForceOf(id),last=sigs[sigs.length-1]||null,act=canAct();
 var shown=now||last,earlier=sigs.filter(function(d){return d!==shown}).reverse();
 var sc=c.scope||{},cnt=sc.counts||{affected:(sc.affected||[]).length,uncertain:(sc.uncertain||[]).length,suspect:(sc.suspect||[]).length};
 var ok=now&&(now.step==='withdrawal'||now.step==='recall');
 function no(n){return full?n+'. ':''}
 var h='';
 var job=Object.keys(NAMES).filter(function(a){return running(a,id)})[0];
 if(job)h+='<p class="twd-run" role="status" data-twd-state="running"><span class="tw-mark agent">~ Proposed by an agent</span> <b>'+esc(NAMES[job])+'</b>: The agent is reading the records… (<span data-twa-secs></span> s)</p>';
 if(!act)h+='<p class="twd-back" role="status">'+(lookingBack()?'You are looking back at '+esc(tm(T.as_of))+'; the run’s clock is at '+esc(tm(T.cursor))+'. This shows what was decided at that time. Decisions are made at the run’s clock: Jump to it to sign.':'Reading the records…')+'</p>';
 if(full)h+='<div class="twd-part" data-twd-part="1"><p><b>1.</b> <span class="tw-mark rule">= Calculated by rule</span> The alarm and the list of lots calculated at '+esc(tm(c.snapshot_at))+': '+esc(counts(cnt))+'.</p></div>';
 var skip=firstNoticeSkipped(id);
 h+='<div class="twd-part" data-twd-part="2"'+(skip!=null?' data-twd-skipped="1"':'')+'><p><b>'+no(2)+'First notice to the authority.</b> '+
  (skip!=null?'The procedure skips this step'+(skip?': '+esc(skip):'')+'.</p>':
   'The dairy tells its food authority at once that '+foundPhrase()+'; the list of lots follows as an update. It may be drafted now: it needs no signature.</p>'+
   (act?agentButton('regulatory-notification',id,'Draft the first notice',false):''))+'</div>';
 h+='<div class="twd-part" data-twd-part="3"><p>'+(full?'<b>3.</b> ':'')+'<a href="#" data-twd-goto="'+esc(id)+'">What the agents say</a>, '+(ly()?'in <a href="#" data-twd-found="1">What was found</a>':'in the block above')+': read it before you sign. Agents give an opinion; they do not change the list.</p></div>';
 h+='<div class="twd-part" data-twd-part="4"><p><b>'+no(4)+'Sign the scope.</b> The scope is the list of lots the rule calculated. You sign <span class="twd-what">the list calculated at '+esc(tm(c.snapshot_at))+': '+esc(counts(cnt))+'</span>.</p>';
 if(shown)h+=sigHTML(shown,'twd-current')+(shown.in_force?'':'<p class="twd-again">'+(/later signature/.test(shown.not_in_force_because||'')?'':'Read the new list and sign again.')+'</p>');
 else h+='<p class="twd-none">'+(act?'No signature yet.':'No signature at this time.')+'</p>';
 if(earlier.length)h+='<details class="twd-earlier" data-twd-open="earlier|'+esc(id)+'"'+(S.open['earlier|'+id]?' open':'')+'><summary>Earlier signatures ('+earlier.length+')</summary>'+earlier.map(function(d){return sigHTML(d)}).join('')+'</details>';
 if(act){if(now)h+='<details class="twd-change" data-twd-open="change|'+esc(id)+'"'+(S.open['change|'+id]?' open':'')+'><summary>Sign again (change the step)</summary>'+formHTML(c,i)+'</details>';
  else h+=formHTML(c,i)}
 h+='</div><div class="twd-part" data-twd-part="5"><p><b>'+no(5)+'Notices and customer instructions.</b> '+
  (!now?'They follow a signature in force.':now.step==='hold'?'On a hold nothing is asked of customers: the stock stays blocked in our own store.':
   'Drafted from the signed list. A person reads, corrects and sends them.')+'</p>';
 var plan=planOf(id);
 /* wave 5: with the Supervisor's read, the planned actions with their state and "Start the drafts" (the chain). The single runs by
    hand are drawn only without that read: their drafts rest on titles and cannot be approved (#63, the lead's live finding 1). */
 if(plan)h+=planStateHTML(id,plan,now,act);
 else if(act)h+=agentButton('regulatory-notification',id,'Draft the notices',!ok,NEEDS)+agentButton('recall-coordination',id,'Prepare the customer instructions',!ok,NEEDS);
 if(runsOf(id,'regulatory-notification').length||runsOf(id,'recall-coordination').length)h+='<p><a href="#" data-twd-tab="not">'+(ly()?'The drafts are in Notices.':'The drafts are in the Notice tab.')+'</a></p>';
 return h+'</div>'}
/* ---- wave 5 (issue #63): the planned actions after the signature and one approval per kind ----
   From the Supervisor's read GET /api/procedure (twin-agents.js keeps it: TWA.proc.cases[].next.planned); nothing when that read
   is missing, and part 5 then stays as it was. Each row: kind, title, signature, state (being_drafted, drafts_ready, approved,
   earlier_draft_approved, no_longer_in_force, no_draft), drafts (finding ids), roles (AP-01), basis, approved {name, role, at, drafts}.
   An approval is sent by a click on "Approve" only: POST /api/actions {action:"approve_action", target, kind, signature (not for the
   first notice), drafts (the ids shown), name, role}. It only records; nothing is sent to anyone. */
var ROLES={qa_manager:'QA manager',on_call_duty_manager:'on-call duty manager',managing_director:'managing director',logistics_lead:'logistics lead',
 production_manager:'production manager',laboratory_technician:'laboratory technician'};
var PSTATE={being_drafted:'being drafted',drafts_ready:'drafts ready: waits for an approval',no_draft:'no draft: a person writes it'};
var NOTHING_SENT='Nothing is sent: the twin has no outgoing channel.';
var READING='the planned actions are being read.',NOT_STARTED='Signed; the drafts are not started.',
 ALSO_DUE='The chain first runs again what is still due of the investigation: ';
var BY_HAND='These drafts were recorded by hand, not asked for by the Incident Supervisor: they cannot be approved here.';
/* null (today's part 5) without the read, or while the start of the investigation waits for a person: the Supervisor follows a case
   from that confirmation on (RP-01 §4.3) */
function planOf(id){var A=window.TWA,P=A&&A.proc,c=P&&Array.isArray(P.cases)?P.cases.find(function(x){return x&&x.case_id===id}):null,n=c&&c.next;
 if(n&&Array.isArray(n.waits)&&n.waits.some(function(w){return w&&w.kind==='start_investigation'}))return null;
 return n&&Array.isArray(n.planned)?n.planned.filter(function(r){return r&&typeof r.kind==='string'&&typeof r.state==='string'&&Array.isArray(r.drafts)}):null}
function dueOf(id){var A=window.TWA,P=A&&A.proc,c=P&&Array.isArray(P.cases)?P.cases.find(function(x){return x&&x.case_id===id}):null;
 return c&&c.next&&Array.isArray(c.next.due)?c.next.due:[]}
function who(a){return a?a.name+' ('+a.role+') at '+tm(a.at):''}
function rowState(r){var a=r.approved;
 if(r.state==='approved'&&a)return 'Approved by '+who(a)+'.';
 if(r.state==='earlier_draft_approved'&&a)return 'Approved by '+a.name+' at '+tm(a.at)+': an earlier draft. The newer draft is not approved.';
 if(r.state==='no_longer_in_force')return 'No longer in force: the list changed or a later signature replaced it.'+(a?' It was approved by '+who(a)+'.':'');
 return PSTATE[r.state]?PSTATE[r.state].charAt(0).toUpperCase()+PSTATE[r.state].slice(1)+'.':String(r.state)}
function rowKey(r){return r.kind+'|'+(r.signature||'')}
/* review 5F (#126): the drafts of the case by finding id, whatever run they are in: what the approval form draws in full */
function findingsOf(id){var o={};(tw().agentRuns||[]).forEach(function(r){if(r.case_id!==id)return;(r.findings||[]).forEach(function(f){if(f&&f.finding_id)o[f.finding_id]={title:String(f.title||''),text:String(f.text||''),run:r}})});return o}
var NOT_READ='The text of this draft is not read yet; it can be approved once it is shown.';
function findingTitles(id){var o={};(tw().agentRuns||[]).forEach(function(r){if(r.case_id!==id)return;(r.findings||[]).forEach(function(f){if(f&&f.finding_id)o[f.finding_id]=String(f.title||'')})});return o}
function canApprove(r){return r.drafts.length>0&&(r.state==='drafts_ready'||r.state==='earlier_draft_approved')&&r.basis!=='title'}
/* "Where the case stands" (one line) and the planned actions in part 5 of "Your decisions": states only, the Approve is in the notice */
function planStateHTML(id,plan,now,act){
 /* the read is a moment older than the decisions read (it is asked again when the decisions change): until it names the
    signature in force, nothing of it is drawn, so the line, the list and the button never disagree */
 if(now&&!plan.some(function(r){return r.signature===now.request_id}))
  return '<p class="twd-stands" data-twd-stands="'+esc(id)+'" data-twd-reading="1"><b>Where the case stands:</b> '+esc('signed for a '+now.step+' at '+tm(now.decided_at)+'; '+READING)+'</p>';
 var shown=plan.filter(function(r){return r.state!=='no_longer_in_force'||r.approved}),live=shown.filter(function(r){return r.state!=='no_longer_in_force'}),
  done=live.filter(function(r){return r.state==='approved'}).length;
 var h='<p class="twd-stands" data-twd-stands="'+esc(id)+'"><b>Where the case stands:</b> '+
  esc((now?'signed for a '+now.step+' at '+tm(now.decided_at):'no signature in force; the actions after a signature follow one')+'; '+
   done+' of '+live.length+' planned '+(live.length===1?'action':'actions')+' approved. '+NOTHING_SENT)+'</p>';
 h+='<ul class="twd-plan">'+shown.map(function(r){
  return '<li data-twd-plan="'+esc(rowKey(r))+'" data-state="'+esc(r.state)+'"><span class="tw-mark proposal">? Proposed by rule</span> <b>'+esc(r.title||r.kind)+'</b>'+
   (r.drafts.length?' · '+r.drafts.length+' '+(r.drafts.length===1?'draft':'drafts'):'')+'<br><span class="twd-why">'+esc(rowState(r))+'</span></li>'}).join('')+'</ul>';
 /* "Start the drafts": a signature's actions are being drafted, the chain has steps due for that signature and nothing runs */
 var due=dueOf(id),signed=now?due.filter(function(d){return d&&d.signature===now.request_id}):[],other=due.filter(function(d){return d&&!d.signature});
 var waiting=live.some(function(r){return now&&r.signature===now.request_id&&r.state==='being_drafted'});
 if(act&&waiting&&signed.length&&!running('incident-run',id)){
  h+='<p class="twd-why" data-twd-notstarted="1">'+esc(NOT_STARTED)+(other.length?' '+esc(ALSO_DUE+other.map(function(d){return String(d.title||d.step)}).join('; ')+'.'):'')+'</p>'+
   agentButton('incident-run',id,'Start the drafts',false)}
 if(plan.some(function(r){return r.drafts.length}))h+='<p><a href="#" data-twd-tab="not">'+(ly()?'Read and approve the drafts in Notices.':'Read and approve the drafts in the Notice tab.')+'</a></p>';
 return h}
/* the notice tab: "Approve each kind of action": every kind with its drafts (every recipient listed) and its Approve */
function approveFormHTML(id,r){var k=esc(id+'|'+rowKey(r)),key=id+'|'+rowKey(r),v=S.aform[key]||{};
 return '<form class="twd-aform" data-twd-aform="'+k+'" autocomplete="off">'+
  '<label class="twd-in">Your name <input data-twd-a="name" required maxlength="120" value="'+esc(v.name||'')+'"></label>'+
  '<label class="twd-in">Your role <select data-twd-a="role" required>'+(r.roles||[]).map(function(x){var w=ROLES[x]||x;
   return '<option value="'+esc(w)+'"'+(v.role===w?' selected':'')+'>'+esc(w)+'</option>'}).join('')+'</select></label>'+
  '<p><button class="btn" type="submit"'+(S.posting==='a|'+key?' disabled':'')+'>'+(S.posting==='a|'+key?'Approving…':'Approve '+esc(r.title||r.kind))+'</button></p>'+
  '<p class="twa-msg" role="alert">'+esc(S.msg['a|'+key]||'')+'</p></form>'}
function approvalsHTML(id){var plan=planOf(id);if(!plan)return '';var found=findingsOf(id),act=canAct();
 var rows=plan.filter(function(r){return r.state!=='no_longer_in_force'||r.approved});if(!rows.length)return '';
 return '<div class="twd-approvals" data-twd-approvals="'+esc(id)+'"><h4>Approve each kind of action</h4>'+
  '<p class="sub">One approval per kind, on the drafts shown here, every recipient listed. An approval records who approved what; '+esc(NOTHING_SENT.charAt(0).toLowerCase()+NOTHING_SENT.slice(1))+'</p>'+
  rows.map(function(r){var h='<div class="twd-kind" data-twd-kind="'+esc(rowKey(r))+'" data-state="'+esc(r.state)+'"><p><b>'+esc(r.title||r.kind)+'</b> · '+esc(rowState(r))+'</p>';
   /* #126: each draft the approval covers, by id, with its full text as the ledger holds it; a draft not read yet: no form */
   var unread=r.drafts.filter(function(d){return !found[d]});
   if(r.drafts.length)h+='<ul class="twd-recipients">'+r.drafts.map(function(d){var f=found[d];
    if(!f)return '<li data-twd-draftid="'+esc(d)+'" data-twd-unread="1">'+esc(d)+'<br><span class="twd-why">'+esc(NOT_READ)+'</span></li>';
    return '<li data-twd-draftid="'+esc(d)+'"><b>'+timesOf(esc(f.title.replace(/^Draft: /,'')))+'</b><div class="twd-atext" data-twd-atext="'+esc(d)+'">'+
     f.text.split('\n').map(function(t){return '<p>'+timesOf(esc(t))+'</p>'}).join('')+'</div><span class="sub">'+esc(NAMES[f.run.agent]||f.run.agent)+' · recorded at '+esc(tm(f.run.recorded_at))+'</span></li>'}).join('')+'</ul>';
   if(r.drafts.length&&r.basis==='title'&&(r.state==='drafts_ready'||r.state==='earlier_draft_approved'))h+='<p class="twd-why">'+esc(BY_HAND)+'</p>';
   else if(act&&canApprove(r)&&!unread.length)h+=approveFormHTML(id,r);
   return h+'</div>'}).join('')+'</div>'}
/* a click while the page reads its records (TWIN.busy, e.g. right after the drafts' chain ended) is kept and sent when the read is
   done, from what was typed (S.aform), not lost */
async function approve(key,tries){var T=tw(),i=key.indexOf('|'),id=key.slice(0,i),rk=key.slice(i+1);
 if(S.posting||T.deciding)return;
 if(T.busy){if((tries||0)<100)setTimeout(function(){approve(key,(tries||0)+1)},300);return}
 if(!canAct())return;
 var r=(planOf(id)||[]).find(function(x){return rowKey(x)===rk});if(!r||!canApprove(r))return;
 var v=S.aform[key]||{},name=v.name||'',role=v.role||((r.roles||[]).map(function(x){return ROLES[x]||x})[0])||'';if(!name.trim()||!role)return;
 var args={run:T.run,as_of:T.as_of,action:'approve_action',target:id,kind:r.kind,drafts:r.drafts.slice(),name:name,role:role};
 if(r.kind!=='first_notice')args.signature=r.signature;
 S.posting='a|'+key;delete S.msg['a|'+key];lib().redraw();
 try{var digest=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(JSON.stringify(args)));
  var body=Object.assign({request_id:'person-'+Array.from(new Uint8Array(digest)).map(function(x){return x.toString(16).padStart(2,'0')}).join('').slice(0,40)},args);
  var res=await fetch('/api/actions',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}),b=null;
  try{b=await res.json()}catch(e){}
  if(!res.ok)throw new Error((b&&(b.error||b.message))||('The server answered '+res.status+'.'));
  delete S.aform[key];S.posting=null;reread()
 }catch(err){S.msg['a|'+key]=err.message||'The server did not answer.';S.posting=null;reread()}/* a refusal: what changed meanwhile shows */
 lib().redraw()}
function planKey(){var A=window.TWA,P=A&&A.proc;return P&&Array.isArray(P.cases)?P.cases.map(function(c){
 return (c&&c.next&&Array.isArray(c.next.planned)?c.next.planned:[]).map(function(r){return rowKey(r)+':'+r.state+':'+(r.drafts||[]).length+':'+(r.basis||'')}).join(',')}).join(';'):''}
/* "What the agents say": one line per draft agent (its latest run), not its findings */
D.agentLinesHTML=function(caseId){var h='';
 Object.keys(NAMES).forEach(function(a){var rs=runsOf(caseId,a);if(!rs.length)return;var r=rs[rs.length-1],f=r.findings||[];
  var n=f.filter(function(x){return /^Draft:/.test(x.title||'')}).length,o=f.length-n;
  h+='<p class="twd-line" data-twd-line="'+esc(a)+'"><span class="tw-mark agent">~ Proposed by an agent</span> <b>'+esc(NAMES[a])+'</b>: '+
   (r.status!=='completed'?'the latest run failed; nothing is drafted':n+' draft'+(n===1?'':'s')+(o?' and '+o+' other finding'+(o===1?'':'s'):''))+
   ', recorded at '+esc(tm(r.recorded_at))+', <a href="#" data-twd-tab="not">see the Notice tab</a></p>'});
 return h};
/* ---- the notice tab: the agents' drafts, grouped; a customer's draft gets the rule's own list for that customer ---- */
var GROUPS=[['authority','To the authority'],['customers','To customers'],['consumers','To consumers'],['instructions','Instructions to customers'],['store','Reconciliation and own store'],['other','Other notes of the agents']];
function groupOf(r,f){var t=f.title||'';
 if(/^Draft: (First notice|Update) to the authority/.test(t))return 'authority';
 if(/^Draft: notice to customer /.test(t))return 'customers';
 if(/^Draft: notice to consumers/.test(t))return 'consumers';
 if(/^Draft: instructions for /.test(t)||/^No customer instructions drafted/.test(t))return 'instructions';
 if(r.agent==='recall-coordination')return 'store';
 return 'other'}
/* a draft's title, read defensively (formats of regulatory_notification._title and recall_coordination.signed_title); null parts when it does not match */
function parseTitle(t){t=String(t||'');var o={},m;
 if((m=t.match(/^Draft: notice to customer (.+?), GLN (\d{13})\b/))){o.name=m[1];o.gln=m[2]}
 else if((m=t.match(/^Draft: instructions for (.+?) \(GLN (\d{13})\)/))){o.name=m[1];o.gln=m[2]}
 if((m=t.match(/signed at (\d{4}-\d{2}-\d{2}T\d{2}:\d{2}) on the list calculated at (\d{4}-\d{2}-\d{2}T\d{2}:\d{2})(?: \(step: ([a-z]+)\))?/))){o.at=m[1];o.ver=m[2];o.step=m[3]||null}
 /* recall_coordination: "Reconciliation of scope <case> signed at <time>: <result>" (no list named) */
 else if((m=t.match(/^Reconciliation of scope [^ ]+ signed at ([0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2})(?![0-9]): (.+)$/))){o.at=m[1];o.rec=m[2]}
 return o}
function summaryOf(f,g){var t=String(f.title||''),p=parseTitle(t);
 if(g==='authority'){if(/^Draft: First notice/.test(t))return 'First notice';if(/^Draft: Update/.test(t))return 'Update after the signature'}
 if(g==='consumers'&&/^Draft: notice to consumers/.test(t))return 'Public notice to consumers';
 if((g==='customers'||g==='instructions')&&p.name)return esc(p.name)+' <small class="twd-gln">GLN '+esc(p.gln)+'</small>';
 if(p.rec)return 'Reconciliation: '+esc(p.rec);
 return esc(t.replace(/^Draft: /,''))}
function timesOf(escaped){var A=window.TWA;return A&&A.withTimes?A.withTimes(escaped):escaped}
/* one line per agent run: which signature the drafts were made from, and when the run was recorded */
function madeFrom(r,caseId){var p={};(r.findings||[]).some(function(f){var q=parseTitle(f.title);if(q.at){p=q;return true}return false});
 var h='<p class="sub twd-made" data-twd-made="'+esc(r.agent_run_id)+'">'+esc(NAMES[r.agent]||r.agent)+': ';
 if(!p.at)h+='no signed scope named in the drafts';
 else{var sg=sigsOf(caseId).filter(function(d){return d.decided_at===p.at}),d=sg.filter(function(x){return x.in_force})[0]||sg[0]||inForceOf(caseId);
  if(d&&d.decided_at===p.at)h+='made from the scope signed at '+esc(tm(d.decided_at))+' by '+esc(d.name)+', '+esc(d.role)+': '+esc(stepWord(d.step));
  else h+='made from the scope signed at '+esc(tm(p.at))+(p.ver?' on the list calculated at '+esc(tm(p.ver)):'')+(p.step?' (step: '+esc(stepWord(p.step))+')':'')}
 return h+' · recorded at '+esc(tm(r.recorded_at))+' · '+esc(r.model)+'</p>'}
var GLNNOTE={customers:'GLN: the customer’s trade location number.',instructions:'GLN: the customer’s trade location number.'};
function glnOf(f){var m=String(f.title||'').match(/GLN (\d{13})/);return m?m[1]:null}
function ruleList(n,gln){var c=n&&(n.customers||[]).find(function(x){return x.customer_gln===gln});
 if(!c)return '<p class="twd-rule"><span class="tw-mark rule">= Calculated by rule</span> This customer is not in the rule’s list at this clock.</p>';
 var h='<div class="twd-rule" data-twd-rule="'+esc(gln)+'"><p><span class="tw-mark rule">= Calculated by rule</span> The rule’s list for '+esc(c.name||gln)+' (delivery address no. '+esc(gln)+')</p>'+
  '<p>Lots: '+(c.lots||[]).map(esc).join(', ')+'</p><p>'+esc(c.pallets)+' pallets · '+esc(c.cases)+' cases · '+esc(c.packs)+' packs, in '+esc(c.deliveries)+' deliveries</p>';
 if(c.on_road&&c.on_road.trucks)h+='<p><b>On the road:</b> '+esc(c.on_road.trucks)+' trucks, '+esc(c.on_road.pallets)+' pallets, '+esc(c.on_road.packs)+' packs</p>';
 h+=(c.trucks||[]).map(function(t){return '<p class="twd-truck"><b>'+esc(t.truck_id)+'</b> · sent '+esc(tm(t.t_depart))+' · '+(t.arrived?'arrived '+esc(tm(t.t_arrive)):'on the road, planned arrival '+esc(tm(t.t_planned_arrive)))+'<br>'+
  (t.lines||[]).map(function(l){return esc(l.lot_id)+': pallets '+esc(l.pallet_first)+(l.pallets>1?' to '+esc(l.pallet_last):'')+' ('+esc(l.pallets)+'), '+esc(l.packs)+' packs'}).join('<br>')+'</p>'}).join('');
 return h+'</div>'}
function draftHTML(r,f,j,n,stale){var calls={},key=r.agent_run_id+'#'+j,g=groupOf(r,f),gln=glnOf(f);(r.tool_calls||[]).forEach(function(c){calls[c.seq]=c});
 function args(a){return Object.keys(a||{}).map(function(k){return k+'='+(typeof a[k]==='string'?a[k]:JSON.stringify(a[k]))}).join(', ')}
 var old=stale&&(g==='customers'||g==='consumers'||g==='instructions');
 return '<details class="twd-draft'+(old?' twd-off':'')+'" data-twd-draft="'+esc(key)+'" data-twd-group="'+g+'"'+(old?' data-twd-stale="1"':'')+(S.open['d|'+key]?' open':'')+' data-twd-open="d|'+esc(key)+'">'+
  '<summary title="'+esc(String(f.title||''))+'">'+summaryOf(f,g)+(old?' <span class="twd-stale">Made for an earlier signed list — superseded</span>':'')+'</summary>'+
  '<p class="sub twd-title">'+timesOf(esc(String(f.title||'').replace(/^Draft: /,'')))+'</p>'+
  '<div class="twd-text">'+String(f.text||'').split('\n').map(function(t){return '<p>'+timesOf(esc(t))+'</p>'}).join('')+'</div>'+
  (gln?ruleList(n,gln):'')+
  '<p class="sub">'+esc(NAMES[r.agent]||r.agent)+' · recorded at '+esc(tm(r.recorded_at))+' · '+esc(r.model)+'</p>'+
  '<details><summary>Records it rests on</summary>'+(f.evidence||[]).map(function(e){var c=calls[e.seq];
   return '<p class="tw-agent-evidence">'+esc(c?c.tool+'('+args(c.args)+')':'tool call '+e.seq)+': '+esc(e.record)+'</p>'}).join('')+'</details></details>'}
/* what the Incident Supervisor checked in a draft agent's latest run (twin-agents.js, TWA.checkHTML; nothing when that script is missing) */
function checkOf(r){var A=window.TWA;if(!A||typeof A.checkHTML!=='function')return '';
 try{var h=A.checkHTML(r,'reader');return h?'<div class="twd-check" data-run="'+esc(r.agent_run_id)+'">'+h+'</div>':''}catch(e){return ''}}
function staleRun(r,caseId){var s=inForceOf(caseId);return !s||String(r.recorded_at||'')<String(s.decided_at||'')}
D.noticeKey=function(){var T=tw();if(!T)return '';
 return (T.agentRuns||[]).filter(function(r){return NAMES[r.agent]}).map(function(r){return r.agent_run_id}).join(',')+'#'+
  (T.decisions||[]).filter(function(d){return d.action==='sign_scope'||d.action==='approve_action'}).map(function(d){return d.request_id+':'+d.in_force}).join(',')+'#'+
  planKey()+'#'+(S.posting||'')+'#'+Object.keys(S.msg).filter(function(k){return k.slice(0,2)==='a|'}).map(function(k){return k+':'+S.msg[k]}).join(',')}
D.noticeHTML=function(n){var T=tw();if(!T||!T.run||!T.lib)return '';
 var h='';(T.cases||[]).forEach(function(c){var id=c.case_id,latest=[],older=[];
  Object.keys(NAMES).forEach(function(a){var rs=runsOf(id,a);if(!rs.length)return;latest.push(rs[rs.length-1]);older=older.concat(rs.slice(0,-1))});
  if(!latest.length)return;
  var by={};latest.forEach(function(r){var st=staleRun(r,id);
   if(r.status!=='completed'){(by.other=by.other||[]).push('<p class="twd-failed">'+esc(NAMES[r.agent])+': the run recorded at '+esc(tm(r.recorded_at))+' failed; nothing is drafted.</p>');return}
   (r.findings||[]).forEach(function(f,j){var g=groupOf(r,f);(by[g]=by[g]||[]).push(draftHTML(r,f,j,n,st))})});
  h+='<div class="twd-case" data-twd-ncase="'+esc(id)+'">'+((T.cases||[]).length>1?'<p><b>Case '+esc(id)+'</b></p>':'')+
   latest.map(function(r){return (r.status==='completed'&&(r.findings||[]).length?madeFrom(r,id):'')+checkOf(r)}).join('')+approvalsHTML(id)+
   GROUPS.map(function(g){return by[g[0]]?'<div class="twd-group" data-twd-g="'+g[0]+'"><h4>'+g[1]+'</h4>'+(GLNNOTE[g[0]]?'<p class="sub">'+GLNNOTE[g[0]]+'</p>':'')+by[g[0]].join('')+'</div>':''}).join('');
  if(older.length)h+='<details class="twd-older" data-twd-open="older|'+esc(id)+'"'+(S.open['older|'+id]?' open':'')+'><summary>Earlier drafts ('+older.length+' runs)</summary>'+
   older.map(function(r){return (r.findings||[]).map(function(f,j){return draftHTML(r,f,j,n,true)}).join('')||'<p class="sub">'+esc(NAMES[r.agent])+', '+esc(tm(r.recorded_at))+': nothing drafted.</p>'}).join('')+'</details>';
  h+='</div>'});
 if(!h)return '';
 return '<section id="twd-drafts"><h4>Drafts written by the agents</h4><p><span class="tw-mark agent">~ Proposed by an agent</span> <b>Draft, not sent.</b> A person reads, corrects and sends.</p>'+
  '<p class="sub">The agent writes the words; the rule supplies the lists of lots, pallets and trucks.</p>'+h+'</section>'};
/* ---- the form: what a person typed survives a re-render of the panel ---- */
function caseOfEl(el){var f=el.closest('[data-twd-form]');return f?f.getAttribute('data-twd-form'):null}
function save(el){var id=caseOfEl(el);if(!id)return;var f=S.form[id]=S.form[id]||{},k=el.getAttribute('data-twd-f');
 if(k==='step'){if(el.checked)f.step=el.value}else f[k]=el.value}
document.addEventListener('input',function(e){if(e.target.closest&&e.target.closest('[data-twd-f]'))save(e.target)});
document.addEventListener('change',function(e){if(e.target.closest&&e.target.closest('[data-twd-f]'))save(e.target)});
document.addEventListener('focusin',function(e){var el=e.target;if(el.getAttribute&&el.getAttribute('data-twd-f')&&el.getAttribute('data-twd-f')!=='step')S.focus={id:caseOfEl(el),k:el.getAttribute('data-twd-f'),s:el.selectionStart}});
document.addEventListener('toggle',function(e){var d=e.target;if(d.getAttribute&&d.getAttribute('data-twd-open'))S.open[d.getAttribute('data-twd-open')]=d.open},true);
/* twin.html calls this after #simasel was rewritten */
D.mounted=function(){var act=document.activeElement;
 [].forEach.call(document.querySelectorAll('[data-twd-form]'),function(f){var v=S.form[f.getAttribute('data-twd-form')];if(!v)return;
  [].forEach.call(f.querySelectorAll('[data-twd-f]'),function(el){var k=el.getAttribute('data-twd-f');
   if(k==='step')el.checked=el.value===v.step;else if(v[k]!=null)el.value=v[k]})});
 if(S.focus&&(!act||act===document.body)){var f=document.querySelector('[data-twd-form="'+(window.CSS&&CSS.escape?CSS.escape(S.focus.id):S.focus.id)+'"]'),el=f&&f.querySelector('[data-twd-f="'+S.focus.k+'"]');
  if(el){el.focus();try{el.setSelectionRange(el.value.length,el.value.length)}catch(e){}}}};
async function sign(form){var id=form.getAttribute('data-twd-form'),T=tw();
 if(!canAct()||S.posting||T.busy||T.deciding)return;
 var c=(T.cases||[]).find(function(x){return x.case_id===id});if(!c)return;
 var st=form.querySelector('[data-twd-f="step"]:checked'),name=form.querySelector('[data-twd-f="name"]').value,role=form.querySelector('[data-twd-f="role"]').value;
 if(!st)return;
 var args={run:T.run,as_of:T.as_of,action:'sign_scope',target:id,step:st.value,scope_version:c.snapshot_at,name:name,role:role};
 S.posting=id;delete S.msg[id];lib().redraw();
 try{/* the same click retried gives the same request_id; a new signature after the ones already read gets a new one */
  var digest=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(JSON.stringify(args)+'#'+sigsOf(id).length));
  var body=Object.assign({request_id:'person-'+Array.from(new Uint8Array(digest)).map(function(x){return x.toString(16).padStart(2,'0')}).join('').slice(0,40)},args);
  var r=await fetch('/api/actions',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}),b=null;
  try{b=await r.json()}catch(e){}
  if(!r.ok)throw new Error((b&&(b.error||b.message))||('The server answered '+r.status+'.'));
  /* a signature only records; the drafts after it start from "Start the drafts" in part 5 (planStateHTML), a separate call */
  delete S.form[id];S.open['change|'+id]=false;S.focus=null;S.posting=null;reread()
 }catch(err){S.msg[id]=err.message||'The server did not answer.';S.posting=null}
 lib().redraw()}
function reread(){if(tw().busy){setTimeout(reread,300);return}lib().reread()}
document.addEventListener('submit',function(e){var a=e.target.closest&&e.target.closest('[data-twd-aform]');if(a){e.preventDefault();
  [].forEach.call(a.querySelectorAll('[data-twd-a]'),saveA);approve(a.getAttribute('data-twd-aform'));return}
 var f=e.target.closest&&e.target.closest('[data-twd-form]');if(!f)return;e.preventDefault();sign(f)});
/* what a person typed in an approval form survives a re-render of the notice */
function saveA(el){var f=el.closest('[data-twd-aform]');if(!f)return;var k=f.getAttribute('data-twd-aform'),v=S.aform[k]=S.aform[k]||{};v[el.getAttribute('data-twd-a')]=el.value}
document.addEventListener('input',function(e){if(e.target.closest&&e.target.closest('[data-twd-a]'))saveA(e.target)});
document.addEventListener('change',function(e){if(e.target.closest&&e.target.closest('[data-twd-a]'))saveA(e.target)});
document.addEventListener('click',function(e){
 var b=e.target.closest('[data-twd-agent]');if(b){if(!b.disabled&&window.TWA&&canAct())TWA.start(b.getAttribute('data-twd-agent'),b.getAttribute('data-twd-case'));return}
 var a=e.target.closest('[data-twd-tab]');if(a){e.preventDefault();var t=document.querySelector('#simdrawer .simtabs [data-tab="'+a.getAttribute('data-twd-tab')+'"]');if(t)t.click();return}
 var fd=e.target.closest('[data-twd-found]');if(fd){e.preventDefault();if(tw().ly&&tw().ly.open)tw().ly.open('found');return}
 var g=e.target.closest('[data-twd-goto]');if(g){e.preventDefault();var sec=g.closest('.twin-case'),ag=sec&&sec.querySelector('.tw-agents');if(ag&&ag.scrollIntoView)ag.scrollIntoView({block:'start'})}});
(function(){var css=document.createElement('style');css.id='twd-css';css.textContent=
 '.twd{margin-top:10px;padding-top:8px;border-top:1px solid #A3520A;overflow-wrap:anywhere}.twd p{margin:4px 0}'+
 '.twd-path{margin:4px 0 8px;padding-left:22px}.twd-path li{margin:2px 0}.twd-path li.twd-done{color:#53617A}.twd-path li.twd-now{font-weight:700}'+
 '.twd-here{display:inline-block;margin-left:4px;padding:0 5px;border:2px solid #111;border-radius:8px;font-size:11px;font-weight:700}'+
 '.twd-part{margin:8px 0;padding-top:6px;border-top:1px dotted #C8C8C8}.twd-sig{margin:6px 0;padding:6px 8px;background:#fff;border:1px solid #C8C8C8;border-radius:6px}'+
 '.twd-off{opacity:.6;background:#F2F2F2}.twd-why{color:#53617A;font-size:12px}.twd-form fieldset{border:1px solid #C8C8C8;border-radius:6px;margin:6px 0;padding:4px 8px;min-width:0}'+
 '.twd-step{display:block;margin:4px 0}.twd-in{display:block;margin:6px 0}.twd-in input{display:block;width:100%;box-sizing:border-box;font:inherit}'+
 '.twd-back{background:#FFF4E4;padding:4px 6px}.twd-line{margin:6px 0;overflow-wrap:anywhere}'+
 '#twd-drafts{margin-top:12px;padding-top:8px;border-top:2px dotted #111;overflow-wrap:anywhere}.twd-draft{margin:6px 0;padding:4px 6px;border-left:3px dotted #111}'+
 '.twd-draft>summary{cursor:pointer}.twd-stale{display:block;font-size:11px;color:#53617A}.twd-text p{margin:3px 0}.twd-gln{color:#6B6B6B;font-weight:400;font-size:11px;white-space:nowrap}.twd-title{margin:2px 0 4px}.twd-made{margin:3px 0}'+
 '.twd-rule{margin:6px 0;padding:6px;border:2px solid #111;border-radius:6px;font-size:12px;line-height:17px}.twd-rule p{margin:2px 0}'+
 '.twd-plan{margin:4px 0;padding-left:18px}.twd-plan li{margin:4px 0}.twd-stands{margin:6px 0}'+
 '.twd-approvals{margin:8px 0;padding:6px 8px;border:1px solid #C8C8C8;border-radius:6px}.twd-kind{margin:8px 0;padding-top:6px;border-top:1px dotted #C8C8C8}'+
 '.twd-recipients{margin:2px 0 4px;padding-left:18px}.twd-recipients li{margin:4px 0}.twd-atext{margin:2px 0;padding:4px 6px;border-left:3px dotted #111;background:#fff}.twd-atext p{margin:3px 0}.twd-aform select{display:block;font:inherit}';
 document.head.appendChild(css)})();
})();
