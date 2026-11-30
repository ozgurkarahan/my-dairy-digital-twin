/* ==== s2: cold store pallets, dock and vehicles in the drawing, vehicle tags, tanker temperatures ==== */
/* Every pallet in the cold store comes from /api/cold-pallets (read with the other records, never per frame): one cell per
   pallet, as in the simulator, with the pallet's own lot, bin, line, hall and stock type. Between two reads while playing
   the cells are those of the last read (the status line says its time); a paused clock always has an exact read. */
var s2Cold=null,s2List=[],s2Rows=0,s2Pool={tk:[],tr:[]},s2Slot={tk:{},tr:{}},s2TrRef=null;
function s2Read(at){return twReadOpt('cold-pallets',at)}
/* the grid: 14 across as in the simulator; the rows grow with the pallets the records hold (18 rows to start, 252 places) */
function s2Grid(n){var rows=Math.max(18,Math.ceil(n/CCOL));if(rows===s2Rows)return;s2Rows=rows;CROW=rows;
 CH=Math.min(96,Math.floor((COLD[3]-COLD[1]-560)/CROW)-14);CPY=CH+14;var cs='';
 for(var r=0;r<CROW;r++)for(var c=0;c<CCOL;c++)cs+='<g class="simcell" transform="translate('+(COLD[0]+40+(CPX-CW)/2+c*CPX).toFixed(0)+' '+(COLD[1]+540+r*CPY)+')"><rect class="cr" width="'+CW+'" height="'+CH+'" rx="9" fill="#fff" stroke="#D6E1EE" stroke-width="4"/><rect class="ch" width="'+CW+'" height="'+CH+'" rx="9" fill="url(#simhatch)" display="none"/><text class="cn" x="'+CW/2+'" y="'+(CH/2+13)+'" font-size="36"></text><text class="cl" transform="translate('+(CW-15)+' '+CH/2+') rotate(-90)" y="6" font-size="16"></text><rect class="ca" x="-7" y="-7" width="'+(CW+14)+'" height="'+(CH+14)+'" rx="14" fill="none" stroke="'+AMB+'" stroke-width="12" display="none"/><rect class="cx" x="-3" y="-3" width="'+(CW+6)+'" height="'+(CH+6)+'" rx="11" fill="none" stroke="'+RED+'" stroke-width="8" display="none"/><title></title></g>';
 cgr.innerHTML=cs;CG=[].slice.call(cgr.children);CELLS=CG.map(function(g){return g.firstChild});CELLST=[];CELLLI=[];CELLAMB=[];CELLRED=[]}
function s2Apply(r){var d=r.reads[10]||null;s2Cold=d;
 s2List=d?d.pallets.slice().sort(function(a,b){return (a.t_put_away||'').localeCompare(b.t_put_away||'')||a.lot_id.localeCompare(b.lot_id)||(a.bin||'').localeCompare(b.bin||'')}):[];
 s2Grid(s2List.length);CELLST=[];ST=null;GTKKEY='';
 TW.cold=d?{as_of:r.at,count:d.count,held:d.held,packs:d.packs,cells:CELLS.length}:null}
