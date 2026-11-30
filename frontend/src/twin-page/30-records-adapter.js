/* Records adapter. Only a completed as-of read can move the displayed clock. */
var TW=window.TWIN,twWanted=null,twSerial=0,twTrace={},twLotStatus={},twCold={},twPlant=null;
/* Stage 2b: the farms come from the records (farm master), not from the older pages' ten map farms. */
/* Parity (15 Nov 2026): farms, rounds, customers and vehicles from the records go into the shapes the simulator's own map code reads
   (GP.places, GP.rounds, GR, GRUN, SIM.tankers, SIM.trucks), so its icons, roads, trails, heads, tags and tanker card draw them.
   The records hold no GPS: a vehicle's position is estimated along its road from the recorded departure, pickup and arrival times. */
var twFarmRows=[],twFarmKey='',TWFL={},TWRL={},TWCL={},TWLITKEY=null,TWHOV=null,TWSEL=null,twMoves=null,twDayKey='',twDay={farms:null,customers:null,moves:null};
var TWCH={retailer:'dc',wholesaler:'wh',manufacturer:'cg',export:'importer'},TWPARTY={retailer:'ret',wholesaler:'wh',manufacturer:'mfr'};
var TWEST='position estimated from recorded times, no GPS';
window.TWIN_ROUTES=window.TWIN_ROUTES||{};
if(GP){GP.places=GP.places.filter(function(p){return p.type!=='farm'});GP.rounds=[]}
/* the older pages' three rounds leave; the records' rounds and new customers' roads (data/twin-routes.js) join the roads the map draws */
if(GR){['tanker_north','tanker_west','tanker_south'].forEach(function(k){delete GR[k]});
 Object.keys(window.TWIN_ROUTES).forEach(function(k){var r=window.TWIN_ROUTES[k];if(!GR[k]&&r&&r.line&&r.line.length>1)GR[k]=r})}
if($('geonote'))$('geonote').textContent='Villages are real places. Farms, milk, lots and alarms are synthetic.';
function twSetFarms(rows){
 twFarmRows=(rows||[]).filter(function(f){return f.lat!==null&&f.lon!==null&&isFinite(f.lat)&&isFinite(f.lon)});
 var byRound={};twFarmRows.forEach(function(f){(byRound[f.round_id]=byRound[f.round_id]||[]).push(f)});
 var rounds=Object.keys(byRound).length,el=$('twin-farms-note');
 if(el)el.textContent=twFarmRows.length?twFarmRows.length+' farms in '+rounds+' collection rounds, from the farm master (synthetic)':
  ((rows||[]).length?(rows||[]).length+' farm IDs; no farm master in these records':'No farm master in these records');
 TW.farms={drawn:twFarmRows.length,rounds:rounds};
 var key=twFarmRows.map(function(f){return f.farm_id+'@'+f.round_id+'@'+f.lat+'@'+f.lon}).join();
 if(key!==twFarmKey&&GP){twFarmKey=key;
  GP.places=GP.places.filter(function(p){return p.type!=='farm'}).concat(twFarmRows.map(function(f){
   return {id:f.farm_id,type:'farm',party:'farm',name:f.name||('Member farm '+f.farm_id),town:f.village||'',muni:f.municipality||'',herd:f.herd_size,every:f.collection_every_days,round:f.round_id,lat:+f.lat,lon:+f.lon}}));
  GP.places.forEach(function(p){GPL[p.id]=p});
  if(twFarmRows.length){var la=twFarmRows.map(function(f){return +f.lat}).concat([GPL.dairy.lat]),lo=twFarmRows.map(function(f){return +f.lon}).concat([GPL.dairy.lon]);
   GVIEW.farms.center=[(Math.min.apply(null,lo)+Math.max.apply(null,lo))/2,(Math.min.apply(null,la)+Math.max.apply(null,la))/2]}}
 twSetRounds();GLK='';dirty=true}
/* the rounds: farms in the recorded stop order of the latest run of that route in the moves read, else nearest farm first from the dairy */
function twNearest(ids){var d=GPL.dairy,left=ids.slice(),here=[d.lon,d.lat],out=[];
 while(left.length){var best=0,bd=1e9;left.forEach(function(id,i){var p=GPL[id],dx=(p.lon-here[0])*0.56,dy=p.lat-here[1],v=dx*dx+dy*dy;if(v<bd){bd=v;best=i}});
  var id=left.splice(best,1)[0];here=[GPL[id].lon,GPL[id].lat];out.push(id)}return out}
function twSetRounds(){var by={},ord={},tk={};
 twFarmRows.forEach(function(f){(by[f.round_id]=by[f.round_id]||[]).push(f.farm_id)});
 ((twMoves||{}).tanker_runs||[]).slice().sort(function(a,b){return (a.t_depart||'').localeCompare(b.t_depart||'')}).forEach(function(m){
  ord[m.route]=(m.stops||[]).slice().sort(function(a,b){return a.stop_no-b.stop_no}).map(function(s){return s.farm_id});
  if(!tk[m.route]||(m.t_depart||'').slice(0,10)===(TW.as_of||twISO(T)).slice(0,10))tk[m.route]=m.tanker_id});
 GP.rounds=Object.keys(by).sort().map(function(id){var mine=by[id],o=(ord[id]||[]).filter(function(f){return mine.indexOf(f)>=0});
  o=o.concat(twNearest(mine.filter(function(f){return o.indexOf(f)<0})));
  return {id:id,label:'Round '+id,tanker:tk[id]||null,farms:o,route:'round_'+id}});
 twMapSync()}
/* a round's line: its real road if data/twin-routes.js has it, else a straight line dairy, farms, dairy */
function twRoundLine(r){var R0=GR&&GR[r.route];if(R0&&!R0.fallback)return R0.line;var d=[GPL.dairy.lon,GPL.dairy.lat];
 return [d].concat(r.farms.filter(function(f){return GPL[f]}).map(function(f){return [GPL[f].lon,GPL[f].lat]}),[d])}
function twM(s){return s?twMinute(s):null}
/* one tanker run as the page's GPS run shape (GRUN): along the road by distance, at each farm at its recorded pickup time, leaving at t_depart, at the dairy at t_arrive */
function twRun(k,stops){var d=[GPL.dairy.lon,GPL.dairy.lat],R0=GR&&GR['round_'+k.route],pts=stops.map(function(s){return [GPL[s.farm_id].lon,GPL[s.farm_id].lat]}),line,pins=[],n=pts.length;
 if(R0&&R0.line&&R0.line.length>=n+2){line=R0.line;var prev=0;
  pts.forEach(function(p,i){var best=-1,bd=Infinity;for(var j=prev+1;j<=line.length-2-(n-1-i);j++){var dx=(line[j][0]-p[0])*0.56,dy=line[j][1]-p[1],v=dx*dx+dy*dy;if(v<bd){bd=v;best=j}}
   if(best<0)best=prev+1;pins.push(best);prev=best})}
 else{line=[d].concat(pts,[d]);pins=pts.map(function(p,i){return i+1})}
 var c=gcum(line),A=[[0,k.depart]],ts=new Array(line.length);
 stops.forEach(function(s,i){var tp=twM(s.t_pickup);if(tp!=null)A.push([pins[i],tp])});
 var B=[A[0]];A.slice(1).forEach(function(a){var p=B[B.length-1];if(a[0]>p[0])B.push([a[0],clamp(a[1],p[1],k.arrive)])});
 B.push([line.length-1,k.arrive]);
 for(var q=0;q<B.length-1;q++){var i0=B[q][0],i1=B[q+1][0],t0=B[q][1],t1=B[q+1][1],dd=c[i1]-c[i0];
  for(var j=i0;j<=i1;j++)ts[j]=t0+(t1-t0)*(dd>0?(c[j]-c[i0])/dd:(j-i0)/((i1-i0)||1))}
 return {id:k.id,day:k.day,run:k.run,route:k.route,depart:k.depart,arrive:k.arrive,litres:k.litres,path:line,ts:ts,onRoad:!!(R0&&line===R0.line),
  stops:stops.map(function(s){var tp=twM(s.t_pickup);return {farm:s.farm_id,arr:tp,dep:tp,litres:s.litres||0,temp:s.temp_c!=null?s.temp_c:null}})}}
/* SIM.tankers and GRUN from /api/moves; none when the call is missing (an older server or run copy) */
function twTankers(){GRUN={};var out=[];
 ((twMoves||{}).tanker_runs||[]).forEach(function(m){var dep=twM(m.t_depart),arr=twM(m.t_arrive),ue=twM(m.t_unload_end);
  if(dep==null||arr==null||!(arr>dep)||!GPL.dairy)return;if(ue==null||ue<arr)ue=arr;
  var stops=(m.stops||[]).slice().sort(function(a,b){return a.stop_no-b.stop_no}).filter(function(s){return GPL[s.farm_id]});
  var k={id:m.tanker_id,day:dayOf(dep),run:m.run_no,route:m.route,bay:m.bay,depart:dep,arrive:arr,unloadEnd:ue,litres:m.litres||0,farms:stops.map(function(s){return s.farm_id}),runId:m.run_id},key=k.id+'/'+k.day+'/'+k.run;
  if(GRUN[key])return;GRUN[key]=twRun(k,stops);out.push(k)});
 GLK='';return out}
/* SIM.trucks from /api/moves: dest = the customer's place (its channel's place when the record has none); lots as [lot index, packs] */
function twTrucks(indices){var out=[];
 ((twMoves||{}).trucks||[]).forEach(function(m){var dep=twM(m.t_depart),arr=twM(m.t_arrive);if(dep==null||arr==null||!(arr>dep)||!CHW[m.channel])return;
  var ls=twM(m.t_load_start);if(ls==null||ls>dep)ls=dep;
  var dest=m.place_id&&(m.place_id==='importer'||GPL[m.place_id])?m.place_id:TWCH[m.channel];if(!dest)return;
  out.push({id:m.truck_id,day:dayOf(dep),channel:m.channel,dest:dest,exit:GEXITS.indexOf(m.exit)>=0?m.exit:null,loadStart:ls,depart:dep,arrive:arr,unloadEnd:twM(m.t_unload_end),
   pallets:m.pallets||0,packs:m.packs||0,customer:m.customer_gln,bay:null,
   lots:(m.lots||[]).map(function(l){return [indices[l.lot_id],l.packs||0]}).filter(function(q){return q[0]!=null})})});
 GLK='';return out}
/* new customers (place_id not on the map yet) become customer places, with their channel's icon and card style */
function twPlaceCustomers(rows){(rows||[]).forEach(function(c){var id=c.place_id;if(!id||id==='importer'||GPL[id]||!GP)return;
  if(c.lat===null||c.lon===null||!isFinite(c.lat)||!isFinite(c.lon))return;var ch=c.channel||c.kind;
  var p={id:id,type:'customer',party:TWPARTY[ch]||'ret',name:c.name||id,town:c.town||'',lat:+c.lat,lon:+c.lon,gln:c.gln};GP.places.push(p);GPL[id]=p});
 twMapSync()}
function twPlaceOf(gln,channel){var c=(TW.customers||[]).find(function(x){return x.gln===gln});var id=c&&c.place_id;
 return id&&(id==='importer'||GPL[id])?id:TWCH[(c&&(c.channel||c.kind))||channel]}
/* the map's own labels for what the records add: farm codes, round names (lit rounds only), new customers' cards, per-customer delivered packs */
function twMapSync(){if(!GEO_ON||!GEOMAP||!GLBL.dairy||!GP)return;
 GP.places.forEach(function(p){
  if(p.type==='farm'&&!TWFL[p.id]){TWFL[p.id]=gmk('geofarm twfarm','<span class="geon">'+esc(p.id)+'</span>',p.lon,p.lat,'top-left',[9,-9])}
  if(p.type==='customer'&&!GLBL[p.id]){var a=GANCH[p.id]||['bottom',[0,-10]];
   GLBL[p.id]=gmk('geoplace','<span class="geon">'+esc(p.name)+'</span><span class="geot">'+esc(p.town)+'</span>',p.lon,p.lat,a[0],a[1]);
   GLBL[p.id].setAttribute('data-pr',9);GLBL[p.id].style.setProperty('--pc',dhex(GCC[p.party]||GCC.log))}
  if(p.type==='customer'&&GLBL[p.id]&&!TWCL[p.id]){var box=GLBL[p.id].firstChild,own=box.querySelector('[data-k="'+({dc:'dcd',wh:'whd',cg:'cgd'})[p.id]+'"]'),g=own&&own.closest('.geok');
   /* the channel total stays in the drawing's lanes; the map card shows this customer's own packs */
   if(g){g.style.display='none';g.insertAdjacentHTML('afterend','<span class="geok twcd"></span>')}else gAdd(GLBL[p.id],'<span class="geok twcd"></span>');
   TWCL[p.id]=box.querySelector('.twcd')}});
 GP.rounds.forEach(function(r){if(TWRL[r.id])return;var x=0,y=0,n=0;r.farms.forEach(function(f){var p=GPL[f];if(p){x+=p.lon;y+=p.lat;n++}});if(!n)return;
  TWRL[r.id]=gmk('georound twround','<span class="geon">'+esc(r.label)+' · '+r.farms.length+(r.farms.length===1?' farm':' farms')+'</span>',x/n,y/n,'bottom',[0,-16]);TWRL[r.id].setAttribute('data-pr',4)});
 if(GCARD.farm&&TW.farms){var gt=GCARD.farm.querySelector('.geot');if(gt)gt.textContent=TW.farms.drawn+' farms from the records, '+TW.farms.rounds+' rounds'}
 if(GTKC){var sb=GTKC.querySelector('.sub');if(sb)sb.textContent='Position estimated from recorded times, no GPS'}
 twCustLines();twMiSync();TWLITKEY=null;GEOINS='';dirty=true}
