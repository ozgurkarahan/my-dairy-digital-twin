/* ==== v3: the dairy in 3D, as another way to look inside the dairy (#203) ====
   A switch 2D | 3D at the top left of the stage, shown while the dairy's drawing is in view. 3D shows the page
   twin-dairy.html, the new live dairy (#226; since wave 4, #265), in a frame that takes the drawing's place; the top row,
   the tiles, the clock and the sheet stay. The old page twin-3d.html (#203) is deleted since 26 Nov 2026 (#273);
   v3 in the address no longer chooses a page.
   The frame is made on the first click on 3D: until then this block asks for nothing and draws nothing but the switch.
   One clock, this page's: the frame gets the clock (and the view) when it changed, looked at four times a second,
   and the records each time this page has read them (the dairy, the cold store's pallets, the trips, a person's
   production stops, the lines). The 3D page reads nothing itself. It sends back the keys pressed while it has the
   focus, which are replayed here so this page's own key handler does the rest, a time to go to, and a tap.
   Nothing else in the page is changed: every value is read where the page already keeps it. */
var V3={on:false,frame:null,ready:false,drawn:false,view:'whole',sent:'',d:null,c:null,m:null,box:null,note:null};
(function(){var b=document.createElement('div');b.id='v3-switch';b.setAttribute('role','group');b.setAttribute('aria-label','The dairy in two or three dimensions');b.hidden=true;
 b.innerHTML='<button type="button" class="btn sel" data-v3="2d" aria-pressed="true" title="The drawn plant">2D</button><button type="button" class="btn" data-v3="3d" aria-pressed="false" title="The dairy in 3D, same clock, same records">3D</button>';
 /* the stage's own pointer handlers (pan, zoom, the map) leave the switch alone */
 ['mousedown','pointerdown','pointerup','mouseup','touchstart','dblclick','wheel'].forEach(function(t){b.addEventListener(t,function(e){e.stopPropagation()},t==='touchstart'||t==='wheel'?{passive:true}:false)});
 b.addEventListener('click',function(e){var t=e.target.closest('button');if(!t)return;e.stopPropagation();v3Set(t.getAttribute('data-v3')==='3d')});
 stage.appendChild(b);V3.box=b;
 /* Space and Enter on the switch are its own (the page's key handler would take Space for Play) */
 if(typeof LYKEYLOCAL!=='undefined')LYKEYLOCAL.push('#v3-switch')})();
/* is the dairy's drawing what the person is looking at? a dairy view, or the drawing shown on the map, or the plant close on the drawn ground */
function v3Inside(){if(V3.on||GEOSTOP[curPre])return true;if(GEO_ON)return GEO_O>=.5;
 return lvNow>=2&&cam.cx>DAIRY[0]&&cam.cx<DAIRY[2]&&cam.cy>DAIRY[1]&&cam.cy<DAIRY[3]}
function v3Post(m){m.src='twin';V3.frame.contentWindow.postMessage(m,location.origin)}
function v3Set(on){on=!!on;if(on===V3.on)return;V3.on=on;stage.classList.toggle('v3d',on);
 [].forEach.call(V3.box.children,function(x){var s=(x.getAttribute('data-v3')==='3d')===on;x.classList.toggle('sel',s);x.setAttribute('aria-pressed',s?'true':'false')});
 if(on){V3.view=GEOSTOP[curPre]?curPre:'whole';
  if(!V3.frame){var n=document.createElement('div');n.id='v3-note';n.setAttribute('role','status');n.textContent='Opening the dairy in 3D…';stage.appendChild(n);V3.note=n;
   var f=document.createElement('iframe');f.id='v3-frame';f.title='The dairy in 3D';f.src='twin-dairy.html?embed=1&view='+V3.view+(TW.run?'&run='+encodeURIComponent(TW.run):'&db='+encodeURIComponent(TW.db))+(QG.get('eye')==='0'?'&eye=0':'')+(QG.get('drive')==='1'?'&drive=1'+(+QG.get('drive_ms')?'&drive_ms='+(+QG.get('drive_ms')):''):'');stage.appendChild(f);V3.frame=f}/* the new live dairy (#226), which reads the silos itself and so needs the run or db */
  else{V3.sent='';v3Tick()}}
 else if(V3.frame&&V3.ready)v3Post(v3Clock(V3.view,false));
 if(V3.note)V3.note.hidden=!on||V3.drawn;TW.v3={on:V3.on,ready:V3.drawn}}
/* four times a second: show or hide the switch; while 3D is shown, hand over what changed */
function v3Tick(){var show=v3Inside();if(V3.box.hidden===show)V3.box.hidden=!show;
 if(!V3.on||!V3.ready||!TW.ready||!TW.as_of)return;
 /* a view that is not inside the dairy (the whole chain, the farms, the customers) is a 2D view */
 if(curPre&&!GEOSTOP[curPre]){v3Set(false);return}
 if(GEOSTOP[curPre])V3.view=curPre;
 if(V3.d!==S1.d||V3.c!==s2Cold||V3.m!==twMoves){V3.d=S1.d;V3.c=s2Cold;V3.m=twMoves;
  v3Post(v3Records())}
 var c=v3Clock(V3.view,true),k=JSON.stringify(c);
 if(k!==V3.sent){V3.sent=k;v3Post(c)}}
/* the two hand-overs, one shape for both frames (this one and the plant model in the map, 77-plant-in-map.js) */
function v3Records(){return {kind:'records',as_of:TW.as_of,dairy:S1.d,cold:s2Cold,moves:twMoves,holds:S1.holds,lines:(twPlant&&twPlant.equipment)||[],lab:twLab,cleanSheets:s5Raw}}/* lab and clean-sheets as this page last read them (the new live dairy uses them; the old page ignores them) */
function v3Clock(view,shown){return {kind:'clock',T:T,playing:playing,spd:spd,run:!!TW.run,view:view,shown:shown}}
setInterval(v3Tick,250);
window.addEventListener('message',function(e){var d=e.data;if(!V3.frame||e.source!==V3.frame.contentWindow||e.origin!==location.origin||!d||d.src!=='twin-3d')return;
 if(d.kind==='hello'){V3.ready=true;V3.sent='';V3.d=V3.c=V3.m=null;v3Tick()}/* the 3D page listens from now on: the records, then the clock */
 else if(d.kind==='ready'){V3.drawn=true;if(V3.note)V3.note.hidden=true;TW.v3={on:V3.on,ready:true}}
 else if(d.kind==='go'){if(Number.isFinite(d.minute)){setPlay(false);twGo(d.minute)}}
 else if(d.kind==='key'){if(/^( |[0-6]|ArrowLeft|ArrowRight|Escape)$/.test(String(d.key)))window.dispatchEvent(new KeyboardEvent('keydown',{key:d.key,code:String(d.code||''),bubbles:true,cancelable:true}))}
 else if(d.kind==='tap')window.dispatchEvent(new PointerEvent('pointerdown',{bubbles:true}))});/* a tap in the 3D closes an open box of the top row, as a tap on the drawing does */
TW.v3={on:false,ready:false};
if(QG.get('mode')==='3d')setTimeout(function(){v3Set(true)},0);/* test and link: open in 3D */