setCells=function(){
 for(var i=0;i<CELLS.length;i++){var p=s2List[i],e=CELLS[i],g=CG[i],li=p&&LIDX[p.lot_id]!=null?LIDX[p.lot_id]:-1,hd=p&&p.stock_type!=='unrestricted',v=p?p.pallet_id+'|'+p.stock_type+'|'+li:'';
  CELLLI[i]=li;if(CELLST[i]===v)continue;CELLST[i]=v;
  if(li>=0)g.setAttribute('data-li',li);else g.removeAttribute('data-li');
  var ch=g.children[1],cn=g.children[2],cl=g.children[3],ti=g.lastChild;
  if(p){var line=+String(p.line_id||'').replace('LN-','')||(li>=0?LOTS[li].line:0),hl=HALLC[p.hall]?p.hall:hallOf(line);
   e.setAttribute('fill',HALLC[hl]);e.setAttribute('stroke',hd?RED:'#fff');e.setAttribute('stroke-width',hd?14:4);e.setAttribute('data-f','1');g.setAttribute('data-f','1');
   g.setAttribute('data-lot',p.lot_id);g.setAttribute('data-pallet',p.pallet_id);if(hd)g.setAttribute('data-held','1');else g.removeAttribute('data-held');
   ch.setAttribute('display',hd?'inline':'none');cn.textContent=line||'';cn.setAttribute('fill',HALLT[hl]);cl.textContent=p.lot_id;cl.setAttribute('fill',HALLT[hl]);
   ti.textContent=p.lot_id+' · line '+line+' · hall '+hl+(hd?' · '+(p.stock_type==='blocked'?'blocked':'held'):'')+' · bin '+p.bin+' · pallet '+p.pallet_id}
  else{e.setAttribute('fill','#fff');e.setAttribute('stroke','#D6E1EE');e.setAttribute('stroke-width',4);e.removeAttribute('data-f');
   ['data-f','data-lot','data-pallet','data-held'].forEach(function(a){g.removeAttribute(a)});ch.setAttribute('display','none');cn.textContent='';cl.textContent='';ti.textContent=''}}
 return s2List.length};
palletsOf=function(){return s2Cold?{n:s2Cold.count,h:s2Cold.held}:{n:0,h:0}};
/* pallets on the road: the simulator's own sum, over the trucks of the moves read (pallets recorded per truck at departure) */
palletsRoad=function(t){var n=0,c=0,x=0;TRUCKS.forEach(function(k){if(t>=k.depart&&t<k.arrive){n+=k.pallets;c++;if(k.channel==='export')x++}});return{pal:n,n:c,exp:x}};
/* a server without the call: the count is not claimed */
var s2Text=text;text=function(t,s){s2Text(t,s);if(!s2Cold)setK('pal','count not read:')};
/* a tanker run the records hold only in part (a run copy, before the run's record is complete): the calculated times of the moves read */
var s2TwTankers=twTankers;twTankers=function(){var out=s2TwTankers(),by={};((twMoves||{}).tanker_runs||[]).forEach(function(m){by[m.run_id]=m});
 out.forEach(function(k){var m=by[k.runId];if(!m)return;if(m.open){k.open=true;k.litres=m.litres_collected||0}
  if(m.t_unload_end==null&&m.t_unload_end_calculated){k.unloadEnd=Math.max(k.arrive,twM(m.t_unload_end_calculated));k.calc=true;if(!k.litres)k.litres=m.litres_collected||0}});
 return out};
/* the dock bay is not in the records (tms_shipments.from_location is the plant only): the page gives each truck the bay
   free first at its recorded load start, in load-start order */
function s2Bays(){if(s2TrRef===TRUCKS)return;s2TrRef=TRUCKS;var free=BAYY.map(function(){return -1e9});
 TRUCKS.slice().sort(function(a,b){return a.loadStart-b.loadStart||(a.id<b.id?-1:1)}).forEach(function(k){var b=0;
  for(var j=1;j<free.length;j++)if(free[j]<free[b])b=j;free[b]=k.depart;k.bay=b+1;k.bayAssigned=true})}
function s2Get(kind,key,id){var m=s2Slot[kind],p=m[key];if(p)return p;var pool=s2Pool[kind];
 for(var i=0;i<pool.length;i++)if(!pool[i].key){p=pool[i];break}
 if(!p){var g=kind==='tk'?mkG(tanks,id,'<g class="pl" style="--c:'+LG+'">'+ICON.tanker()+'</g><rect class="bb" x="-60" y="34" width="120" height="13" rx="4" fill="#fff" stroke="'+LG+'" stroke-width="2.5"/><rect class="bf" x="-60" y="34" width="0" height="13" rx="4" fill="#F0B429"/>')
   :mkG(trucks,id,'<rect class="trec" x="-92" y="-50" width="180" height="110" rx="26" fill="#FDECEC" stroke="'+RED+'" stroke-width="7" display="none"/><rect class="tamb" x="-86" y="-44" width="168" height="98" rx="22" fill="#FFF4E4" stroke="'+AMB+'" stroke-width="7" display="none"/><g class="pl" style="--c:'+LG+'">'+ICON.truck()+'</g><rect class="bb" x="-55" y="33" width="110" height="13" rx="4" fill="#fff" stroke="'+LG+'" stroke-width="2.5"/><rect class="bf" x="-55" y="33" width="0" height="13" rx="4" fill="'+LG+'"/>');
  p={g:g,vs:g.firstChild,amb:g.querySelector('.tamb'),rec:g.querySelector('.trec'),bar:g.querySelector('.bf'),barBg:g.querySelector('.bb'),pill:tagOv(LG)};pool.push(p)}
 p.key=key;p.g.setAttribute('data-id',id);m[key]=p;return p}
