/* ==== w1: vehicles from `moves` as of the clock on the history; customer cards after an alarm; vat labels; the drawing covers the map ==== */
/* 1. `moves` gives only what the records hold at its as_of, on the history as on a run: a tanker run from its first recorded
   pickup (its own record is written when it arrives; until then its departure and arrival are calculated), a truck from its
   recorded load start (departure and arrival as planned until recorded). So the history no longer asks a whole day at once,
   nor the next day's trips from 23:00: every read asks `moves` at its own clock time, and while playing the page also asks
   `moves` alone between two full reads (about every 15 simulated minutes at 1 h/s, never two at once, applied only when the
   answer changed). A vehicle is drawn at the clock from the last answer, which is never later than the clock. */
var W1={busy:false,at:-1e9,text:'',ckey:null,cards:[],more:[],svg:null,box:null};TW.w1=W1;
/* test hooks (tests/twin/page/w1_check.py): the room the map leaves for cards, where the drawing's things are, the clock's minute of a time */
W1.room=function(){var r=geoRoom();return {left:r.left,top:r.top,right:r.right,bottom:r.bottom}};W1.geom={PAST:PAST,BRINE:BRINE,COLD:COLD,DOCK:DOCK};W1.minute=function(s){return twMinute(s)};
twMovesFor=function(target){var t=Math.floor(target);return {key:(TW.run?'run:'+TW.run:'db:'+TW.db)+'|'+t,at:twISO(t)}};
/* a full read that ends after a later `moves` answer was applied keeps the later one */
var w1Apply0=twApplyRead;twApplyRead=function(r,exact){
 if(!exact&&twMoves&&W1.at>r.target){var at=W1.at,ma=TW.movesAt;r.reads[7]=twMoves;r.movesKey=twMovesKey;w1Apply0(r,exact);W1.at=at;TW.movesAt=ma;return}
 w1Apply0(r,exact);W1.at=r.target;W1.text='';TW.movesAt=twMoves?r.at:null};
function w1MovesApply(d,t){W1.at=t;TW.movesAt=twISO(t);var s=JSON.stringify(d);if(!W1.text)W1.text=JSON.stringify(twMoves);if(s===W1.text)return;W1.text=s;
 twMoves=d;twDay.moves=d;twMovesKey=twMovesFor(t).key;TW.moves={tanker_runs:(d.tanker_runs||[]).length,trucks:(d.trucks||[]).length};
 SIM.trucks=twTrucks(LIDX);SIM.tankers=twTankers();TKBAY={};SIM.tankers.forEach(function(k,i){TKBAY[i]=k.bay||1});GTRC={};TRUCKS=SIM.trucks.slice();ST=null;
 twMiSync();GLK='';dirty=true;textDue=true}
/* `moves` alone, ahead of the other reads in the browser's queue (the server answers one call at a time; a full read is about ten calls) */
function w1Poll(){if(W1.busy||!twMoves)return;W1.busy=true;var ser=twSerial,t=Math.floor(T);
 twJSON(fetch('/api/moves?'+new URLSearchParams({db:TW.db,as_of:twISO(t),days:4}),{priority:'high'}))
  .then(function(d){if(d&&ser===twSerial&&!TW.busy&&playing&&!TW.run&&t>W1.at)w1MovesApply(d,t)}).catch(function(){}).then(function(){W1.busy=false})}
twBgMaybe=function(){if(TW.run||!playing||!TW.ready||TW.busy||TW.error)return;
 if(!twBg.busy&&Math.abs(T-twBg.applied)>=60){twBg.busy=true;var serial=++twBg.serial,target=Math.floor(T);w1Poll();
  twReadAll(target).then(function(r){if(serial!==twBg.serial||TW.busy)return;twApplyRead(r,false);
    twStatus('Playing. Records as of '+r.at.slice(11,16)+'.',false)})
   .catch(function(e){if(e.noServer)twStatus(TW_NOSRV,true);else twStatus('Records refresh failed: '+e.message+'. Pause to read again.',true)})
   .then(function(){twBg.busy=false});return}
 if(Math.abs(T-W1.at)>=Math.max(15,spd/4))w1Poll()};
