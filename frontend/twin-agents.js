/* twin-agents.js: the agents a person starts live from the case panel of twin.html, and the run's clock while one reads.
   Loaded before the page's own script; it uses the page's helpers through window.TWIN.lib (set by twin.html):
   esc, twISO, twMinute, twTime, twGo, setPlay, redraw, reread.
   Also the drawer's tab "Ask" (the chat agent; hooks in twin.html: #simpK, openTab('ask'), TWA.askRender, TWA.applied).
   Server contract: POST /api/agent-jobs {run, as_of, agent, case_id} (+ question for agent "chat") -> 202 {job}; 409, 503, 403, 400, 404 {error}.
   GET /api/agent-jobs?run=R -> {job: null | {run, agent, case_id, state, ok, reason, started_wall, ended_wall, seconds}, busy}.
   While a job runs on a run, POST /api/advance for that run answers 409: the page holds its clock at the run's cursor.
   A job is started by a click only, never from page load or from the address.
   Task 4B (issue #62): the job "mail-check" has no case (body exactly {run, as_of, agent}; its job has case_id null and
   emails [{message_id, state, seconds}]); it is the run's latest job after a reload too. Its place is the head of
   "Laboratory e-mails" (A.mailHTML; the layout's place "mail"); its stop is POST /api/agent-jobs/stop {run}.
   A.confirmStart: after a person's confirm_match, the decision start-investigation, then the job incident-run: three calls,
   one after the other, stopping at the first that fails. */
