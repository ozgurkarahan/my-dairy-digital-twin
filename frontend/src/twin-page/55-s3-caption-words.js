/* ==== s3: caption line, words panel, assumptions tables, address parameters, customers' normal day, deliveries rows, slider marks ==== */
/* Screen lane S3 (16 Nov 2026). Everything here wraps the adapter's functions from this block; no shared spot is edited.
   Reads asked with the others (never per frame): assumptions (once), the events of the last two hours (the short cleans
   under way), and the followed lot's cold store while playing. */
var S3={asm:null,noAsm:false,cleans:[],alarm:null,events:[],stops:[],mvDay:null,loaded:false,open:null};TW.s3=S3;
(function(){var css=document.createElement('style');css.textContent=
 '#simctl button#simwordb{display:inline-block!important}'+
 '#simtl .mk.s3hold{color:#A3520A}#simtl .mk.s3dec{color:#111}'+
 '.s3calc{display:block;font-size:11px;line-height:14px;font-weight:400;color:#53617A}'+
 '#simasm .s3note{font-size:13px;color:#53617A;margin:0 0 8px}#simasm ul.s3list{margin:4px 0 0 18px;padding:0;font-size:13.5px}#simasm td a{white-space:nowrap}';
 document.head.appendChild(css)})();
function s3Reads(target){var at=twISO(target),sel=TW.selected;
 return Promise.all([S3.asm||S3.noAsm?Promise.resolve(S3.asm):twReadOpt('assumptions',at),
  twReadOpt('events',at,{from:twISO(target-120),to:at}),
  sel?twReadOpt('cold-store',at,{lot:sel}):Promise.resolve(null)]).then(function(a){return {asm:a[0],events:a[1],cold:a[2],sel:sel}})}
var s3ReadAll0=twReadAll;
twReadAll=function(target){var mine=s3Reads(target);mine.catch(function(){});
 return s3ReadAll0(target).then(function(r){return mine.then(function(x){r.s3=x;return r},function(){r.s3=null;return r})})};
var s3ApplyRead0=twApplyRead;
twApplyRead=function(r,exact){var x=r.s3||{},fresh=false;
 if(x.asm&&x.asm.rows){fresh=!S3.asm;S3.asm=x.asm}else if(r.s3&&x.asm===null)S3.noAsm=true;
 S3.alarm=r.alarm||null;
 s3ApplyRead0(r,exact);
 /* the short cleans (cleaning records) started in the last two hours: under way from clean_start to clean_end */
 var st={};(x.events||[]).forEach(function(e){if(e.source_table!=='cip_manual_cleans'||!/\/short$/.test(e.ref_id||''))return;
  var c=st[e.ref_id]||(st[e.ref_id]={id:e.ref_id,a:null,b:null});if(e.event_type==='clean_start')c.a=twMinute(e.t_event);else if(e.event_type==='clean_end')c.b=twMinute(e.t_event)});
 S3.cleans=Object.keys(st).map(function(k){return st[k]}).filter(function(c){return c.a!=null});
 if(!exact&&x.cold&&x.sel&&TW.selected===x.sel)twCold[x.sel]=x.cold;
 S3.mvDay=twMoves?dayOf(twMinute(twMovesFor(r.target).at)):null;
 s3AlarmEvents();s3Marks();layTl();
 if(fresh&&S3.open==='asm'&&asm.classList.contains('on'))openAsm('asm')};
/* ---- caption line: the simulator's sentence of the moment, each part from what the records hold at the clock ---- */
/* after a lab result on a run: what the records hold of the alarm, in time order: the result recorded (with the calculated scope),
   own stock held by rule (case holds), decisions a person confirmed */
