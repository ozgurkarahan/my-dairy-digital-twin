/* === MAP GROUND START === */
/* The real map of Denmark is the ground: one MapLibre camera drives the drawing of the dairy, pinned at the dairy's site.
   ?ground=drawn, or no map within about 5 s, leaves the page exactly as the simulator draws it (the safety net). */
var QG=new URLSearchParams(location.search),GEO_WANT=QG.get('ground')!=='drawn',GEO_ON=false,GEO_DONE=false,GEOWHY='',GEOQ=[],GEOTO=0;
var GEOMAP=null,GEOOV=null,GEOEL=null,GEO_O=-1,GEOV={tk:[],tr:[],ab:[]},GEOINS='',GEOUSER=false;/* GEOV.tr: trucks on the map roads; GEOV.ab: export trucks past their exit (abroad) */
var GEO_M_PER_UNIT=QG.get('dscale')==='b'?0.09:0.23;/* metres per world unit: a = 0.23 (default), b = 0.09; the owner picks */
var GP=window.GEO,GR=window.GEO_ROUTES,GTG=window.TANKER_GPS,GMA=window.MAP_ALARMS,GPL={};if(GP)GP.places.forEach(function(p){GPL[p.id]=p});
if(GPL.wh)GPL.wh.party='wh';/* the wholesaler: its own colour and the warehouse icon (as on the White Tile page); party only picks colours and icons */
var ANCHOR=[(DAIRY[0]+DAIRY[2])/2,(DAIRY[1]+DAIRY[3])/2];/* the centre of the dairy plate sits on the dairy's real site */
var GEOFOOT=[3150,150,12000,7050];/* the drawing's footprint (world units): map roads and vehicles are cut there while it shows */
var GEOSTOP={cheese:1,halls:1,cold:1},GEXITS=['x_uk','x_de','x_se','x_gulf'];
var GVIEW={whole:{center:[10.75,55.75],zoom:6.65,pitch:50,bearing:-8},farms:{center:[9.38,55.62],zoom:8.7,pitch:55,bearing:-14}};
/* the map's colours, from the White Tile page (#205): farm, retailer DC, wholesaler, food manufacturer, ways out; GCC: the cards' accents, as before */
var GC={farm:[47,107,90],coop:[15,108,189],log:[100,116,139],ret:[63,111,160],wh:[71,85,105],mfr:[15,118,110],road:[176,188,206],edge:[255,255,255]};
var GCC={farm:[46,158,87],log:[107,79,187],ret:[214,51,108],wh:[214,51,108],mfr:[122,139,18]};
function geoDone(){GEO_DONE=true;clearTimeout(GEOTO);document.body.classList.remove('geowait');var q=GEOQ;GEOQ=[];q.forEach(function(f){f()})}
/* Mercator maths as in MapLibre (x, y from 0 to 1); world x east, world y south, north up */
function gmx(lon){return (180+lon)/360}
function gmy(lat){return (180-180/Math.PI*Math.log(Math.tan(Math.PI/4+lat*Math.PI/360)))/360}
var GAX=0,GAY=0,GU=0;/* the anchor in Mercator units, Mercator units per world unit */
function geoRef(){GAX=gmx(GPL.dairy.lon);GAY=gmy(GPL.dairy.lat);GU=GEO_M_PER_UNIT*maplibregl.MercatorCoordinate.fromLngLat([GPL.dairy.lon,GPL.dairy.lat]).meterInMercatorCoordinateUnits()}
function gll(x,y){var ll=new maplibregl.MercatorCoordinate(x,y,0).toLngLat();return [ll.lng,ll.lat]}
function gw(p){return [ANCHOR[0]+(gmx(p[0])-GAX)/GU,ANCHOR[1]+(gmy(p[1])-GAY)/GU]}
function inFoot(p){var w=gw(p);return w[0]>=GEOFOOT[0]&&w[0]<=GEOFOOT[2]&&w[1]>=GEOFOOT[1]&&w[1]<=GEOFOOT[3]}
function geoMW(){return GEOEL.clientWidth||SW}
function geoMH(){return GEOEL.clientHeight||SH}
/* the sim camera from the map camera: the world point under the drawing's centre, the stage width in world units (exact at pitch 0, bearing 0) */
function geoCamFromMap(){var c=GEOMAP.getCenter(),s=512*Math.pow(2,GEOMAP.getZoom()),k=s*GU;
 cam.w=SW/k;cam.cx=ANCHOR[0]+(gmx(c.lng)+(SW-geoMW())/2/s-GAX)/GU;cam.cy=ANCHOR[1]+(gmy(c.lat)+(SH-geoMH())/2/s-GAY)/GU;return k}
/* the map camera for a sim camera {cx,cy,w} */
function geoCamFor(f){var k=SW/f.w,z=Math.log2(k/(GU*512)),s=512*Math.pow(2,z);
 return {center:gll(GAX+(f.cx-ANCHOR[0])*GU-(SW-geoMW())/2/s,GAY+(f.cy-ANCHOR[1])*GU-(SH-geoMH())/2/s),zoom:z,pitch:0,bearing:0}}
/* every map move: the sim camera follows; the drawing shows from about 120 px wide, fully from 300 px, only seen from straight above */
function geoSync(){if(!GEO_ON)return;var k=geoCamFromMap(),p=GEOMAP.getPitch(),b=Math.abs(GEOMAP.getBearing()),pw=(DAIRY[2]-DAIRY[0])*k;
 var o=p>5||b>5?0:Math.round(clamp((pw-120)/180,0,1)*100)/100;
 /* GEO: the drawing's labels come in later than its shapes (from about 320 px wide, fully at 520 px): on a small drawing they would pile up */
 var lo=p>5||b>5?0:Math.round(clamp((pw-320)/200,0,1)*100)/100;
 if(o!==GEO_O||lo!==geoSync.lo){GEO_O=o;geoSync.lo=lo;svg.style.opacity=String(o);lay.style.opacity=String(lo);svg.style.pointerEvents=o<.5?'none':'';var d=GLBL.dairy;if(d){d.firstChild.style.opacity=String(1-o);d.style.pointerEvents=o>.5?'none':''}if(GAPD)GAPD.style.opacity=String(1-o);if(GEOSW&&GEOSW.classList.contains('geooff')!==(o>.5)){GEOSW.classList.toggle('geooff',o>.5);GEOINS=''}}
 geoInsets();
 if(o>0){applyCam();geoCull()}else geoLayers(T,derive(T))}/* GEO: geoLayers also hides labels that would be covered (geoCull) */
/* the attribution and the note stay above the value band and left of the drawer */
function geoInsets(){if(!GEOEL)return;var dr=stage.classList.contains('simdr')?DRW:0,key=BOT+'/'+dr;if(key===GEOINS)return;GEOINS=key;
 var br=GEOEL.querySelector('.maplibregl-ctrl-bottom-right');if(br){br.style.bottom=BOT+'px';br.style.right=dr+'px'}$('geonote').style.bottom=(10+BOT)+'px';
 /* Stage 3: on a narrow stage the note and the attribution step up above the switch "Show today's way" rather than run under it */
 var sw=geoSwRect();if(sw){var pl=[sw];[$('geonote'),br].forEach(function(e){if(!e)return;for(var k=0;k<3;k++){var r=geoRestRect(e),p=null;if(r.width<2)break;
   pl.forEach(function(q){if(r.right>q.left-8&&r.left<q.right+8&&r.bottom>q.top-2&&r.top<q.bottom+2)p=q});if(!p)break;e.style.bottom=(parseFloat(e.style.bottom)+(r.bottom-p.top)+4)+'px'}
  var r2=geoRestRect(e);if(r2.width>1)pl.push(r2)})}
 if(GTKC){GTKC.style.bottom=(BOT+34)+'px';GTKC.style.maxHeight=Math.max(80,geoMH()-BOT-44-TOPI)+'px'}/* bottom right, above the attribution */}
/* Stage 4: where a box sliding on 'bottom' (CSS transition) will rest: its rect now, moved by what is left of the slide (the rect alone made the attribution climb up the map) */
function geoRestRect(e){var r=e.getBoundingClientRect(),d=(parseFloat(e.style.bottom)||0)-(parseFloat(getComputedStyle(e).bottom)||0);if(!isFinite(d)||!d)return r;
 return {left:r.left,right:r.right,width:r.width,height:r.height,top:r.top-d,bottom:r.bottom-d}}
function geoSized(){if(!GEOMAP)return;geoProg(function(){GEOMAP.resize()});GEOINS='';if(GEOSTOP[curPre])geoGo(curPre,true);else{if(curPre)geoGo(curPre,'ease');/* the country stops refit when the drawer opens or closes */geoSync()}}
/* the six stops as map views: the country and the farms tilted, the dairy stops framed as the sim frames them, from straight above */
function geoGo(name,instant){if(!GEOMAP)return;var v;
 if(GEOSTOP[name])v=geoCamFor(fitOf(PRE[name]));else if(name==='customers')v=geoCustomers();
 else{v=Object.assign({},GVIEW[name]||GVIEW.whole);var dr=stage.classList.contains('simdr')?DRW:0,mw=geoMW(),mh=geoMH(),fh=mh-TOPI-BOT;
  /* the open drawer covers the right of the map: the country and the farms move left of it and shrink to fit */
  /* Stage 3: likewise the alarm clock strip (TOPI) and the value band (BOT): the stop's places and their cards sit in the free area between them,
     shrunk only when they do not fit (the tighter of the drawer's ratio and the free height over the cards' height) */
  var sx=dr&&mw>dr+200?(mw-dr)/mw:1,sc=sx,oy=0;
  if((TOPI||BOT)&&fh>160){var bx=geoBox(name,v),sy=bx?Math.min(1,fh/bx.h):fh/mh,cy=bx?bx.c:mh/2;sc=Math.min(sx,sy);oy=Math.round((TOPI+mh-BOT)/2-mh/2-(cy-mh/2)*sc)}
  if(sc<1)v.zoom+=Math.log2(sc);var ox=sx<1?30-dr/2:0;/* 30 px right of centre: room for the export card on the left */
   /* the export card (about 216 px wide, right edge on its anchor) must not be cut by the left edge: move right as far as needed, 90 px at most */
   if(sx<1&&name!=='farms')try{var tx=GEOMAP.transform.clone(),pv=GVIEW[name]||GVIEW.whole;tx.center=new maplibregl.LngLat(pv.center[0],pv.center[1]);tx.zoom=pv.zoom;tx.pitch=pv.pitch;tx.bearing=pv.bearing;
    var xe=tx.locationPoint(new maplibregl.LngLat(GEXPAT[0],GEXPAT[1])).x,need=Math.ceil(224-mw/2-(xe-mw/2)*sc);if(isFinite(need))ox=Math.max(ox,Math.min(need,ox+90))}catch(e){}
   if(sx<1||oy)v.off=[ox,oy]}
 geoDetail();geoFly(v,instant)}
/* Stage 3: where a country stop's places and cards fall on screen with its preset camera (no move: a copy of the map's transform); 70 px above for the cards over their places, 75 px below for those under */
function geoBox(name,v){try{var tr=GEOMAP.transform.clone(),ys=[];tr.center=new maplibregl.LngLat(v.center[0],v.center[1]);tr.zoom=v.zoom;tr.pitch=v.pitch;tr.bearing=v.bearing;
 var pts=name==='farms'?GP.places.filter(function(p){return p.type==='farm'||p.type==='dairy'}).map(function(p){return [p.lon,p.lat]}).concat([GFARMAT]):GP.places.map(function(p){return [p.lon,p.lat]}).concat([GEXPAT]);
 pts.forEach(function(p){ys.push(tr.locationPoint(new maplibregl.LngLat(p[0],p[1])).y)});var y0=Math.min.apply(null,ys)-(name==='farms'?90:70),y1=Math.max.apply(null,ys)+75;
 return isFinite(y0)&&isFinite(y1)&&y1>y0?{h:y1-y0,c:(y0+y1)/2}:null}catch(e){return null}}
function geoFly(v,instant){var m=GEOMAP,o={center:v.center,zoom:v.zoom,pitch:v.pitch,bearing:v.bearing};if(v.off)o.offset=v.off;
 geoProg(function(){if(instant===true){if(v.off)m.easeTo(Object.assign(o,{duration:0}));else m.jumpTo(o)}else if(instant==='ease')m.easeTo(Object.assign(o,{duration:500}));else if(m.getZoom()>11.5&&v.zoom>11.5&&m.getPitch()<1)m.easeTo(Object.assign(o,{duration:650}));else m.flyTo(Object.assign(o,{duration:2400,essential:true}))})}
/* a move is the user's when no programmed camera call started it and the user is pressing, wheeling or touching the map */
var GEOPROG=0,GEODOWN=false,GEOWHEEL=-1e9;
function geoProg(f){GEOPROG++;try{f()}finally{GEOPROG--}}
function geoIsUser(e){return GEOPROG===0&&(!!(e&&e.originalEvent)||GEODOWN||performance.now()-GEOWHEEL<600)}
/* Stage 2: stop 6 frames the dairy, the three customers, the export card's corner and the Øresund exit, with room for the cards
   (about 150 px above and below, the export card's width on the left); Aarhus and Padborg show when there is room, their arcs always */
function geoCustomers(){var b=new maplibregl.LngLatBounds();['dairy','dc','wh','cg','x_se'].forEach(function(id){b.extend([GPL[id].lon,GPL[id].lat])});b.extend(GEXPAT);
 var dr=stage.classList.contains('simdr')?DRW:0,c=GEOMAP.cameraForBounds(b,{padding:{top:TOPI+150,bottom:BOT+150,left:235,right:dr+150}});
 if(!c)return GVIEW.whole;return {center:[c.center.lng,c.center.lat],zoom:c.zoom-0.1,pitch:35,bearing:-8}}
/* the whole dairy, tanker bays to dock */
function geoPlate(){freeCam();geoFly(geoCamFor(fitOf([DAIRY[0],DAIRY[1],DOCK[2]+60,DAIRY[3]])),false)}
/* the user zooms in near the dairy: level out; zooms back out: tilt again */
function geoTilt(){if(!GEOUSER)return;GEOUSER=false;var m=GEOMAP,z=m.getZoom(),c=m.getCenter(),nd=Math.abs(c.lng-GPL.dairy.lon)<0.06&&Math.abs(c.lat-GPL.dairy.lat)<0.04;
 if(z>=12.5&&nd&&(m.getPitch()>0.5||Math.abs(m.getBearing())>0.5))geoProg(function(){m.easeTo({pitch:0,bearing:0,duration:700})});
 else if(z<11&&m.getPitch()<1)geoProg(function(){m.easeTo({pitch:GVIEW.whole.pitch,bearing:GVIEW.whole.bearing,duration:700})})}