function twCustLines(){for(var id in TWCL){var h='<i class="sq s"></i> <b>'+fmt((TW.custPacks||{})[id]||0)+'</b> delivered, last 24 h';if(TWCL[id].__h!==h){TWCL[id].__h=h;TWCL[id].innerHTML=h}}}
/* farm codes and round names light with the farms and rounds geoTrace lights */
function twLitLabels(){var k=GTR.key+'|'+twFarmKey+'|'+Object.keys(TWRL).length;if(k===TWLITKEY)return;TWLITKEY=k;
 for(var id in TWFL)TWFL[id].classList.toggle('twlit',!!GTR.hex[id]);for(var r in TWRL)TWRL[r].classList.toggle('twlit',!!GTR.rounds[r])}
/* the lit farms and rounds come from the records' trace of the followed lot (amber), not from the drawing's ten farms.
   An alarm colours no farm (#66): its finding is made after pasteurisation (a machine swab or a finished pack); TW.affectedTrace is still read for the panel and the farm card */
geoTrace=function(clip){var f={},hx={},rd={},key='',roads=[],tr=TW.selected&&s4TraceOn()&&twTrace[TW.selected];
 ((tr&&tr.farms)||[]).forEach(function(id){hx[id]=AMB});
 Object.keys(hx).forEach(function(id){f[id]=ghex(hx[id]);key+=id+hx[id]});
 GP.rounds.forEach(function(r){var c=null;r.farms.forEach(function(x){if(hx[x]&&!c)c=hx[x]});if(!c)return;rd[r.id]=c;key+=r.id+c;var col=ghex(c),R0=GR[r.route];
  if(clip){if(R0&&!R0.fallback)GROADC.forEach(function(x){if(x.key===r.route)roads.push({path:x.path,color:col})});else gclip(twRoundLine(r),null).forEach(function(x){roads.push({path:x.path,color:col})})}
  else roads.push({path:twRoundLine(r),color:col})});
 GTR={farms:f,hex:hx,rounds:rd,key:key+'|'+clip,roads:roads};return GTR};
/* a truck to a customer with no road in the files yet drives a straight line (kept out of the drawn roads) */
var twGeoTruck=geoTruck;geoTruck=function(k){var d=GTDEST[k.id];
 if(d&&GR&&!GR['truck_'+d]&&GPL[d]&&GPL.dairy)GR['truck_'+d]={km:null,min:Math.max(1,(k.arrive-k.depart)/1.2),line:[[GPL.dairy.lon,GPL.dairy.lat],[GPL[d].lon,GPL[d].lat]],fallback:true};
 return twGeoTruck(k)};
var twGeoStatic=geoStatic;geoStatic=function(){twGeoStatic();GROADS=GROADS.filter(function(r){return !GR[r.key].fallback});GROADC=GROADC.filter(function(r){return !GR[r.key].fallback})};
/* an export truck takes the way out the records name; otherwise the page's own choice */
var twGeoTruckDest=geoTruckDest;geoTruckDest=function(){var fresh=GTDREF!==TRUCKS;twGeoTruckDest();if(fresh)TRUCKS.forEach(function(k){if(k.dest==='importer'&&k.exit)GTDEST[k.id]=k.exit})};
/* stop 6 frames every customer on the map */
geoCustomers=function(){var b=new maplibregl.LngLatBounds();GP.places.forEach(function(p){if(p.type==='customer'||p.id==='dairy'||p.id==='x_se')b.extend([p.lon,p.lat])});b.extend(GEXPAT);
 var dr=stage.classList.contains('simdr')?DRW:0,c=GEOMAP.cameraForBounds(b,{padding:{top:TOPI+150,bottom:BOT+150,left:235,right:dr+150}});
 if(!c)return GVIEW.whole;return {center:[c.center.lng,c.center.lat],zoom:c.zoom-0.1,pitch:35,bearing:-8}};
/* farm codes when zoomed in (zoom 9.8 and closer) or lit; they give way to each other, lit ones first */
var twGeoNear=geoNear;geoNear=function(){twGeoNear();GEOEL.classList.toggle('twzoom',GEOMAP.getZoom()>=9.8)};
/* while playing with a still camera the labels do not move: their culling (about 120 label boxes measured) runs at most 5 times a second;
   a call skipped here clears geoCullIf's key, so the next frame calls again (#187) */
var twCullT=0;var twGeoCull=geoCull;geoCull=function(){var now=performance.now();if(playing&&GEOMAP&&!GEOMAP.isMoving()&&now-twCullT<200){GCK='';return}twCullT=now;
 twGeoCull();if(!GEOEL)return;var placed=[],ls=[];
 for(var id in TWFL){var e=TWFL[id];if(e.classList.contains('geooff'))continue;var r=(e.firstChild||e).getBoundingClientRect();if(r.width<2||r.height<2)continue;ls.push({e:e,r:r,lit:e.classList.contains('twlit')?1:0})}
 ls.sort(function(a,b){return b.lit-a.lit});ls.forEach(function(it){if(hit(it.r,placed))it.e.classList.add('geooff');else placed.push(it.r)})};
/* the labels the map makes at load, then the records' own */
/* the vehicle under the pointer (within 16 px) or clicked: found from the map's own mouse events */
function twVehAt(e){if(!e||!e.point||GEO_O>=.5)return null;var best=null,bd=16;(TW.mapVehicles||[]).forEach(function(v){var q=GEOMAP.project(v.p),d=Math.hypot(q.x-e.point.x,q.y-e.point.y);if(d<=bd){bd=d;best=v.id}});return best}
function twVehEvents(){if(twVehEvents.on||!GEOMAP)return;twVehEvents.on=true;
 GEOMAP.on('mousemove',function(e){var id=twVehAt(e);if(id!==TWHOV){TWHOV=id;TW.hovered=id;GEOMAP.getCanvas().style.cursor=id?'pointer':'';dirty=true}});
 GEOMAP.on('mouseout',function(){if(TWHOV){TWHOV=null;TW.hovered=null;dirty=true}});
 GEOMAP.on('click',function(e){var id=twVehAt(e);if(id||TWSEL){TWSEL=id&&id!==TWSEL?id:null;TW.selectedVehicle=TWSEL;dirty=true}
  /* the click card: a vehicle first, else a farm, customer or way out */
  if(MI_ON){var v=id&&(TW.mapVehicles||[]).filter(function(x){return x.id===id})[0],mid=v?v.mi:twPlaceAt(e);if(mid)miToggle(mid)}})}
var twGeoLabels=geoLabels;geoLabels=function(){twVehEvents();var pl=GP.places,rd=GP.rounds;/* the page's own pass labels the fixed places only; farms and rounds get twMapSync's labels */
 GP.places=pl.filter(function(p){return p.type!=='farm'});GP.rounds=[];try{twGeoLabels()}finally{GP.places=pl;GP.rounds=rd}twMapSync()};
/* the tanker card: what the records say (recorded pickups so far), no speed or temperature */
geoTkInfo=function(r,t){var ob=0,what='returning to the dairy',i,s;
 for(i=0;i<r.stops.length;i++)if(r.stops[i].dep!=null&&r.stops[i].dep<=t)ob+=r.stops[i].litres;
 for(i=0;i<r.stops.length;i++){s=r.stops[i];if(s.arr!=null&&t<s.arr){what='driving to '+s.farm;break}}
 return {v:null,c:null,ob:ob,what:what}};
geoTkCard=function(t,runs){if(!GTKC||!GTKC.classList.contains('on'))return;var key=Math.floor(t)+'|'+runs.map(function(r){return r.id+r.day+r.run}).join();if(key===GTKKEY)return;GTKKEY=key;
 var rows=runs.map(function(r){var s=geoTkInfo(r,t);
  return '<div class="row"><b>'+esc(r.id)+'</b> <span class="a">'+esc(s.what)+'</span><span>Round '+esc(r.route)+' · '+fmt(s.ob)+' L collected so far</span></div>'}).join('');
 GTKC.lastChild.innerHTML=rows||'<div class="row"><span>No tanker on the road at this hour.</span></div>'};
/* vehicle tags: 16 tankers and about 10 trucks a day would cover the map; a tag shows for the vehicle under the pointer or clicked, and for trucks carrying alarm or followed lots */
var twGeoTags=geoTags;geoTags=function(list){
 twGeoTags(list.filter(function(it){return it.red||it.amb||it.id===TWHOV||it.id===TWSEL||it.id.indexOf('miCR-')===0/* the one sample courier: its tag always, as on the simulator */}).map(function(it){var h=it.h;
  if(it.id.indexOf('tk')===0){var k=SIM.tankers.filter(function(x){return 'tk'+x.id===it.id&&T>=x.depart&&T<x.arrive})[0];if(k)h+=' · round '+esc(k.route)}
  return Object.assign({},it,{h:h+'<span class="twest">'+TWEST+'</span>'})}))};
function twKeyNote(){if(!DKEYEL||DKEYEL.querySelector('.twnote'))return;var d=document.createElement('div');d.className='twnote';d.textContent='Tankers and trucks: '+TWEST;DKEYEL.appendChild(d);DKPOS=''}
var twGeoDesign=geoDesign;
/* the driven part of a road line up to fraction f (by distance), ending at the vehicle */
function twUpTo(g,f){var x=f*g.tot,c=g.c,lo=0;while(lo<c.length-2&&c[lo+1]<=x)lo++;return g.path.slice(0,lo+1).concat([gAlong(g,f)])}
/* the colour key is placed at most 4 times a second; a paused page gets one more pass after its last redraw (the key sat on the farm card) */
var twKeyT=0;
geoDesign=function(L,t,s){var keySkip=!!DKEYEL&&performance.now()-DKT<250;
 var out=twGeoDesign(L,t,s).filter(function(l){return l.id!=='geo-pings'});/* no GPS points: the records have none */
 if(keySkip){clearTimeout(twKeyT);twKeyT=setTimeout(function(){dirty=true},300)}
 try{if(window.deck&&GEOMAP&&GEOEL){twKeyNote();twLitLabels();var clip=GEO_O>0,hv=[],done=[],act=[],seen={};
  function add(list,path,col){if(path.length<2)return;if(clip)gclip(path,null).forEach(function(x){list.push({path:x.path,color:col})});else list.push({path:path,color:col})}
  /* each tanker on the road: the road it has driven since the dairy, solid green (the simulator's trail plus its GPS points);
     its round's road, medium green; the other rounds stay the faint grey roads */
  s.tk.on.forEach(function(i){var k=SIM.tankers[i],r=GRUN[k.id+'/'+k.day+'/'+k.run];if(!r)return;var a=geoAt(r,t),p=a.p;
   add(done,r.path.slice(0,a.lo+1).concat([p]),GC.farm.concat(235));
   var R0=GR['round_'+k.route];if(R0&&!R0.fallback&&!seen[k.route]){seen[k.route]=1;add(act,R0.line,GC.farm.concat(120))}
   if(clip&&inFoot(p))return;hv.push({id:'tk'+k.id,p:p,mi:k.id+'/'+k.day+'/'+k.run})});
  /* each truck on the road: the road it has driven, in its colour (red or amber when it carries alarm or followed lots) */
  s.tr.on.forEach(function(i){var k=TRUCKS[i],g=geoTruck(k);if(!g||(g.ab&&t>=k.depart+g.du))return;var f=clamp((t-k.depart)/g.du,0,1),p=gAlong(g,f);
   add(done,twUpTo(g,f),(GTRRED[k.id]?GCRED:(GTRAMB[k.id]?GCAMB:g.color)).concat(220));
   if(clip&&inFoot(p))return;hv.push({id:'tr'+k.id,p:p,mi:k.id})});
  TW.mapVehicles=hv;TW.mapTrails={driven:done.length,rounds:Object.keys(seen).length};
  var cl=null;out.forEach(function(l){if(l.id==='mi-courier')cl=l});TW.mapLab={icon:out.some(function(l){return l.id==='mi-lab'}),courier:cl?cl.props.data.map(function(v){return {id:v.id,p:v.p}}):[]};/* test hook: what the map draws of the lab */
  var at=out.map(function(l){return l.id}).indexOf('geo-places');if(at<0)at=out.length;
  out.splice(at,0,new deck.PathLayer({id:'tw-rounds-active',data:act,getPath:function(d){return d.path},getColor:function(d){return d.color},getWidth:3,widthUnits:'pixels',capRounded:true,jointRounded:true}),
   new deck.PathLayer({id:'tw-driven',data:done,getPath:function(d){return d.path},getColor:function(d){return d.color},getWidth:4,widthUnits:'pixels',capRounded:true,jointRounded:true}))}}catch(e){if(window.console)console.warn('twin map: '+e.message)}
 return out};
/* Click cards (the simulator's MAP INFO card, fed by the records). window.MAPINFO is an empty shell (lab, courier and lab reports filled by twLabApply from /api/lab),
   so the module runs; its card text comes from twMiCard below; clicks come from the map's own click event (twVehEvents). */
/* Lab build: the laboratory and the sample courier join the key once /api/lab has given the lab (never without it) */
var twMiKeyAdd=miKeyAdd;miKeyAdd=function(){if(MILAB)twMiKeyAdd()};
/* the records are the truth: no report is cut after a first positive (the simulator cut alarm A's world for other alarms) */
miCut=function(){return Infinity};
miPick=function(){return true};
/* the dairy card's side: miDairySide is the simulator's again, at most four times a second (lane S1 block) *//* deck picking did not fire here; twVehEvents opens the cards */
function twMiSync(){if(!MI_ON)return;MITK={};SIM.tankers.forEach(function(k){MITK[k.id+'/'+k.day+'/'+k.run]=k});
 MIHP.length=0;GP.places.forEach(function(p){if(p.type!=='dairy')MIHP.push({id:p.id,p:[p.lon,p.lat]})});if(MILAB)MIHP.push({id:'lab',p:[MILAB.lon,MILAB.lat]})}