function s3AlarmEvents(){var ev=[],a=S3.alarm,c=TW.scope&&TW.scope.counts;S3.events=ev;S3.stops=[];if(!a)return;
 var n=c?c.affected+c.uncertain+c.suspect:0;
 ev.push({t:twMinute(a.t_recorded),mark:null,text:'Result recorded: '+(TW.ly&&TW.ly.on?TW.ly.foundWords(a).sentence:a.kind==='product_result'?'positive product test for '+a.lot_id:'positive swab on '+a.equipment)+' (sample '+a.sample_id+')'+/* layout=b: L6b */
  (c?'; calculated scope '+n+' lot'+(n===1?'':'s')+' ('+['affected','uncertain','suspect'].filter(function(g){return c[g]}).map(function(g){return c[g]+' '+g}).join(', ')+')':'')});
 var hb={};(TW.cases||[]).forEach(function(cs){(cs.holds||[]).forEach(function(h){var t=twMinute(h.t_recorded);if(t!=null&&isFinite(t))hb[t]=(hb[t]||0)+1})});
 Object.keys(hb).forEach(function(k){ev.push({t:+k,mark:'hold',text:'Own stock held by rule: '+hb[k]+' lot'+(hb[k]===1?'':'s')})});
 (TW.decisions||[]).forEach(function(d){var t=twMinute(d.decided_at);if(t==null||!isFinite(t))return;
  ev.push({t:t,mark:'decision',text:d.action==='start-investigation'?'Start of the investigation confirmed by a person':'Confirmed by a person: '+twActionLabel(d.action).toLowerCase()+' '+d.target});if(d.action==='stop')S3.stops.push({t:t,target:d.target})});
 ev.sort(function(x,y){return x.t-y.t})}
/* the lines a person has stopped (a confirmed stop decision on a line, its machine or a hall); the records hold no restart */
function s3Stopped(t){var L={};S3.stops.forEach(function(x){if(x.t>t)return;var h=/^HALL-([AB])$/.exec(x.target),n=/^(?:LN|SL|GR)-(\d)$/.exec(x.target);
 if(h)[1,2,3,4,5].forEach(function(i){if(hallOf(i)===h[1])L[i]=1});else if(n)L[+n[1]]=1});return L}
function s3Caption(t,s){if(!TW.ready)return 'Synthetic records twin.';
 var ti=Math.floor(t),d=dayOf(ti),m=minOfDay(ti),parts=[],ev=S3.events,al=ev.length&&ti>=ev[0].t;
 if(al&&ti<ev[ev.length-1].t+180){var mt=-1;ev.forEach(function(x){if(x.t<=ti&&x.t>mt)mt=x.t});
  if(mt>=0)return twTime(twISO(mt))+'. '+ev.filter(function(x){return x.t===mt}).slice(0,2).map(function(x){return x.text}).join('. ')+'.'}
 var run=function(l){return l.state==='running'||l.state==='stopped'},sl=al?s3Stopped(ti):{},ns=Object.keys(sl).map(Number).sort(),
  nr=s.L.filter(function(l,i){return run(l)&&!sl[i+1]}).length,today=LOTS.filter(function(l){return l&&!l.gone&&l.day===d}),
  done=today.length&&today.every(function(l){return ti>=l.end}),cleaning=S3.cleans.some(function(c){return ti>=c.a&&(c.b==null||ti<c.b)});
 if(ns.length){var hall=ns.every(function(i){return hallOf(i)===hallOf(ns[0])})&&ns.length===(hallOf(ns[0])==='A'?2:3)?hallOf(ns[0]):null,oh=hall==='A'?'B':'A';
  parts.push(hall?'Hall '+hall+' is stopped by a confirmed decision'+(nr?'; '+nr+' of '+(oh==='A'?2:3)+' hall '+oh+' lines are packing':''):
   (ns.length===1?'Line '+ns[0]+' is':'Lines '+joinList(ns)+' are')+' stopped by a confirmed decision'+(nr?'; '+nr+' of the '+(5-ns.length)+' other lines are packing':''))}
 else if(nr)parts.push(nr+' of 5 lines are packing');else if(cleaning)parts.push('Short cleaning between shifts');
 else if(done)parts.push(m<SHIFTB+30&&!today.some(function(l){return l.shift==='B'})?'The lines have not started the second shift yet':'The lines have finished for today');
 else parts.push('The lines have not started yet');
 if(s.tr.ld.length)parts.push(m<720?'trucks are loading for the morning deliveries':s.tr.ld.length+' truck'+(s.tr.ld.length>1?'s are':' is')+' loading');
 else if(s.tr.on.length)parts.push(s.tr.on.length+' truck'+(s.tr.on.length>1?'s':'')+' on the road');
 if(s.tk.un.length)parts.push(s.tk.un.length>1?s.tk.un.length+' milk tankers are unloading':'a milk tanker is unloading');else if(s.tk.on.length)parts.push(s.tk.on.length+(s.tk.on.length>1?' milk tankers are on their rounds':' milk tanker is on its round'));
 var c=parts.slice(0,al?2:3).join(' · ');return c.charAt(0).toUpperCase()+c.slice(1)+'.'}
