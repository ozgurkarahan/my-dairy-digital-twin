/* ---------- render: motion every frame, words and numbers at most four times a second ---------- */
var ST=null,BASE=fold(0).P;
function derive(t){var ti=Math.floor(t);if(ST&&ST.ti===ti)return ST;
 var f=fold(t),L5=[1,2,3,4,5].map(function(n){return lineState(n,t)}),mk=makeLotsAt(t),td=todayTotals(t),rd=palletsRoad(t);
 ST={ti:ti,f:f,L:L5,pal:palletsOf(f),milk:milkToday(t),tk:tankersAt(t),tr:trucksAt(t),mk:mk,td:td,rd:rd,cells:setCells(f)};return ST}
var STATE_TXT={running:'running',stopped:'short stop',idle:'idle',halted:'stopped by the alarm'};
var BANDS={running:['#EAF3FC','#BBD7F0'],stopped:['#FFF4E4','#E0A64A'],idle:['#F4F8FD','#D6E4F3'],halted:['#FBE3E5',RED]};
function motion(t,s){
 var act={};
 for(var n=1;n<=5;n++){var l=s.L[n-1],lot=l.li>=0?LOTS[l.li]:null,b=BANDS[l.state],band=$('simb'+n);
  band.setAttribute('fill',b[0]);band.setAttribute('stroke',b[1]);band.setAttribute('data-state',l.state);band.setAttribute('data-packs',lot&&lot.progressUnknown?'unknown':l.packsSoFar);band.setAttribute('data-lot',l.lot||'');
  folRing(n,t);
  var fr=l.lot&&l.state!=='idle'?(l.packsSoFar%1200)/1200:0,hh=260*fr;$('simpb'+n).setAttribute('y',(LY[n]+130-hh).toFixed(1));$('simpb'+n).setAttribute('height',hh.toFixed(1));
  if(l.state==='running'){act['r'+n]=act['b'+n]=act['c'+n]=1;act.bus=act.col=1}}
 if(s.L[2].state==='running'||s.L[3].state==='running')act.off=1;
 s.tk.un.forEach(function(i){act['in'+TKBAY[i]]=1});
 var vb=false;for(n=1;n<=NVAT;n++){var mi=s.mk.vat[n],m=mi!=null?SIM.makeLots[mi]:null,f2=m?clamp((t-m.start)/(m.end-m.start),0,1):0;$('simvf'+n).setAttribute('width',(280*f2).toFixed(1));if(m){act['v'+n]=1;vb=true}}
 if(vb)act.milk=1;
 var al=t>=ALARM;if(al)act.lab=1;
 FLEL.forEach(function(e){var on=!!act[e.getAttribute('data-g')];if(e.__on!==on){e.__on=on;e.classList.toggle('on',on)}});
 alarmMap(t,s);
 paintFollowCells();
 var tags=[];drawVehicles(t,s,tags);placeTags(tags);
 DRAWN.tk=s.tk.on.concat(s.tk.un);DRAWN.tr=s.tr.ld.concat(s.tr.on);
 if(GEO_ON)geoLayers(t,s)}/* GEO: the map's vehicles on the same clock */
function flowStep(){FLEL.forEach(function(e){if(e.__on)e.style.strokeDashoffset=(-phase).toFixed(1)})}
function dayLab(d){return d<0?MINUS+(-d):String(d)}
function caption(t,s){var ti=Math.floor(t),d=dayOf(ti),m=minOfDay(ti),parts=[],lastSign=SIGNS.length?SIGNS[SIGNS.length-1]:SIGN;
 if(SC&&SC.markers&&t>=ALARM&&t<lastSign+180){var mt=-1;SC.markers.forEach(function(x){if(x.t<=ti&&x.t>mt)mt=x.t});
  if(mt>=0)return 'Day '+dayLab(dayOf(mt))+', '+hm(mt)+'. '+SC.markers.filter(function(x){return x.t===mt}).slice(0,2).map(function(x){return x.text}).join('. ')+'.'}
 var run=function(l){return l.state==='running'||l.state==='stopped'},nr=s.L.filter(run).length,today=LOTS.filter(function(l){return l&&!l.gone&&l.day===d}),
  done=today.length&&today.every(function(l){return ti>=l.end}),cleaning=m>=840&&m<SHIFTB&&today.some(function(l){return l.shift==='A'&&ti>=l.end});
 if(STOPH&&t>=ALARM){var oh=STOPH==='A'?'B':'A',no=s.L.filter(function(l){return hallOf(l.line)===oh&&run(l)}).length;parts.push('Hall '+STOPH+' is stopped by the alarm'+(no?'; '+no+' of '+(oh==='A'?2:3)+' hall '+oh+' lines are packing':''))}
 else if(nr)parts.push(nr+' of 5 lines are packing');else if(cleaning)parts.push('Short cleaning between shifts');else if(done)parts.push('The lines have finished for today');else parts.push('The lines have not started yet');
 if(s.tr.ld.length)parts.push(m<720?'trucks are loading for the morning deliveries':s.tr.ld.length+' truck'+(s.tr.ld.length>1?'s are':' is')+' loading');
 else if(s.tr.on.length)parts.push(s.tr.on.length+' truck'+(s.tr.on.length>1?'s':'')+' on the road');
 if(s.tk.un.length)parts.push(s.tk.un.length>1?s.tk.un.length+' milk tankers are unloading':'a milk tanker is unloading');else if(s.tk.on.length)parts.push(s.tk.on.length+(s.tk.on.length>1?' milk tankers are on their rounds':' milk tanker is on its round'));
 var c=parts.slice(0,t>=ALARM?2:3).join(' · ');return c.charAt(0).toUpperCase()+c.slice(1)+'.'}