/* a truck's times that are still the recorded plan (named by the read). A departure not yet recorded is not drawn as a
   departure: the truck stays at the dock until a read brings its recorded departure (what is recorded at departure, the
   pallets too, is known at departure), then it is on the road from its recorded time. */
var w1Trucks0=twTrucks;twTrucks=function(ix){var out=w1Trucks0(ix),by={};((twMoves||{}).trucks||[]).forEach(function(m){by[m.truck_id]=m});
 out.forEach(function(k){var m=by[k.id];if(!m||!m.planned)return;k.planned=m.planned.slice();
  if(k.planned.indexOf('t_depart')>=0){k.plannedDepart=k.depart;k.depart=k.arrive-.01}});return out};
/* the note of the tanker card (view farms) says how a tanker comes to be drawn. The key's own note keeps its one line: the key
   has to fit in a free corner of the map, a taller key found none in the farms view and was hidden. */
var w1MapSync0=twMapSync;twMapSync=function(){w1MapSync0();var sb=GTKC&&GTKC.querySelector('.sub');
 if(sb&&sb.textContent.indexOf('first recorded pickup')<0)sb.textContent+='. A tanker shows from its first recorded pickup; times not yet recorded are calculated.'};
/* a jump to another time moves the drawing at once, from the trips in memory, and the exact read follows. Those trips now end at
   their as-of time, so an open card of a vehicle would close before the read arrives: while that read is on its way the card
   keeps its last place; the answer then decides. */
var w1MiLL0=miLL;miLL=function(sel,t){var p=w1MiLL0(sel,t),v=sel.kind==='tanker'||sel.kind==='truck';
 if(v&&p){W1.ll=sel.id;W1.llp=p}else if(v&&!p&&(TW.busy||W1.jump)&&!TW.run&&W1.ll===sel.id)return W1.llp;return p};
var w1SetT0=setT;setT=function(v){W1.jump=!TW.run&&!playing;try{w1SetT0(v)}finally{W1.jump=false}};
/* the click cards: what is planned or calculated is said in the card's last line (its grounds), so the cards keep their length.
   A truck: its due time is the recorded plan until the arrival is recorded (the read names it). A tanker: lane s2's two notes. */
var w1MiCard0=twMiCard;twMiCard=function(sel,t){var o=w1MiCard0(sel,t);if(!o||!o.l)return o;var note=[];
 if(sel.kind==='tanker')o.l=o.l.filter(function(x){var c=/^(Left and due times are calculated|End of unloading and litres are calculated)/.test(x);if(c)note.push(x.charAt(0).toLowerCase()+x.slice(1));return !c});
 if(sel.kind==='truck'){var tk=miTruck(sel.id);if(tk&&tk.planned&&tk.planned.indexOf('t_arrive')>=0)note.push('the due time is the planned arrival, recorded when loading started: the arrival is not recorded yet')}
 if(note.length)o.g=(o.g?o.g+'; ':'')+note.join('; ');
 return o};
/* 2. after a lab result on a run, when more than four customers carry a red line (the simulator had four): each marked card is
   shortened (name and town on one line, the red line, the normal-day lines folded: a click on the customer shows them), and is
   placed where it meets no other card, panel or customer mark: beside, above or below its place, then farther out with a thin
   line to its place. The page's own culling runs after and finds no collision. A card with no room at all is not dropped: its
   customer is listed in a small box on the map. */
function w1Marked(){var out=[];for(var id in GAL){var a=GAL[id];if(!a||!a.classList||!a.classList.contains('on')||!/packs/.test(a.textContent))continue;
  var el=a.closest('.geolb'),ll=id==='importer'?GEXPAT:(GPL[id]?[GPL[id].lon,GPL[id].lat]:null),b=a.querySelector('b');if(!el||!ll)continue;
  out.push({id:id,el:el,ll:ll,packs:b?+String(b.textContent).replace(/\D/g,'')||0:0,name:(((el.querySelector('.geon')||{}).textContent||id)+(((el.querySelector('.geot')||{}).textContent||'')?', '+el.querySelector('.geot').textContent:'')).replace(/,(\S)/g,', $1')})}
 return out.sort(function(a,b){return b.ll[1]-a.ll[1]||a.ll[0]-b.ll[0]})}