(function(){
'use strict';
var A=window.TWA={};
/* The agents a person may start on a case (name: short, the run cards below say "... agent"). "when" decides whether the line shows for a case (c: the case, runs: the
   recorded agent runs on it). Regulatory Notification and Recall Coordination come later, each with its own condition. */
A.AGENTS=[
 {id:'lot-scoping',name:'Lot Scoping',when:function(){return true}},
 {id:'root-cause',name:'Root-Cause',when:function(){return true}},
 /* the two draft agents: started from "Your decisions" (twin-decisions.js), never as a line here; their names serve the reading line */
 {id:'regulatory-notification',name:'Regulatory Notification',when:function(){return false}},
 {id:'recall-coordination',name:'Recall Coordination',when:function(){return false}}
];
var S=A.state={job:null,posting:null,msg:{},base:0,polled:0,timer:null,lock:false,ask:null,started:false,
 mailEnd:null,mailStop:null,stopping:false,mailSeen:0};
var MAIL='mail-check',CHAIN='incident-run';
/* the name of a job's agent in the running lines: the agents above, then the two jobs that are not one agent */
var JOBNAME={'mail-check':'Check of the laboratory mail','incident-run':'Incident Supervisor'};
A.jobName=function(agent){var a=A.AGENTS.find(function(x){return x.id===agent});return a?a.name:JOBNAME[agent]||agent};
var CLOCK_NOTE='An agent is reading the records at this clock; the clock waits.';
function tw(){return window.TWIN}
function lib(){return window.TWIN.lib}
function $(id){return document.getElementById(id)}
function key(agent,caseId){return agent+'|'+caseId}
function unwrap(b){return b&&b.data&&typeof b.data==='object'&&!Array.isArray(b.data)&&('job' in b.data)?b.data:b}
async function readJSON(r){try{return await r.json()}catch(e){return null}}
function said(r,b){return (b&&(b.error||b.message))||('The server answered '+r.status+'.')}
A.running=function(){return !!(S.job&&S.job.state==='running')};
function secs(){if(!A.running())return 0;return Math.max(0,Math.floor((S.base||0)+(Date.now()-S.polled)/1000))}

/* the lines of the block "What the agents say" for one case: one per startable agent */
A.linesHTML=function(caseId,runs){
 var T=tw();if(!T||!T.run||!T.lib)return '';
 var esc=lib().esc,c=(T.cases||[]).find(function(x){return x.case_id===caseId})||{case_id:caseId},h='';
 A.AGENTS.forEach(function(a){if(!a.when(c,runs||[]))return;
  var k=key(a.id,caseId),mine=A.running()&&S.job.agent===a.id&&S.job.case_id===caseId;
  if(mine){h+='<p class="twa-line" data-twa-line="'+esc(k)+'" data-twa-state="running" role="status"><span class="tw-mark agent">~ Proposed by an agent</span> <b>'+esc(a.name)+
   '</b>: The agent is reading the records… (<span data-twa-secs></span> s)</p>';return}
  var had=(runs||[]).some(function(r){return r.agent===a.id}),off=A.running()||!!S.posting;
  h+='<p class="twa-line" data-twa-line="'+esc(k)+'" data-twa-state="idle"><b>'+esc(a.name)+'</b> <button class="btn" data-twa-run="'+esc(a.id)+'" data-twa-case="'+esc(caseId)+'"'+
   (off?' disabled':'')+'>'+(S.posting===k?'Starting…':had?'Run again live':'Run live')+'</button>'+
   (S.msg[k]?' <span class="twa-msg" role="alert">'+esc(S.msg[k])+'</span>':'')+'</p>'});
 return h?'<div class="twa-lines">'+h+'</div>':''};

function fillSecs(){var n=String(secs());[].forEach.call(document.querySelectorAll('[data-twa-secs]'),function(e){if(e.textContent!==n)e.textContent=n})}
setInterval(fillSecs,250);
function redraw(){var T=tw();if(T&&T.lib)lib().redraw();A.askRender();setTimeout(fillSecs,0)}

/* the clock: Play, speed and the jumps forward wait while an agent reads; looking back stays possible */
function ly(){var T=window.TWIN;return !!(T&&T.ly&&T.ly.on)}
/* under the layout the note and the banner live in #ly-clocknote (always visible by the clock); until it exists, today's place; checked at each call */
function lyBox(){return ly()?$('ly-clocknote'):null}
function note(){var n=$('twa-clock'),m=lyBox();if(n&&m&&n.parentNode!==m)m.appendChild(n);if(n)return n;var t=$('twin-tools');if(!t&&!m)return null;
 n=document.createElement('span');n.id='twa-clock';n.setAttribute('role','status');n.hidden=true;(m||t).appendChild(n);return n}
function lockClock(on){
 var sel=['#simplay','#simspd button','#simjmp [data-j="h1"]','#simjmp [data-j="h72"]'];
 sel.forEach(function(s){[].forEach.call(document.querySelectorAll(s),function(b){b.disabled=on;if(on)b.title=CLOCK_NOTE;else if(b.title===CLOCK_NOTE)b.removeAttribute('title')})});
 var n=note();if(n){n.textContent=on?CLOCK_NOTE:'';n.hidden=!on}
 if(on&&!S.lock&&tw().lib)lib().setPlay(false);
 S.lock=on;goSync()}
/* the layout's Jump (#twin-go) while an agent reads: a date typed at or before the run's clock (other than the one shown) looks back;
   any other date would move the run (a write): the button is off with the reason, and Enter (which clicks it) does nothing */
function goSync(){var g=$('twin-go');if(!g||!ly())return;var off=false;
 if(A.running()){var j=$('twin-jump'),T=tw(),at=j&&j.value&&T.lib?lib().twISO(lib().twMinute(j.value)):null;off=!(at&&at!==T.as_of&&T.cursor&&at<=T.cursor)}
 if(g.disabled!==off)g.disabled=off;if(off)g.title=CLOCK_NOTE;else if(g.title===CLOCK_NOTE)g.removeAttribute('title')}
document.addEventListener('input',function(e){if(e.target&&e.target.id==='twin-jump')goSync()},true);
document.addEventListener('change',function(e){if(e.target&&e.target.id==='twin-jump')goSync()},true);
/* twin.html's setT asks this first: true holds the clock (a time later than the run's cursor while an agent reads) */
A.holdClock=function(v){if(!A.running())return false;var T=tw(),at=lib().twISO(Math.floor(v));
 if(T.cursor&&at<=T.cursor)return false;var n=note();if(n){n.textContent=CLOCK_NOTE;n.hidden=false}lib().setPlay(false);return true};

function setJob(j){S.job=j||null;S.base=j&&typeof j.seconds==='number'?j.seconds:(j&&j.started_wall?(Date.now()-Date.parse(j.started_wall))/1000:0);
 if(!isFinite(S.base))S.base=0;S.polled=Date.now();lockClock(A.running());redraw()}
function poll(){clearTimeout(S.timer);S.timer=setTimeout(check,2000)}
async function ask(){var r=await fetch('/api/agent-jobs?run='+encodeURIComponent(tw().run)),b=await readJSON(r);
 if(!r.ok)throw new Error(said(r,b));return unwrap(b)||{}}
async function check(){
 var b;try{b=await ask()}catch(e){poll();return}/* no answer this time: ask again in 2 s */
 var j=b.job;
 if(j&&j.state==='running'){var more=j.agent===MAIL&&mailDone(j)>S.mailSeen;if(more)S.mailSeen=mailDone(j);setJob(j);poll();
  if(more)reread();/* an e-mail of the check has ended: its proposal shows without waiting for the others */
  return}
 var was=S.job;S.stopping=false;
 if(j&&j.state==='ended'&&was&&j.agent===MAIL)S.mailEnd=j;/* its reason and its e-mails stay in the head of "Laboratory e-mails" */
 else if(j&&j.state==='ended'&&was){var k=key(j.agent,j.case_id);if(!j.ok)S.msg[k]=j.reason||'The agent did not finish.';
  if(j.agent==='chat'){S.scrollAsk=true;if(!j.ok&&S.pendingQ&&!S.draft)S.draft=S.pendingQ}}
 S.pendingQ=null;setJob(null);
 if(was)reread()}/* ok or not: a failed run may be recorded (status failed) and must show at once */
/* the page's own read path, once it is free */
function reread(){if(tw().busy){setTimeout(reread,300);return}lib().reread()}

/* question: the chat agent only (1 to 1000 characters); it is sent once, by a click or Ctrl+Enter */
A.start=async function(agent,caseId,question){
 var T=tw();if(!T.run||A.running()||S.posting||!T.as_of)return false;
 var k=key(agent,caseId),body=agent===MAIL?{run:T.run,as_of:T.as_of,agent:agent}:{run:T.run,as_of:T.as_of,agent:agent,case_id:caseId};/* the mail check: no case */
 if(agent==='chat')body.question=question;
 if(agent===MAIL){S.mailEnd=null;S.mailStop=null;S.mailSeen=0}
 S.posting=k;delete S.msg[k];redraw();
 try{var r=await fetch('/api/agent-jobs',{method:'POST',headers:{'Content-Type':'application/json'},
   body:JSON.stringify(body)}),b=unwrap(await readJSON(r));
  if(r.status===202&&b&&b.job){S.posting=null;if(agent==='chat')S.pendingQ=question;setJob(Object.assign({state:'running',seconds:0},b.job));poll();return true}
  S.msg[k]=said(r,b)
 }catch(e){S.msg[k]='The server did not answer.'}
 S.posting=null;redraw();return false};
document.addEventListener('click',function(e){var b=e.target.closest('[data-twa-run]');if(b&&!b.disabled)A.start(b.getAttribute('data-twa-run'),b.getAttribute('data-twa-case'))});

/* a job already running on this run when the page opens (a reload): show it and follow it */
A.resume=async function(){if(!tw().run)return;try{var b=await ask();if(b.job&&b.job.state==='running'){if(b.job.agent===MAIL)S.mailSeen=mailDone(b.job);setJob(b.job);poll()}}catch(e){}};

/* ---- "Check the laboratory mail" (task 4B, issue #62): the head of the block "Laboratory e-mails" ----
   The button shows when at least one e-mail is waiting for a match; the server picks them (five at most) and reads them one by
   one. While it runs: one line per e-mail in plain words, the seconds, Stop. When it ends: the job's reason, verbatim, and the
   inbox read again (also after each e-mail that ends, so a proposal shows at once). A refusal shows the server's sentence. */
var MAILWORD={next:'waits its turn',running:'being read now',proposed:'a match is proposed',no_match:'no waiting sample fits',
 skipped:'not read: it no longer waited for a match',decided:'a person decided it meanwhile',stopped:'stopped while it was read',
 too_long:'took too long and was stopped',failed:'the reading failed',no_record:'the reading ended without a record',not_started:'not read'};
function mailRows(j){return j&&Array.isArray(j.emails)?j.emails.filter(function(x){return x&&typeof x==='object'}):[]}
function mailDone(j){return mailRows(j).filter(function(x){return x.state!=='next'&&x.state!=='running'}).length}
function inbox(){var L=lib();return L&&typeof L.inbox==='function'?L.inbox()||[]:[]}
function mailListHTML(j){var esc=lib().esc,rows=mailRows(j);if(!rows.length)return '';
 return '<ul class="twa-mail-list">'+rows.map(function(x){var w=MAILWORD[x.state]||String(x.state||'');
  return '<li data-twa-mail="'+esc(x.message_id)+'" data-twa-mail-state="'+esc(x.state)+'"><b>'+esc(x.message_id)+'</b>: '+esc(w)+
   (typeof x.seconds==='number'?' ('+esc(Math.round(x.seconds))+' s)':'')+'</li>'}).join('')+'</ul>'}
A.mailHTML=function(ctx){var T=tw();if(!T||!T.run||!T.lib)return '';var esc=lib().esc,where=ctx&&ctx.where||'sheet';
 var j=S.job,run=A.running()&&j.agent===MAIL,end=!run&&S.mailEnd&&S.mailEnd.run===T.run?S.mailEnd:null;
 var waiting=inbox().filter(function(m){return m&&m.state==='waiting'}).length,k=key(MAIL,null);
 if(where==='strip')return run?'<span class="ly-line ly-mut"><span class="ly-t">The laboratory mail is being checked.</span></span>':'';/* inside the tile, a button: text only */
 var h='';
 if(run)h+='<p class="twa-line" id="twa-mail-run" data-twa-state="running" role="status"><span class="tw-mark agent">~ Proposed by an agent</span> <b>'+
  esc(A.jobName(MAIL))+'</b>: the e-mails are read one by one… (<span data-twa-secs></span> s) <button class="btn" id="twa-mail-stop" type="button"'+
  (S.stopping?' disabled>Stopping…':'>Stop')+'</button></p>'+mailListHTML(j);
 else if(end)h+='<p class="twa-mail-reason" id="twa-mail-reason" role="status" data-twa-ok="'+(end.ok?'true':'false')+'">'+esc(end.reason||'')+'</p>'+mailListHTML(end);
 if(S.mailStop)h+='<p class="twa-mail-stopmsg" role="status">'+esc(S.mailStop)+'</p>';
 if(!run&&(waiting||S.posting===k)){var off=A.running()||!!S.posting;
  h+='<p class="twa-line"><button class="btn" id="twa-mail-check" type="button"'+(off?' disabled title="'+esc(CLOCK_NOTE)+'"':'')+'>'+
   (S.posting===k?'Starting…':'Check the laboratory mail')+'</button></p>'}
 if(S.msg[k])h+='<p class="twa-msg" role="alert" id="twa-mail-msg">'+esc(S.msg[k])+'</p>';
 return h?'<div class="twa-mail" data-twa-mail-job="'+(run?'running':end?'ended':'none')+'">'+h+'</div>':''};
A.mailStop=async function(){var T=tw();if(!T.run||!A.running()||S.job.agent!==MAIL||S.stopping)return;
 S.stopping=true;S.mailStop=null;redraw();
 try{var r=await fetch('/api/agent-jobs/stop',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({run:T.run})}),
   b=unwrap(await readJSON(r));
  S.mailStop=r.ok&&b&&b.reason?b.reason:said(r,b);if(!r.ok)S.stopping=false
 }catch(e){S.mailStop='The server did not answer.';S.stopping=false}
 redraw();clearTimeout(S.timer);check()};
document.addEventListener('click',function(e){var b=e.target.closest&&e.target.closest('#twa-mail-check,#twa-mail-stop');if(!b||b.disabled)return;
 if(b.id==='twa-mail-stop')A.mailStop();else A.start(MAIL,null)});
(window.TWIN_SLOTS=window.TWIN_SLOTS||[]).push(['mail',function(ctx){return A.mailHTML(ctx)}]);/* registered before window.TWIN exists */

/* ---- "Confirm the match and start the investigation" (task 4B): after the person's confirm_match has been recorded (twin.html,
   g1Submit), two calls more, each only if the one before succeeded: the decision start-investigation on the case the confirmation
   opened (as the page's own Confirm of that proposal records it), then the job incident-run (as A.start starts any job).
   o: {answer: the confirm_match answer, sample, name, role}. Returns {ok, text}: text says which steps were done and which was not. */
function caseOf(list,sample){return (Array.isArray(list)?list:[]).find(function(c){return c&&(c.case_id==='CASE/'+sample||c.sample_id===sample)})||null}
A.confirmStart=async function(o){var T=tw(),d=o&&o.answer&&o.answer.data&&typeof o.answer.data==='object'?o.answer.data:{};
 var c=caseOf(d.cases,o.sample)||caseOf(T.cases,o.sample);
 if(!c||!c.case_id)return {ok:false,text:'The match is confirmed. No case was opened for sample '+o.sample+', so the investigation was not started.'};
 var cid=c.case_id,args={run:T.run,as_of:T.as_of,action:'start-investigation',target:cid,name:o.name,role:o.role},said1=null;
 try{var digest=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(JSON.stringify(args)));
  args.request_id='person-'+Array.from(new Uint8Array(digest)).map(function(x){return x.toString(16).padStart(2,'0')}).join('').slice(0,40);
  var r=await fetch('/api/actions',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(args)}),b=await readJSON(r);
  if(!r.ok)said1=said(r,b)}catch(e){said1='The server did not answer.'}
 if(said1)return {ok:false,caseId:cid,text:'The match is confirmed and case '+cid+' is open. The start of the investigation was not recorded: '+said1+
  ' You can confirm it from the proposal "Start the investigation".'};
 var ok=await A.start(CHAIN,cid);
 if(!ok)return {ok:false,caseId:cid,text:'The match is confirmed and the start of the investigation of case '+cid+' is recorded. The investigation did not start: '+
  (S.msg[key(CHAIN,cid)]||'An agent was already running.')};
 return {ok:true,caseId:cid,text:'The match is confirmed, the start of the investigation of case '+cid+' is recorded, and the investigation has started.'}};

