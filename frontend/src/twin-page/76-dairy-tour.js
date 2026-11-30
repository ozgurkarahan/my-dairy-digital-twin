/* ==== The 3D dairy's guided journey on this map (wave 3, task 3E, issue 254) ====
   The new 3D dairy (twin-dairy.html, in the frame of 75-view-3d.js with v3=dairy) shows its map steps here, on this page's
   real map: step 1 a farm pulses, step 2 the tanker's round, step 12 the lot's customers, A4 the customers of the lots in
   scope. The frame lets the map show through (its canvas fades out by a style transition) and says what to show with ONE
   kind of message, { type: 'dairy-tour', id, step: '1' | '2' | '3' | '12' | 'A4' | null, phase: 'match' | 'show', ... }:
     match  the map goes to the model's camera (cam: bearing, pitch, metres per pixel, lens, east and north of the dairy's
            centre in metres), with the same lens, so that the two pictures cross-fade at the same angle;
     show   this step's marks (data: places, litres, pallets from the frame's story pack and its notice read) and its view;
     step null  the tour left the map: marks removed, the map put back exactly as it was before the tour.
   Every answer is { src: 'twin', type: 'dairy-tour', id, k: 'got' | 'done', shown }. Nothing here runs before such a
   message arrives, so a page on which no tour is started behaves as before. Nothing is written, the clock is not touched.
   DRAWN, NO RECORD: the roads (this page's own road lines), the pulse; the importer abroad has its dot and label, no line. */
var DTOUR={on:false,tok:0,saved:null,marks:[],ids:[],raf:0,fovRaf:0,poll:0,css:false};
function dtSay(id,k,ok){try{if(V3.frame&&V3.frame.contentWindow)V3.frame.contentWindow.postMessage({src:'twin',type:'dairy-tour',id:id,k:k,shown:!!ok},location.origin)}catch(e){}}
window.addEventListener('message',function(e){var d=e.data;if(!V3.frame||e.source!==V3.frame.contentWindow||e.origin!==location.origin||!d)return;
 if(d.src==='twin-3d'&&d.kind==='hello'){if(DTOUR.on)dtEnd();return}/* the frame was opened again: no tour is running in it */
 if(d.type!=='dairy-tour')return;
 var ok=!!(GEO_ON&&GEOMAP);dtSay(d.id,'got',ok);if(!ok){dtSay(d.id,'done',false);return}
 try{dtDo(d)}catch(x){if(window.console)console.warn('dairy tour: '+x.message);dtSay(d.id,'done',false)}});
function dtCss(){if(DTOUR.css)return;DTOUR.css=true;var s=document.createElement('style');s.id='dtour-css';
 s.textContent='body.dtour #geomap .geolb,body.dtour #geotags,body.dtour #geokey,body.dtour #v3-switch{visibility:hidden}'+
  '.dtour-lb{font:600 22px/1.15 system-ui,"Segoe UI",sans-serif;color:#1d2430;background:rgba(255,255,255,.94);border-left:5px solid var(--c,#C2620A);border-radius:7px;padding:4px 10px;box-shadow:0 4px 14px rgba(20,30,40,.2);white-space:nowrap;pointer-events:none}'+
  '.dtour-lb small{display:block;font-weight:500;font-size:18px;color:#4b5563}.dtour-lb.red{--c:#D13438}'+
  '#dtour-note{position:absolute;z-index:2;max-width:760px;font:500 19px/1.3 system-ui,"Segoe UI",sans-serif;color:#374151;background:rgba(255,255,255,.9);border-radius:7px;padding:5px 12px;pointer-events:none}#dtour-note[hidden]{display:none}';
 document.head.appendChild(s)}
