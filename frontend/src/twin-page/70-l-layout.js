/* ==== L: the layout "the brief on top" (wave L, docs/plan-alarm-view-layout.md) ==== */
/* Behind the flag until the last wave: without `layout=b` in the address nothing here changes the page. The object is LYT, not LY:
   the page already has a global LY (the y of the packing lines in the drawing, line 1795). It is TWIN.ly for the scripts and checks. */
/* part a (L1): the flag, the public object, one pure function of what the page has read, the layout's CSS place */
function lyFlag(){return new URLSearchParams(location.search).get('layout')!=='0'}/* the one place of the default (LZ1, #89): on unless layout=0 (today's page, kept one wave more); layout=b still means on */
var LYT={on:lyFlag(),st:{text:'',bad:false},mk:null,mv:null};TW.ly=LYT;
document.body.classList.toggle('lyB',LYT.on);
/* the server's status as twStatus last wrote it: the chip reads it without the DOM */
var lyStatus0=twStatus;twStatus=function(message,bad){LYT.st={text:String(message||''),bad:!!bad};return lyStatus0.apply(this,arguments)};
/* the finding in plain words, from the alarm's own lab record (never stronger than the record's stage) */
var LYSURE={screen:'First lab test, not confirmed yet.',presumptive:'Presumptive positive: the lab’s confirmation follows.',confirmed:'Confirmed by the lab.'};
function lySure(stage){return stage?LYSURE[stage]||'Stage of the lab record: '+stage+'.':'The lab record gives no stage.'}
function lyFound(a){if(!a)return null;var ev=a.evidence||{},d=ev.detail||{},txt=String(d.result_text||''),germ=null,m,re=/(^|[^a-z])([A-Z][a-z]+ [a-z]{3,})\s+detected/g;
 while((m=re.exec(txt))){if(!/ not$/.test(m[2])&&!/\bnot\s*$/i.test(txt.slice(0,m.index+m[1].length))){germ=m[2];break}}/* "X detected", never the "Y" of "Y not detected" */
 if(!germ)germ=d.species||(d.listeria_spp==='detected'?'Listeria':null);
 var mach=a.equipment?csName(a.equipment):'';if(/^(Slicer|Grater) /.test(mach))mach=mach.charAt(0).toLowerCase()+mach.slice(1);
 var place=a.kind==='product_result'?'in a finished pack of lot '+(a.lot_id||ev.subject_id||''):'on '+(mach||'the sampled surface'),
  site=a.kind==='product_result'||!d.site?'':' ('+d.site+')',head=germ?germ+' detected ':'Lab result '+(txt?'“'+txt+'” ':'');
 var shortPlace=a.kind==='product_result'?'in a pack of lot '+(a.lot_id||ev.subject_id||''):place;/* the narrow tile: "finished" is the long form's */
 return {label:'Lab record',text:head+place+site,short:(germ?germ.split(' ')[0]+' detected ':head)+shortPlace+site,sure:lySure(ev.stage),
  stage:ev.stage==null?null:ev.stage,sample:a.sample_id||null,kind:a.kind||null,equipment:a.equipment||null,
  /* L6a: the facts of the record the sheet "What was found" says (and L6b's places) */
  germ:germ,value:ev.value||null,resultText:txt||null,takenAt:ev.t_event||null,site:d.site||null,context:d.context||null,programme:d.programme||null,
  reportId:a.report_id||null,recordedAt:a.t_recorded||ev.t_recorded||null,source:ev.source||null,contactBasis:a.contact_basis||[],productContact:a.product_contact==null?null:a.product_contact,
  lot:a.lot_id||(ev.subject_type==='lot'?ev.subject_id:null)||null,zone:a.zone==null?null:a.zone}}
/* LYT.model(): no DOM, no fetch. Built from TW.scope, TW.cases, TW.proposals, TW.decisions, TW.alarms, S6.n (notice), G1.inbox (inbox)
   and the last status. Cached on the same inputs (every read gives new objects), so a pass of `text` costs a comparison. Do not change
   the object it returns. A figure whose read is not there is null, never 0. */
var LYSTEP={hold:'Hold only',withdrawal:'Withdrawal',recall:'Recall'};/* the words of the three steps in twin-decisions.js (STEPS) */
LYT.model=function(){var inp=[TW.ready,TW.run,TW.scope,TW.cases,TW.proposals,TW.decisions,TW.alarms,S6.n,G1.inbox,LYT.st];
 if(LYT.mk&&inp.every(function(v,i){return v===LYT.mk[i]}))return LYT.mv;
 var ready=!!TW.ready,sc=TW.scope||null,cases=ready&&TW.run?TW.cases||[]:[],trig=sc&&sc.trigger&&sc.trigger.sample_id;
 var cs=cases.filter(function(c){return c.sample_id===trig})[0]||cases[0]||null;
 var waiting=ready?(TW.run?(G1.inbox||[]).filter(function(m){return !m.decision}).length:0):null;
 var found=sc&&sc.trigger?lyFound(sc.trigger):cs?lyFound((TW.alarms||[]).filter(function(a){return a.sample_id===cs.sample_id})[0]):null;
 var far=null;if(sc&&sc.counts){var k=sc.counts,n=S6.n,t=n&&n.totals;
  far={lots:(k.affected||0)+(k.uncertain||0)+(k.suspect||0),affected:k.affected,uncertain:k.uncertain,suspect:k.suspect,
   packs:t?t.packs_made:null,customers:n?n.customers.length:null,held:t?t.packs_in_cold_store:null,trucks:t?t.packs_on_trucks:null,atCustomers:t?t.packs_at_customers:null}}
 var waits=null;if(ready&&TW.run&&Array.isArray(TW.proposals)){var by={},signed=false;
  TW.proposals.forEach(function(p){by[p.action]=(by[p.action]||0)+1});
  var sig=cs?(TW.decisions||[]).filter(function(d){return d.action==='sign_scope'&&d.target===cs.case_id&&d.in_force===true}).pop()||null:null;/* twin-decisions.js inForceOf */
  signed=!!sig;
  /* a signature in force, in the facts twin-decisions.js shows for it (sigHTML): the step's word, the name, the time */
  var sb=sig?{step:LYSTEP[sig.step]||String(sig.step||'step not recorded'),name:sig.name,at:twTime(sig.decided_at)}:null,
   signedLine=sb?'Scope signed: '+sb.step+' by '+sb.name+', '+sb.at:null;
  waits={proposals:TW.proposals.length,kinds:Object.keys(by).length,byKind:by,signed:signed,signedBy:sb,signedLine:signedLine,line:cs?(signed?signedLine:'The scope (the list of lots) to sign'):null}}
 var summary=!ready?null:sc?'Calculated scope: '+['affected','uncertain','suspect','clear'].map(function(g){return sc.counts[g]+' '+twGroupWord(sc,g)}).join(' · '):
  twNoAlarmWords();/* the words of #twin-summary */
 /* the chip (the lead's decision, 17 Nov): a case open, else the e-mails waiting, else today's words for the day */
 var state=cs?'case':waiting>0?'mail':'none',chip=summary==null?null:'Synthetic records · '+(state==='case'?cases.length+(cases.length===1?' case open':' cases open'):
  state==='mail'?waiting+(waiting===1?' lab e-mail waiting':' lab e-mails waiting'):summary);
 LYT.mk=inp;LYT.mv={state:state,caseId:cs?cs.case_id:null,moreCases:cs?cases.length-1:0,found:found,far:far,waits:waits,
  mail:{waiting:waiting},chip:chip,fault:!!LYT.st.bad};
 return LYT.mv};
/* part b (L2a): the top row in one line, and "More". The controls of today's other rows are MOVED into the menu (same elements,
   same ids), so every script and check that looks them up still finds them. Only under the flag: twInstallControls runs after
   this block and is wrapped here. */
var LYSHORT=['Chain','Farms','Cheese','Halls','Dock','Customers'];
/* the small boxes of the row (More, the speed, the clock): one open at a time; a click outside or Esc closes it */
var LYPOPS={more:['ly-more','ly-morebox'],speed:['ly-speed','ly-speedbox'],clock:['ly-clock','ly-clockbox']};
function lyPopOpen(name){var b=$(LYPOPS[name][1]);return !!b&&b.classList.contains('on')}
function lyPopAny(){for(var k in LYPOPS)if(lyPopOpen(k))return k;return ''}
function lyPop(name,on){var p=LYPOPS[name],b=$(p[1]),k=$(p[0]);if(!b)return;
 if(on)for(var o in LYPOPS)if(o!==name&&lyPopOpen(o))lyPop(o,false);
 b.classList.toggle('on',!!on);k.setAttribute('aria-expanded',on?'true':'false')}
function lyMoreOpen(){return lyPopOpen('more')}
function lyMore(on){if(on){var d=$('ly-more-decisions');if(d)d.classList.toggle('ly-off',!lyOtherDecisions())}/* nothing to show: not drawn */
 lyPop('more',on)}
/* "Other decisions": the block of the alarm panel that confirms a decision tied to no proposal (twActionsHTML); drawn on a run only */
function lyOtherDecisions(){return !!(TW.run&&TW.ready)}
function lyShowOtherDecisions(){LYT.want='waits';openTab('alarm');requestAnimationFrame(function(){var s=$('tw-action'),d=s&&s.closest('details');if(!d)return;d.open=true;d.scrollIntoView({block:'center'})})}/* not 'start': the drawer's sticky head would cover it */
/* the inactive views take their short names when the row has no room for the long ones */
function lyFitTop(){var c=$('simctl');if(!LYT.on||!c)return;c.classList.remove('lyCompact');if(c.scrollWidth>c.clientWidth+1||$('simtl').clientWidth<LYTLMIN)c.classList.add('lyCompact');layTl()}
var LYTLMIN=300;/* the line keeps at least this much before the views shorten their names */
function lyTopInstall(){var ctl=$('simctl'),stops=$('simstops');
 [].forEach.call(stops.children,function(b,i){b.innerHTML='<b>'+(i+1)+'</b><span class="ly-wf">'+STOPN[i].replace(/<br>/g,' ')+'</span><span class="ly-ws">'+LYSHORT[i]+'</span>';
  b.title='Key '+(i+1)+': '+STOPN[i].replace(/<br>/g,' ')});
 var sep=document.createElement('span');sep.className='ly-sep';stops.after(sep);
 var w=document.createElement('div');w.id='ly-morew';
 w.innerHTML='<button class="btn" id="ly-more" type="button" aria-haspopup="true" aria-expanded="false" aria-controls="ly-morebox">More <span aria-hidden="true">▾</span></button>'+
  '<div id="ly-morebox" role="group" aria-label="More"><div class="ly-mb"></div><hr><div class="ly-mb"></div><hr><div class="ly-mb"></div></div>';
 ctl.appendChild(w);
 var box=$('ly-morebox'),sec=box.querySelectorAll('.ly-mb');
 sec[0].appendChild($('twin-tools'));/* the label, As of and Jump (to the clock's box in L2b), Refresh records, the helper link, the run's name, the status, the farm note */
 sec[1].appendChild($('simasmb'));sec[1].appendChild($('simwordb'));
 var od=document.createElement('button');od.className='btn';od.id='ly-more-decisions';od.type='button';od.textContent='Other decisions';sec[1].appendChild(od);
 sec[2].appendChild($('simtag'));
 if(!TW.run)$('twin-db').textContent='History: published records';
 $('ly-more').onclick=function(){lyMore(!lyMoreOpen())};
 od.onclick=lyShowOtherDecisions;
 box.addEventListener('click',function(e){if(e.target.closest('#simasmb,#simwordb,#ly-more-decisions,#twin-helper-link'))lyMore(false)});
 lyClockInstall();lyBarInstall();lyStripInstall();lySheetInstall();lySectionsInstall();lyReaderInstall();lyApproveInstall();lyFarInstall();
 /* the page's key handler lets keys typed in a field through: Esc in a box closes it here */
 ctl.addEventListener('keydown',function(e){var o=lyPopAny();if(e.key==='Escape'&&o){lyPop(o,false);$(LYPOPS[o][0]).focus()}});
 window.addEventListener('pointerdown',function(e){var o=lyPopAny();if(!o)return;var p=LYPOPS[o];
  if(!(e.target.closest&&e.target.closest('#'+p[0]+',#'+p[1])))lyPop(o,false)},true);
 window.addEventListener('resize',lyFitTop);
 lyFitTop()}
/* part c (L2b): one speed chip, the slider as a thin line, the clock as a button with its box "Go to a date and hour", and the
   place of the notes by the clock (#ly-clocknote, where twin-agents.js mounts "the clock waits" and its banner) */
function lyClockInstall(){var ctl=$('simctl'),spd=$('simspd'),tl=$('simtl');
 var sw=document.createElement('div');sw.id='ly-speedw';
 sw.innerHTML='<button class="btn" id="ly-speed" type="button" aria-haspopup="true" aria-expanded="false" aria-controls="ly-speedbox" title="Speed of Play"></button><div id="ly-speedbox" role="group" aria-label="Speed of Play"></div>';
 spd.before(sw);$('ly-speedbox').appendChild(spd);
 var cw=document.createElement('div');cw.id='ly-clockw';
 cw.innerHTML='<button class="btn" id="ly-clock" type="button" aria-haspopup="dialog" aria-expanded="false" aria-controls="ly-clockbox" title="Go to a date and hour"><span id="ly-clockt"></span><span class="ly-car" aria-hidden="true">▾</span></button>'+
  '<div id="ly-clockpop"><div id="ly-clockbox" role="dialog" aria-label="Go to a date and hour"><h4>Go to a date and hour</h4><div class="ly-cbrow"></div></div><div id="ly-clocknote"></div></div>';
 tl.appendChild(cw);/* on the line's right end, above it, as in the sample */
 var row=cw.querySelector('.ly-cbrow'),jump=$('twin-jump');row.appendChild(jump.closest('label')||jump);row.appendChild($('twin-go'));
 $('ly-speed').onclick=function(){lyPop('speed',!lyPopOpen('speed'))};
 spd.addEventListener('click',function(e){if(e.target.closest('button')){lyPop('speed',false);lySpeedSync()}});
 $('ly-clock').onclick=function(){lyPop('clock',!lyPopOpen('clock'));if(lyPopOpen('clock'))jump.focus()};
 /* Jump keeps its own handler (set by twInstallControls, so it runs first); a time it accepts closes the box */
 $('twin-go').addEventListener('click',function(){if(jump.value&&jump.checkValidity()&&!(window.TWA&&TWA.running&&TWA.running()))lyPop('clock',false)});/* while an agent reads (a look back only) the box stays open for the next date */
 $('simsl').addEventListener('input',lySliderPast);
 lySpeedSync();lyRowSync()}
/* the chip says the selected speed in today's words; while an agent reads, lockClock switches the speed buttons off: so is the chip, with their reason */
function lySpeedSync(){var k=$('ly-speed');if(!k)return;var bs=[].slice.call($('simspd').children),sel=bs.filter(function(b){return b.classList.contains('sel')})[0],
  off=bs.length>0&&bs.every(function(b){return b.disabled}),txt=sel?sel.textContent:'',ti=off?(bs[0].title||'The speed cannot be changed now.'):'Speed of Play';
 if(k.textContent!==txt){k.textContent=txt;if($('ly-clockt'))lyFitTop()}if(k.disabled!==off)k.disabled=off;if(k.title!==ti)k.title=ti;if(off&&lyPopOpen('speed'))lyPop('speed',false)}
function lySliderPast(){var sl=$('simsl'),p=(Math.max(0,Math.min(1,(+sl.value-(+sl.min))/((+sl.max-(+sl.min))||1)))*100).toFixed(2)+'%';if(sl.style.getPropertyValue('--lyp')!==p)sl.style.setProperty('--lyp',p)}
/* on every pass of text: the clock button says the clock shown (the words of #sid without its day number), the chip its speed, the line its past part;
   the marks keep their whole words in a title (their labels are not drawn on the thin line) */
function lyRowSync(){var c=$('ly-clockt');if(!c)return;var s=sidEl.textContent.replace(/^Day [^·]*·\s*/,'');if(c.textContent!==s){var refit=c.textContent.length!==s.length;c.textContent=s;if(refit)lyFitTop()}
 lySpeedSync();lySliderPast();
 [].forEach.call($('simtl').querySelectorAll('.mk'),function(e){var f=e.getAttribute('data-full')||e.textContent;if(f&&!e.title)e.title=f});lyMarkSync()}
/* part d (L2c): the bottom line. From the left: the day and hour (#sid), the sentence fitted (#ly-said; #ct keeps the whole sentence,
   hidden, for the checks), the chip (#ly-chip; red on a fault of the server), the four marks (#ly-marks: today's spans of #tw-legend, moved).
   Only the sentence gives way: whole, else its first whole clause that fits, else nothing; never cut with dots. */
var LYBAR={key:'',cv:null};
function lyBarInstall(){var cap=$('cap'),ct=$('ct');
 var said=document.createElement('span');said.id='ly-said';ct.after(said);
 var chip=document.createElement('button');chip.id='ly-chip';chip.type='button';said.after(chip);
 var mk=document.createElement('span');mk.id='ly-marks';mk.innerHTML='<span class="ly-who">Who speaks:</span>';chip.after(mk);
 [].slice.call($('tw-legend').children).forEach(function(e){mk.appendChild(e)});
 chip.onclick=function(){LYT.open('found',chip)};
 window.addEventListener('resize',lyBarSync);
 lyBarSync()}
/* the chip: the model's words; on a fault the status's first sentence (the whole status in its title) */
function lyChipSync(){var c=$('ly-chip');if(!c)return;var m=LYT.model(),st=LYT.st.text,f=m.fault,
  t=f?(st.split(/(?<=\.)\s/)[0]||st):(m.chip||'Synthetic records'),ti=f?st:'What was found: '+(m.chip||'Synthetic records');
 if(c.textContent!==t)c.textContent=t;if(c.title!==ti)c.title=ti;c.classList.toggle('ly-fault',!!f)}
/* the longest beginning of the sentence that ends a whole clause (". ", "; ", " · ", ", " outside brackets) and fits */
function lyClauses(s){var out=[],re=/(\.)\s|;\s|\s·\s|,\s/g,m;while((m=re.exec(s))){if(/^(first lab test|presumptive|confirmed by the lab)\b/.test(s.slice(m.index+m[0].length)))continue;/* L6b: a result is never cut from its stage */var p=s.slice(0,m.index+(m[1]?1:0)),o=(p.match(/\(/g)||[]).length,c=(p.match(/\)/g)||[]).length;if(o===c&&p.trim()&&!/^\d{1,2} [A-Z][a-z]{2} \d\d:\d\d\.$/.test(p))out.push(p)}return out}/* a time alone ("3 Nov 15:00.") says nothing the clock does not */
function lyTextW(el,txt){var cv=LYBAR.cv||(LYBAR.cv=document.createElement('canvas')),x=cv.getContext('2d'),cs=getComputedStyle(el);
 x.font=cs.fontStyle+' '+cs.fontWeight+' '+cs.fontSize+' '+cs.fontFamily;return Math.ceil(x.measureText(txt).width)+2}
function lyBarSync(){var said=$('ly-said');if(!LYT.on||!said)return;lyChipSync();
 var cap=$('cap'),full=($('ct').textContent||'').trim(),W=cap.clientWidth,key=full+'|'+W+'|'+$('ly-chip').textContent+'|'+innerWidth;if(key===LYBAR.key)return;LYBAR.key=key;
 var cs=getComputedStyle(cap),gap=parseFloat(cs.columnGap)||0,
  room=W-parseFloat(cs.paddingLeft)-parseFloat(cs.paddingRight)-sidEl.offsetWidth-$('ly-chip').offsetWidth-$('ly-marks').offsetWidth-3*gap-4,
  pick='';
 if(full&&lyTextW(said,full)<=room)pick=full;else{var cl=lyClauses(full);for(var i=cl.length-1;i>=0;i--)if(lyTextW(said,cl[i])<=room){pick=cl[i];break}}
 if(said.textContent!==pick)said.textContent=pick;said.hidden=!pick;if(said.title!==full)said.title=full}
var lyText0=text;text=function(t,s){lyText0.apply(this,arguments);if(LYT.on){lyRowSync();lyBarSync()}};
/* a fault can come between two passes of text: the chip follows the status at once */
var lyStatus1=twStatus;twStatus=function(){var r=lyStatus1.apply(this,arguments);if(LYT.on&&$('ly-chip')){LYBAR.key='';lyBarSync()}return r};
/* part e (L3): the strip under the top row, only while a case is open at the clock shown (three tiles and Notices, Ask) or a
   laboratory e-mail waits (one tile). Every figure from LYT.model(). Built as a string on every pass of text, written only when it
   changed (trap 2); then each line takes its long or its short words by measure (never dots). */
var LYSTRIP={h:null};
function lyN(n,one,many){return fmt(n)+' '+(n===1?one:many)}
function lyFig(n,words){return n==null?words+' reading…':'<b>'+fmt(n)+'</b> '+words}/* a figure not read yet is never 0 */
function lyMk(k){var w={rule:['=','= Calculated by rule'],proposal:['?','? Proposed by rule'],agent:['~','~ Proposed by an agent'],person:['!','! Decided by a person']}[k];
 return '<span class="tw-mark '+k+' ly-mks" title="'+w[1]+'" aria-label="'+w[1]+'">'+w[0]+'</span>'}
function lyAlt(){var a=[].slice.call(arguments).filter(function(x,i,all){return x!=null&&all.indexOf(x)===i});/* the alternatives, longest first: the first that fits is shown */
 return a.map(function(x,i){return '<span class="ly-t ly-alt'+(i?'':' ly-on')+'">'+x+'</span>'}).join('')}
function lyTile(id,name,label,cls,body,title){return '<button type="button" id="'+id+'" class="ly-tile'+(cls?' '+cls:'')+'" data-ly-open="'+name+'" aria-pressed="false" title="'+esc(title)+'">'+
 '<span class="ly-lbl">'+esc(label)+'<span class="ly-arr" aria-hidden="true"></span></span>'+body+'</button>'}
function lyStripHTML(m){
 if(m.state==='mail'){var n=m.mail.waiting;
  return lyTile('ly-tile-mail','found','Laboratory e-mail','ly-cta ly-wide',
   '<span class="ly-line"><span class="ly-t ly-strong">Laboratory e-mail waiting: '+fmt(n)+'</span></span>'+
   '<span class="ly-line ly-mut">'+lyAlt('An e-mail is not a lab result until a person has confirmed which sample it is about.','Not a lab result until a person confirms its sample.')+'</span>'+
   lySlot('mail',{caseId:m.caseId,where:'strip'},'span'),
   'Laboratory e-mail waiting: '+n+'. An e-mail is not a lab result until a person has confirmed which sample it is about.')}
 if(m.state!=='case')return '';
 var f=m.found,far=m.far,w=m.waits,h='';
 /* 1. what was found: a lab record, not a calculation (no "=") */
 h+=lyTile('ly-tile-found','found','What was found'+(m.moreCases>0&&f&&f.sample?' · '+f.sample:''),'',
  '<span class="ly-line"><span class="ly-src">Lab record</span>'+(f?lyAlt('<b>'+esc(f.text)+'</b>','<b>'+esc(f.short)+'</b>'):'<span class="ly-t">Reading the lab record…</span>')+'</span>'+
  '<span class="ly-line ly-mut"><span class="ly-t">'+esc(f?f.sure:'')+'</span></span>',f?f.text+'\n'+f.sure:'What was found');
 /* 2. how far: the rule's counts, the notice's packs and customers, one bar in three parts */
 if(far){var groups=['affected','uncertain','suspect'].filter(function(g){return far[g]>0}).map(function(g){return fmt(far[g])+' '+g}).join(', ');
  var tail=' · '+lyFig(far.packs,'packs')+' · '+(far.customers==null?'customers reading…':'<b>'+fmt(far.customers)+'</b> '+(far.customers===1?'customer':'customers'));
  var parts=[['ly-seg-store',far.held,'held in our store','held'],['ly-seg-truck',far.trucks,'on our trucks','on trucks'],['ly-seg-cust',far.atCustomers,'at customers','at customers']],
   known=parts.every(function(p){return p[1]!=null}),tot=known?parts.reduce(function(a,p){return a+p[1]},0):0;
  function leg(i){return parts.map(function(p){return '<span><i class="'+p[0]+'"></i>'+lyFig(p[1],p[i])+'</span>'}).join('')}
  h+=lyTile('ly-tile-far','far','How far','',
   '<span class="ly-line">'+lyMk('rule')+lyAlt('<b>'+fmt(far.lots)+'</b> '+(far.lots===1?'lot':'lots')+(groups?': '+groups:'')+tail,'<b>'+fmt(far.lots)+'</b> '+(far.lots===1?'lot':'lots')+tail)+'</span>'+
   '<span class="ly-bar" role="img" aria-label="Where the packs are">'+(known&&tot>0?parts.filter(function(p){return p[1]>0}).map(function(p){return '<span class="'+p[0]+'" style="flex:'+Math.max(1.5,100*p[1]/tot).toFixed(2)+' 1 0"></span>'}).join(''):'')+'</span>'+
   '<span class="ly-line ly-leg">'+lyAlt(leg(2),leg(3))+'</span>','How far');
 }else h+=lyTile('ly-tile-far','far','How far','','<span class="ly-line"><span class="ly-t">Reading the scope…</span></span>','How far');
 /* 3. waits for you: the call to action; its third line is the Supervisor's place "status" (task L4c) */
 var pr=w?(w.proposals?fmt(w.proposals)+' proposed '+(w.proposals===1?'action':'actions')+' in '+lyN(w.kinds,'kind','kinds'):'No proposed action waits'):'Reading the proposals…';
 h+=lyTile('ly-tile-waits','waits','Waits for you','ly-cta',
  '<span class="ly-line">'+lyMk('proposal')+'<span class="ly-t"><b>'+esc(pr)+'</b></span></span>'+
  (w&&w.line?'<span class="ly-line">'+lyMk('person')+(w.signedBy?lyAlt('<b>'+esc(w.line)+'</b>','<b>'+esc('Signed: '+w.signedBy.step+' by '+w.signedBy.name)+'</b>','<b>'+esc('Scope signed: '+w.signedBy.step)+'</b>'):'<span class="ly-t"><b>'+esc(w.line)+'</b></span>')+'</span>':'<span class="ly-line"></span>')+
  '<span class="ly-line ly-slotrow" id="ly-slot-status">'+lySlotAnswer('status',{caseId:m.caseId,where:'tile'})+'</span>',pr+(w&&w.line?'\n'+w.line:''));
 /* the fourth cell: the two small buttons; another case open at this clock is named */
 h+='<div class="ly-small"><button type="button" id="ly-b-notices" class="ly-sb" data-ly-open="notices" aria-pressed="false">Notices<span class="ly-arr" aria-hidden="true"></span></button>'+
  '<button type="button" id="ly-b-ask" class="ly-sb" data-ly-open="ask" aria-pressed="false">Ask<span class="ly-arr" aria-hidden="true"></span></button>'+
  (m.moreCases>0?'<span id="ly-morecases">'+lyN(m.moreCases,'more case open','more cases open')+'</span>':'')+'</div>';
 return h}