function w1Lead(list){if(!W1.svg){if(!GEOEL)return;var h=GEOEL.querySelector('.maplibregl-canvas-container')||GEOEL,cv=h.querySelector('canvas');W1.svg=document.createElementNS(NS,'svg');W1.svg.setAttribute('id','w1lead');
   if(cv&&cv.nextSibling)h.insertBefore(W1.svg,cv.nextSibling);else h.appendChild(W1.svg)}
 var s=list.map(function(l){return '<line x1="'+l[0].toFixed(1)+'" y1="'+l[1].toFixed(1)+'" x2="'+l[2].toFixed(1)+'" y2="'+l[3].toFixed(1)+'"/><circle cx="'+l[0].toFixed(1)+'" cy="'+l[1].toFixed(1)+'" r="3"/>'}).join('');
 if(W1.svg.__h!==s){W1.svg.__h=s;W1.svg.innerHTML=s}}
function w1Box(rows,n){if(!W1.box){if(!GEOEL)return null;W1.box=document.createElement('div');W1.box.id='w1more';GEOEL.appendChild(W1.box)}
 var h=n?'<span class="w1n">'+n+' customers received lots of the scope: their cards are shortened. Click a customer for its normal-day figures.</span>'+
  (rows.length?'<b>No room on the map for the card of:</b>'+rows.map(function(m){return '<span class="w1r" data-w1c="'+esc(m.id)+'">'+esc(m.name)+' · <b>'+fmt(m.packs)+'</b> packs</span>'}).join(''):''):'';
 if(W1.box.__h!==h){W1.box.__h=h;W1.box.innerHTML=h;W1.box.style.display=h?'block':'none'}return W1.box}
function w1Try(M,obs,pts,room,mr){var placed=[],lead=[],more=[],G=16;
 M.forEach(function(m){var q=GEOMAP.project(m.ll),px=mr.left+q.x,py=mr.top+q.y,w=m.w,h=m.h,best=null,bs=1e9,others=pts.filter(function(p){return p.id!==m.id});
  if(px<room.left-30||px>room.right+30||py<room.top-30||py>room.bottom+30)return;/* its place is off the screen: nothing to place, as before */
  /* beside, above or below its place first; then the free spot nearest to its place, anywhere in the room the map leaves */
  var C=[[px+16,py-h/2],[px-16-w,py-h/2],[px-w/2,py-16-h],[px-w/2,py+16],[px+16,py-16-h],[px-16-w,py-16-h],[px+16,py+16],[px-16-w,py+16]];
  for(var y=room.top+5;y+h<=room.bottom-5;y+=G)for(var x=room.left+5;x+w<=room.right-5;x+=G)C.push([x,y]);
  C.forEach(function(c){var x=c[0],y=c[1],dist=Math.hypot(Math.max(x-px,0,px-(x+w)),Math.max(y-py,0,py-(y+h)));if(dist<12||dist>=bs)return;
   var r={left:x,top:y,right:x+w,bottom:y+h};
   if(r.left<room.left+4||r.right>room.right-4||r.top<room.top+4||r.bottom>room.bottom-4||hit(r,obs)||hit(r,placed))return;
   var s=dist+(hit(r,others)?120:0);if(s<bs){bs=s;best=r}});
  if(!best){more.push(m);return}
  best.m=m;placed.push({left:best.left-3,top:best.top-3,right:best.right+3,bottom:best.bottom+3,m:m,r:best});var cx=clamp(px,best.left,best.right),cy=clamp(py,best.top,best.bottom);
  if(Math.hypot(cx-px,cy-py)>26)lead.push([px-mr.left,py-mr.top,cx-mr.left,cy-mr.top])});
 return {placed:placed.map(function(p){return p.r}),lead:lead,more:more}}
