/* === CLEAN SHEETS START === */
/* Cleaning records inside the drawn dairy, as simulated paper, from data/map-info.js (MAPINFO.cleanSheets and MAPINFO.pasteurisation, alarm A's world).
   A small clipboard badge beside each slicer and the grater toggles a compact card (look C) next to the machine with the latest sheet at the clock;
   a click on the card opens the photographed paper form (look A) with previous and next through that machine's sheets. A chart badge at the
   pasteuriser toggles a strip with the latest make-lot's heat treatment. The badges, not the machines, are the click targets: a click on a line's
   band or a slicer still follows its lot (pick). Shown only while the drawing is visible, at region level or closer; without MAPINFO nothing here runs.
   Hooks, each marked CLEAN SHEETS hook: applyCam -> csPlace; text -> csUpdate; onUi (.csui: no pick, no drag); the key handler -> csEsc.
   URL: sheet=SL-1|SL-2|SL-3|SL-4|GR-5|PAST opens that card at load; sheet=<machine>&full=1 opens the paper sheet. */
var CSD=(window.MAPINFO&&window.MAPINFO.cleanSheets&&window.MAPINFO.cleanSheets.sheets)?window.MAPINFO.cleanSheets:null,CSP=(window.MAPINFO&&window.MAPINFO.pasteurisation&&window.MAPINFO.pasteurisation.rows)?window.MAPINFO.pasteurisation:null;
var CSBOX=null,CSB={},CSCARD=null,CSLEAD=null,CSFULL=null,CSSEL=null,CSOPEN=false,CSIDX=-1,CSPIN=false,CSKEY='',CSFKEY='',CSWARN=false,CSCUT=null;
var CSAT={'SL-1':[STX.slicer+225,LY[1]-120],'SL-2':[STX.slicer+225,LY[2]-120],'SL-3':[STX.slicer+225,LY[3]-120],'SL-4':[STX.slicer+225,LY[4]-120],'GR-5':[STX.slicer+225,LY[5]-120],PAST:[PAST[0]+175,PAST[1]-150]};
var CSKIND={deep:['Weekly deep clean','WEEKLY DEEP CLEAN'],full:['Daily full clean','DAILY FULL CLEAN'],short:['Short clean between runs','SHORT CLEAN BETWEEN RUNS']};
function csWarn(e){if(!CSWARN){CSWARN=true;if(window.console)console.warn('clean sheets: '+(e&&e.message))}}
function csName(id){var m=/^(SL|GR)-(\d)$/.exec(id||'');return m?(m[1]==='SL'?'Slicer '+m[2]:'Grater, line '+m[2]):String(id)}
function csLine(id){return +String(id).slice(-1)}
function csCap(s){s=String(s||'');return s.charAt(0).toUpperCase()+s.slice(1)}
function csDT(t){return 'Day '+dayLab(dayOf(t))+', '+hm(t)}
/* the data is alarm A's world: with another alarm, nothing from the first positive lab report on (as the map's info cards) */
function csCut(){if(ALM==='A')return Infinity;if(CSCUT===null){CSCUT=Infinity;((window.MAPINFO||{}).reports||[]).forEach(function(r){if(r.positives>0&&r.t<CSCUT)CSCUT=r.t})}return CSCUT}
/* the sheets of a machine filled in by t (a clean shows once it has ended) */
function csList(id,t){var c=csCut();return ((CSD&&CSD.sheets[id])||[]).filter(function(x){return x.end<=t&&x.start<c})}
/* where a sheet stands at t: ok (verified), no (not verified), or the verification still running: due, taken, sent */
function csState(x,t){if(x.kind!=='deep')return 'no';if(x.report!=null&&t>=x.report)return x.verified?'ok':'no';
 var sw=x.swabs||[];if(!sw.length||t<sw[0].taken)return 'due';return x.sent!=null&&t>=x.sent?'sent':'taken'}
function csStateTxt(x,st){return st==='ok'?'<span class="ok">Verified</span>, swabs negative':st==='no'?'<span class="no">Not verified</span>'+(x.kind==='deep'?'':', no swabs taken'):
 st==='sent'?'<span class="aw">Swabs sent, result awaited</span>':st==='taken'?'<span class="aw">Swabs taken, result awaited</span>':'<span class="aw">Swabs due 3 hours into the next run</span>'}