caption=s3Caption;
/* ---- slider marks after an alarm on a run: own stock held by rule, decisions confirmed (the alarm's own mark stays the adapter's) ---- */
function s3Marks(){var tl=$('simtl');[].slice.call(tl.querySelectorAll('.s3mk')).forEach(function(e){e.remove()});if(!S3.alarm||!(ALARM<1e9))return;
 var by={},near=[],nh=null,nd=0,ld=null;S3.events.forEach(function(e){if(!e.mark)return;var g=by[e.t]||(by[e.t]={hold:0,decision:0,full:[]});g[e.mark]++;g.full.push(e.text)});
 Object.keys(by).map(Number).sort(function(a,b){return a-b}).forEach(function(t){var g=by[t],e=document.createElement('div'),
   lab=[g.hold?'hold':'',g.decision?(g.decision>1?g.decision+' decisions':'decision'):''].filter(Boolean).join(' and ')+' '+hm(t);
  e.className='mk r s3mk '+(g.decision?'s3dec':'s3hold');e.setAttribute('data-t',t);e.setAttribute('data-full',lab);e.setAttribute('data-hold',g.hold);e.setAttribute('data-decision',g.decision);
  e.title=twTime(twISO(t))+'. '+g.full.join('. ')+'.';
  /* as in the simulator, marks within ten hours of the alarm share one label, on the last of them */
  if(t-ALARM>600)e.textContent=lab;else{near.push(e);if(g.hold&&nh==null)nh=t;if(g.decision){nd+=g.decision;ld=t}}tl.appendChild(e)});
 if(near.length)near[near.length-1].textContent=[nh!=null?'hold '+hm(nh):'',nd?(nd>1?nd+' decisions to '+hm(ld):'decision '+hm(ld)):''].filter(Boolean).join(', ')}
var s3BuildMarks0=buildMarks;buildMarks=function(){s3BuildMarks0();s3Marks()};
/* ---- the customer card's normal day: an average over the whole days before today in the trips read (moves, 4 days), calculated ---- */
function s3NormalDay(pid,t){if(S3.mvDay==null)return null;var lo=S3.mvDay-3,hi=Math.min(S3.mvDay,dayOf(t)-1),n=hi-lo+1,tr=0,pal=0;if(n<1)return null;
 TRUCKS.forEach(function(k){if(k.dest===pid&&k.day>=lo&&k.day<=hi){tr++;pal+=k.pallets}});return {days:n,trucks:tr/n,pallets:pal/n}}
/* the export trips read: days from the recorded departure to the arrival at the importer (median) */
function s3RoadDays(){var ds=TRUCKS.filter(function(k){return k.dest==='importer'}).map(function(k){return (k.arrive-k.depart)/1440}).sort(function(a,b){return a-b});
 return ds.length?{days:Math.round(ds[Math.floor(ds.length/2)]),n:ds.length}:null}
var s3MiCard0=miCard;
miCard=function(sel,t){var c=s3MiCard0(sel,t);
 if(sel.kind==='cust'||sel.kind==='exp'){var nd=s3NormalDay(sel.kind==='exp'?'importer':sel.id,t);
  if(nd)c.l.unshift('Normal day: <b>'+miN1(nd.trucks)+'</b> truck'+(nd.trucks===1?'':'s')+', <b>'+miN1(nd.pallets)+'</b> pallets<span class="s3calc">calculated: average of the '+nd.days+' day'+(nd.days===1?'':'s')+' before today</span>');
  var rd=sel.kind==='exp'&&s3RoadDays();
  if(rd){var at=c.l.length;c.l.forEach(function(x,i){if(x.indexOf('Ways out')===0)at=i});
   c.l.splice(at,0,'About <b>'+rd.days+'</b> day'+(rd.days===1?'':'s')+' by road<span class="s3calc">calculated from the '+rd.n+' export trip'+(rd.n===1?'':'s')+' read: departure to arrival at the importer</span>')}}
 return c};