/* each line shows the first of its alternatives (longest first) that fits */
function lyStripFit(){var s=$('ly-strip');if(!s)return;[].forEach.call(s.querySelectorAll('.ly-line'),function(l){var a=l.querySelectorAll('.ly-alt');if(a.length<2)return;
 for(var i=0;i<a.length;i++){for(var k=0;k<a.length;k++)a[k].classList.toggle('ly-on',k===i);if(l.scrollWidth<=l.clientWidth+1)break}})}
function lyStripSync(){var s=$('ly-strip');if(!s)return;var h=lyStripHTML(LYT.model());if(h===LYSTRIP.h)return;LYSTRIP.h=h;
 s.innerHTML=h;s.hidden=!h;s.classList.toggle('ly-one',/id="ly-tile-mail"/.test(h));lyStripFit();lyPressSync();lySlotMounted(s)}
function lyStripInstall(){var s=document.createElement('div');s.id='ly-strip';s.setAttribute('role','group');s.setAttribute('aria-label','The brief');s.hidden=true;
 stage.parentNode.insertBefore(s,stage);
 s.addEventListener('click',function(e){var b=e.target.closest('[data-ly-open]');if(!b)return;var n=b.getAttribute('data-ly-open');if(LYT.sheet===n)LYT.close();else LYT.open(n,b)});/* a second click on the pressed tile closes */
 window.addEventListener('resize',lyStripFit)}
var lyText1=text;text=function(t,s){lyText1.apply(this,arguments);if(LYT.on){lyStripSync();lyPanelSettle()}};
/* part f (L4a): the sheet's shell. #simdrawer stays the element (360 px, its own scroll); it gets a title and a Close; its tab row is
   hidden, not removed. Every way the drawer opens goes through openTab and every way it closes through closeDrawer (the tab row,
   twin-decisions.js's links that click a tab, Follow a lot and its grid, a lot picked anywhere, the address, the alarm and notice
   buttons, today's Close): both are wrapped here, so LYT.sheet, the pressed tile and the title follow the drawer. */
var LYSHEET={found:['alarm','What was found'],far:['alarm','How far'],waits:['alarm','Waits for you'],notices:['not','Notices'],ask:['ask','Ask'],lot:['lot','Follow a lot']};
var LYTAB={not:'notices',ask:'ask',lot:'lot'};
LYT.sheet='';LYT.want='';LYT.opener='';LYT.panelPending=false;LYT.scrolls={};LYT.backFar=false;
/* the name of the alarm pane when code (or ?panel=alarm) asks for it: "waits" while a case is open at the clock shown, else "found" */
function lyAlarmName(){return LYT.model().state==='case'?'waits':'found'}
LYT.open=function(name,from){if(!LYSHEET[name])return;LYT.want=name;LYT.opener=from&&from.id?from.id:'';var was=LYT.sheet;openTab(LYSHEET[name][0]);
 if(was!==name&&name!=='lot')drw.scrollTop=LYT.scrolls[name]||0;/* each sheet where it was left; the first time at its top (a followed lot: follow() scrolls) */
 if(from){var t=$('ly-sheet-title');if(t)t.focus({preventScroll:true})}};
LYT.close=function(){if(drw.classList.contains('on'))closeDrawer();else lySheetSet('')};
/* trap 1: where Space and Enter belong to the focused element (the page's key handler asks this); later tasks add to the list */
var LYKEYLOCAL=['#ly-strip .ly-tile','#ly-strip .ly-sb','#simdrawer','#ly-morebox','#ly-speedbox','#ly-clockbox','#ly-more','#ly-speed','#ly-clock','#ly-chip'];
function lyKeyLocal(el){return !!(el&&el.closest&&el.closest(LYKEYLOCAL.join(',')))}
LYT.keyLocal=lyKeyLocal;
function lySheetSet(name){if(LYT.sheet&&LYT.sheet!==name&&drw.classList.contains('on'))LYT.scrolls[LYT.sheet]=drw.scrollTop;LYT.sheet=name;if(name)drw.setAttribute('data-ly-sheet',name);else drw.removeAttribute('data-ly-sheet');
 var t=$('ly-sheet-title');if(t)t.textContent=name?LYSHEET[name][1]:'';lyPressSync()}
function lyPressSync(){[].forEach.call(document.querySelectorAll('#ly-strip [data-ly-open]'),function(b){var on=String(!!LYT.sheet&&b.getAttribute('data-ly-open')===LYT.sheet);if(b.getAttribute('aria-pressed')!==on)b.setAttribute('aria-pressed',on)});
 var f=$('simfolb');if(f&&LYT.on)f.setAttribute('aria-pressed',String(LYT.sheet==='lot'))}
var lyOpenTab0=openTab;openTab=function(tab){var r=lyOpenTab0.apply(this,arguments);if(!LYT.on)return r;
 var w=LYT.want;LYT.want='';var name=w&&LYSHEET[w]&&LYSHEET[w][0]===tab?w:LYTAB[tab]||
  (LYT.sheet&&LYSHEET[LYT.sheet][0]==='alarm'?LYT.sheet:TW.ready?lyAlarmName():(LYT.panelPending=true,'found'));/* before the first read the state is not known */
 var prev=LYT.sheet;lySheetSet(name);
 /* a lot followed from "How far" has its way back */
 if(name==='lot')lyBack(prev==='far'||(prev==='lot'&&LYT.backFar));else lyBack(false);
 return r};
function lyBack(on){LYT.backFar=!!on;var b=$('ly-back');if(b)b.hidden=!on}
var lyCloseDrawer0=closeDrawer;closeDrawer=function(){if(LYT.on&&LYT.sheet)LYT.scrolls[LYT.sheet]=drw.scrollTop;/* before the drawer hides */
 var r=lyCloseDrawer0.apply(this,arguments);if(!LYT.on)return r;lyBack(false);
 var o=LYT.opener;LYT.opener='';LYT.panelPending=false;lySheetSet('');if(o&&$(o))$(o).focus({preventScroll:true});return r};
/* ?panel=alarm before the first read: once the model has a state, the sheet takes its name (once; a person who closed it meanwhile keeps it closed) */
function lyPanelSettle(){if(!LYT.panelPending||!TW.ready)return;LYT.panelPending=false;if(LYT.sheet&&LYSHEET[LYT.sheet][0]==='alarm')lySheetSet(lyAlarmName())}
function lySheetInstall(){var hd=drw.querySelector('.simdh');if(!hd)return;var d=document.createElement('div');d.id='ly-sheethd';
 d.innerHTML='<h2 id="ly-sheet-title" tabindex="-1"></h2><button type="button" class="btn" id="ly-sheet-close">Close</button>';hd.insertBefore(d,hd.firstChild);
 $('ly-sheet-close').onclick=function(){LYT.close()}}
/* part g (L4b): "What was found" and "How far" each show their part of today's alarm pane, built by today's functions; "Waits for you"
   keeps the rest (task L4c rebuilds it). #simpA stays the container. The elements today's code writes by id (the lots and the grid,
   the shares, the customers, without narrowing, "comes from", what has happened) are MOVED into the sheet that holds them; the one
   string today's text writes into #simasel (twScopeHTML) is split: under the flag it builds only the rule's part (counts, the lists,
   the notes, the trace of affected lots), and the e-mails, the cases with their holds, the agents, "Your decisions" and the proposals
   are built here, by today's builders, into "found" and "waits", each written only when its string changed (trap 2). */
var LYSPLIT=0;/* 1: twScopeHTML builds the rule's part only; 2: the cases without the e-mails and the agents (for "waits") */
var lyG1Inbox0=g1InboxHTML;g1InboxHTML=function(){return LYSPLIT?'':lyG1Inbox0.apply(this,arguments)};
var lyActions0=twActionsHTML;twActionsHTML=function(){return LYSPLIT===1?'':lyActions0.apply(this,arguments)};
var lyCases0=twCasesHTML;twCasesHTML=function(){return LYSPLIT===1?'':lyCases0.apply(this,arguments)};
var lyAgents0=twAgentsHTML;twAgentsHTML=function(){return LYSPLIT===2?'':lyAgents0.apply(this,arguments)};
var lyScope0=twScopeHTML;twScopeHTML=function(){if(!LYT.on)return lyScope0.apply(this,arguments);LYSPLIT=1;try{return lyScope0.apply(this,arguments)}finally{LYSPLIT=0}};
var LYSEC={found:'',waits:'',planned:'',fhead:'',fhist:''};
function lySectionsInstall(){var A=$('simpA');if(!A)return;
 function sec(id){var e=document.createElement('div');e.id=id;e.className='ly-s';A.appendChild(e);return e}
 var sf=sec('ly-s-found'),sa=sec('ly-s-far'),sw=sec('ly-s-waits');
 /* found: (the pane's title, hidden: the sheet's title says it) "comes from" (s6Dom puts #s6door after the title), what has happened, the e-mails and the agents */
 sf.appendChild($('simahd'));if($('s6door'))sf.appendChild($('s6door'));sf.appendChild($('simalog').closest('section'));
 var fh=document.createElement('div');fh.id='ly-found-head';sf.insertBefore(fh,$('simalog').closest('section'));/* L6a: beside today's #s6door and #simalog, which keep their text (hidden) */
 $('simalog').closest('section').classList.add('ly-hist-sec');var hi=document.createElement('div');hi.id='ly-history';$('simalog').after(hi);
 var fm=document.createElement('div');fm.id='ly-found-more';sf.appendChild(fm);
 /* far: the lots (the grid, the shares #s6cnt, the rule's list in #simasel), the customers (#s6call, #s6cold, #s6road, #s6bal), without narrowing (#s6blank) */
 sa.appendChild($('simagrid').closest('section'));['simasecD','simasecCall','simasecClock','simasecBlank','s6blank'].forEach(function(id){if($(id))sa.appendChild($(id))});
 var wb=document.createElement('div');wb.id='ly-waits-body';sw.appendChild(wb);
 /* the way back from a lot followed from "How far" */
 var bk=document.createElement('p');bk.id='ly-back';bk.hidden=true;bk.innerHTML='<button type="button" class="btn">‹ Back to How far</button>';$('simpL').insertBefore(bk,$('simpL').firstChild);
 bk.querySelector('button').onclick=function(){if(LYT.farPin!=null)LYT.scrolls.far=LYT.farPin;LYT.open('far',{id:''})}}
function lySectionsSync(){var fm=$('ly-found-more'),wb=$('ly-waits-body');if(!fm||!TW.ready)return;var f='',w='',cs=TW.cases||[],m=LYT.model(),cid=m.caseId;
 if(TW.run){f+=lySlot('mail',{caseId:cid,where:'sheet'})+((G1.inbox||[]).length?lyG1Inbox0():'');/* the place "mail", then the e-mails; with none, nothing */
  cs.forEach(function(c){f+=(cs.length>1?'<h4 class="ly-caseh">Case '+esc(c.case_id)+'</h4>':'')+lyAgentsLinesHTML(c.case_id)});/* L6c: one line per agent; the full text in the reader */
  w=lyWaitsHTML(cs,cid)}
 else if(TW.scope)f+='<p>This reference file is read-only. No hold is placed here.</p>';/* the history with an alarm: no case, so in "found" */
 lyFoundSync();var ch=false;if(f!==LYSEC.found){LYSEC.found=f;fm.innerHTML=f;ch=true;lySlotMounted(fm)}lyAgentCut(fm);lyReaderSync();lyFarSync();if(w!==LYSEC.waits){LYSEC.waits=w;wb.innerHTML=w;ch=true;lySlotMounted(wb)}lyKindsSync();/* the ticks, the open lists and Approve's count: after a write, and on every pass (it writes only a difference) */
 var np=TW.run?lySlot('planned',{caseId:cid,where:'sheet'}):'',nt=$('ly-notices-top');if(nt&&np!==LYSEC.planned){LYSEC.planned=np;nt.innerHTML=np;lySlotMounted(nt)}
 if(ch&&window.TWD)TWD.mounted()}/* what a person typed in Your decisions is put back, as after today's write of the panel */
/* "Waits for you": [sup-head] · the rule's proposals (#ly-kinds; their grouping by kind is task L5a) · [steps] · "Your decisions" once ·
   [after-sign] · the holds of the case and the recorded decisions · Other decisions · [docs] · [log]. The parts of today's
   twActionsHTML are taken at its fixed headings (recorded decisions, proposed actions, other decisions); the holds are today's lines of twCasesHTML. */
function lyWaitsHTML(cs,cid){var a=lyActions0(),i1=a.indexOf('<h4>Proposed actions</h4>'),i2=a.indexOf('<details><summary>Other decisions</summary>');
 var other=i2>=0?a.slice(i2):a,ctx={caseId:cid,where:'sheet'},kinds=lyKinds();/* L5a: the proposals by kind (lyKindsHTML) and the recorded decisions by lyDecisionLine replace today's cards and lines */
 var pl=lySlotAnswer('planned',ctx),h=lySlot('sup-head',ctx)+(pl?'<p class="ly-planned-link"><a href="#" data-ly-go="notices">Planned actions: see Notices</a></p>':'');
 if(!cs.length)h+='<p>No case at this clock.</p>';
 if(cs.length||kinds.length)h+='<h4>Proposed by the rule at the alarm</h4><p class="ly-kinds-note">Nothing below writes to a system until a person confirms.</p>'+(kinds.length&&TW.cursor&&TW.as_of&&TW.as_of<TW.cursor?'<p class="ly-kinds-back" role="status">'+esc(lyActWhy())+'</p>':'')+'<div id="ly-kinds">'+lyKindsHTML(kinds)+'</div>';
 var decided=lyDecidedHTML();
 var steps=!!LYSLOTS.steps;h+=lySlot('steps',ctx);/* the contract: today's "Your decisions" only until a script registers the place "steps" */
 cs.forEach(function(c){h+=(!steps&&window.TWD?TWD.blockHTML(c):'')+(c.case_id===cid?lySlot('after-sign',ctx):'')});/* "Your decisions": its five steps and its signature, once */
 cs.forEach(function(c){h+='<section class="twin-case ly-holds">'+(cs.length>1?'<h4>Case '+esc(c.case_id)+'</h4>':'')+lyHoldsHTML(c)+'</section>'});
 return h+decided+other+lySlot('docs',ctx)+lySlot('log',ctx)}
/* the holds of a case: the same lines as today's twCasesHTML */
function lyHoldsHTML(c){var holds=c.holds||[];
 return '<p><span class="tw-mark rule">= Calculated by rule</span> Own stock is held at once. Each lot below shows whether a person has confirmed or released it.</p>'+
  (holds.length?'<p>'+holds.length+' lots have a hold record in the mock stock system.</p><details><summary>Held lots and recorded packs</summary>'+
   holds.map(function(h){return '<p>'+esc(h.lot_id)+' · '+esc(h.packs)+' packs · '+esc(h.status)+' · '+esc(h.confirmation)+' · '+esc(twTime(h.t_recorded))+'</p>'}).join('')+'</details>':
   '<p>No eligible cold-store stock is recorded at this clock.</p>')+
  '<p class="sub">Held and blocked stock stays here. Production runs until a person confirms a stop. No notice is sent.</p>'}
var lyText2=text;text=function(t,s){lyText2.apply(this,arguments);if(LYT.on)lySectionsSync()};
/* part h (L4c): the places the layout gives to the Supervisor (TWIN.slot) and the reader (TWIN.lib.reader).
   A script registers fn(ctx) for a place; the page calls it when it builds that part, puts the answer in <div id="ly-slot-NAME">
   (the place "check": <div class="ly-slot-check" data-run="...">), counts it in the part's "has it changed" test, and after writing
   calls mounted(name, element). '' draws nothing. A function that throws draws nothing, with one console.warn per place.
   TWIN.slot exists without the flag too (nothing is drawn then). twin-agents.js and twin-decisions.js load before TWIN exists:
   they register later (on DOMContentLoaded), or push [name, fn, mounted] to window.TWIN_SLOTS before, which is read here. */
var LYSLOTS={},LYSLOTNAMES=['status','sup-head','mail','steps','after-sign','log','docs','planned','check'],LYSLOTWARN={};
TW.slot=function(name,fn,mounted){if(LYSLOTNAMES.indexOf(name)<0){console.warn('TWIN.slot: no place named '+name);return false}
 if(typeof fn!=='function'){delete LYSLOTS[name];TW.lib.redraw();return true}/* the page no longer redraws every frame (#88 A): say it */LYSLOTS[name]={fn:fn,mounted:typeof mounted==='function'?mounted:null};TW.lib.redraw();return true};
(window.TWIN_SLOTS||[]).forEach(function(a){TW.slot(a[0],a[1],a[2])});window.TWIN_SLOTS={push:function(a){TW.slot(a[0],a[1],a[2])}};
function lySlotAnswer(name,ctx){var s=LYSLOTS[name];if(!LYT.on||!s)return '';
 try{var h=s.fn(ctx);return typeof h==='string'?h:''}catch(e){if(!LYSLOTWARN[name]){LYSLOTWARN[name]=1;console.warn('TWIN.slot '+name+': '+e)}return ''}}
/* ids stay single: the place "mail" is drawn twice (the sheet and the strip's tile): the strip's is #ly-slot-mail-strip */
function lySlot(name,ctx,tag,run){var h=lySlotAnswer(name,ctx);if(!h)return '';tag=tag||'div';
 return name==='check'?'<'+tag+' class="ly-slot-check" data-run="'+esc(run)+'">'+h+'</'+tag+'>':'<'+tag+' id="ly-slot-'+name+(name==='mail'&&ctx&&ctx.where==='strip'?'-strip':'')+'" class="ly-slot">'+h+'</'+tag+'>'}
/* after a part was written: each registered place in it is told, once per write */
function lySlotMounted(root){LYSLOTNAMES.forEach(function(n){var s=LYSLOTS[n];if(!s||!s.mounted)return;
 [].forEach.call(root.querySelectorAll(n==='check'?'.ly-slot-check':n==='mail'?'#ly-slot-mail,#ly-slot-mail-strip':'#ly-slot-'+n),function(el){try{s.mounted(n,el)}catch(e){if(!LYSLOTWARN['m'+n]){LYSLOTWARN['m'+n]=1;console.warn('TWIN.slot '+n+' (mounted): '+e)}}})})}
/* the reader: an agent's full text, later a document of the procedure; over the map, left of the sheet, as high as the map, at most
   720 px wide; the map does not move. The html is the CALLER's: trusted page code that escapes every text from the records or a
   document before it builds it (TWIN.lib.esc). The title is set as text. Without the flag it does nothing and answers false. */
TW.lib.reader=function(o){var r=$('ly-reader');if(!LYT.on||!r)return false;
 if(!o){if(!r.hidden){r.hidden=true;$('ly-reader-body').innerHTML='';var b=LYT.readerFrom;LYT.readerFrom=null;if(b&&document.contains(b))b.focus({preventScroll:true})}return true}
 LYT.readerFrom=document.activeElement&&document.activeElement!==document.body?document.activeElement:null;
 $('ly-reader-title').textContent=String(o.title||'');$('ly-reader-body').innerHTML=String(o.html||'');$('ly-reader-body').scrollTop=0;r.hidden=false;$('ly-reader-close').focus({preventScroll:true});return true};
function lyReaderInstall(){var r=document.createElement('section');r.id='ly-reader';r.hidden=true;r.setAttribute('role','dialog');r.setAttribute('aria-labelledby','ly-reader-title');
 r.innerHTML='<div id="ly-reader-hd"><h2 id="ly-reader-title"></h2><button type="button" class="btn" id="ly-reader-close">Close</button></div><div id="ly-reader-body"></div>';
 stage.appendChild(r);$('ly-reader-close').onclick=function(){TW.lib.reader(null)};
 var top=document.createElement('div');top.id='ly-notices-top';$('simpN').parentNode.insertBefore(top,$('simpN'));/* the place "planned", above the notice's drafts */
 document.addEventListener('click',function(e){var a=e.target.closest&&e.target.closest('[data-ly-go]');if(a){e.preventDefault();LYT.open(a.getAttribute('data-ly-go'),a)}})}
LYKEYLOCAL.push('#ly-reader');
/* part i (L5a): "Waits for you": the rule's proposals, one line per kind (#ly-kinds), each with its targets behind a click (a tick per
   target, all ticked at first: the owner's answer 1) and one Approve; and a recorded decision's line, lyDecisionLine (TWIN.lib.decisionLine).
   Generic: the kinds are the actions of the open rows of the read `proposals`; a kind the page does not know reads by twActionLabel and
   works like the others. Every figure comes from a read the page already has: proposals, scope (groups), cases (holds), notice (S6.n.lots:
   line, state, packs in our store, product), plant (twPlant.equipment: the machine of a line). A figure that is not there is left out.
   Trap 2: the strings hold no state. The ticks and the open lists live in LYK (keyed by proposal id, by list) and are put on the elements
   after every write, on every pass and on every click (lyKindsSync), so a rewrite of the sheet or a step of the clock keeps them. */
var LYK={tick:{},open:{}};/* tick[proposal_id]=false: unticked by a person (absent: ticked); open[key]=true: that list is shown */
var LYKORDER=['start-investigation','stop','confirm-hold','swab','block'];/* the sample's order; kinds the page does not know come last, in the read's order */
function lyUniq(a){return a.filter(function(x,i){return a.indexOf(x)===i})}
function lyAnd(a){return a.length<2?a.join(''):a.slice(0,-1).join(', ')+' and '+a[a.length-1]}
function lyCap(s){return s?s.charAt(0).toUpperCase()+s.slice(1):s}
function lyOpenRows(){return TW.run?(TW.proposals||[]).filter(function(p){return p&&!p.retired_at}):[]}
function lyKindRows(k){return lyOpenRows().filter(function(p){return String(p.action)===k})}
function lyKinds(){var by={},order=[],ids={};
 lyOpenRows().forEach(function(p){var k=String(p.action);if(!by[k]){by[k]=[];order.push(k)}by[k].push(p);ids[p.proposal_id]=1});
 order.sort(function(a,b){var x=LYKORDER.indexOf(a),y=LYKORDER.indexOf(b);return (x<0?99:x)-(y<0?99:y)});/* stable: unknown kinds keep the read's order */
 Object.keys(LYK.tick).forEach(function(id){if(!ids[id])delete LYK.tick[id]});/* a proposal gone from the read drops out */
 return order.map(function(k){return {kind:k,rows:by[k].slice().sort(function(a,b){return String(a.target).localeCompare(String(b.target))})}})}