/* the small paper picture of the compact card: lines, ticks and the stamp */
function csThumb(st,kind){var s='<svg class="csth" width="62" height="86" viewBox="0 0 70 96" aria-hidden="true"><rect x="1" y="1" width="68" height="94" fill="#fbf8ef" stroke="#9aa6b4"/><rect x="8" y="8" width="'+(kind==='short'?44:38)+'" height="4" fill="#555"/><rect x="8" y="17" width="54" height="2" fill="#bbb"/><rect x="8" y="23" width="54" height="2" fill="#bbb"/>'+
 '<path d="M9 34 l2 3 l4 -6 M9 44 l2 3 l4 -6 M9 54 l2 3 l4 -6" fill="none" stroke="#1f3fa8" stroke-width="1.5" stroke-linecap="round"/><rect x="20" y="33" width="34" height="2" fill="#bbb"/><rect x="20" y="43" width="28" height="2" fill="#bbb"/><rect x="20" y="53" width="32" height="2" fill="#bbb"/>';
 if(st==='ok')s+='<g transform="rotate(-8 35 80)"><rect x="9" y="71" width="52" height="18" rx="2" fill="none" stroke="#1d7a4a" stroke-width="1.8"/><text x="35" y="83.5" text-anchor="middle" font-family="Arial,sans-serif" font-weight="700" font-size="8.5" fill="#1d7a4a">VERIFIED</text></g>';
 else if(st==='no')s+='<g transform="rotate(6 35 82)"><rect x="5" y="73" width="60" height="18" rx="2" fill="none" stroke="#b3261e" stroke-width="1.8"/><text x="35" y="85.5" text-anchor="middle" font-family="Arial,sans-serif" font-weight="700" font-size="7.5" fill="#b3261e">NOT VERIFIED</text></g>';
 else s+='<text x="35" y="84" text-anchor="middle" font-family="Arial,sans-serif" font-size="7.5" fill="#8a5a00">result awaited</text>';
 return s+'</svg>'}