function w1Cards(){if(!GEOEL||!GEOMAP||!GP)return;var M=w1Marked(),many=(M.length>4||!!(TW.ly&&TW.ly.pills&&M.length))&&GEO_O<.5,c=GEOMAP.getCenter();/* layout L (task L8a, only with layout=b and the map's icons): the badges are placed from one */
 var key=many?[M.map(function(m){return m.id+':'+m.packs}).join(),c.lng.toFixed(5),c.lat.toFixed(5),GEOMAP.getZoom().toFixed(3),GEOMAP.getPitch().toFixed(1),GEOMAP.getBearing().toFixed(1),
  GEOEL.clientWidth,GEOEL.clientHeight,stage.classList.contains('simdr')?1:0,(MICARD&&MISEL&&MICARD.style.visibility==='visible')?MISEL.id:'',(GEOEL.querySelector('.geolb.geosel .geon')||{}).textContent||''].join('|'):'';
 if(key===W1.ckey)return;W1.ckey=key;
 /* the map's markers are moved after this call when the camera has just moved: place once more when they have settled */
 if(many&&key!==W1.again)requestAnimationFrame(function(){requestAnimationFrame(function(){if(W1.ckey!==key)return;W1.again=key;W1.ckey=null;dirty=true;geoCull()})});
 W1.cards.forEach(function(m){m.el.classList.remove('w1c','w1off');if(m.el.firstChild)m.el.firstChild.style.translate=''});W1.cards=[];W1.more=[];
 GEOEL.classList.toggle('w1many',many);
 if(!many){w1Lead([]);w1Box([],0);return}
 var room=geoRoom(),mr=GEOEL.getBoundingClientRect(),obs=[],pts=[],rc=$('simrclock');
 if(rc&&rc.style.display!=='none'){var q0=rc.getBoundingClientRect();if(q0.width>1)obs.push(q0)}
 miKeep(obs);if(GTKC&&GTKC.classList.contains('on'))obs.push(GTKC.getBoundingClientRect());var sw=geoSwRect();if(sw)obs.push(sw);
 ['geokey','geonote','geotoday'].forEach(function(id){var e=$(id);if(e&&getComputedStyle(e).display!=='none'){var r=e.getBoundingClientRect();if(r.width>1)obs.push(r)}});
 var at=GEOEL.querySelector('.maplibregl-ctrl-bottom-right');if(at){var ar=at.getBoundingClientRect();if(ar.width>1)obs.push(ar)}
 /* the dairy's card opens to the upper right of the dairy, or to the upper left when the right has no room (miDairySide): the side it will take is kept free */
 var d=GLBL.dairy;if(d&&d.firstChild){var dr=d.firstChild.getBoundingClientRect();
  if(dr.width>1&&GPL.dairy&&GEOEL.classList.contains('geodet')&&!GEOEL.classList.contains('geofst')){var dq=GEOMAP.project([GPL.dairy.lon,GPL.dairy.lat]),ax=mr.left+dq.x+10,by=mr.top+dq.y-4,dw=d.firstChild.offsetWidth,dh=d.firstChild.offsetHeight;
   var left=ax+dw>room.right-2&&ax-30-dw>=room.left;obs.push(left?{left:ax-30-dw-6,right:ax-30+6,top:by-dh-6,bottom:by+6}:{left:ax-6,right:ax+dw+6,top:by-dh-6,bottom:by+6})}
  else if(dr.width>1)obs.push(dr)}
 if(MILBL&&MILBL.firstChild){var lr=MILBL.firstChild.getBoundingClientRect();if(lr.width>1&&!MILBL.classList.contains('geooff'))obs.push(lr)}
 GP.places.forEach(function(p){if(p.type!=='customer'&&p.type!=='dairy')return;var q=GEOMAP.project([p.lon,p.lat]);pts.push({id:p.id,left:mr.left+q.x-15,right:mr.left+q.x+15,top:mr.top+q.y-15,bottom:mr.top+q.y+15})});
 M.forEach(function(m){m.el.classList.add('w1c');m.el.classList.remove('w1off','geooff');m.box=m.el.firstChild;m.box.style.translate=''});
 /* the other labels on the map (the ways out of the country, the laboratory): a card does not cover them */
 [].forEach.call(GEOEL.querySelectorAll('.geolb'),function(e){if(e===d||e===MILBL||e.classList.contains('w1c')||e.classList.contains('geooff')||e.classList.contains('geofarm')||e.classList.contains('georound'))return;
  var cs=getComputedStyle(e);if(cs.display==='none'||cs.visibility==='hidden')return;var r=(e.firstChild||e).getBoundingClientRect();if(r.width>1&&r.height>1)obs.push(r)});
 var box=w1Box([],M.length),br=box?box.getBoundingClientRect():null;if(br&&br.width>1)obs.push(br);
 M.forEach(function(m){var r=m.box.getBoundingClientRect();m.r0=r;m.w=r.width;m.h=r.height});
 var res=w1Try(M,obs,pts,room,mr);
 if(res.more.length&&box){w1Box(res.more,M.length);/* the list takes room: place once more around it */
  var b2=box.getBoundingClientRect();obs=obs.filter(function(o){return o!==br});obs.push({left:b2.left,right:b2.right,bottom:b2.bottom,top:b2.top-18});
  res=w1Try(M,obs,pts,room,mr);w1Box(res.more,M.length)}
 /* the card's own CSS shift, if it has one, stays: the move is given as `translate`, which adds to it */
 res.placed.forEach(function(r){var m=r.m;m.box.style.translate=Math.round(r.left-m.r0.left)+'px '+Math.round(r.top-m.r0.top)+'px'});
 res.more.forEach(function(m){m.el.classList.add('w1off')});
 W1.cards=M;W1.more=res.more.map(function(m){return m.id});w1Lead(res.lead);
 TW.w1cards={marked:M.map(function(m){return m.id}),placed:res.placed.map(function(r){return r.m.id}),listed:W1.more.slice(),runs:(TW.w1cards?TW.w1cards.runs:0)+1,
  rects:res.placed.map(function(r){return [r.m.id,Math.round(r.left),Math.round(r.top),Math.round(r.right),Math.round(r.bottom),Math.round(r.m.r0.left),Math.round(r.m.r0.top)]})}}
