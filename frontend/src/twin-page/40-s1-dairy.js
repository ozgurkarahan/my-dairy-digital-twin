/* ==== s1: inside the dairy (vats, packs so far, ripening, pasteuriser record, line source, stopped line and hall, held stock, dairy card side) ====
   Fed by /api/dairy (production records at the clock), asked with the other reads. The simulator's own drawing code does the work: this block gives it
   the shapes it reads (SIM.makeLots, the lots' rate, stops, make-lots and offcut sources, CSP for the pasteuriser strip, moves to and from cold_held).
   Calculated, and marked so on the page: packs so far of a running line (recorded rate x minutes run less recorded stops), the totals that hold them,
   the cheese ripening (made, not yet sliced), the length of a vat's fill bar (time since the start over the usual length of a make). */
var S1={d:null,holds:[],fl:{},mark:{},rip:null,usual:null,sideT:0};
(function(){var css=document.createElement('style');css.textContent=
 '.s1calc::after{content:" (calculated)";font-weight:400;font-size:.86em;color:#53617A}'+
 '.cscard .s1grey{display:block;color:#53617A;font-size:11px;line-height:14px;margin-top:3px}';document.head.appendChild(css);
 /* the words this block writes itself: the simulator's and the adapter's text() still set their value, on no element */
 function mine(k){if(KEYS[k]&&!KEYS['s1'+k]){KEYS['s1'+k]=KEYS[k];KEYS[k]=[]}}
 for(var n=1;n<=5;n++){mine('lr'+n);mine('su'+n)}for(n=1;n<=NVAT;n++)mine('vt'+n);mine('rip');
 /* the milk flows to the vats light while milk is recorded going in, not for the whole make: taken out of the simulator's list, driven below */
 for(var i=FLEL.length-1;i>=0;i--){var g=FLEL[i].getAttribute('data-g');if(g==='milk'||/^v\d+$/.test(g)){(S1.fl[g]=S1.fl[g]||[]).push(FLEL[i]);FLEL.splice(i,1)}}})();
function s1Read(at){if(TW.noDairy)return Promise.resolve({s1dairy:null});
 return twReadOpt('dairy',at,{days:2}).then(function(d){if(d===null)TW.noDairy=true;return {s1dairy:d}})}
/* a stock row of /api/plant as a move: put away, held (cold > cold_held) or released (back) */
function s1Stock(moves,e,i,t){var k=e.event_type;
 if(k==='hold')moves.push([t,t,'held',i,'cold','cold_held',e.qty,e.subject_id]);
 else if(k==='release')moves.push([t,t,'released',i,'cold_held','cold',e.qty,e.subject_id]);
 else moves.push([t,t,'stored',i,'production','cold',e.qty,e.subject_id])}