/* the paper form (look A), built from one sheet at t */
function csPaper(id,x,t){var st=csState(x,t),o=[],y,ln=csLine(id);
 function T(a,b,c,s,ex){o.push('<text x="'+a+'" y="'+b+'" class="'+c+'"'+(ex||'')+'>'+esc(s)+'</text>')}
 function B(a,b,w,h){o.push('<rect x="'+a+'" y="'+b+'" width="'+w+'" height="'+h+'" class="bx"/>')}
 function K(a,b){o.push('<path d="M'+(a+2)+' '+(b+7)+' l4 5 l9 -14" class="tk"/>')}
 function H(a,b,c){o.push('<line x1="'+a+'" y1="'+b+'" x2="'+c+'" y2="'+b+'" class="ln"/>')}
 T(16,30,'prh',CSKIND[x.kind][1]);T(16,46,'prs','Hall '+hallOf(ln)+', cleaning record');H(16,54,344);
 T(16,82,'pr','Machine');B(70,64,112,26);T(78,83,'hw',csName(id).replace(/, line \d$/,''));T(196,82,'pr','Day');B(224,64,80,26);T(232,83,'hw','Day '+dayLab(dayOf(x.start)));
 T(16,114,'pr','Start');B(70,96,90,26);T(78,115,'hw',hm(x.start));T(196,114,'pr','End');B(224,96,90,26);T(232,115,'hw',hm(x.end));y=122;
 if(x.cutShort){y+=28;T(16,y,'pr','Planned');H(70,y+4,344);T(74,y,'hw',(x.plannedMin?x.plannedMin+' min, ':'')+'cut short'+(x.actualMin?' after '+x.actualMin+' min':''))}
 y+=30;T(16,y,'prb','Steps done (tick each)');
 (x.steps||[]).forEach(function(s){y+=24;B(16,y-12,14,14);if(s[1])K(16,y-12);T(40,y,'pr',csCap(s[0]))});
 y+=34;T(16,y,'pr','Signed (role)');H(92,y+4,344);T(96,y,'hw',x.signedByRole||'');
 if(x.kind==='deep'){var p=x.preStart||{},ps=p.t!=null&&t>=p.t;y+=14;B(16,y,328,52);T(24,y+17,'prb','Pre-start check, next morning');
  if(ps){T(24,y+42,'hw',hm(p.t));B(88,y+30,14,14);if(p.result==='pass')K(88,y+30);T(108,y+42,'pr',p.result==='pass'?'Passed':csCap(p.result||''))}else T(24,y+42,'hws','not yet');
  y+=64;var sw=x.swabs||[],rep=x.report!=null&&t>=x.report,h=86;B(16,y,328,h);T(24,y+16,'prb','Verification: swabs, 3 hours into next run');
  sw.slice(0,3).forEach(function(w,i){var cx=24+i*104;T(cx,y+36,'pr',csCap(w.site));
   T(cx,y+54,rep?'hws':'hwa',rep?(w.result==='not_detected'?'negative':w.result==='detected'?'positive':String(w.result||'')):t>=w.taken?(x.sent!=null&&t>=x.sent?'sent':'taken '+hm(w.taken)):'')});
  if(!sw.length)T(24,y+40,'hws','none recorded');
  T(24,y+76,'pr','Lab report received');T(136,y+76,rep?'hws':'hwa',rep?csDT(x.report)+(x.verified?', all negative':''):'awaited');y+=h}
 else{y+=14;B(16,y,328,44);T(24,y+17,'prb','Verification: swabs');T(24,y+35,'hws','none taken');y+=44}
 y+=12;
 if(st==='ok')o.push('<g transform="rotate(-6 272 '+(y+16)+')"><rect x="196" y="'+y+'" width="152" height="32" rx="4" class="sok"/><text x="272" y="'+(y+23)+'" text-anchor="middle" class="sokt">VERIFIED</text></g>');
 else if(st==='no')o.push('<g transform="rotate(5 262 '+(y+16)+')"><rect x="164" y="'+y+'" width="184" height="32" rx="4" class="sno"/><text x="256" y="'+(y+22)+'" text-anchor="middle" class="snot">NOT VERIFIED</text></g>');
 else T(24,y+22,'hwa',st==='due'?'swabs due 3 hours into the next run':st==='taken'?'swabs taken, result awaited':'swabs sent, result awaited');
 y+=44;return {h:y,svg:o.join('')}}
/* ---------- the elements ---------- */
function csBadgeSVG(past){return past?'<svg viewBox="0 0 20 24" aria-hidden="true"><rect class="cbb" x="1" y="3" width="18" height="18" rx="3" fill="#fdfbf3" stroke="#6b7785" stroke-width="1.4"/><path d="M3 8H17M3 13H17M3 18H17" stroke="#d9cfb2" stroke-width=".8"/><path d="M3 18 L6 17 L8 9 L12 8.5 L14 9 L16 17 L18 18" fill="none" stroke="#b3261e" stroke-width="1.5" stroke-linejoin="round"/></svg>'
 :'<svg viewBox="0 0 20 24" aria-hidden="true"><rect class="cbb" x="1.5" y="2.5" width="17" height="20.5" rx="2.5" fill="#8a6a45" stroke="#5e4630" stroke-width="1.2"/><rect x="4" y="5.5" width="12" height="15.5" fill="#fbf8ef"/><rect x="6" y="1" width="8" height="4" rx="1.2" fill="#a9adb2" stroke="#6c7075" stroke-width=".8"/><path d="M6 10 l1.3 1.6 l2.6 -3.4 M6 15 l1.3 1.6 l2.6 -3.4" fill="none" stroke="#1f3fa8" stroke-width="1.1" stroke-linecap="round"/><path d="M11 10.5H14.5M11 15.5H14.5" stroke="#999" stroke-width=".9"/></svg>'}