var twMiInit=miInit;miInit=function(){twMiInit();twMiSync();twLabLabel()};
/* the nearest farm, customer or way out within 16 px of a click */
function twPlaceAt(e){if(!e||!e.point||GEO_O>=.5)return null;var best=null,bd=16;
 GP.places.forEach(function(p){if(p.type==='dairy')return;var q=GEOMAP.project([p.lon,p.lat]),d=Math.hypot(q.x-e.point.x,q.y-e.point.y);if(d<=bd){bd=d;best=p.id}});
 if(MILAB){var ql=GEOMAP.project([MILAB.lon,MILAB.lat]),dl=Math.hypot(ql.x-e.point.x,ql.y-e.point.y);if(dl<=bd){bd=dl;best='lab'}}return best}
function twHM(m){return m==null?'not recorded':(dayOf(m)===dayOf(T)?hm(m):twTime(twISO(m)))}
var TWGRP={affected:['#A4262C','affected'],uncertain:['#A3520A','uncertain'],suspect:['#A3520A','suspect']};
function twLotChip(li,packs){var l=LOTS[li];if(!l)return '';var g=TW.scope&&TW.scope.groups[l.id],c=g&&TWGRP[g.g],fol=FOL===li;
 return '<span style="white-space:nowrap'+(c?';color:'+c[0]+';font-weight:700':'')+(fol?';background:#FFF4E4;outline:1px solid #E3B27A':'')+'">'+esc(l.id)+(c?' ('+c[1]+')':'')+(fol?' (followed)':'')+'</span> '+fmt(packs)}
function twMiCard(sel,t){var k=sel.kind,id=sel.id,L=[],tt='',sb='',pc=MICARDH,gr='synthetic records';
 if(k==='farm'){var fp=GPL[id],last=null,next=null,now=null;tt=fp.name||('Member farm '+id);sb=id+' · '+(fp.town||'')+(fp.muni?', '+fp.muni:'');pc=dhex(GCC.farm);
  ((twMoves||{}).tanker_runs||[]).forEach(function(m){(m.stops||[]).forEach(function(s){if(s.farm_id!==id)return;var tp=twM(s.t_pickup),x={t:tp,tk:m.tanker_id,l:s.litres||0,dep:twM(m.t_depart)};
   if(tp<=t){if(!last||tp>last.t)last=x}else{if(!next||tp<next.t)next=x;if(x.dep<=t&&(!now||tp<now.t))now=x}})});
  if(fp.herd)L.push('<b>'+fmt(fp.herd)+'</b> cows'+(last&&fp.every?' · about <b>'+fmt(last.l/fp.every)+'</b> L of milk a day':''));
  L.push(fp.every?'Milk collected every '+(fp.every===1?'day':fp.every===2?'second day':fp.every+' days'):'Collection rhythm not recorded');
  if(now)L.push('Tanker '+esc(now.tk)+' on its way here, due '+twHM(now.t));
  if(last)L.push('Last pickup <b>'+twHM(last.t)+'</b>, '+esc(last.tk)+', <b>'+fmt(last.l)+'</b> L');
  if(next)L.push('Next pickup <b>'+twHM(next.t)+'</b>, '+esc(next.tk));else L.push(last?'No further pickup in today’s trips':'No pickup in the trips read');
  var rd=GP.rounds.filter(function(r){return r.id===fp.round})[0];L.push('Round '+esc(fp.round||'not recorded')+(rd&&rd.farms.length?' · '+rd.farms.length+' farm'+(rd.farms.length===1?'':'s'):''));
  if(GTR.hex[id])L.push('<span style="color:#A3520A;font-weight:700">Supplied milk to the followed lot</span>');
  if(((TW.affectedTrace||{}).farms||[]).indexOf(id)>=0)L.push('<span style="color:var(--muted)">Supplied milk used in lots of the list. The milk is not suspected: the finding was made after pasteurisation.</span>')}
 else if(k==='tanker'){var r=GRUN[id],mt=MITK[id];tt='Milk tanker '+mt.id;sb='Round '+mt.route+' · run '+mt.run+' of the day';pc=dhex(GCC.farm);
  var done=r.stops.filter(function(s){return s.dep!=null&&s.dep<=t}),todo=r.stops.filter(function(s){return !(s.dep!=null&&s.dep<=t)});
  if(t<r.arrive){var s=geoTkInfo(r,t);L.push(esc(s.what.charAt(0).toUpperCase()+s.what.slice(1)));L.push('<b>'+fmt(s.ob)+'</b> L of milk on board');
   var lt=done.length?done[done.length-1]:null;if(lt&&lt.temp!=null)L.push('Milk at <b>'+(+lt.temp).toFixed(1)+' °C</b> at the last pickup');/* hook: temp_c, once the API gives it */
   L.push('Collected: '+(done.length?esc(done.map(function(x){return x.farm}).join(', ')):'none yet'));if(todo.length)L.push('Still to collect: '+esc(todo.map(function(x){return x.farm}).join(', ')));
   L.push('Due at the dairy <b>'+twHM(mt.arrive)+'</b>, bay '+esc(mt.bay||'not recorded'))}
  else{L.push('At the dairy: <b>'+fmt(mt.litres)+'</b> L to unload, bay '+esc(mt.bay||'not recorded'));L.push('Unloading until '+twHM(mt.unloadEnd));L.push('Farms: '+esc(r.stops.map(function(x){return x.farm}).join(', ')))}
  L.push('Farm sample bottles on board: <b>'+done.length+'</b>');
  if(t>=r.arrive&&twLab){var ab=null;(twLab.intake_tests||[]).forEach(function(x){if(x.run_id===mt.runId&&x.test==='antibiotic'&&twM(x.t_recorded)<=t)ab=x});/* Lab build: the intake test from the records */
   L.push(ab?'Intake test for antibiotics: <b>'+esc(ab.result)+'</b>':'Intake test for antibiotics: not recorded yet')}
  L.push('Left the dairy '+twHM(mt.depart));gr=TWEST}
 else if(k==='lab'){var st=twLabState(t),ls=null;tt=MILAB.name;sb=MILAB.town;pc=MICARDH;
  L.push('Tests '+esc((MILAB.tests||[]).join(', ')).replace(/^listeria/,'Listeria'));
  L.push(st.way?'On the way now: <b>'+st.way+'</b> sample'+(st.way===1?'':'s'):'No samples on the way now');
  L.push('In analysis now: <b>'+st.ana+'</b> sample'+(st.ana===1?'':'s'));
  if(st.wait)L.push('Taken, waiting for the courier: <b>'+st.wait+'</b>');
  miGroups().forEach(function(x){if(x.t<=t)ls=x});
  L.push(ls?'Last report '+twHM(ls.t)+': '+(miBad(ls)?'<span class="mired">'+miSum(ls)+'</span>':miSum(ls)):'No report in the last '+TWLABDAYS+' days');
  if(st.ta)L.push('A swab result usually takes about '+st.ta+' h');
  gr='synthetic records'+(st.est?'; courier arrival estimated from earlier lab receipts, no GPS':'')}
 else if(k==='truck'){var tk=miTruck(id),g=geoTruck(tk),dx=GTDEST[tk.id],dp=GPL[tk.dest]||{},cw=CHW[tk.channel]||'',ti=Math.floor(t);tt='Delivery truck '+tk.id;sb=cw.charAt(0).toUpperCase()+cw.slice(1);pc=dhex((g&&g.cc)||GCC.log);
  L.push(tk.dest==='importer'?'Export: leaves Denmark at '+esc(miName(dx))+(tk.exit?'':' (way out not recorded: map assumption)'):'To '+esc((dp.name||tk.dest)+(dp.town?', '+dp.town:'')));
  L.push('<b>'+tk.pallets+'</b> pallets · <b>'+fmt(tk.packs||0)+'</b> packs');
  var nl=lotsOn(tk,ti);L.push('<b>'+nl+'</b> lot'+(nl===1?'':'s')+' on board');
  tk.lots.slice(0,6).forEach(function(q){L.push(twLotChip(q[0],q[1]))});if(tk.lots.length>6)L.push('and '+(tk.lots.length-6)+' more lots');
  L.push('Left the dairy '+twHM(tk.depart)+(tk.dest==='importer'&&g?', at '+esc(miName(dx))+' '+twHM(tk.depart+g.du)+', at the importer '+twHM(tk.arrive):', due '+twHM(tk.arrive)));
  var tg=truckTag(tk,t,false,1);if(tg.rp>0)L.push('<span class="mired">Affected or uncertain lots on board: '+Math.ceil(tg.rp/1200)+' pallet'+(Math.ceil(tg.rp/1200)===1?'':'s')+'</span>');gr=TWEST}
 else if(k==='cust'||k==='exp'){var c=(TW.customers||[]).filter(function(x){return k==='exp'?x.place_id==='importer'||x.kind==='export':x.place_id===id})[0]||{},P=GPL[id]||{},pid=k==='exp'?'importer':id,d0=dayOf(t);
  tt=c.name||P.name||'';sb=k==='exp'?'abroad, reached through four ways out':(c.town||P.town||'');pc=dhex(k==='exp'?GCC.log:(GCC[P.party]||GCC.log));
  var nt=TRUCKS.filter(function(x){return x.dest===pid&&x.day===d0}).length;L.push('Today: <b>'+nt+'</b> truck'+(nt===1?'':'s')+' in the trips read');
  L.push('Packs delivered, last 24 h: <b>'+fmt((TW.custPacks||{})[pid]||0)+'</b>');
  var R0=GR['truck_'+id];if(k==='cust'&&R0&&!R0.fallback&&R0.km)L.push('<b>'+fmt(R0.km)+'</b> km by road, about '+miH(R0.min/60)+' from the dairy');
  if(k==='exp')L.push('Ways out: '+esc(GEXITS.map(miName).join(', ')))}
 else if(k==='exit'){var ex=GP.exits.filter(function(e){return e.id===id})[0]||{},d1=dayOf(t);tt=miName(id);sb='to '+(ex.to||'')+' · '+(ex.mode||'');pc=dhex(GCC.log);
  var ne=TRUCKS.filter(function(x){return x.dest==='importer'&&x.day===d1&&GTDEST[x.id]===id}).length;L.push('Today: <b>'+ne+'</b> export truck'+(ne===1?'':'s')+' through here');
  gr='the way out is from the records when recorded, else a map assumption'}
 return {t:tt,s:sb,l:L,g:gr,pc:pc}}
miCard=function(sel,t){return twMiCard(sel,t)};
/* Lab build (15 Nov 2026): the contract laboratory, the sample courier and the lab reports from /api/lab, in the shapes the
   simulator's MAP INFO code reads (MILAB, MAPINFO.courier, MAPINFO.reports), so its icon, label, courier van, tag, report arcs,
   dairy report line and colour key draw them. Read with the other records (exact read and background refresh), never per frame.
   No courier table in the records: a trip leaves at the samples' recorded send time (lims_submissions.t_sent) and arrives at the
   lab's recorded receipt (lims_results.t_received); before a result is recorded, at the send time plus the median of earlier receipts. */
var twLab=null,TWLABDAYS=3,twLabIdx={res:{},typ:null};
function twLabApply(d){twLab=d||null;MIGC=null;MIFIRST=null;MIKEY='';
 if(!d||!d.lab||!isFinite(d.lab.lat)||!isFinite(d.lab.lon)){MILAB=null;MI.reports=[];MI.courier=[];twLabIdx={res:{},typ:null};
  if(MILBL)MILBL.style.display='none';if(MISEL&&MISEL.kind==='lab')miClose(true);TW.lab=null;return}
 MILAB={id:'lab',name:d.lab.name,town:d.lab.town||'',lat:+d.lab.lat,lon:+d.lab.lon,tests:d.lab.tests||[]};
 var S={},res={},tr=[],trips={};(d.samples||[]).forEach(function(s){S[s.sample_id]=s;var a=twM(s.t_sent),b=twM(s.t_lab_received);if(a!=null&&b!=null&&b>=a)tr.push(b-a)});
 (d.results||[]).forEach(function(r){var t=twM(r.t_recorded);if(t!=null&&(res[r.sample_id]==null||t<res[r.sample_id]))res[r.sample_id]=t});
 tr.sort(function(a,b){return a-b});var typ=tr.length?tr[Math.floor(tr.length/2)]:null;twLabIdx={res:res,typ:typ,S:S};
 (d.samples||[]).forEach(function(s){var dep=twM(s.t_sent);if(dep==null)return;(trips[s.t_sent]=trips[s.t_sent]||{dep:dep,ss:[]}).ss.push(s)});
 MI.courier=Object.keys(trips).sort().map(function(k){var x=trips[k],rec=x.ss.map(function(s){return twM(s.t_lab_received)}).filter(function(v){return v!=null&&v>=x.dep}),c={swab:0,product:0};
  x.ss.forEach(function(s){if(c[s.kind]!=null)c[s.kind]++});
  return {id:'CR-'+k.replace(/\D/g,'').slice(2),depart:x.dep,arrive:rec.length?Math.min.apply(null,rec):(typ!=null?x.dep+typ:null),est:!rec.length,counts:c,
   priority:x.ss.every(function(s){return s.priority==='urgent'})?'urgent':'routine',samples:x.ss.map(function(s){return s.sample_id})}})
  .filter(function(c){return c.arrive!=null&&c.arrive>c.depart});
 /* reports: the results grouped by the minute the dairy recorded them; a later version counts as a confirmation only when positive */
 var G={};(d.results||[]).forEach(function(r){var t=twM(r.t_recorded);if(t==null)return;var s=S[r.sample_id]||{},pos=r.result==='detected'||r.listeria_spp==='detected',cor=(r.version||1)>1&&pos,k=t+'|'+cor,g=G[k];
  if(!g)g=G[k]={t:t,corrected:cor,samples:0,kinds:{swab:0,product:0},positives:0,positive:[]};
  g.samples++;if(g.kinds[s.kind]!=null)g.kinds[s.kind]++;if(pos){g.positives++;g.positive.push({sample:r.sample_id,equipment:s.equipment_id||s.lot_id||r.sample_id})}});
 MI.reports=Object.keys(G).map(function(k){return G[k]}).sort(function(a,b){return a.t-b.t});
 twLabLabel();twMiSync();TW.lab={samples:(d.samples||[]).length,results:(d.results||[]).length,trips:MI.courier.length,reports:MI.reports.length,transit:typ}}