/* what the page knows of a target, from its reads */
function lyNLot(id){var l=S6.n&&S6.n.lots||[];for(var i=0;i<l.length;i++)if(l[i].lot_id===id)return l[i];return null}
function lyGrp(id){var g=TW.scope&&TW.scope.groups&&TW.scope.groups[id];return g&&g.g&&g.g!=='clear'?g.g:null}
function lyOnLine(line){var at=TW.as_of||'';/* the machines of a line: the plant read's equipment master, the rows in force at the clock */
 return ((twPlant&&twPlant.equipment)||[]).filter(function(e){return e.line_id===line&&(!at||!e.valid_from||e.valid_from<=at)&&(!at||!e.valid_to||e.valid_to>at)}).map(function(e){return e.machine_id})}
function lyMachine(id){var m=/^(SL|GR)-(\d+)$/.exec(id||'');return m?(m[1]==='SL'?'slicer '+m[2]:'the grater of line '+m[2]):''}
function lyTarget(t){t=String(t==null?'':t);var m=/^LN-(\d+)$/.exec(t);
 if(m){var w=lyUniq(lyOnLine(t).map(function(x){return /^SL-/.test(x)?'slicer':/^GR-/.test(x)?'grater':''}).filter(Boolean));return 'line '+m[1]+(w.length?' ('+w.join(', ')+')':'')}
 m=/^HALL-([A-Z])$/.exec(t);if(m)return 'hall '+m[1];return lyMachine(t)||t}
function lyPackingOn(line){return S6.n&&S6.n.lots?S6.n.lots.filter(function(l){return l.line_id===line&&l.state==='packing'}).map(function(l){return l.lot_id}):null}/* null: the notice is not read */
function lyIsLot(t){return !!(lyGrp(t)||lyNLot(t)||(LIDX&&LIDX[t]!=null))}
function lyNoun(P){var t=P.map(function(p){return String(p.target)});
 return t.every(lyIsLot)?['lot','lots']:t.every(function(x){return /^LN-\d+$/.test(x)})?['line','lines']:t.every(function(x){return /^(SL|GR)-\d+$/.test(x)})?['machine','machines']:['target','targets']}
/* the words of a kind: its title (with the count in .ly-kind-n), its one sentence, the noun of its list, whether the read's shared reason is said in the line */
function lyKindText(K){var k=K.kind,P=K.rows,n=P.length,one=n===1,p0=P[0],reasons=lyUniq(P.map(function(p){return String(p.reason||'')})),same=reasons.length===1?reasons[0]:'',
  N='<span class="ly-kind-n" data-n="'+n+'">'+fmt(n)+'</span>',Nq='<span class="ly-kind-n" data-n="'+n+'"></span>',o={noun:lyNoun(P),s:[],sayWhy:one};
 var names=P.map(function(p){return lyTarget(p.target)});o.touch='';/* touch: what the kind touches, in one sentence (the box of task L5b says it for the ticked targets) */
 if(k==='start-investigation'){o.t=Nq+'Start the investigation';if(one)o.s.push('Case '+esc(p0.target)+'.');o.touch=(one?'Case ':'Cases ')+esc(lyAnd(P.map(function(p){return String(p.target)})))+'.'}
 else if(k==='stop'){o.t=Nq+'Stop production: '+esc(lyAnd(P.map(function(p){return lyTarget(p.target)})));
  var pk=P.map(function(p){return lyPackingOn(p.target)});
  if(pk.every(function(x){return x!=null})){var busy=P.filter(function(p,i){return pk[i].length});
   if(busy.length===n)o.s.push(one?'It is packing a lot of this list now ('+esc(pk[0].join(', '))+').':'Each is packing a lot of this list now.');
   else if(busy.length)o.s.push(esc(lyCap(lyAnd(busy.map(function(p){return lyTarget(p.target)}))))+(busy.length===1?' is':' are')+' packing a lot of this list now.')}
  o.touch=esc(lyCap(lyAnd(names)))+'.'+(o.s.length?' '+o.s[0]:'')}
 else if(k==='confirm-hold'){var hs=[];(TW.cases||[]).forEach(function(c){(c.holds||[]).forEach(function(h){hs.push(h)})});
  var mine=P.map(function(p){return hs.filter(function(h){return h.lot_id===p.target})}),packs=mine.every(function(x){return x.length&&x.every(function(h){return typeof h.packs==='number'})})?
   mine.reduce(function(a,x){return a+x.reduce(function(b,h){return b+h.packs},0)},0):null,all=[].concat.apply([],mine);
  o.t=(one?Nq+'Keep our lot '+esc(p0.target)+' held':'Keep our '+N+' lots held')+' in the cold store'+(packs!=null?' ('+fmt(packs)+' packs)':'');
  if(all.length){var at=lyUniq(all.map(function(h){return h.placed_at}).filter(Boolean));
   o.s.push('Held by rule'+(at.length?' at '+esc(at.map(twTime).join(', ')):'')+(all.some(function(h){return /awaiting/.test(h.confirmation||'')})?', waiting for a person to confirm':'')+'.')}
  o.touch=(packs!=null?fmt(packs)+' packs in our cold store. ':'')+(o.s.length?o.s[0]:'')}
 else if(k==='swab'){o.t=Nq+(one?'Take a new swab of ':'Take new swabs of ')+esc(lyAnd(names));o.touch=esc(lyCap(lyAnd(names)))+'.'}
 else if(k==='block'){var gs=['affected','uncertain','suspect'].map(function(g){return [g,P.filter(function(p){return lyGrp(p.target)===g}).length]}).filter(function(x){return x[1]});
  o.t=(one?Nq+'Block lot '+esc(p0.target)+(gs.length?' ('+gs[0][0]+')':''):'Block '+N+' lots'+(gs.length?': '+gs.map(function(x){return '<span class="ly-g-'+x[0]+'">'+fmt(x[1])+' '+x[0]+'</span>'}).join(', '):''));
  var ls=P.map(function(p){return lyNLot(p.target)});
  if(ls.every(Boolean)){var left=ls.reduce(function(a,l){return a+(l.packs_in_cold_store||0)},0),packing=ls.filter(function(l){return l.state==='packing'}).length,
    shipped=ls.filter(function(l){return l.state!=='packing'&&l.packs_despatched>0&&!l.packs_in_cold_store}).length,parts=[];
   if(shipped)parts.push(lyN(shipped,'lot','lots')+' shipped');if(packing)parts.push(fmt(packing)+' still being packed');
   o.s.push(left===0?lyCap((one?'none of its packs':'none of their packs')+' is left in our store'+(parts.length?': '+parts.join(', '):''))+'.':fmt(left)+' of '+(one?'its':'their')+' packs are still in our store.')}
  var split=gs.map(function(x){return fmt(x[1])+' '+x[0]}).join(', ');o.touch=split?split+(o.s.length?'; '+o.s[0].charAt(0).toLowerCase()+o.s[0].slice(1):'.'):(o.s[0]||'')}
 else{o.t=(one?Nq+esc(twActionLabel(k))+': '+esc(lyTarget(p0.target)):esc(twActionLabel(k))+': '+N+' '+o.noun[1]);o.sayWhy=true;o.touch=esc(lyCap(lyAnd(names)))+'.'}/* a kind the page does not know */
 if(o.sayWhy&&same)o.s.push(esc(same));
 if(one)o.s.push('<span class="ly-kind-at">Proposed '+esc(twTime(p0.proposed_at))+'.</span>');
 o.same=same;return o}
/* a lot's group from the scope read, as a mark: only the three known groups (a value of the records goes into a class name) */
function lyGrpTag(g){return g==='affected'||g==='uncertain'||g==='suspect'?' <span class="ly-g-'+g+'">'+g+'</span>':''}
function lyKindRowHTML(k,p,why){var t=String(p.target),g=lyGrp(t),nl=lyNLot(t),plain=lyTarget(t),sub=[];
 if(lyIsLot(t)){if(nl&&nl.product)sub.push(esc(nl.product))}
 if(/^LN-\d+$/.test(t)){var pk=lyPackingOn(t);if(pk&&pk.length)sub.push('now packing '+esc(pk.join(', ')))}
 if(k==='confirm-hold'){var ps=0,hit=false;(TW.cases||[]).forEach(function(c){(c.holds||[]).forEach(function(h){if(h.lot_id===t&&typeof h.packs==='number'){ps+=h.packs;hit=true}})});if(hit)sub.push(fmt(ps)+' packs held in our cold store')}
 return '<label class="ly-krow"><input type="checkbox" class="ly-tick" data-proposal="'+esc(p.proposal_id)+'" data-target="'+esc(t)+'" checked>'+
  '<span class="ly-kr-m"><b>'+esc(plain)+'</b>'+lyGrpTag(g)+'</span><span class="ly-kr-at">'+esc(twTime(p.proposed_at))+'</span>'+
  (sub.length?'<span class="ly-kr-sub">'+sub.join(' · ')+'</span>':'')+(why?'<span class="ly-kr-why">'+esc(p.reason||'')+'</span>':'')+'</label>'}
function lyKindsHTML(kinds){if(!kinds.length)return '<p class="ly-kinds-none">No proposed action waits.</p>';
 return kinds.map(function(K,i){var k=K.kind,P=K.rows,n=P.length,o=lyKindText(K),key='kind|'+k,id='ly-kl-'+i,list='';
  if(n>1){var show='Show the '+fmt(n)+' '+o.noun[1],hide='Hide the '+fmt(n)+' '+o.noun[1];
   list='<button type="button" class="ly-kind-toggle" data-ly-list="'+esc(key)+'" aria-expanded="false" aria-controls="'+id+'" data-show="'+esc(show)+'" data-hide="'+esc(hide)+'">'+esc(show)+'</button>'+
    '<div class="ly-kind-list" id="'+id+'" hidden>'+(o.same&&!o.sayWhy?'<p class="ly-kl-why">'+esc(o.same)+'</p>':'')+P.map(function(p){return lyKindRowHTML(k,p,!o.same)}).join('')+'</div>'}
  return '<div class="ly-kind" data-kind="'+esc(k)+'"><div class="ly-kind-hd"><span class="tw-mark proposal">? Proposed by rule</span>'+
   '<button type="button" class="btn ly-kind-approve" data-kind="'+esc(k)+'">Approve</button></div>'+
   '<p class="ly-kind-t">'+o.t+'</p>'+(o.s.length?'<p class="ly-kind-s">'+o.s.join(' ')+'</p>':'')+list+'<p class="ly-kind-msg" role="status"></p></div>'}).join('')}
/* the run's clock is the only time a decision is made at (twin-decisions.js lookingBack) */
function lyCanAct(){return !!(TW.run&&TW.ready&&TW.as_of&&!(TW.cursor&&TW.as_of<TW.cursor))}
function lyTicked(k){return lyKindRows(k).filter(function(p){return LYK.tick[p.proposal_id]!==false})}
function lyKindsSync(){var root=$('ly-waits-body');if(!LYT.on||!root)return;
 [].forEach.call(root.querySelectorAll('input.ly-tick'),function(c){var on=LYK.tick[c.getAttribute('data-proposal')]!==false;if(c.checked!==on)c.checked=on});
 [].forEach.call(root.querySelectorAll('[data-ly-list]'),function(b){var on=!!LYK.open[b.getAttribute('data-ly-list')],l=$(b.getAttribute('aria-controls')),tx=b.getAttribute(on?'data-hide':'data-show');
  if(b.getAttribute('aria-expanded')!==String(on))b.setAttribute('aria-expanded',String(on));if(tx&&b.textContent!==tx)b.textContent=tx;if(l&&l.hidden===on)l.hidden=!on});
 var act=lyCanAct(),why=lyActWhy(),busy=LYAPP.running||!!TW.deciding,seen={};
 [].forEach.call(root.querySelectorAll('.ly-kind'),function(e){var b=e.querySelector('.ly-kind-approve');if(!b)return;var k=e.getAttribute('data-kind'),n=lyKindRows(k).length,t=lyTicked(k).length;seen[k]=1;
  var tx=n<2?'Approve':t===n?'Approve '+fmt(n):'Approve '+fmt(t)+' of '+fmt(n),off=!act||t===0||busy,
   ti=!act?why:busy?'A decision is being recorded.':t===0?'Tick at least one to approve.':'Approve: the next box shows what you approve and asks your name and role.';
  if(b.textContent!==tx)b.textContent=tx;if(b.disabled!==off)b.disabled=off;if(b.title!==ti)b.title=ti;
  var m=e.querySelector('.ly-kind-msg'),mh=LYAPP.msg[k]||'';if(m&&(m.__lyh||'')!==mh){m.innerHTML=mh;m.__lyh=mh}});/* compared with the last string written, not innerHTML (a quote mark reads back changed) */
 Object.keys(LYAPP.msg).forEach(function(k){if(!seen[k]&&TW.ready&&!TW.busy&&!LYAPP.running)delete LYAPP.msg[k]})}/* the kind is gone: so is its message */
/* why Approve is off: the history; looking at an earlier hour than the run's clock (the server records a decision only at its clock); reading */
function lyActWhy(){if(!TW.run)return 'The history is read only: no decision is recorded here.';
 if(TW.cursor&&TW.as_of&&TW.as_of<TW.cursor)return 'You are looking at an earlier hour: decisions are recorded at the run’s clock, '+twTime(TW.cursor)+'.';
 return lyCanAct()?'':'Reading the records…'}
function lyKindApprove(k,from){var ps=lyTicked(k);if(!LYT.on||!ps.length||!lyCanAct()||LYAPP.running||TW.busy||TW.deciding)return;lyApproveOpen(k,ps,from)}
document.addEventListener('change',function(e){var c=e.target;if(!LYT.on||!c||!c.matches||!c.matches('#ly-waits-body input.ly-tick'))return;
 var id=c.getAttribute('data-proposal');if(c.checked)delete LYK.tick[id];else LYK.tick[id]=false;lyKindsSync()});
document.addEventListener('click',function(e){if(!LYT.on||!e.target.closest)return;var b=e.target.closest('#ly-waits-body [data-ly-list]');
 if(b){var key=b.getAttribute('data-ly-list');if(LYK.open[key])delete LYK.open[key];else LYK.open[key]=true;lyKindsSync();return}
 b=e.target.closest('#ly-waits-body .ly-kind-approve');if(b&&!b.disabled)lyKindApprove(b.getAttribute('data-kind'),b)});
/* part i2 (L5b): Approve. The box #ly-approve (decision 6): before the name and the role it says the kind, the count, what the ticked targets
   touch, their list and "Nothing is sent…". lyApprove(kind) is the loop: it holds TW.deciding and the clock (no read, no step of the clock:
   twPump waits) for all of its work, sends ONE POST /api/actions per ticked target IN TURN, each built exactly as twConfirmDecision builds
   today's (same body, same headers, its own request_id in today's style), and reads the records ONCE at the end, as today after a decision.
   Point 6: a refusal (4xx, the server's sentence) is noted and the loop goes on; a network failure or a 5xx stops it. The message under the
   kind (LYAPP.msg[kind]) is block state, put on the element by lyKindsSync, so the rewrite after the read keeps it. Today's box and
   twAskDecision stay for "Other decisions" and for today's layout. */
var LYAPP={running:false,msg:{},kind:'',rows:[],from:null};
var LYKNAME={'start-investigation':'Start the investigation',stop:'Stop production','confirm-hold':'Keep our lots held in the cold store',swab:'Take a new swab',block:'Block lots in the stock system'};
var lyPump0=twPump;twPump=function(){if(LYAPP.running)return Promise.resolve();return lyPump0.apply(this,arguments)};/* the clock and the reads wait for the loop */
function lyApproveInstall(){var d=document.createElement('dialog');d.id='ly-approve';d.setAttribute('aria-labelledby','ly-approve-title');
 d.innerHTML='<form id="ly-approve-form" novalidate autocomplete="off"><h3 id="ly-approve-title">Approve</h3><div id="ly-approve-what"></div>'+
  '<label class="ly-ap-in">Your name <input id="ly-approve-name" required maxlength="120"></label><label class="ly-ap-in">Your role <input id="ly-approve-role" required maxlength="100"></label>'+
  '<p id="ly-approve-error" role="alert"></p><p id="ly-approve-progress" role="status"></p>'+
  '<div class="ly-ap-btns"><button class="btn" id="ly-approve-ok" type="submit">Approve</button><button class="btn" id="ly-approve-cancel" type="button">Cancel</button></div></form>';
 document.body.appendChild(d);
 $('ly-approve-form').onsubmit=function(e){e.preventDefault();lyApprove(LYAPP.kind)};
 $('ly-approve-cancel').onclick=function(){if(!LYAPP.running)d.close()};
 d.addEventListener('cancel',function(e){if(LYAPP.running)e.preventDefault()});/* Esc in a field: the dialog's own cancel; never while it records */
 d.addEventListener('close',function(){var f=LYAPP.from;LYAPP.from=null;if(!LYAPP.running)LYAPP.rows=[];
  var b=f&&document.contains(f)&&!f.disabled?f:null;if(!b)[].forEach.call(document.querySelectorAll('#ly-kinds .ly-kind'),function(e){if(!b&&e.getAttribute('data-kind')===LYAPP.kind)b=e.querySelector('.ly-kind-approve')});
  if(!b||b.disabled)b=$('ly-sheet-title');if(b)b.focus({preventScroll:true})})}
LYKEYLOCAL.push('#ly-approve');
/* what the box says before the name and the role: for the ticked targets only */
function lyApproveWhatHTML(k,ps){var all=lyKindRows(k).length,n=ps.length,o=lyKindText({kind:k,rows:ps}),noun=o.noun[n===1?0:1],
  reasons=lyUniq(ps.map(function(p){return String(p.reason||'')})),same=reasons.length===1?reasons[0]:'';
 return '<p class="ly-ap-kind"><span class="tw-mark proposal">? Proposed by rule</span> <b>'+esc(LYKNAME[k]||twActionLabel(k))+'</b></p>'+
  '<p class="ly-ap-count" data-n="'+n+'" data-of="'+all+'">'+(n===all?fmt(n)+' '+noun:fmt(n)+' of '+fmt(all)+' '+o.noun[all===1?0:1])+'</p>'+
  (o.touch?'<p class="ly-ap-touch">'+o.touch+'</p>':'')+(same?'<p class="ly-ap-why">'+esc(same)+'</p>':'')+
  '<ul class="ly-ap-list">'+ps.map(function(p){var t=String(p.target),g=lyGrp(t),nl=lyNLot(t),sub=[];if(nl&&nl.product)sub.push(esc(nl.product));
   if(/^LN-\d+$/.test(t)){var pk=lyPackingOn(t);if(pk&&pk.length)sub.push('now packing '+esc(pk.join(', ')))}
   return '<li data-target="'+esc(t)+'"><b>'+esc(lyTarget(t))+'</b>'+lyGrpTag(g)+(sub.length?' · '+sub.join(' · '):'')+(same?'':'<br><span class="ly-ap-rwhy">'+esc(p.reason||'')+'</span>')+'</li>'}).join('')+'</ul>'+
  (n<all?'<p class="ly-ap-left">'+fmt(all-n)+' not ticked '+(all-n===1?'stays':'stay')+' proposed.</p>':'')+
  '<p class="ly-ap-note"><b>Nothing is sent to a customer or an authority by this approval.</b></p>'}
function lyApproveOpen(k,ps,from){var d=$('ly-approve');if(!d)return;setPlay(false);
 LYAPP.kind=k;LYAPP.rows=ps.slice();LYAPP.from=from||null;
 $('ly-approve-title').textContent='Approve';
 $('ly-approve-what').innerHTML=lyApproveWhatHTML(k,ps);
 $('ly-approve-name').value='';twRoleField('ly-approve-role',k==='start-investigation'?twRoleWords('propose_start'):null);/* as today's box: empty each time; #122: the start takes a role of AP-01's list */
 $('ly-approve-error').textContent='';$('ly-approve-progress').textContent='';lyApproveButtons(false);
 d.showModal();$('ly-approve-name').focus()}
function lyApproveButtons(busy){var n=LYAPP.rows.length;$('ly-approve-ok').textContent='Approve '+fmt(n);$('ly-approve-ok').disabled=busy;$('ly-approve-cancel').disabled=busy;
 $('ly-approve-name').disabled=busy;$('ly-approve-role').disabled=busy}
/* one decision, the call of twConfirmDecision: {run, as_of, action, target, name, role, proposal_id}, then request_id (its own per approval) */
async function lyApproveCall(p,name,role,stamp){var args={run:TW.run,as_of:TW.as_of,action:p.action,target:p.target,name:name,role:role};
 if(p.proposal_id)args.proposal_id=p.proposal_id;
 var digest=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(JSON.stringify(args)+'#'+stamp));
 args.request_id='person-'+Array.from(new Uint8Array(digest)).map(function(x){return x.toString(16).padStart(2,'0')}).join('').slice(0,40);
 var response;try{response=await fetch('/api/actions',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(args)})}catch(e){return {stop:true}}/* no answer */
 var body=null;try{body=await response.json()}catch(e){}
 if(response.ok&&body)return {ok:true};
 if(response.status>=400&&response.status<500)return {refused:(body&&body.error)||('HTTP '+response.status)};
 return {stop:true}}/* a 5xx, or an answer that cannot be read */
async function lyApprove(k){var d=$('ly-approve');if(!LYT.on||!d||!d.open||LYAPP.running||k!==LYAPP.kind)return;
 var name=$('ly-approve-name').value.trim(),role=$('ly-approve-role').value.trim(),miss=[!name?'your name':'',!role?'your role':''].filter(Boolean);
 if(miss.length){$('ly-approve-error').textContent='Give '+miss.join(' and ')+'. Nothing was sent.';$(!name?'ly-approve-name':'ly-approve-role').focus();return}
 if(!lyCanAct()||TW.busy||TW.deciding){$('ly-approve-error').textContent=lyActWhy()||'The records are being read. Try again in a moment.';return}
 var ps=LYAPP.rows.slice(),n=ps.length,done=0,refused=[],stopped=false,stamp=Date.now().toString(36)+Math.random().toString(36).slice(2,8);
 LYAPP.running=true;TW.deciding=true;setPlay(false);delete LYAPP.msg[k];$('ly-approve-error').textContent='';lyApproveButtons(true);lyKindsSync();
 try{for(var i=0;i<n;i++){$('ly-approve-progress').textContent='Recording '+fmt(i+1)+' of '+fmt(n)+'…';
   var r=await lyApproveCall(ps[i],name,role,stamp);
   if(r.ok)done++;else if(r.refused!=null)refused.push([ps[i].target,r.refused]);else{stopped=true;break}}
 }finally{LYAPP.running=false;TW.deciding=false}
 var left=n-done-refused.length,msg='';
 if(stopped)msg=fmt(done)+' of '+fmt(n)+' recorded, then the connection failed.'+(refused.length?' Not recorded: '+lyRefusedHTML(refused)+'.':'')+' The other '+fmt(left)+' '+(left===1?'is':'are')+' still proposed.';
 else if(refused.length)msg=fmt(done)+' of '+fmt(n)+' recorded. Not recorded: '+lyRefusedHTML(refused)+'.';
 if(msg)LYAPP.msg[k]=msg;
 d.close();lyKindsSync();
 twWanted=T;await twPump()}/* the one read at the end, as today after a decision */
function lyRefusedHTML(rf){return rf.map(function(x){return esc(lyTarget(x[0]))+': '+esc(String(x[1]).replace(/\.\s*$/,''))}).join('; ')}
TW.ly.approving=function(){return LYAPP.running};
/* part j (L6a): "What was found" by the record's stage (decision 5), and what happened before in words. Two strings, written only when
   they changed (trap 2): #ly-found-head (where the result comes from: what was tested and when; what the laboratory reported, by its
   stage, with the label "Lab record"; where it is recorded; why it counts as product contact, when the record says so) and #ly-history
   (each earlier record in words from its own fields, one computed sentence when it is true, the alarm's own row last). Every fact from
   LYT.model().found (the trigger's record) and the alarms read; a field the record lacks makes a row say less. Today's #s6door and
   #simalog keep their text (hidden under the flag). */
var LYPROG={routine:'routine check',check_after_clean:'check after a clean',follow_up:'follow-up check'};
function lyWords(v){return String(v==null?'':v).replace(/_/g,' ')}
function lyStageWords(stage){var s=lySure(stage);return s.charAt(0).toLowerCase()+s.slice(1).replace(/\.$/,'')}/* "first lab test, not confirmed yet" */
function lyStageShort(stage){return ({screen:'first lab test',presumptive:'presumptive',confirmed:'confirmed by the lab'})[stage]||(stage?'stage '+stage:'')}
function lyPlace(equipment){var e=String(equipment||'');return lyTarget(e)}/* "slicer 3", "hall A", "the grater of line 5" */
function lyOnIn(equipment){return /^(SL|GR)-/.test(equipment||'')?'on':'in'}
function lyDayHour(iso){var t=twTime(iso),m=/^(.*) (\d\d:\d\d)$/.exec(t);return m?'on '+m[1]+' at '+m[2]:t}
function lyContact(cb){/* "equipment master: SL-3 is a slicer machine, site blade" reads "the blade of a slicer" */
 return (cb||[]).map(function(x){var m=/^equipment master:\s*\S+ is an? (.+?) machine, site (.+)$/.exec(String(x));return m?'the '+m[2]+' of a '+m[1]:String(x)}).join('; ')}