function csInit(){if(CSBOX||(!CSD&&!CSP))return;
 try{CSBOX=document.createElement('div');CSBOX.id='csbox';stage.appendChild(CSBOX);
  Object.keys(CSAT).forEach(function(id){if(id==='PAST'?!CSP:!(CSD.sheets||{})[id])return;var b=document.createElement('div');b.className='csbadge csui';b.setAttribute('data-cs',id);
   b.title=id==='PAST'?'Pasteuriser record: click':'Cleaning sheets of '+csName(id).toLowerCase()+': click';b.innerHTML=csBadgeSVG(id==='PAST');CSBOX.appendChild(b);CSB[id]=b;
   b.addEventListener('click',function(e){e.stopPropagation();csToggle(id)})});
  CSLEAD=document.createElement('div');CSLEAD.className='cslead';CSBOX.appendChild(CSLEAD);
  CSCARD=document.createElement('div');CSCARD.className='cscard csui';CSBOX.appendChild(CSCARD);
  CSCARD.addEventListener('click',function(e){e.stopPropagation();var tg=e.target;if(tg.closest('.csx')){csClose();return}if(CSSEL==='PAST')return;
   var dp=tg.closest('[data-deep]');csFull(dp?+dp.getAttribute('data-deep'):-1)});
  CSFULL=document.createElement('div');CSFULL.className='cssheet csui';CSBOX.appendChild(CSFULL);
  CSFULL.addEventListener('click',function(e){e.stopPropagation();var b=e.target.closest('button');if(!b)return;var a=b.getAttribute('data-a');
   if(a==='x')csFullClose();else if(a==='p'||a==='n'){var n=csList(CSSEL,T).length;if(!n)return;var i=CSIDX<0||CSIDX>=n?n-1:CSIDX;i=clamp(i+(a==='p'?-1:1),0,n-1);CSIDX=i;CSPIN=i<n-1;CSFKEY='';csUpdate(T)}});
  ['pointerdown','mousedown','dblclick','wheel'].forEach(function(n){[CSCARD,CSFULL].forEach(function(el){el.addEventListener(n,function(e){e.stopPropagation()},n==='wheel'?{passive:true}:false)})});
  /* slider marks: each deep clean (thin teal tick) and its verification report (small green dot), quieter than the alarm marks */
  var tl=$('simtl');if(tl&&CSD)(CSD.machines||Object.keys(CSD.sheets)).forEach(function(id){(CSD.sheets[id]||[]).forEach(function(x){if(x.kind!=='deep')return;
   var m=document.createElement('div');m.className='csmk d';m.setAttribute('data-t',x.start);m.title=csName(id)+': weekly deep clean, '+csDT(x.start);tl.appendChild(m);
   if(x.report!=null){var v=document.createElement('div');v.className='csmk v';v.setAttribute('data-t',x.report);v.title=csName(id)+': deep clean '+(x.verified?'verified':'not verified')+' by the lab report, '+csDT(x.report);tl.appendChild(v)}})});
  var q=new URLSearchParams(location.search),sq=q.get('sheet');if(sq&&CSB[sq]){CSSEL=sq;CSOPEN=q.get('full')==='1'&&sq!=='PAST';CSIDX=-1;CSPIN=false}
  window.__CS={open:function(id,full){if(!CSB[id])return false;CSSEL=id;CSOPEN=!!full&&id!=='PAST';CSIDX=-1;CSPIN=false;CSKEY=CSFKEY='';csUpdate(T);return true},close:function(){csClose()},
   prev:function(){var b=CSFULL.querySelector('[data-a=p]');if(b)b.click()},next:function(){var b=CSFULL.querySelector('[data-a=n]');if(b)b.click()},
   state:function(){return {sel:CSSEL,full:CSOPEN,idx:CSIDX,card:CSCARD.style.display!=='none'?CSCARD.textContent:'',sheet:CSFULL.style.display!=='none'?CSFULL.textContent:''}}}/* test-only */
 }catch(e){csWarn(e)}}