/* the run's cursor without writing: every run answer states it; a ledger read at the history's first minute is
   always at or before it (so never refused) and cheap */
async function cursorOf(){var T=tw();
 try{var r=await fetch('/api/cases?'+new URLSearchParams({run:T.run,as_of:lib().twISO(0)})),b=await readJSON(r);
  return r.ok&&b&&b.cursor?b.cursor:null}catch(e){return null}}
/* opening a run: never advance from the address. A later time than the run's clock is read at the clock, and Jump moves it. */
A.load=async function(c0,asked){
 var T=tw(),L=lib(),at=L.twISO(c0),cur=await cursorOf();
 if(cur){T.cursor=cur;var cm=L.twMinute(cur);
  if(c0>cm){if(asked)S.ask=at;L.twGo(cm)}else L.twGo(c0)}
 else L.twGo(c0);
 if(S.ask)askNote();
 A.resume()};
function askNote(){var t=$('twin-tools'),m=lyBox();if(!t&&!m)return;var n=$('twa-ask');
 if(n&&m&&n.parentNode!==m)m.appendChild(n);
 if(!n){n=document.createElement('p');n.id='twa-ask';n.setAttribute('role','status');if(m)m.appendChild(n);else t.after(n)}
 n.textContent='This link asks for '+lib().twTime(S.ask)+'; the run\'s clock is at '+lib().twTime(tw().cursor)+'. Press Jump to move the run there.';
 /* once the first read has set the field to the run's clock, put the asked time in it for Jump */
 (function fill(){if(!S.ask)return;if(!tw().ready||tw().busy){setTimeout(fill,200);return}var j=$('twin-jump');if(j)j.value=S.ask})();
 var go=$('twin-go');if(go)go.addEventListener('click',function(){S.ask=null;var x=$('twa-ask');if(x)x.remove()},{once:true})}

/* ---- what the Incident Supervisor checked (task 1A, issue #103): the check line under each agent run ----
   Built from the run's record only: findings (the statements kept) and refused (what the Supervisor and the harness took
   out, agents/twin_agents/supervisor.py and harness.py). Fixed sentences of docs/plan-incident-supervisor.md ("The check line
   under each agent run"); {reason} and {fault} are the record's words, escaped. Where an entry's kind has no sentence (a reading
   refused past the agent's budget, the runtime summarising the conversation, "N more refusals not kept") nothing is drawn for it.
   A.checkParts(r): null when the record holds no check (a failed run, no findings or no refused list), else
   {kept, edited, refused, lines:[{kind, text, finding}]}. A.checkHTML(r, where): where "line": the head only; "reader": head,
   note and list. '' when there is nothing to draw or anything throws. Registered for the page's place "check" (TWIN.slot). */
var SV_TOOL_REFUSAL="Only the twin's reading tools are allowed.";
var SV_CHECKED='Checked and not checked';
var SV_KINDS=['refused','line','lot','reference','tool','large','again','part','other','second'];
/* wave 6 (issue #15): the agent's one second chance (supervisor.apply_second). Fixed sentences; N is the statement's number in
   the agent's first answer; {reason} is the record's words, escaped */
function svSecond(x){var n=Number.isInteger(x.statement)?x.statement:null,st='statement '+n,r=x.second_chance;
 if(r==='asked'){var k=Array.isArray(x.statements)?x.statements.length:0;
  return 'Told the agent once why '+k+(k===1?' statement was':' statements were')+' refused for a quoted time, date or number, and let it correct '+(k===1?'it':'them')+'.'}
 if(r==='not asked')return 'Did not give the agent its second chance: '+(x.why==='room'?'the conversation had no room left':'too little time was left in the run')+'.';
 if(r==='ignored')return 'Ignored what the agent sent beyond the statements it was told about.';
 if(n==null)return null;
 if(r==='corrected')return 'The agent corrected '+st+'; the same checks kept it.';
 if(r==='refused again')return 'The agent corrected '+st+'; the same checks refused it again: '+svWords(x.reason)+'.';
 if(r==='withdrawn')return 'The agent withdrew '+st+'; it stays refused.';
 if(r==='not answered')return 'No correction of '+st+' came back; it stays refused.';
 if(r==='unreadable')return 'The correction of '+st+' could not be read; it stays refused.';
 return null}