function lyFoundHeadHTML(f){if(!f)return '<p class="ly-f-none">No alarm at this clock.</p>';
 var what=f.kind==='product_result'?'A finished pack of lot '+(f.lot||''):(f.kind==='swab_result'?'A swab of ':'A sample of ')+(f.site?'the '+f.site+' of ':'')+(lyPlace(f.equipment)||'the sampled surface'),
  taken=[f.takenAt?'taken '+lyDayHour(f.takenAt):'',f.context?lyWords(f.context):''].filter(Boolean).join(' '),prog=f.programme?LYPROG[f.programme]||lyWords(f.programme):'',
  res=(f.germ?f.germ+' '+(f.value?lyWords(f.value):'detected'):'Lab result'+(f.resultText?' “'+f.resultText+'”':''))+' · '+lyStageWords(f.stage),
  rec=['Sample '+(f.sample||''),f.reportId?'report '+f.reportId+(f.recordedAt?', recorded '+twTime(f.recordedAt):''):(f.recordedAt?'recorded '+twTime(f.recordedAt):''),f.source?'source: '+f.source:''].filter(Boolean).join(' · ');
 return '<p class="ly-f-what">'+esc(what+(taken?', '+taken:'')+(prog?' ('+prog+')':'')+'.')+'</p>'+
  '<p class="ly-f-res"><span class="ly-src">'+esc(f.label)+'</span> <b>'+esc(res)+'</b></p>'+
  '<p class="ly-f-rec">'+esc(rec)+'</p>'+
  (f.productContact===true&&f.contactBasis&&f.contactBasis.length?'<p class="ly-f-contact">'+esc('Product-contact surface: '+lyContact(f.contactBasis)+'.')+'</p>':'')}
/* one earlier record in words, from its own fields */
function lyAlarmWords(a){var ev=a.evidence||{},d=ev.detail||{},txt=String(d.result_text||''),g=lyFound(a),germ=d.species||(g&&g.germ)||null,
  where=a.kind==='product_result'?'in a finished pack of lot '+(a.lot_id||ev.subject_id||''):lyOnIn(a.equipment)+' '+(d.site?(/^(SL|GR)-/.test(a.equipment||'')?'the ':'')+d.site+' of ':'')+(lyPlace(a.equipment)||'the sampled surface');
 var rest=txt.split(/;\s*/).filter(function(c){return c&&!(germ&&c.indexOf(germ)===0&&/ detected\.?$/.test(c))}).map(function(c){return c.replace(/\.$/,'')});
 if(!germ)return (txt?'“'+txt+'” ':'Lab result ')+where;
 return germ+' '+where+(rest.length?' ('+rest.join('; ')+')':'')+(ev.stage&&ev.stage!=='confirmed'?' · '+lyStageWords(ev.stage):'')}
function lyContactOf(a){return a.product_contact===true||a.zone===1?true:a.product_contact===false||(a.product_contact==null&&a.zone>=2)?false:null}
/* the one sentence the list shows, when it is true of the rows */
function lyHistSum(rows){var n=rows.length;if(!n)return '';var c=rows.map(lyContactOf);if(c.some(function(x){return x===null}))return '';
 function at(a){var d=(a.evidence||{}).detail||{};return a.kind==='product_result'?'a finished pack':(d.site?(/^(SL|GR)-/.test(a.equipment||'')?'the ':'')+d.site+' of ':'')+lyPlace(a.equipment)}
 var non=rows.filter(function(a,i){return !c[i]}),con=rows.filter(function(a,i){return c[i]}),mach=rows.some(function(a){return /^(SL|GR)-/.test(a.equipment||'')});
 var places=lyUniq(non.map(at));
 if(!con.length&&!mach)return n===1?'The earlier finding was in '+places[0]+', not on a machine that touches product.':
  'The '+fmt(n)+' earlier findings were '+(places.length===1?'all in '+places[0]:'at sites that do not touch product ('+places.join(', ')+')')+', not on a machine that touches product.';
 return fmt(con.length)+' of the '+fmt(n)+' earlier findings '+(con.length===1?'was':'were')+' on a surface that touches product ('+lyUniq(con.map(at)).join(', ')+')'+(non.length?'; the others in '+places.join(', '):'')+'.'}
function lyHistoryHTML(m){var f=m.found,all=TW.alarms||[],own=f&&f.sample?all.filter(function(a){return a.sample_id===f.sample}):[],
  before=all.filter(function(a){return own.indexOf(a)<0&&(!own.length||String(a.t_recorded)<=String(own[0].t_recorded))}).slice().sort(function(a,b){return String(a.t_recorded)<String(b.t_recorded)?-1:1});
 function row(t,txt,cls){return '<li'+(cls?' class="'+cls+'"':'')+'><span class="ly-h-t">'+esc(twTime(t))+'</span> '+txt+'</li>'}
 var h='<h4>What happened before</h4>';
 if(!before.length&&!own.length)return h+'<p class="ly-h-none">No finding in the records before this clock.</p>';
 var sum=lyHistSum(before);
 return h+(sum?'<p class="ly-h-sum">'+esc(sum)+'</p>':'')+'<ul class="ly-hist">'+before.map(function(a){return row(a.t_recorded,esc(lyAlarmWords(a))+(a.sample_id?' · sample '+esc(a.sample_id):'')+(a.follow_up?' · '+esc(twFollowWords(a)):''))}).join('')+
  (own.length&&f?row(own[0].t_recorded,'<b>this result: '+esc(f.text)+(f.stage?' · '+esc(lyStageShort(f.stage)):'')+'</b>'+(f.sample?' · sample '+esc(f.sample):''),'ly-h-own'):'')+'</ul>'}
function lyFoundSync(){var hd=$('ly-found-head'),hi=$('ly-history');if(!LYT.on||!hd||!hi||!TW.ready)return;var m=LYT.model();
 var a=lyFoundHeadHTML(m.found),b=lyHistoryHTML(m);
 if(a!==LYSEC.fhead){LYSEC.fhead=a;hd.innerHTML=a}if(b!==LYSEC.fhist){LYSEC.fhist=b;hi.innerHTML=b}}
/* part j2 (L6b): the one source of the words of a lab result by its stage (decision 5), for every place outside the sheet: the dairy's
   label, the first marker, the slider's mark, the bottom sentence, #simalog's alarm line, a lot's evidence. Built by lyFound from the record
   (the same function as LYT.model().found); never "positive" alone at the stage "screen". With no record: the model's found. */
var LYSTL={screen:'first test',presumptive:'presumptive',confirmed:'confirmed by the lab'};
LYT.foundWords=function(a){var f=a?lyFound(a):LYT.model().found;if(!f)return null;
 var st=f.stage,stl=LYSTL[st]||(st?'stage '+st:'stage not recorded'),germ=f.germ||'',g1=germ?germ.split(' ')[0]:'',det=f.value?lyWords(f.value):'detected',
  mach=lyPlace(f.equipment),pack=f.kind==='product_result',head=g1?g1+' '+det:'Lab result';
 return {
  label:pack?'Lot '+(f.lot||'')+': '+head+' in a finished pack ('+stl+')':lyCap(mach||'the sampled surface')+': '+head+' ('+stl+')',/* the dairy's label */
  long:f.text+' · '+lyStageWords(st),/* "… detected on slicer 3 (blade) · first lab test, not confirmed yet" */
  sentence:f.text+', '+lyStageShort(st),/* the bottom sentence */
  result:(germ?germ+' '+det:'lab result')+', '+lyStageShort(st),/* a lot's evidence */
  mark:head+' '+(pack?'in a pack of lot '+(f.lot||''):'on '+(mach||'the sampled surface'))+' · '+lyStageShort(st),
  stage:st}};
/* the slider's red mark: its title says what was recorded (its label stays "Alarm recorded HH:MM") */
function lyMarkSync(){var e=$('simtl').querySelector('.mk.red'),w=LYT.foundWords(),t=e&&e.getAttribute('data-t');if(!e||!w||t==null)return;
 var ti='Lab result recorded '+hm(+t)+': '+w.mark;if(e.title!==ti)e.title=ti}
/* part k (L6c): "What the agents say" in one line per agent; the full text of a run in the reader. The lines: today's lines of
   twin-agents.js (TWA.linesHTML: "Run live", the running line with its seconds) for an agent with no run, its latest run's main finding
   (an agent's text: cut at a word to two lines, "…", whole in the title) with "Read", the place "check" (where "line") or today's short
   sentence about dropped statements; the draft agents' lines of twin-decisions.js (TWD.agentLinesHTML). The reader holds the place "check"
   (where "reader"), "Run again live" (today's element) and TODAY'S MARKUP of that run (twAgentsHTML cut at its runs), then the other runs
   of the agent. It is rebuilt only when its string changed, keeping its scroll (trap 2). */
var LYANAME={'lot-scoping':'Lot Scoping','root-cause':'Root-Cause','quality-signal':'Quality Signal','regulatory-notification':'Regulatory Notification','recall-coordination':'Recall Coordination'};
function lyAgentName(a){var x=window.TWA&&(TWA.AGENTS||[]).filter(function(g){return g.id===a})[0];return x?x.name:LYANAME[a]||lyCap(lyWords(a).replace(/-/g,' '))}
function lyAgentRuns(caseId){return (TW.agentRuns||[]).filter(function(r){return r.case_id===caseId&&r.agent!=='chat'&&!(window.TWD&&TWD.isDraftAgent(r.agent))})}/* read order: oldest first */
function lyTwaLines(caseId,runs){var o={},h=window.TWA?TWA.linesHTML(caseId,runs.slice().reverse()):'';
 h.replace(/<p class="twa-line" data-twa-line="([^"|]*)\|[\s\S]*?<\/p>/g,function(m,a){o[a]=m;return m});return o}/* agent -> today's <p class="twa-line"> */
/* today's markup of ONE run: twAgentsHTML of the case, cut at its runs (today's order: the latest first) */
function lyRunMarkup(caseId,runId){var h=lyAgents0(caseId),k='<div class="tw-agent-run">',parts=h.split(k),runs=lyAgentRuns(caseId).slice().reverse(),i=-1;
 runs.forEach(function(r,j){if(r.agent_run_id===runId)i=j});if(i<0||!parts[i+1])return '';var p=parts[i+1];
 if(i+1===parts.length-1)p=p.slice(0,p.lastIndexOf('</div>'));/* the last run carries the close of the block */
 return k+p}
function lyDropped(r){return (r.refused||[]).filter(function(x){return x&&/dropped/.test(x.reason||'')}).length}
function lyAgentLineHTML(caseId,a,rs,twa){var r=rs[rs.length-1],name=lyAgentName(a),run=twa&&/data-twa-state="running"/.test(twa)?twa:'';
 if(!r)return '<div class="ly-agent" data-agent="'+esc(a)+'">'+(twa||'')+'</div>';
 var f0=(r.findings||[])[0],main=r.status!=='completed'?'':f0?String(f0.title||String(f0.text||'').split(/(?<=\.)\s/)[0]||''):'',
  meta='recorded '+twTime(r.recorded_at)+' · '+lyN((r.findings||[]).length,'finding','findings')+' · '+lyN((r.tool_calls||[]).length,'reading','readings'),
  chk=lySlot('check',{caseId:caseId,where:'line',run:r},'div',r.agent_run_id),dr=lyDropped(r);
 return '<div class="ly-agent" data-agent="'+esc(a)+'" data-run="'+esc(r.agent_run_id)+'"><div class="ly-agent-hd"><span class="tw-mark agent">~ Proposed by an agent</span> <b>'+esc(name)+'</b>'+
  '<button type="button" class="btn ly-agent-read" data-case="'+esc(caseId)+'" data-agent="'+esc(a)+'">Read</button></div>'+
  (r.status!=='completed'?'<p class="ly-agent-main">This run failed; nothing is proposed.</p>':main?'<p class="ly-agent-main ly-cut" title="'+esc(main)+'" data-full="'+esc(main)+'">'+esc(main)+'</p>':'')+
  '<p class="ly-agent-meta">'+esc(meta)+'</p>'+run+
  (chk||(function(){try{return window.TWA&&typeof TWA.checkHTML==='function'?TWA.checkHTML(r,'line')||'':''}catch(e){return ''}})())+'</div>'}/* task 1A: no place drawn: the Supervisor's head line, or nothing */
function lyAgentsLinesHTML(caseId){var runs=lyAgentRuns(caseId),twa=lyTwaLines(caseId,runs),seen={},order=[],h='';
 Object.keys(twa).forEach(function(a){if(!seen[a]){seen[a]=1;order.push(a)}});runs.forEach(function(r){if(!seen[r.agent]){seen[r.agent]=1;order.push(r.agent)}});
 order.forEach(function(a){h+=lyAgentLineHTML(caseId,a,runs.filter(function(r){return r.agent===a}),twa[a])});
 var dl=window.TWD?TWD.agentLinesHTML(caseId):'';/* the draft agents: today's line, its link opens Notices */
 dl.replace(/<p class="twd-line" data-twd-line="([^"]*)">[\s\S]*?<\/p>/g,function(m,a){h+='<div class="ly-agent" data-agent="'+a+'">'+m.replace('see the Notice tab','see Notices')+'</div>';return m});
 return '<div class="tw-agents ly-agents"><h4 class="ly-agents-hd">What the agents say</h4><p>Agents read the records and give an opinion. They do not change the lot list.</p>'+
  h+(runs.length||dl?'':'<p>No agent has looked at this case yet.</p>')+'</div>'}/* today's rule: the sentence when no run and no draft line, under the "Run live" lines */
/* an agent's text cut at a word to two lines, with "…" (its whole text is in the title and in the reader) */
function lyAgentCut(root){[].forEach.call((root||document).querySelectorAll('.ly-agent-main.ly-cut'),function(e){var full=e.getAttribute('data-full')||'';if(!e.offsetParent||e.getAttribute('data-cutw')===String(e.clientWidth))return;
 e.setAttribute('data-cutw',String(e.clientWidth));e.textContent=full;var lh=parseFloat(getComputedStyle(e).lineHeight)||17,max=2*lh+2;if(e.scrollHeight<=max)return;
 var w=full.split(' '),lo=1,hi=w.length-1,best=1;while(lo<=hi){var mid=(lo+hi)>>1;e.textContent=w.slice(0,mid).join(' ')+'…';if(e.scrollHeight<=max){best=mid;lo=mid+1}else hi=mid-1}
 e.textContent=w.slice(0,best).join(' ').replace(/[,;:]$/,'')+'…'})}
/* the reader of an agent's run */
var LYRD={caseId:'',agent:'',runId:null,html:'',title:''};
function lyReaderParts(){var runs=lyAgentRuns(LYRD.caseId).filter(function(r){return r.agent===LYRD.agent});if(!runs.length)return null;
 var r=LYRD.runId?runs.filter(function(x){return x.agent_run_id===LYRD.runId})[0]:runs[runs.length-1];if(!r)return null;
 var twa=lyTwaLines(LYRD.caseId,lyAgentRuns(LYRD.caseId))[LYRD.agent]||'',latest=r===runs[runs.length-1],others=runs.filter(function(x){return x!==r}).reverse();
 var h=lySlot('check',{caseId:LYRD.caseId,where:'reader',run:r},'div',r.agent_run_id)+(twa?'<div class="ly-rd-run">'+twa+'</div>':'')+lyRunMarkup(LYRD.caseId,r.agent_run_id)+
  (others.length?'<details class="ly-rd-others"><summary>'+(latest?'Earlier runs':'Other runs')+' ('+others.length+')</summary><ul>'+others.map(function(x){
   return '<li><button type="button" class="ly-agent-read ly-rd-other" data-case="'+esc(LYRD.caseId)+'" data-agent="'+esc(LYRD.agent)+'" data-run="'+esc(x.agent_run_id)+'">'+
    esc((x===runs[runs.length-1]?'The latest run, recorded ':'Recorded ')+twTime(x.recorded_at)+' · '+lyN((x.findings||[]).length,'finding','findings'))+'</button></li>'}).join('')+'</ul></details>':'');
 return {title:lyAgentName(LYRD.agent)+' · recorded '+twTime(r.recorded_at),html:h}}
var lyReader0=TW.lib.reader;TW.lib.reader=function(o){LYRD.agent='';return lyReader0.apply(this,arguments)};/* another caller's content: not an agent's run */
function lyReaderOpen(caseId,agent,runId){if(!LYT.on)return;var keep=LYRD.agent===agent&&LYRD.caseId===caseId&&!$('ly-reader').hidden;
 LYRD.caseId=caseId;LYRD.agent=agent;LYRD.runId=runId||null;var p=lyReaderParts();if(!p){LYRD.agent='';return}
 if(keep){$('ly-reader-title').textContent=p.title;$('ly-reader-body').innerHTML=p.html;$('ly-reader-body').scrollTop=0}else lyReader0({title:p.title,html:p.html});
 LYRD.html=p.html;LYRD.title=p.title;lySlotMounted($('ly-reader-body'))}
function lyReaderSync(){var r=$('ly-reader');if(!LYT.on||!r||r.hidden||!LYRD.agent||!TW.ready)return;var p=lyReaderParts();if(!p)return;
 if(p.title!==LYRD.title){LYRD.title=p.title;$('ly-reader-title').textContent=p.title}
 if(p.html!==LYRD.html){var b=$('ly-reader-body'),y=b.scrollTop;LYRD.html=p.html;b.innerHTML=p.html;b.scrollTop=y;lySlotMounted(b)}}
document.addEventListener('click',function(e){if(!LYT.on||!e.target.closest)return;var b=e.target.closest('.ly-agent-read');
 if(b){lyReaderOpen(b.getAttribute('data-case'),b.getAttribute('data-agent'),b.getAttribute('data-run'));return}
 /* "What the agents say" from Your decisions: the sheet "What was found", at the agents' head */
 var g=e.target.closest('[data-twd-found],[data-twd-goto]');if(g){if(g.hasAttribute('data-twd-goto')){e.preventDefault();LYT.open('found',g)}
  requestAnimationFrame(function(){var hd=document.querySelector('#ly-s-found .ly-agents-hd');if(hd)drw.scrollTop+=hd.getBoundingClientRect().top-drw.getBoundingClientRect().top-56})}});
window.addEventListener('resize',function(){if(LYT.on)lyAgentCut($('ly-found-more'))});
/* L7b: a lot followed from "How far": the sheet's scroll at the click (the drawer clamps it when the lot's pane replaces the sheet), for "Back to How far" */
document.addEventListener('click',function(e){if(LYT.on&&LYT.sheet==='far'&&e.target.closest&&e.target.closest('[data-twin-lot]'))LYT.farPin=drw.scrollTop},true);
/* part l (L7a, L7b): "How far". From the top: where the packs are (the bar of the tile, larger, with its three figures; the scope's
   counts), the customers as rows (a click selects the customer on the map, as a click on its map card does), today's detail of our cold
   store, our trucks and the balance (#s6cold, #s6road, #s6bal, in #s6call), the rule's list with its notes and its reasons grouped, the lots
   behind "Show the N lots" (today's grid and lists, moved), the shares (#s6cnt), "Without narrowing" (#s6blank), where the milk came from
   (#twin-farms, #twin-customers) and the place #ly-milk-place for task L9. Today's twScopeHTML is cut at its fixed parts (lyFarCut): its
   lists stay in #simasel; its notes and its trace are written here, each id once. Figures: the notice read's totals and customers (the
   tile's source), the scope's counts and groups. Written only when changed (trap 2); the toggles' state in LYK.open. */
function lyFarCut(s){var i0=s.indexOf('<p id="twin-counts"'),t=s.indexOf('<h4>Trace of affected lots</h4>'),c=[s.indexOf('<p id="twin-zone-note"'),s.indexOf('<p class="twin-narrowing"'),s.indexOf('<p id="twin-clearance"')].filter(function(x){return x>=0});
 if(i0<0)return null;var te=t<0?s.length:t,n0=c.length?Math.min.apply(null,c):te;
 return {lists:s.slice(i0,n0),notes:s.slice(n0,te),milk:t<0?'':s.slice(t+'<h4>Trace of affected lots</h4>'.length)}}
twScopeHTML=(function(prev){return function(){var s=prev.apply(this,arguments);if(!LYT.on||!TW.scope)return s;var k=lyFarCut(s);return k?k.lists:s}})(twScopeHTML);/* under the flag #simasel holds the lists only */
function lyScopeParts(){if(!TW.scope)return null;LYSPLIT=1;try{return lyFarCut(lyScope0())}finally{LYSPLIT=0}}
function lyFarTopHTML(){var sc=TW.scope,n=S6.n;if(!sc||!sc.counts)return '';var k=sc.counts,lots=(k.affected||0)+(k.uncertain||0)+(k.suspect||0),
  groups=['affected','uncertain','suspect'].filter(function(g){return k[g]>0}).map(function(g){return fmt(k[g])+' '+g}).join(', '),t=n&&n.totals;
 var h='<h4>Where the packs are</h4><p class="ly-far-line"><span class="tw-mark rule">= Calculated by rule</span> '+lyN(lots,'lot','lots')+(groups?': '+groups:'')+(t?' · '+fmt(t.packs_made)+' packs made':'')+'</p>';
 if(!t)return h;
 var parts=[['ly-seg-store',t.packs_in_cold_store,'held in our cold store'],['ly-seg-truck',t.packs_on_trucks,'on our trucks'+(t.trucks_on_road?' ('+lyN(t.trucks_on_road,'truck','trucks')+')':'')],['ly-seg-cust',t.packs_at_customers,'at customers']],
  tot=parts.reduce(function(a,p){return a+p[1]},0);
 h+='<span class="ly-bar ly-bar-big" role="img" aria-label="Where the packs are">'+(tot>0?parts.filter(function(p){return p[1]>0}).map(function(p){return '<span class="'+p[0]+'" style="flex:'+Math.max(1.5,100*p[1]/tot).toFixed(2)+' 1 0"></span>'}).join(''):'')+'</span>'+
  '<ul class="ly-far-leg">'+parts.map(function(p){return '<li><i class="'+p[0]+'"></i><span>'+esc(p[2])+'</span><b>'+fmt(p[1])+'</b></li>'}).join('')+'</ul>';
 var cs=(n.customers||[]).slice().sort(function(a,b){return b.packs-a.packs});
 if(!cs.length)return h;
 h+='<h4 class="ly-far-ch">Sent to '+lyN(cs.length,'customer','customers')+'<span class="ly-far-ph">packs sent</span></h4><div class="ly-cust-rows">'+cs.map(function(c){var id=s6Place(c),road=c.on_road&&c.on_road.trucks>0,
   name=String(c.name||c.customer_gln||''),town=c.town?String(c.town):c.channel==='export'?'Export':'',
   sub=[S6CH[c.channel]||c.channel||'',road?fmt(c.packs)+' packs despatched · of these '+fmt(c.on_road.packs)+' still on our trucks ('+lyN(c.on_road.trucks,'truck','trucks')+')':'',lyN(c.deliveries,'delivery','deliveries'),lyN(c.pallets,'pallet','pallets')].filter(Boolean).join(' · ');
   return '<button type="button" class="ly-cust" data-ly-cust="'+esc(id||'')+'" aria-pressed="false"><span class="ly-cust-n"><b>'+esc(name)+'</b>'+(town?' · '+esc(town):'')+'</span><span class="ly-cust-p">'+fmt(c.packs)+'</span>'+
    '<span class="ly-cust-s">'+esc(sub)+'</span></button>'}).join('')+'</div><p class="ly-far-foot">From the dairy’s despatch records. A click shows the customer on the map.</p>';
 return h}