function s1Num(id){return +String(id||'').replace(/\D/g,'')}
function s1Apply(r){var d=null;(r.reads||[]).forEach(function(x){if(x&&x.s1dairy!==undefined)d=x.s1dairy});S1.d=d;ST=null;
 /* production stops a person has confirmed (mes_production_holds, in /api/plant events): a line, or a hall */
 S1.holds=[];((twPlant&&twPlant.events)||[]).forEach(function(e){if(e.event_type!=='production_hold')return;
  var id=String(e.location_id||e.subject_id||''),m=/^LN-(\d)$/.exec(id),h=/^(?:HALL-)?([AB])$/.exec(id);if(m||h)S1.holds.push({t:twMinute(e.t_event),line:m?+m[1]:0,hall:h?h[1]:null,id:id})});
 if(!d){SIM.makeLots=[];S1.rip=null;S1.usual=null;return}
 var usual=d.make_usual&&d.make_usual.minutes;S1.usual=usual||null;
 SIM.makeLots=(d.make_orders||[]).map(function(m){var a=twMinute(m.t_start),b=m.t_end?twMinute(m.t_end):null;
  return {id:m.make_lot_id,vat:s1Num(m.vat_id),day:dayOf(a),start:a,end:b!=null?b:(usual?a+usual:Infinity),run:b!=null?b:Infinity,kg:m.kg||0,litres:m.litres,
   fa:m.t_milk_start?twMinute(m.t_milk_start):a,fb:m.t_milk_end?twMinute(m.t_milk_end):(m.t_milk_start?Infinity:a)}});
 (d.pack_runs||[]).forEach(function(p){var i=LIDX[p.lot_id];if(i==null)return;var l=LOTS[i];
  l.rate=p.rate_per_h||0;l.makeLots=(p.make_lots||[]).map(function(x){return x.make_lot_id});l.offcutSources=(p.offcut_sources||[]).map(function(x){return x.lot_id});l.s1feed=p.offcut_feeders||[];
  l.stops=(p.stops||[]).map(function(x){return [twMinute(x.t_start),x.t_end?twMinute(x.t_end):Infinity]});
  l.s1calc=!p.t_end&&l.rate>0;if(l.s1calc)l.progressUnknown=false});
 S1.rip=d.ripening&&d.ripening.kg!=null?d.ripening.kg/1000:null;
 /* the pasteuriser's records in the shape the simulator's strip reads (CSP); what is recorded only at the end stays null while heating */
 var rows=(d.pasteurisation||[]).map(function(p){return [twMinute(p.t_start),p.t_end?twMinute(p.t_end):Infinity,p.temp_min_c,p.temp_max_c,p.hold_s,p.flow_diversions,p.result,p.pasteuriser_id,p.make_lot_id,s1Num(p.vat_id),p.litres,p.checked_by_role,p.temp_limit_c,p.hold_limit_s]});
 var lastRow=rows[rows.length-1];
 CSP=rows.length?{fields:['start','end','tempMinC','tempMaxC','holdS','diversions','result','pasteuriser','makeLot','vat','litres','role','limitC','limitS'],rows:rows,
  limitC:lastRow[12],limitHoldS:lastRow[13],units:(d.pasteurisers||[]).length}:null;
 s1Badge();
 if(usual&&!S1.vatNote){S1.vatNote=true;for(var n=1;n<=NVAT;n++){var e=(KEYS['s1vt'+n]||[])[0];if(e&&e.parentNode&&e.parentNode.parentNode)e.parentNode.parentNode.insertAdjacentHTML('beforeend','<span class="x sim-lod3">bar: time since the start over the usual '+usual+' min of a make (calculated)</span>')}}}
/* the chart badge at the pasteuriser, made as the simulator's csInit makes it; the cleaning sheets' badges are another lane's (CSD) */
function s1Badge(){if(!CSP)return;
 if(!CSBOX){if(!CSD)CSD={sheets:{},machines:[]};csInit()}
 if(CSBOX&&!CSB.PAST){var b=document.createElement('div');b.className='csbadge csui';b.setAttribute('data-cs','PAST');b.title='Pasteuriser record: click';b.innerHTML=csBadgeSVG(true);
  CSBOX.insertBefore(b,CSBOX.firstChild);CSB.PAST=b;b.addEventListener('click',function(e){e.stopPropagation();csToggle('PAST')});
  if(new URLSearchParams(location.search).get('sheet')==='PAST'&&!CSSEL)CSSEL='PAST'}
 CSKEY=''}