function text(t,s){var P=s.f.P,F=s.f.F,n;
 for(n=1;n<=5;n++){var l=s.L[n-1],lot=l.li>=0?LOTS[l.li]:null,txt=STATE_TXT[l.state];if(l.state==='idle'&&lot&&l.after){var mm=minOfDay(t);txt=mm>=840&&mm<SHIFTB?'short cleaning between shifts':'idle'}
  setK('ln'+n,'Line '+n);setK('lot'+n,l.lot?' · '+l.lot:'');setK('lp'+n,fmt(l.packsSoFar));setK('lr'+n,fmt(l.state==='running'&&lot?lot.rate:0));
  var su='';if(lot&&l.lot){su=lot.product==='grated'||!lot.slicer?'grater · offcuts of '+joinList(lot.offcutSources||[]):'slicer '+lot.slicer+' · cheese from make-lots '+joinList(lot.makeLots||[])}setK('su'+n,su);
  var nt=l.state==='halted'?'stopped by the alarm':'';setK('nt'+n,nt);KEYS['nt'+n][0].style.display=nt?'':'none';
  var ch=KEYS['ls'+n][0];if(KVAL['ls'+n]!==txt){KVAL['ls'+n]=txt;ch.textContent=txt;ch.className='chip '+l.state}}
 [1,2,3,4].forEach(function(sl){var c=null;CLEAN.forEach(function(x){if(x.slicer===sl&&x.day<=dayOf(t)&&(!c||x.day>c.day))c=x});
  setK('cl'+sl,c?'last cleaning checked by a clean wipe test: Day '+(c.day<0?MINUS+(-c.day):c.day):'');CLL[sl].el.style.display=c?'':'none'});
 var ti0=Math.floor(t),dd=dayOf(ti0),HP={A:0,B:0};LOTS.forEach(function(l){if(l&&!l.gone&&l.day===dd)HP[l.hall||hallOf(l.line)]+=packsSoFar(l,ti0)});
 ['A','B'].forEach(function(h){var r=0;s.L.forEach(function(l){if(hallOf(l.line)===h&&(l.state==='running'||l.state==='stopped'))r++});setK('hp'+h,fmt(HP[h]));setK('hn'+h,r)});
 setK('milk',fmt(s.milk));setK('tank',s.td.tank);setK('tankAll',s.td.tankAll);setK('ml',s.mk.n);setK('mlAll',SIM.upstream.makeLotsPerDay);setK('mkg',fmt(s.mk.kg));setK('rip',fmt(SIM.upstream.ripeningTonnes));
 var tot=HP.A+HP.B;
 setK('packed',fmt(tot));setK('pal',s.pal.n);setK('held',s.pal.h);HIDEL.forEach(function(e){e.style.display=s.pal.h>0?'':'none'});
 setK('tout',s.td.tout);setK('proad',fmt(s.rd.pal));
 setK('dcd',fmt(F.delivered_dc));setK('shops',fmt(P.shops||0));setK('homes',fmt((P.homes||0)-(BASE.homes||0)));
 setK('whd',fmt(F.delivered_wh));setK('outlets',fmt(P.outlets||0));
 setK('cgd',fmt(F.delivered_cg));setK('cgu',fmt((P.cg_used||0)-(BASE.cg_used||0)));
 setK('impd',fmt(F.delivered_imp));setK('impsold',fmt(F.sold_export));
 for(n=1;n<=NVAT;n++){var mi=s.mk.vat[n],m=mi!=null?SIM.makeLots[mi]:null;setK('vt'+n,m?m.id+' · '+fmt(m.kg)+' kg batch':'idle')}
 var al=t>=ALARM,rg=ringOn(t);alm.el.style.visibility=rg?'visible':'hidden';var tw=trigOn(t,rg),tl=trigSrc()==='lab';trg.el.style.visibility=tw&&tl?'visible':'hidden';var ta=$('simtrga'),td=tw&&!tl?'':'none';if(ta.style.display!==td)ta.style.display=td;recallClock(t);badgeUpdate(t);folTags(t);valUpdate(t);
 sidEl.textContent=clockText(t);sidEl.className=al?'al':'';var ct=caption(t,s);if(capEl.firstChild&&capEl.firstChild.textContent===ct){}else capEl.innerHTML='<span>'+esc(ct)+'</span>';
 var sl=$('simsl');if(+sl.value!==Math.round(t/5)*5&&!sliding)sl.value=Math.round(t/5)*5;
 for(n=1;n<=5;n++){var lb=$('simlbi'+n),l2=s.L[n-1],lo=l2.li>=0?LOTS[l2.li]:null;lb.style.width=(lo&&l2.lot?100*clamp(l2.packsF/lo.packs,0,1):0).toFixed(1)+'%';lb.parentNode.style.display=lo&&l2.lot?'':'none'}
 if(FOL>=0)drawerUpdate(t,s);if(drw.classList.contains('on')&&TAB==='alarm')alarmUpdate(t,s);if(drw.classList.contains('on')&&TAB==='not')noticeRender();placeBadges();
 if(GEO_ON){geoFollow(t);geoNotice()}/* GEO: the followed lot's amber lines on the map cards (after the badges above); the notice's customer on the map */
 csUpdate(t);// CLEAN SHEETS hook: the open card and sheet follow the clock
 cull()}
function render(){var t=T,s=derive(t);text(t,s);motion(t,s);textDue=false;return s}