function dtBegin(){if(DTOUR.on)return;var m=GEOMAP,c=m.getCenter();DTOUR.on=true;dtCss();
 DTOUR.saved={center:[c.lng,c.lat],zoom:m.getZoom(),pitch:m.getPitch(),bearing:m.getBearing(),fov:m.transform.fov,maxZoom:m.getMaxZoom()};
 /* the real site's 3D building blocks are not the model's halls: they are put away while the tour shows the map */
 DTOUR.saved.ext=[];m.getStyle().layers.forEach(function(l){if(l.type==='fill-extrusion'){DTOUR.saved.ext.push([l.id,m.getLayoutProperty(l.id,'visibility')||'visible']);m.setLayoutProperty(l.id,'visibility','none')}});
 m.setMaxZoom(22);V3.frame.style.background='transparent';document.body.classList.add('dtour');
 DTOUR.poll=setInterval(function(){if(!V3.on)dtEnd()},500)}/* back to 2D while a tour shows: the map is put back */
function dtEnd(){if(!DTOUR.on)return;DTOUR.on=false;DTOUR.tok++;dtClear();clearInterval(DTOUR.poll);cancelAnimationFrame(DTOUR.fovRaf);
 var m=GEOMAP,s=DTOUR.saved;if(m&&s){m.stop();m.transform.fov=s.fov;geoProg(function(){m.jumpTo({center:s.center,zoom:s.zoom,pitch:s.pitch,bearing:s.bearing})});m.setMaxZoom(s.maxZoom);(s.ext||[]).forEach(function(x){try{m.setLayoutProperty(x[0],'visibility',x[1])}catch(e){}})}
 if(V3.frame)V3.frame.style.background='';document.body.classList.remove('dtour')}
/* the marks: MapLibre's own layers on one source each, and HTML labels */
function dtClear(){cancelAnimationFrame(DTOUR.raf);if(DTOUR.tank){DTOUR.tank.remove();DTOUR.tank=null}if(window.__dtourDrive)window.__dtourDrive.on=false;var m=GEOMAP,n=document.getElementById('dtour-note');if(n)n.hidden=true;DTOUR.marks.forEach(function(k){k.remove()});DTOUR.marks=[];
 if(m)DTOUR.ids.forEach(function(id){try{if(m.getLayer(id))m.removeLayer(id);if(m.getSource(id))m.removeSource(id)}catch(e){}});DTOUR.ids=[]}
function dtLayer(id,type,features,paint,layout){var m=GEOMAP;m.addSource(id,{type:'geojson',data:{type:'FeatureCollection',features:features}});
 m.addLayer({id:id,type:type,source:id,paint:paint||{},layout:layout||{}});DTOUR.ids.push(id)}
function dtPt(p,props){return {type:'Feature',properties:props||{},geometry:{type:'Point',coordinates:p}}}
function dtLn(path,props){return {type:'Feature',properties:props||{},geometry:{type:'LineString',coordinates:path}}}
function dtLabel(p,html,cls,anchor,off){var e=document.createElement('div');e.className='dtour-lb '+(cls||'');e.innerHTML=html;off=off||[0,-16];
 var k=new maplibregl.Marker({element:e,anchor:anchor||'bottom',offset:off}).setLngLat(p).addTo(GEOMAP);k.__o=off;DTOUR.marks.push(k)}
/* labels that would lie on one another: from the top down, each moves just below the one it would cover (at the end of a flight) */
function dtTidy(){var L=DTOUR.marks.map(function(k){k.setOffset(k.__o);return {k:k,r:k.getElement().getBoundingClientRect()}}),done=[];
 L.sort(function(a,b){return a.r.top-b.r.top});
 L.forEach(function(x){var r=x.r,dy=0;for(var it=0;it<10;it++){var hit=null;done.forEach(function(q){if(r.left<q.right+6&&r.right>q.left-6&&r.top+dy<q.bottom+4&&r.bottom+dy>q.top-4)hit=q});if(!hit)break;dy=hit.bottom+4-r.top}
  if(dy)x.k.setOffset([x.k.__o[0],x.k.__o[1]+dy]);done.push({left:r.left,right:r.right,top:r.top+dy,bottom:r.bottom+dy})})}