/* ---- deliveries rows of the followed lot, in the simulator's row: the delivery, the customer, on the road or delivered, pallets and packs ---- */
function s3Deliveries(id,t){if(!twPlant)return '';
 if(!twPlant.s3del){twPlant.s3del={};twPlant.events.forEach(function(e){if(e.event_type==='delivered'&&e.subject_type==='delivery')twPlant.s3del[e.subject_id]=e.t_event})}
 var pal={},cs=twCold[id]||(S4&&S4.id===id?S4.cs:null);(cs&&cs.pallets_loaded||[]).forEach(function(p){pal[p.truck_id]=(pal[p.truck_id]||0)+1});
 var h=(twPlant.deliveryRows||[]).filter(function(d){return d.lot_id===id}).map(function(d){
  var c=(TW.customers||[]).find(function(x){return x.gln===d.customer_gln}),ta=twPlant.s3del[d.delivery_id],n=pal[d.truck_id],
   st=ta&&twMinute(ta)<=t?'delivered '+twTime(ta):'on the road, despatched '+twTime(d.t_depart);
  return '<div class="simdr" data-s3-delivery="'+esc(d.delivery_id)+'"><div><b>'+esc(d.delivery_id)+'</b> to '+esc(c&&c.name?c.name:d.customer_gln)+(c&&c.town?' <span class="loc">('+esc(c.town)+')</span>':'')+'</div>'+
   '<div class="simdr2"><span>'+esc(st)+'</span><span class="num">'+(n?fmt(n)+' pallet'+(n===1?'':'s')+' · ':'')+fmt(d.packs)+' packs</span></div></div>'}).join('')||'<p>No despatch visible.</p>';
 return h}
/* combined page: the drawer is lane s4's (its drawerUpdate replaces this wrap); it writes these rows into its deliveries section */
var s3Drawer0=drawerUpdate;drawerUpdate=function(t,s){s3Drawer0(t,s);if(FOL>=0)$('simdel').innerHTML=s3Deliveries(LOTS[FOL].id,Math.floor(T))};
/* ---- words panel and assumptions tables ---- */
/* the assumptions are the engine's own, read through /api/assumptions from the two files the engine reads; the words are the
   simulator's, kept where they are true for the twin, with the pallet size and the ripening time taken from that read */