function svWords(s){return String(s==null?'':s).replace(/\s+/g,' ').trim().replace(/\.+$/,'')}/* the sentence adds its own full stop */
function svGroup(label){return /^(not )?checked: /i.test(label)?SV_CHECKED:label}/* a line of "Checked and not checked" belongs to that statement */
A.checkParts=function(r){
 if(!r||r.status!=='completed'||!Array.isArray(r.findings)||!Array.isArray(r.refused))return null;
 var items=r.refused.filter(function(x){return x&&typeof x==='object'});
 function isMissing(x){return /^missing/.test(String(x.action||''))}
 /* wave 5 (task 5D): a record's refusal carries its kind (agents/twin_agents/supervisor.py REFUSAL_KINDS); an older record
    without it is read by the same rules as before */
 function kindOf(x){if(typeof x.kind==='string'&&SV_KINDS.indexOf(x.kind)>=0)return x.kind;var label=typeof x.finding==='string'?x.finding:null;
  if(x.second_chance!=null)return 'second';if(x.answer_fault!=null)return 'again';if(label!=null&&isMissing(x))return 'part';
  if(label==null){if(x.permission!=null||(x.tool!=null&&x.reason===SV_TOOL_REFUSAL))return 'tool';if(x.tool!=null&&x.seq!=null&&!('args' in x))return 'large';return 'other'}
  if('lot' in x)return 'lot';if(x.evidence||'candidate' in x)return 'reference';
  return /^(not )?checked: /i.test(label)&&/^line dropped/.test(String(x.reason||''))?'line':'refused'}
 function isPart(x){var k=kindOf(x);return (k==='refused'||k==='line')&&typeof x.finding==='string'}
 var drop={},lineDrop={};/* labels of statements refused whole, and of lines of "Checked and not checked" left out */
 items.forEach(function(x){if(!isPart(x))return;if(kindOf(x)==='line')lineDrop[x.finding]=1;else drop[x.finding]=1});
 function reasonsOf(label){var first=[],rest=[];
  items.forEach(function(x){if(x.finding!==label||isMissing(x))return;var w=svWords(x.reason);if(!w)return;
   var to=isPart(x)?first:rest;if(first.indexOf(w)<0&&rest.indexOf(w)<0)to.push(w)});
  return first.concat(rest).join('; ')}
 var lines=[],done={},edited={},second=null;
 var keptChecked=r.findings.some(function(f){return f&&f.title===SV_CHECKED});
 function edit(label){var g=svGroup(label);if(drop[g])return;if(g===SV_CHECKED&&!keptChecked)return;edited[g]=1}
 items.forEach(function(x){var label=typeof x.finding==='string'?x.finding:null,k=kindOf(x);
  if(k==='again'){lines.push({kind:'again',text:'Asked the agent once to send its answer again: '+svWords(x.answer_fault)+'.'});return}
  if(k==='second'){var t=svSecond(x);if(t)lines.push({kind:'second',finding:typeof x.statement_title==='string'?x.statement_title:null,text:t});
   if(x.second_chance==='asked'){second=second||{asked:0,corrected:0};second.asked=Array.isArray(x.statements)?x.statements.length:0}
   else if(x.second_chance==='corrected'){second=second||{asked:0,corrected:0};second.corrected++}
   return}
  if(k==='part'){lines.push({kind:'part',finding:label,text:'Noted a part the agent left out: '+svWords(x.reason)+'.'});return}
  if(k==='tool'){lines.push({kind:'tool',text:'Refused a tool the agent asked for: it is not one of the twin\'s reading tools.'});return}
  if(k==='large'){lines.push({kind:'large',text:'Did not give the agent a reading too large to keep; nothing can be quoted from it.'});return}
  if(k==='other'||label==null)return;/* no sentence for this kind in the plan */
  if(drop[label]||lineDrop[label]){if(done[label])return;done[label]=1;
   if(drop[label])lines.push({kind:'refused',finding:label,text:'Refused a statement: '+reasonsOf(label)+'.'});
   else{lines.push({kind:'line',finding:label,text:'Left out a line of \'Checked and not checked\': '+reasonsOf(label)+'.'});edit(label)}
   return}
  if(k==='lot'){lines.push({kind:'lot',finding:label,text:'Took a lot out of a statement it kept: the lot is in no reading the statement cites.'});edit(label);return}
  if(k==='reference'){lines.push({kind:'reference',finding:label,text:'Took a record reference out of a statement it kept: '+svWords(x.reason)+'.'});edit(label);return}});
 return {kept:r.findings.length,edited:Object.keys(edited).length,refused:Object.keys(drop).length,lines:lines,second:second}};
A.checkHTML=function(r,where){
 try{var T=tw();if(!T||!T.lib)return '';var p=A.checkParts(r);if(!p)return '';var esc=lib().esc;
  var h='<div class="sv-check-head"><span class="tw-mark rule">=</span> Checked by the Incident Supervisor (code, not a model): '+
   p.kept+' statements kept, '+p.edited+' of them edited; '+(p.refused?p.refused+' refused':'nothing refused')+'.'+
   (p.second&&p.second.asked?' After one second chance, '+p.second.corrected+' of '+p.second.asked+' corrected and kept.':'')+'</div>';
  if(where==='line')return h;
  return h+'<div class="sv-check-note">Kept means the records it cites hold what it quotes. It does not mean the statement is true: read it before relying on it.</div>'+
   '<ul class="sv-check-list">'+p.lines.map(function(l){return '<li data-sv-kind="'+l.kind+'"'+(l.finding?' title="'+esc(l.finding)+'"':'')+'>'+esc(l.text)+'</li>'}).join('')+'</ul>'
 }catch(e){return ''}};
/* the page's place "check" (under each agent's one line, and at the top of its reader): registered before window.TWIN exists */
(window.TWIN_SLOTS=window.TWIN_SLOTS||[]).push(['check',function(ctx){return ctx&&ctx.run?A.checkHTML(ctx.run,ctx.where):''}]);

/* ---- the dairy's controlled documents (task 2I, issue #106): the head and the foot of "Waits for you", and the reader ----
   Reads, never at page load and only under the layout: GET /api/procedure-docs (the list), when the place is first built on a
   run and again when the case shown changes; GET /api/procedure?run&as_of when a case is open (the case's pin names the procedure
   and the version it follows); GET /api/procedure-doc?doc=N when a document is opened (kept while its hash is the list's).
   A list that is not good hides both places, silently. The places' functions answer at once from what is kept and call
   TWIN.lib.redraw() when an answer arrives. Everything from a document is escaped before it becomes HTML (the reader trusts it).
   A.openDoc(number, section) opens a document in the reader and, with a section ("4", "4.3"), scrolls to it and marks it. */
var DOCRE=/^[A-Z]{2}-\d{2}$/,SECRE=/^\d{1,3}(\.\d{1,3})?$/;
var D=A.docs={key:null,seq:0,list:null,listAsked:null,proc:null,text:{},want:0};
async function getData(url){try{var r=await fetch(url,{headers:{Accept:'application/json'}}),b=await readJSON(r);
 return r.ok&&b&&b.data!=null&&typeof b.data==='object'?b.data:null}catch(e){return null}}
/* a good list: an array of rows, each with a well-formed number, a title and a whole version; anything else is no list */
function goodList(d){if(!Array.isArray(d)||!d.length)return null;
 return d.every(function(x){return x&&typeof x==='object'&&DOCRE.test(String(x.number||''))&&typeof x.title==='string'&&typeof x.version==='number'})?d:null}
function listRow(n){return (D.list||[]).find(function(x){return x.number===n})||null}
function askList(){if(!D.listAsked)D.listAsked=getData('/api/procedure-docs').then(function(d){D.list=goodList(d);return D.list});return D.listAsked}
/* the case shown changed (or the first build): ask the list again; the case's procedure is procSync's */
function docsSync(ctx){var T=tw();if(!T||!T.run||!ly())return;procSync();var cid=ctx&&ctx.caseId||'',k=T.run+'|'+cid;if(D.key===k)return;
 D.key=k;var n=++D.seq;D.listAsked=null;
 askList().then(function(){if(n===D.seq)lib().redraw()})}
/* ---- the read procedure (task 2O, issue #108): one read for the head, the steps and the tile's line ----
   GET /api/procedure?run&as_of, asked again when what the steps rest on may have changed: the run, the clock shown, the cases,
   the decisions, the agent runs, an agent job. Until the new answer arrives the last answer of the same run is kept (no flicker);
   an answer that is not good (404, 500, no answer) is no answer: the places then fall back (see A.stepsHTML). */
var P=A.proc={key:null,seq:0,run:null,cases:null};
function procStamp(T){var j=S.job;
 return [T.run,T.as_of,(T.cases||[]).map(function(c){return c.case_id+'@'+c.snapshot_at}).join(','),
  (T.decisions||[]).map(function(d){return d.request_id+':'+d.in_force}).join(','),
  (T.agentRuns||[]).map(function(r){return r.agent_run_id+':'+r.status}).join(','),j?j.agent+'|'+j.case_id+'|'+j.state:''].join('#')}
function procSync(){var T=tw();if(!T||!T.run||!T.as_of||!ly())return;if(P.run!==T.run){P.run=T.run;P.cases=null;P.key=null}
 if(!(T.cases||[]).length)return;var k=procStamp(T);if(P.key===k)return;P.key=k;var n=++P.seq;
 getData('/api/procedure?'+new URLSearchParams({run:T.run,as_of:T.as_of})).then(function(d){if(n!==P.seq)return;
  P.cases=d&&Array.isArray(d.cases)?d.cases:null;lib().redraw()})}
function procCase(cid){return (P.cases||[]).find(function(x){return x&&x.case_id===cid})||null}
/* the case's procedure and version from its pin, or null */
function pinDoc(cid){var c=procCase(cid),p=c&&c.pin,doc=null;
 if(p&&DOCRE.test(String(p.procedure||'')))doc=(p.documents||[]).find(function(x){return x&&x.number===p.procedure})||null;
 return doc&&typeof doc.version==='number'?{caseId:cid,number:doc.number,version:doc.version}:null}
function opener(n,text,section){var esc=lib().esc;
 return '<a href="#" class="sv-doc-open" data-doc="'+esc(n)+'"'+(section?' data-section="'+esc(section)+'"':'')+'>'+esc(text)+'</a>'}