function dtNum(n){return fmt(+n||0)}
function dtWhen(t){var m=/^\d{4}-(\d\d)-(\d\d)(?:T(\d\d:\d\d))?/.exec(String(t||''));return m?(+m[2])+' '+['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'][+m[1]-1]+(m[3]?' '+m[3]:''):''}
/* a label beside its point, on the side away from the dairy (east of it: to the right) */
function dtSide(p,i){var e=i==null?p[0]>=GPL.dairy.lon:i%2===0;return e?['left',[16,0]]:['right',[-16,0]]}
/* one line under the frame's calendar: what is recorded and what is drawn */
function dtNote(text,b){var n=document.getElementById('dtour-note');if(!n){n=document.createElement('div');n.id='dtour-note';n.setAttribute('role','note');stage.appendChild(n)}
 n.textContent=text;n.style.left=(b.pad.left-12)+'px';n.style.top=Math.max(8,b.noteTop)+'px';n.hidden=false}
/* where the frame's picture is on the map (the drawer may make it narrower) and the frame's free part (pad: px inside the frame) */
function dtBox(pad){var f=V3.frame.getBoundingClientRect(),g=GEOEL.getBoundingClientRect();pad=pad||{};
 return {off:[(f.left+f.width/2)-(g.left+g.width/2),(f.top+f.height/2)-(g.top+g.height/2)],
  noteTop:(f.top-g.top)+(pad.top||100)-20,pad:{top:(f.top-g.top)+(pad.top||100)+50,bottom:(g.bottom-f.bottom)+(pad.bottom||100),left:(f.left-g.left)+(pad.left||60),right:(g.right-f.right)+(pad.right||60)}}}
function dtFree(b){var w=geoMW(),h=geoMH();return [(b.pad.left+w-b.pad.right)/2-w/2,(b.pad.top+h-b.pad.bottom)/2-h/2]}
/* the lens moves with the flight, from the map's own to the model's or back (MapLibre keeps the scale at the centre) */
function dtFov(to,ms){cancelAnimationFrame(DTOUR.fovRaf);var tr=GEOMAP.transform,f0=tr.fov,t0=performance.now();
 if(!(ms>0)||Math.abs(f0-to)<.01){tr.fov=to;GEOMAP.triggerRepaint();return}
 (function st(now){var u=Math.min(1,Math.max(0,(now-t0)/ms)),e=u<.5?2*u*u:1-Math.pow(-2*u+2,2)/2;tr.fov=f0+(to-f0)*e;GEOMAP.triggerRepaint();if(u<1)DTOUR.fovRaf=requestAnimationFrame(st)})(t0)}
/* the model's camera as a map camera: the model is in metres, x east, z south, its origin on the dairy's place */
function dtMatch(c){var d=GPL.dairy,lat=d.lat*Math.PI/180;
 return {center:[d.lon+(+c.east||0)/(111320*Math.cos(lat)),d.lat+(+c.north||0)/110540],zoom:Math.log2(40075016.686*Math.cos(lat)/(512*c.mpp)),pitch:Math.min(70,Math.max(0,c.pitch)),bearing:c.bearing}}
function dtDone(my,id,ok,idle){if(my!==DTOUR.tok){dtSay(id,'done',false);return}var m=GEOMAP,said=false;function say(){if(said)return;said=true;dtSay(id,'done',ok)}
 if(!idle){dtTidy();say();return}m.once('idle',say);setTimeout(say,1500)}/* tiles in, or 1.5 s at most */
function dtGo(v,ms,my,id,idle){var m=GEOMAP;if(!(ms>0)){geoProg(function(){m.jumpTo(v)});dtDone(my,id,true,idle);return}
 m.once('moveend',function(){dtDone(my,id,true,idle)});geoProg(function(){if(ms<=1500)m.easeTo(Object.assign({duration:ms},v));else m.flyTo(Object.assign({duration:ms,essential:true},v))})}
function dtDo(d){var m=GEOMAP;if(d.step==null){dtEnd();dtSay(d.id,'done',true);return}
 dtBegin();var my=++DTOUR.tok,b=dtBox(d.pad);m.stop();
 if(d.phase==='match'){var c=d.cam||{};if(!(c.mpp>0)){dtSay(d.id,'done',false);return}
  var v=dtMatch(c);v.offset=b.off;var ms=d.fly?(+d.ms||3200):0;
  if(d.fly)dtClear();dtFov(+c.fov||m.transform.fov,ms);dtGo(v,ms,my,d.id,true);return}
 dtClear();var x=d.data||{},s=String(d.step),out=dtDraw(s,x,b);if(!out){dtSay(d.id,'done',false);return}
 var ms=out.ms||3000;dtFov(DTOUR.saved.fov,ms);dtGo(out.view,ms,my,d.id,false)}