var s3OpenAsm0=openAsm;
function s3Raw(key){var r=S3.asm&&S3.asm.rows.filter(function(x){return x.source_record_id===key})[0];return r?r.raw:null}
openAsm=function(kind){var h='<button class="btn x" id="simasx">Close</button>';S3.open=kind==='words'?'words':'asm';
 if(kind==='words'){var sp=s3Raw('products.sliced'),rd=s3Raw('upstream.ripening_days'),wk=['','one','two','three','four','five','six','seven','eight'][Math.round(rd/7)]||String(Math.round(rd/7));
  h+='<h2>Plain words</h2><p class="lead">The dairy terms used on this page.</p><table><tr><th>Word</th><th>What it means</th></tr>'+[['Tanker','The milk truck that collects milk from the farms and brings it to the dairy.'],['Silo','A big tank that holds the milk.'],['Pasteuriser','The machine that heats the milk to kill germs.'],['Vat','The tub where one batch of cheese, a make-lot, is made.'],['Make-lot','One batch of cheese, made in one vat.'],['Brine bath','Salt water the cheese soaks in.'],
   ['Ripening room','A room where the cheese rests'+(rd?' for about '+wk+' weeks':'')+'.'],['Slicer','The machine that cuts a block of cheese into slices. Line 5 grates the offcuts, the trimmings left over from slicing, instead.'],['Case packer','Puts the packs into cases.'],
   ['Palletiser','Stacks the cases on a pallet.'+(sp?' One pallet holds '+fmt(sp.packs_per_case*sp.cases_per_pallet)+' packs here.':'')],['Cold store','The chilled warehouse where the pallets wait before they leave.'],['Wipe test (swab)','A sterile sponge wiped over a machine and sent to the lab.'],['The customer’s door','The line where the dairy’s own records stop. Past it the dairy knows only what it delivered.'],
   ['Scope','The list of lots the fixed rule works out from a positive lab result: affected, uncertain or suspect. It is calculated, not a signed decision.'],['Own-stock hold','Stock still in the dairy’s cold store that may not leave until a person lifts the hold.'],['Run','A private copy of the records on which a lab result can be taken in. The history itself is never changed.']
  ].map(function(r){return '<tr><td><b>'+r[0]+'</b></td><td>'+r[1]+'</td></tr>'}).join('')+'</table>'}
 else{s3OpenAsm0();var known=[].slice.call(asm.querySelectorAll('p')).map(function(p){return p.outerHTML}).join(''),A=S3.asm;
  h+='<h2>Assumptions</h2><p class="lead">Every figure here is illustrative: synthetic data for a fictional cooperative.</p>';
  if(A){var g={},order=[];A.rows.forEach(function(a){if(!g[a.group]){g[a.group]=[];order.push(a.group)}g[a.group].push(a)});
   h+='<p class="s3note">The figures the plant engine was built with, read from '+esc(A.files.map(function(f){return f.file+' (version '+f.version+')'}).join(' and '))+'. They are assumptions, not records.</p>';
   order.forEach(function(k){h+='<h3>'+esc(k)+'</h3><table><tr><th>Figure</th><th>Value</th><th>In plain words</th><th>Source</th></tr>'+g[k].map(function(a){
    return '<tr data-s3-key="'+esc(a.source_record_id)+'"><td>'+esc(a.label)+'</td><td>'+esc(a.value)+'</td><td>'+esc(a.plain)+'</td><td>'+esc(a.source)+(a.url?' <a href="'+esc(a.url)+'" target="_blank" rel="noopener">source page</a>':'')+'</td></tr>'}).join('')+'</table>'});
   if(A.not_listed&&A.not_listed.length)h+='<h3>Not listed here</h3><ul class="s3list">'+A.not_listed.map(function(x){return '<li>'+esc(x)+'</li>'}).join('')+'</ul>';
   if(A.gaps&&A.gaps.length)h+='<h3>Gaps</h3><ul class="s3list">'+A.gaps.map(function(x){return '<li>'+esc(x)+'</li>'}).join('')+'</ul>'}
  else h+='<p class="s3note">'+(S3.noAsm?'This records server has no assumptions read.':'Reading the assumptions...')+'</p>';
  h+='<h3>What this screen knows</h3>'+known}
 asm.innerHTML=h;asm.classList.add('on');asm.scrollTop=0;$('simasx').onclick=closeAsm};
/* ---- address parameters at load: ?lot=, ?asel=, ?info= (and ?panel=words), applied once the first records are in ---- */
function s3AtLoad(){var q=new URLSearchParams(location.search),lot=q.get('asel')||q.get('lot'),info=q.get('info'),tries=0;
 if(q.get('panel')==='words')openAsm('words');
 if(lot&&LIDX[lot]!=null)twFollow(lot);
 /* the card of a farm, vehicle or the laboratory needs the records and the map: the map may start after the first read */
 if(info)(function again(){if(MISEL&&MISEL.id.indexOf(info)===0)return;if(typeof MI_ON!=='undefined'&&MI_ON&&MICARD&&miOpen(info,false))return;if(++tries<80)setTimeout(again,250)})()}
var s3Pump0=twPump;
twPump=async function(){await s3Pump0();if(!S3.loaded&&TW.ready&&!TW.busy&&!TW.error){S3.loaded=true;s3AtLoad()}};
/* ==== s3 end ==== */