/* the simulator's strip (csPastHTML), with the records' gaps: while heating, the litres, the temperatures and the operator are not recorded yet */
csPastHTML=function(t){var F=CSP.fields,R=CSP.rows,ix={},r=null;F.forEach(function(f,i){ix[f]=i});
 R.forEach(function(x){if(x[ix.start]<=t&&(!r||x[ix.start]>r[ix.start]))r=x});
 var h='<button class="csx" type="button" title="Close" aria-label="Close">&times;</button>';if(!r)return h+'<h5>Pasteuriser</h5><span class="csl">No make-lot heated yet in this run.</span>';
 var run=t<r[ix.end]||r[ix.tempMinC]==null,tn=r[ix.tempMinC],tx=r[ix.tempMaxC],hs=r[ix.holdS],dv=r[ix.diversions],ok=r[ix.result]==='passed',lc=r[ix.limitC],ls=r[ix.limitS];
 function Y(c){return (52-(clamp(c,60,80)-60)*2.2).toFixed(1)}
 var pts=run?[[0,52],[30,52]]:[[0,52],[30,52],[52,Y(tn+.2)],[80,Y(tx)],[110,Y(tn)],[140,Y((tn+tx)/2)],[170,Y(tx-.1)],[200,Y(tn+.1)],[222,Y((tn+tx)/2)],[244,52],[266,52]];
 var s='<svg class="csstrip" width="266" height="58" viewBox="0 0 266 58" aria-hidden="true"><rect width="266" height="58" fill="#fdfbf3" stroke="#c9bfa0"/>';
 for(var g=10;g<266;g+=22)s+='<path d="M'+g+' 0V58" stroke="#ece3c8" stroke-width="1"/>';[12,23,34,45].forEach(function(gy){s+='<path d="M0 '+gy+'H266" stroke="#ece3c8" stroke-width="1"/>'});
 s+='<path d="M0 '+Y(lc)+'H266" stroke="#b3261e" stroke-width="1" stroke-dasharray="4 3"/><text x="262" y="'+(+Y(lc)-3)+'" text-anchor="end" font-family="Arial,sans-serif" font-size="8.5" fill="#b3261e">'+lc+' °C limit</text>';
 s+='<polyline points="'+pts.map(function(p){return p[0]+','+p[1]}).join(' ')+'" fill="none" stroke="#1f3fa8" stroke-width="1.6" stroke-linejoin="round"/></svg>';
 h+='<h5>Pasteuriser '+esc(String(r[ix.pasteuriser]).replace(/^PAST-/,''))+' of '+(CSP.units||1)+' · make-lot '+esc(r[ix.makeLot])+'</h5>'+s;
 h+='<span class="csl">'+esc(twTime(twISO(r[ix.start]))+(run?', heating now':' to '+hm(r[ix.end])))+' · vat '+r[ix.vat]+(r[ix.litres]!=null?' · '+fmt(r[ix.litres])+' L':'')+'</span>';
 if(run)h+='<span class="csl">Heating to at least '+lc+' °C for '+ls+' s</span>';
 else h+='<span class="csl">Heated <b>'+tn.toFixed(1)+(tx!==tn?' to '+tx.toFixed(1):'')+' °C</b> for <b>'+(+hs)+' s</b>, limit '+lc+' °C for '+ls+' s</span><span class="csl">'+(dv?'<span class="no">'+dv+' diversion'+(dv===1?'':'s')+'</span>':'No diversion')+', '+(ok?'<span class="ok">passed</span>':'<span class="no">'+esc(r[ix.result])+'</span>')+'</span>';
 return h+'<div class="csgrey">'+(run?'the litres, the temperatures and the result are recorded when the heating ends':'recorded by the '+esc(r[ix.role]||'process operator')+'; the trace is drawn from the lowest and highest temperature only')+'</div>'};
/* packs so far of a running lot: calculated from the recorded rate and the minutes run less the recorded stops (as /api/dairy packs_so_far) */
var s1PacksBase=packsSoFar;
packsSoFar=function(l,t,fl){if(l&&l.s1calc&&t<l.end){if(t<=l.start)return 0;var run=t-l.start;
  for(var i=0;i<l.stops.length;i++){var a=Math.max(l.stops[i][0],l.start),b=Math.min(l.stops[i][1],t);if(b>a)run-=b-a}
  var v=l.rate*Math.max(0,run)/60;return fl?v:Math.floor(v)}
 return s1PacksBase(l,t,fl)};
/* which make-lot each vat is running: from its recorded start until its end is recorded */
var s1MakeBase=makeLotsAt;
makeLotsAt=function(t){var o=s1MakeBase(t),M=SIM.makeLots;o.vat={};for(var i=0;i<M.length;i++)if(t>=M[i].start&&t<M[i].run)o.vat[M[i].vat]=i;return o};
/* a line or hall a person has stopped: the simulator's halted state (red band, red chip, note) and red hall outline */
function s1Held(line,t){for(var i=0;i<S1.holds.length;i++){var h=S1.holds[i];if(t>=h.t&&(h.line===line||h.hall===hallOf(line)))return h}return null}
function s1HallHeld(hall,t){var ln=hall==='A'?[1,2]:[3,4,5];
 return S1.holds.some(function(h){return t>=h.t&&h.hall===hall})||ln.every(function(n){return S1.holds.some(function(h){return t>=h.t&&h.line===n})})}