/* the rule's list: today's sentence, the notes of today's twScopeHTML (zone, narrowing, clearance), the reasons grouped (the read's own words), the lots' toggle */
function lyFarRuleHTML(parts){var sc=TW.scope;if(!sc||!sc.counts)return '';var k=sc.counts,lots=(k.affected||0)+(k.uncertain||0)+(k.suspect||0),
  groups=['affected','uncertain','suspect'].filter(function(g){return k[g]>0}).map(function(g){return fmt(k[g])+' '+g}).join(', ');
 var rs={},order=[];['affected','uncertain','suspect'].forEach(function(g){(sc[g]||[]).forEach(function(id){var w=String((sc.groups[id]||{}).why||''),key=g+'|'+w;
  if(!rs[key]){rs[key]={g:g,why:w,lots:[]};order.push(key)}rs[key].lots.push(id)})});
 var h='<h4>The rule’s list</h4><p class="ly-far-line"><span class="tw-mark rule">= Calculated by rule</span> The rule’s list: '+lyN(lots,'lot','lots')+(groups?' ('+groups+')':'')+'. Not a signed recall decision.</p>'+
  (parts&&parts.notes?'<div class="ly-far-notes">'+parts.notes+'</div>':'')+
  '<ul class="ly-why">'+order.map(function(key,i){var r=rs[key],show='Show the '+lyN(r.lots.length,'lot','lots'),hide='Hide the '+lyN(r.lots.length,'lot','lots');
   return '<li data-ly-why="'+i+'"><b>'+lyN(r.lots.length,'lot','lots')+'</b> · <span class="ly-g-'+r.g+'">'+r.g+'</span> · '+esc(r.why||'no reason given by the record')+
    ' <button type="button" class="ly-kind-toggle" data-ly-list="'+esc('why|'+key)+'" aria-expanded="false" aria-controls="ly-why-'+i+'" data-show="'+esc(show)+'" data-hide="'+esc(hide)+'">'+esc(show)+'</button>'+
    '<span class="ly-why-lots" id="ly-why-'+i+'" hidden>'+r.lots.map(function(id){return '<button class="btn twin-lot g-'+r.g+'" data-twin-lot="'+esc(id)+'">'+esc(id)+'</button>'}).join(' ')+'</span></li>'}).join('')+'</ul>'+
  '<p class="ly-far-lots-t"><button type="button" class="ly-kind-toggle" data-ly-list="far|lots" aria-expanded="false" aria-controls="ly-far-lots" data-show="Show the '+lyN(lots,'lot','lots')+'" data-hide="Hide the '+lyN(lots,'lot','lots')+'">Show the '+lyN(lots,'lot','lots')+'</button>'+
  ' <span class="sub">the grid of the lots drawn and the lists by group</span></p>';
 return h}
function lyFarMilkHTML(parts){if(!parts||!parts.milk)return '';
 return '<h4>Where the milk came from</h4><p><a href="#" class="ly-milk-go" data-ly-milk="1">Show the farms on the map</a></p>'+parts.milk}
var LYFAR={top:'',rule:'',milk:''};
function lyFarInstall(){var sa=$('ly-s-far');if(!sa)return;function el(id,hidden){var e=document.createElement('div');e.id=id;if(hidden)e.hidden=true;return e}
 var lots=el('ly-far-lots',true);lots.appendChild($('simagrid').closest('section'));
 [el('ly-far-top'),$('simasecCall'),el('ly-far-rule'),lots,el('ly-far-shares'),$('simasecD'),$('simasecClock'),$('simasecBlank'),$('s6blank'),el('ly-far-milk'),el('ly-milk-place')].forEach(function(e){if(e)sa.appendChild(e)})}
function lyFarSync(){var sa=$('ly-s-far'),top=$('ly-far-top');if(!LYT.on||!sa||!top||!TW.ready)return;var parts=lyScopeParts();
 var a=lyFarTopHTML(),b=lyFarRuleHTML(parts),c=lyFarMilkHTML(parts);
 if(a!==LYFAR.top){LYFAR.top=a;top.innerHTML=a}if(b!==LYFAR.rule){LYFAR.rule=b;$('ly-far-rule').innerHTML=b}if(c!==LYFAR.milk){LYFAR.milk=c;$('ly-far-milk').innerHTML=c}
 var s6=$('s6cnt'),sh=$('ly-far-shares');if(s6&&sh&&s6.parentNode!==sh)sh.appendChild(s6);/* s6Dom puts it after #simacnt when it first runs */
 lyToggleSync(sa);
 var sel=typeof MISEL!=='undefined'&&MISEL?MISEL.id:null;[].forEach.call(top.querySelectorAll('[data-ly-cust]'),function(r){var on=String(!!sel&&r.getAttribute('data-ly-cust')===sel);if(r.getAttribute('aria-pressed')!==on)r.setAttribute('aria-pressed',on)})}
function lyToggleSync(root){[].forEach.call(root.querySelectorAll('[data-ly-list]'),function(b){var on=!!LYK.open[b.getAttribute('data-ly-list')],l=$(b.getAttribute('aria-controls')),tx=b.getAttribute(on?'data-hide':'data-show');
 if(b.getAttribute('aria-expanded')!==String(on))b.setAttribute('aria-expanded',String(on));if(tx&&b.textContent!==tx)b.textContent=tx;if(l&&l.hidden===on)l.hidden=!on})}
document.addEventListener('click',function(e){if(!LYT.on||!e.target.closest)return;var b=e.target.closest('#ly-s-far [data-ly-list]');
 if(b){var key=b.getAttribute('data-ly-list');if(LYK.open[key])delete LYK.open[key];else LYK.open[key]=true;lyToggleSync($('ly-s-far'));return}
 b=e.target.closest('#ly-s-far [data-ly-cust]');if(b){var id=b.getAttribute('data-ly-cust');if(id&&typeof miToggle==='function')miToggle(id);lyFarSync();return}
 b=e.target.closest('#ly-s-far [data-ly-milk]');if(b){e.preventDefault();goPre(STOPS[1])}});
/* a recorded decision's line (the plan's point 5): the mark, what was decided in today's words, by whom, when; a second line, which wraps,
   for where it came from when the row says it (channel, signed_in_as; the server does not send them yet). A pure function of the row;
   it escapes every value. Its source record is in the title, as today's third line said it. TWIN.lib.decisionLine, with or without the flag. */
var LYSRC={mes_production_holds:'Production record',erp_stock_status:'Stock record',lims_samples:'Lab sample',lims_results:'Lab result','ledger.proposals':'Proposal of the rule','ledger.snapshots':'Signed list','ledger.agent_findings':'Drafts approved, hash of their text'};
/* wave 5 (issue #63): the kinds of planned action, in the words of recall_procedure.json (actions.kinds[].title) */
var LYAKIND={first_notice:'First notice to the authority',authority_update:'Update to the authority',customer_notices:'Customer notices',consumer_notice:'Consumer notice',customer_instructions:'Customer instructions'};
function lyDecWhat(d){var a=d.action,t=String(d.target==null?'':d.target);
 if(a==='start-investigation')return ['Start of the investigation, case '+t,'confirmed by'];/* today: "Start of the investigation confirmed by NAME (ROLE), TIME" */
 if(a==='sign_scope')return [LYSTEP[d.step]||String(d.step||'step not recorded'),'signed by'];
 if(a==='approve_action')return [(LYAKIND[d.kind]||String(d.kind||'an action'))+', case '+t+(d.drafts?' ('+d.drafts.length+' '+(d.drafts.length===1?'draft':'drafts')+')':''),'approved by'];/* today's signature: the step's word (sigHTML) */
 if(a==='confirm_match'&&!d.sample_id){/* the decisions read's row names the e-mail only: the sample and result are its inbox decision's (#63, point 4) */
  var mi=(G1.inbox||[]).find(function(x){return x&&x.message_id===d.target}),md=mi&&mi.decision;if(md)d={action:a,target:t,outcome:md.outcome,sample_id:md.sample_id,verdict:md.verdict}}
 if(a==='confirm_match')return [(d.outcome==='corrected'?'Corrected to sample ':'Confirmed: sample ')+(d.sample_id||'not recorded')+(d.verdict?', '+g1Verdict(d.verdict):''),d.outcome==='corrected'?'corrected by':'confirmed by'];/* today's e-mail block */
 return [twActionLabel(a)+' '+t,d.proposal_id?'approved by':'decided by']}/* today's "Recorded decisions": "Block lot L…", "Stop production at LN-3" */
function lyDecisionLine(d,what){d=d||{};var x=lyDecWhat(d),ch=d.channel==null?'':String(d.channel),
  via=ch&&ch.toLowerCase()!=='page'?'through '+({teams:'Teams',copilot:'Copilot'}[ch.toLowerCase()]||ch)+(d.signed_in_as?', signed in as '+d.signed_in_as:''):'',
  src=d.source_record_id?(LYSRC[d.source_table]||'System record')+' / '+d.source_record_id:'',
  who=x[1]+' '+(d.name||'a person whose name is not in the record')+(d.role?' ('+d.role+')':'')+(d.decided_at?', '+twTime(d.decided_at):'');
 return '<div class="ly-decision" data-action="'+esc(d.action)+'"'+(src?' title="'+esc(src)+'"':'')+'><span class="ly-dec-l1"><span class="tw-mark person">! Decided by a person</span> <b>'+esc(what||x[0])+'</b> · '+esc(who)+
  (d.in_force===false?' · not in force':'')+'</span>'+(via?'<span class="ly-dec-via">'+esc(via)+'</span>':'')+'</div>'}
TW.lib.decisionLine=function(d){return lyDecisionLine(d)};
/* "Recorded decisions": most recent first; rows recorded by one approval (same action, person, role, time, channel) read as one line with their list behind a click */
var LYDECN={block:['Block','lots'],'confirm-hold':['Confirm own-stock hold on','lots'],'lift-hold':['Lift own-stock hold on','lots'],release:['Release','lots'],stop:['Stop production at','lines'],swab:['Take new swabs on','machines']};
function lyDecidedHTML(){var ds=(TW.decisions||[]).map(function(d,i){return [d,i]}).filter(function(x){return x[0].action!=='sign_scope'}),groups=[],at={};/* a signature is shown in Your decisions, once */
 ds.sort(function(a,b){var x=String(a[0].decided_at||''),y=String(b[0].decided_at||'');return x<y?1:x>y?-1:b[1]-a[1]});/* on a tie, the later row of the read first */
 ds.forEach(function(x){var d=x[0];if(d.action==='start-investigation'||d.action==='confirm_match'||d.action==='approve_action'){groups.push([d]);return}
  var k=[d.action,d.name,d.role,d.decided_at,d.channel||'',d.signed_in_as||''].join('|');if(at[k]==null){at[k]=groups.length;groups.push([])}groups[at[k]].push(d)});
 var h='<h4>Recorded decisions</h4>';if(!groups.length)return h+'<p>No person has decided yet.</p>';
 return h+'<div id="ly-decisions">'+groups.map(function(g,i){if(g.length===1)return lyDecisionLine(g[0]);
  var d=g[0],w=LYDECN[d.action],n=g.length,what=w?w[0]+' '+fmt(n)+' '+w[1]:twActionLabel(d.action)+': '+fmt(n)+' targets',noun=w?w[1]:'targets',
   key='dec|'+[d.action,d.name,d.role,d.decided_at].join('|'),show='Show the '+fmt(n)+' '+noun,hide='Hide the '+fmt(n)+' '+noun;
  return '<div class="ly-decgroup">'+lyDecisionLine(d,what)+'<button type="button" class="ly-kind-toggle ly-dec-toggle" data-ly-list="'+esc(key)+'" aria-expanded="false" aria-controls="ly-dl-'+i+'" data-show="'+esc(show)+'" data-hide="'+esc(hide)+'">'+esc(show)+'</button>'+
   '<ul class="ly-dec-list" id="ly-dl-'+i+'" hidden>'+g.slice().sort(function(a,b){return String(a.target).localeCompare(String(b.target))}).map(function(r){
    return '<li><b>'+esc(lyTarget(r.target))+'</b>'+(r.source_record_id?' · '+esc((LYSRC[r.source_table]||'System record')+' / '+r.source_record_id):'')+'</li>'}).join('')+'</ul></div>'}).join('')+'</div>'}
/* the agents' controls did not load: the page's own note goes by the clock too */
var lyNoAgents0=twNoAgents;twNoAgents=function(){var r=lyNoAgents0.apply(this,arguments),n=$('tw-noagents'),m=$('ly-clocknote');if(LYT.on&&n&&m)m.appendChild(n);return r};
var lyInstall0=twInstallControls;twInstallControls=function(){lyInstall0.apply(this,arguments);if(LYT.on)lyTopInstall()};
/* Esc closes an open box first (the page's key handler asks miEsc); trap 3: the boxes and the note are floating things, neither a pick nor a drag */
var LYFLOAT='#ly-morebox,#ly-speedbox,#ly-clockpop,#ly-reader,#ly-approve';
/* Esc, in this order: an open card of the map (today's miEsc), a box, (the reader, task L6c), the sheet; the assumptions panel keeps its own Esc */
var lyMiEsc0=miEsc;miEsc=function(){if(!LYT.on)return lyMiEsc0.apply(this,arguments);var ap=$('ly-approve');if(ap&&ap.open){if(!LYAPP.running)ap.close();return true}/* the approval box first: Esc closes it (not while it records) */if(lyMiEsc0.apply(this,arguments))return true;
 var o=lyPopAny();if(o){lyPop(o,false);return true}
 var rd=$('ly-reader');if(rd&&!rd.hidden){TW.lib.reader(null);return true}
 if(LYT.sheet&&!$('simasm').classList.contains('on')){LYT.close();return true}return false};
var lyOnUi0=onUi;onUi=function(e){return lyOnUi0(e)||!!(LYT.on&&e.target.closest&&e.target.closest(LYFLOAT))};
var lyPick0=pick;pick=function(x,y){if(LYT.on&&document.elementsFromPoint(x,y).some(function(el){return el.closest&&el.closest(LYFLOAT)}))return;return lyPick0.apply(this,arguments)};
/* part m (L8a): the customers on the map as badges (plan: "Customer badges"; decision 8). Only with the map's icons on (look C on the
   map ground: DLOOK). Each customer's card of today becomes one small pill beside its icon: red, with the packs of the lots of the list
   sent to it (the first figure of its red line), when the notice lists it; else grey, with its packs delivered in the last 24 h (the
   sample's normal day). The card keeps all its lines in the page (the red line .geoal keeps its whole text, hidden); the pill is a
   button whose click opens today's click card through miToggle, the one door. The placer of lane W1 places the pills (its threshold of
   four is lifted under the flag: the guarded line in w1Cards), never drops one (no room: drawn at its icon, listed in LYPILL.atIcon),
   and keeps them clear of each other, of the panels and of the other labels. The export has no icon: its pill ("Export 31,220") sits
   by the Port of Esbjerg, as the sample's; with no figure of the list it is not drawn (the sample's normal day draws no export).
   The columns of the alarm are not drawn: the layer stays in the list, switched off. Without the flag nothing here changes the page. */
LYT.pills=LYT.on&&DLOOK;
var LYPILL={atIcon:[],cols:null},LYPAD=4;
function lyPillEls(){var L=[];if(!GP)return L;GP.places.forEach(function(p){if(p.type==='customer'&&GLBL[p.id])L.push([p.id,GLBL[p.id]])});if(GCARD.exp)L.push(['importer',GCARD.exp]);return L}
function lyPillName(id,el){if(id==='importer')return 'Export';var n=((el.querySelector('.geon')||{}).textContent||id).trim(),t=((el.querySelector('.geot')||{}).textContent||'').trim();return t&&n.indexOf(t)<0?n+', '+t:n}
/* the pill of each customer from its red line (s6's geoAlarm) or from today's figure (TW.custPacks); rewritten only when it changed */
function lyPillSync(){var cp=TW.custPacks||{},ch=false;
 lyPillEls().forEach(function(x){var id=x[0],el=x[1],box=el.firstChild;if(!box)return;
  var a=GAL[id],red=!!(a&&a.classList.contains('on')&&/packs/.test(a.textContent)),b=red?a.querySelector('b'):null,
   n=red?(b?+String(b.textContent).replace(/\D/g,'')||0:0):(cp[id]!=null?+cp[id]||0:null),has=n!==null,
   name=lyPillName(id,el),key=(red?'r':'n')+'|'+n+'|'+name;
  if(el.__lyk===key)return;el.__lyk=key;ch=true;
  var bt=box.querySelector(':scope>.ly-fig');
  if(!bt){bt=document.createElement('button');bt.type='button';bt.className='ly-fig';box.insertBefore(bt,box.firstChild);
   /* the map does not take a press on the pill as a drag or a pick of what lies under it */
   ['mousedown','pointerdown','pointerup','mouseup','touchstart','dblclick','contextmenu'].forEach(function(t){bt.addEventListener(t,function(e){e.stopPropagation()},t==='touchstart'?{passive:true}:false)});
   bt.addEventListener('click',function(e){e.stopPropagation();e.preventDefault();miToggle(id)})}
  el.classList.add('ly-pill');el.setAttribute('data-ly-id',id);el.classList.toggle('ly-badge',red);el.classList.toggle('ly-npill',!red&&has);el.classList.toggle('ly-nofig',!red&&!has);
  if(red)el.setAttribute('data-ly-packs',String(n));else el.removeAttribute('data-ly-packs');
  if(has)el.setAttribute('data-ly-fig',String(n));else el.removeAttribute('data-ly-fig');
  var tt=has?name+': '+fmt(n)+(red?' packs of the lots in the scope sent to this customer':' packs delivered to this customer in the last 24 hours'):'';
  bt.innerHTML=(id==='importer'?'<span class="ly-fw">Export</span> ':'')+'<b>'+(has?fmt(n):'')+'</b>';bt.title=tt;bt.setAttribute('aria-label',tt);bt.tabIndex=has?0:-1});
 if(ch)dirty=true}/* a redraw only when a pill really changed (else the page redraws every frame, even paused) */
var lyW1Cards0=w1Cards;w1Cards=function(){if(LYT.pills&&GEOEL&&GP){lyPillSync();
  /* the map's box changes size after the first frame (the layout's rows replace today's, the strip comes and goes): the customers view
     is framed again for the new box, unless the person has moved the map (freeCam clears curPre) */
  if(!LYPILL.rs&&GEOMAP){LYPILL.rs=true;GEOMAP.on('resize',function(){if(LYT.pills&&curPre==='customers')geoGo('customers',true)})}
  /* the records add customers to the map after the first frame (twPlaceCustomers): framed again when their number changes */
  var nc=GP.places.filter(function(p){return p.type==='customer'}).length;if(nc!==LYPILL.nc){var was=LYPILL.nc;LYPILL.nc=nc;if(was!=null&&curPre==='customers'&&GEOMAP)geoGo('customers',true)}}
 return lyW1Cards0.apply(this,arguments)};
/* the badges to place: the red ones first (the export by the Port of Esbjerg), then the grey ones */
var lyW1Marked0=w1Marked;w1Marked=function(){var M=lyW1Marked0.apply(this,arguments);if(!LYT.pills)return M;var seen={};
 M.forEach(function(m){seen[m.id]=1;m.red=true;if(m.id==='importer'&&GPL.x_uk)m.ll=[GPL.x_uk.lon,GPL.x_uk.lat]});
 lyPillEls().forEach(function(x){var id=x[0],el=x[1],p=id==='importer'?GPL.x_uk:GPL[id];if(seen[id]||!p||!el.classList.contains('ly-npill'))return;
  M.push({id:id,el:el,ll:[p.lon,p.lat],packs:+el.getAttribute('data-ly-fig')||0,name:lyPillName(id,el),red:false})});
 return M.sort(function(a,b){return (b.red?1:0)-(a.red?1:0)||b.ll[1]-a.ll[1]||a.ll[0]-b.ll[0]})};
/* the placer under the flag: the open click card is not a thing the badges move away from (they stay put; the card keeps off them,
   task L8b); the ways out and the laboratory count as icons not to cover; a badge with no free place is drawn at its icon */
var lyW1Try0=w1Try;w1Try=function(M,obs,pts,room,mr){if(!LYT.pills)return lyW1Try0.apply(this,arguments);
 if(MICARD&&MISEL&&MICARD.style.visibility==='visible'){var c=MICARD.getBoundingClientRect();obs=obs.filter(function(o){return !(o.left===c.left&&o.top===c.top&&o.right===c.right&&o.bottom===c.bottom)})}
 pts=pts.slice();obs=obs.slice();function icon(id,ll){var q=GEOMAP.project(ll);pts.push({id:id,left:mr.left+q.x-15,right:mr.left+q.x+15,top:mr.top+q.y-15,bottom:mr.top+q.y+15});
  obs.push({left:mr.left+q.x-15,right:mr.left+q.x+15,top:mr.top+q.y-15,bottom:mr.top+q.y+15})}/* a way out or the lab: a pill never covers its icon (G, #88) */
 GP.places.forEach(function(p){if(p.type==='exit')icon(p.id,[p.lon,p.lat])});if(MILAB)icon('lab',[MILAB.lon,MILAB.lat]);
 if(DKEYEL){var kr=DKEYEL.getBoundingClientRect();obs=obs.filter(function(o){return !(o.left===kr.left&&o.top===kr.top&&o.right===kr.right&&o.bottom===kr.bottom)})}
 var kb=$('ly-keyb');if(kb&&!kb.hidden){var kbr=kb.getBoundingClientRect();if(kbr.width>1)obs.push(kbr)}
 /* a pill keeps LYPAD px more room on its left and right (its own icon beside it, the icons and pills in its row): it is placed as a box
    LYPAD wider on each side, then drawn at its size */
 M.forEach(function(m){m.w+=2*LYPAD});
 var res;try{res=lyW1Try0.call(this,M,obs,pts,room,mr)}finally{M.forEach(function(m){m.w-=2*LYPAD})}
 res.placed=res.placed.map(function(r){var o={left:r.left+LYPAD,top:r.top,right:r.right-LYPAD,bottom:r.bottom};o.m=r.m;return o});
 LYPILL.atIcon=res.more.map(function(m){return m.id});
 res.more.forEach(function(m){var q=GEOMAP.project(m.ll),x=mr.left+q.x+16,y=mr.top+q.y-m.h/2,r={left:x,top:y,right:x+m.w,bottom:y+m.h};r.m=m;res.placed.push(r)});
 /* the thin line from a pill placed farther out to its place, as W1 draws it; a grey pill's line is grey (red is for the list) */
 res.lead=[];res.placed.forEach(function(r){var q=GEOMAP.project(r.m.ll),px=mr.left+q.x,py=mr.top+q.y,cx=clamp(px,r.left,r.right),cy=clamp(py,r.top,r.bottom);
  if(Math.hypot(cx-px,cy-py)>26)res.lead.push([px-mr.left,py-mr.top,cx-mr.left,cy-mr.top,r.m.red!==false])});
 res.more=[];return res};
var lyW1Lead0=w1Lead;w1Lead=function(list){lyW1Lead0.apply(this,arguments);if(!LYT.pills||!W1.svg)return;var ls=W1.svg.querySelectorAll('line'),cs=W1.svg.querySelectorAll('circle');
 (list||[]).forEach(function(l,i){var g=l[4]===false;if(ls[i]&&ls[i].classList.contains('ly-ln')!==g)ls[i].classList.toggle('ly-ln',g);if(cs[i]&&cs[i].classList.contains('ly-ln')!==g)cs[i].classList.toggle('ly-ln',g)})};
/* decision 8: no columns. The layer stays in the list given to the map, switched off; LYPILL.cols says what the last frame had */
var lyDesign0=geoDesign;geoDesign=function(L,t,s){if(L&&L.map)L=L.map(function(l){if(!l||l.id!=='geo-cols')return l;var n=((l.props&&l.props.data)||[]).length;
  if(!LYT.on){LYPILL.cols={data:n,visible:l.props.visible!==false};return l}LYPILL.cols={data:n,visible:false};return l.clone({visible:false})});
 return lyDesign0.call(this,L,t,s)};
LYT.cols=function(){return LYPILL.cols};
/* the camera of the customers view with the pills: today's frame keeps 150 px above and below the bounds for the big cards (and the
   export card's corner in the North Sea); on the stage under a strip (536 px high at 1280 x 720) that left 188 px for Denmark. The pills
   need only their own height: the frame is the customers, the dairy and the ways out, with the pills' room around them, and the
   sheet's width on the right only while it is open. Look 0 (cards, no pills) keeps today's frame. */