/* the head of "Waits for you", a case open: the two fixed lines; the second only when the read names the case's procedure */
A.supHeadHTML=function(ctx){if(!ctx||!ctx.caseId)return '';docsSync(ctx);if(!D.list)return '';
 var esc=lib().esc,h='<div class="sv-head"><p class="sv-head-who"><span class="tw-mark rule">=</span> Incident Supervisor · code, not a model. It does not set the list of lots.</p>';
 var p=pinDoc(ctx.caseId);
 if(p){var row=listRow(p.number);
  h+='<p class="sv-head-proc">It follows the recall procedure '+esc(p.number)+', version '+esc(p.version)+(row?' ('+opener(p.number,'open the document')+')':'')+'.'+
   (row&&row.version!==p.version?' The document in force now is version '+esc(row.version)+'.':'')+'</p>'}
 return h+'</div>'};
/* the foot of "Waits for you": the documents as the list gives them */
A.docsHTML=function(ctx){docsSync(ctx);if(!D.list)return '';var esc=lib().esc;
 return '<div class="sv-docs"><h4 class="sv-docs-title">The procedures</h4><ul class="sv-docs-list">'+D.list.map(function(d){
  return '<li class="sv-doc" data-doc="'+esc(d.number)+'">'+opener(d.number,d.number+' '+d.title)+
   ' <span class="sv-doc-version">version '+esc(d.version)+'</span>'+
   ' <span class="sv-doc-dates">effective '+esc(d.effective_date)+' · review '+esc(d.review_date)+'</span></li>'}).join('')+'</ul></div>'};
/* a small Markdown renderer for the eight masters: headings, tables, lists (- and 1.), fenced blocks, paragraphs; inline code and
   **bold**. Each text is escaped first. Not rendered (shown as text): links, images, italics, block quotes, nested lists, raw HTML. */
function mdInline(s){var esc=lib().esc,out='',re=/`([^`]+)`/g,last=0,m;
 function bold(h){return h.replace(/\*\*([^*]+?)\*\*/g,'<b>$1</b>')}
 while((m=re.exec(s))){out+=bold(esc(s.slice(last,m.index)))+'<code>'+esc(m[1])+'</code>';last=re.lastIndex}
 return out+bold(esc(s.slice(last)))}
function mdCells(l){var t=l.trim();if(t.charAt(0)==='|')t=t.slice(1);if(t.slice(-1)==='|')t=t.slice(0,-1);return t.split('|').map(function(c){return c.trim()})}
var MDSEP=/^\s*\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)*\|?\s*$/;
A.mdHTML=function(text){var ls=String(text==null?'':text).replace(/\r\n?/g,'\n').split('\n'),h='',i=0,esc=lib().esc;
 function start(l){return /^#{1,6}\s/.test(l)||/^```/.test(l)||/^\s*[-*+]\s+/.test(l)||/^\s*\d+\.\s+/.test(l)||(/^\s*\|/.test(l))}
 while(i<ls.length){var l=ls[i],m;
  if(!l.trim()){i++;continue}
  if(/^```/.test(l)){var code=[];i++;while(i<ls.length&&!/^```/.test(ls[i]))code.push(ls[i++]);i++;
   h+='<pre class="sv-md-pre">'+esc(code.join('\n'))+'</pre>';continue}
  if((m=/^(#{1,6})\s+(.*?)\s*#*\s*$/.exec(l))){var lv=m[1].length,s=lv>1&&lv<4?/^(\d{1,3}(?:\.\d{1,3})?)\.?\s/.exec(m[2]):null,tag='h'+Math.min(6,lv+2);
   h+='<'+tag+' class="sv-md-h'+lv+'" data-level="'+(lv-1)+'"'+(s?' data-section="'+s[1]+'"':'')+'>'+mdInline(m[2])+'</'+tag+'>';i++;continue}
  if(/^\s*\|/.test(l)&&i+1<ls.length&&MDSEP.test(ls[i+1])){var head=mdCells(l),rows=[];i+=2;
   while(i<ls.length&&/^\s*\|/.test(ls[i]))rows.push(mdCells(ls[i++]));
   h+='<div class="sv-md-table"><table><thead><tr>'+head.map(function(c){return '<th>'+mdInline(c)+'</th>'}).join('')+'</tr></thead><tbody>'+
    rows.map(function(r){return '<tr>'+head.map(function(_,j){return '<td>'+mdInline(r[j]||'')+'</td>'}).join('')+'</tr>'}).join('')+'</tbody></table></div>';continue}
  var ul=/^\s*[-*+]\s+/.test(l),ol=!ul&&/^\s*\d+\.\s+/.test(l);
  if(ul||ol){var re=ul?/^\s*[-*+]\s+/:/^\s*\d+\.\s+/,items=[];
   while(i<ls.length&&ls[i].trim()){if(re.test(ls[i]))items.push(ls[i].replace(re,''));else if(/^\s+\S/.test(ls[i])&&items.length)items[items.length-1]+=' '+ls[i].trim();else break;i++}
   h+='<'+(ul?'ul':'ol')+' class="sv-md-list">'+items.map(function(t){return '<li>'+mdInline(t)+'</li>'}).join('')+'</'+(ul?'ul':'ol')+'>';continue}
  var para=[l.trim()];i++;while(i<ls.length&&ls[i].trim()&&!start(ls[i]))para.push(ls[i++].trim());
  h+='<p>'+mdInline(para.join(' '))+'</p>'}
 return h};
function copyLink(u,cls,text,attrs){u=typeof u==='string'&&/^\/procedures\/[A-Za-z0-9._\/-]+$/.test(u)?u:null;if(!u)return '';
 return ' · <a class="'+cls+'" href="'+lib().esc(u)+'"'+attrs+'>'+text+'</a>'}
function docHTML(d){var esc=lib().esc;
 return '<div class="sv-docread" data-doc="'+esc(d.number)+'"><p class="sv-docread-meta">'+esc(d.number)+' · version '+esc(d.version)+
  (d.effective_date?' · effective '+esc(d.effective_date):'')+(d.hash?' · <span title="SHA-256 '+esc(d.hash)+'">hash '+esc(String(d.hash).slice(0,12))+'</span>':'')+
  copyLink(d.pdf,'sv-docread-pdf','PDF copy',' target="_blank" rel="noopener"')+copyLink(d.word,'sv-docread-word','Word copy',' download')+'</p>'+
  A.mdHTML(d.text)+'</div>'}
/* mark one section: its heading and what follows it up to the next heading of the same or a higher level; scroll the reader to it */
function markSection(sec){var body=$('ly-reader-body');if(!body)return false;
 [].forEach.call(body.querySelectorAll('.sv-section-on,.sv-section-in'),function(x){x.classList.remove('sv-section-on','sv-section-in')});
 var hd=body.querySelector('.sv-docread [data-section="'+sec+'"]');if(!hd)return false;
 hd.classList.add('sv-section-on');var lv=+hd.getAttribute('data-level');
 for(var x=hd.nextElementSibling;x;x=x.nextElementSibling){var l=x.getAttribute('data-level');if(l!=null&&+l<=lv)break;x.classList.add('sv-section-in')}
 body.scrollTop+=hd.getBoundingClientRect().top-body.getBoundingClientRect().top-8;return true}
A.openDoc=async function(number,section){
 number=String(number==null?'':number);section=section==null||section===''?null:String(section);
 if(!ly()||!lib()||!DOCRE.test(number)||(section&&!SECRE.test(section)))return false;
 var n=++D.want;await askList();if(n!==D.want)return false;
 var row=listRow(number);if(!row)return false;
 var doc=D.text[number];
 if(!doc||doc.hash!==row.hash){var d=await getData('/api/procedure-doc?doc='+encodeURIComponent(number));if(n!==D.want)return false;
  if(!d||d.number!==number||typeof d.text!=='string'){lib().reader({title:row.number+' '+row.title,html:'<div class="sv-docread" data-doc="'+lib().esc(number)+'"><p>The document cannot be read now.</p></div>'});return false}
  D.text[number]=doc=d}
 if(!lib().reader({title:doc.number+' '+doc.title,html:docHTML(doc)}))return false;
 return section?markSection(section):true};
document.addEventListener('click',function(e){var a=e.target&&e.target.closest&&e.target.closest('.sv-doc-open[data-doc]');if(!a)return;e.preventDefault();
 A.openDoc(a.getAttribute('data-doc'),a.getAttribute('data-section'))});
window.TWIN_SLOTS.push(['sup-head',function(ctx){return A.supHeadHTML(ctx)}]);
window.TWIN_SLOTS.push(['docs',function(ctx){return A.docsHTML(ctx)}]);