/* a truck's tag in the drawing, the simulator's wording; the pallets loaded so far are not recorded (one load start per truck), so no "n of m" */
function s2TruckTag(k,t,ld){var rset=recalledAt(t),fp=0,rp=0,nl=k.lots.length;
 k.lots.forEach(function(q){if(q[0]===FOL)fp+=q[1];if(rset[q[0]])rp+=q[1]});
 var h=fp>0?'carries <b>'+esc(LOTS[FOL].id)+'</b>: '+Math.ceil(fp/1200)+' pallet'+(Math.ceil(fp/1200)===1?'':'s')
  :rp>0?'carries recalled lots: <b>'+Math.ceil(rp/1200)+'</b> pallet'+(Math.ceil(rp/1200)===1?'':'s')
  :ld?'loading '+CHW[k.channel].replace(/^to /,'for ')+(k.pallets?' · <b>'+k.pallets+'</b> pallets':'')
  :CHW[k.channel]+' · <b>'+k.pallets+'</b> pallets · '+nl+' lot'+(nl===1?'':'s');
 return {h:h,fp:fp,rp:rp,amb:fp>0,red:!(fp>0)&&rp>0}}
/* the simulator's vehicles in the drawing, from the moves read: a tanker at its recorded intake bay while unloading, with its
   unload bar and tag; a truck at its dock bay from its recorded load start to its departure. On the drawn ground also the
   tanker backing out and the trucks on their lanes. No drawn road exists for the records' 32 rounds: tankers on their rounds are on the map only. */
drawVehicles=function(t,s,tags){var shown={},sc=Math.max(2,VEHMINPX/(VEHW*kNow()));s2Bays();
 s.tk.un.forEach(function(i){var k=SIM.tankers[i],key='tk'+k.id+'/'+k.day+'/'+k.run,p=s2Get('tk',key,k.id),P=PATHS['tnorth'+(TKBAY[i]===2?2:1)],pt=P.el.getPointAtLength(P.len);shown[key]=1;
  showG(p,pt.x,pt.y,sc,1,'data-tk',true);
  var pr=clamp((t-k.arrive)/(k.unloadEnd-k.arrive),0,1);p.bar.setAttribute('width',(120*pr).toFixed(1));p.barBg.style.display='';p.bar.style.display='';
  setTag(p.pill,'<b>'+esc(k.id)+'</b> · '+fmt(k.litres)+' L'+(k.calc?' <span class="s2c">unloading time calculated</span>':''));tags.push({o:p.pill,x:pt.x,y:pt.y-36*sc})});
 if(!GEO_ON)SIM.tankers.forEach(function(k,i){if(t<k.unloadEnd||t>=k.unloadEnd+30)return;var key='tk'+k.id+'/'+k.day+'/'+k.run;if(shown[key])return;
  var p=s2Get('tk',key,k.id),P=PATHS['tnorth'+(TKBAY[i]===2?2:1)],e=t-k.unloadEnd,pt=P.el.getPointAtLength(Math.max(0,P.len-e*P.len/Math.max(1,k.arrive-k.depart)));shown[key]=1;
  showG(p,pt.x,pt.y,sc,(1-e/30).toFixed(2),'data-tk',false);p.barBg.style.display='none';p.bar.style.display='none';p.pill.el.style.visibility='hidden'});
 (GEO_ON?s.tr.ld:s.tr.ld.concat(s.tr.on)).forEach(function(i){var k=TRUCKS[i],key='tr'+k.id,p=s2Get('tr',key,k.id),ld=t<k.depart,pt,op=1;shown[key]=1;
  if(ld)pt={x:DOCKX,y:BAYY[k.bay-1]};else{var P=PATHS['r'+k.bay+(TWCH[k.channel]||'dc')];pt=P.el.getPointAtLength(P.len*clamp((t-k.depart)/(k.arrive-k.depart),0,1));op=clamp((k.arrive-t)/12,0,1)}
  showG(p,pt.x,pt.y,sc,op.toFixed(2),'data-tr',true);p.barBg.style.display='none';p.bar.style.display='none';
  var tg=s2TruckTag(k,t,ld);p.amb.setAttribute('display',tg.fp>0?'inline':'none');p.rec.setAttribute('display',tg.rp>0?'inline':'none');setTag(p.pill,tg.h);
  p.pill.el.classList.toggle('amb',tg.amb);p.pill.el.classList.toggle('red',tg.red);tags.push({o:p.pill,x:pt.x,y:pt.y-36*sc})});
 ['tk','tr'].forEach(function(kind){s2Pool[kind].forEach(function(p){if(p.key&&!shown[p.key]){hideP(p);delete s2Slot[kind][p.key];p.key=null}})})};