var w1Cull0=geoCull;geoCull=function(){try{w1Cards()}catch(x){if(!W1.err){W1.err=String(x);console.error('w1 cards: '+x)}}w1Cull0()};
/* 3. vat labels: "Vat 4 M2676-28 ·" over "since 07:45 · 20,375 L" in a narrower box, so that the label of the vats beside the
   pasteuriser and the brine baths crosses neither. The words and their order are unchanged. The pasteuriser's record badge
   moves from the right of the pasteuriser (where the vat labels are) to its left. On a drawing too small for it, a vat label
   that would still cross the pasteuriser, its badge or the brine baths gives way, as labels already do for one another (cull). */
CSAT.PAST=[PAST[0]-185,PAST[1]-150];
var w1Keep=[PAST,BRINE].map(function(p){return svg.querySelector('g.pl[transform^="translate('+p[0]+' '+p[1]+')"]')}).filter(Boolean),w1VatOV=[];
var w1CullOV0=cull,w1Range=document.createRange();cull=function(){w1CullOV0();var ks=null;
 w1VatOV.forEach(function(o){var e=o.el;if(e.classList.contains('cull')||e.offsetParent===null)return;
  if(!ks){ks=w1Keep.map(function(g){return g.getBoundingClientRect()});var b=CSB&&CSB.PAST;if(b&&b.style.display!=='none'){var br=b.getBoundingClientRect();if(br.width>1)ks.push(br)}
   ks=ks.map(function(r){return {left:r.left-1,right:r.right+1,top:r.top-1,bottom:r.bottom+1}})}
  w1Range.selectNodeContents(e);/* the words' own box: the label's box is wider than its words */
  if(hit(w1Range.getBoundingClientRect(),ks))e.classList.add('cull')})};