/* the lab's label, made once the lab is known (miInit ran before any record was read) */
function twLabLabel(){if(!MILAB||!GEOMAP||!MIBOX)return;
 if(!MILBL){MILBL=gmk('geoplace geolab','<span class="geon">'+esc(MILAB.name+', '+MILAB.town)+'</span>',MILAB.lon,MILAB.lat,'top-left',[8,9]);MILBL.setAttribute('data-pr',9);MILBL.style.setProperty('--pc',MICARDH);GEOINS='';dirty=true}
 else MILBL.style.display=''}
/* the lab card's counts at clock t: on the way (a trip under way), at the lab with no result recorded yet, taken and not yet sent;
   a swab's usual time from taken to its first recorded result (median, in hours) */
function twLabState(t){var o={way:0,ana:0,wait:0,ta:0,est:false},I=twLabIdx,tas=[];if(!twLab)return o;
 MI.courier.forEach(function(c){if(t>=c.depart&&t<c.arrive){o.way+=c.samples.length;if(c.est)o.est=true}});
 var arr={};MI.courier.forEach(function(c){c.samples.forEach(function(id){arr[id]=c.arrive})});
 (twLab.samples||[]).forEach(function(s){var r=I.res[s.sample_id],done=r!=null&&r<=t,dep=twM(s.t_sent),tk=twM(s.t_recorded);
  if(done){if(s.kind==='swab')tas.push(r-twM(s.t_taken));return}/* results of the read: recorded in the last TWLABDAYS calendar days */
  if(dep!=null&&dep<=t){if(arr[s.sample_id]!=null&&arr[s.sample_id]<=t)o.ana++}else if(tk!=null&&tk<=t)o.wait++});
 tas.sort(function(a,b){return a-b});if(tas.length)o.ta=Math.round(tas[Math.floor(tas.length/2)]/60);return o}
var TW_EPOCH=Date.UTC(2026,9,25);
function twISO(t){return new Date(TW_EPOCH+Math.floor(t)*60000).toISOString().slice(0,16)}
function twMinute(s){return s?(Date.parse(s+'Z')-TW_EPOCH)/60000:null}
function twTime(s){
 if(!s)return 'not recorded';
 var d=new Date(s+'Z');
 return d.getUTCDate()+' '+['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'][d.getUTCMonth()]+' '+s.slice(11,16)}
var TW_NOSRV='No records server on this address. Open http://localhost:8766/twin.html';
/* an answer that is not JSON (a plain file server) or no answer at all: no records server here */
async function twJSON(request){
 var response;try{response=await request}catch(e){var x=new Error(TW_NOSRV);x.noServer=true;throw x}
 if((response.headers.get('content-type')||'').indexOf('json')<0){var y=new Error(TW_NOSRV);y.noServer=true;throw y}
 var body=await response.json();
 if(!response.ok){var z=new Error(body.error||('HTTP '+response.status));z.status=response.status;throw z}
 return body.data}
async function twRead(name,at,args){
 var q=new URLSearchParams(Object.assign(TW.run?{run:TW.run,as_of:at}:{db:TW.db,as_of:at},args||{}));
 return twJSON(fetch('/api/'+name+'?'+q))}
/* a call an older server or run copy may not have yet: null instead of an error */
async function twReadOpt(name,at,args){
 try{return await twRead(name,at,args)}catch(e){if(e.noServer)throw e;if(e.status===404||e.status===400)return null;throw e}}
/* the plant, last 9 days only (window_days); an older server rejects the parameter: then the whole answer, remembered */
async function twPlantRead(at){
 if(!TW.noWindow){try{return await twRead('plant',at,{window_days:9})}catch(e){if(e.noServer||e.status!==400)throw e;TW.noWindow=true}}
 return twRead('plant',at)}
async function twAdvance(at){
 return twJSON(fetch('/api/advance',{method:'POST',headers:{'Content-Type':'application/json'},
  body:JSON.stringify({run:TW.run,as_of:at})})).then(function(d){if(d&&d.cursor)TW.cursor=d.cursor;return d})}/* TW.cursor: the run's clock as last answered */
function twStatus(message,bad){var e=$('twin-status');e.textContent=message;e.setAttribute('role',bad?'alert':'status');e.classList.toggle('bad',!!bad)}
function twSafeList(values){return values.map(function(x){return esc(x)}).join(', ')||'None recorded'}
function twCustomer(id){
 var c=(TW.customers||[]).find(function(c){return c.gln===id});
 return c&&c.name?c.name+' ('+(c.town||'town not recorded')+')':
  id+' (customer name is not in these records)'}
function twCustomerList(values){return values.map(function(id){return esc(twCustomer(id))}).join(', ')||'None recorded'}
function twCasesHTML(){
 if(!TW.run)return '<p>This reference file is read-only. No hold is placed here.</p>';
 var cases=TW.cases||[];
 if(!cases.length)return g1InboxHTML()+'<p>No case at this clock.</p>'+twActionsHTML();
 return g1InboxHTML()+cases.map(function(c){
  var holds=c.holds||[];
  return '<section class="twin-case"><h4>Case '+esc(c.case_id)+'</h4>'+
   '<p><span class="tw-mark rule">= Calculated by rule</span> Own stock is held at once. Each lot below shows whether a person has confirmed or released it.</p>'+
   (holds.length?'<p>'+holds.length+' lots have a hold record in the mock stock system.</p><details><summary>Held lots and recorded packs</summary>'+
    holds.map(function(h){return '<p>'+esc(h.lot_id)+' · '+esc(h.packs)+' packs · '+esc(h.status)+' · '+esc(h.confirmation)+' · '+esc(twTime(h.t_recorded))+'</p>'}).join('')+'</details>':
    '<p>No eligible cold-store stock is recorded at this clock.</p>')+
   '<p class="sub">Held and blocked stock stays here. Production runs until a person confirms a stop. No notice is sent.</p>'+twAgentsHTML(c.case_id)+(window.TWD?TWD.blockHTML(c):'')+'</section>'/* twin-decisions.js: Your decisions */
 }).join('')+twActionsHTML()}
function twAgentsHTML(caseId){
 var names={'lot-scoping':'Lot Scoping agent','quality-signal':'Quality Signal agent','root-cause':'Root-Cause agent'};
 var runs=(TW.agentRuns||[]).filter(function(r){return r.case_id===caseId&&r.agent!=='chat'&&!(window.TWD&&TWD.isDraftAgent(r.agent))}).reverse();/* the chat's questions and answers are in the drawer's Ask tab; the drafts in the notice tab */
 function n(v){return v==null?'not reported':esc(v)}
 function args(a){return Object.keys(a||{}).map(function(k){return k+'='+(typeof a[k]==='string'?a[k]:JSON.stringify(a[k]))}).join(', ')}
 var h='<div class="tw-agents"><h4>What the agents say</h4><p>Agents read the records and give an opinion. They do not change the lot list.</p>';
 h+=window.TWA?TWA.linesHTML(caseId,runs):'';/* twin-agents.js: Run live / Run again live, and the agent reading now */
 var dl=window.TWD?TWD.agentLinesHTML(caseId):'';h+=dl;/* twin-decisions.js: one line per draft agent */
 if(!runs.length)return h+(dl?'':'<p>No agent has looked at this case yet.</p>')+'</div>';
 return h+runs.map(function(r){
  var calls={};(r.tool_calls||[]).forEach(function(c){calls[c.seq]=c});
  var chk='';if(!(TW.ly&&TW.ly.on)&&window.TWA&&typeof TWA.checkHTML==='function'){try{chk=TWA.checkHTML(r,'reader')||''}catch(e){chk=''}}/* task 1A: what the Supervisor checked (twin-agents.js); the layout draws it at the top of the reader */
  var head='<p><span class="tw-mark agent">~ Proposed by an agent</span> <b>'+esc(names[r.agent]||r.agent)+'</b></p>'+
   '<p class="sub">Recorded at '+esc(twTime(r.recorded_at))+' · '+esc(r.model)+' · '+(r.tool_calls||[]).length+' record readings · tokens in '+n(r.input_tokens)+
   ', out '+n(r.output_tokens)+' · '+(r.cost==null?esc(r.cost_note):esc(r.cost)+' euros')+'</p>'+
   chk;
  if(r.status!=='completed')return '<div class="tw-agent-run">'+head+'<p>This run failed; nothing is proposed.</p></div>';
  return '<div class="tw-agent-run">'+head+(r.findings||[]).map(function(f){
   return '<div class="tw-agent-finding"><p><b>'+esc(f.title)+'</b></p>'+String(f.text||'').split('\n').map(function(t){return '<p>'+esc(t)+'</p>'}).join('')+
    (r.agent==='root-cause'&&!(f.lots||[]).length?'':'<p>Lots: '+twSafeList(f.lots||[])+'</p>')+
    (f.kind==='proposal'?'<p>Proposed change: '+esc(f.proposed_change)+' <b>A person must sign this before the rule runs again.</b></p>':'')+
    '<details><summary>Records it rests on</summary>'+(f.evidence||[]).map(function(e){var c=calls[e.seq];
     return '<p class="tw-agent-evidence">'+esc(c?c.tool+'('+args(c.args)+')':'tool call '+e.seq)+': '+esc(e.record)+'</p>'}).join('')+'</details></div>'}).join('')+'</div>'
 }).join('')+'</div>'}
/* Lane G1: the laboratory's e-mails of a run (GET inbox), the match the Quality Signal agent proposes, and a person's
   Confirm or Correct (POST actions, action confirm_match). An e-mail is not a lab result before a person confirmed it. */
var G1={inbox:[]};
(function(){var css=document.createElement('style');css.id='g1-css';css.textContent=
 '.g1-inbox{margin:8px 0 12px;padding:8px 0;border-top:1px solid #777;border-bottom:1px solid #777;overflow-wrap:anywhere}'+
 '.g1-mail{background:#fff;border:1px solid #C8C8C8;border-radius:6px;padding:8px;margin:8px 0}.g1-proposal{border-left:3px dotted #111;padding-left:8px;margin:8px 0}'+
 '.g1-alert{border:3px solid #B00020;background:#FFF1F1;color:#111;padding:8px;font-weight:600}.g1-text{white-space:pre-wrap;font:12px Consolas,monospace;background:#F6F6F6;padding:6px;margin:4px 0}'+
 '#g1-dialog label{display:block;margin:8px 0}#g1-dialog .g1-text{max-height:40vh;overflow:auto}#g1-dialog select,#g1-dialog input{max-width:100%}';document.head.appendChild(css)})();
function g1Read(at){return TW.run?twReadOpt('inbox',at):Promise.resolve(null)}/* null: no run, or a server without the inbox */
function g1Apply(r){G1.inbox=r.g1||[]}
function g1Verdict(v){return ({detected:'detected',not_detected:'not detected',presumptive:'presumptive positive, confirmation follows'})[v]||v}
function g1State(m){var p=m.proposal,d=m.decision;
 if(d)return (d.outcome==='corrected'?'Corrected by ':d.outcome==='confirmed'?'Confirmed by ':'Matched by ')+d.name+' ('+d.role+'), '+twTime(d.decided_at);
 if(!p)return m.state==='unreadable'?'The agent could not read this e-mail. Match it by hand.':'Waiting for a match';/* review 4D, F1: read twice with no proposal */
 return p.sample_id?'Match proposed by the Quality Signal agent, not yet confirmed by a person':'No match proposed by the Quality Signal agent'}