var s1LineBase=lineState;
lineState=function(line,t){var o=s1LineBase(line,t);if(S1.holds.length&&s1Held(line,t))o.state='halted';return o};
var s1AlarmMapBase=alarmMap;
alarmMap=function(t,s){s1AlarmMapBase(t,s);if(!S1.holds.length)return;
 ['A','B'].forEach(function(h){if(!s1HallHeld(h,t))return;var r=$('simh'+h);r.setAttribute('stroke',RED);r.setAttribute('stroke-width',24);r.setAttribute('fill','#FDF0F1')})};
/* the milk flows: lit from the recorded start of the milk going into a vat (pasteurisation) to its recorded end */
function s1Flow(g,on){var a=S1.fl[g];if(!a)return;for(var i=0;i<a.length;i++)if(a[i].__on!==on){a[i].__on=on;a[i].classList.toggle('on',on)}}
var s1MotionBase=motion;
motion=function(t,s){s1MotionBase(t,s);var any=false;
 for(var n=1;n<=NVAT;n++){var mi=s.mk.vat[n],m=mi!=null?SIM.makeLots[mi]:null,on=!!m&&t>=m.fa&&t<m.fb;if(on)any=true;s1Flow('v'+n,on)}
 s1Flow('milk',any)};
var s1FlowStepBase=flowStep;
flowStep=function(){s1FlowStepBase();var d=(-phase).toFixed(1);for(var g in S1.fl){var a=S1.fl[g];for(var i=0;i<a.length;i++)if(a[i].__on)a[i].style.strokeDashoffset=d}};
/* the words: line rate, line source, vat state, ripening; the mark "calculated" on the worked-out numbers */
function s1Mark(k,on){var a=KEYS[k]||[],sig=on+'|'+a.length;if(S1.mark[k]===sig)return;S1.mark[k]=sig;a.forEach(function(e){e.classList.toggle('s1calc',on)})}
var s1TextBase=text;
text=function(t,s){s1TextBase(t,s);var ok=!!S1.d,ti=Math.floor(t),dd=dayOf(ti),n,c={A:false,B:false};
 for(n=1;n<=5;n++){var l=s.L[n-1],lot=l.li>=0?LOTS[l.li]:null,calc=!!(lot&&l.lot&&lot.s1calc&&ti<lot.end);
  s1Mark('lp'+n,calc);if(calc)$('simlbi'+n).parentNode.style.display='none';/* the share of the lot packed: no planned quantity is recorded */
  setK('s1lr'+n,!ok?'not read':fmt(l.state==='running'&&lot?lot.rate:0));
  var su='';if(ok&&lot&&l.lot){var feed=(lot.s1feed||[]).map(s1Num);
   su=lot.line===5||!lot.slicer?'grater · offcuts of '+(lot.offcutSources.length?joinList(lot.offcutSources):feed.length?'lines '+joinList(feed)+'; the lots are on the offcut sheet, not recorded yet':'lots not recorded yet')
    :'slicer '+lot.slicer+' · '+(lot.makeLots.length?'cheese from make-lots '+joinList(lot.makeLots):'no make-lot scanned yet')}
  setK('s1su'+n,su);
  if(l.state==='halted'&&!(t>=ALARM))setK('nt'+n,'stopped by a person’s decision')}
 for(n=1;n<=NVAT;n++){var mi=s.mk.vat[n],m=mi!=null?SIM.makeLots[mi]:null;
  setK('s1vt'+n,!ok?'not read':m?m.id+' · since '+twHM(m.start)+(m.litres!=null?' · '+fmt(m.litres)+' L':''):'idle')}
 setK('s1rip',S1.rip==null?'not read':fmt(S1.rip));s1Mark('s1rip',S1.rip!=null);
 LOTS.forEach(function(x){if(x&&x.day===dd&&x.s1calc&&ti>x.start&&ti<x.end)c[x.hall||hallOf(x.line)]=true});
 s1Mark('hpA',c.A);s1Mark('hpB',c.B);s1Mark('packed',c.A||c.B)};
/* the dairy card's side (upper right, or upper left when the right has no room): the simulator's own check, at most four times a second */
var s1SideBase=miDairySide;
miDairySide=function(){var n=performance.now();if(n-S1.sideT<250)return;S1.sideT=n;s1SideBase()};