/* drive=1 (for a film): the tanker is seen driving its round. Its place for a clock minute is this page's own (twRun: along the
   road by distance, at each farm at its recorded pickup time); the film runs that clock from t_depart to t_arrive in x.drive_ms
   and stands 0.9 s at each farm. RECORDED: the farms, their litres and times, leaving and arriving. DRAWN: the place in between. */
function dtRun(x,st){try{if(!x.t_depart||!x.t_arrive||st.some(function(q){return !GPL[q.farm_id]}))return null;
  var r=twRun({id:x.tanker,route:x.route,depart:twMinute(x.t_depart),arrive:twMinute(x.t_arrive),litres:0},st.map(function(q){return {farm_id:q.farm_id,t_pickup:q.t}}));
  return r&&r.path&&r.ts&&r.path.length>1?r:null}catch(e){return null}}
function dtAt(r,M){var p=r.path,ts=r.ts,n=p.length;if(M<=ts[0])return {j:0,p:p[0]};if(M>=ts[n-1])return {j:n-1,p:p[n-1]};
 var j=0;while(j<n-2&&ts[j+1]<=M)j++;var u=(M-ts[j])/((ts[j+1]-ts[j])||1);return {j:j,p:[p[j][0]+(p[j+1][0]-p[j][0])*u,p[j][1]+(p[j+1][1]-p[j][1])*u]}}
function dtDrive(x,st,r,lbs,wait){var m=GEOMAP,HOLD=900,T0=r.depart,T1=r.arrive,ev=st.map(function(q){return twMinute(q.t)}),total=+x.drive_ms||18000,run=Math.max(2000,total-HOLD*ev.length);
 /* the part driven: one line whose colour ends at the tanker (a paint value per frame; no source is rebuilt). The dot is a page element. */
 var mx=r.path.map(function(q){var la=q[1]*Math.PI/180;return [q[0]/360,Math.log(Math.tan(Math.PI/4+la/2))/(2*Math.PI)]}),cum=[0];
 for(var c=1;c<mx.length;c++)cum.push(cum[c-1]+Math.hypot(mx[c][0]-mx[c-1][0],mx[c][1]-mx[c-1][1]));
 m.addSource('dtour-gone',{type:'geojson',lineMetrics:true,data:dtLn(r.path)});DTOUR.ids.push('dtour-gone');
 m.addLayer({id:'dtour-gone',type:'line',source:'dtour-gone',paint:{'line-width':13,'line-gradient':['step',['line-progress'],'rgba(194,98,10,0)',1,'rgba(194,98,10,0)']},layout:{'line-join':'round','line-cap':'round'}});
 var dot=document.createElement('div');dot.style.cssText='width:30px;height:30px;border-radius:50%;background:#1d2430;border:5px solid #fff;box-shadow:0 2px 8px rgba(20,30,40,.45);box-sizing:border-box';
 var dk=new maplibregl.Marker({element:dot,anchor:'center'}).setLngLat(r.path[0]).addTo(m);DTOUR.marks.push(dk);dk.__o=[0,0];
 var e=document.createElement('div');e.className='dtour-lb';e.style.zIndex=6;dot.style.zIndex=5;var tk=new maplibregl.Marker({element:e,anchor:'bottom',offset:[0,-24]}).setLngLat(r.path[0]).addTo(m);DTOUR.tank=tk;
 function say(M){var n=0,sum=0;ev.forEach(function(t,i){if(M>=t){n++;sum+=+st[i].litres||0}});
  var h='Tanker '+esc(x.tanker||'')+' · on board '+dtNum(sum)+' L<small>'+(M>=T1?'at the dairy '+esc(String(x.t_arrive).slice(11,16)):n?n+' of '+st.length+' farms':'left the dairy '+esc(String(x.t_depart).slice(11,16)))+'</small>';if(h!==e.__h){e.__h=h;e.innerHTML=h}return n}
 var shown=0,t0=performance.now()+wait+600,st8={on:true,done:false,minute:T0,farms:0};window.__dtourDrive=st8;say(T0);
 (function step(now){var t=now-t0,M=T0;if(t>0){/* film time -> clock minute, standing at each farm */
   var left=t;M=null;for(var i=0,a=T0;i<=ev.length&&M==null;i++){var bM=i<ev.length?ev[i]:T1,d=run*(bM-a)/((T1-T0)||1);
    if(left<d)M=a+(bM-a)*left/(d||1);else{left-=d;if(i<ev.length){if(left<HOLD)M=bM;else left-=HOLD}a=bM}}
   if(M==null)M=T1}
  var at=dtAt(r,M),j=at.j,j1=Math.min(j+1,r.path.length-1),f=j1>j?(at.p[0]-r.path[j][0])/((r.path[j1][0]-r.path[j][0])||1e-12):0;
  if(!isFinite(f)||f<0||f>1)f=0;var u=Math.min(.9999,Math.max(.0001,(cum[j]+(cum[j1]-cum[j])*f)/(cum[cum.length-1]||1)));
  try{m.setPaintProperty('dtour-gone','line-gradient',['step',['line-progress'],'rgba(194,98,10,.9)',u,'rgba(194,98,10,0)'])}catch(err){return}
  dk.setLngLat(at.p);tk.setLngLat(at.p);var n=say(M);while(shown<n){dtLabel.apply(null,lbs[shown]);shown++;dtTidy()}
  st8.minute=M;st8.farms=n;if(M>=T1){st8.done=true;return}
  DTOUR.raf=requestAnimationFrame(step)})(performance.now())}