var lyGeoCust0=geoCustomers;geoCustomers=function(){if(!LYT.pills||!GEOMAP||!GP)return lyGeoCust0.apply(this,arguments);var b=new maplibregl.LngLatBounds();
 GP.places.forEach(function(p){if(p.type==='customer'||p.type==='exit'||p.id==='dairy')b.extend([p.lon,p.lat])});
 var dr=stage.classList.contains('simdr')?DRW:0,P={top:TOPI+40,bottom:BOT+60,left:120,right:dr+90},c=/* bottom: the southern way out (Padborg) stays above the map's note (G, #88) */GEOMAP.cameraForBounds(b,{padding:P});
 if(!c)return lyGeoCust0.apply(this,arguments);var v={center:[c.center.lng,c.center.lat],zoom:c.zoom,pitch:35,bearing:-8};
 /* cameraForBounds fits the view flat; tilted by 35 degrees the north rises out of the frame: fit again on a copy of the map's transform with the tilt */
 try{var W=geoMW(),H=geoMH(),bx={l:P.left,r:W-P.right,t:P.top,b:H-P.bottom},ll=[];GP.places.forEach(function(p){if(p.type==='customer'||p.type==='exit'||p.id==='dairy')ll.push(new maplibregl.LngLat(p.lon,p.lat))});
  for(var i=0;i<6&&bx.r-bx.l>100&&bx.b-bx.t>100;i++){var tr=GEOMAP.transform.clone();tr.center=new maplibregl.LngLat(v.center[0],v.center[1]);tr.zoom=v.zoom;tr.pitch=v.pitch;tr.bearing=v.bearing;
   var x0=1e9,x1=-1e9,y0=1e9,y1=-1e9;ll.forEach(function(l){var q=tr.locationPoint(l);x0=Math.min(x0,q.x);x1=Math.max(x1,q.x);y0=Math.min(y0,q.y);y1=Math.max(y1,q.y)});
   var s=Math.min((bx.r-bx.l)/Math.max(1,x1-x0),(bx.b-bx.t)/Math.max(1,y1-y0)),dx=(x0+x1)/2-(bx.l+bx.r)/2,dy=(y0+y1)/2-(bx.t+bx.b)/2;
   var m=tr.pointLocation(new maplibregl.Point(W/2+dx,H/2+dy));v.center=[m.lng,m.lat];if(Math.abs(Math.log2(s))<.01&&Math.abs(dx)<2&&Math.abs(dy)<2)break;v.zoom+=Math.log2(s)}}catch(e){}
 return v};
/* for the checks: the red badges as drawn, and the customers drawn at their icon for want of room */
LYT.badges=function(){return [].map.call(document.querySelectorAll('#geomap .geolb.ly-badge'),function(e){var b=e.querySelector('.ly-fig'),r=b?b.getBoundingClientRect():{left:0,top:0,right:0,bottom:0},cs=getComputedStyle(e);
  return {id:e.getAttribute('data-ly-id'),packs:+e.getAttribute('data-ly-packs'),text:b?b.textContent:'',rect:[r.left,r.top,r.right,r.bottom],shown:r.right-r.left>1&&cs.visibility!=='hidden'&&cs.display!=='none'}})};
LYT.atIcon=function(){return LYPILL.atIcon.slice()};
LYKEYLOCAL.push('#geomap .ly-fig');LYFLOAT+=',#geomap .ly-fig';
/* part n (L8b): the customer's click card. A customer of the list: first, under its name, the rule's line for it (from the notice read,
   the same row as its badge's red line and its row in "How far": one source), its lots, then today's lines muted under "On a normal day".
   Any other card: today's. The card is placed (miPlace's guarded first line calls LYT.place) where it covers no badge, never its own
   badge or its own place, inside the free area of the map (left of an open sheet, under the clock chip), the icons kept clear when it
   can, near its place and away from the crowd; a thin line in the card's colour joins it to its place when it sits apart. Nothing is
   found: the place that covers the fewest badges (LYCARD.cov says how many). A click on the map away from a card closes it. */
var LYCARD={key:'',pos:null,cov:0,lead:null,svg:null,click:false};
function lyNoticeRow(pid){var n=S6.n,r=null;if(!n||!n.customers)return null;n.customers.forEach(function(c){if(c.packs>0&&s6Place(c)===pid)r=c});return r}
var lyMiCard0=miCard;miCard=function(sel,t){var c=lyMiCard0(sel,t);if(!LYT.on||!c||!c.l||(sel.kind!=='cust'&&sel.kind!=='exp'))return c;
 var pid=sel.kind==='exp'?'importer':sel.id,a=GAL[pid];if(!(a&&a.classList.contains('on')&&/packs/.test(a.textContent)))return c;/* the badge is red only then */
 var r=lyNoticeRow(pid);if(!r)return c;var road=!!(r.on_road&&r.on_road.trucks>0),lots=(r.lots||[]).map(String);
 var rule='<span class="ly-mc-rule"><span class="tw-mark ly-mks rule" title="= Calculated by rule">=</span> Packs of the lots in the scope '+(road?'despatched':'sent')+' to this customer: <b>'+fmt(r.packs)+'</b> · '+
  s6N(r.deliveries,'delivery','deliveries')+' · '+s6N(r.pallets,'pallet','pallets')+(road?' · of these still on our trucks: <b>'+fmt(r.on_road.packs)+'</b> on '+s6N(r.on_road.trucks,'truck','trucks'):'')+'</span>';
 var lt=lots.length?'<span class="ly-mc-lots">The lots: '+esc((lots.length<=7?lots:lots.slice(0,6)).join(', '))+(lots.length>7?' and '+(lots.length-6)+' more (all in How far)':'')+'</span>':'';
 /* the normal day behind a small toggle, closed at first (the card stays short); its state is kept while the same card is open */
 var op=LYCARD.nd===sel.id;
 c.l=[rule].concat(lt?[lt]:[],['<button type="button" class="ly-mc-ndt" aria-expanded="'+op+'">On a normal day</button>'],c.l.map(function(x){return '<span class="ly-mc-mut">'+x+'</span>'}));
 c.lyNd=op;return c};
/* the dairy as a card kind (only with the pills): its "i" opens the day's lines of today's dairy label in the one card; a click on the dairy
   itself still goes inside (decision 7) */
var lyMiKind0=miKind;miKind=function(id){if(LYT.pills&&id==='dairy'&&GPL.dairy)return 'dairy';return lyMiKind0.apply(this,arguments)};
var lyMiCard1=miCard;miCard=function(sel,t){if(!LYT.pills||sel.kind!=='dairy')return lyMiCard1.apply(this,arguments);
 var e=GLBL.dairy,box=e&&e.firstChild,L=[],t0=((box&&box.querySelector('.geot'))||{}).textContent||'';
 if(box)[].forEach.call(box.children,function(x){if(x.classList.contains('geoal')||x.classList.contains('geotw')||x.classList.contains('geoam')||x.classList.contains('mirep')){if(x.classList.contains('on'))L.push('<span class="'+(x.classList.contains('geoal')?'mired':x.classList.contains('geoam')?'ly-mc-amb':'')+'">'+x.innerHTML+'</span>');return}
  if(x.classList.contains('geok'))L.push(x.innerHTML)});
 L.push('<span class="ly-mc-hint">A click on the dairy goes inside it.</span>');
 return {t:((box&&box.querySelector('.geon'))||{}).textContent||'Dairy',s:t0,l:L,g:'',pc:dhex(GC.coop)}};
function lyBox(a,b){return a.left<b.right&&a.right>b.left&&a.top<b.bottom&&a.bottom>b.top}
function lyCardLead(p){if(!MIBOX||!GEOMAP)return;if(!LYCARD.svg){LYCARD.svg=document.createElementNS(NS,'svg');LYCARD.svg.id='ly-cardlead';/* under the labels (as W1's lines): it never crosses a label's words */
  var h=GEOMAP.getCanvasContainer(),cv=h.querySelector('canvas');if(cv&&cv.nextSibling)h.insertBefore(LYCARD.svg,cv.nextSibling);else h.appendChild(LYCARD.svg)}
 var s=p?'<line x1="'+p[0].toFixed(1)+'" y1="'+p[1].toFixed(1)+'" x2="'+p[2].toFixed(1)+'" y2="'+p[3].toFixed(1)+'"/><circle cx="'+p[0].toFixed(1)+'" cy="'+p[1].toFixed(1)+'" r="3"/>':'';
 if(LYCARD.svg.__h!==s){LYCARD.svg.__h=s;LYCARD.svg.innerHTML=s}if(p&&MICARD)LYCARD.svg.style.setProperty('--pc',MICARD.style.getPropertyValue('--pc')||'#6B4FBB')}
LYT.place=function(){if(!MICARD)return;
 if(!MISEL||!MIPOS||GEO_O>=.5){if(MICARD.style.visibility!=='hidden')MICARD.style.visibility='hidden';LYCARD.key='';lyCardLead(null);return}
 MICARD.classList.toggle('ly-mcw',!!MICARD.querySelector('.ly-mc-rule'));
 if(!LYCARD.ndOn){LYCARD.ndOn=true;MICARD.addEventListener('click',function(ev){var b=ev.target&&ev.target.closest&&ev.target.closest('.ly-mc-ndt');if(!b||!MISEL)return;
  LYCARD.nd=LYCARD.nd===MISEL.id?null:MISEL.id;MIKEY='';LYCARD.key='';dirty=true;textDue=true;render();var nb=MICARD.querySelector('.ly-mc-ndt');if(nb)nb.focus()})}
 var ndo=!!MISEL&&LYCARD.nd===MISEL.id;if(MICARD.classList.contains('ly-nd-open')!==ndo)MICARD.classList.toggle('ly-nd-open',ndo);
 var q=GEOMAP.project(MIPOS),r0=GEOEL.getBoundingClientRect(),rm=geoRoom(),L=rm.left-r0.left+6,R=rm.right-r0.left-6,Tp=rm.top-r0.top+TOPI+6,B=rm.bottom-r0.top-6,w=MICARD.offsetWidth,h=MICARD.offsetHeight;
 if(q.x<L-30||q.x>R+30||q.y<Tp-30||q.y>B+30){MICARD.style.visibility='hidden';LYCARD.key='';lyCardLead(null);return}
 function rel(r,m){return {left:r.left-r0.left-m,top:r.top-r0.top-m,right:r.right-r0.left+m,bottom:r.bottom-r0.top+m}}
 var own=MISEL.kind==='exp'?'importer':MISEL.id,bad=[],ownR=null,soft=[];
 [].forEach.call(GEOEL.querySelectorAll('.geolb.ly-pill .ly-fig'),function(b){var r=b.getBoundingClientRect();if(r.width<2||r.height<2)return;var x=rel(r,4);if(b.closest('.geolb').getAttribute('data-ly-id')===own)ownR=x;else bad.push(x)});
 GP.places.forEach(function(p){if(p.type==='farm')return;var s=GEOMAP.project([p.lon,p.lat]);soft.push({left:s.x-16,top:s.y-16,right:s.x+16,bottom:s.y+16})});
 if(MILAB){var sl=GEOMAP.project([MILAB.lon,MILAB.lat]);soft.push({left:sl.x-16,top:sl.y-16,right:sl.x+16,bottom:sl.y+16})}
 var dl=GLBL.dairy&&GLBL.dairy.firstChild;if(dl&&!GLBL.dairy.classList.contains('geooff')){var drr=dl.getBoundingClientRect();if(drr.width>1)soft.push(rel(drr,2))}
 var hard=[];['geokey','geonote','ly-keyb'].forEach(function(id){var e=$(id);if(e&&!e.hidden&&getComputedStyle(e).display!=='none'&&getComputedStyle(e).visibility!=='hidden'){var r=e.getBoundingClientRect();if(r.width>1)(id==='geokey'?soft:hard).push(rel(r,2))}});
 var atb=GEOEL.querySelector('.maplibregl-ctrl-bottom-right');if(atb){var atr=atb.getBoundingClientRect();if(atr.width>1)hard.push(rel(atr,4))}/* the map's credit: the card never sits under it */
 var key=[MISEL.id,Math.round(q.x),Math.round(q.y),w,h,Math.round(L),Math.round(R),Math.round(Tp),Math.round(B),bad.concat(ownR?[ownR]:[],hard).map(function(r){return Math.round(r.left)+','+Math.round(r.top)}).join(';'),soft.length].join('|');
 if(key!==LYCARD.key||!LYCARD.pos){LYCARD.key=key;
  var C=[[q.x+20,q.y-h/2],[q.x-20-w,q.y-h/2],[q.x-w/2,q.y+24],[q.x-w/2,q.y-24-h]],S=10,best=null;
  for(var y=Tp;y+h<=B;y+=S)for(var x=L;x+w<=R;x+=S)C.push([x,y]);
  C.forEach(function(c){var x=clamp(c[0],L,Math.max(L,R-w)),y=clamp(c[1],Tp,Math.max(Tp,B-h)),r={left:x,top:y,right:x+w,bottom:y+h};
   if(ownR&&lyBox(r,ownR))return;if(q.x>x-10&&q.x<x+w+10&&q.y>y-10&&q.y<y+h+10)return;/* never over its own badge or its own place */
   var nb=0,ns=0,crowd=0;bad.forEach(function(b){if(lyBox(r,b))nb++;else if(lyBox({left:r.left-40,top:r.top-40,right:r.right+40,bottom:r.bottom+40},b))crowd++});soft.forEach(function(b){if(lyBox(r,b))ns++});var nh=0;hard.forEach(function(b){if(lyBox(r,b))nh++});
   var d=Math.hypot(Math.max(x-q.x,0,q.x-(x+w)),Math.max(y-q.y,0,q.y-(y+h))),s=nb*1e6+nh*1e5+ns*500+d+crowd*25;
   if(!best||s<best.s)best={x:x,y:y,s:s,nb:nb}});
  if(!best)best={x:clamp(C[0][0],L,Math.max(L,R-w)),y:clamp(C[0][1],Tp,Math.max(Tp,B-h)),nb:-1};
  LYCARD.pos=[best.x,best.y];LYCARD.cov=best.nb}
 var p=LYCARD.pos,cx=clamp(q.x,p[0],p[0]+w),cy=clamp(q.y,p[1],p[1]+h);
 MICARD.style.transform='translate('+p[0].toFixed(1)+'px,'+p[1].toFixed(1)+'px)';MICARD.style.visibility='visible';
 lyCardLead(Math.hypot(cx-q.x,cy-q.y)>28?[q.x,q.y,cx,cy]:null)};
/* part o (L8c): the map's quiet furniture, only with the pills. The key is closed at load; the button "Key" at the bottom left opens it
   whole (today's entries) with the badges' meaning, above the button; a second press, Esc (after a card) or a click on the map closes it;
   the key and a card are never open together. The note sits beside the button. The dairy's label is one line ("Dairy · slicer 3: Listeria
   detected (first test)", or "Dairy · Taulov" on a day with no case); a click on it still goes inside (decision 7); its "i" opens the
   day's lines in the one card. The laboratory and the ways out are icons: their names are not drawn; each icon is a button (title, name
   read aloud) that opens today's click card, whose title is the name. On the customers view the farms are grey and their codes hidden. */
var LYMAP={key:false,keyb:null,ico:false,v6:null,inside:null,bot:'',click:false};
function lyKeyLines(){var x=DKEYEL.querySelector(':scope>.ly-keyx');if(!x){x=document.createElement('div');x.className='ly-keyx';DKEYEL.appendChild(x)}
 var red=!!GEOEL.querySelector('.geolb.ly-badge'),grey=!!GEOEL.querySelector('.geolb.ly-npill:not(.ly-nofig)'),
  h=(red?'<span class="ly-kx"><i class="ly-kp ly-kr">packs</i>Red badge: packs of the lots in the scope sent to this customer</span>':'')+(grey?'<span class="ly-kx"><i class="ly-kp">packs</i>Grey badge: packs delivered in the last 24 hours</span>':'');
 if(x.__h!==h){x.__h=h;x.innerHTML=h}x.hidden=!h}
function lyKeyPlace(){if(!LYMAP.key||!DKEYEL||!LYMAP.keyb)return;var b=LYMAP.keyb,h=DKEYEL.offsetHeight,top=Math.max(TOPI+8,b.offsetTop-h-8);
 if(DKEYEL.style.left!=='10px')DKEYEL.style.left='10px';if(DKEYEL.style.top!==top+'px')DKEYEL.style.top=top+'px';if(DKEYEL.style.visibility)DKEYEL.style.visibility=''}
function lyKeyShow(on){on=!!on;if(!DKEYEL||!LYMAP.keyb||LYMAP.key===on)return;LYMAP.key=on;if(on&&MISEL)miClose(true);
 DKEYEL.classList.toggle('ly-open',on);LYMAP.keyb.setAttribute('aria-expanded',String(on));if(on){lyKeyLines();lyKeyPlace()}dirty=true}
LYT.key=function(on){if(on===undefined)return LYMAP.key;lyKeyShow(on)};
var lyDKeyPlace0=dKeyPlace;dKeyPlace=function(){if(!LYT.pills||!LYMAP.keyb)return lyDKeyPlace0.apply(this,arguments);DKT=performance.now();if(LYMAP.key){lyKeyLines();lyKeyPlace()}};
/* one open thing: a card closes the key; a card opened afresh shows its normal day closed */
var lyMiOpen0=miOpen;miOpen=function(id){var was=MISEL&&MISEL.id,r=lyMiOpen0.apply(this,arguments);if(r&&LYT.pills){lyKeyShow(false);if(MISEL&&MISEL.id!==was)LYCARD.nd=null}return r};
var lyMiClose0=miClose;miClose=function(){if(LYT.pills)LYCARD.nd=null;return lyMiClose0.apply(this,arguments)};
/* Esc: the approval box, a card (today's miEsc), then the key, then a box, the reader, the sheet */
var lyMiEsc2=miEsc;miEsc=function(){if(!LYT.pills||!LYMAP.key||MISEL)return lyMiEsc2.apply(this,arguments);var ap=$('ly-approve');if(ap&&ap.open)return lyMiEsc2.apply(this,arguments);lyKeyShow(false);return true};
function lyStop(el){['mousedown','pointerdown','pointerup','mouseup','touchstart','dblclick','contextmenu'].forEach(function(t){el.addEventListener(t,function(e){e.stopPropagation()},t==='touchstart'?{passive:true}:false)})}
/* the laboratory and the four ways out: a button over each icon; their names on the map are not drawn */
function lyIconsInstall(){if(!GEOMAP||!GP||!MI_ON)return;if(MILBL&&!MILBL.classList.contains('ly-nolb'))MILBL.classList.add('ly-nolb');var L=[];
 if(MILAB&&!LYMAP.labIco){LYMAP.labIco=true;L.push(['lab',[MILAB.lon,MILAB.lat],MILAB.name,MILAB.town])}
 if(!LYMAP.ico){LYMAP.ico=true;
 GP.places.forEach(function(p){if(p.type!=='exit')return;var ex=GP.exits.filter(function(e){return e.id===p.id})[0]||{};L.push([p.id,[p.lon,p.lat],miName(p.id),'to '+(ex.to||'')+' · '+(ex.mode||'')]);if(GLBL[p.id])GLBL[p.id].classList.add('ly-nolb')});
 }
 L.forEach(function(x){var b=document.createElement('button'),nm=x[2]+(x[3]?' · '+x[3]:'');b.type='button';b.className='ly-ico';b.setAttribute('data-ly-ico',x[0]);b.title=nm;b.setAttribute('aria-label',nm);lyStop(b);
  b.addEventListener('click',function(e){e.stopPropagation();e.preventDefault();miToggle(x[0])});new maplibregl.Marker({element:b,anchor:'center'}).setLngLat(x[1]).addTo(GEOMAP);
  b.setAttribute('aria-label',nm)/* the marker's addTo names its element "Map marker": the icon's own name again */})}
/* the dairy's one line, written only when it changed */
function lyDairySync(){var e=GLBL.dairy,box=e&&e.firstChild;if(!box)return;var ln=box.querySelector(':scope>.ly-dl');
 if(!ln){box.insertAdjacentHTML('afterbegin','<span class="ly-dl"><b>Dairy</b> · <span class="ly-dl-t"></span><button type="button" class="ly-di" aria-label="The dairy today: its figures" title="The dairy today: its figures">i</button></span>');
  ln=box.querySelector(':scope>.ly-dl');var bi=ln.querySelector('.ly-di');lyStop(bi);bi.addEventListener('click',function(ev){ev.stopPropagation();ev.preventDefault();miToggle('dairy')});
  e.classList.add('ly-done');e.title='A click goes inside the dairy'}
 var src=GAL.src&&GAL.src.classList.contains('on')?GAL.src.textContent.trim():'',town=(((box.querySelector('.geot')||{}).textContent)||'').split(',')[0].trim(),
  h=src?'<span class="ly-dl-f">'+esc(src.charAt(0).toLowerCase()+src.slice(1))+'</span>':esc(town),t=ln.querySelector('.ly-dl-t');
 if(t.__h!==h){t.__h=h;t.innerHTML=h;dirty=true}}
function lyMapSync(){if(!LYT.pills||!GEOEL)return;
 if(!LYMAP.keyb&&DKEYEL){var b=document.createElement('button');b.type='button';b.id='ly-keyb';b.className='btn';b.textContent='Key';b.title='The key to the map';
  b.setAttribute('aria-expanded','false');b.setAttribute('aria-controls','geokey');lyStop(b);b.addEventListener('click',function(e){e.stopPropagation();lyKeyShow(!LYMAP.key)});stage.appendChild(b);LYMAP.keyb=b}
 var inside=GEO_O>=.5;if(inside!==LYMAP.inside){LYMAP.inside=inside;GEOEL.classList.toggle('ly-in',inside);if(LYMAP.keyb)LYMAP.keyb.hidden=inside;if(inside)lyKeyShow(false)}
 var bt=(10+BOT)+'px';if(LYMAP.keyb&&LYMAP.bot!==bt){LYMAP.bot=bt;LYMAP.keyb.style.bottom=bt}
 var v6=STOPS[lastStop]==='customers';if(v6!==LYMAP.v6){LYMAP.v6=v6;GEOEL.classList.toggle('ly-v6',v6)}
 if(!LYMAP.click&&GEOMAP){LYMAP.click=true;/* a click on the map, away from any place or vehicle, closes the card and the key */
  GEOMAP.on('click',function(e){if(!LYT.pills)return;var v=typeof twVehAt==='function'&&twVehAt(e),p=typeof twPlaceAt==='function'&&twPlaceAt(e);if(!v&&!p){if(MISEL)miClose();lyKeyShow(false)}})}
 lyIconsInstall();lyDairySync()}
var lyDesign1=geoDesign;geoDesign=function(L,t,s){if(LYT.pills)try{lyMapSync()}catch(e){if(!LYMAP.err){LYMAP.err=1;console.warn('layout map: '+e.message)}}var out=lyDesign1.apply(this,arguments);
 /* the farms' icons are smaller on the customers view: the size's trigger carries the view, or deck.gl would keep the last size */
 if(LYT.pills&&out&&out.map){out=out.map(function(l){if(!l||l.id!=='geo-places'||!l.clone)return l;var u=Object.assign({},l.props.updateTriggers||{});u.getSize=String(u.getSize||'')+'|'+(LYMAP.v6?6:0);
  if(!LYMAP.v6||!Array.isArray(l.props.data))return l.clone({updateTriggers:u});
  /* on the customers view the farms are a layer of their own, faint: they are not the subject of the view */
  var fa=l.props.data.filter(function(d){return d.k==='farm'}),cu=l.props.data.filter(function(d){return d.k!=='farm'});
  return [l.clone({id:'ly-farms',data:fa,opacity:.3,updateTriggers:u}),l.clone({data:cu,updateTriggers:u})]});out=[].concat.apply([],out)}
 if(LYT.on&&out&&out.push&&window.deck)try{out=out.concat([lyMilkLayer()])}catch(e){}return out};
var lyDPx0=dPx;dPx=function(k){return LYT.pills&&LYMAP.v6&&k==='farm'?12:lyDPx0.apply(this,arguments)};
/* the farms on the customers view: grey (the icon's own "dim" state); a followed lot's farms stay amber; never red (L0b) */
var lyDState0=dState;dState=function(p){var s=lyDState0.apply(this,arguments);return LYT.pills&&LYMAP.v6&&p&&p.type==='farm'&&s==='normal'?'dim':s};
LYT.farmStates=function(){var o={};(GP?GP.places:[]).forEach(function(p){if(p.type==='farm'){var s=dState(p);o[s]=(o[s]||0)+1}});return o};
LYKEYLOCAL.push('#ly-keyb','#geokey','#geomap .ly-ico','#geomap .ly-di','.micard');LYFLOAT+=',#ly-keyb,#geokey,#geomap .ly-ico,#geomap .ly-di';
/* part p (L9): "Show where the milk came from" (decision 3). In "How far", under "Where the milk came from": the switch #ly-milk (off at
   load); pressed, the farms of the trace of the AFFECTED lots (TW.affectedTrace, read today) get a calm ring on the map, from a layer of
   its own driven by LYMILK.farms (never GTR.hex: no farm code, round or road lights), and the note #ly-milk-note says, by the kind of the
   alarm, that the milk is not suspected, with the rule's count; the farm codes (today's #twin-farms) behind "Show the N farms". Unpressed:
   no ring, no note. The state survives a rewrite, a re-open and a step of the clock; it resets when no case is open at the clock shown. */