function csToggle(id){if(CSSEL===id){csClose();return}CSSEL=id;CSOPEN=false;CSIDX=-1;CSPIN=false;CSKEY=CSFKEY='';dirty=true;csUpdate(T)}
function csClose(){CSSEL=null;CSOPEN=false;CSKEY=CSFKEY='';if(CSCARD){CSCARD.style.display='none';CSFULL.style.display='none';CSLEAD.style.display='none'}csPlace()}
function csFull(i){if(!CSSEL||CSSEL==='PAST')return;var n=csList(CSSEL,T).length;CSOPEN=true;CSIDX=i>=0&&i<n?i:n-1;CSPIN=i>=0&&i<n-1;CSFKEY='';csUpdate(T)}
function csFullClose(){CSOPEN=false;CSFKEY='';CSKEY='';CSFULL.style.display='none';csUpdate(T)}
function csEsc(){if(!CSSEL)return false;if(CSOPEN)csFullClose();else csClose();return true}/* hook in the page's key handler */
/* ---------- the words ---------- */
function csCardHTML(id,t){if(id==='PAST')return csPastHTML(t);var L=csList(id,t),x=L[L.length-1];
 var h='<button class="csx" type="button" title="Close" aria-label="Close">&times;</button>';
 if(!x)return h+'<div class="csfacts"><b>'+esc(csName(id))+'</b>No cleaning sheet yet in this run.</div>';
 var st=csState(x,t),kd=CSKIND[x.kind][0]+(x.cutShort?', cut short':'');
 h+='<div class="csmini">'+csThumb(st,x.kind)+'<ul class="csfacts"><li><b>Machine</b>'+esc(csName(id))+'</li><li><b>Kind of clean</b>'+esc(kd)+'</li><li><b>Start to end</b>'+esc(csDT(x.start)+' to '+hm(x.end))+'</li><li><b>Signed by</b>'+esc(x.signedByRole||'')+'</li><li><b>Verified</b>'+csStateTxt(x,st)+'</li></ul></div>';
 if(x.kind!=='deep'){var di=-1;L.forEach(function(s,i){if(s.kind==='deep')di=i});
  if(di>=0){var d=L[di],ds=csState(d,t);h+='<div class="csdeep">Last deep clean: <a data-deep="'+di+'">Day '+dayLab(dayOf(d.start))+'</a>, '+(ds==='ok'?'<span class="ok">verified</span> '+esc(csDT(d.report)):ds==='no'?'<span class="no">not verified</span>':'<span class="aw">result awaited</span>')+'</div>'}}
 if(x.fromAssumptions)h+='<div class="csgrey">times from the cleaning schedule</div>';
 return h+'<div class="cshint">Click the card for the paper sheet</div>'}
function csPastHTML(t){var F=CSP.fields,R=CSP.rows,ix={},r=null,c=csCut();F.forEach(function(f,i){ix[f]=i});
 R.forEach(function(x){if(x[ix.start]<=t&&(!r||x[ix.start]>r[ix.start]))r=x});
 var h='<button class="csx" type="button" title="Close" aria-label="Close">&times;</button>';if(!r)return h+'<h5>Pasteuriser</h5><span class="csl">No make-lot heated yet in this run.</span>';
 var run=t<r[ix.end],tn=r[ix.tempMinC],tx=r[ix.tempMaxC],hs=r[ix.holdS],dv=r[ix.diversions],ok=r[ix.result]==='passed',lc=CSP.limitC,ls=CSP.limitHoldS;
 /* a printed chart-recorder strip: grid, the limit (dashed red), a trace that rises, holds between the lowest and highest recorded temperature, and falls */
 function Y(c){return (52-(clamp(c,60,80)-60)*2.2).toFixed(1)}
 var pts=[[0,52],[30,52],[52,Y(tn+.2)],[80,Y(tx)],[110,Y(tn)],[140,Y((tn+tx)/2)],[170,Y(tx-.1)],[200,Y(tn+.1)],[222,Y((tn+tx)/2)],[244,52],[266,52]];if(run)pts=pts.slice(0,1+Math.max(2,Math.round(9*clamp((t-r[ix.start])/Math.max(1,r[ix.end]-r[ix.start]),0,1))));
 var s='<svg class="csstrip" width="266" height="58" viewBox="0 0 266 58" aria-hidden="true"><rect width="266" height="58" fill="#fdfbf3" stroke="#c9bfa0"/>';
 for(var g=10;g<266;g+=22)s+='<path d="M'+g+' 0V58" stroke="#ece3c8" stroke-width="1"/>';[12,23,34,45].forEach(function(gy){s+='<path d="M0 '+gy+'H266" stroke="#ece3c8" stroke-width="1"/>'});
 s+='<path d="M0 '+Y(lc)+'H266" stroke="#b3261e" stroke-width="1" stroke-dasharray="4 3"/><text x="262" y="'+(+Y(lc)-3)+'" text-anchor="end" font-family="Arial,sans-serif" font-size="8.5" fill="#b3261e">'+lc+' °C limit</text>';
 s+='<polyline points="'+pts.map(function(p){return p[0]+','+p[1]}).join(' ')+'" fill="none" stroke="#1f3fa8" stroke-width="1.6" stroke-linejoin="round"/></svg>';
 var np={};R.forEach(function(x){np[x[ix.pasteuriser]]=1});h+='<h5>Pasteuriser '+esc(String(r[ix.pasteuriser]).replace(/^PAST-/,''))+' of '+Object.keys(np).length+' · make-lot '+esc(r[ix.makeLot])+'</h5>'+s;
 h+='<span class="csl">'+esc(csDT(r[ix.start])+(run?', heating now':' to '+hm(r[ix.end])))+' · vat '+r[ix.vat]+' · '+fmt(r[ix.litres])+' L</span>';
 if(run)h+='<span class="csl">Heating to at least '+lc+' °C for '+ls+' s</span>';
 else h+='<span class="csl">Heated <b>'+tn.toFixed(1)+(tx!==tn?' to '+tx.toFixed(1):'')+' °C</b> for <b>'+(+hs)+' s</b>, limit '+lc+' °C for '+ls+' s</span><span class="csl">'+(dv?'<span class="no">'+dv+' diversion'+(dv===1?'':'s')+'</span>':'No diversion')+', '+(ok?'<span class="ok">passed</span>':'<span class="no">'+esc(r[ix.result])+'</span>')+'</span>';
 return h+'<div class="csgrey">recorded by the '+esc(CSP.checkedByRole||'process operator')+'; the trace is drawn from the lowest and highest temperature only</div>'}