OV.forEach(function(o){if(!o.dyn&&o.x===VATX&&VATY.some(function(y){return o.y===y+158})){o.el.classList.add('w1vat');o.el.style.maxWidth='140px';o.ax=-47;w1VatOV.push(o)}});
var w1SetK0=setK;setK=function(k,v){var ch=KVAL[k]!==v;w1SetK0(k,v);
 if(ch&&k.charCodeAt(0)===115&&k.slice(0,4)==='s1vt'&&typeof v==='string'){var i=v.indexOf(' · since '),a=KEYS[k];
  if(i>0&&a)for(var j=0;j<a.length;j++)a[j].innerHTML='<span class="w1nb">'+esc(v.slice(0,i+2))+'</span> <span class="w1nb">'+esc(v.slice(i+3))+'</span>'}};
/* 4. on the map ground the drawing of the dairy, the cold store and the loading dock covers the base map under it (street
   names showed through): the dairy's plate is opaque, the cold store and the dock stand on an opaque ground of their own */
(function(){var pl=svg.querySelector(':scope>rect[x="'+DAIRY[0]+'"][y="'+DAIRY[1]+'"]');
 if(pl){var r=document.createElementNS(NS,'rect'),x0=DAIRY[2]-120,y0=Math.min(COLD[1],DOCK[1])-50,x1=DOCK[2]+45,y1=Math.max(COLD[3],DOCK[3])+50;
  r.setAttribute('class','w1back');r.setAttribute('x',x0);r.setAttribute('y',y0);r.setAttribute('width',x1-x0);r.setAttribute('height',y1-y0);r.setAttribute('rx',70);pl.parentNode.insertBefore(r,pl)}
 OV.forEach(function(o){if(!o.dyn&&o.x===DOCK[2]&&o.y===DOCK[1])o.el.classList.add('w1bk')});
 var css=document.createElement('style');css.textContent=
  '#simmap .w1back{display:none;fill:#F6F9FD;stroke:#C9D8EA;stroke-width:6}body[data-ground=map] #simmap .w1back{display:inline}body[data-ground=map] #simmap .geoplate{fill-opacity:1}'+
  'body[data-ground=map] .simc.lb.w1bk{background:rgba(246,249,253,.94);border-radius:8px;padding:2px 8px 3px;-webkit-text-stroke:0}'+
  '.simc.lb.w1vat .n{display:inline;margin-left:4px;font-size:11px;letter-spacing:-.1px}.w1nb{white-space:nowrap}'+
  '#w1lead{position:absolute;left:0;top:0;width:100%;height:100%;pointer-events:none;overflow:visible}#w1lead line{stroke:#A4262C;stroke-width:1.2;stroke-dasharray:3 3}#w1lead circle{fill:#A4262C}'+
  '.w1many .geolb.w1c .geok,.w1many .geolb.w1c .geoh{display:none!important}.w1many .geolb.w1c .geon,.w1many .geolb.w1c .geot{display:inline}.w1many .geolb.w1c .geot::before{content:" · "}'+
  '.w1many .geolb.w1c .geoal{white-space:nowrap;max-width:none;font-size:13px;line-height:16px}.w1many .geolb.w1c>div{font-size:13px;line-height:16px}.w1many .geolb.geocard.w1c>div{max-width:none;white-space:nowrap}.w1many .geolb.geocard.w1c .geot br{display:none}'+
  'body.geolookC:not(.geocards-today) .w1many .geolb.geoplace.w1c .geon{font:600 13.5px/17px var(--body)}body.geolookC:not(.geocards-today) .w1many .geolb.geoplace.w1c>div{background:rgba(255,255,255,.93)}'+
  '.geolb.w1off{visibility:hidden!important}'+
  '#w1more{position:absolute;left:10px;bottom:34px;z-index:3;display:none;max-width:330px;background:rgba(255,255,255,.94);border:1px solid rgba(22,32,47,.12);border-left:3px solid #D13438;border-radius:8px;padding:4px 9px;font-size:12.5px;line-height:16px;color:var(--ink);pointer-events:none}'+
  '#w1more .w1n{display:block;color:var(--muted)}#w1more .w1r{display:block}#w1more>b{display:block;color:#A4262C;margin-top:2px}';
 document.head.appendChild(css)})();
/* ==== w1 end ==== */