/* ---- the steps of the case and the tile's line (task 2O, issue #108) ----
   The place "steps" ("Waits for you", after the proposals): for each open case whose read gives its steps, the steps in the
   read's order (mark, number, title, state in fixed words, note, the opener of its section), then ONCE the way to sign
   (TWD.signHTML: the signature part of "Your decisions" without its five written steps). THE RULE: the sheet always has a
   way to sign. The page draws no "Your decisions" once this place is registered, so every open case is answered here: a case
   whose steps the read does not give (no read yet, 404, 500, no pin, no steps, a word outside the closed lists) gets today's
   block TWD.blockHTML whole, and if anything throws every case gets it. Nothing here starts an agent. */
var SV_STATE={done:'recorded',running:'running',next:'next',waits_for_you:'waits for you',skipped:'skipped',failed:'failed',no_draft:'no draft: a person writes it',later:'later'};
/* the page's four marks: the read gives the sign, this gives its class and words */
var SV_MARK={'=':['rule','= Calculated by rule'],'?':['proposal','? Proposed by rule'],'~':['agent','~ Proposed by an agent'],'!':['person','! Decided by a person']};
function own(o,k){return Object.prototype.hasOwnProperty.call(o,k)}
/* the case's steps when the read gives them whole, else null */
function goodSteps(pc){if(!pc||!pc.pin||!Array.isArray(pc.steps)||!pc.steps.length)return null;
 return pc.steps.every(function(x){return x&&typeof x==='object'&&typeof x.id==='string'&&x.id&&typeof x.title==='string'&&own(SV_MARK,x.mark)&&own(SV_STATE,x.state)&&(x.note==null||typeof x.note==='string')})?pc.steps:null}
function stepHTML(x){var esc=lib().esc,m=SV_MARK[x.mark],sec=DOCRE.test(String(x.doc||''))&&SECRE.test(String(x.section||''));
 return '<li class="sv-step" data-step="'+esc(x.id)+'" data-state="'+esc(x.state)+'">'+
  '<span class="tw-mark '+m[0]+' sv-step-mark" title="'+m[1]+'" aria-label="'+m[1]+'">'+esc(x.mark)+'</span>'+
  '<span class="sv-step-no">'+esc(x.id)+'</span>'+
  '<span class="sv-step-body"><span class="sv-step-title">'+esc(x.title)+'</span>'+
  '<span class="sv-step-line"><span class="sv-step-state">'+SV_STATE[x.state]+'</span>'+(sec?' · '+opener(x.doc,x.doc+' §'+x.section,x.section):'')+'</span>'+
  (x.note?'<span class="sv-step-note">'+esc(x.note)+'</span>':'')+'</span></li>'}
function stepsListHTML(c,pc,steps,several){var esc=lib().esc;
 return '<div class="sv-steps" data-case="'+esc(c.case_id)+'"><h4 class="sv-steps-title">The steps</h4>'+
  (several?'<p class="sv-steps-case">Case '+esc(c.case_id)+'</p>':'')+
  (typeof pc.note==='string'&&pc.note?'<p class="sv-steps-note">'+esc(pc.note)+'</p>':'')+
  '<ol class="sv-steps-list">'+steps.map(stepHTML).join('')+'</ol></div>'}
A.stepsHTML=function(ctx){var T=tw(),W=window.TWD;if(!T||!T.run||!T.lib||!W||typeof W.blockHTML!=='function')return '';
 var cs=T.cases||[];
 try{procSync();var h='';
  cs.forEach(function(c){var pc=procCase(c.case_id),steps=typeof W.signHTML==='function'?goodSteps(pc):null,sign=steps?W.signHTML(c):'';
   if(!steps||!sign){h+=W.blockHTML(c);return}
   h+=stepsListHTML(c,pc,steps,cs.length>1)+'<div class="sv-sign" data-case="'+lib().esc(c.case_id)+'">'+sign+'</div>'});
  return h
 }catch(e){return cs.map(function(c){return W.blockHTML(c)}).join('')}};
/* the third line of the tile "Waits for you": TEXT only, fixed sentences from the read's waiting point (never an agent's words);
   two wordings, the longer first: the page shows the first that fits. Nothing without a case or without the read's steps. */