function csFullHTML(id,t){var L=csList(id,t),n=L.length,i=CSPIN&&CSIDX>=0&&CSIDX<n?CSIDX:n-1;CSIDX=i;
 var h='<div class="cshd"><b>'+esc(csName(id))+': cleaning sheets</b><span class="csn">'+(n?(i+1)+' of '+n:'')+'</span><button type="button" data-a="p"'+(i<=0?' disabled':'')+'>previous</button><button type="button" data-a="n"'+(i>=n-1?' disabled':'')+'>next</button><button type="button" class="csx" data-a="x" title="Close" aria-label="Close">&times;</button></div>';
 if(!n)return {h:h+'<div class="csempty">No cleaning sheet yet in this run.</div>',ph:0};
 var x=L[i],p=csPaper(id,x,t);
 h+='<div class="csdesk"><div class="csboard'+(i%2?' r2':'')+'"><div class="csclip"></div><svg class="cspaper" viewBox="0 0 360 '+p.h+'" role="img" aria-label="'+esc('Paper form: '+CSKIND[x.kind][0]+', '+csName(id)+', '+csDT(x.start))+'">'+p.svg+'</svg></div></div>';
 if(x.fromAssumptions)h+='<div class="csnote">times from the cleaning schedule</div>';
 return {h:h,ph:p.h}}
/* ---------- every text update (hook in text) and every camera move (hook in applyCam) ---------- */
function csUpdate(t){if(!CSBOX)return;
 try{if(CSSEL){var L=CSSEL==='PAST'?null:csList(CSSEL,t),x=L&&L[L.length-1],k=CSSEL+'|'+ALM+'|'+(L?L.length+'|'+(x?csState(x,t)+'|'+(x.preStart&&x.preStart.t<=t?1:0):''):Math.floor(t/5));
   if(k!==CSKEY){CSKEY=k;CSCARD.innerHTML=csCardHTML(CSSEL,t);CSCARD.classList.toggle('cspast',CSSEL==='PAST');CSCARD.setAttribute('data-cs',CSSEL)}
   if(CSOPEN){var n=L.length,i=CSPIN&&CSIDX>=0&&CSIDX<n?CSIDX:n-1,y=L[i],fk=CSSEL+'|'+i+'|'+n+'|'+(y?[csState(y,t),y.preStart&&y.preStart.t<=t?1:0,(y.swabs||[]).filter(function(w){return w.taken<=t}).length].join(','):'');
    if(fk!==CSFKEY){CSFKEY=fk;var f=csFullHTML(CSSEL,t);CSFULL.innerHTML=f.h;CSFULL.__ph=f.ph}}}
  csPlace()}catch(e){csWarn(e)}}