var LYMILK={on:false,farms:[],h:'',ringN:0,key:''};LYT.milk={on:false,farms:[]};
function lyMilkEq(e){var m=/^(SL|GR)-\d+$/.exec(e||'');return m?(m[1]==='SL'?'slicer':'grater'):'machine'}
function lyMilkHTML(parts){var sc=TW.scope,tr=TW.affectedTrace||{farms:[],customers:[]},tg=(sc&&sc.trigger)||{},na=((sc&&sc.affected)||[]).length,nf=(tr.farms||[]).length,on=LYMILK.on;
 var fm=parts&&parts.milk?/<p id="twin-farms">[\s\S]*?<\/p>/.exec(parts.milk):null;
 if(fm)fm=[fm[0].replace(' The milk is not suspected: the finding was made after pasteurisation.','')];/* the note says it: once */
 var cu=parts&&parts.milk?/<p id="twin-customers">[\s\S]*?<\/p>/.exec(parts.milk):null;
 var h='<p class="ly-milk-sw"><button type="button" id="ly-milk" class="btn" aria-pressed="'+on+'" aria-controls="ly-milk-note">'+(on?'Hide':'Show')+' where the milk came from</button></p>';
 var s=[];if(tg.kind==='product_result')s.push('A positive pack does not say where the contamination came in.','The milk is not suspected: in this dairy all milk is pasteurised before the cheese is made.');
 else s.push('The milk is not suspected. In this dairy all milk is pasteurised before the cheese is made, and the finding is on the '+lyMilkEq(tg.equipment)+', after that step.');
 var rec=nf?'For the record: '+lyN(nf,'farm','farms')+' supplied the milk of the '+lyN(na,'affected lot','affected lots')+'.':'The trace gives no farm for '+(na===1?'this lot':'these lots')+'.';
 h+='<div id="ly-milk-note"'+(on?'':' hidden')+'>'+s.map(function(x){return '<p>'+esc(x)+'</p>'}).join('')+'<p><span class="tw-mark rule">= Calculated by rule</span> '+esc(rec)+'</p>'+
  (nf&&fm?'<p class="ly-milk-more"><button type="button" class="ly-kind-toggle" data-ly-list="milk|farms" aria-expanded="false" aria-controls="ly-milk-farms" data-show="Show the '+lyN(nf,'farm','farms')+'" data-hide="Hide the '+lyN(nf,'farm','farms')+'">Show the '+lyN(nf,'farm','farms')+'</button>'+
   ' · <a href="#" class="ly-milk-go" data-ly-milk="1">Show the farms on the map</a></p><div id="ly-milk-farms" hidden>'+fm[0]+'</div>':(fm?'<div hidden>'+fm[0]+'</div>':''))+'</div>'+(cu?cu[0]:'');
 return h}
/* the trace's farms on the map: positions known on the map only; the state is dropped when no case is open at the clock shown */
function lyMilkSync(parts){var pl=$('ly-milk-place');if(!LYT.on||!pl)return;var st=LYT.model().state;
 if(st!=='case'&&LYMILK.on){LYMILK.on=false;dirty=true}
 var tr=TW.affectedTrace||{farms:[]};LYMILK.farms=LYMILK.on?(tr.farms||[]).slice():[];LYT.milk={on:LYMILK.on,farms:LYMILK.farms.slice()};
 var h=st==='case'&&TW.scope?lyMilkHTML(parts||lyScopeParts()):'';if(h!==LYMILK.h){LYMILK.h=h;pl.innerHTML=h;dirty=true}lyToggleSync(pl)}
var lyFarMilk0=lyFarMilkHTML;lyFarMilkHTML=function(parts){if(!LYT.on||!parts||!parts.milk)return lyFarMilk0.apply(this,arguments);return '<h4>Where the milk came from</h4>'};
var lyFarSync0=lyFarSync;lyFarSync=function(){var r=lyFarSync0.apply(this,arguments);if(LYT.on&&TW.ready)lyMilkSync();return r};
document.addEventListener('click',function(e){if(!LYT.on||!e.target.closest)return;var b=e.target.closest('#ly-milk');if(!b)return;
 LYMILK.on=!LYMILK.on;lyMilkSync();var n=$('ly-milk');if(n)n.focus();dirty=true;render()});
/* the ring layer (views on the map ground, the map's own farms only); the farm icons keep their colour */
function lyMilkLayer(){var d=[];if(LYMILK.on&&GEO_O<.5)LYMILK.farms.forEach(function(id){var p=GPL[id];if(p&&p.type==='farm')d.push({p:[p.lon,p.lat],id:id})});LYMILK.ringN=d.length;
 var r=dPx('farm')/2+5;return new deck.ScatterplotLayer({id:'ly-milk-rings',data:d,getPosition:function(x){return x.p},radiusUnits:'pixels',getRadius:r,filled:false,stroked:true,
  lineWidthUnits:'pixels',getLineWidth:LYMAP.v6?1.6:2.2,getLineColor:[63,108,155,LYMAP.v6?190:220],billboard:true,parameters:{depthTest:false},updateTriggers:{getRadius:r,getLineWidth:LYMAP.v6,getLineColor:LYMAP.v6}})}