/* the map: every tanker on the road keeps its short tag (its id), as on the simulator; the long text only under the pointer or when clicked */
geoTags=function(list){
 twGeoTags(list.filter(function(it){return it.red||it.amb||it.id===TWHOV||it.id===TWSEL||it.id.indexOf('miCR-')===0||it.id.indexOf('tk')===0}).map(function(it){var h=it.h,tk=it.id.indexOf('tk')===0;
  if(tk&&it.id!==TWHOV&&it.id!==TWSEL)return it;
  if(tk){var k=SIM.tankers.filter(function(x){return 'tk'+x.id===it.id&&T>=x.depart&&T<x.arrive})[0];if(k)h+=' · round '+esc(k.route)+(k.open?' · times calculated':'')}
  return Object.assign({},it,{h:h+'<span class="twest">'+TWEST+'</span>'})}))};
/* the tanker card's rows: the milk's temperature at the last recorded pickup, or "tank empty" before the first one */
geoTkCard=function(t,runs){if(!GTKC||!GTKC.classList.contains('on'))return;var key=Math.floor(t)+'|'+runs.map(function(r){return r.id+r.day+r.run}).join();if(key===GTKKEY)return;GTKKEY=key;
 var rows=runs.map(function(r){var s=geoTkInfo(r,t),lt=null;r.stops.forEach(function(x){if(x.dep!=null&&x.dep<=t&&x.temp!=null)lt=x});
  return '<div class="row"><b>'+esc(r.id)+'</b> <span class="a">'+esc(s.what)+'</span><span>Round '+esc(r.route)+' · '+fmt(s.ob)+' L collected so far · '+(s.ob>0?(lt?(+lt.temp).toFixed(1)+' °C at the last pickup':'temperature not in the pickup record'):'tank empty')+'</span></div>'}).join('');
 GTKC.lastChild.innerHTML=rows||'<div class="row"><span>No tanker on the road at this hour.</span></div>'};
/* the tanker's click card at the dairy: the intake temperature test of its run (mc_intake_tests through /api/lab) */
var s2MiCard=twMiCard;twMiCard=function(sel,t){var o=s2MiCard(sel,t);
 if(sel.kind==='tanker'){var r=GRUN[sel.id],mt=MITK[sel.id],tp=null;
  if(r&&mt&&t>=r.arrive&&twLab)(twLab.intake_tests||[]).forEach(function(x){if(x.run_id===mt.runId&&x.test==='temperature'&&x.value!=null&&twM(x.t_recorded)<=t)tp=x});
  if(tp)o.l.splice(1,0,'Milk at <b>'+(+tp.value).toFixed(1)+' °C</b> on arrival');
  if(mt&&mt.open)o.l.push('Left and due times are calculated from this round’s last finished run: the run is recorded when the tanker arrives');
  if(mt&&mt.calc)o.l.push('End of unloading and litres are calculated: the unloading is not finished in the records')}
 return o};
(function(){var css=document.createElement('style');css.textContent='.s2c{font-weight:400;opacity:.85}';document.head.appendChild(css)})();
/* ==== s2 end ==== */