/* region level or closer; the two dairy stops always (with the alarm clock and the value band open, their fit can fall to the whole-chain level) */
function csVisible(){if(!CSBOX||(lvNow<2&&curPre!=='halls'&&curPre!=='cheese'))return false;if(document.body.classList.contains('geowait'))return false;var o=lay.style.opacity;return o===''||+o>=.5}
function csPlace(){if(!CSBOX)return;
 try{var vis=csVisible(),k=kNow(),h=cam.w*SH/SW,x0=cam.cx-cam.w/2,y0=cam.cy-h/2,top=clockH()+4,bot=SH-BOT-4,anc=null;
  for(var id in CSB){var b=CSB[id],p=CSAT[id],px=(p[0]-x0)*k,py=(p[1]-y0)*k,on=vis&&px>8&&px<SW-8&&py>top+10&&py<bot-10&&(!VEIL||inBox(p[0],p[1],VEIL,-10));
   if(on){b.style.transform='translate('+(px-10).toFixed(1)+'px,'+(py-12).toFixed(1)+'px) scale('+(lvNow>=3?1:lvNow===2?.9:.75)+')';/* smaller on a small drawing */if(id===CSSEL)anc=[px,py]}
   var d=on?'block':'none';if(b.style.display!==d)b.style.display=d;b.classList.toggle('on',id===CSSEL)}
  /* the paper sheet: left of the stage, below the alarm clock when it would reach it, above the value band */
  if(CSSEL&&CSOPEN&&vis){CSFULL.style.display='block';var rc=$('simrclock'),t0=8;CSFULL.style.top=t0+'px';
   var avail=Math.max(160,bot-t0-6),ph=CSFULL.__ph||0,sv=CSFULL.querySelector('svg.cspaper');
   if(sv&&ph){var s=clamp((avail-112)/ph,.45,1);sv.setAttribute('width',(360*s).toFixed(0));sv.setAttribute('height',(ph*s).toFixed(0))}
   if(rc&&rc.style.display!=='none'){var r1=CSFULL.getBoundingClientRect(),r2=rc.getBoundingClientRect();if(r1.right>r2.left-6&&r1.left<r2.right+6&&r1.top<r2.bottom+4){t0=clockH()+6;CSFULL.style.top=t0+'px';avail=Math.max(160,bot-t0-6);if(sv&&ph){s=clamp((avail-112)/ph,.45,1);sv.setAttribute('width',(360*s).toFixed(0));sv.setAttribute('height',(ph*s).toFixed(0))}}}}
  else if(CSFULL.style.display!=='none')CSFULL.style.display='none';
  /* the compact card: beside its badge (right, else left), inside the free area; hidden while the paper sheet is open */
  if(CSSEL&&anc&&!CSOPEN){CSCARD.style.display='block';var w=CSCARD.offsetWidth,hh=CSCARD.offsetHeight,R=SW-6,xl=anc[0]+22,side=1;
   if(xl+w>R){xl=anc[0]-22-w;side=-1}xl=clamp(xl,6,Math.max(6,R-w));var yt=clamp(anc[1]-hh/2,top,Math.max(top,bot-hh));
   CSCARD.style.transform='translate('+xl.toFixed(1)+'px,'+yt.toFixed(1)+'px)';
   var lx0=side>0?anc[0]+9:xl+w,lx1=side>0?xl:anc[0]-9,ly=clamp(anc[1],yt+8,yt+hh-8);
   if(lx1-lx0>2){CSLEAD.style.display='block';CSLEAD.style.width=(lx1-lx0).toFixed(1)+'px';CSLEAD.style.transform='translate('+lx0.toFixed(1)+'px,'+(ly-1).toFixed(1)+'px)'}else CSLEAD.style.display='none'}
  else{if(CSCARD.style.display!=='none')CSCARD.style.display='none';CSLEAD.style.display='none'}}catch(e){csWarn(e)}}
csInit();
/* === CLEAN SHEETS END === */