/* one step's marks and view; returns null when the step has nothing to show here */
function dtDraw(s,x,b){var m=GEOMAP,D0=[GPL.dairy.lon,GPL.dairy.lat],AMB='#C2620A',RED='#D13438',BR=-15;
 if(s==='1'){var f=x.farm;if(!f||!isFinite(f.lon)||!isFinite(f.lat))return null;var p=[+f.lon,+f.lat];
  dtLayer('dtour-pulse','circle',[dtPt(p)],{'circle-radius':12,'circle-color':AMB,'circle-opacity':0,'circle-stroke-color':AMB,'circle-stroke-width':4,'circle-stroke-opacity':.9,'circle-pitch-alignment':'map'});
  dtLayer('dtour-dot','circle',[dtPt(p)],{'circle-radius':11,'circle-color':AMB,'circle-stroke-color':'#fff','circle-stroke-width':3});
  dtLabel(p,'Farm '+esc(f.id)+'<small>'+esc(f.village||f.name||'')+' · '+dtNum(x.litres)+' L at '+esc(dtWhen(x.t).slice(-5))+'</small>','','left',[22,0]);
  dtNote('The farm\u2019s place, its litres and the time are recorded; the pulse is drawn.',b);
  var t0=performance.now();(function pulse(now){var u=((now-t0)/1600)%1;try{m.setPaintProperty('dtour-pulse','circle-radius',12+58*u);m.setPaintProperty('dtour-pulse','circle-stroke-opacity',.9*(1-u))}catch(e){return}DTOUR.raf=requestAnimationFrame(pulse)})(t0);
  return {view:{center:p,zoom:12.2,pitch:45,bearing:BR,offset:dtFree(b)}}}
 if(s==='2'){var st=(x.stops||[]).filter(function(q){return isFinite(q.lon)&&isFinite(q.lat)});if(!st.length)return null;
  var R=GR['round_'+x.route],path=R&&R.line&&R.line.length>1?R.line:[D0].concat(st.map(function(q){return [+q.lon,+q.lat]})).concat([D0]);
  var drive=x.drive?dtRun(x,st):null;
  dtLayer('dtour-round','line',[dtLn(path)],{'line-color':AMB,'line-width':13,'line-opacity':drive?.28:.75},{'line-join':'round','line-cap':'round'});
  dtLayer('dtour-stops','circle',st.map(function(q){return dtPt([+q.lon,+q.lat])}),{'circle-radius':10,'circle-color':AMB,'circle-stroke-color':'#fff','circle-stroke-width':3});
  var sum=0,lbs=st.map(function(q,i){sum+=+q.litres||0;var sd=dtSide(null,i);return [[+q.lon,+q.lat],(q.stop_no||i+1)+' · '+esc(q.farm_id)+' · '+dtNum(q.litres)+' L<small>'+esc(String(q.t||'').slice(11,16))+', on board '+dtNum(sum)+' L</small>','',sd[0],sd[1]]});
  if(!drive)lbs.forEach(function(l){dtLabel.apply(null,l)});
  dtNote('Round '+(x.route||'')+' of tanker '+(x.tanker||'')+': farms, litres and times are recorded; '+(drive?'the road and the tanker’s place between the stops are drawn (no GPS).':R?'the road between them is drawn.':'straight lines, the road is not recorded.'),b);
  var bb=new maplibregl.LngLatBounds();path.forEach(function(q){bb.extend(q)});var out={view:dtFit(bb,b,38,BR)};
  if(drive)dtDrive(x,st,drive,lbs,out.ms||3000);return out}
 if(s==='12'||s==='A4'){var cs=(x.customers||[]).filter(function(c){return c&&(c.place_id==='importer'||GPL[c.place_id])}),red=s==='A4',col=red?RED:AMB;if(!cs.length)return null;
  var roads=[],flat=[],ends=[],bb=new maplibregl.LngLatBounds();bb.extend(D0);
  cs.forEach(function(c){var ab=c.place_id==='importer',P=ab?null:GPL[c.place_id],to=ab?GEXPAT:[P.lon,P.lat],R=ab?null:GR['truck_'+c.place_id];
   if(R&&R.line&&R.line.length>1)roads.push(dtLn(R.line));else if(!ab)flat.push(dtLn([D0,to]));ends.push(dtPt(to));bb.extend(to);
   var nm=ab?'Importer, abroad':(P.town||c.town||c.name||c.place_id),pl=dtNum(c.pallets)+' pallet'+(+c.pallets===1?'':'s'),
    sub=red?(c.on_road>0?'<small>'+dtNum(c.pallets_arrived)+' arrived, '+dtNum(c.on_road)+' on the road</small>':''):'<small>'+(c.planned?'due '+esc(dtWhen(c.t).replace(/ \d\d:\d\d$/,''))+', planned':'arrived '+esc(dtWhen(c.t)))+'</small>',sd=dtSide(to);
   dtLabel(to,esc(nm)+' · '+pl+sub,red?'red':'',sd[0],sd[1])});
  if(roads.length)dtLayer('dtour-roads','line',roads,{'line-color':col,'line-width':9,'line-opacity':.8},{'line-join':'round','line-cap':'round'});
  if(flat.length)dtLayer('dtour-flat','line',flat,{'line-color':col,'line-width':6,'line-opacity':.85,'line-dasharray':[2,1.5]},{'line-cap':'round'});
  dtLayer('dtour-ends','circle',ends,{'circle-radius':10,'circle-color':col,'circle-stroke-color':'#fff','circle-stroke-width':3});
  dtNote(red?'The '+cs.length+' customers and their pallets from the notice read (calculated by the rule); the roads are drawn.':'Customers, pallets and arrival times are recorded; the roads are drawn. The export truck\u2019s arrival is planned, not recorded.',b);
  return {view:dtFit(bb,b,32,BR),ms:3400}}
 return null}
function dtFit(bb,b,pitch,bearing){var c=GEOMAP.cameraForBounds(bb,{padding:b.pad,bearing:bearing});
 if(!c)return {center:bb.getCenter().toArray(),zoom:8,pitch:pitch,bearing:bearing};
 return {center:[c.center.lng,c.center.lat],zoom:Math.min(14,c.zoom-0.1),pitch:pitch,bearing:bearing}}