function geoNear(){GEOEL.classList.toggle('geonear',GEOMAP.getZoom()>=7.9);geoDetail()}
/* the drawing's own country (farms, rounds, roads, customer lanes and their labels) gives way to the real map */
function geoMarkCountry(){var hide=[];function q(sel){return [].slice.call(svg.querySelectorAll(sel))}
 hide=hide.concat(q(':scope>rect[x="12550"]'),q(':scope>g[stroke="'+RD+'"]'),q('[id^="simrt_"]'),q('[id^="simfr_"]'),q(':scope>path[stroke="#98A6BE"]'),q(':scope>path[d^="M'+DOORX+' "]'));
 q(':scope>g.pl').forEach(function(g){var tr=g.getAttribute('transform')||'',m=/translate\(([-\d.]+)/.exec(tr);if(/scale\(5\.5\)/.test(tr)||(m&&+m[1]>=12100))hide.push(g)});
 hide.forEach(function(e){e.classList.add('geo-cty')});
 OV.forEach(function(o){if(!o.dyn&&(o.x<3000||o.x>=12100))o.el.classList.add('geo-cty')});
 var pl=svg.querySelector(':scope>rect[x="'+DAIRY[0]+'"][y="'+DAIRY[1]+'"]');if(pl)pl.classList.add('geoplate');
 var df=svg.querySelector('defs'),cp=document.createElementNS(NS,'clipPath');cp.id='geoclip';
 cp.innerHTML='<rect x="'+DAIRY[0]+'" y="'+DAIRY[1]+'" width="'+(DAIRY[2]-DAIRY[0])+'" height="'+(DAIRY[3]-DAIRY[1])+'" rx="88"/>';df.appendChild(cp);
 q(':scope>g[stroke="'+RDIN+'"]').forEach(function(g){g.setAttribute('clip-path','url(#geoclip)')});/* the road from the gate: only inside the plate */
 return hide.length}
/* tankers: GPS reports, delta-encoded (x, y in 1e-5 degrees; t in seconds from depart, which is in minutes) */
var GRUN={},GROADS=[],GROADC=[],GDK=[];
function geoDecode(){GTG.runs.forEach(function(r){var x=0,y=0;r.path=[];r.ts=[];for(var i=0;i<r.t.length;i++){x+=r.x[i];y+=r.y[i];r.path.push([x/1e5,y/1e5]);r.ts.push(r.depart+r.t[i]/60)}GRUN[r.id+'/'+r.day+'/'+r.run]=r})}
function geoAt(r,t){var ts=r.ts,lo=0,hi=ts.length-1;while(hi-lo>1){var mid=(lo+hi)>>1;if(ts[mid]<=t)lo=mid;else hi=mid}
 var u=clamp((t-ts[lo])/((ts[hi]-ts[lo])||1),0,1),a=r.path[lo],b=r.path[hi];return {p:[a[0]+(b[0]-a[0])*u,a[1]+(b[1]-a[1])*u],lo:lo}}
function gcum(line){var d=[0];for(var i=1;i<line.length;i++)d.push(d[i-1]+Math.hypot((line[i][0]-line[i-1][0])*0.56,line[i][1]-line[i-1][1]));return d}
function gAlong(g,f){var s=f*g.tot,c=g.c,lo=0,hi=c.length-1;while(hi-lo>1){var mid=(lo+hi)>>1;if(c[mid]<=s)lo=mid;else hi=mid}
 var u=clamp((s-c[lo])/((c[hi]-c[lo])||1),0,1),a=g.path[lo],b=g.path[hi];return [a[0]+(b[0]-a[0])*u,a[1]+(b[1]-a[1])*u]}
/* cut a line (with its times) to the parts outside the drawing's footprint */
function glb(a,b,B){var t0=0,t1=1,dx=b[0]-a[0],dy=b[1]-a[1],P=[-dx,dx,-dy,dy],Q=[a[0]-B[0],B[2]-a[0],a[1]-B[1],B[3]-a[1]];
 for(var i=0;i<4;i++){if(P[i]===0){if(Q[i]<0)return null}else{var r=Q[i]/P[i];if(P[i]<0){if(r>t1)return null;if(r>t0)t0=r}else{if(r<t0)return null;if(r<t1)t1=r}}}return [t0,t1]}
function gclip(path,ts){var W=path.map(gw),B=GEOFOOT,out=[],cur=null;
 function add(p,t){if(!cur){cur={path:[],ts:[]};out.push(cur)}cur.path.push(p);cur.ts.push(t)}
 function pt(i,u){var a=path[i],b=path[i+1];return [a[0]+(b[0]-a[0])*u,a[1]+(b[1]-a[1])*u]}
 function tt(i,u){return ts?ts[i]+(ts[i+1]-ts[i])*u:0}
 for(var i=0;i<path.length-1;i++){var r=glb(W[i],W[i+1],B);
  if(!r){add(path[i],tt(i,0));continue}
  if(r[0]>0){add(path[i],tt(i,0));add(pt(i,r[0]),tt(i,r[0]))}
  cur=null;if(r[1]<1)add(pt(i,r[1]),tt(i,r[1]))}
 var n=path.length-1,w=W[n];if(n>=0&&!(w[0]>=B[0]&&w[0]<=B[2]&&w[1]>=B[1]&&w[1]<=B[3]))add(path[n],ts?ts[n]:0);
 return out.filter(function(x){return x.path.length>1})}
function geoClipOf(o){if(!o.__c)o.__c=gclip(o.path,o.ts);return o.__c}
function geoStatic(){GROADS=Object.keys(GR).map(function(k){return {path:GR[k].line,key:k}});GROADC=[];
 GROADS.forEach(function(r){gclip(r.path,null).forEach(function(x){GROADC.push({path:x.path,key:r.key})})});
 GDK=(window.GEO_OUTLINE||[]).filter(function(o){return o.c==='DNK'}).map(function(o){return o.r})}
/* trucks: the simulator's current truck list on the real roads; an export truck takes its exit (else the four exits in turn) */
var GTDEST={},GTDREF=null,GTRC={};
function geoTruckDest(){if(GTDREF===TRUCKS)return;GTDREF=TRUCKS;GTDEST={};var n=0;
 TRUCKS.forEach(function(k){GTDEST[k.id]=k.dest==='importer'?((GMA&&GMA.exitOf&&GMA.exitOf[k.id])||GEXITS[n++%4]):k.dest})}
/* an export truck drives to its exit in the road's own time (route minutes x 1.2, as the other trucks), then counts as abroad until its arrive */
function geoTruck(k){var d=GTDEST[k.id],key=k.id+'|'+d+'|'+k.depart+'|'+k.arrive,g=GTRC[key];if(g)return g;var R0=GR['truck_'+d];if(!R0)return null;
 var c=gcum(R0.line),tot=c[c.length-1]||1,du=k.dest==='importer'?Math.max(1,Math.round(R0.min*1.2)):(k.arrive-k.depart)||1;
 return GTRC[key]={id:k.id,path:R0.line,c:c,tot:tot,du:du,ab:k.dest==='importer',ts:c.map(function(v){return k.depart+v/tot*du}),color:GC[(GPL[d]||{}).party]||GC.log,cc:GCC[(GPL[d]||{}).party]||GCC.log}}
/* the deck.gl layers, drawn inside the map's own canvas (interleaved), so always under the drawing */
var GLK='',GLTK=[],GLTR=[];
function geoLayers(t,s){if(!GEO_ON||!GEOOV)return;var clip=GEO_O>0,near=GEOMAP.getZoom()>=7.9,hd=[],pg=[],th=[],v={tk:[],tr:[],ab:[]},runs=[],trs=[],tg=[],tkr=[];
 s.tk.on.forEach(function(i){var k=SIM.tankers[i],r=GRUN[k.id+'/'+k.day+'/'+k.run];if(!r)return;v.tk.push(k.id);runs.push(r);tkr.push(r);var a=geoAt(r,t);
  if(!clip||!inFoot(a.p)){hd.push(a.p);/* at the customers stop the farm side stays quiet: no tanker tags */if(!GEOEL.classList.contains('geocust'))tg.push({id:'tk'+k.id,p:a.p,h:'<b>'+esc(k.id)+'</b>'})}if(near)for(var j=0;j<=a.lo;j++)if(!clip||!inFoot(r.path[j]))pg.push(r.path[j])});
 geoTruckDest();
 var red={},amb={},rk='',abr=0,aba=[];/* Stage 3: a truck that carries recalled lots (truckTag's red) has a red head and a red trail */
 /* Stage 4: one that carries the followed lot (truckTag's amb) an amber head and trail; red wins when it carries both (rp > 0, whichever its tag shows) */
 s.tr.on.forEach(function(i){var k=TRUCKS[i],g=geoTruck(k);if(!g)return;var x=truckTag(k,t,false,1),isR=x.rp>0,isA=x.amb&&!isR;
  if(g.ab&&t>=k.depart+g.du){v.ab.push(k.id);if(isR)abr++;if(x.amb)aba.push(k.id);/* abroad: counted in the export card (recalled lots; the followed lot) */return}
  v.tr.push(k.id);trs.push(g);var p=gAlong(g,clamp((t-k.depart)/g.du,0,1));if(isR){red[k.id]=1;rk+=k.id+','}else if(isA){amb[k.id]=1;rk+='a'+k.id+','}
  if(!clip||!inFoot(p)){th.push({p:p,color:isR?GCRED:(isA?GCAMB:g.color)});tg.push({id:'tr'+k.id,p:p,h:x.h,amb:x.amb,red:x.red})}});
 GTRRED=red;GTRAMB=amb;GABA=aba;
 miTags(tg,t);// MAP INFO hook
 GEOV=v;setK('geoabroad',String(v.ab.length));setK('geoabrec',String(abr));if(GABREC&&GABREC.__n!==abr){GABREC.__n=abr;GABREC.style.display=abr?'':'none'}
 setK('geoabamb',String(aba.length));if(GABAMB&&GABAMB.__n!==aba.length){GABAMB.__n=aba.length;GABAMB.style.display=aba.length?'':'none'}geoCullIf();geoTags(tg);geoTkCard(t,tkr);var key=v.tk.join()+'|'+v.tr.join()+'|'+clip+'|'+TL;
 if(key!==GLK){GLK=key;GLTK=[];GLTR=[];
  runs.forEach(function(r){if(clip)Array.prototype.push.apply(GLTK,geoClipOf(r));else GLTK.push(r)});
  trs.forEach(function(g){if(clip)geoClipOf(g).forEach(function(x){GLTR.push({id:g.id,path:x.path,ts:x.ts,color:g.color})});else GLTR.push(g)})}
 var oa=Math.round(255*(1-Math.max(0,GEO_O))),tr=geoTrace(clip),cols=GEO_O>=1||GEOMAP.getZoom()>=9?[]:GACOL;/* Stage 4: the columns are for the country: from zoom 9 (a customer seen close, as the notice shows it) they would tower over the card */
 GEOOV.setProps({layers:geoDesign([
  new deck.PolygonLayer({id:'geo-dk',data:GDK,getPolygon:function(d){return d},filled:true,stroked:true,getFillColor:[15,108,189,14],getLineColor:[15,108,189,120],getLineWidth:1.5,lineWidthUnits:'pixels'}),
  new deck.PathLayer({id:'geo-roads',data:clip?GROADC:GROADS,getPath:function(d){return d.path},getColor:GC.road,getWidth:2,widthUnits:'pixels',capRounded:true,jointRounded:true}),
  /* Stage 3: the lit rounds' real roads, red (the alarm farm's round) or amber (the followed lot's rounds), when the drawing lights simrt_* */
  new deck.PathLayer({id:'geo-trace',data:tr.roads,getPath:function(d){return d.path},getColor:function(d){return d.color},getWidth:5,widthUnits:'pixels',capRounded:true,jointRounded:true,updateTriggers:{getColor:tr.key}}),
  new deck.TripsLayer({id:'geo-trucks',data:GLTR,getPath:function(d){return d.path},getTimestamps:function(d){return d.ts},getColor:function(d){return GTRRED[d.id]?GCRED:(GTRAMB[d.id]?GCAMB:d.color)},currentTime:t,trailLength:22,fadeTrail:true,widthMinPixels:5,capRounded:true,jointRounded:true,updateTriggers:{getColor:rk}}),
  new deck.TripsLayer({id:'geo-tankers',data:GLTK,getPath:function(d){return d.path},getTimestamps:function(d){return d.ts},getColor:GC.farm,currentTime:t,trailLength:28,fadeTrail:true,widthMinPixels:5,capRounded:true,jointRounded:true}),
  new deck.ScatterplotLayer({id:'geo-pings',data:pg,getPosition:function(d){return d},radiusUnits:'pixels',getRadius:2.6,getFillColor:GC.log.concat(210)}),
  new deck.ScatterplotLayer({id:'geo-heads',data:hd,getPosition:function(d){return d},radiusUnits:'pixels',getRadius:7,getFillColor:GC.log,stroked:true,lineWidthUnits:'pixels',getLineWidth:2,getLineColor:GC.edge}),
  new deck.ScatterplotLayer({id:'geo-truckheads',data:th,getPosition:function(d){return d.p},radiusUnits:'pixels',getRadius:6,getFillColor:function(d){return d.color},stroked:true,lineWidthUnits:'pixels',getLineWidth:2,getLineColor:GC.edge}),
  /* Stage 3: orange columns (as on the Denmark map), height in proportion to the packs of the red line at that place; none where the value is 0 */
  new deck.ColumnLayer({id:'geo-cols',data:cols,getPosition:function(d){return d.p},diskResolution:28,radius:GCOLR,extruded:true,getElevation:function(d){return d.v*GCOLK},
   getFillColor:GC.acc.concat(215),material:{ambient:0.6,diffuse:0.6,shininess:20},updateTriggers:{getElevation:GAKEY}}),
  new deck.ScatterplotLayer({id:'geo-places',data:GP.places,pickable:true,onClick:function(i){if(i&&i.object&&i.object.type==='dairy'&&GEO_O<.5){geoPlate();return true}},
   getPosition:function(p){return [p.lon,p.lat]},radiusUnits:'pixels',getRadius:function(p){return p.type==='farm'?(tr.farms[p.id]?8:5):p.type==='dairy'?11:p.type==='exit'?6:8},
   getFillColor:function(p){return p.type==='dairy'?GC.coop.concat(oa):tr.farms[p.id]||GC[p.party]||GC.log},stroked:true,lineWidthUnits:'pixels',getLineWidth:function(p){return tr.farms[p.id]?2.5:1.5},
   getLineColor:function(p){return p.type==='dairy'?GC.edge.concat(oa):GC.edge},updateTriggers:{getFillColor:oa+tr.key,getLineColor:oa,getRadius:tr.key,getLineWidth:tr.key}})],t,s)})}
/* === MAP DESIGN START === look "C, badges" (data/map-icons.js). Switches read once: look=C|0, cards=light|strong|today, bg=calm|today, key=1|0.
   Only the map layer: the layer list goes through geoDesign(layers,t,s) where geoLayers hands it to the overlay. look=0 or ground=drawn: nothing here runs. */
var QD=new URLSearchParams(location.search),DLOOK=GEO_WANT&&QD.get('look')!=='0'&&!!window.MAPICONS,DCARDS=['light','strong','today'].indexOf(QD.get('cards'))>=0?QD.get('cards'):'light',DBG=QD.get('bg')!=='today',DKEY=QD.get('key')!=='0';
if(DLOOK)document.body.classList.add('geolookC','geocards-'+DCARDS);
var DICN={},DDIR={},DINIT=false,DKEYEL=null,DWARN=false,DTAGC={};
function dhex(a){return '#'+a.map(function(v){return (v<16?'0':'')+v.toString(16)}).join('').toUpperCase()}
/* one SVG data URL per type, state, colour and direction (2x raster, as the sample sheet) */
function twIconErr(e){if(!window.__twLeaving)console.error('deck: '+((e&&e.error&&e.error.message)||(e&&e.message)||e))}
function dicn(type,st,color,flip){var id='C|'+type+'|'+st+'|'+(color||'')+'|'+(flip?1:0);if(DICN[id])return DICN[id];var z=MAPICONS.size('C',type);
 return DICN[id]={url:'data:image/svg+xml;charset=utf-8,'+encodeURIComponent(MAPICONS.icon('C',type,st,color,flip,2)),width:z.w*2,height:z.h*2,id:id}}
function dType(p){if(p.type==='farm')return 'farm';if(p.type==='dairy')return 'dairy';
 if(p.type==='lab')return 'lab';// MAP INFO hook
 if(p.type==='exit'){var ex=GP.exits.filter(function(e){return e.id===p.id})[0];return ex&&/ferry|sea/.test(ex.mode)?'exitship':'exit'}
 return {ret:'retail',wh:'logistics',log:'logistics',mfr:'manufacturer'}[p.party]||'logistics'}
/* what the dot colour meant: red = the alarm touched it, amber = the followed lot (red wins) */
function dState(p){var id=p.id;
 if(p.type==='farm'){var h=GTR.hex[id];return h?(h===RED?'lit':'follow'):'normal'}
 if(p.type==='dairy'){if(GAPD&&GAPD.classList.contains('on'))return 'lit';return GFOL.dairy&&GFOL.dairy.classList.contains('on')?'follow':'normal'}
 if(GAV&&GAV[id]>0)return 'lit';var f=GFOL[id];return f&&f.classList.contains('on')?'follow':'normal'}
/* sizes in px (icon height): country stops / farms stop; 66 farms crowd the map, so a farm is small unless the alarm (red) or a followed lot (amber) marks it */
function dPx(k,st){var fs=GEOEL.classList.contains('geofst'),hi=st==='lit'||st==='follow';return k==='farm'?(fs?(hi?24:20):(hi?20:16)):k==='dairy'?(fs?52:40):k==='veh'?(fs?44:34)*40/64:30}
/* direction of travel: west = mirrored; standing still keeps the last direction */
function dFlip(id,dx){if(Math.abs(dx)>1e-6)DDIR[id]=dx<0;return !!DDIR[id]}
/* the calmer background, as the sample sheet (applyBg), applied once after the style has loaded */
function dBgRule(l){var id=l.id.toLowerCase(),t=l.type;
 if(t==='background')return['color','background-color','#EEF3F7'];
 if(t==='raster')return['mul','raster-opacity',.5];
 if(t==='fill'){if(/^water/.test(id)&&!/way/.test(id))return['color','fill-color','#DCE8F2'];if(/building/.test(id))return['mul','fill-opacity',.3];if(/landuse|landcover|park|wood|grass|forest|scrub|vegetation|pitch|sand|cemetery|residential|farm|garden|golf/.test(id))return['mul','fill-opacity',.45]}
 if(t==='fill-extrusion'&&/building/.test(id))return['mul','fill-extrusion-opacity',.3];
 if(t==='line'&&/minor|service|path|track|pedestrian|street|footway|cycleway/.test(id)&&!/rail/.test(id))return['mul','line-opacity',.4];
 return null}
/* multiply a paint value by f; a zoom expression (interpolate or step) keeps "zoom" at its top level, so its output values are scaled instead */
function dMul(o,f){if(o===undefined||o===null)return f;if(typeof o==='number')return o*f;
 if(Array.isArray(o)&&o[0]==='interpolate'){return o.map(function(x,i){return i>=4&&i%2===0?dMul(x,f):x})}
 if(Array.isArray(o)&&o[0]==='step'){return o.map(function(x,i){return i===2||(i>=4&&i%2===0)?dMul(x,f):x})}
 return ['*',f,o]}
function dCalm(){GEOMAP.getStyle().layers.forEach(function(l){try{var r=dBgRule(l);if(!r)return;if(r[0]==='color')GEOMAP.setPaintProperty(l.id,r[1],r[2]);
  else GEOMAP.setPaintProperty(l.id,r[1],dMul(GEOMAP.getPaintProperty(l.id,r[1]),r[2]))}catch(e){}})}
function dKeyBuild(){var K=[['farm','Farm'],['tanker','Milk tanker'],['dairy','Dairy'],['truck','Delivery truck'],['retail','Retailer distribution centre'],['logistics','Wholesaler warehouse'],['manufacturer','Food manufacturer'],['exit','Way out of the country']],h='';
 K.forEach(function(k){var t=k[0],z=MAPICONS.size('C',t),w=(t==='tanker'||t==='truck')?36:26,ic=MAPICONS.icon('C',t,'normal',t==='truck'?dhex(GC.ret):undefined).replace(/ width="[\d.]+" height="[\d.]+"/,' width="'+w+'" height="'+(w*z.h/z.w)+'"');
  h+='<div><span class="ki">'+ic+'</span>'+k[1]+'</div>'});
 DKEYEL=document.createElement('div');DKEYEL.id='geokey';DKEYEL.innerHTML=h;stage.appendChild(DKEYEL)}
/* the key sits in the first corner where it covers no card, place, tag, clock, switch or control; none free: hidden. Checked about 4 times a second. */
var DKT=0,DKPOS='';
function dKeyPlace(){var now=performance.now();if(now-DKT<250)return;DKT=now;if(GEO_O>=.5)return;
 var m=GEOEL.getBoundingClientRect(),dr=stage.classList.contains('simdr')?DRW:0,bad=[];
 miKeep(bad);// MAP INFO hook
 [].forEach.call(GEOEL.querySelectorAll('.geolb'),function(e){if(e.classList.contains('geooff'))return;var r=(e.firstChild||e).getBoundingClientRect();if(r.width>1)bad.push(r)});
 [].forEach.call(GEOEL.querySelectorAll('.geotag'),function(e){var r=e.getBoundingClientRect();if(r.width>1&&e.style.visibility!=='hidden')bad.push(r)});
 [GTKC&&GTKC.classList.contains('on')?GTKC:null,$('simrclock'),$('geonote'),GEOSW,GEOEL.querySelector('.maplibregl-ctrl-bottom-right')].forEach(function(e){if(!e)return;var r=e.getBoundingClientRect();if(r.width>1&&getComputedStyle(e).display!=='none')bad.push(r)});
 GP.places.forEach(function(p){var q=GEOMAP.project([p.lon,p.lat]);bad.push({left:m.left+q.x-22,right:m.left+q.x+22,top:m.top+q.y-22,bottom:m.top+q.y+22})});
 var pick=null,lay=['','wide','col'];
 lay.some(function(l){DKEYEL.classList.toggle('wide',l==='wide');DKEYEL.classList.toggle('col',l==='col');var w=DKEYEL.offsetWidth,h=DKEYEL.offsetHeight;if(!w)return false;
  var C=[['tl',10,TOPI+10],['bl',10,m.height-BOT-h-44],['tr',m.width-dr-w-10,TOPI+10],['br',m.width-dr-w-10,m.height-BOT-h-34],['bc',(m.width-dr-w)/2,m.height-BOT-h-10],['tc',(m.width-dr-w)/2,TOPI+10],['ml',10,(TOPI+m.height-BOT-h)/2],['mr',m.width-dr-w-10,(TOPI+m.height-BOT-h)/2]];
  return C.some(function(c){var r={left:m.left+c[1]-4,top:m.top+c[2]-4,right:m.left+c[1]+w+4,bottom:m.top+c[2]+h+4};if(c[2]<TOPI||c[2]+h>m.height-BOT)return false;
   var ok=!bad.some(function(b){return r.left<b.right&&r.right>b.left&&r.top<b.bottom&&r.bottom>b.top});if(ok)pick=[l+c[0],c[1],c[2],l];return ok})});
 var k=pick?pick[0]:'none';if(k===DKPOS)return;DKPOS=k;DKEYEL.style.visibility=pick?'':'hidden';if(pick){DKEYEL.classList.toggle('wide',pick[3]==='wide');DKEYEL.classList.toggle('col',pick[3]==='col');DKEYEL.style.left=pick[1]+'px';DKEYEL.style.top=pick[2]+'px'}}
function dInit(){if(DINIT||!GLBL.dairy)return;DINIT=true;
 var pc={dairy:GC.coop,dc:GCC.ret,wh:GCC.wh,cg:GCC.mfr,x_uk:GCC.log,x_de:GCC.log,x_se:GCC.log,x_gulf:GCC.log};
 Object.keys(pc).forEach(function(id){if(GLBL[id])GLBL[id].style.setProperty('--pc',dhex(pc[id]))});
 GLBL.wh.classList.add('geodwh');GLBL.dc.classList.add('geodc');
 if(GCARD.exp)GCARD.exp.style.setProperty('--pc',dhex(GCC.log));if(GCARD.farm)GCARD.farm.style.setProperty('--pc',dhex(GCC.farm));
 document.body.style.setProperty('--geofarmbadge','url("'+dicn('farm','normal').url+'")');
 if(DBG)try{dCalm()}catch(e){}
 if(DKEY)dKeyBuild()}
function geoDesign(L,t,s){if(!DLOOK||!GEOMAP||!GEOEL)return L;
 try{dInit();var clip=GEO_O>0,out=[],pl=[],dy=[],tk=[],tr=[],sk='';
  if(DKEYEL){DKEYEL.classList.toggle('on',GEO_O<.5);dKeyPlace()}
  L.forEach(function(l){var id=l.id;if(id==='geo-heads'||id==='geo-truckheads'||id==='geo-places')return;
   if(id==='geo-pings')out.push(l.clone({getFillColor:GC.farm.concat(210)}));/* one colour per flow: the tanker's trail, head and GPS points are all green */
   else if(id==='geo-dk'&&DBG)out.push(l.clone({getFillColor:[15,108,189,5],getLineColor:[15,108,189,55],getLineWidth:1}));
   else if(id==='geo-roads'&&DBG)out.push(l.clone({getColor:[203,213,228],getWidth:1.5}));
   else out.push(l)});
  GP.places.forEach(function(p){var d={p:[p.lon,p.lat],ty:dType(p),st:dState(p),k:p.type==='farm'?'farm':p.type==='dairy'?'dairy':'cust',id:p.id};sk+=d.ty+d.st+',';(p.type==='dairy'?dy:pl).push(d)});
  s.tk.on.forEach(function(i){var k=SIM.tankers[i],r=GRUN[k.id+'/'+k.day+'/'+k.run];if(!r)return;var a=geoAt(r,t);if(clip&&inFoot(a.p))return;
   tk.push({p:a.p,f:dFlip('tk'+k.id,geoAt(r,t+0.4).p[0]-geoAt(r,t-0.4).p[0])})});
  geoTruckDest();
  DTAGC={};
  s.tr.on.forEach(function(i){var k=TRUCKS[i],g=geoTruck(k);if(!g)return;if(g.ab&&t>=k.depart+g.du)return;var f=clamp((t-k.depart)/g.du,0,1),p=gAlong(g,f);if(clip&&inFoot(p))return;
   DTAGC['tr'+k.id]=g.color;tr.push({p:p,f:dFlip('tr'+k.id,gAlong(g,clamp(f+.006,0,1))[0]-gAlong(g,clamp(f-.006,0,1))[0]),st:GTRRED[k.id]?'recall':GTRAMB[k.id]?'follow':'normal',col:dhex(g.color)})});
  for(var gi in GTAGO){var tc=gi.indexOf('tk')===0?GC.farm:DTAGC[gi];if(tc)GTAGO[gi].el.style.setProperty('--c',dhex(tc.map(function(v){return Math.round(v*.78)})))}/* the tag's colour is its vehicle's colour (a little darker, for the text) */
  var szk=GEOEL.classList.contains('geofst')?'f':'c',base={sizeUnits:'pixels',billboard:true,parameters:{depthTest:false},onIconError:twIconErr};
  out.push(new deck.IconLayer(Object.assign({id:'geo-places',data:pl,getPosition:function(d){return d.p},getIcon:function(d){return dicn(d.ty,d.st)},getSize:function(d){return dPx(d.k,d.st)},updateTriggers:{getIcon:sk,getSize:szk+sk}},base)));
  /* the dairy badge fades exactly as the dairy dot did when the drawing appears */
  out.push(new deck.IconLayer(Object.assign({id:'geo-dairy',data:dy,pickable:true,opacity:clamp(1-Math.max(0,GEO_O),0,1),visible:GEO_O<1,onClick:function(i){if(i&&i.object&&GEO_O<.5){geoPlate();return true}},
   getPosition:function(d){return d.p},getIcon:function(d){return dicn(d.ty,d.st)},getSize:function(d){return dPx(d.k)},updateTriggers:{getIcon:sk,getSize:szk}},base)));
  out.push(new deck.IconLayer(Object.assign({id:'geo-tankers-icons',data:tk,getPosition:function(d){return d.p},getIcon:function(d){return dicn('tanker','normal',null,d.f)},getSize:function(){return dPx('veh')},updateTriggers:{getSize:szk}},base)));
  out.push(new deck.IconLayer(Object.assign({id:'geo-trucks-icons',data:tr,getPosition:function(d){return d.p},getIcon:function(d){return dicn('truck',d.st,d.col,d.f)},getSize:function(){return dPx('veh')},updateTriggers:{getSize:szk}},base)));
  return miLayers(out,t,s)/* MAP INFO hook */}catch(e){if(!DWARN){DWARN=true;if(window.console)console.warn('map design: '+e.message)}return L}}
/* === MAP DESIGN END === */
// === MAP INFO START ===
/* Click info cards, the contract laboratory, the sample courier and the lab reports, from data/map-info.js (window.MAPINFO, alarm A's world).
   Look C on the map ground only: with look=0, ground=drawn or without MAPINFO nothing here runs and every hook does nothing.
   Hooks, each marked MAP INFO hook: geoAttach -> miInit; geoLayers -> miTags (the courier's tag); the return of geoDesign -> miLayers (layers, the card, the dairy's
   report line); dType -> 'lab'; geoCull, geoKeepOut and dKeyPlace -> miKeep (the open card is placed first: labels, tags and the colour key give way to it);
   the page's key handler -> miEsc (Escape closes the card first).
   URL: info=<id> opens that card at load: a farm (F-0388), dc, wh, cg, importer, x_uk, x_de, x_se, x_gulf, lab, a tanker on the road (T-1053) or a truck (TR-...). */
var MI=window.MAPINFO||null,MI_ON=!!(MI&&MI.info&&DLOOK),MILAB=(MI&&MI.labs&&MI.labs[0])||null,MITEAL=[15,23,32],MITEALH='#0F1720',MICARDH='#0F9AA8';/* the lab on the map in the White Tile ink; MICARDH: the lab's card accent, as before */
var MIBOX=null,MICARD=null,MISEL=null,MIKEY='',MIPOS=null,MIPC=0,MIDOWN=null,MIREP=null,MILBL=null,MIKEYOK=false,MIWARN=false,MITK={},MIHP=[],MIFIRST=null,MIGC=null;
function miWarn(e){if(!MIWARN){MIWARN=true;if(window.console)console.warn('map info: '+(e&&e.message))}}
/* the data is alarm A's world: with another alarm, nothing from the first positive report on */
function miCut(){if(ALM===((MI.meta||{}).scenario||'A'))return Infinity;if(MIFIRST===null){MIFIRST=Infinity;(MI.reports||[]).forEach(function(r){if(r.positives>0&&r.t<MIFIRST)MIFIRST=r.t})}return MIFIRST}
function miCouriers(){var c=miCut();return (MI.courier||[]).filter(function(r){return r.depart<c})}
/* the reports grouped by the minute they reach the dairy; a corrected report (v2) only confirms an earlier positive */
function miGroups(){var c=miCut();if(MIGC&&MIGC.c===c)return MIGC.g;var g=[],m={};
 (MI.reports||[]).forEach(function(r){if(r.t>=c)return;var x=m[r.t];if(!x){x=m[r.t]={t:r.t,samples:0,swab:0,product:0,pos:[],conf:0};g.push(x)}
  if(r.corrected){x.conf+=(r.positive||[]).length||1;return}x.samples+=r.samples||0;x.swab+=(r.kinds&&r.kinds.swab)||0;x.product+=(r.kinds&&r.kinds.product)||0;(r.positive||[]).forEach(function(p){x.pos.push(p)})});
 g.sort(function(a,b){return a.t-b.t});MIGC={c:c,g:g};return g}
function miEq(e){var m=/^(SL|GR)-(\d+)$/.exec(e||'');return m?(m[1]==='SL'?'slicer ':'grater ')+m[2]:String(e||'')}
function miBad(x){return x.pos.length>0||x.conf>0}
function miSum(x){var cf=x.conf?(x.samples?'; ':'')+'earlier positive confirmed':'';if(!x.pos.length)return (x.samples?x.samples+' sample'+(x.samples===1?'':'s')+', all negative':'')+cf;
 var n=x.pos.length,k=x.swab>=x.product?'swab':'product sample',eq={};x.pos.forEach(function(p){eq[miEq(p.equipment)]=1});
 return n+' '+k+(n===1?'':'s')+' positive, '+Object.keys(eq).join(', ')+cf}
/* a gentle curve between two places (k: bend, + or -), the point at u from 0 to 1 */
function miCurve(a,b,k,u){var dx=(b[0]-a[0])*0.57,dy=b[1]-a[1],c=[(a[0]+b[0])/2-dy/0.57*k,(a[1]+b[1])/2+dx*k],v=1-u;return [v*v*a[0]+2*v*u*c[0]+u*u*b[0],v*v*a[1]+2*v*u*c[1]+u*u*b[1]]}
/* a report shows for about 90 simulated minutes, longer at high speed so that it lasts 1.5 s on screen */
function miDur(){return Math.max(90,(spd||60)*1.5)}
function miArcs(t){var a=[MILAB.lon,MILAB.lat],b=[GPL.dairy.lon,GPL.dairy.lat],dash=[],dots=[],D=miDur();
 miGroups().forEach(function(x){if(t<x.t||t>=x.t+D)return;var u=(t-x.t)/D,i;
  for(i=0;i<36;i+=2)dash.push([miCurve(a,b,.22,i/36),miCurve(a,b,.22,(i+1)/36)]);
  dots.push({p:miCurve(a,b,.22,Math.min(1,u/.6)),r:6,fill:MITEAL.concat(255),line:[255,255,255,255],lw:2});
  if(u>.5){var v=(u-.5)/.5;dots.push({p:b,r:12+26*v,fill:MITEAL.concat(0),line:MITEAL.concat(Math.round(220*(1-v))),lw:3})}});
 return {dash:dash,dots:dots}}
/* the courier van, dairy to lab, between depart and arrive (the other bend of the report's curve) */
function miVans(t,clip){var a=[GPL.dairy.lon,GPL.dairy.lat],b=[MILAB.lon,MILAB.lat],v=[];
 miCouriers().forEach(function(c){if(t<c.depart||t>=c.arrive)return;var u=(t-c.depart)/((c.arrive-c.depart)||1),p=miCurve(a,b,-.12,u);if(clip&&inFoot(p))return;
  var q=miCurve(a,b,-.12,Math.min(1,u+.01)),r=miCurve(a,b,-.12,Math.max(0,u-.01));v.push({id:'mi'+c.id,p:p,f:dFlip('mi'+c.id,q[0]-r[0]),c:c})});return v}
function miVanTag(c){var n=c.counts||{},b=[];if(n.swab)b.push('<b>'+n.swab+'</b> swab'+(n.swab===1?'':'s'));if(n.product)b.push('<b>'+n.product+'</b> pack'+(n.product===1?'':'s'));
 return (c.priority==='urgent'?'urgent samples: ':'samples: ')+b.join(', ')}
/* hook in geoLayers: the courier's tag joins the vehicle tags (same rules: detail level, not at the fastest speed, never over a card) */
function miTags(tg,t){if(!MI_ON||!MILAB||!GPL.dairy)return;try{miVans(t,GEO_O>0).forEach(function(v){tg.push({id:v.id,p:v.p,h:miVanTag(v.c)})})}catch(e){miWarn(e)}}
/* hook in geoKeepOut, geoCull and dKeyPlace: the open card is a box the others keep clear of */
function miKeep(list){if(MICARD&&MISEL&&MICARD.style.visibility==='visible'){var r=MICARD.getBoundingClientRect();if(r.width>1)list.push(r)}}
/* what was clicked */
function miTruck(id){for(var i=0;i<TRUCKS.length;i++)if(TRUCKS[i].id===id)return TRUCKS[i];return null}
function miKind(id){if(!id)return null;if(id==='lab')return MILAB?'lab':null;if(id==='importer')return 'exp';var p=GPL[id];
 if(p)return p.type==='farm'?'farm':p.type==='exit'?'exit':p.type==='customer'?'cust':null;if(MITK[id])return 'tanker';return miTruck(id)?'truck':null}
function miName(x){return x==='x_de'?'Padborg border':((GPL[x]||{}).name||x)}
/* where the card belongs; a vehicle: null once its run is over (a tanker: once unloaded) */
function miLL(sel,t){var k=sel.kind,id=sel.id;if(k==='lab')return [MILAB.lon,MILAB.lat];if(k==='exp')return GEXPAT;
 if(k==='tanker'){var r=GRUN[id],m=MITK[id];if(!r||!m||t<m.depart||t>=m.unloadEnd)return null;return t>=r.arrive?[GPL.dairy.lon,GPL.dairy.lat]:geoAt(r,t).p}
 if(k==='truck'){var tk=miTruck(id),g=tk&&geoTruck(tk);if(!g||t<tk.depart||t>=tk.depart+g.du)return null;return gAlong(g,clamp((t-tk.depart)/g.du,0,1))}
 var p=GPL[id];return p?[p.lon,p.lat]:null}
function miN1(x){x=+x||0;return x>=10?fmt(x):String(Math.round(x*10)/10)}
function miH(h){var m=Math.round(h*60),H=Math.floor(m/60),M=m%60;return H?H+' h'+(M?' '+M+' min':''):M+' min'}
function miRow(a,f){a=a||[];for(var i=0;i<a.length;i++)if(f(a[i]))return a[i];return null}
/* a farm's pickups today from the tanker GPS stops: the last one done, the next one, or a tanker pumping now */
function miPickups(id,t){var d0=(dayOf(t)+7)*1440,o={last:null,next:null,now:null};
 GTG.runs.forEach(function(r){r.stops.forEach(function(s){if(s.farm!==id||s.arr<d0||s.arr>=d0+1440)return;var x={arr:s.arr,dep:s.dep,tk:r.id,l:s.litres};
  if(s.dep<=t){if(!o.last||s.dep>o.last.dep)o.last=x}else if(s.arr>t){if(!o.next||s.arr<o.next.arr)o.next=x}else o.now=x})});return o}
/* the card's words: a title, a line under it, 3 to 6 short lines */
function miCard(sel,t){var k=sel.kind,id=sel.id,I=MI.info[id]||{},L=[],ti=Math.floor(t),tt='',sb='',pc=MICARDH,gr='';
 if(k==='farm'){var fp=GPL[id];tt=I.name||('Member farm '+id);sb=I.town||fp.town;pc=dhex(GCC.farm);
  if(I.cows)L.push('<b>'+fmt(I.cows)+'</b> cows · <b>'+fmt(I.litresPerDay)+'</b> L of milk a day');
  L.push('Milk collected every second day');
  var pk=miPickups(id,t);if(pk.now)L.push('Tanker '+esc(pk.now.tk)+' collecting here now');if(pk.last)L.push('Last pickup today <b>'+hm(pk.last.dep)+'</b>, '+esc(pk.last.tk));
  if(pk.next)L.push('Next pickup today <b>'+hm(pk.next.arr)+'</b>, '+esc(pk.next.tk));if(!pk.now&&!pk.last&&!pk.next)L.push('No pickup today');
  var m=/about ([\d,]+) farms[^.]*/.exec(I.standsFor||'');L.push(m?'One map point for '+esc(m[0]):esc(String(I.standsFor||'').split('. ')[0]));
  gr='illustrative figures'}
 else if(k==='tanker'){var r=GRUN[id],mt=MITK[id],rd=GP.rounds.filter(function(x){return x.id===mt.route})[0];tt='Milk tanker '+r.id;sb=(rd?rd.label:mt.route)+' · run '+mt.run+' of the day';pc=dhex(GCC.farm);
  L.push('Farms: '+esc(r.stops.map(function(s){return s.farm}).join(', ')));
  if(t<r.arrive){var s=geoTkInfo(r,t);L.push('<b>'+fmt(s.ob)+'</b> L of milk on board');L.push(s.c===null?'Tank empty':'Milk at <b>'+s.c.toFixed(1)+' °C</b>')}
  else{L.push('At the dairy: <b>'+fmt(r.litres)+'</b> L to unload');if(isFinite(r.arriveTemp))L.push('Milk at <b>'+(+r.arriveTemp).toFixed(1)+' °C</b> on arrival')}
  L.push('Farm sample bottles on board: <b>'+r.stops.filter(function(s){return s.dep<=t}).length+'</b>');
  var ms=miRow(MI.milkSamples,function(x){return x[1]===r.id&&Math.abs(x[3]-r.arrive)<3});if(ms&&t>=ms[3])L.push(t>=ms[4]?'Intake test for antibiotics: <b>'+esc(ms[5])+'</b>':'Intake test for antibiotics running');
  var w=null;(MI.tankerWash||[]).forEach(function(x){if(x[1]===r.id&&x[4]<=t&&(!w||x[4]>w[4]))w=x});if(w)L.push('Tank last washed '+dtLab(w[3]))}
 else if(k==='truck'){var tk=miTruck(id),g=geoTruck(tk),dx=GTDEST[tk.id],dp=GPL[tk.dest],cw=CHW[tk.channel]||''; tt='Delivery truck '+tk.id;sb=cw.charAt(0).toUpperCase()+cw.slice(1);pc=dhex((g&&g.cc)||GCC.log);
  L.push(tk.dest==='importer'?'Export: leaves Denmark at '+esc(miName(dx)):'To '+esc(dp.name+', '+dp.town));
  L.push('<b>'+tk.pallets+'</b> pallets · <b>'+fmt(tk.packs||0)+'</b> packs');
  var nl=lotsOn(tk,ti);L.push('<b>'+nl+'</b> lot'+(nl===1?'':'s')+' on board');
  L.push('Left the dairy '+hm(tk.depart)+(tk.dest==='importer'?', at '+esc(miName(dx))+' '+hm(tk.depart+g.du):', due '+hm(tk.arrive)));
  var tg=truckTag(tk,t,false,1);if(tg.rp>0)L.push('<span class="mired">Recalled lots on board: '+Math.ceil(tg.rp/1200)+' pallet'+(Math.ceil(tg.rp/1200)===1?'':'s')+'</span>')}
 else if(k==='cust'||k==='exp'){var ba=I.beforeAlarm||I,kv={dc:'dcd',wh:'whd',cg:'cgd',importer:'impd'}[id];
  tt=I.name||'';sb=k==='exp'?'abroad, reached through four ways out':(I.town||'');pc=dhex(k==='exp'?GCC.log:(GCC[(GPL[id]||{}).party]||GCC.log));
  L.push((I.beforeAlarm?'Normal day: ':'A day: ')+'<b>'+miN1(ba.trucksPerDay)+'</b> truck'+(+ba.trucksPerDay===1?'':'s')+', <b>'+miN1(ba.palletsPerDay)+'</b> pallets');
  if(kv&&KVAL[kv]!=null)L.push('Packs delivered, last 24 h: <b>'+esc(KVAL[kv])+'</b>');
  if(I.roadKm!=null&&I.driveHours!=null)L.push('<b>'+fmt(I.roadKm)+'</b> km by road, about '+miH(I.driveHours)+' from the dairy');else if(I.roadDays)L.push('About '+I.roadDays+' days by road');
  if(k==='exp')L.push('Ways out: '+esc(GEXITS.map(miName).join(', ')))}
 else if(k==='exit'){tt=miName(id);sb='to '+(I.to||'')+' · '+(I.mode||'');pc=dhex(GCC.log);
  L.push('<b>'+miN1(I.palletsPerDay)+'</b> export pallets a day through here');
  if(I.totals)L.push('<b>'+I.totals.trucks+'</b> export truck'+(I.totals.trucks===1?'':'s')+' in '+I.totals.days+' days');
  gr='which way out a truck takes is a map assumption'}
 else if(k==='lab'){tt=MILAB.name;sb=MILAB.town;
  L.push('Tests '+esc((MILAB.tests||[]).join(', ')).replace(/^listeria/,'Listeria'));
  var way=0,ana=0,TA=I.turnaroundHours||{};
  miCouriers().forEach(function(c){var n=c.counts||{};if(t>=c.depart&&t<c.arrive)way+=(n.swab||0)+(n.product||0);
   else if(t>=c.arrive){if(n.swab&&t<c.depart+(TA.swab||45)*60)ana+=n.swab;if(n.product&&t<c.depart+(TA.product||48)*60)ana+=n.product}});
  L.push(way?'On the way now: <b>'+way+'</b> samples':'No samples on the way now');L.push('In analysis now: about <b>'+ana+'</b> samples');
  var nx=null,ls=null;miGroups().forEach(function(x){if(x.t>t&&!nx)nx=x;if(x.t<=t)ls=x});
  L.push(nx?'Next report due '+dtLab(nx.t):'No report due');
  if(ls)L.push('Last report '+dtLab(ls.t)+': '+(miBad(ls)?'<span class="mired">'+miSum(ls)+'</span>':miSum(ls)));
  if(TA.swab)L.push('A swab result usually takes about '+Math.round(TA.swab)+' h')}
 return {t:tt,s:sb,l:L,g:gr,pc:pc}}
/* the card next to its place: right, left, below, above (the last place first, so it does not jump about), clear of the place's label, inside the free area */
function miOwn(){var k=MISEL.kind,e=k==='lab'?MILBL:k==='exp'?GCARD.exp:(k==='cust'||k==='exit')?GLBL[MISEL.id]:null;if(!e)return null;var r=(e.firstChild||e).getBoundingClientRect();return r.width>1?r:null}
function miPlace(){if(window.TWIN&&TWIN.ly&&TWIN.ly.pills&&TWIN.ly.place){TWIN.ly.place();return}/* layout L (task L8b, only with layout=b and the map's icons): the card keeps off the badges */if(!MICARD)return;if(!MISEL||!MIPOS||GEO_O>=.5){if(MICARD.style.visibility!=='hidden')MICARD.style.visibility='hidden';return}
 var q=GEOMAP.project(MIPOS),r0=GEOEL.getBoundingClientRect(),rm=geoRoom(),L=rm.left-r0.left+6,R=rm.right-r0.left-6,Tp=rm.top-r0.top+TOPI+6,B=rm.bottom-r0.top-6,w=MICARD.offsetWidth,h=MICARD.offsetHeight;
 if(q.x<L-30||q.x>R+30||q.y<Tp-30||q.y>B+30){MICARD.style.visibility='hidden';return}
 var own=miOwn(),C=[[q.x+20,q.y-h/2],[q.x-20-w,q.y-h/2],[q.x-w/2,q.y+24],[q.x-w/2,q.y-24-h]],ord=[MIPC,0,1,2,3],pick=null,best=null;
 ord.some(function(ci){var x=clamp(C[ci][0],L,Math.max(L,R-w)),y=clamp(C[ci][1],Tp,Math.max(Tp,B-h)),r={left:r0.left+x,top:r0.top+y,right:r0.left+x+w,bottom:r0.top+y+h},px=r0.left+q.x,py=r0.top+q.y;
  var cov=px>r.left-10&&px<r.right+10&&py>r.top-10&&py<r.bottom+10;if(cov)return false;if(!best)best=[x,y,ci];if(own&&hit(r,[own]))return false;pick=[x,y,ci];return true});
 var p=pick||best||[clamp(C[0][0],L,Math.max(L,R-w)),clamp(C[0][1],Tp,Math.max(Tp,B-h)),0];MIPC=p[2];
 MICARD.style.transform='translate('+p[0].toFixed(1)+'px,'+p[1].toFixed(1)+'px)';MICARD.style.visibility='visible'}
/* every frame: the card follows, its words at most once a simulated minute; a vehicle's card closes at the end of its run */
function miUpdate(t){if(!MISEL){MIPOS=null;miPlace();return}
 if(miKind(MISEL.id)!==MISEL.kind){miClose(true);return}
 MIPOS=miLL(MISEL,t);if(!MIPOS&&(MISEL.kind==='tanker'||MISEL.kind==='truck')){miClose(true);return}
 var key=MISEL.id+'|'+Math.floor(t)+'|'+ALM+'|'+TL+'|'+FOL;if(key!==MIKEY){MIKEY=key;var c=miCard(MISEL,t);MICARD.setAttribute('data-mi',MISEL.id);MICARD.style.setProperty('--pc',c.pc);
  MICARD.innerHTML='<button class="mix" type="button" title="Close" aria-label="Close">&times;</button><h5>'+esc(c.t)+'</h5>'+(c.s?'<span class="mis">'+esc(c.s)+'</span>':'')+
   c.l.map(function(x){return '<span class="mil">'+x+'</span>'}).join('')+(c.g?'<span class="mig">'+esc(c.g)+'</span>':'')}
 miPlace()}
function miOpen(id,auto,quiet){if(!MI_ON||!MICARD)return false;var tid=id;
 if(/^T-\d+$/.test(id||'')){tid=null;SIM.tankers.forEach(function(k){if(k.id===id&&T>=k.depart&&T<k.unloadEnd)tid=k.id+'/'+k.day+'/'+k.run})}
 var kind=miKind(tid);if(!kind)return false;MISEL={id:tid,kind:kind,auto:!!auto};MIKEY='';MIPC=0;
 if(!quiet){dirty=true;textDue=true;render();render()}/* twice: the labels give way to the card once it is placed */return true}
function miClose(quiet){if(!MISEL)return;MISEL=null;MIPOS=null;MIKEY='';if(MICARD){MICARD.style.visibility='hidden';MICARD.innerHTML='';MICARD.removeAttribute('data-mi')}
 dirty=true;if(!quiet){textDue=true;render()}}
function miEsc(){if(!MISEL)return false;miClose();return true}/* hook in the page's key handler */
function miToggle(id){if(MISEL&&MISEL.id===id)miClose();else miOpen(id,false)}
/* a click on a place or vehicle (deck.gl picking); a drag of more than 5 px is not a click */
function miPick(info,ev){if(!info||!info.object)return false;var se=ev&&ev.srcEvent;
 if(se&&MIDOWN&&isFinite(se.clientX)&&Math.hypot(se.clientX-MIDOWN[0],se.clientY-MIDOWN[1])>5)return true;miToggle(info.object.id);return true}
/* zoomed in past zoom 10 with exactly one farm, customer, exit or the lab within 120 px of the free area's centre: its card opens by itself, and closes on zooming out */
function miAuto(){if(!MI_ON||!GEOMAP)return;var z=GEOMAP.getZoom();
 if(z<10.3||GEO_O>=.5){if(MISEL&&MISEL.auto)miClose();return}if(MISEL&&!MISEL.auto)return;
 var rm=geoRoom(),r0=GEOEL.getBoundingClientRect(),cx=(rm.left+rm.right)/2-r0.left,cy=(rm.top+TOPI+rm.bottom)/2-r0.top,near=[];
 MIHP.forEach(function(h){var q=GEOMAP.project(h.p);if(Math.hypot(q.x-cx,q.y-cy)<=120)near.push(h.id)});
 if(near.length===1){if(!MISEL||MISEL.id!==near[0])miOpen(near[0],true)}else if(MISEL&&MISEL.auto&&!near.length)miClose()}
/* the dairy card's line: the latest lab report of the last 24 h */
function miRepLine(t){if(!MIREP)return;var ls=null;miGroups().forEach(function(x){if(x.t<=t&&x.t>t-1440)ls=x});
 var h=ls?'Lab report '+(dayOf(ls.t)!==dayOf(t)?'yesterday ':'')+hm(ls.t)+': '+miSum(ls):'';MIREP.classList.toggle('mipos',!!ls&&miBad(ls));gSet(MIREP,h);
 /* the card already carries the alarm's source, today's way or the followed lot: seen from afar the report line gives way, so the card stays clear of the alarm clock */
 var busy=[GAL.src,GAL.tw,GFOL.dairy].some(function(e){return e&&e.classList.contains('on')});if(GLBL.dairy.classList.contains('mibusy')!==busy)GLBL.dairy.classList.toggle('mibusy',busy)}
function miKeyAdd(){if(MIKEYOK||!DKEYEL)return;MIKEYOK=true;
 function ic(ty,w,col){var z=MAPICONS.size('C',ty);return MAPICONS.icon('C',ty,'normal',col).replace(/ width="[\d.]+" height="[\d.]+"/,' width="'+w+'" height="'+(w*z.h/z.w)+'"')}
 DKEYEL.insertAdjacentHTML('beforeend','<div><span class="ki">'+ic('lab',26)+'</span>Laboratory</div><div><span class="ki">'+ic('truck',36,MITEALH)+'</span>Sample courier</div>');DKEYEL.classList.add('mikey');DKPOS=''}
/* Step 1: the dairy's card opens to the upper right; only when there it would reach a customer's card, the alarm clock or the end of the free area,
   and the upper left is clear, it opens to the upper left (as before). The labels are then culled again at once. */
function miDairySide(){var e=GLBL.dairy,b=e&&e.firstChild;if(!b||!GPL.dairy)return;var fl=false;
 if(GEOEL.classList.contains('geodet')&&!GEOEL.classList.contains('geofst')&&GEO_O<.5){var r0=GEOEL.getBoundingClientRect(),rm=geoRoom(),q=GEOMAP.project([GPL.dairy.lon,GPL.dairy.lat]),ax=r0.left+q.x+10,by=r0.top+q.y-4,w=b.offsetWidth,h=b.offsetHeight;
  var ob=[];['dc','wh','cg'].forEach(function(id){var x=GLBL[id];if(x&&x.firstChild){var r=x.firstChild.getBoundingClientRect();if(r.width>1)ob.push(r)}});var rc=$('simrclock');if(rc&&rc.style.display!=='none'){var c=rc.getBoundingClientRect();if(c.width>1)ob.push(c)}
  var R={left:ax,right:ax+w,top:by-h,bottom:by},Lf={left:ax-30-w,right:ax-30,top:by-h,bottom:by};
  fl=(R.right>rm.right-2||hit(R,ob))&&Lf.left>=rm.left&&!hit(Lf,ob)}
 if(e.classList.contains('miflip')!==fl){e.classList.toggle('miflip',fl);dirty=true;geoCull()}}
/* hook at the return of geoDesign: the lab, the courier, the report arcs, the click targets (invisible discs over the badges), then the card */
function miLayers(L,t,s){if(!MI_ON||!MIBOX||!GEOMAP)return L;
 try{var clip=GEO_O>0,out=L.slice(),szk=GEOEL.classList.contains('geofst')?'f':'c',base={sizeUnits:'pixels',billboard:true,parameters:{depthTest:false},onIconError:twIconErr},np={depthTest:false};
  miKeyAdd();miRepLine(t);miDairySide();
  var hv=[];s.tk.on.forEach(function(i){var k=SIM.tankers[i],key=k.id+'/'+k.day+'/'+k.run,r=GRUN[key];if(!r)return;var a=geoAt(r,t);if(clip&&inFoot(a.p))return;hv.push({id:key,p:a.p})});
  s.tr.on.forEach(function(i){var k=TRUCKS[i],g=geoTruck(k);if(!g||(g.ab&&t>=k.depart+g.du))return;var p=gAlong(g,clamp((t-k.depart)/g.du,0,1));if(clip&&inFoot(p))return;hv.push({id:k.id,p:p})});
  var at=out.map(function(l){return l.id}).indexOf('geo-places');if(at<0)at=out.length;
  if(MILAB){var rp=miArcs(t),vans=miVans(t,clip);
   out.splice(at,0,new deck.PathLayer({id:'mi-report',data:rp.dash,getPath:function(d){return d},getColor:MITEAL.concat(235),getWidth:3,widthUnits:'pixels',capRounded:true,parameters:np}),
    new deck.ScatterplotLayer({id:'mi-report-pulse',data:rp.dots,getPosition:function(d){return d.p},radiusUnits:'pixels',getRadius:function(d){return d.r},getFillColor:function(d){return d.fill},stroked:true,lineWidthUnits:'pixels',getLineWidth:function(d){return d.lw},getLineColor:function(d){return d.line},parameters:np}));
   if(MAPICONS.types.indexOf('lab')>=0)out.push(new deck.IconLayer(Object.assign({id:'mi-lab',data:[{p:[MILAB.lon,MILAB.lat]}],getPosition:function(d){return d.p},getIcon:function(){return dicn(dType({type:'lab'}),'normal')},getSize:function(){return dPx('lab')},updateTriggers:{getSize:szk}},base)));
   out.push(new deck.IconLayer(Object.assign({id:'mi-courier',data:vans,getPosition:function(d){return d.p},getIcon:function(d){return dicn('truck','normal',MITEALH,d.f)},getSize:function(){return dPx('veh')},updateTriggers:{getSize:szk}},base)));
   for(var gi in GTAGO)if(gi.indexOf('miCR-')===0)GTAGO[gi].el.style.setProperty('--c','#0B7A86')}
  out.push(new deck.ScatterplotLayer({id:'mi-hit-places',data:MIHP,pickable:true,onClick:miPick,visible:GEO_O<.5,getPosition:function(d){return d.p},radiusUnits:'pixels',getRadius:16,getFillColor:[255,255,255,1],parameters:np}));
  out.push(new deck.ScatterplotLayer({id:'mi-hit-vehicles',data:hv,pickable:true,onClick:miPick,visible:GEO_O<.5,getPosition:function(d){return d.p},radiusUnits:'pixels',getRadius:15,getFillColor:[255,255,255,1],parameters:np}));
  miUpdate(t);return out}catch(e){miWarn(e);return L}}
/* hook in geoAttach, after the labels: the card's box, the lab's label, the dairy's report line, the export card's click, the keys and the info= address */
function miInit(){if(!MI_ON||MIBOX||!GEOMAP)return;
 try{SIM.tankers.forEach(function(k){MITK[k.id+'/'+k.day+'/'+k.run]=k});
  GP.places.forEach(function(p){if(p.type!=='dairy')MIHP.push({id:p.id,p:[p.lon,p.lat]})});if(MILAB)MIHP.push({id:'lab',p:[MILAB.lon,MILAB.lat]});
  MIBOX=document.createElement('div');MIBOX.id='mibox';GEOMAP.getCanvasContainer().appendChild(MIBOX);
  MICARD=document.createElement('div');MICARD.className='micard';MICARD.style.visibility='hidden';MIBOX.appendChild(MICARD);
  ['mousedown','pointerdown','touchstart','click','dblclick','contextmenu'].forEach(function(n){MICARD.addEventListener(n,function(e){e.stopPropagation()},n==='touchstart'?{passive:true}:false)});
  MICARD.addEventListener('click',function(e){if(e.target&&e.target.closest&&e.target.closest('.mix'))miClose()});
  if(MILAB){MILBL=gmk('geoplace geolab','<span class="geon">'+esc(MILAB.name+', '+MILAB.town)+'</span>',MILAB.lon,MILAB.lat,'top-left',[8,9]);/* below right of the badge: the farm near Lintrup is to the west */MILBL.setAttribute('data-pr',9);MILBL.style.setProperty('--pc',MICARDH)}
  if(GLBL.dairy){gAdd(GLBL.dairy,'<span class="geok mirep"></span>','.geoh');MIREP=GLBL.dairy.querySelector('.mirep')}
  if(GCARD.exp){var ex=GCARD.exp,d0=null;ex.style.pointerEvents='auto';ex.style.cursor='pointer';ex.addEventListener('mousedown',function(e){d0=[e.clientX,e.clientY]});
   ex.addEventListener('click',function(e){e.stopPropagation();if(d0&&Math.hypot(e.clientX-d0[0],e.clientY-d0[1])>5)return;miToggle('importer')})}
  GEOEL.addEventListener('pointerdown',function(e){MIDOWN=[e.clientX,e.clientY]},true);
  GEOMAP.on('move',miPlace);GEOMAP.on('moveend',miAuto);
  var q=QG.get('info');if(q)miOpen(q,false,true);
  window.__MI={open:function(id){return miOpen(id,false)},close:function(){miClose()},toggle:miToggle,sel:function(){return MISEL&&{id:MISEL.id,kind:MISEL.kind,auto:MISEL.auto}},
   /* test-only: screen point of a place or vehicle, and what the hit layers hold */
   px:function(id){var k=miKind(id);if(!k)return null;var ll=miLL({id:id,kind:k},T);if(!ll)return null;var q2=GEOMAP.project(ll),r=GEOEL.getBoundingClientRect();return [r.left+q2.x,r.top+q2.y]},
   repaint:function(){GEOMAP.triggerRepaint();dirty=true;render()},zoom:function(){return GEOMAP.getZoom()},
   veh:function(){var s=derive(T),o=[];s.tk.on.forEach(function(i){var k=SIM.tankers[i];o.push(k.id+'/'+k.day+'/'+k.run)});s.tr.on.forEach(function(i){o.push(TRUCKS[i].id)});return o}}}catch(e){miWarn(e)}}
// === MAP INFO END ===
/* upright labels (as on the Denmark map): places with their town, farms with a cow, the three rounds */
var GLBL={},GANCH={dairy:['bottom-left',[10,-4]],cg:['top-left',[-50,12]],/* Stage 2: the dairy's card sits a little lower (clear of Aarhus), the food manufacturer's a little right (clear of the south round) */dc:['top',[0,12]],/* Stage 3: the wholesaler's card sits up and right of its place, so the columns of the wholesaler and the distribution centre rise clear of it */wh:['bottom-left',[10,-8]],x_uk:['top',[0,10]],x_de:['top-right',[-8,8]],x_se:['left',[12,-7]],x_gulf:['bottom-left',[10,-8]]};
var GCOW='<svg class="geocow" viewBox="-22 -13 44 30"><ellipse cx="0" cy="0" rx="14" ry="8" fill="#fff" stroke="#1F6B3B" stroke-width="1.6"/><ellipse cx="-4" cy="-2" rx="4" ry="3" fill="#2a3a30"/><ellipse cx="5" cy="2" rx="3" ry="2.4" fill="#2a3a30"/><circle cx="15" cy="-5" r="5" fill="#fff" stroke="#1F6B3B" stroke-width="1.6"/><circle cx="17" cy="-6" r="1" fill="#2a3a30"/><path d="M-9 7v8M-3 8v8M5 8v8M10 7v8M-14 -2q-6 2 -6 8" stroke="#1F6B3B" stroke-width="1.8" fill="none" stroke-linecap="round"/></svg>';
function gmk(cls,html,lon,lat,anchor,offset){var e=document.createElement('div');e.className='geolb '+cls;e.innerHTML='<div>'+html+'</div>';
 new maplibregl.Marker({element:e,anchor:anchor,offset:offset}).setLngLat([lon,lat]).addTo(GEOMAP);return e}
function geoLabels(){GP.places.forEach(function(p){
  if(p.type==='farm'){gmk('geofarm','<span class="geon">'+esc(p.id)+'</span>',p.lon,p.lat,'top-left',[9,-9]);gmk('geofarm',GCOW,p.lon,p.lat,'bottom',[0,-7]);return}
  var ex=GP.exits.filter(function(e){return e.id===p.id})[0],a=GANCH[p.id]||['bottom',[0,-10]];
  var name=p.type==='exit'?(p.id==='x_de'?'Padborg border':p.name):p.name,town=ex?'to '+ex.to+' · '+ex.mode:p.town;
  GLBL[p.id]=gmk('geoplace'+(p.type==='dairy'?' geodairy':''),'<span class="geon">'+esc(name)+'</span><span class="geot">'+esc(town)+'</span>'+(p.type==='dairy'?'<span class="geoh">click to go inside</span>':''),p.lon,p.lat,a[0],a[1])});
 GP.rounds.forEach(function(r){var x=0,y=0;r.farms.forEach(function(f){x+=GPL[f].lon;y+=GPL[f].lat});x/=r.farms.length;y/=r.farms.length;
  var a={north:['right',[-34,-6]],west:['bottom',[0,-16]],south:['top',[14,26]]}[r.id]||['bottom',[0,-10]];
  gmk('georound','<span class="geon">'+GCOW+esc(r.label)+' · '+r.farms.length+' farms</span>',x,y,a[0],a[1])});
 /* the dairy's label (and its dot) fly into the dairy; a drag that ends on it is not a click */
 var de=GLBL.dairy,gd=null;if(de){de.addEventListener('mousedown',function(e){gd=[e.clientX,e.clientY]});
  de.addEventListener('click',function(e){if(gd&&Math.abs(e.clientX-gd[0])+Math.abs(e.clientY-gd[1])>5)return;geoPlate()})}
 geoCards()}
/* the normal day on the map: every number is a simulator key (setK fills these spans too); solid square = the dairy's own record, hollow = simulator estimate */
var GEODET=null,GCARD={},GTAGS=null,GTAGO={},GTKC=null,GTKKEY='';
/* the export card's anchor: in the North Sea south-west of Esbjerg, clear of the place names at stops 1 and 6 */
var GEXPAT=[8.06,55.32],GFARMAT=[7.8,55.9];/* export: card's top-right corner; farms: card's bottom-left corner (North Sea coast, above the north round) */
function gLine(cls,h){return '<span class="geok'+(cls?' '+cls:'')+'">'+h+'</span>'}
function gOwn(k,w,cls){return gLine(cls,'<i class="sq s"></i> '+N(k)+' '+w)}
/* a hollow estimate with the drawing's own words (CUST: number, unit, then its meaning) */
function gEst(id,inl){var d=document.createElement('div');d.innerHTML=CUST[id];var a=d.children[0],x=d.children[1];return gLine('geoe geod',a.innerHTML+(x?' <span class="geox'+(inl?' geoxi':'')+'">'+x.innerHTML+'</span>':''))}
function gAdd(el,h,before){var box=el.firstChild,b=before&&box.querySelector(before);if(b)b.insertAdjacentHTML('beforebegin',h);else box.insertAdjacentHTML('beforeend',h)}
var GABREC=null;
function geoCards(){
 gAdd(GLBL.dairy,gLine('','Packs today: '+N('packed'))+gLine('',N('proad')+' pallets on the road')+gLine('geod',N('milk')+' L of milk received today')+
  gLine('geod',N('pal')+' pallets in the cold store<span class="geored" data-hide="held"> · '+N('held')+' held</span>')+gLine('geod',N('tout')+' recorded departures today'),'.geoh');
 gAdd(GLBL.dc,gOwn('dcd','delivered, last 24 h')+gEst('shops')+gEst('homes'));
 gAdd(GLBL.wh,gOwn('whd','delivered, last 24 h')+gEst('outlets'));
 gAdd(GLBL.cg,gOwn('cgd','delivered, last 24 h')+gEst('cgu'));
 GCARD.exp=gmk('geoplace geocard geoexp','<span class="geon">Export</span><span class="geot">one importer abroad,<br>four ways out</span>'+gOwn('impd','delivered, last 24 h')+gEst('importer',1)+
  gOwn('geoabroad','trucks abroad, on the way to the importer','geod')+'<span class="geok geored geod" id="geoabrec" style="display:none"><i class="sq s"></i> '+N('geoabrec')+' trucks abroad carry recalled lots</span>',GEXPAT[0],GEXPAT[1],'top-right',[0,0]);GABREC=GCARD.exp.querySelector('#geoabrec');
 GCARD.farm=gmk('geoplace geocard geofcard','<span class="geon">Member farms</span><span class="geot">10 synthetic farm identities on the map</span>'+gLine('geod',N('tank')+' recorded tanker runs today'),GFARMAT[0],GFARMAT[1],'bottom-left',[0,0]);
 GLBL.cg.classList.add('geocg');
 ['dairy','dc','wh','cg'].forEach(function(id){GLBL[id].setAttribute('data-pr',9)});GCARD.exp.setAttribute('data-pr',8);GCARD.farm.setAttribute('data-pr',7);
 [].forEach.call(GEOEL.querySelectorAll('.geolb.georound'),function(e){e.setAttribute('data-pr',4)});
 /* register the map's spans with the simulator's counters; setK skips unchanged values, so fill them now */
 [].slice.call(GEOEL.querySelectorAll('.geolb [data-k]')).forEach(function(e){var k=e.getAttribute('data-k');(KEYS[k]=KEYS[k]||[]).push(e);if(KVAL[k]!=null)e.textContent=KVAL[k]});
 [].slice.call(GEOEL.querySelectorAll('.geolb [data-hide]')).forEach(function(e){HIDEL.push(e);e.style.display=+KVAL.held>0?'':'none'})}
/* the level of detail: country (calm) or detail (last stop farms or customers, or zoomed in) */
function geoDetail(){if(!GEOEL||!GEOMAP)return;var st=STOPS[lastStop],z=GEOMAP.getZoom(),d=z>=7.9||st==='farms'||st==='customers';
 if(d!==GEODET){GEODET=d;GEOEL.classList.toggle('geodet',d);dirty=true}
 GEOEL.classList.toggle('geocust',st==='customers'&&z<7.9);GEOEL.classList.toggle('geofst',st==='farms');
 if(GTKC){var on=st==='farms';if(GTKC.classList.contains('on')!==on){GTKC.classList.toggle('on',on);GTKKEY='';dirty=true}}}
/* the boxes a tag must stay clear of: every visible label or card, the tanker card */
/* labels and cards: the more important first (data-pr: dairy and customers 9, export 8, farms 7, other places 5, rounds 4); one that would sit under the drawer, the value band,
   the alarm clock, the tanker card or a card placed before it, or that the map's edge cuts, is hidden. Farm codes only give way to the panels. */
var GCULL=[];
function geoCull(){if(!GEOEL)return;var room=geoRoom(),mr=GEOEL.getBoundingClientRect(),placed=[],list=[],rc=$('simrclock');GCULL=[];
 if(rc&&rc.style.display!=='none'){var q=rc.getBoundingClientRect();if(q.width>1)placed.push(q)}
 miKeep(placed);// MAP INFO hook
 if(GTKC&&GTKC.classList.contains('on'))placed.push(GTKC.getBoundingClientRect());
 var sw=geoSwRect();if(sw)placed.push(sw);/* Stage 3: the switch on top of the value band */
 [].forEach.call(GEOEL.querySelectorAll('.geolb'),function(e,i){var r=(e.firstChild||e).getBoundingClientRect();if(r.width<2||r.height<2){e.classList.remove('geooff');return}
  list.push({e:e,r:r,i:i,p:e.classList.contains('geosel')?10:+(e.getAttribute('data-pr')||(e.classList.contains('geofarm')?1:5)),f:e.classList.contains('geofarm')})});/* Stage 4: the notice's customer first */
 list.sort(function(a,b){return b.p-a.p||a.i-b.i});
 list.forEach(function(it){var r=it.r,off=false,dairyGone=it.e===GLBL.dairy&&GEO_O>.5;
  var out=r.right<=mr.left||r.left>=mr.right||r.bottom<=mr.top||r.top>=mr.bottom;/* off the map entirely: nothing to hide */
  if(!out&&!dairyGone){if(r.left<room.left-1||r.right>room.right+1||r.top<room.top-1||r.bottom>room.bottom+1)off=true;else if(!it.f&&hit(r,placed))off=true}
  if(!off&&!out&&!dairyGone&&!it.f)placed.push(r);
  if(off)GCULL.push((it.e.textContent||'').trim().slice(0,22));
  if(it.e.classList.contains('geooff')!==off)it.e.classList.toggle('geooff',off)})}
/* geoLayers runs every frame; it calls geoCull only when what geoCull measures may have changed (#187): the camera, the
   drawing's opacity, the insets, the recall clock, the map's size (GCV, by a ResizeObserver), or a change seen by GCMO in the
   labels and cards on the map, the tanker card, the value band, the stage's and the body's attributes or the styles.
   Attributes set to the value they had, and the drawing and the vehicles' tags (moved every frame, not measured), are not a change. */
var GCK='',GCV=0,GCMO=null;
function geoCullSeen(rs){var first=new Map();for(var i=0;i<rs.length;i++){var r=rs[i],t=r.target.nodeType===1?r.target:r.target.parentNode;
  if(t&&t.closest&&t.closest('#simmap,#simlay,#geotags,#w1lead'))continue;
  if(r.type==='attributes'){var ns=first.get(r.target)||'',n='|'+r.attributeName+'|';if(ns.indexOf(n)>=0)continue;first.set(r.target,ns+n);/* the first record holds the value before the batch */
   if(r.oldValue===r.target.getAttribute(r.attributeName))continue}
  GCV++;return}}
function geoCullIf(){
 if(!GCMO&&window.MutationObserver){var o={attributes:true,attributeOldValue:true,characterData:true,childList:true,subtree:true},a={attributes:true,attributeOldValue:true},v=$('simval');
  GCMO=new MutationObserver(geoCullSeen);GCMO.observe(GEOEL,o);if(GTKC)GCMO.observe(GTKC,o);if(v)GCMO.observe(v,o);
  GCMO.observe(stage,a);GCMO.observe(document.body,a);GCMO.observe(document.head,{childList:true,subtree:true,characterData:true});
  if(window.ResizeObserver)new ResizeObserver(function(){GCV++;dirty=true}).observe(GEOEL)}
 if(GCMO)geoCullSeen(GCMO.takeRecords());else GCV++;
 var c=GEOMAP.getCenter(),rc=$('simrclock'),k=[GCV,c.lng,c.lat,GEOMAP.getZoom(),GEOMAP.getPitch(),GEOMAP.getBearing(),GEO_O,BOT,TOPI,DRW,rc?rc.style.display+'|'+rc.textContent:''].join('|');
 if(k===GCK)return;GCK=k;geoCull()}
function geoKeepOut(){var out=[];[].forEach.call(GEOEL.querySelectorAll('.geolb'),function(e){if((e.classList.contains('geodairy')&&GEO_O>.5)||e.classList.contains('geooff'))return;var r=(e.firstChild||e).getBoundingClientRect();/* the inner box: the dairy's card may be shifted */if(r.width>1&&r.height>1)out.push(r)});
 miKeep(out);// MAP INFO hook
 if(GTKC&&GTKC.classList.contains('on'))out.push(GTKC.getBoundingClientRect());var sw=geoSwRect();if(sw)out.push(sw);return out}
function geoSwRect(){if(!GEOSW||!$('simval').classList.contains('on'))return null;var r=GEOSW.getBoundingClientRect();return r.width>1?r:null}
/* where a tag may sit: the map, above the value band, left of the drawer */
function geoRoom(){var r=GEOEL.getBoundingClientRect(),dr=stage.classList.contains('simdr')?DRW:0;return {left:r.left,top:r.top,right:r.right-dr,bottom:r.bottom-BOT}}
/* tags on the map: detail level only, hidden at 6 h/s and while the drawing shows, never over a card or another tag (hidden on collision) */
function geoTags(list){if(!GTAGS)return;var show=GEODET&&spd<360&&GEO_O<.5,seen={},placed=[],keep=null,room=null,r0=null;
 if(show){keep=geoKeepOut();room=geoRoom();r0=GEOEL.getBoundingClientRect()}
 list.sort(function(a,b){return (b.red?2:b.amb?1:0)-(a.red?2:a.amb?1:0)});/* Stage 4: red first, then amber (the followed lot), then the rest */
 list.forEach(function(it){var o=GTAGO[it.id];seen[it.id]=1;
  if(!o){o=GTAGO[it.id]={el:document.createElement('div'),txt:''};o.el.className='geotag';o.el.style.setProperty('--c',LG);GTAGS.appendChild(o.el)}
  if(!show){o.el.style.visibility='hidden';return}
  if(o.txt!==it.h){o.txt=it.h;o.el.innerHTML=it.h}o.el.classList.toggle('amb',!!it.amb);o.el.classList.toggle('red',!!it.red);
  /* the tag sits above its vehicle; if that place is taken it tries below, right, then left (its last place first, so it does not jump about), and hides only if none is free */
  var q=GEOMAP.project(it.p),w=o.el.offsetWidth,h=o.el.offsetHeight,x=0,y=0,r=null,ok=false,C=[[-w/2,-11-h],[-w/2,11],[13,-h/2],[-13-w,-h/2]],ord=[0,1,2,3];
  if(o.pos){ord.splice(o.pos,1);ord.unshift(o.pos)}
  ord.some(function(ci){x=q.x+C[ci][0];y=q.y+C[ci][1];r={left:r0.left+x,top:r0.top+y,right:r0.left+x+w,bottom:r0.top+y+h};
   ok=r.left>=room.left&&r.right<=room.right&&r.top>=room.top&&r.bottom<=room.bottom&&!hit(r,keep)&&!hit(r,placed);if(ok)o.pos=ci;return ok});
  o.el.style.transform='translate('+x.toFixed(1)+'px,'+y.toFixed(1)+'px)';o.el.style.visibility=ok?'visible':'hidden';if(ok)placed.push(r)});
 for(var id in GTAGO)if(!seen[id]){GTAGO[id].el.remove();delete GTAGO[id]}}
/* the tanker card (as on the Denmark map): each tanker on the road, from its position reports: what it does, speed, litres on board, tank temperature */
function geoTkInfo(r,t){var a=geoAt(r,t),lo=a.lo,hi=Math.min(lo+1,r.ts.length-1),ob=0,what='returning to the dairy',pump=false,i,s;
 for(i=0;i<r.stops.length;i++)if(r.stops[i].dep<=t)ob+=r.stops[i].litres;
 for(i=0;i<r.stops.length;i++){s=r.stops[i];if(t<s.arr){what='driving to '+s.farm;break}if(t<=s.dep){what='pumping at '+s.farm;pump=true;break}}
 return {v:pump?0:r.v[hi],c:r.c[lo]<0?null:r.c[lo]/10,ob:ob,what:what}}
function geoTkCard(t,runs){if(!GTKC||!GTKC.classList.contains('on'))return;var key=Math.floor(t)+'|'+runs.length;if(key===GTKKEY)return;GTKKEY=key;
 var rows=runs.map(function(r){var s=geoTkInfo(r,t),tc=s.c===null?'tank empty':s.c.toFixed(1)+' °C';
  return '<div class="row"><b>'+esc(r.id)+'</b> <span class="a">'+esc(s.what)+'</span><span>'+s.v+' km/h · '+fmt(s.ob)+' L · '+tc+'</span></div>'}).join('');
 GTKC.lastChild.innerHTML=rows||'<div class="row"><span>No tanker on the road at this hour.</span></div>'}
/* ---- Stage 3: the alarm on the map ----
   Every number is the simulator's: the red line at each customer and at the export card is the red badge's sum (badgeUpdate, recTot), at the same moment;
   the switch "Show today's way" puts the same sum over all lots of the ten-day window (WINLOTS) on the map, and changes nothing else.
   MAP_ALARMS gives only the split of the export over the four exits (pallet shares of the alarm's version in force, or of its blanket). */
var GEOBT=null,GTODAY=QG.get('today')==='1',GAKEY='',GAV={},GACOL=[],GAL={},GAPD=null,GEOSW=null,GTRRED={},GTR={farms:{},hex:{},rounds:{},key:'',roads:[]};
var GCRED=[209,52,56],GCOLR=2600,GCOLK=0.05;/* column radius (m); metres of height per pack */
GC.acc=[194,98,10];/* the Denmark map's orange */
function geoAlarmOn(t){return !!(SC&&ALM!=='none'&&SC.trigger&&t>=ALARM&&ALARM<TMAX)}
/* the export's pallet shares over the four exits: the alarm's version in force at t, or its blanket for today's way; equal shares when there is none */
function geoShares(t,today){var a=GMA&&(GMA.alarms||[]).filter(function(x){return x.id===ALM})[0],bp=null;
 if(a){if(today)bp=a.blanket&&a.blanket.byPlace;else{var vs=a.versions||[],v=vs[0];vs.forEach(function(x){if(x.signT<=t)v=x});bp=v&&v.byPlace}}
 var w=GEXITS.map(function(x){return bp&&bp[x]?bp[x].pallets||0:0});if(!w.some(function(x){return x>0}))w=[1,1,1,1];return w}
/* n packs split by weights into whole packs that add up to n (largest remainder) */
function geoSplit(n,w){var s=0;w.forEach(function(x){s+=x});var q=w.map(function(x){return n*x/s}),b=q.map(Math.floor),r=n;b.forEach(function(x){r-=x});
 q.map(function(x,i){return i}).sort(function(i,j){return (q[j]-b[j])-(q[i]-b[i])||i-j}).slice(0,r).forEach(function(i){b[i]++});return b}
/* the packs at each place at t: listed = the badges' own sums (GEOBT, set by badgeUpdate just before); today's way = recTot over all window lots */
function geoValues(t,today){var on=geoAlarmOn(t),z={dc:0,wh:0,cg:0,importer:0},tot=!on?z:(today?recTot(WINLOTS,t):(GEOBT||z)),v={dc:tot.dc,wh:tot.wh,cg:tot.cg,importer:tot.importer};
 var sp=geoSplit(v.importer,geoShares(t,today));GEXITS.forEach(function(x,i){v[x]=sp[i]});return v}
/* the blanket of the alarm tab (packs and lots of the ten days) */
function geoBlanket(){var b=SC&&SC.clock&&SC.clock.blanket;if(b)return b;var p=0;WINLOTS.forEach(function(li){p+=LOTS[li].packs||0});return {packs:p,lots:WINLOTS.length}}
function gSet(e,h){if(!e)return;if(e.__h!==h){e.__h=h;e.innerHTML=h}e.classList.toggle('on',!!h)}
/* called by badgeUpdate: the red lines, the alarm's source, today's way, the columns, the pulses */
function geoAlarm(t){if(!GEO_ON||!GAL.src)return;var on=geoAlarmOn(t),td=GTODAY&&on,trig=(SC&&SC.trigger)||{};
 var key=ALM+'|'+Math.floor(t)+'|'+td+'|'+on;if(key===GAKEY)return;GAKEY=key;
 var v=geoValues(t,td);v.today=td;GAV=v;
 DESTS.forEach(function(d){var n=v[d];gSet(GAL[d],n>0?'<i class="sq s"></i> affected or uncertain lots delivered:<br><b>'+fmt(n)+'</b> packs':'')});
 /* the alarm's source in the drawing's own words: the swab result at the lab, else the product test's words (from our lab or the food authority); a farm alarm has none at the dairy */
 var rg=on&&ringOn(t),tw=on&&trigOn(t,rg),src=rg?alm.el.textContent:(tw?trg.el.textContent:'');gSet(GAL.src,src?esc(src):'');
 var b=td?geoBlanket():null;gSet(GAL.tw,td?'Today’s way: recalling every lot of the ten days means <b>'+fmt(b.packs)+'</b> packs in '+b.lots+' lots.':'');GLBL.dairy.classList.toggle('geotwon',td);
 GACOL=[];['dc','wh','cg'].concat(GEXITS).forEach(function(id){if(v[id]>0)GACOL.push({id:id,p:[GPL[id].lon,GPL[id].lat],v:v[id]})});
 if(GAPD)GAPD.classList.toggle('on',on);
 dirty=true}
/* the farms and rounds the drawing lights (alarmMap: simfr_* and simrt_*), in the same colours, on the real farms and the rounds' real roads */
function ghex(h){return [parseInt(h.slice(1,3),16),parseInt(h.slice(3,5),16),parseInt(h.slice(5,7),16)]}
function geoTrace(clip){var f={},hx={},rd={},key='',roads=[];
 Object.keys(FARMPOS).forEach(function(id){var e=$('simfr_'+id);if(e&&e.__c){hx[id]=e.__c;f[id]=ghex(e.__c);key+=id+e.__c}});
 GP.rounds.forEach(function(r){var e=$('simrt_'+r.id);if(!e||!e.__c)return;rd[r.id]=e.__c;key+=r.id+e.__c;var c=ghex(e.__c);
  if(clip)GROADC.forEach(function(x){if(x.key===r.route)roads.push({path:x.path,color:c})});else if(GR[r.route])roads.push({path:GR[r.route].line,color:c})});
 GTR={farms:f,hex:hx,rounds:rd,key:key+'|'+clip,roads:roads};return GTR}
/* the switch on the value band */
function geoSwSet(on){GTODAY=!!on;if(!GEOSW)return;GEOSW.setAttribute('aria-checked',String(GTODAY));GEOSW.lastChild.textContent=GTODAY?'on':'off'}
function geoAlarmMarks(){
 var dl=GLBL.dairy;DESTS.forEach(function(d){var el=d==='importer'?GCARD.exp:GLBL[d];gAdd(el,'<span class="geoal"></span>','.geok');GAL[d]=el.querySelector('.geoal')});
 gAdd(dl,'<span class="geoal"></span><span class="geotw"></span>','.geok');GAL.src=dl.querySelector('.geoal');GAL.tw=dl.querySelector('.geotw');
 function pulse(ll){var e=document.createElement('div');e.className='geopulse';e.innerHTML='<i></i><i></i>';e.__m=new maplibregl.Marker({element:e,anchor:'center'}).setLngLat(ll).addTo(GEOMAP);return e}
 GAPD=pulse([GPL.dairy.lon,GPL.dairy.lat]);
 GEOSW=document.createElement('button');GEOSW.id='geotoday';GEOSW.type='button';GEOSW.setAttribute('role','switch');GEOSW.setAttribute('aria-label','Show today’s way');
 GEOSW.title='The map without the solution: no list for 72 hours, so every lot of the ten days stays suspect';GEOSW.innerHTML='<i></i>Show today’s way<b></b>';$('simval').appendChild(GEOSW);geoSwSet(GTODAY);
 GEOSW.onclick=function(){geoSwSet(!GTODAY);try{var q=new URLSearchParams(location.search);if(GTODAY)q.set('today','1');else q.delete('today');history.replaceState(null,'','?'+q.toString()+location.hash)}catch(x){}
  GAKEY='';textDue=true;dirty=true;render()}}
/* ---- Stage 4: follow a lot and the notice on the map ----
   Every figure is the simulator's: a customer's or the export card's amber line is the drawing's amber badge (BADGE, set by drawerUpdate, shown by placeBadges),
   word for word and exactly when it shows; the dairy's amber line takes the tracker's own rows "in our cold store" and "held in our cold store" (lotFold, partsOf),
   its state words (folState) and the lot's line; trucks are amber when truckTag says amb (lotOnTruck > 0), red when they also carry recalled lots. */
var GFOL={},GTRAMB={},GABA=[],GABAMB=null,GNSEL=null,GFKEY='',GCAMB=[194,98,10];/* GCAMB = AMB */
function geoFolMarks(){DESTS.forEach(function(d){var el=d==='importer'?GCARD.exp:GLBL[d];gAdd(el,'<span class="geoam"></span>','.geoal');GFOL[d]=el.querySelector('.geoam')});
 gAdd(GLBL.dairy,'<span class="geoam"></span>','.geoal');GFOL.dairy=GLBL.dairy.querySelector('.geoam');
 GABREC.insertAdjacentHTML('beforebegin','<span class="geok geoamk geod" id="geoabamb" style="display:none"><i class="sq s"></i> trucks abroad with this lot: '+N('geoabamb')+'</span>'/* number last: right for 1 truck as for 3 */);GABAMB=GCARD.exp.querySelector('#geoabamb');
 var e=GABAMB.querySelector('[data-k]');(KEYS.geoabamb=KEYS.geoabamb||[]).push(e);if(KVAL.geoabamb!=null)e.textContent=KVAL.geoabamb}
/* what of the followed lot is still at the dairy, in the tracker's words: being packed now, the rows "in our cold store" and "held in our cold store"; else its state */
function geoFolDairy(l,t){var ti=Math.floor(t),p=partsOf(lotFold(FOL,ti)),bits=[];
 if(!l.gone&&ti>=l.start&&ti<l.end)bits.push('being packed now');
 PARTS.forEach(function(q){if((q[0]==='cold'||q[0]==='held')&&p[q[0]])bits.push('<b>'+fmt(p[q[0]])+'</b> '+q[1])});
 if(!bits.length)bits.push(l.gone?'not packed in this run':(ti<l.start?'not packed yet':'left the dairy'));
 return '<i class="sq s"></i> Lot '+l.id+', line '+l.line+':<br>'+bits.join(' · ')}
/* called by text() after placeBadges: one amber line per place, above the red line */
function geoFollow(t){if(!GFOL.dairy)return;var on=FOL>=0,k='';
 /* the badge's words, broken after the lot's code (as the red line): the card keeps its width */
 DESTS.forEach(function(d,i){var b=BADGE[i],h=on&&b.on?'<i class="sq s"></i> '+b.el.innerHTML.replace(': ',':<br>'):'';gSet(GFOL[d],h);k+=h.length+','});
 var hd=on?geoFolDairy(LOTS[FOL],t):'';gSet(GFOL.dairy,hd);GLBL.dairy.classList.toggle('geofolon',!!hd);k+=hd;if(k!==GFKEY){GFKEY=k;dirty=true}}
/* the notice: the customer picked in the drawer (NCUST) is marked on the map, and the map flies to it so that its card sits in the free area */
function geoCardOf(id){return id==='importer'?GCARD.exp:GLBL[id]}
function geoNoticeCust(){if(!GEO_ON||!GLBL.dc||!drw.classList.contains('on')||TAB!=='not'||!NCUST||ALM==='none')return null;var nt=SC&&SC.notice,vs=nt?nt.versions:[],v=vs[NV>=0&&NV<vs.length?NV:vs.length-1];
 var c=v&&v.customers?v.customers.filter(function(x){return x.id===NCUST})[0]:null;return c&&geoCardOf(c.id)?c:null}
/* fly: false = mark only, true = jump, else a flight (a jump under ?test) */
function geoNotice(fly){if(!GEO_ON||!GEOMAP||!GLBL.dc)return;var c=geoNoticeCust(),id=c?c.id:null;if(id===GNSEL)return;
 if(GNSEL){var o=geoCardOf(GNSEL);if(o)o.classList.remove('geosel')}GNSEL=id;dirty=true;if(!id)return;
 var e=geoCardOf(id);e.style.setProperty('--gs',NCOL[c.channel]||'#0F6CBD');e.classList.add('geosel');
 if(fly!==false){freeCam();geoFly(geoNoticeView(id),fly===true)}}
/* a customer: its place at zoom 10, tilt kept; the importer: the four exits and the export card, tilted as stop 6 */
function geoNoticeView(id){var m=GEOMAP,pts,cards,v;
 if(id==='importer'){pts=GEXITS.map(function(x){return [GPL[x].lon,GPL[x].lat]});cards=GEXITS.map(function(x,i){return {el:GLBL[x],ll:pts[i]}}).concat([{el:GCARD.exp,ll:GEXPAT}]);
  var b=new maplibregl.LngLatBounds();pts.concat([GEXPAT]).forEach(function(p){b.extend(p)});var c=b.getCenter();v={center:[c.lng,c.lat],zoom:6.9,pitch:35,bearing:-8}}
 else{var p=GPL[id];pts=[[p.lon,p.lat]];cards=[{el:GLBL[id],ll:pts[0]}];v={center:pts[0],zoom:10,pitch:m.getPitch(),bearing:m.getBearing()}}
 return geoFrame(pts,cards,v)}
/* the camera v, zoomed out only as far as needed, offset so that the points and their cards sit in the middle of the free area
   (left of the open drawer, under the alarm clock strip, above the value band); a card keeps its screen size, so its box around its place is measured once, at the target's level of detail */
function geoFrame(pts,cards,v){var m=GEOMAP,r0=GEOEL.getBoundingClientRect(),dr=stage.classList.contains('simdr')?DRW:0,mw=geoMW(),mh=geoMH(),M=18,st=STOPS[lastStop],cls=GEOEL.className,R=[];
 var fx0=M,fx1=mw-dr-M,fy0=TOPI+M,fy1=mh-BOT-M;
 function rel(z){GEOEL.classList.toggle('geodet',z>=7.9||st==='farms'||st==='customers');GEOEL.classList.toggle('geocust',st==='customers'&&z<7.9);
  R=cards.map(function(c){var q=m.project(c.ll),r=(c.el.firstChild||c.el).getBoundingClientRect();return {ll:c.ll,l:r.left-r0.left-q.x,t:r.top-r0.top-q.y,r:r.right-r0.left-q.x,b:r.bottom-r0.top-q.y}});GEOEL.className=cls}
 function box(){var tr=m.transform.clone(),b={l:1e9,t:1e9,r:-1e9,b:-1e9};tr.center=new maplibregl.LngLat(v.center[0],v.center[1]);tr.zoom=v.zoom;tr.pitch=v.pitch;tr.bearing=v.bearing;
  function add(x0,y0,x1,y1){b.l=Math.min(b.l,x0);b.t=Math.min(b.t,y0);b.r=Math.max(b.r,x1);b.b=Math.max(b.b,y1)}
  pts.forEach(function(p){var q=tr.locationPoint(new maplibregl.LngLat(p[0],p[1]));add(q.x,q.y,q.x,q.y)});
  R.forEach(function(c){var q=tr.locationPoint(new maplibregl.LngLat(c.ll[0],c.ll[1]));add(q.x+c.l,q.y+c.t,q.x+c.r,q.y+c.b)});return b}
 try{rel(v.zoom);for(var it=0;it<5;it++){var b=box(),s=Math.min(1,(fx1-fx0)/Math.max(1,b.r-b.l),(fy1-fy0)/Math.max(1,b.b-b.t));if(s>=0.995)break;v.zoom+=Math.log2(s)-0.02;rel(v.zoom)}
  var bb=box();v.off=[Math.round((fx0+fx1)/2-(bb.l+bb.r)/2),Math.round((fy0+fy1)/2-(bb.t+bb.b)/2)]}catch(e){GEOEL.className=cls}
 return v}
/* loading: MapLibre 4.7.1 and deck.gl 9.0.41 from this server's own copies (vendor/, see vendor/README.md), without blocking the page.
   Only the map's background (its style and tiles, tiles.openfreemap.org) comes from the internet: without it the drawn chain stays, and the page says so */
function geoLoad(){var css=document.createElement('link');css.rel='stylesheet';css.href='vendor/maplibre-gl-4.7.1/maplibre-gl.css';document.head.appendChild(css);
 var n=0;['vendor/maplibre-gl-4.7.1/maplibre-gl.js','vendor/deck.gl-9.0.41/dist.min.js'].forEach(function(src){var s=document.createElement('script');s.src=src;s.async=false;
  s.onload=function(){if(++n===2)geoStart()};s.onerror=function(){geoFail('cannot load '+src)};document.head.appendChild(s)});
 GEOTO=setTimeout(function(){geoFail('no map after 5 s')},5000)}
function geoStart(){if(GEO_DONE)return;if(!window.maplibregl||!window.deck||!window.deck.MapboxOverlay){geoFail('libraries missing');return}
 try{var v=GVIEW.whole,mz=Math.log2(0.9/(GEO_M_PER_UNIT*maplibregl.MercatorCoordinate.fromLngLat([GPL.dairy.lon,GPL.dairy.lat]).meterInMercatorCoordinateUnits()*512))+0.1;/* the sim's closest zoom: 0.9 px per unit */
  /* window.TWIN_MAP_STYLE is set only by a twin server started with TWIN_PLAIN_MAP=1 (the tests, #97): a one-layer local style */
  GEOMAP=new maplibregl.Map({container:GEOEL,style:window.TWIN_MAP_STYLE||'https://tiles.openfreemap.org/styles/liberty',center:v.center,zoom:v.zoom,pitch:v.pitch,bearing:v.bearing,maxPitch:70,maxZoom:mz,attributionControl:{compact:true}});
  GEOMAP.on('style.load',geoStyled);GEOMAP.on('error',function(e){if(!GEO_DONE)geoFail('map: '+((e&&e.error&&e.error.message)||'error'));else if(GEO_ON&&!GEOTILES)geoOff(true)});
  GEOMAP.on('sourcedata',function(e){if(e&&e.tile&&!GEOTILES++)geoOff(false)})}catch(e){geoFail('map: '+e.message)}}
/* the map's background is not there: the page says so in words. On the drawn chain (no style, no library: geoFail) and on the map ground when no tile has come yet and one has failed */
var GEOTILES=0;
function geoOffAt(){var e=$('geooff');if(e){e.style.left=GEO_ON?'10px':'200px';e.style.bottom=(10+BOT+(GEO_ON?24:0))+'px'}}
function geoOff(on){var e=$('geooff');if(!e){if(!on)return;e=document.createElement('div');e.id='geooff';e.setAttribute('role','status');stage.appendChild(e)}
 e.textContent=GEO_ON?'Map background not available (the map tiles cannot be loaded). The dairy, its records and every panel are complete.':'Map background not available: this is the drawn chain. The dairy, its records and every panel are complete.';
 e.className=on?'on':'';geoOffAt()}
function geoStyled(){if(GEO_DONE)return;
 try{GEOMAP.getStyle().layers.forEach(function(l){try{
   if(l.id.indexOf('poi')>=0||l['source-layer']==='poi')GEOMAP.setLayoutProperty(l.id,'visibility','none');/* no real business name, at any zoom */
   else if(l.type==='symbol'){if(/country|state/.test(l.id))GEOMAP.setLayoutProperty(l.id,'visibility','none');else if(/label_(city|town|village|other)|place/.test(l.id))GEOMAP.setLayerZoomRange(l.id,7.9,24)}}catch(x){}});
  geoAttach()}catch(e){geoFail('attach: '+e.message)}}
function geoAttach(){
 geoRef();geoDecode();geoStatic();
 /* A reload or a new address cuts off the icon loads in progress; the layers report each as "Failed to fetch".
    That is work given up on purpose, not a fault: nothing is logged for it once the page is being left.
    Icon loads report through the layers' own onIconError (twIconErr below), everything else through onError. */
 addEventListener('beforeunload',function(){window.__twLeaving=true});addEventListener('pagehide',function(){window.__twLeaving=true});
 GEOOV=new deck.MapboxOverlay({interleaved:true,layers:[],onError:function(e){if(!window.__twLeaving)console.error('deck: '+(e&&e.message||e));return true}});GEOMAP.addControl(GEOOV);
 var cc=GEOMAP.getCanvasContainer();cc.appendChild(svg);cc.appendChild(lay);/* above the map canvas: pointer events on the drawing reach MapLibre */
 geoMarkCountry();
 GEO_ON=true;document.body.setAttribute('data-ground','map');setVeil(null);
 GTAGS=document.createElement('div');GTAGS.id='geotags';cc.appendChild(GTAGS);
 GTKC=document.createElement('div');GTKC.id='geotk';GTKC.innerHTML='<h4>Milk tankers on the road</h4><div class="sub">Simulated GPS, a report every 90 s or less</div><div></div>';stage.appendChild(GTKC);
 geoLabels();geoAlarmMarks();/* Stage 3 */geoFolMarks();/* Stage 4 */
 miInit();// MAP INFO hook
 /* Stage 3: the attribution gets its text late: place it again when its size changes */
 var gbr=GEOEL.querySelector('.maplibregl-ctrl-bottom-right');if(gbr&&window.ResizeObserver)new ResizeObserver(function(){GEOINS='';geoInsets()}).observe(gbr);
 GEOMAP.on('move',geoSync);GEOMAP.on('zoom',geoNear);geoNear();
 GEOMAP.on('movestart',function(e){GEOUSER=geoIsUser(e);if(GEOUSER)freeCam()});GEOMAP.on('moveend',geoTilt);
 GEOEL.addEventListener('mousedown',function(){GEODOWN=true},true);GEOEL.addEventListener('touchstart',function(){GEODOWN=true},{capture:true,passive:true});
 window.addEventListener('mouseup',function(){GEODOWN=false});window.addEventListener('touchend',function(){GEODOWN=false});
 GEOEL.addEventListener('wheel',function(){GEOWHEEL=performance.now()},{capture:true,passive:true});GEOEL.addEventListener('dblclick',function(){GEOWHEEL=performance.now()},true);
 GEO_O=-1;sizeNow();geoInitCam();geoSync();textDue=true;dirty=true;render();
 geoDone()}
/* the camera at load, first that applies: geo=lon,lat,zoom, else cam=cx,cy,k (world), else the notice's customer (panel=notice&ncust=), else the stop of view= */
function geoCamPick(geo,cam,ncust){if(geo.length===3&&geo.every(isFinite))return 'geo';if(cam.length===3&&cam.every(function(x){return x>0}))return 'cam';return ncust?'ncust':'view'}
function geoInitCam(){var g=(QG.get('geo')||'').split(',').map(Number),c=(QG.get('cam')||'').split(',').map(Number),k=geoCamPick(g,c,!!geoNoticeCust());
 if(k==='geo'){freeCam();var lv=g[2]>=11;geoFly({center:[g[0],g[1]],zoom:g[2],pitch:lv?0:GVIEW.whole.pitch,bearing:lv?0:GVIEW.whole.bearing},true)}
 else if(k==='cam'){freeCam();geoFly(geoCamFor({cx:c[0],cy:c[1],w:SW/c[2]}),true)}
 else if(k!=='ncust')goPre(curPre||'whole',true);
 GNSEL=null;geoNotice(k==='ncust'?true:false)}/* Stage 4: the customer is marked in every case; the map flies to it only when nothing above it in the order applies */
/* the safety net: the simulator's own drawn chain, exactly as before */
function geoFail(why){if(GEO_DONE)return;GEOWHY=why;try{if(GEOMAP)GEOMAP.remove()}catch(x){}GEOMAP=null;GEOOV=null;
 var was=GEO_ON;if(was){GEO_ON=false;stage.insertBefore(lay,mini);stage.insertBefore(svg,lay);svg.style.opacity=lay.style.opacity=svg.style.pointerEvents=''}
 document.body.setAttribute('data-ground','drawn');if(GEOEL)GEOEL.style.display='none';if(window.console)console.warn('Map ground off: '+why);geoOff(true);if(was)sizeNow();geoDone()}
/* start: the stage holds the map container; while the map loads the drawing stays out of sight */
GEOEL=document.createElement('div');GEOEL.id='geomap';stage.insertBefore(GEOEL,stage.firstChild);
(function(){var e=document.createElement('div');e.id='geoload';e.textContent='Loading the map';stage.appendChild(e);
 e=document.createElement('div');e.id='geonote';e.textContent='Villages are real places. Farms, milk, lots and alarms are synthetic.';stage.appendChild(e)})();
document.body.setAttribute('data-ground','drawn');
if(GEO_WANT&&GP&&GR&&GTG){document.body.classList.add('geowait');geoLoad()}else geoDone();
window.__GEO={get map(){return GEOMAP},get on(){return GEO_ON},get why(){return GEOWHY},get o(){return GEO_O},get v(){return GEOV},scale:GEO_M_PER_UNIT,go:function(n,i){goPre(n,i)},plate:function(){geoPlate()},
 get alarm(){return {v:GAV,cols:GACOL,today:GTODAY,trace:GTR,red:GTRRED,cull:GCULL}},get fol(){return {amb:GTRAMB,abroad:GABA,sel:GNSEL}},today:function(on){geoSwSet(on);GAKEY='';render()},alm:function(id){setAlarm(id)}};
/* === MAP GROUND END === */