function g1InboxHTML(){
 if(!TW.run)return '';
 var mails=G1.inbox||[];
 var h='<section class="g1-inbox" id="g1-inbox"><h4>Laboratory e-mails</h4><p class="sub">An e-mail is not a lab result until a person has confirmed which sample it is about. Until then no case is opened and no stock is held.</p>';
 if(!(TW.ly&&TW.ly.on)&&window.TWA&&typeof TWA.mailHTML==='function')h+=TWA.mailHTML({where:'sheet'});/* task 4B: "Check the laboratory mail" (the layout draws it in its place "mail") */
 if(!mails.length)return h+'<p>No laboratory e-mail in this run at this clock.</p></section>';
 return h+mails.map(function(m){
  var p=m.proposal,d=m.decision,u=m.unconfirmed_positive,id=esc(m.message_id);
  var s='<div class="g1-mail" data-g1-mail="'+id+'" data-g1-state="'+esc(m.state)+'"><p><b>'+id+'</b> · received '+esc(twTime(m.received_at))+' · <span class="g1-state">'+esc(g1State(m))+'</span></p>';
  if(u&&u.text)s+='<p class="g1-alert" role="alert" data-g1-raised="'+esc(u.raised_by||'')+'">'+esc(u.text)+'<br><span class="g1-raised">Raised by '+
   esc(({'agent':'the agent’s reading','e-mail text':'the e-mail’s own words','agent and e-mail text':'the agent’s reading and the e-mail’s own words'})[u.raised_by]||u.raised_by||'the server')+
   '. E-mail received at '+esc(twTime(u.received_at))+(u.proposed_at?'; the agent proposed at '+esc(twTime(u.proposed_at))+': '+esc(g1Verdict(u.verdict))+(u.sample_id?', sample '+esc(u.sample_id):', no waiting sample fits'):'; no agent has proposed a match')+'.</span></p>';/* the server's sentence and who raised it (review 4D, F3: also with no proposal) */
  else if(u)s+='<p class="g1-alert" role="alert">Positive result, not yet confirmed by a person. Read by an agent at '+esc(twTime(u.proposed_at))+' in the e-mail received at '+esc(twTime(u.received_at))+': '+
   esc(g1Verdict(u.verdict))+(u.sample_id?', sample '+esc(u.sample_id):', no waiting sample fits')+'. No case is opened and no stock is held until a person confirms.</p>';
  s+='<details><summary>The e-mail as received</summary><pre class="g1-text">'+esc(m.email)+'</pre></details>';
  if(p)s+='<div class="g1-proposal"><p><span class="tw-mark agent">~ Proposed by an agent</span> <b>Quality Signal agent</b> · '+esc(twTime(p.proposed_at))+'</p>'+
   (p.sample_id?'<p>Sample <b>'+esc(p.sample_id)+'</b>: <b>'+esc(g1Verdict(p.verdict))+'</b> · confidence '+esc(p.confidence)+'</p>':
    '<p><b>No match:</b> no waiting sample fits. The e-mail reports: <b>'+esc(g1Verdict(p.verdict))+'</b>.</p>')+
   '<p>'+esc(p.reason)+'</p>'+(p.sample_quote?'<p class="sub">Words of the e-mail for the sample: "'+esc(p.sample_quote)+'"</p>':'')+
   '<p class="sub">Words of the e-mail for the result: "'+esc(p.verdict_quote)+'"</p>'+
   ((p.conflicts||[]).length?'<p><b>Conflicts with the records:</b> '+p.conflicts.map(esc).join(' ')+'</p>':'')+
   ((p.candidates||[]).length?'<p class="sub">Nearest waiting samples: '+p.candidates.map(function(c){return esc(c.sample_id)+' ('+esc(c.why_not)+')'}).join('; ')+'</p>':'')+'</div>';
  if(d&&TW.ly&&TW.ly.on)s+=lyDecisionLine({action:'confirm_match',target:m.message_id,outcome:d.outcome,sample_id:d.sample_id,verdict:d.verdict,name:d.name,role:d.role,decided_at:d.decided_at,
   source_table:'lims_results',source_record_id:d.source_record_id,channel:d.channel,signed_in_as:d.signed_in_as});/* layout=b only (wave L, task L5a): the one decision line */
  else if(d)s+='<p class="tw-decision"><span class="tw-mark person">! Decided by a person</span> '+(d.outcome==='corrected'?'Corrected to':'Confirmed:')+' sample <b>'+esc(d.sample_id)+'</b>, <b>'+esc(g1Verdict(d.verdict))+
   '</b><br>'+esc(d.name)+' · '+esc(d.role)+' · '+esc(twTime(d.decided_at))+'<br>Lab result / '+esc(d.source_record_id)+'</p>';
  else if(g1Positive(p)){var off=!window.TWA||TWA.running()||!!TWA.state.posting;/* task 4B: a positive match proposed: confirm and start, or confirm only */
   s+='<p><button class="btn" data-g1-confirm-start="'+id+'"'+(off?' disabled title="An agent is running; confirm the match only, or wait until it has ended."':'')+'>Confirm the match and start the investigation</button> '+
    '<button class="btn" data-g1-confirm="'+id+'">Confirm the match only</button> <button class="btn" data-g1-correct="'+id+'">Correct</button></p>'+
    '<p class="sub g1-start-note">Confirming registers the result, opens the case and holds our own stock at once.</p>'}
  else s+='<p>'+(p&&p.sample_id?'<button class="btn" data-g1-confirm="'+id+'">Confirm</button> ':'')+'<button class="btn" data-g1-correct="'+id+'">'+(p?'Correct':'Match by hand')+'</button></p>';
  if(G1.note&&G1.note.id===m.message_id)s+='<p class="g1-start-msg'+(G1.note.ok?'':' twa-msg')+'" role="'+(G1.note.ok?'status':'alert')+'" id="g1-start-msg">'+esc(G1.note.text)+'</p>';/* what the two-in-one confirmation did */
  return s+'</div>'}).join('')+'</section>'}
/* a positive match proposed by the agent (detected, or presumptive positive): the case opens when a person confirms it */
function g1Positive(p){return !!(p&&p.sample_id&&(p.verdict==='detected'||p.verdict==='presumptive'))}
/* review 5F (#122): the roles a decision of the Supervisor's path takes, from its step's approval in the procedure read (twin-agents.js keeps it,
   TWA.proc), which repeats AP-01 §3; without that read, AP-01's QA manager. kinds: confirm_match, propose_start, sign_scope; several: the roles all allow */
var TWROLES={qa_manager:'QA manager',on_call_duty_manager:'on-call duty manager',managing_director:'managing director',logistics_lead:'logistics lead',
 production_manager:'production manager',laboratory_technician:'laboratory technician'};
function twRoleWords(kinds){var P=window.TWA&&TWA.proc,steps=P&&Array.isArray(P.steps)?P.steps:[],out=null;
 [].concat(kinds).forEach(function(k){var s=steps.find(function(x){return x&&x.kind===k}),r=s&&s.approval&&Array.isArray(s.approval.roles)?s.approval.roles:['qa_manager'];
  out=out===null?r.slice():out.filter(function(x){return r.indexOf(x)>=0})});
 return (out&&out.length?out:['qa_manager']).map(function(x){return TWROLES[x]||x})}
/* the role field of a dialog: a list of the roles allowed (roles) or the free text of the other decisions (null); same id, so its value is read as before */
function twRoleField(id,roles){var old=$(id);if(!old)return;var want=roles?'SELECT':'INPUT',el=old;
 if(old.tagName!==want){el=document.createElement(roles?'select':'input');el.id=id;el.required=true;if(old.className)el.className=old.className;if(!roles)el.maxLength=100;old.replaceWith(el)}
 if(roles){el.innerHTML=roles.map(function(w){return '<option value="'+esc(w)+'">'+esc(w)+'</option>'}).join('');el.value=roles[0]}else el.value=''}
function g1Dialog(){var d=$('g1-dialog');if(d)return d;
 d=document.createElement('dialog');d.id='g1-dialog';
 d.innerHTML='<form id="g1-form"><h3 id="g1-title"></h3><p class="sub">The e-mail as received. Read it before you confirm.</p><pre class="g1-text" id="g1-mail"></pre><p id="g1-what"></p><label>Sample <select id="g1-sample"></select></label>'+
  '<label>Result <select id="g1-verdict"><option value="detected">Detected</option><option value="not_detected">Not detected</option><option value="presumptive">Presumptive positive, confirmation follows</option></select></label>'+
  '<p>This writes one lab result in the mock lab system at the story clock. The rule then runs as for any result.</p>'+
  '<label>Your name <input id="g1-person" required maxlength="120"></label><label>Your role <input id="g1-role" required maxlength="100"></label>'+
  '<p id="g1-progress" role="status"></p><p id="g1-error" role="alert"></p><button class="btn" id="g1-submit" type="submit">Confirm</button> <button class="btn" id="g1-cancel" type="button">Cancel</button></form>';
 document.body.appendChild(d);$('g1-form').onsubmit=g1Submit;$('g1-cancel').onclick=function(){d.close()};return d}
async function g1Ask(id,correct,start){
 if(TW.busy||TW.deciding)return;
 var m=(G1.inbox||[]).find(function(x){return x.message_id===id});if(!m)return;
 setPlay(false);
 var d=g1Dialog(),p=m.proposal,samples=[];
 try{samples=await twRead('samples',TW.as_of)}catch(e){samples=[]}
 var sel=$('g1-sample');
 sel.innerHTML=samples.map(function(s){return '<option value="'+esc(s.sample_id)+'">'+esc([s.sample_id,s.sample_type,s.equipment,s.site,s.lot_id,twTime(s.t_taken)].filter(Boolean).join(' | '))+'</option>'}).join('');
 if(p&&p.sample_id){if(!samples.some(function(s){return s.sample_id===p.sample_id}))sel.insertAdjacentHTML('afterbegin','<option value="'+esc(p.sample_id)+'">'+esc(p.sample_id)+' (no longer waiting)</option>');sel.value=p.sample_id}
 if(p)$('g1-verdict').value=p.verdict;
 sel.disabled=$('g1-verdict').disabled=!correct;
 start=!!(start&&!correct&&g1Positive(p));/* task 4B: confirm, then start the investigation */
 d.dataset.mail=id;d.dataset.start=start?'1':'';$('g1-mail').textContent=m.email||'';/* the e-mail itself, unfolded, above the agent's reading */
 $('g1-title').textContent=(correct?(p?'Correct the match of e-mail ':'Match e-mail '):'Confirm the match of e-mail ')+id+(start?' and start the investigation':'');
 $('g1-what').textContent=correct?(p?'Choose the sample and the result this e-mail is really about. The agent\'s proposal stays visible beside your correction.':'Choose the waiting sample and the result this e-mail is about.'):
  'You confirm what the agent proposed: sample '+p.sample_id+', '+g1Verdict(p.verdict)+'.'+(start?' Then the start of the investigation is recorded in your name, and the investigation starts.':'');
 $('g1-submit').textContent=correct&&p?'Record the correction':start?'Confirm the match and start the investigation':'Confirm';
 $('g1-person').value='';twRoleField('g1-role',twRoleWords(start?['confirm_match','propose_start']:'confirm_match'));$('g1-error').textContent='';$('g1-progress').textContent='';d.showModal()}
async function g1Submit(e){
 e.preventDefault();var d=$('g1-dialog');
 if(TW.busy||TW.deciding)return;
 var start=d.dataset.start==='1'&&window.TWA&&typeof TWA.confirmStart==='function';
 /* task 4B: the investigation cannot start while another agent runs; refuse before anything is recorded */
 if(start&&(TWA.running()||TWA.state.posting)){$('g1-error').textContent='An agent is running, so nothing was recorded. Use "Confirm the match only", or wait until it has ended.';return}
 TW.deciding=true;$('g1-submit').disabled=true;G1.note=null;
 var args={run:TW.run,as_of:TW.as_of,action:'confirm_match',target:d.dataset.mail,sample:$('g1-sample').value,verdict:$('g1-verdict').value,
  name:$('g1-person').value,role:$('g1-role').value},confirmed=false;
 try{if(start)$('g1-progress').textContent='Recording the confirmation…';
  var digest=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(JSON.stringify(args)));
  args.request_id='person-'+Array.from(new Uint8Array(digest)).map(function(x){return x.toString(16).padStart(2,'0')}).join('').slice(0,40);
  var response=await fetch('/api/actions',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(args)});
  var body=await response.json();if(!response.ok)throw new Error(body.error||('HTTP '+response.status));
  confirmed=true;
  /* the two calls more of "Confirm the match and start the investigation" (twin-agents.js): each only if the one before succeeded */
  if(start){$('g1-progress').textContent='Recording the start of the investigation, then starting it…';
   var out=await TWA.confirmStart({answer:body,sample:args.sample,name:args.name,role:args.role});
   G1.note={id:args.target,ok:out.ok,text:out.text}}
  d.close();twWanted=T;await twPump()
 }catch(err){if(confirmed){/* recorded, then something threw: say so, keep the record, read again */
   G1.note={id:args.target,ok:false,text:'The match is confirmed. The investigation was not started: '+err.message};d.close();twWanted=T;await twPump()}
  else $('g1-error').textContent=(start?'Nothing was recorded and the investigation was not started: ':'')+err.message}
 finally{TW.deciding=false;$('g1-submit').disabled=false;$('g1-progress').textContent=''}}
document.addEventListener('click',function(e){var s=e.target.closest('[data-g1-confirm-start]');
 if(s){if(!s.disabled)g1Ask(s.getAttribute('data-g1-confirm-start'),false,true);return}
 var b=e.target.closest('[data-g1-confirm],[data-g1-correct]');
 if(b)g1Ask(b.getAttribute('data-g1-confirm')||b.getAttribute('data-g1-correct'),!b.hasAttribute('data-g1-confirm'))});
function twActionsHTML(){/* the start of the investigation (RP-01 4.3, a proposal of the rule): its target is the case; its decision line names who confirmed it */
 var proposals=(TW.proposals||[]).slice().sort(function(a,b){
  var order={'start-investigation':-1,stop:0,'confirm-hold':1,swab:2,block:3},oa=a.action in order?order[a.action]:9,ob=b.action in order?order[b.action]:9;return oa-ob||a.target.localeCompare(b.target)}),decisions=TW.decisions||[];
 var decided='<h4>Recorded decisions</h4>'+(decisions.map(function(d){if(d.action==='start-investigation')return '<p class="tw-decision"><span class="tw-mark person">! Decided by a person</span> '+esc('Start of the investigation confirmed by '+d.name+' ('+d.role+'), '+twTime(d.decided_at))+'<br>Case '+esc(d.target)+'</p>';
 return '<p class="tw-decision"><span class="tw-mark person">! Decided by a person</span> '+
 esc(twActionLabel(d.action))+' '+esc(d.target)+'<br>'+esc(d.name)+' · '+esc(d.role)+' · '+esc(twTime(d.decided_at))+
 '<br>'+esc(({mes_production_holds:'Production record',erp_stock_status:'Stock record',lims_samples:'Lab sample'})[d.source_table]||'System record')+
 ' / '+esc(d.source_record_id)+'</p>'}).join('')||'<p>No person has decided yet.</p>');
 return decided+'<h4>Proposed actions</h4><p>Nothing below writes to a system until a person confirms.</p>'+
 (proposals.map(function(p){return '<div class="tw-proposal"><span class="tw-mark proposal">? Proposed by rule</span> '+
  esc(twActionWhat(p.action,p.target))+'<p>'+esc(p.reason)+' '+esc(twTime(p.proposed_at))+'</p>'+
  '<button class="btn" data-tw-confirm="'+esc(p.proposal_id)+'">Confirm</button></div>'}).join('')||'<p>No proposed actions waiting.</p>')+
 '<details><summary>Other decisions</summary><p><label>Action <select id="tw-action">'+
 [['confirm-hold','Confirm own-stock hold'],['lift-hold','Lift own-stock hold'],['block','Block lot'],['stop','Stop line or hall'],['release','Release lot'],['swab','Take new swab']].map(function(a){return '<option value="'+a[0]+'">'+a[1]+'</option>'}).join('')+
 '</select></label></p><p><label>Lot, line, hall or machine <input id="tw-target" placeholder="LN-3, HALL-A, SL-3 or lot"></label></p>'+
 '<button class="btn" id="tw-manual">Confirm a decision</button></details>'}