var SV_WAITS={start_investigation:'start the investigation',sign_scope:'sign the scope'};
function stepName(pc,id){var s=(pc.steps||[]).find(function(x){return x&&x.id===id});if(!s||typeof s.title!=='string')return null;
 var t=s.title.replace(/\s*\(.*$/,'').replace(/:.*$/,'').trim();return t||null}
A.statusHTML=function(ctx){try{var T=tw();if(!ctx||!ctx.caseId||!T||!T.run||!T.lib)return '';procSync();
  var pc=procCase(ctx.caseId),n=pc&&goodSteps(pc)?pc.next:null;if(!n||typeof n!=='object')return '';
  var esc=lib().esc,w=Array.isArray(n.waits)?n.waits[0]:null,t=null,long=null;
  if(w)t=own(SV_WAITS,w.kind)?SV_WAITS[w.kind]:w.kind==='approve_action'?(w.action==='first_notice'?'approve the first notice':'approve an action'):null;
  if(t)long='Supervisor: waits for you: '+t;
  else{var d=Array.isArray(n.due)&&n.due[0],nm=d&&stepName(pc,d.step);
   if(nm){t='next: '+nm;long='Supervisor: '+t}
   else if(n.done===true){t='nothing is due';long='Supervisor: nothing waits for you'}}
  if(!long)return '';
  var short='Supervisor: '+t;
  return long===short?'<span class="ly-t">'+esc(long)+'</span>':'<span class="ly-t ly-alt ly-on">'+esc(long)+'</span><span class="ly-t ly-alt">'+esc(short)+'</span>'
 }catch(e){return ''}};
window.TWIN_SLOTS.push(['steps',function(ctx){return A.stepsHTML(ctx)}]);
window.TWIN_SLOTS.push(['status',function(ctx){return A.statusHTML(ctx)}]);

/* ---- the drawer's tab "Ask" (#simpK of twin.html): a question about the open case, answered by the chat agent.
   Reading only; on a run only; one question at a time. Every question and answer is a recorded agent run (agent "chat"):
   the conversation is the chat runs of the case in GET agent-runs at the page's as_of, so a replay hides it before its time.
   A chat answer is one finding: title = the question, text = the answer. A completed run with no finding holds the question
   only in its prompt (agents/twin_agents/chat.py build_prompt: a line 'QUESTION: <JSON string>'), read once by id. */
var ASK_WHAT='Ask a question about this case. An agent reads the records and answers with what they hold. It changes nothing.';
S.q={};S.qf={};S.convKey='';S.draft='';S.pendingQ=null;S.scrollAsk=false;
function openCase(){var cs=(tw().cases||[]).slice().sort(function(a,b){return String(a.opened_at||'').localeCompare(String(b.opened_at||''))});return cs.length?cs[cs.length-1]:null}
function clockOf(){var T=tw();return T.cursor||T.as_of||''}
/* why there is no question box now, or null */
function askWhy(c){var T=tw(),L=lib();
 if(!T.run)return 'Questions are asked on a run only. This page shows the read-only history, where nothing is recorded, so there is no question box.';
 if(!T.ready||!T.as_of)return 'Reading the records…';
 if(!c)return 'No case is open at this clock. A question is about an open case, so there is no question box.';
 if(T.cursor&&T.as_of<T.cursor)return 'You are looking back at '+L.twTime(T.as_of)+'; the run’s clock is at '+L.twTime(T.cursor)+'. Questions are asked at the run’s clock: Jump to it to ask.';
 return null}
/* the question of a recorded chat run without a finding: from its prompt (fetched once, cached) */
function parseQ(prompt){var ls=String(prompt||'').split('\n');
 for(var i=0;i<ls.length;i++){if(ls[i].indexOf('QUESTION: ')!==0)continue;try{var v=JSON.parse(ls[i].slice(10));if(typeof v==='string')return v}catch(e){}}
 return null}
async function fetchQ(id){var T=tw();if(S.qf[id]||S.q[id])return;S.qf[id]=true;
 try{var r=await fetch('/api/agent-runs?'+new URLSearchParams({run:T.run,as_of:T.as_of,id:id})),b=await readJSON(r);
  if(r.ok&&b){var d=b.data&&typeof b.data==='object'&&!Array.isArray(b.data)?b.data:b;S.q[id]={q:parseQ(d.prompt)}}
 }catch(e){}
 S.qf[id]=false;if(!S.q[id])S.q[id]={err:true};A.askRender()}
function questionOf(r){if((r.findings||[]).length)return {q:r.findings[0].title};
 var c=S.q[r.agent_run_id];if(!c){fetchQ(r.agent_run_id);return {wait:true}}return c}
/* a text made safe first; then each full time YYYY-MM-DDTHH:MM is written the page's way ("1 Nov 10:30", the ISO form in the title);
   at or before the run's clock it is the link that moves the view there, later it is plain text. Shared with the notice tab (TWA.withTimes). */
function withTimes(escaped){var cur=clockOf(),L=lib();
 return escaped.replace(/\b(\d{4}-\d{2}-\d{2}T\d{2}:\d{2})(?!\d)/g,function(m){
  if(!isFinite(Date.parse(m+':00Z')))return m;
  var w=L.esc(L.twTime(m));
  if(!cur||m>cur)return '<span title="'+m+'">'+w+'</span>';
  return '<a href="#" class="twk-at" data-twk-at="'+m+'" title="'+m+'">'+w+'</a>'})}
A.withTimes=withTimes;
function exchangeHTML(r){var L=lib(),esc=L.esc,q=questionOf(r),calls={};(r.tool_calls||[]).forEach(function(c){calls[c.seq]=c});
 function n(v){return v==null?'not reported':esc(v)}
 function args(a){return Object.keys(a||{}).map(function(k){return k+'='+(typeof a[k]==='string'?a[k]:JSON.stringify(a[k]))}).join(', ')}
 var h='<div class="twk-ex" data-twk-run="'+esc(r.agent_run_id)+'" data-twk-status="'+esc(r.status)+'"><div class="twk-q"><p class="twk-you">You asked</p>'+
  (q.wait?'<p class="sub">Reading the question from the record…</p>':q.q!=null?'<p class="twk-qtext">'+esc(q.q)+'</p>':
   '<p class="sub">The question could not be read from this record just now.</p>')+'</div>';
 h+='<div class="twk-a"><p><span class="tw-mark agent">~ Proposed by an agent</span> <b>Answer</b></p>'+
  '<p class="sub">Recorded at '+esc(L.twTime(r.recorded_at))+' · '+esc(r.model)+' · '+(r.tool_calls||[]).length+' record readings · tokens in '+n(r.input_tokens)+
  ', out '+n(r.output_tokens)+' · '+(r.cost==null?esc(r.cost_note):esc(r.cost)+' euros')+'</p>'+
  A.checkHTML(r,'reader');/* what the Incident Supervisor checked (task 1A): the answer is read whole here */
 if(r.status!=='completed')return h+'<p>This run failed; nothing is answered.</p></div></div>';
 if(!(r.findings||[]).length)return h+'<p>The records the agent could read do not hold an answer to this.</p></div></div>';
 return h+r.findings.map(function(f){
  return '<div class="twk-text">'+String(f.text||'').split('\n').map(function(t){return '<p>'+withTimes(esc(t))+'</p>'}).join('')+'</div>'+
   ((f.lots||[]).length?'<p>Lots: '+f.lots.map(function(id){return '<button class="btn twk-lot" data-twin-lot="'+esc(id)+'">'+esc(id)+'</button>'}).join(' ')+'</p>':'')+
   '<details><summary>Records it rests on</summary>'+(f.evidence||[]).map(function(e){var c=calls[e.seq];
    return '<p class="tw-agent-evidence">'+esc(c?c.tool+'('+args(c.args)+')':'tool call '+e.seq)+': '+esc(e.record)+'</p>'}).join('')+'</details>'}).join('')+'</div></div>'}
function askSkeleton(el){
 el.innerHTML='<div class="twk"><p class="twk-what">'+ASK_WHAT+'</p>'+
  '<p class="sub twk-legend">Who speaks: <span class="twk-you">You asked</span> your question · <span class="tw-mark agent">~ Proposed by an agent</span> the agent’s answer</p>'+
  '<p class="sub" id="twk-case"></p><div id="twk-conv" class="twk-conv"></div><p id="twk-why" role="status"></p>'+
  '<form id="twk-f" autocomplete="off"><label for="twk-q">Your question</label><textarea id="twk-q" maxlength="1000" rows="3"></textarea>'+
  '<div class="twk-row"><span id="twk-n" class="sub">0 / 1000</span><span class="sub">Ctrl+Enter sends</span><button class="btn" id="twk-go" type="submit">Ask</button></div>'+
  '<p id="twk-run" role="status" hidden></p><p id="twk-msg" class="twa-msg" role="alert"></p></form></div>';
 var f=$('twk-f'),q=$('twk-q');
 f.addEventListener('submit',function(e){e.preventDefault();askSend()});
 q.addEventListener('keydown',function(e){if(e.key==='Enter'&&(e.ctrlKey||e.metaKey)){e.preventDefault();askSend()}});
 q.addEventListener('input',function(){S.draft='';askForm()})}
async function askSend(){var c=openCase(),q=$('twk-q');if(!c||!q||askWhy(c)||A.running()||S.posting)return;
 var text=q.value.trim();if(!text||text.length>1000)return;
 if(await A.start('chat',c.case_id,text)){q.value='';S.draft=''}A.askRender()}
/* the form's state: disabled while any job runs or a POST is on its way; the reading line; the server's message */
function askForm(){var c=openCase(),q=$('twk-q');if(!q)return;var why=askWhy(c),busy=A.running()||!!S.posting;
 if(S.draft&&!q.value){q.value=S.draft;S.draft=''}
 $('twk-why').textContent=why||'';$('twk-why').hidden=!why;$('twk-f').hidden=!!why;
 var len=q.value.trim().length;$('twk-n').textContent=q.value.length+' / 1000';
 q.disabled=busy;$('twk-go').disabled=busy||!len||len>1000;
 var run=$('twk-run');
 if(A.running()){var a=S.job.agent==='chat'?'':A.jobName(S.job.agent);/* a job without a case (the mail check) or the chain: its own name */
  var h='<span class="tw-mark agent">~ Proposed by an agent</span> '+(a?'<b>'+lib().esc(a)+'</b>: ':'')+'The agent is reading the records… (<span data-twa-secs></span> s)';
  if(run.getAttribute('data-h')!==h){run.innerHTML=h;run.setAttribute('data-h',h)}run.hidden=false;run.setAttribute('data-twk-state','running')}
 else{run.hidden=true;run.removeAttribute('data-twk-state')}
 var m=c?S.msg[key('chat',c.case_id)]:'';$('twk-msg').textContent=m||''}
A.askRender=function(){var el=$('simpK'),T=tw();if(!el||el.style.display==='none'||!T||!T.lib)return;
 if(!$('twk-conv'))askSkeleton(el);
 var c=T.run?openCase():null,runs=c?(T.agentRuns||[]).filter(function(r){return r.agent==='chat'&&r.case_id===c.case_id}):[];
 $('twk-case').textContent=c?'Case '+c.case_id+(T.as_of?' · records as of '+lib().twTime(T.as_of):''):'';
 var conv=runs.map(function(r){var q=questionOf(r);return r.agent_run_id+':'+r.status+':'+(q.wait?'w':q.q!=null?'q':'e')}).join('|')+'#'+clockOf()+'#'+(S.pendingQ||'');
 if(conv!==S.convKey){S.convKey=conv;var box=$('twk-conv');
  box.innerHTML=runs.map(exchangeHTML).join('')+(S.pendingQ&&A.running()?'<div class="twk-ex twk-pending"><div class="twk-q"><p class="twk-you">You asked</p><p class="twk-qtext">'+lib().esc(S.pendingQ)+'</p></div></div>':'')+
   (!runs.length&&!S.pendingQ&&c?'<p class="sub">No question has been asked about this case yet.</p>':'');
  if(S.scrollAsk&&runs.length){S.scrollAsk=false;var last=box.lastElementChild;if(last&&last.scrollIntoView)last.scrollIntoView({block:'nearest'})}}
 askForm();fillSecs();
 /* the first read applies before the page is ready (TWIN.ready is set after A.applied): look again until it is, so a pane
    opened by panel=ask does not stay on "Reading the records…" */
 clearTimeout(S.askT);if(T.run&&(!T.ready||T.busy))S.askT=setTimeout(A.askRender,250)};
A.applied=function(){A.askRender()};
document.addEventListener('click',function(e){var a=e.target.closest('[data-twk-at]');if(!a)return;e.preventDefault();
 var at=a.getAttribute('data-twk-at'),cur=clockOf();if(!/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$/.test(at)||!cur||at>cur)return;/* looking back only: never a POST */
 lib().setPlay(false);lib().twGo(lib().twMinute(at))});

(function(){var css=document.createElement('style');css.id='twa-css';css.textContent=
 '.twa-lines{margin:6px 0 8px}.twa-line{margin:6px 0;overflow-wrap:anywhere}.twa-line .btn{margin-left:4px}.twa-msg{color:#A4262C}'+
 '.twa-mail{margin:6px 0 8px;overflow-wrap:anywhere}.twa-mail-list{margin:4px 0 6px;padding-left:18px}.twa-mail-list li{margin:2px 0}'+
 '.twa-mail-reason,.twa-mail-stopmsg{margin:6px 0;font-weight:600}.g1-start-note{margin:2px 0 6px}.g1-start-msg{margin:6px 0}'+
 '#twa-clock{color:#A4262C;font-weight:600}#twa-ask{margin:0;padding:5px 12px;background:#FFF4E4;border-bottom:1px solid #A3520A;font-size:13px}'+
 '#simdrawer .simtabs{flex-wrap:wrap}.twk{overflow-wrap:anywhere}.twk-what{margin:2px 0 6px}.twk-legend{margin:0 0 8px}.twk-you{font-weight:700;margin:0 0 2px}'+
 '.twk-ex{margin:10px 0;padding-top:8px;border-top:1px solid #D8DDE6}.twk-q{background:#F6F6F6;border:1px solid #C8C8C8;border-radius:6px;padding:6px 8px;margin:0 0 6px}'+
 '.twk-q p{margin:0}.twk-qtext{white-space:pre-wrap}.twk-a{border-left:3px dotted #111;padding-left:8px}.twk-a p{margin:4px 0}.twk-lot{margin:2px 2px 2px 0}'+
 '#twk-f{margin-top:10px;padding-top:8px;border-top:1px solid #A3520A}#twk-f label{display:block;font-weight:700;margin:0 0 4px}'+
 '#twk-q{width:100%;box-sizing:border-box;font:inherit;resize:vertical}.twk-row{display:flex;align-items:center;gap:8px;margin-top:4px}.twk-row .btn{margin-left:auto}'+
 '#twk-run{margin:6px 0}'+
 /* the Supervisor's check (task 1A): the mark "=" in the page's own style, sized as the layout's small marks; no new colour */
 '.sv-check-head{margin:4px 0 0;font-size:12px;line-height:17px;overflow-wrap:anywhere}.sv-check-head .tw-mark{padding:0 5px;font-size:11.5px;line-height:15px;margin-right:2px}'+
 '.sv-check-note{margin:3px 0 0;font-size:12px;line-height:17px;color:var(--muted,#53617A)}'+
 '.sv-check-list{margin:4px 0 6px;padding-left:18px;font-size:12px;line-height:17px;overflow-wrap:anywhere}.sv-check-list:empty{display:none}.sv-check-list li{margin:2px 0}'+
 '#ly-reader-body>.ly-slot-check{margin:0 0 8px;padding-bottom:6px;border-bottom:1px solid #D8DDE6}'+
 /* the documents (task 2I): the head and the foot of "Waits for you", and a document in the reader */
 '.sv-head{margin:0 0 10px;padding:0 0 8px;border-bottom:1px solid #D8DDE6}.sv-head p{margin:0;font-size:12.5px;line-height:18px;overflow-wrap:anywhere}'+
 '.sv-head .tw-mark{padding:0 5px;font-size:11.5px;line-height:15px;margin-right:2px}.sv-head-proc{margin-top:2px!important}'+
 '.sv-docs{margin:14px 0 4px;padding-top:8px;border-top:1px solid #D8DDE6}.sv-docs-title{margin:0 0 6px}'+
 '.sv-docs-list{list-style:none;margin:0;padding:0}.sv-doc{margin:0 0 6px;font-size:12.5px;line-height:17px;overflow-wrap:anywhere}'+
 '.sv-doc-version,.sv-doc-dates{color:var(--muted,#53617A);white-space:nowrap}.sv-doc-dates{display:block}'+
 '.sv-docread-meta{margin:0 0 10px;padding-bottom:8px;border-bottom:1px solid #D8DDE6;font-size:12px;line-height:17px;color:var(--muted,#53617A)}'+
 '.sv-docread h3,.sv-docread h4,.sv-docread h5,.sv-docread h6{margin:14px 0 6px;color:var(--ink,#16202F);line-height:1.3}'+
 '.sv-docread .sv-md-h1{font-size:17px;margin-top:2px}.sv-docread .sv-md-h2{font-size:15px}.sv-docread .sv-md-h3{font-size:13.5px}'+
 '.sv-docread p{margin:0 0 8px}.sv-docread .sv-md-list{margin:0 0 8px;padding-left:20px}.sv-docread .sv-md-list li{margin:0 0 3px}'+
 '.sv-md-table{overflow-x:auto;margin:4px 0 10px}.sv-md-table table{border-collapse:collapse;font-size:12px;line-height:16px}'+
 '.sv-md-table th,.sv-md-table td{border:1px solid #D8DDE6;padding:3px 6px;vertical-align:top;text-align:left}.sv-md-table th{background:#F2F4F8}'+
 '.sv-docread pre{white-space:pre-wrap;overflow-wrap:anywhere;margin:2px 0 8px;padding:6px 8px;background:#F6F6F6;border:1px solid #D8DDE6;border-radius:6px;font:12px/17px Consolas,ui-monospace,monospace}'+
 '.sv-docread code{font:12px Consolas,ui-monospace,monospace;background:#F2F4F8;padding:0 3px;border-radius:3px}'+
 '.sv-docread .sv-section-on,.sv-docread .sv-section-in{border-left:3px solid #A3520A;padding-left:8px;margin-left:-11px}.sv-docread .sv-section-on{background:#FFF4E4}'+
 /* the steps of the case and the way to sign (task 2O): the marks sized as the layout's small marks; no new colour */
 '.sv-steps{margin:12px 0 4px;padding-top:8px;border-top:1px solid #D8DDE6}.sv-steps-title{margin:0 0 6px}'+
 '.sv-steps-case,.sv-steps-note{margin:0 0 6px;font-size:12.5px;line-height:17px;overflow-wrap:anywhere}.sv-steps-note{color:var(--muted,#53617A)}'+
 '.sv-steps-list{list-style:none;margin:0;padding:0}'+
 '.sv-step{display:grid;grid-template-columns:18px 34px minmax(0,1fr);column-gap:6px;align-items:start;margin:0 0 6px;font-size:12.5px;line-height:17px}'+
 '.sv-step .sv-step-mark{box-sizing:border-box;width:18px;height:18px;padding:0;display:inline-flex;align-items:center;justify-content:center;font-size:11px;line-height:1;font-weight:700}'+
 '.sv-step .sv-step-mark.person{border-width:3px}.sv-step-no{color:var(--muted,#53617A);font-variant-numeric:tabular-nums;white-space:nowrap}'+
 '.sv-step-body{min-width:0;overflow-wrap:anywhere}.sv-step-title,.sv-step-line,.sv-step-note{display:block}'+
 '.sv-step-line,.sv-step-note{font-size:12px;color:var(--muted,#53617A)}'+
 '.sv-step[data-state="waits_for_you"] .sv-step-state{color:#A3520A;background:#FFF4E4;font-weight:700;padding:0 4px;border-radius:3px}'+
 '.sv-step[data-state="next"] .sv-step-state,.sv-step[data-state="running"] .sv-step-state{color:var(--ink,#16202F);font-weight:700}'+
 '.sv-step[data-state="failed"] .sv-step-state{color:#A4262C;font-weight:700}'+
 '.sv-step[data-state="later"] .sv-step-title,.sv-step[data-state="skipped"] .sv-step-title{color:var(--muted,#53617A)}'+
 '.sv-sign>.twd{margin-top:6px}';
 document.head.appendChild(css)})();
})();