LYT.milkRings=function(){return LYMILK.ringN};
LYT.card=function(){if(!MICARD||!MISEL||MICARD.style.visibility!=='visible')return null;var r=MICARD.getBoundingClientRect();return {id:MISEL.id,kind:MISEL.kind,rect:[r.left,r.top,r.right,r.bottom],covers:LYCARD.cov,text:MICARD.textContent}};
/* the layout's CSS: every rule starts with body.lyB (later parts add theirs here) */
(function(){var css=document.createElement('style');css.id='ly-css';css.textContent=
 /* the one row: at most 56 px; the only solid colour is the active view */
 'body.lyB #simctl{position:relative;z-index:60;flex-wrap:nowrap;height:56px;max-height:56px;box-sizing:border-box;padding:0 12px;gap:8px;row-gap:0;overflow:visible;white-space:nowrap}'+
 'body.lyB #simstops{order:1;gap:4px}body.lyB #simctl .ly-sep{order:2;flex:none;width:1px;height:26px;background:var(--line)}body.lyB #simplay{order:3}body.lyB #simspd{order:4}'+
 'body.lyB #simtl{order:5;flex:1 1 auto;min-width:200px}body.lyB #simfolb{order:6}body.lyB #ly-morew{order:7;position:relative;flex:none}'+
 'body.lyB #simctl #simalmb,body.lyB #simctl #simnotb,body.lyB #simctl #simjmp,body.lyB #simctl .simalml{display:none!important}'+
 'body.lyB #simctl .btn{height:30px;box-sizing:border-box;padding:0 12px;border:1px solid var(--line);border-radius:6px;background:var(--paper);color:var(--ink);font:600 13px/1 var(--body);display:inline-flex;align-items:center;gap:6px}'+
 'body.lyB #simstops .btn{height:30px;padding:0 10px 0 5px;border-radius:999px;font:500 13px/1 var(--body);line-height:1}'+
 'body.lyB #simstops .btn b{width:18px;height:18px;line-height:18px;border-radius:9px;background:var(--bg);color:var(--muted);margin-right:0;font-size:11px}'+
 'body.lyB #simstops .btn.sel{background:var(--primary);border-color:var(--primary);color:#fff}body.lyB #simstops .btn.sel b{background:rgba(255,255,255,.22);color:#fff}'+
 'body.lyB .ly-ws{display:none}body.lyB #simctl.lyCompact #simstops .btn:not(.sel) .ly-wf{display:none}body.lyB #simctl.lyCompact #simstops .btn:not(.sel) .ly-ws{display:inline}'+
 'body.lyB #simplay{background:var(--paper)!important;color:var(--ink)!important;border-color:var(--line)!important;min-width:64px!important;justify-content:center}'+
 'body.lyB #simspd{gap:3px}body.lyB #simspd .btn{padding:0 9px;border-radius:999px;font-weight:500}body.lyB #simspd .btn.sel{background:#EAF3FC;color:var(--primary);border-color:var(--primary)}'+
 'body.lyB #simfolb{border-color:var(--primary);color:var(--primary)}body.lyB #simfolb.sel{background:#E6EFF8;color:var(--primary);border-color:var(--primary);box-shadow:inset 0 2px 4px rgba(15,95,168,.16)}'+
 'body.lyB #ly-more[aria-expanded="true"]{border-color:var(--primary);color:var(--primary)}'+
 /* part c: the speed chip and its box; the thin line; the clock button, its box and the notes by it */
 'body.lyB #ly-speedw{order:4;position:relative;flex:none}body.lyB #simtl #ly-clockw{position:absolute;right:0;top:2px;z-index:2}'+
 'body.lyB #simctl #ly-speed{border-radius:999px;font-weight:500;padding:0 11px}body.lyB #simctl .btn:disabled{opacity:.55;cursor:not-allowed}'+
 'body.lyB #ly-speed[aria-expanded="true"],body.lyB #ly-clock[aria-expanded="true"]{border-color:var(--primary);color:var(--primary)}'+
 'body.lyB #ly-speedbox{display:none;position:absolute;left:0;top:calc(100% + 6px);z-index:70;padding:6px;background:var(--paper);border:1px solid var(--line);border-radius:8px;box-shadow:0 4px 16px rgba(22,32,47,.16),0 1px 3px rgba(22,32,47,.1)}'+
 'body.lyB #ly-speedbox.on{display:block}body.lyB #ly-speedbox #simspd{display:flex;flex-direction:column;gap:2px}'+
 'body.lyB #ly-speedbox #simspd .btn{width:100%;justify-content:flex-start;border:0;border-radius:6px;background:none;font-weight:500;padding:0 12px}'+
 'body.lyB #ly-speedbox #simspd .btn:hover{background:var(--bg)}body.lyB #ly-speedbox #simspd .btn.sel{background:#EAF3FC;color:var(--primary);font-weight:700}'+
 'body.lyB #simtl{height:52px;margin:0 4px}'+
 'body.lyB #simsl{top:22px;height:16px;-webkit-appearance:none;appearance:none;background:transparent;cursor:pointer}'+
 'body.lyB #simsl::-webkit-slider-runnable-track{height:2px;border-radius:1px;background:linear-gradient(to right,var(--primary) 0,var(--primary) var(--lyp,0%),#C9D3DE var(--lyp,0%),#C9D3DE 100%)}'+
 'body.lyB #simsl::-webkit-slider-thumb{-webkit-appearance:none;width:12px;height:12px;margin-top:-5px;border-radius:50%;background:var(--paper);border:2px solid var(--primary);box-sizing:border-box}'+
 'body.lyB #simsl::-moz-range-track{height:2px;background:#C9D3DE}body.lyB #simsl::-moz-range-progress{height:2px;background:var(--primary)}body.lyB #simsl::-moz-range-thumb{width:12px;height:12px;border-radius:50%;background:var(--paper);border:2px solid var(--primary)}'+
 'body.lyB #simtl .mk{top:23px;width:8px;height:16px;margin-left:-4px;padding:0!important;font-size:0;line-height:0;transform:none!important;pointer-events:auto}'+
 'body.lyB #simtl .mk::after{top:0;left:3px!important;right:auto!important;height:16px;width:2px;opacity:.9}'+
 'body.lyB #simtl .csmk{top:33px;height:4px}body.lyB #simtl .csmk.v{top:33px}body.lyB #simtl .dl{top:38px;font-size:10px;line-height:12px}'+
 'body.lyB #simctl #ly-clock{height:22px;gap:4px;padding:0 7px 0 9px;border-radius:999px;font:600 12px/1 var(--body)}body.lyB #ly-clock .ly-car{font-size:11px;color:var(--muted)}'+
 'body.lyB #ly-clockpop{position:absolute;right:0;top:58px;z-index:70;width:max-content;max-width:min(400px,90vw);display:flex;flex-direction:column;align-items:flex-end;gap:6px;white-space:normal}'+
 'body.lyB #ly-clockbox{display:none;width:max-content;padding:12px 14px;background:var(--paper);border:1px solid var(--line);border-radius:8px;box-shadow:0 4px 16px rgba(22,32,47,.16),0 1px 3px rgba(22,32,47,.1)}'+
 'body.lyB #ly-clockbox.on{display:block}body.lyB #ly-clockbox h4{margin:0 0 8px;font:700 13px/1.3 var(--body);color:var(--ink)}'+
 'body.lyB #ly-clockbox .ly-cbrow{display:flex;align-items:center;gap:8px}body.lyB #ly-clockbox label{display:flex;align-items:center;gap:6px;font-size:12.5px;color:var(--muted)}'+
 'body.lyB #ly-clockbox #twin-jump{height:30px;box-sizing:border-box;padding:0 6px;border:1px solid var(--line);border-radius:6px;font:13px var(--body);color:var(--ink)}'+
 'body.lyB #ly-clockbox #twin-go{background:var(--primary);border-color:var(--primary);color:#fff}body.lyB #ly-clockbox #twin-go:disabled{background:var(--paper);color:var(--muted);border-color:var(--line);cursor:not-allowed}'+
 'body.lyB #ly-clocknote{display:flex;flex-direction:column;align-items:flex-end;gap:4px;max-width:380px}body.lyB #ly-clocknote:not(:has(>:not([hidden]))){display:none}'+
 'body.lyB #ly-clocknote>*{display:block;margin:0;padding:5px 10px;border:1px solid #F0C078;border-radius:8px;background:#FFF4E4;color:var(--ink);font:600 12px/16px var(--body);text-align:left;box-shadow:0 1px 3px rgba(22,32,47,.12)}'+
 'body.lyB #ly-clocknote>[hidden]{display:none!important}'+
 /* part d: the bottom line, 36 px; the clock strong, not huge, never red */
 'body.lyB #bar{height:36px;box-sizing:border-box;overflow:hidden}'+
 'body.lyB #bar #cap{height:35px;box-sizing:border-box;padding:0 12px;gap:14px;display:flex;align-items:center;white-space:nowrap;overflow:hidden}'+
 'body.lyB #cap #sid,body.lyB #cap #sid.al{flex:none;font:700 15px/1 var(--heading)!important;color:var(--ink)!important;min-width:0!important}'+
 'body.lyB #cap #ct{display:none!important}'+
 'body.lyB #ly-said{flex:0 1 auto;min-width:0;overflow:hidden;font:400 13px/1.2 var(--body);color:var(--ink)}body.lyB #ly-said[hidden]{display:none}'+
 'body.lyB #ly-chip{flex:none;margin-left:auto;height:22px;box-sizing:border-box;padding:0 9px;border:1px solid var(--line);border-radius:999px;background:var(--bg);color:var(--muted);font:600 12px/20px var(--body);cursor:pointer;white-space:nowrap}'+
 'body.lyB #ly-chip:hover{border-color:#b9c4cd}body.lyB #ly-chip.ly-fault{background:#FFF1F1;border-color:#A4262C;color:#A4262C}'+
 'body.lyB #ly-marks{flex:none;display:flex;align-items:center;gap:6px}body.lyB #ly-marks .ly-who{font-size:12px;color:var(--muted)}'+
 'body.lyB #ly-marks .tw-mark{padding:1px 6px;font:700 12px/16px var(--body);white-space:nowrap}'+
 '@media (max-width:1399px){body.lyB #ly-marks .ly-who{display:none}}'+
 /* part h: the places and the reader */
 'body.lyB #ly-notices-top{display:none}body.lyB #simdrawer[data-ly-sheet="notices"] #ly-notices-top{display:block}body.lyB #ly-notices-top:empty{display:none!important}'+
 'body.lyB .ly-slot:empty,body.lyB .ly-slot-check:empty{display:none}body.lyB #ly-slot-status{font-size:12px;color:var(--muted)}'+
 'body.lyB #ly-reader{position:absolute;z-index:7;top:8px;bottom:8px;left:8px;right:8px;max-width:720px;margin-left:auto;display:flex;flex-direction:column;background:#fff;border:1px solid var(--line);border-radius:12px;box-shadow:0 6px 18px rgba(22,32,47,.18)}'+
 'body.lyB #stage.simdr #ly-reader{right:384px}body.lyB #ly-reader[hidden]{display:none}'+
 'body.lyB #ly-reader-hd{flex:none;display:flex;align-items:center;gap:8px;padding:10px 12px 8px 16px;border-bottom:1px solid var(--line)}'+
 'body.lyB #ly-reader-title{flex:1;margin:0;font:700 11px/1.2 var(--body);letter-spacing:.05em;text-transform:uppercase;color:var(--muted)}'+
 'body.lyB #ly-reader-body{flex:1 1 auto;min-height:0;overflow:auto;padding:12px 16px 16px;font:13px/18px var(--body);color:var(--ink);overflow-wrap:anywhere}'+
 /* part i: the proposals by kind, their lists, a recorded decision's line */
 'body.lyB .ly-kinds-note{margin:2px 0 6px!important;font-size:12.5px;line-height:17px}body.lyB #ly-kinds{margin:0 0 12px}body.lyB .ly-kinds-none{margin:4px 0!important;color:var(--muted)}'+
 'body.lyB .ly-kind{padding:8px 0 9px;border-top:1px solid var(--line)}body.lyB .ly-kind:last-child{border-bottom:1px solid var(--line)}'+
 'body.lyB .ly-kind-hd{display:flex;align-items:center;justify-content:space-between;gap:8px}body.lyB .ly-kind-hd .tw-mark{padding:1px 6px;font:700 12px/16px var(--body)}'+
 'body.lyB #simdrawer .ly-kind-approve{flex:none;height:26px;padding:0 12px;border:1px solid var(--primary);border-radius:6px;background:var(--paper);color:var(--primary);font:600 12.5px/1 var(--body);white-space:nowrap;cursor:pointer}'+
 'body.lyB #simdrawer .ly-kind-approve:hover:not(:disabled){background:#EAF3FC}body.lyB #simdrawer .ly-kind-approve:disabled{border-color:var(--line);color:var(--muted);background:var(--bg);cursor:not-allowed}'+
 'body.lyB #simdrawer .ly-kind-t{margin:6px 0 2px;font:600 13.5px/18px var(--body);color:var(--ink);overflow-wrap:anywhere}body.lyB .ly-kind-n:empty{display:none}'+
 'body.lyB #simdrawer .ly-kind-s{margin:0;font-size:12.5px;line-height:17px;color:var(--muted);overflow-wrap:anywhere}body.lyB .ly-kind-at{white-space:nowrap}'+
 'body.lyB .ly-kind-toggle{display:inline-block;margin:3px 0 0;padding:0;border:0;background:none;color:var(--primary);font:600 12.5px/18px var(--body);text-decoration:underline;cursor:pointer}'+
 'body.lyB .ly-kind-toggle:focus-visible{outline:2px solid var(--primary);outline-offset:2px}'+
 'body.lyB .ly-kind-list{margin:6px 0 0;padding:4px 8px;border-radius:6px;background:var(--bg)}body.lyB .ly-kind-list[hidden],body.lyB .ly-dec-list[hidden]{display:none}'+
 'body.lyB #simdrawer .ly-kl-why{margin:2px 0 4px;font-size:12px;line-height:16px;color:var(--muted)}'+
 'body.lyB .ly-krow{display:grid;grid-template-columns:auto minmax(0,1fr) auto;column-gap:7px;align-items:baseline;padding:4px 0;border-top:1px solid var(--line);font-size:12.5px;line-height:17px;cursor:pointer}'+
 'body.lyB .ly-krow:first-of-type{border-top:0}body.lyB .ly-krow input{margin:0;align-self:center}body.lyB .ly-kr-m{min-width:0;overflow-wrap:anywhere}body.lyB .ly-kr-at{color:var(--muted);font-size:12px;white-space:nowrap}'+
 'body.lyB .ly-kr-sub,body.lyB .ly-kr-why{grid-column:2/4;color:var(--muted);font-size:12px;line-height:16px;overflow-wrap:anywhere}'+
 'body.lyB .ly-g-affected{color:#A4262C}body.lyB .ly-g-uncertain{color:#A3520A}body.lyB .ly-g-suspect{color:#6B4FBB}'+
 'body.lyB .ly-kind-msg{margin:4px 0 0!important;font-size:12.5px;line-height:17px}body.lyB .ly-kind-msg:empty{display:none}'+
 'body.lyB .ly-decision{padding:6px 0;border-bottom:1px solid var(--line);font-size:12.5px;line-height:18px;overflow-wrap:anywhere}body.lyB .ly-decgroup .ly-decision{border-bottom:0;padding-bottom:0}'+
 'body.lyB .ly-decision .tw-mark{padding:0 5px;font:700 11.5px/15px var(--body);margin-right:2px}body.lyB .ly-dec-l1,body.lyB .ly-dec-via{display:block}body.lyB .ly-dec-via{color:var(--muted);font-size:12px}'+
 'body.lyB .ly-decgroup{padding:0 0 6px;border-bottom:1px solid var(--line)}body.lyB .ly-dec-list{margin:4px 0 0;padding:4px 8px 4px 22px;border-radius:6px;background:var(--bg);font-size:12px;line-height:17px}'+
 /* part i2: the approval box; the signature's line inside Your decisions (twin-decisions.js sigHTML puts a <br> after it) */
 'body.lyB .ly-kinds-back{margin:0 0 6px!important;padding:5px 8px;border:1px solid #F0C078;border-radius:6px;background:#FFF4E4;font-size:12.5px;line-height:17px}'+
 'body.lyB .twd-sig>.ly-decision{padding:0;border:0}body.lyB .twd-sig>.ly-decision+br{display:none}'+
 'body.lyB #ly-approve{width:min(520px,calc(100vw - 32px));max-height:calc(100vh - 32px);box-sizing:border-box;padding:0;border:1px solid var(--line);border-radius:10px;box-shadow:0 10px 30px rgba(22,32,47,.25);color:var(--ink);font:13px/18px var(--body)}'+
 'body.lyB #ly-approve::backdrop{background:rgba(22,32,47,.28)}body.lyB #ly-approve form{display:flex;flex-direction:column;max-height:calc(100vh - 34px);box-sizing:border-box;padding:14px 18px 14px}'+
 'body.lyB #ly-approve h3{flex:none;margin:0 0 8px;font:700 15px/20px var(--heading)}body.lyB #ly-approve-what{flex:0 1 auto;min-height:0;display:flex;flex-direction:column}'+
 'body.lyB #ly-approve-what p{flex:none;margin:0 0 4px}body.lyB .ly-ap-kind .tw-mark{padding:0 5px;font:700 11.5px/15px var(--body);margin-right:2px}'+
 'body.lyB .ly-ap-count{font-weight:600}body.lyB .ly-ap-touch,body.lyB .ly-ap-why,body.lyB .ly-ap-left{color:var(--muted);overflow-wrap:anywhere}'+
 'body.lyB .ly-ap-list{flex:0 1 auto;min-height:64px;max-height:clamp(64px,calc(100vh - 470px),300px);overflow:auto;margin:2px 0 6px;padding:4px 8px 4px 24px;border:1px solid var(--line);border-radius:6px;background:var(--bg);font-size:12.5px;line-height:17px}'+
 'body.lyB .ly-ap-list li{padding:1px 0;overflow-wrap:anywhere}body.lyB .ly-ap-rwhy{color:var(--muted)}'+
 'body.lyB .ly-ap-note{padding:4px 0 2px}'+
 'body.lyB .ly-ap-in{flex:none;display:flex;flex-direction:column;gap:2px;margin:6px 0 0;font-size:12.5px;color:var(--muted)}'+
 'body.lyB .ly-ap-in input{height:30px;box-sizing:border-box;padding:0 8px;border:1px solid var(--line);border-radius:6px;font:13px var(--body);color:var(--ink)}'+
 'body.lyB #ly-approve-error{flex:none;margin:6px 0 0;color:#A4262C;font-weight:600}body.lyB #ly-approve-error:empty,body.lyB #ly-approve-progress:empty{display:none}'+
 'body.lyB #ly-approve-progress{flex:none;margin:6px 0 0;font-weight:600}'+
 'body.lyB .ly-ap-btns{flex:none;display:flex;gap:8px;margin-top:10px}body.lyB .ly-ap-btns .btn{height:30px;padding:0 14px;border:1px solid var(--line);border-radius:6px;background:var(--paper);font:600 13px/1 var(--body);cursor:pointer}'+
 'body.lyB #ly-approve-ok{background:var(--primary)!important;border-color:var(--primary)!important;color:#fff!important}body.lyB .ly-ap-btns .btn:disabled{opacity:.55;cursor:not-allowed}'+
 /* part j: What was found by the record's stage; the history in words */
 'body.lyB #ly-s-found #s6door,body.lyB #simalog,body.lyB .ly-hist-sec>h4{display:none!important}'+
 'body.lyB #ly-found-head{margin:0 0 10px;font-size:13px;line-height:18px}body.lyB #ly-found-head p{margin:0 0 4px;overflow-wrap:anywhere}'+
 'body.lyB #ly-found-head .ly-src{display:inline-block;margin-right:4px;padding:0 6px;border-radius:4px;background:#EEF1F5;color:#53617A;font:600 11px/17px var(--body)}'+
 'body.lyB .ly-f-rec,body.lyB .ly-f-contact{color:var(--muted);font-size:12px;line-height:17px}body.lyB .ly-f-none{color:var(--muted)}'+
 'body.lyB #ly-history .ly-h-sum{margin:2px 0 6px;font-size:12.5px;line-height:17px}body.lyB .ly-hist{margin:0;padding:0;list-style:none;font-size:12.5px;line-height:17px}'+
 'body.lyB .ly-hist li{padding:4px 0;border-top:1px solid var(--line);overflow-wrap:anywhere}body.lyB .ly-hist li:first-child{border-top:0}body.lyB .ly-h-t{color:var(--muted);white-space:nowrap}'+
 'body.lyB .ly-hist li.ly-h-own{color:var(--ink);border-left:3px solid #D13438;padding-left:7px}body.lyB .ly-h-none{color:var(--muted);font-size:12.5px}'+
 /* part k: the agents in one line each; the reader of a run */
 'body.lyB .ly-agents{margin-top:12px;padding-top:8px}body.lyB .ly-agents>p{margin:0 0 6px!important;font-size:12.5px;line-height:17px;color:var(--muted)}'+
 'body.lyB .ly-agent{padding:7px 0;border-top:1px solid var(--line);font-size:12.5px;line-height:17px}body.lyB .ly-agent .twa-line,body.lyB .ly-agent .twd-line{margin:0!important}'+
 'body.lyB .ly-agent-hd{display:flex;align-items:center;gap:6px}body.lyB .ly-agent-hd .tw-mark{padding:0 5px;font:700 11.5px/15px var(--body)}'+
 'body.lyB #simdrawer .ly-agent-read{margin-left:auto;flex:none;height:24px;padding:0 12px;border:1px solid var(--primary);border-radius:6px;background:var(--paper);color:var(--primary);font:600 12px/1 var(--body);cursor:pointer}'+
 'body.lyB #simdrawer .ly-agent-main{margin:4px 0 2px!important;color:var(--ink);overflow-wrap:anywhere}body.lyB #simdrawer .ly-agent-meta{margin:0!important;color:var(--muted);font-size:12px}'+
 'body.lyB .ly-agent .twa-line[data-twa-state="running"]{margin-top:4px!important}body.lyB .ly-agent-drop{margin:2px 0 0!important}'+
 'body.lyB #ly-reader-body .ly-rd-run{margin:0 0 8px}body.lyB #ly-reader-body .ly-rd-run .twa-line{margin:0}'+
 'body.lyB #ly-reader-body .tw-agent-run{border:0;padding:0;margin:0}body.lyB #ly-reader-body .ly-rd-others{margin:10px 0 0;padding-top:8px;border-top:1px solid var(--line)}'+
 'body.lyB #ly-reader-body .ly-rd-others ul{margin:6px 0 0;padding-left:18px}body.lyB #ly-reader-body .ly-rd-other{border:0;background:none;padding:2px 0;color:var(--primary);text-decoration:underline;cursor:pointer;font:13px var(--body);text-align:left}'+
 /* part l: How far; and the sheet's sticky head covers what scrolls under it (the drawer's top padding is 10 px) */
 'body.lyB #simdrawer .simdh{top:-10px}'+
 'body.lyB #ly-far-top h4,body.lyB #ly-far-rule h4,body.lyB #ly-far-milk h4{margin:10px 0 4px}body.lyB #ly-far-top h4:first-child{margin-top:0}'+
 'body.lyB .ly-far-line{margin:0 0 6px!important;font-size:12.5px;line-height:17px}body.lyB .ly-far-line .tw-mark{padding:0 5px;font:700 11.5px/15px var(--body);margin-right:2px}'+
 'body.lyB .ly-bar.ly-bar-big{display:flex;height:12px;margin:4px 0 6px;border-radius:4px}'+
 'body.lyB .ly-far-leg{margin:0 0 8px;padding:0;list-style:none;font-size:12.5px;line-height:18px}body.lyB .ly-far-leg li{display:flex;align-items:center;gap:7px}'+
 'body.lyB .ly-far-leg i{flex:none;width:10px;height:10px;border-radius:2px}body.lyB .ly-far-leg span{flex:1}body.lyB .ly-far-leg b{font-weight:700}'+
 'body.lyB .ly-cust-rows{display:flex;flex-direction:column}body.lyB .ly-cust{display:grid;grid-template-columns:minmax(0,1fr) auto;column-gap:8px;width:100%;margin:0;padding:6px 6px;border:0;border-top:1px solid var(--line);background:none;text-align:left;font:12.5px/17px var(--body);color:var(--ink);cursor:pointer;border-radius:0}'+
 'body.lyB .ly-cust:hover{background:var(--bg)}body.lyB .ly-cust[aria-pressed="true"]{background:#E6EFF8;box-shadow:inset 3px 0 0 var(--primary)}body.lyB .ly-cust:focus-visible{outline:2px solid var(--primary);outline-offset:-2px}'+
 'body.lyB .ly-cust-n{min-width:0;overflow-wrap:anywhere}body.lyB .ly-cust-p{font-weight:700;white-space:nowrap}body.lyB .ly-cust-s{grid-column:1/3;color:var(--muted);font-size:12px;overflow-wrap:anywhere}'+
 'body.lyB .ly-far-ch{display:flex;justify-content:space-between;align-items:baseline}body.lyB .ly-far-ph{font:600 11px/1 var(--body);letter-spacing:.04em;text-transform:uppercase;color:var(--muted)}body.lyB .ly-far-foot{margin:4px 0 8px!important;color:var(--muted);font-size:12px;line-height:16px}'+
 'body.lyB #simasecCall>h4,body.lyB #simasecCall>p.sub,body.lyB #s6call>.simcall[data-s6c]{display:none!important}'+
 'body.lyB .ly-far-notes p{margin:0 0 6px!important;font-size:12.5px;line-height:17px}'+
 'body.lyB .ly-why{margin:0 0 6px;padding:0;list-style:none;font-size:12.5px;line-height:17px}body.lyB .ly-why li{padding:5px 0;border-top:1px solid var(--line);overflow-wrap:anywhere}'+
 'body.lyB .ly-why-lots{display:block;margin-top:4px}body.lyB .ly-why-lots[hidden]{display:none}body.lyB .ly-far-lots-t{margin:6px 0!important}body.lyB #ly-far-lots[hidden]{display:none}'+
 'body.lyB #ly-milk-place:empty{display:none}'+
 /* part g: one section of the alarm pane per sheet */
 'body.lyB #simpA>.ly-s{display:none}body.lyB #simdrawer[data-ly-sheet="found"] #ly-s-found,body.lyB #simdrawer[data-ly-sheet="far"] #ly-s-far,body.lyB #simdrawer[data-ly-sheet="waits"] #ly-s-waits{display:block}'+
 'body.lyB #simahd{display:none}body.lyB #ly-back{margin:0 0 8px}body.lyB #ly-back[hidden]{display:none}'+
 /* part f: the sheet's head (today's tab row and Close stay in the page, hidden) */
 'body.lyB #simdrawer .simtabs,body.lyB #simdrawer #simdrx{display:none!important}body.lyB #simdrawer .simdh{margin:-10px -16px 8px;padding:10px 12px 8px 16px;border-bottom:1px solid var(--line)}'+
 'body.lyB #ly-sheethd{display:flex;align-items:center;gap:8px;width:100%}body.lyB #ly-sheet-title{flex:1;margin:0;font:700 11px/1.2 var(--body);letter-spacing:.05em;text-transform:uppercase;color:var(--muted);white-space:nowrap;outline:none}'+
 'body.lyB #ly-sheet-title:focus-visible{outline:2px solid var(--primary);outline-offset:2px}body.lyB #ly-sheet-close{flex:none}'+
 /* part e: the strip, at most 92 px; three tiles of equal width and the small cell; the waits tile is the call to action */
 'body.lyB #ly-strip{flex:none;position:relative;z-index:15;display:grid;grid-template-columns:repeat(3,minmax(0,1fr)) auto;gap:8px;height:92px;box-sizing:border-box;padding:4px 12px;background:var(--paper);border-bottom:1px solid var(--line)}'+
 'body.lyB #ly-strip[hidden]{display:none}'+
 'body.lyB .ly-tile{display:flex;flex-direction:column;justify-content:flex-start;gap:2px;min-width:0;margin:0;padding:4px 10px;border:1px solid var(--line);border-radius:8px;background:var(--paper);color:var(--ink);font:13px/1.2 var(--body);text-align:left;cursor:pointer;overflow:hidden}'+
 'body.lyB .ly-tile:hover{border-color:#b9c4cd;background:#fbfcfd}body.lyB .ly-tile:focus-visible,body.lyB .ly-sb:focus-visible{outline:2px solid var(--primary);outline-offset:2px}'+
 'body.lyB .ly-tile.ly-cta{border:2px solid var(--primary);padding:3px 9px;background:#f5f9fd}body.lyB .ly-tile.ly-cta:hover{background:#edf4fb}body.lyB .ly-cta .ly-lbl,body.lyB .ly-cta .ly-arr{color:var(--primary)}'+
 'body.lyB #ly-strip.ly-one .ly-tile.ly-wide{grid-column:span 2}'+
 'body.lyB .ly-tile[aria-pressed="true"],body.lyB .ly-sb[aria-pressed="true"]{background:#e6eff8;border-color:var(--primary);box-shadow:inset 0 2px 4px rgba(15,95,168,.16)}'+
 'body.lyB .ly-lbl{flex:none;display:flex;align-items:center;gap:6px;height:14px;font:700 10.5px/14px var(--body);letter-spacing:.05em;text-transform:uppercase;color:var(--muted);white-space:nowrap}'+
 'body.lyB .ly-arr{margin-left:auto;font:700 15px/1 var(--body);color:var(--muted)}body.lyB .ly-arr::before{content:"\\203A"}'+
 'body.lyB [aria-pressed="true"] .ly-arr::before{content:"\\00D7"}'+
 'body.lyB .ly-line{flex:none;display:flex;align-items:center;gap:6px;min-width:0;height:19px;white-space:nowrap;overflow:hidden}'+
 'body.lyB .ly-t{flex:none;white-space:nowrap}body.lyB .ly-t b{font-weight:700}body.lyB .ly-strong{font-weight:700}body.lyB .ly-alt{display:none}body.lyB .ly-alt.ly-on{display:inline}'+
 'body.lyB #ly-tile-found .ly-line:nth-child(2) .ly-t{font-size:14px}body.lyB #ly-tile-found .ly-line:nth-child(2) .ly-alt+.ly-alt{font-size:13px}'+
 'body.lyB .ly-mut{color:var(--muted);font-size:12px}body.lyB .ly-slotrow{height:15px;font-size:12px;color:var(--muted)}'+
 'body.lyB .ly-src{flex:none;padding:0 6px;border-radius:4px;background:#EEF1F5;color:#53617A;font:600 11px/17px var(--body)}'+
 'body.lyB .tw-mark.ly-mks{flex:none;display:inline-flex;align-items:center;justify-content:center;box-sizing:border-box;width:18px;height:18px;padding:0;font:700 11px/1 var(--body)}'+
 'body.lyB .tw-mark.ly-mks.person{border-width:3px}'+
 'body.lyB .ly-bar{flex:none;display:flex;gap:2px;height:6px;margin:2px 0 1px;border-radius:3px;overflow:hidden;background:#EEF1F5}body.lyB .ly-bar>span{display:block;height:100%}'+
 'body.lyB .ly-seg-store{background:repeating-linear-gradient(135deg,#6b7885 0 3px,#9aa6b1 3px 6px)}body.lyB .ly-seg-truck{background:repeating-linear-gradient(135deg,#D13438 0 3px,#f0b9ba 3px 6px)}body.lyB .ly-seg-cust{background:#D13438}'+
 'body.lyB .ly-leg{height:15px;font-size:12px;color:var(--muted)}body.lyB .ly-leg .ly-t{gap:10px}body.lyB .ly-leg .ly-t>span{display:inline-flex;align-items:center;gap:4px}'+
 'body.lyB .ly-leg .ly-alt.ly-on{display:inline-flex}'+
 'body.lyB .ly-leg i{display:inline-block;width:9px;height:9px;border-radius:2px}body.lyB .ly-leg b{color:var(--ink)}'+
 'body.lyB .ly-small{display:flex;flex-direction:column;justify-content:center;gap:5px;width:104px}'+
 'body.lyB .ly-sb{display:flex;align-items:center;justify-content:space-between;height:27px;padding:0 10px;border:1px solid var(--line);border-radius:6px;background:var(--paper);color:var(--ink);font:600 13px/1 var(--body);cursor:pointer;white-space:nowrap}body.lyB .ly-sb .ly-arr{margin-left:0;font-size:14px}body.lyB .ly-sb:hover{border-color:#b9c4cd}'+
 'body.lyB #ly-morecases{font:600 11px/13px var(--body);color:#A3520A;text-align:center;white-space:nowrap}'+
 /* the menu: a floating box under its button */
 'body.lyB #ly-morebox{display:none;position:absolute;right:0;top:calc(100% + 6px);z-index:70;width:max-content;min-width:280px;max-width:360px;padding:6px;background:var(--paper);border:1px solid var(--line);border-radius:8px;box-shadow:0 4px 16px rgba(22,32,47,.16),0 1px 3px rgba(22,32,47,.1);white-space:normal;text-align:left}'+
 'body.lyB #ly-morebox.on{display:block}body.lyB #ly-morebox hr{border:0;border-top:1px solid var(--line);margin:4px 6px}'+
 'body.lyB #ly-morebox #twin-tools{display:flex;flex-wrap:wrap;align-items:center;gap:2px 6px;padding:0;border:0;background:none;font-size:13px}'+
 'body.lyB #ly-morebox #twin-tools>*{flex:1 1 100%;box-sizing:border-box;padding:5px 10px;margin:0}'+
 'body.lyB #ly-morebox #twin-tools>b{padding-bottom:2px;font:700 12px/16px var(--body);color:var(--ink)}'+
 'body.lyB #ly-morebox #twin-tools>label{flex:1 1 auto;display:flex;align-items:center;gap:6px;color:var(--muted);font-size:12.5px}body.lyB #ly-morebox #twin-jump{font:13px var(--body)}'+
 'body.lyB #ly-morebox #twin-tools>#twin-go{flex:none;width:auto;height:28px;padding:0 12px;border:1px solid var(--line);border-radius:6px;background:var(--paper);text-align:center}'+
 'body.lyB #ly-morebox .btn,body.lyB #ly-morebox #twin-helper-link{display:block!important;width:100%;height:auto;min-width:0;text-align:left;padding:7px 10px;border:0;border-radius:6px;background:none;color:var(--ink);font:13px/1.35 var(--body);text-decoration:none;cursor:pointer}'+
 'body.lyB #ly-morebox #ly-more-decisions.ly-off{display:none!important}body.lyB #ly-morebox .btn:hover,body.lyB #ly-morebox #twin-helper-link:hover{background:var(--bg)}'+
 'body.lyB #ly-morebox #twin-db,body.lyB #ly-morebox #twin-status,body.lyB #ly-morebox #twin-farms-note{font-size:12px;line-height:16px;color:var(--muted)}body.lyB #ly-morebox #twin-status.bad{color:#A4262C;font-weight:600}'+
 'body.lyB #ly-morebox #twin-farms-note:empty,body.lyB #twin-summary,body.lyB #tw-legend{display:none!important}'+
 'body.lyB #ly-morebox #simtag{margin:0;padding:5px 10px;text-align:left;font-size:12px;line-height:16px;color:var(--muted);white-space:normal}'+
 /* part m: the customers as pills; the card's lines stay in the page, not drawn; no list "No room on the map" */
 'body.lyB.geolookC #geomap .geolb.ly-pill>div{box-sizing:border-box;width:auto!important;min-width:0!important;max-width:none!important;margin:0!important;padding:0!important;border:0!important;border-radius:999px!important;background:none!important;box-shadow:none!important;backdrop-filter:none!important;-webkit-backdrop-filter:none!important;transform:none!important;text-shadow:none!important;white-space:nowrap!important}'+
 'body.lyB.geolookC #geomap .geolb.ly-pill>div>:not(.ly-fig){display:none!important}body.lyB.geolookC #geomap .geolb.ly-pill.ly-nofig{display:none!important}'+
 'body.lyB #geomap .ly-fig{display:block;box-sizing:border-box;height:21px;margin:0;padding:0 7px;border:1.5px solid #D13438;border-radius:999px;background:#fff;color:#A4262C;font:700 12.5px/18px var(--body);white-space:nowrap;text-shadow:none;cursor:pointer;pointer-events:auto;box-shadow:0 1px 3px rgba(22,32,47,.18)}'+
 'body.lyB #geomap .ly-fig b{font-weight:700}body.lyB #geomap .ly-fig .ly-fw{color:var(--ink);font-weight:600}body.lyB #geomap .ly-fig:hover{background:#FDF3F3}'+
 'body.lyB #geomap .ly-npill .ly-fig{border:1px solid rgba(22,32,47,.2);color:var(--ink);font-weight:600}body.lyB #geomap .ly-npill .ly-fig:hover{background:var(--bg)}'+
 'body.lyB #geomap .ly-fig:focus-visible{outline:2px solid var(--primary);outline-offset:2px}'+
 'body.lyB.geolookC #geomap .geolb.ly-pill.geosel>div{outline-offset:2px}'+
 'body.lyB.geolookC #w1more{display:none!important}body.lyB #w1lead line.ly-ln{stroke:#8A96A3}body.lyB #w1lead circle.ly-ln{fill:#8A96A3}'+
 /* part n: the customer's card with the rule's line first; the line to its place when it sits apart */
 'body.lyB .micard.ly-mcw{max-width:300px}body.lyB .micard .ly-mc-rule{display:block;color:#A4262C;font-weight:600;line-height:18px}body.lyB .micard .ly-mc-rule b{font-weight:800}'+
 'body.lyB .micard .ly-mc-rule .tw-mark.ly-mks{display:inline-flex;align-items:center;justify-content:center;box-sizing:border-box;width:17px;height:17px;padding:0;margin-right:3px;vertical-align:-3px;font:700 11px/1 var(--body);color:var(--ink)}'+
 'body.lyB .micard .ly-mc-lots{display:block;font-size:13px;line-height:17px;color:var(--ink);overflow-wrap:anywhere}'+
 'body.lyB .micard .ly-mc-ndt{display:inline-block;margin:4px 0 0;padding:0;border:0;background:none;color:var(--primary);font:600 12.5px/17px var(--body);text-decoration:underline;cursor:pointer}'+
 'body.lyB .micard .ly-mc-ndt::after{content:" \\25B8";text-decoration:none}body.lyB .micard.ly-nd-open .ly-mc-ndt::after{content:" \\25BE"}body.lyB .micard .ly-mc-ndt:focus-visible{outline:2px solid var(--primary);outline-offset:2px}'+
 'body.lyB .micard:not(.ly-nd-open) .mil:has(>.ly-mc-mut){display:none}body.lyB .micard:not(.ly-nd-open) .mil:has(>.ly-mc-ndt)~.mig{display:none}body.lyB .micard .ly-mc-amb{color:#C2620A;font-weight:700}body.lyB .micard .ly-mc-hint{color:var(--muted);font-size:12.5px;font-style:italic}'+
 'body.lyB .micard .ly-mc-nd{display:block;margin-top:5px;padding-top:4px;border-top:1px solid var(--line);font:700 10.5px/14px var(--body);letter-spacing:.05em;text-transform:uppercase;color:var(--muted)}'+
 'body.lyB .micard .ly-mc-mut{display:block;color:var(--muted);font-size:13px;line-height:17px}body.lyB .micard .ly-mc-mut b{color:var(--ink)}'+
 /* part o: the Key button and the open key, the note beside the button, the dairy's one line, the icons of the laboratory and the ways out, the farms on the customers view */
 'body.lyB #ly-keyb{position:absolute;left:10px;bottom:10px;z-index:4;height:28px;padding:0 12px;border:1px solid var(--line);border-radius:6px;background:var(--paper);color:var(--ink);font:600 13px/1 var(--body);cursor:pointer;box-shadow:0 1px 3px rgba(22,32,47,.12)}'+
 'body.lyB #ly-keyb[hidden]{display:none}body.lyB #ly-keyb[aria-expanded="true"]{border-color:var(--primary);color:var(--primary)}body.lyB #ly-keyb:focus-visible{outline:2px solid var(--primary);outline-offset:2px}'+
 'body.lyB.geolookC #geokey:not(.ly-open){display:none!important}body.lyB.geolookC #geokey.ly-open{display:grid!important;grid-template-columns:repeat(2,auto)!important;grid-template-rows:none!important;grid-auto-flow:row!important;z-index:5;background:rgba(255,255,255,.96)}'+
 'body.lyB #geokey.ly-open .twnote,body.lyB #geokey.ly-open .ly-keyx{grid-column:1/-1!important;grid-row:auto!important}body.lyB #geokey.ly-open .twnote{order:98}body.lyB #geokey.ly-open .ly-keyx{order:99}body.lyB #geokey .ly-keyx[hidden]{display:none!important}'+
 'body.lyB #geokey .ly-keyx{display:flex!important;flex-direction:column;align-items:flex-start!important;gap:3px;padding-top:4px;margin-top:2px;border-top:1px solid var(--line);font-size:12.5px;line-height:16px;white-space:normal}'+
 'body.lyB #geokey .ly-kx{display:flex;align-items:center;gap:7px}body.lyB #geokey .ly-kp{flex:none;padding:0 6px;border:1px solid rgba(22,32,47,.2);border-radius:999px;background:#fff;color:var(--ink);font:600 11px/16px var(--body);font-style:normal}body.lyB #geokey .ly-kp.ly-kr{border:1.5px solid #D13438;color:#A4262C}'+
 'body.lyB.geolookC #geonote{left:62px;max-width:calc(100% - 420px);white-space:nowrap;overflow:hidden;text-overflow:clip;font-size:12px;line-height:16px;padding:3px 8px}'+
 'body.lyB.geolookC #geomap .geolb.ly-nolb{display:none!important}'+
 'body.lyB #geomap .ly-ico{width:32px;height:32px;padding:0;border:0;border-radius:50%;background:transparent;cursor:pointer;z-index:1}body.lyB #geomap .ly-ico:focus-visible{outline:2px solid var(--primary);outline-offset:1px}body.lyB #geomap.ly-in .ly-ico{display:none}'+
 'body.lyB #geomap .geolb.ly-pill{z-index:3}'+
 'body.lyB.geolookC #geomap .geolb.geodairy.ly-done>div>:not(.ly-dl):not(.geoam){display:none!important}body.lyB.geolookC #geomap .geolb.geodairy.ly-done>div{white-space:nowrap;max-width:none}'+
 'body.lyB #geomap .ly-dl{display:block;white-space:nowrap;font:600 14px/20px var(--body);color:var(--ink)}body.lyB #geomap .ly-dl b{font-weight:700}body.lyB #geomap .ly-dl-f{color:#A4262C;font-weight:700}'+
 'body.lyB #geomap .ly-di{display:inline-block;vertical-align:1px;width:18px;height:18px;margin-left:6px;padding:0;border:1px solid var(--primary);border-radius:50%;background:#fff;color:var(--primary);font:700 11px/16px var(--heading);cursor:pointer;pointer-events:auto}body.lyB #geomap .ly-di:focus-visible{outline:2px solid var(--primary);outline-offset:2px}'+
 'body.lyB.geolookC #geomap.ly-v6 .geolb.geofarm{display:none!important}'+
 /* part p: the milk's switch and note */
 'body.lyB .ly-milk-sw{margin:2px 0 6px!important}body.lyB #ly-milk{height:28px;padding:0 12px;border:1px solid #3F6C9B;border-radius:6px;background:var(--paper);color:#3F6C9B;font:600 12.5px/1 var(--body);cursor:pointer}'+
 'body.lyB #ly-milk[aria-pressed="true"]{background:#EAF0F6}body.lyB #ly-milk:focus-visible{outline:2px solid var(--primary);outline-offset:2px}'+
 'body.lyB #ly-milk-note{margin:0 0 8px;padding:6px 9px;border-left:3px solid #3F6C9B;border-radius:4px;background:#F3F6FA;font-size:12.5px;line-height:17px}body.lyB #ly-milk-note[hidden]{display:none}'+
 'body.lyB #ly-milk-note p{margin:0 0 4px!important}body.lyB #ly-milk-note .tw-mark{padding:0 5px;font:700 11.5px/15px var(--body);margin-right:2px}body.lyB #ly-milk-farms[hidden]{display:none}body.lyB #ly-milk-farms #twin-farms{margin:2px 0 0;color:var(--muted)}'+
 'body.lyB #ly-cardlead{position:absolute;left:0;top:0;width:100%;height:100%;overflow:visible;pointer-events:none}body.lyB #ly-cardlead line{stroke:var(--pc,#6B4FBB);stroke-width:1.5}body.lyB #ly-cardlead circle{fill:var(--pc,#6B4FBB)}';
 document.head.appendChild(css)})();
/* ==== end L ==== */