function twActionLabel(a){return ({sign_scope:'Signed the scope of','confirm-hold':'Confirm own-stock hold','lift-hold':'Lift own-stock hold',block:'Block lot',stop:'Stop production at',release:'Release lot',swab:'Take new swab on','start-investigation':'Start the investigation',approve_action:'Approved an action of'})[a]||
 (function(w){return w.charAt(0).toUpperCase()+w.slice(1)})(String(a||'').replace(/[-_]+/g,' '))}/* an action the page does not know reads as words, never as a code */
/* what a proposal or the confirm box names: the action and its target (the case for the start of the investigation) */
function twActionWhat(a,target){return a==='start-investigation'?'Start the investigation · case '+target:twActionLabel(a)+' '+target}
function twAskDecision(action,target,proposal){
 if(TW.busy||TW.deciding)return;
 setPlay(false);
 var dialog=$('tw-decision-dialog');dialog.dataset.action=action;dialog.dataset.target=target;
 dialog.dataset.proposal=proposal||'';
 $('tw-decision-title').textContent=twActionWhat(action,target);
 $('tw-person').value='';twRoleField('tw-role',action==='start-investigation'?twRoleWords('propose_start'):null);$('tw-decision-error').textContent='';dialog.showModal()}
async function twConfirmDecision(e){
 e.preventDefault();var dialog=$('tw-decision-dialog');
 if(TW.busy||TW.deciding)return;
 TW.deciding=true;$('tw-submit').disabled=true;
 var args={run:TW.run,as_of:TW.as_of,action:dialog.dataset.action,
  target:dialog.dataset.target,name:$('tw-person').value,role:$('tw-role').value};
 if(dialog.dataset.proposal)args.proposal_id=dialog.dataset.proposal;
 try{var digest=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(JSON.stringify(args)));
  args.request_id='person-'+Array.from(new Uint8Array(digest)).map(function(x){return x.toString(16).padStart(2,'0')}).join('').slice(0,40);
  var response=await fetch('/api/actions',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(args)});
  var body=await response.json();if(!response.ok)throw new Error(body.error||('HTTP '+response.status));
  dialog.close();twWanted=T;await twPump()
 }catch(err){$('tw-decision-error').textContent=err.message+' Refresh records before retrying if the connection failed.'}
 finally{TW.deciding=false;$('tw-submit').disabled=false}}
buildMarks=function(){
 var tl=$('simtl');[].slice.call(tl.querySelectorAll('.mk')).forEach(function(e){e.remove()});
 if(ALARM<1e9){var e=document.createElement('div');e.className='mk red l';e.textContent='Alarm recorded '+hm(ALARM);e.setAttribute('data-full',e.textContent);e.setAttribute('data-t',ALARM);tl.appendChild(e)}};
function twApplyPlant(plant,scope,alarm,target){
 twPlant=plant;twPlant.deliveryRows=plant.deliveries;
 var moves=[],indices={},delivered={},links=plant.links||[];
 SIM.lots=plant.lots.map(function(r,i){
  var a=r.run_start.slice().sort(function(x,y){return x.t_event.localeCompare(y.t_event)})[0];
  var b=r.run_end.slice().sort(function(x,y){return y.t_event.localeCompare(x.t_event)})[0];
  var start=twMinute(a?a.t_event:r.lot.t_event),end=b?twMinute(b.t_event):Infinity;
  var line=Number((a&&a.location_id||'').replace('LN-',''));
  var id=r.lot_id,unknown=r.progress.qty==null,qty=unknown?0:r.progress.qty;
  var day=dayOf(start),stopsBy={};
  r.stops.forEach(function(s){var z=stopsBy[s.ref_id]||(stopsBy[s.ref_id]={});z[s.status]=twMinute(s.t_event)});
  indices[id]=i;
  if(b)moves.push([end,end,'packed',i,null,'production',qty,id]);
  return {id:id,line:line,hall:hallOf(line),shift:minOfDay(start)>=870?'B':'A',day:day,
   window:day>=-7&&day<=2,start:start,end:end,packs:qty,rate:0,
   progressUnknown:unknown,progressBasis:r.progress.basis,product:line===5?'grated':'sliced',
   slicer:line===5?null:line,makeLots:[],offcutSources:[],
   segments:b?[[end,end,qty]]:[],
   stops:Object.keys(stopsBy).map(function(k){var s=stopsBy[k];return [s.started,s.ended==null?Infinity:s.ended]})}
 });
 links.forEach(function(l){var i=indices[l.to_id];if(i==null)return;
  if(l.from_type==='make_lot')SIM.lots[i].makeLots.push(l.from_id);
  if(l.from_type==='pack_lot')SIM.lots[i].offcutSources.push(l.from_id)});
 plant.events.forEach(function(e){if(e.event_type==='delivered'&&e.subject_type==='delivery')delivered[e.subject_id]=e});
 plant.stock.forEach(function(e){var i=indices[e.subject_id];if(i==null)return;var t=twMinute(e.t_event);
  s1Stock(moves,e,i,t)});
 var channels={retailer:'dc',wholesaler:'wh',manufacturer:'cg',export:'importer'};
 plant.deliveries.forEach(function(d){
  var i=indices[d.lot_id];if(i==null)return;
  var dest=channels[d.channel];if(!dest)return;
  var road='road_'+d.channel,t=twMinute(d.t_depart);
  moves.push([t,t,'loaded',i,'cold',road,d.packs,d.truck_id]);
  var e=delivered[d.delivery_id];if(e){var arrive=twMinute(e.t_event);moves.push([arrive,arrive,'delivered',i,road,dest,d.packs,d.truck_id])}
 });
 moves.sort(evCmp);SIM.events=moves;SIM.makeLots=[];
 /* the vehicles of the moves read (none without /api/moves); the tanker bays light the intake as in the simulator */
 SIM.trucks=twTrucks(indices);SIM.tankers=twTankers();TKBAY={};SIM.tankers.forEach(function(k,i){TKBAY[i]=k.bay||1});GTRC={};
 /* each customer's own packs delivered in the last 24 h, by GLN, for its map card */
 var cp={};plant.deliveries.forEach(function(d){var e=delivered[d.delivery_id];if(!e)return;var t=twMinute(e.t_event);if(t>target||t<=target-1440)return;
  var id=twPlaceOf(d.customer_gln,d.channel);if(id)cp[id]=(cp[id]||0)+(d.packs||0)});TW.custPacks=cp;twCustLines();
 SIM.places=[{id:'dc',zone:'customer'},{id:'wh',zone:'customer'},{id:'cg',zone:'customer'},{id:'importer',zone:'customer'}];
 var sc={id:alarm?TW.db:'none',timeline:'A',alarmT:alarm?twMinute(alarm.t_recorded):1e9,
  signT:scope?target:1e9,alarm72T:1e9,stoppedHall:null,
  scopes:scope?[{signT:target,groups:scope.groups,counts:scope.counts}]:[],markers:[],held:{},counts:null,
  title:'Calculated from visible records',door:'our routine check',
  trigger:alarm?{type:alarm.kind==='product_result'?'product':'swab',by:'our routine check',
   lot:alarm.lot_id,slicer:alarm.equipment?Number(alarm.equipment.replace('SL-','')):null}:null};
 if(alarm)sc.markers=[{t:sc.alarmT,text:TW.ly&&TW.ly.on?TW.ly.foundWords(alarm).label:alarm.kind==='product_result'?'Positive product test for '+alarm.lot_id:'Positive swab on '+alarm.equipment}];/* layout=b: L6b */
 SIM.scenarios=[sc];SIM.scenarioEvents.none={dropLots:[],events:[]};
 ALM=sc.id;useTimeline(sc);rebuildIdx();WINLOTS=[];LOTS.forEach(function(l,i){if(l.window)WINLOTS.push(i)});
 ZONE={dc:'customer',wh:'customer',cg:'customer',importer:'customer'};
 GCELL=makeLotGrid($('simgrid'));AGRID=makeLotGrid($('simagrid'));
 ST=null;CELLST=[];CELLAMB=[];CELLRED=[];CHD={};RECKEY='';ASTATIC='';GAKEY='';FARMLOT=-1;BASE={};
 buildMarks();layTl();useAlarmGeo();
 TW.lots=LOTS;TW.omissions=plant.gaps;
}
packsSoFar=function(l,t){return t>=l.end?l.packs:0};
lineLot=function(line,t){
 var found=-1;LOTS.forEach(function(l,i){if(l.line===line&&l.start<=t&&(found<0||l.start>LOTS[found].start))found=i});
 return found};
milkToday=function(t){
 if(!twPlant)return 0;var date=twISO(t).slice(0,10),sum=0;
 twPlant.tankers.runs.forEach(function(r){if(r.t_recorded.slice(0,10)===date)sum+=r.qty||0});
 return sum};
/* tankersAt: the simulator's own, on SIM.tankers from the moves read */
todayTotals=function(t){
 if(!twPlant)return {tank:0,tankAll:0,tout:0};
 var date=twISO(t).slice(0,10),tank=twPlant.tankers.runs.filter(function(r){return r.t_recorded.slice(0,10)===date}).length;
 var out=twPlant.shipments.filter(function(e){return e.event_type==='departed'&&e.t_event.slice(0,10)===date}).length;
 return {tank:tank,tankAll:tank,tout:out}};
makeLotsAt=function(t){
 var out={n:0,kg:0,vat:{}};if(!twPlant)return out;var date=twISO(t).slice(0,10);
 twPlant.make_lots.forEach(function(r){if(r.run_end.some(function(e){return e.t_event.slice(0,10)===date})){out.n++;out.kg+=r.progress.qty||0}});
 return out};
palletsOf=function(){return {n:0,h:0}};
palletsRoad=function(){return {pal:0,n:0,exp:0}};
setCells=function(){return []};
/* #178: "clear" with the lots made on the alarm machine before the window named as under review */
function twGroupWord(sc,g){var n=g==='clear'&&sc&&sc.under_review?sc.under_review.length:0;return n?g+' ('+n+' under review)':g}
/* #188: a finding away from product: what a person is asked to do, and its state from the records */
function twFollowWords(a){var f=a&&a.follow_up;if(!f)return '';
 return f.state==='open'?'re-clean and re-swab proposed, a person decides':f.state+(f.reswab&&f.reswab.sample_id?' ('+f.reswab.sample_id+')':'')}
function twNoAlarmWords(){var fs=(TW.alarms||[]).filter(function(a){return a.classification==='finding'}),
  open=fs.filter(function(a){return a.follow_up&&a.follow_up.state!=='re-swabbed: not detected'}).length;
 return 'No alarm. '+fs.length+' findings'+(open?' ('+open+' still to re-clean and re-swab, a person decides)':'')+'. No case opened.'}
function twScopeHTML(){
 var sc=TW.scope;
 if(!sc)return '<p>No alarm at this clock. No case or own-stock hold is needed.</p>'+(TW.run?g1InboxHTML()+twActionsHTML():'');
 var h='<p><span class="tw-mark rule">= Calculated by rule</span> Not a signed recall decision.</p><p id="twin-counts">'+
 ['affected','uncertain','suspect','clear'].map(function(g){return '<b>'+sc.counts[g]+'</b> '+twGroupWord(sc,g)}).join(' · ')+'</p>';
 h+=twCasesHTML();
 ['affected','uncertain','suspect'].forEach(function(g){h+='<h4>'+GWORD[g]+'</h4><p>'+
 (sc[g].map(function(id){return '<button class="btn twin-lot g-'+g+'" data-twin-lot="'+esc(id)+'">'+esc(id)+'</button>'}).join(' ')||'None')+'</p>'});
 var rv=sc.under_review||[];
 if(rv.length)h+='<p id="twin-review"><b>Clear by the records, under review by the QA manager:</b> '+rv.length+' lot'+(rv.length===1?'':'s')+
  ' made on the alarm machine before its last verified deep clean. Not tied by the records, not cleared by evidence: '+esc(rv.join(', '))+'.</p>';
 var tg=sc.trigger||{};
 if(tg.notes&&tg.notes.length)h+='<p id="twin-zone-note"><b>Note on the alarm:</b> '+esc(tg.notes.join(' '))+'</p>';
 (sc.narrowing_available||[]).forEach(function(n){var moved=Object.keys(n.lots_regrouped||{});
  h+='<p class="twin-narrowing"><b>A narrower list is possible, not applied:</b> the clean '+esc(n.clean_id)+' of '+esc(n.machine)+
  ' was verified after the alarm. A person decides. If accepted, '+(n.lots_cleared.length?esc(n.lots_cleared.join(', '))+' would be cleared':'no lot would be cleared')+
  (moved.length?'; '+esc(moved.join(', '))+' would move to another group':'')+'.</p>'});
 if((sc.clearance_available||[]).length)h+='<p id="twin-clearance"><b>Follow-up swabs all back negative, not applied:</b> '+
  esc(sc.clearance_available.map(function(c){return c.lot_id}).join(', '))+' could be cleared by a person. They stay suspect until then.</p>';
 var tr=TW.affectedTrace||{farms:[],customers:[]};
 var na=(sc.affected||[]).length;
 h+='<h4>Trace of affected lots</h4><p id="twin-farms">For the record: '+tr.farms.length+' farm'+(tr.farms.length===1?'':'s')+' supplied the milk of the '+na+' affected lot'+(na===1?'':'s')+': '+twSafeList(tr.farms)+
 '. The milk is not suspected: the finding was made after pasteurisation.</p>'+
 '<p id="twin-customers">'+tr.customers.length+' customers: '+twCustomerList(tr.customers)+'</p>';
 return h}
function twColdHTML(id){
 var cs=twCold[id];if(!cs)return '';
 if(cs.gap&&!cs.pallets_in_cold_store.length&&!cs.pallets_loaded.length)return '<p id="twin-cold"><b>Our cold store:</b> '+esc(cs.gap)+'</p>';
 var inn=cs.pallets_in_cold_store,st=cs.stock_by_type,h='<div id="twin-cold"><p><b>Our cold store:</b> '+
  (inn.length?inn.length+' pallets, '+esc(cs.packs_in_cold_store)+' packs. Stock type: '+
   ['unrestricted','quality hold','blocked'].filter(function(k){return st[k]}).map(function(k){return esc(st[k])+' packs '+k}).join(', '):
   'no pallet of this lot is in the cold store')+
  '. '+cs.pallets_loaded.length+' pallets already loaded on trucks.</p>';
 if(inn.length)h+='<details open><summary>Pallets still in the cold store</summary><table class="tw-pallets"><tr><th>Pallet</th><th>SSCC</th><th>Bin</th><th>Packs</th></tr>'+
  inn.map(function(p){return '<tr><td>'+esc(p.pallet_id)+'</td><td>'+esc(p.sscc)+'</td><td>'+esc(p.bin)+'</td><td>'+esc(p.packs)+'</td></tr>'}).join('')+'</table></details>';
 return h+'</div>'}
function twSelectedHTML(id){
 var g=TW.scope&&TW.scope.groups[id],tr=twTrace[id],stored=twLotStatus[id];
 return '<h3>Lot '+esc(id)+'</h3>'+(g?'<p>'+chip(g.g)+' '+esc(g.why)+'</p>':'')+
 (tr?'<p>Recorded farms ('+tr.farms.length+'): '+twSafeList(tr.farms)+'</p>'+
 ((tr.silo_lots||[]).length?'<p class="sub">Milk from raw-milk silo lots '+twSafeList(tr.silo_lots)+': every farm whose milk was in those silos since they were last emptied and cleaned.</p>':'')+
 '<p>Recorded customers: '+twCustomerList(tr.customers)+'</p>'+
 '<p>'+tr.pallets.length+' pallets recorded for this lot, from put-away.</p>'+twColdHTML(id)+
 '<details><summary>Pallet IDs</summary><p>'+twSafeList(tr.pallets)+'</p></details>':'<p>Reading the lot trace...</p>')+
 (stored?'<p><b>Stored batch status:</b> '+esc(stored.batch_status||'unknown')+'. This is separate from the rule verdict.</p>'+
 '<p><b>Recorded own stock:</b> '+(stored.stock?esc(stored.stock.packs_at_dairy)+' packs; '+esc(stored.stock.blocked)+' blocked, '+esc(stored.stock.restricted)+' restricted':'unknown')+'</p>':'')}
async function twFollow(id){
 var at=TW.as_of,serial=twSerial;
 try{var rows=await Promise.all([twRead('trace',at,{lots:id}),twRead('lot-status',at,{lot:id}),twRead('cold-store',at,{lot:id})]),tr=rows[0];
  if(at!==TW.as_of||serial!==twSerial)return;
  twTrace[id]=tr;twLotStatus[id]=rows[1];twCold[id]=rows[2];TW.selected=id;GLK='';
  var li=LIDX[id];if(li!=null){FOL=li;FOLLAST=li;FARMLOT=-1;FTRACE=li;
   FOLFARMS={};tr.farms.forEach(function(f){FOLFARMS[f]=1});FOLROUTES={};
   ROUNDS.forEach(function(r){if(r.farms.some(function(f){return FOLFARMS[f]}))FOLROUTES[r.id]=1})}
  openTab('lot');dirty=true;textDue=true;render()
 }catch(e){twStatus('Trace failed: '+e.message,true)}}
var twOldText=text;
text=function(t,s){
 twOldText(t,s);
 for(var n=1;n<=5;n++){
  var line=s.L[n-1],lot=line.li>=0?LOTS[line.li]:null;
  if(lot&&lot.progressUnknown){setK('lp'+n,'unknown');setK('lr'+n,'unknown');$('simlbi'+n).parentNode.style.display='none'}
  else setK('lr'+n,'not recorded');
  if(lot)setK('su'+n,'Genealogy is read when you follow the lot.')}
 for(var j=1;j<=5;j++){var ln=s.L[j-1];if(ln.li>=0&&LOTS[ln.li].progressUnknown)$('simb'+j).setAttribute('data-packs','unknown')}
 ['rip','mlAll','geoabroad'].forEach(function(k){setK(k,'not recorded')});
 for(var vat=1;vat<=NVAT;vat++)setK('vt'+vat,'run state not drawn');
 var today=dayOf(t),open=LOTS.some(function(l){return l.day===today&&l.progressUnknown});
 if(open)setK('packed','unknown while packing');
 ['A','B'].forEach(function(h){if(LOTS.some(function(l){return l.day===today&&l.hall===h&&l.progressUnknown}))setK('hp'+h,'unknown')});
 ['shops','homes','outlets','cgu','impsold'].forEach(function(k){setK(k,'estimate not shown')});
 if(TW.ready){
  $('simahd').innerHTML='<div class="simatitle">'+(TW.scope?'Alarm in the records':'Normal life: no alarm')+'</div>';
  $('simalog').innerHTML=TW.alarms.map(function(a){return '<p>'+esc(twTime(a.t_recorded))+' · '+esc(a.classification)+
   ' · '+esc(a.sample_id)+' · '+esc(a.equipment||a.lot_id||'')+(a.follow_up?' · '+esc(twFollowWords(a)):'')+(TW.ly&&TW.ly.on&&a.classification==='alarm'?' · '+esc(TW.ly.foundWords(a).mark):'')+'</p>'}).join('')||'<p>No positive results visible.</p>';/* layout=b (L6b): the alarm's line says the result by its stage */
  $('simacnt').textContent='';var scopeHTML=twScopeHTML();
  if(scopeHTML!==TW.lastScopeHTML){$('simasel').innerHTML=scopeHTML;TW.lastScopeHTML=scopeHTML;if(window.TWD)TWD.mounted()}/* what a person typed in Your decisions is put back */
  $('simacall').innerHTML=TW.allTrace?'<p>Affected or uncertain lots lead to these customers: '+twCustomerList(TW.allTrace.customers)+'</p>':'';
  $('simasecClock').style.display='none';$('simasecBlank').style.display='none';
  $('simasecCall').style.display=TW.scope?'':'none';
  Object.keys(AGRID).forEach(function(k){var id=LOTS[+k].id,g=TW.scope&&TW.scope.groups[id];
   AGRID[k].className='simgc g-'+(g?g.g:'n');AGRID[k].setAttribute('aria-label',id+': '+(g?g.g:'no alarm verdict'))});
  if(TW.scope)$('twin-summary').innerHTML='<b>Calculated scope:</b> '+['affected','uncertain','suspect','clear'].map(function(g){return TW.scope.counts[g]+' '+twGroupWord(TW.scope,g)}).join(' · ');
  else $('twin-summary').textContent=twNoAlarmWords();
 }
};
caption=function(){return 'Synthetic records twin. '+(TW.ready?'As of '+twTime(TW.as_of)+'. ':'')+'No GPS or live plant connection.'};
valUpdate=function(){$('simval').classList.remove('on')};
alarmUpdate=function(){};
drawerUpdate=function(){
 gridUpdate(T,derive(T));
 if(FOL<0)return;
 var id=LOTS[FOL].id;
 $('simrec').innerHTML=twSelectedHTML(id);
 $('simfarm').textContent='Use the recorded farm list above. A missing offcut link is not replaced with guessed farms.';
 $('simtrace').innerHTML='';
 $('simbc').innerHTML='';$('simlc').innerHTML='<p>See recorded stock and deliveries below.</p>';
 $('simbd').innerHTML='';$('simld').innerHTML='<p>No beyond-door observation is held. Selling estimates are not shown.</p>';
 $('simdel').innerHTML=(twPlant&&twPlant.deliveryRows||[]).filter(function(d){return d.lot_id===id}).map(function(d){
  return '<p>'+esc(d.delivery_id)+' · '+esc(twCustomer(d.customer_gln))+' · '+esc(d.packs)+' packs despatched '+esc(twTime(d.t_depart))+'</p>'}).join('')||'<p>No despatch visible.</p>';
 $('simch').style.display='none';
 if(TW.selected!==id){TW.selected=id;twFollow(id)}};
noticeRender=function(){$('simpN').innerHTML='<h3>No notice is sent by this screen</h3><p>A calculated scope is not a signed recall decision. Only own stock may be held automatically. No customer or authority is contacted.</p>'};
backToFarm=function(){return {h:'',farms:{},routes:{},nMk:0,nTk:0}};
geoShares=function(){return [0,0,0,0]};
geoValues=function(t,today){var tot=geoAlarmOn(t)?(today?recTot(WINLOTS,t):GEOBT):null;
 return {dc:tot?tot.dc:0,wh:tot?tot.wh:0,cg:tot?tot.cg:0,importer:tot?tot.importer:0,x_uk:0,x_de:0,x_se:0,x_gulf:0}};
drawVehicles=function(){};
openAsm=function(){
 $('simasm').innerHTML='<button class="btn x" id="simasx">Close</button><h3>What this screen knows</h3>'+
 '<p>All data is synthetic. Named read-only API calls supply records visible at the story clock.</p>'+
 '<p>Scope is calculated by a fixed rule. It is not a signed decision. In a run, advancing the clock updates the case and places own-stock holds by lot, awaiting confirmation by a person.</p>'+
 '<p>A person can stop production, block or release stock, and take swabs. Held stock does not ship. A release needs no linked result waiting and no affected rule verdict. No customer or authority is contacted.</p>'+
 '<p>An open packing run has no recorded counter. Its packs so far are calculated from the recorded rate and the minutes run, less the recorded stops, and are marked calculated; the counted packs are recorded when the run ends. The share of the lot packed is not shown: no planned quantity is recorded.</p>'+
 '<p>There is no GPS in the tracking contract. Tankers and trucks are drawn on their roads at a position estimated from the recorded departure, pickup and arrival times. The sample courier is drawn between the dairy and the contract laboratory from the samples\' recorded send time to the lab\'s recorded receipt; before a result is recorded the receipt is not known, and the arrival is estimated from earlier receipts. The laboratory\'s place is a map assumption: the records hold only its id.</p>'+
 '<p>Beyond the customer door, selling would be an estimate. No selling estimate is drawn in this stage.</p>';
 $('simasm').classList.add('on');$('simasx').onclick=closeAsm};
function twInstallControls(){
 var css=document.createElement('style');css.textContent=
 '#simalm,#simjmp,#simnotb,#simval,#bMenu,#bSheet,#simwordb,#simasecD{display:none!important}'+
 /* parity: farm codes only for lit farms (from zoom 7.9) or when zoomed in; round names only for lit rounds; the no-GPS line in the key and tags */
 '#geomap .geolb.geofarm.twfarm{display:none}#geomap.twzoom .geolb.geofarm.twfarm,#geomap.geonear .geolb.geofarm.twfarm.twlit{display:block}'+
 '.geolb.georound.twround:not(.twlit){display:none!important}'+
 '#geokey .twnote{grid-column:1/-1;grid-row:5;font-size:12px;line-height:16px;color:#53617A;white-space:normal;min-height:0;padding-top:2px}#geokey.wide .twnote{grid-row:3}#geokey.col .twnote{grid-row:9;max-width:200px}'+
 '#geokey.mikey .twnote{grid-row:6}#geokey.mikey.wide .twnote{grid-row:3}#geokey.mikey.col .twnote{grid-row:11}'+/* lab build: two more key rows (laboratory, sample courier) */
 '.geotag .twest{display:block;font-weight:400;font-size:12px;line-height:15px;opacity:.85}'+
 '#simctl{flex-wrap:wrap}#twin-tools{display:flex;align-items:center;gap:8px;flex-wrap:wrap;padding:6px 12px;background:#fff;border-bottom:1px solid #E2E8F2;font-size:13px}'+
 '#twin-status.bad{color:#A4262C}#twin-summary{margin-left:auto}#twin-farms-note{color:#2E7D4F}'+
 '.tw-pallets{border-collapse:collapse;font-size:12px}.tw-pallets td,.tw-pallets th{padding:2px 6px;border-bottom:1px solid #E2E8F2;text-align:left}'+
 '.twin-lot{margin:2px;font-size:12px}#simdrawer section.est{display:none}'+
 '#simtag{font-size:11px}#simdrawer .simdh{position:sticky;top:0;background:#fff;z-index:3}'+
 '.twin-case{border:2px solid #A3520A;border-radius:8px;padding:10px;margin:12px 0;background:#FFF4E4}'+
 '.twin-case p{line-height:1.45}.twin-case h4{margin-top:0}'+
 /* the drawer's own section rule (padding 9px 0) took the case box's side padding: the text ran into its frame */
 '#simdrawer section.twin-case{padding:10px 12px;margin:12px 0;border-top:2px solid #A3520A;box-sizing:border-box;max-width:100%}.twin-case,.twin-case p,.twin-case summary,.twin-case h4{overflow-wrap:anywhere}'+
 '.tw-mark{display:inline-block;padding:3px 6px;font-weight:bold;background:#fff;color:#111}.tw-mark.rule{border:2px solid #111}.tw-mark.proposal{border:2px dashed #111}.tw-mark.person{border:4px double #111}'+
 '.tw-mark.agent{border:3px dotted #111}.tw-agents{margin-top:10px;padding-top:8px;border-top:1px solid #A3520A;overflow-wrap:anywhere}'+
 '.tw-agent-run{background:#fff;border:1px solid #C8C8C8;border-radius:6px;padding:8px;margin:8px 0}.tw-agent-finding{border-left:3px solid #777;padding-left:8px;margin:8px 0}.tw-agent-evidence{font-size:12px;margin:3px 0}'+
 '#tw-legend{display:flex;gap:12px;padding:5px 12px;background:#fff;font-size:12px;flex-wrap:wrap}.tw-proposal,.tw-decision{padding:9px;margin:9px 0;border-bottom:1px solid #aaa}'+
 '#tw-decision-dialog{max-width:430px;border:2px solid #333;border-radius:8px}#tw-decision-dialog label{display:block;margin:12px 0}#tw-decision-error{color:#A4262C}';
 document.head.appendChild(css);
 var tools=document.createElement('div');tools.id='twin-tools';tools.innerHTML=
 '<b>Synthetic records twin</b><label>As of <input id="twin-jump" type="datetime-local" step="60" aria-label="Jump to story time"></label>'+
 '<button class="btn" id="twin-go">Jump</button><button class="btn" id="twin-retry">Refresh records</button><a id="twin-helper-link" target="_blank" rel="noopener">Lab e-mail helper</a>'+
 '<span id="twin-db"></span><span id="twin-status" role="status">Reading records...</span><span id="twin-farms-note"></span><span id="twin-summary"></span>';
 $('simctl').after(tools);$('twin-db').textContent=TW.run?'Run: '+TW.run:'History: '+TW.db;
 var legend=document.createElement('div');legend.id='tw-legend';legend.innerHTML='<span class="tw-mark rule">= Calculated by rule</span><span class="tw-mark proposal">? Proposed by rule</span><span class="tw-mark agent">~ Proposed by an agent</span><span class="tw-mark person">! Decided by a person</span>';tools.after(legend);
 var dialog=document.createElement('dialog');dialog.id='tw-decision-dialog';dialog.innerHTML='<form id="tw-decision-form"><h3 id="tw-decision-title"></h3><p>This writes one record in the named mock system at the story clock.</p><label>Your name <input id="tw-person" required maxlength="120"></label><label>Your role <input id="tw-role" required maxlength="100"></label><p id="tw-decision-error" role="alert"></p><button class="btn" id="tw-submit" type="submit">Confirm</button> <button class="btn" id="tw-cancel" type="button">Cancel</button></form>';document.body.appendChild(dialog);
 $('tw-decision-form').onsubmit=twConfirmDecision;$('tw-cancel').onclick=function(){dialog.close()};
 document.addEventListener('click',function(e){var b=e.target.closest('[data-tw-confirm]');if(b){var p=(TW.proposals||[]).find(function(p){return p.proposal_id===b.getAttribute('data-tw-confirm')});if(p)twAskDecision(p.action,p.target,p.proposal_id)}
  if(e.target.closest('#tw-manual'))twAskDecision($('tw-action').value,$('tw-target').value.trim(),null)});
 $('twin-helper-link').href='twin-helper.html'+(TW.run?'?run='+encodeURIComponent(TW.run):'');
 $('twin-go').onclick=function(){var input=$('twin-jump');if(!input.value||!input.checkValidity()){input.reportValidity();return}setPlay(false);twGo(twMinute(input.value))};
 $('twin-retry').onclick=function(){twDayKey='';twMovesKey='';twBg.sig='';if(!TW.run)setPlay(false);twWanted=Math.floor(TW.run&&twWanted!=null?twWanted:T);twPump()};
 $('twin-jump').onkeydown=function(e){if(e.key==='Enter')$('twin-go').click()};
 $('simtag').innerHTML='Synthetic records only<br>Scope: calculated by rule<br>Beyond the door: estimates not shown';
 $('storyname').textContent='The dairy records twin';
 document.addEventListener('click',function(e){var b=e.target.closest('[data-twin-lot]');if(b)twFollow(b.getAttribute('data-twin-lot'))});
 $('simgrid').onclick=function(e){var b=e.target.closest('[data-li]');if(b)twFollow(LOTS[+b.getAttribute('data-li')].id)};
 $('simagrid').onclick=function(e){var b=e.target.closest('[data-li]');if(b)twFollow(LOTS[+b.getAttribute('data-li')].id)};
 if(TW.run)[].forEach.call($('simspd').children,function(b){b.textContent=({'10':'10 min/step','60':'1 h/step','360':'6 h/step'})[b.getAttribute('data-s')]});
}
/* Reads. History (no ?run=): the clock runs as in the simulator (continuous, from memory); records follow in the background,
   and a paused clock always gets one exact read. A run (?run=): each step asks the engine to advance, then reads (stepped, as before). */
var twBg={busy:false,serial:0,applied:-1e9,sig:''},twMovesKey='';
/* the moves to hold: the clock's day, or the next day from 23:00 so nothing pops at midnight (history only) */
function twMovesFor(target){var d=dayOf(target);if(!TW.run&&minOfDay(target)>=1380)d++;
 return {key:TW.run?'run:'+TW.run+'|'+target:'db:'+TW.db+'|'+d,at:TW.run||d===dayOf(target)?twISO(target):twISO((d+7)*1440)}}
async function twReadAll(target){var at=twISO(target),dayKey=(TW.run?'run:'+TW.run:'db:'+TW.db)+'|'+at.slice(0,10),newDay=dayKey!==twDayKey,mv=twMovesFor(target),newMoves=mv.key!==twMovesKey;
 var reads=await Promise.all([twPlantRead(at),twRead('alarms',at),newDay?twRead('customers',at):Promise.resolve(twDay.customers),
  TW.run?twRead('cases',at):Promise.resolve({cases:[],holds:[]}),
  TW.run?twRead('proposals',at):Promise.resolve([]),TW.run?twRead('decisions',at):Promise.resolve([]),newDay?twRead('farms',at):Promise.resolve(twDay.farms),
  newMoves?twReadOpt('moves',mv.at,{days:4}):Promise.resolve(twDay.moves),
  TW.noLab?Promise.resolve(null):twReadOpt('lab',at,{days:TWLABDAYS}),/* Lab build: null when the server or run copy has no /api/lab (then not asked again) */
  TW.run?twRead('agent-runs',at):Promise.resolve([]),s2Read(at),s5Read(at),s1Read(at)]);
 if(reads[8]===null)TW.noLab=true;
 var alarms=reads[1],alarm=alarms.filter(function(a){return a.classification==='alarm'}).sort(function(a,b){return a.t_recorded.localeCompare(b.t_recorded)||a.sample_id.localeCompare(b.sample_id)})[0];
 var scope=alarm?await twRead('scope',at,{trigger:alarm.sample_id}):null;
 var affected=scope&&scope.affected||[],nonclear=scope?[].concat(scope.affected,scope.uncertain,scope.suspect):[];
 var affectedTrace=affected.length?await twRead('trace',at,{lots:affected.join(',')}):null;
 var allTrace=nonclear.length?await twRead('trace',at,{lots:nonclear.join(',')}):null;
 return {target:target,at:at,dayKey:dayKey,movesKey:mv.key,reads:reads,alarms:alarms,alarm:alarm,scope:scope,affectedTrace:affectedTrace,allTrace:allTrace,s6:nonclear.length?await s6Read(at,nonclear):null,g1:await g1Read(at)}}
/* apply an answer. exact: as before (selection reset). background: in place; the followed lot and open cards stay;
   the plant timeline is rebuilt only when the records changed, the vehicles only when the moves changed */
function twApplyRead(r,exact){var t0=performance.now(),reads=r.reads,plant=reads[0],selId=TW.selected;
 TW.as_of=r.at;TW.alarms=r.alarms;TW.scope=r.scope;TW.affectedTrace=r.affectedTrace;TW.allTrace=r.allTrace;
 TW.proposals=reads[4];TW.decisions=reads[5];TW.agentRuns=reads[9];
 TW.customers=reads[2];TW.cases=reads[3].cases.map(function(c){
  c.holds=reads[3].holds.filter(function(h){var g=c.scope.groups[h.lot_id];return g&&g.g!=='clear'});return c});
 if(exact){twTrace={};twLotStatus={};twCold={};TW.selected=null;FOL=-1;FOLLAST=-1;FTRACE=-1;FOLFARMS={};FOLROUTES={}}
 var movesChanged=reads[7]!==twMoves;
 twDayKey=r.dayKey;twMovesKey=r.movesKey;twDay={customers:reads[2],farms:reads[6],moves:reads[7]};twMoves=reads[7];
 TW.moves=twMoves?{tanker_runs:(twMoves.tanker_runs||[]).length,trucks:(twMoves.trucks||[]).length}:null;
 twPlaceCustomers(reads[2]);twSetFarms(reads[6]);
 var ev=plant.events,sig=[ev.length,ev.length?ev[ev.length-1].t_event:'',plant.lots.length,plant.stock.length,plant.deliveries.length,
  plant.lots.filter(function(l){return l.progress.qty==null}).length,r.alarm?r.alarm.sample_id:'',r.scope?JSON.stringify(r.scope.counts):''].join('|');
 if(exact||sig!==twBg.sig){twBg.sig=sig;twApplyPlant(plant,r.scope,r.alarm,r.target)}
 else if(movesChanged){SIM.trucks=twTrucks(LIDX);SIM.tankers=twTankers();TKBAY={};SIM.tankers.forEach(function(k,i){TKBAY[i]=k.bay||1});GTRC={};
  TRUCKS=SIM.trucks.slice();ST=null}
 if(!exact&&selId&&LIDX[selId]!=null){var li=LIDX[selId];TW.selected=selId;if(FOL>=0)FOL=li;if(FOLLAST>=0)FOLLAST=li;if(FTRACE>=0)FTRACE=li}
 s5Apply(reads);s6Apply(r);g1Apply(r);twLabApply(r.reads[8]);s1Apply(r);s2Apply(r);twMiSync();if(window.TWA&&TWA.applied)TWA.applied();/* the Ask tab follows the records read */twBg.applied=r.target;GLK='';dirty=true;textDue=true;(TW.applyMs=TW.applyMs||[]).push(Math.round(performance.now()-t0));if(TW.applyMs.length>30)TW.applyMs.shift()}
async function twPump(){
 if(TW.busy||twWanted==null)return;
 TW.busy=true;var target=twWanted,serial=++twSerial,at=twISO(target),typed=$('twin-jump').value;twBg.serial++;/* a background answer still on its way is dropped */
 twStatus('Reading '+twTime(at)+'...',false);document.body.dataset.twinState='loading';
 try{
  if(TW.run&&!(TW.cursor&&at<=TW.cursor))await twAdvance(at);/* at or before the run's clock there is nothing to advance */
  var r=await twReadAll(target);
  if(target!==twWanted)return;
  var bgNow=!TW.run&&playing;/* play started while reading: apply in place, the clock keeps running */
  twApplyRead(r,!bgNow);
  if(!bgNow){$('simrec').innerHTML='<p>Pick a known lot at this clock to read its trace.</p>';
   ['simfarm','simtrace','simbc','simlc','simbd','simld','simdel'].forEach(function(id){$(id).innerHTML=''});
   T=target;TW.clock=T;reanchor();if($('twin-jump').value===typed)$('twin-jump').value=at}/* a date typed while this read was on its way stays for Jump */
  TW.ready=true;TW.error=null;
  dirty=true;textDue=true;render();
  twStatus(TW.run?'Run records read. Decisions use this story clock.':(bgNow?'Playing. Records as of '+at.slice(11,16)+'.':'Read-only history. No writes.'),false);
  document.body.dataset.twinState='ready';
 }catch(e){TW.error=e.message;setPlay(false);if(e.noServer){twStatus(TW_NOSRV,true);document.body.dataset.twinState='error';return}
  twStatus('Read failed: '+e.message+'. The displayed clock has not advanced.'+
  (TW.run?' A run update may already have been recorded. Refresh records to check.':''),true);document.body.dataset.twinState='error'}
 finally{TW.busy=false;if(target!==twWanted&&(TW.run||!playing))twPump()}
}
/* history, playing: one background read when the clock has moved 60 simulated minutes since the last answer applied
   (or the next day's trips are due), never two at once; a late answer (an exact read started since) is dropped */
function twBgMaybe(){if(TW.run||!playing||!TW.ready||TW.busy||twBg.busy||TW.error)return;
 if(Math.abs(T-twBg.applied)<60&&twMovesFor(Math.floor(T)).key===twMovesKey)return;
 twBg.busy=true;var serial=++twBg.serial,target=Math.floor(T);
 twReadAll(target).then(function(r){if(serial!==twBg.serial||TW.busy)return;twApplyRead(r,false);
   twStatus('Playing. Records as of '+r.at.slice(11,16)+'.',false)})
  .catch(function(e){if(e.noServer)twStatus(TW_NOSRV,true);else twStatus('Records refresh failed: '+e.message+'. Pause to read again.',true)})
  .then(function(){twBg.busy=false})}
var twSimSetT=setT,twSimTick=tick,twSimSetPlay=setPlay;
setT=function(v){
 if(!Number.isFinite(v)){twStatus('Choose a valid story time.',true);return}
 if(TW.run){if(window.TWA&&TWA.holdClock(v))return;/* an agent is reading: no time later than the run's clock */twWanted=Math.floor(v);twPump();return}
 twSimSetT(v);TW.clock=T;/* the drawing moves now, from the trips in memory */
 if(!playing){twWanted=Math.floor(T);twPump()}/* paused: one exact read at the displayed time */
};
/* a time a person names (the address, Jump). The history is longer than the simulator's days: outside them it gets
   one exact read at that time, as in a run, and the clock does not run there */
function twGo(v){if(!TW.run&&Number.isFinite(v)&&(v<0||v>TMAX)){twSimSetPlay(false);twWanted=Math.floor(v);twPump();return}setT(v)}
/* the page's helpers for twin-agents.js */
TW.lib={esc:esc,twISO:twISO,twMinute:twMinute,twTime:twTime,twGo:twGo,setPlay:function(on){setPlay(on)},
 redraw:function(){textDue=true;dirty=true;twDrawHidden()},reread:function(){twWanted=Math.floor(T);twPump()},
 inbox:function(){return G1.inbox||[]}};/* task 4B: the e-mails read at the page's clock, for "Check the laboratory mail" */
tick=function(){
 if(TW.run){/* a run: one engine step per second, as before */
  if(!playing||!anchor||TW.busy)return;
  if((performance.now()-anchor.p0)/1000>=1)setT(T+spd);return}
 if(!TW.ready)return;
 twSimTick();TW.clock=T;twBgMaybe()
};
/* pausing in history: one exact read at the displayed time */
setPlay=function(on){var was=playing;
 if(on&&!TW.run&&T<0){twSimSetT(0);TW.clock=T}/* Play from before the simulator's days starts at their first minute (after their end the simulator already starts again there) */
 twSimSetPlay(on);if(!TW.run&&was&&!on&&TW.ready&&!TW.error){twWanted=Math.floor(T);twPump()}};
