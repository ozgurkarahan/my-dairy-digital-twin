/* ==== The plant model in the map (issue 263, M1; names contract: frontend/twin-dairy/README.md, "The plant model in the map") ====
   The default since 25 Nov 2026 (the owner's word); only &plant=2d (or 0) gives the drawn dairy. Since 26 Nov 2026 (the owner's
   word, issue 270) there is no switch "Drawing | 3D model" on the dairy box's title: the box always shows the model.
   On (no parameter, or &plant=3d), the drawn dairy inside the box (icons, pipes,
   labels, badges, the drawn vehicles there) and the drawn cold store and dock give way to the 3D plant model at the same
   place on the map. The model is the page twin-dairy.html?embed=1&inmap=1 in ONE frame over the drawing's whole view,
   see-through and without pointer events, between the drawing and its labels: the map pans and zooms as before, and the
   rest of the page (views, clock, Play, Follow a lot, the bottom line, the alarm's words) is untouched.
   - The frame gets this page's records and clock with the messages 75-view-3d.js sends to its own frame (v3Records,
     v3Clock), looked at four times a second; it reads nothing the page has already read.
   - On every move (at most once per drawn frame) { src: 'twin', type: 'dairy-inmap', rect, follow }: rect = where the
     model's base plate stands, in CSS pixels of the frame's view, fitted with the plate's aspect into ONE rectangle on the
     map, PIM_BOX (the dairy box widened to take the drawn cold store and dock, the same box as the map's own geoPlate);
     follow = the lot the page follows, or null.
   - (26 Nov 2026, the owner's word, issue 271: the drawn dairy must not be seen) The drawing is put away as soon as the frame
     is made; until the frame answers { type: 'dairy-inmap-ready' } (inmap.js) the box is empty with the note "Opening the
     3D model…". Only when no answer has come after PIM_LATE ms (a missing or broken 3D page) does the drawing come back,
     as the fallback; a late answer still puts the model in. The box's blue frame grows to PIM_BOX; its title line stays.
   - The full-screen 3D (the 2D | 3D switch) wins: while it is on, this frame is put away and nothing is sent to it.
   Off (&plant=2d) nothing is made: no frame, no message, no request. */
var PIM_BOX=[DAIRY[0],DAIRY[1],DOCK[2]+60,DAIRY[3]];/* world units: 3200,900 to 12010,6300 */
/* the plate's width over its height on screen, until the frame says its own (aspect in dairy-inmap-ready): the plate is
   196 m x 136 m (DAIRY.plan.site.plate in twin-dairy/plan.js) seen by inmap.js's orthographic camera at 60 degrees, its
   top face, north edge and 6 m wooden side in the south (inmap.js measures 1.6295) */
var PIM_ASPECT=1.6295;
var PIM_LATE=8000;/* ms without an answer from the frame before the drawing comes back */
var PIM_TITLE=40;/* px kept free at the top of the box for its title line (less on a small box) */
var PIM={t1:0,note:null,alarm:false,pa:false,on:false,frame:null,hello:false,ready:false,hid:false,aspect:PIM_ASPECT,key:'',clk:'',d:null,c:null,m:null,raf:0,iv:0,op:-1,n:0,css:false,marked:false,plate:null,title:null,box:null,rect:null,follow:null};
PIM.plate=svg.querySelector(':scope>rect[x="'+DAIRY[0]+'"][y="'+DAIRY[1]+'"]');
OV.forEach(function(o){if(!PIM.title&&o.x===DAIRY[0]&&o.y===DAIRY[1]&&o.el.querySelector('.rn'))PIM.title=o});
function pimCss(){if(PIM.css)return;PIM.css=true;var s=document.createElement('style');s.id='pim-css';
 s.textContent='#stage.pim [data-pim],#stage.pim #csbox .csbadge,#stage.pim #csbox .cslead{display:none!important}'+
  '#stage.pim.pim-alarm [data-pim-alarm],#stage.pim.pim-alarm .geopulse{visibility:hidden!important}'+
  /* (26 Nov 2026, the owner's word) with the model the box is a soft warm paper with a quiet grey edge, the model's own tones, not the drawing's blue */
  '#stage.pim .geoplate{fill:#F4F2EE!important;stroke:#BDB6AC!important}'+
  '#pim-note{position:absolute;transform:translate(-50%,-50%);background:var(--paper,#fff);border:1px solid var(--line,#c8d3df);border-radius:999px;padding:6px 14px;font-size:13px;white-space:nowrap;pointer-events:none}#pim-note[hidden],#stage.v3d #pim-note{display:none}'+
  '#pim-frame{position:absolute;left:0;top:0;width:100%;height:100%;border:0;background:transparent;pointer-events:none;opacity:0}'+
  '#stage.simdr #pim-frame{width:calc(100% - 376px)}#stage.v3d #pim-frame{display:none}'+
  /* (issue 281) the record card of a thing clicked on the model, the look of the map's info cards (.micard) */
  '#pim-card{z-index:6;max-width:290px;min-width:220px}#pim-card[hidden],#stage.v3d #pim-card,#stage.v3d #pim-ring{display:none}#pim-card:focus{outline:2px solid var(--primary,#0F6CBD);outline-offset:1px}'+
  '#pim-card .pv{display:block;margin:1px 0}#pim-card .pv b{font:700 20px/24px var(--body)}#pim-card .pv small{color:var(--muted);margin-left:4px}'+
  '#pim-card .pb{display:inline-block;margin-left:6px;padding:0 5px;border-radius:4px;font:700 11px/16px var(--body);background:#1d7a4a;color:#fff;vertical-align:2px}#pim-card .pb.no{background:var(--red,#C4314B)}#pim-card .pb.aw{background:#8A96A8}'+
  '#pim-card .pr{display:grid;grid-template-columns:auto 1fr;gap:0 8px;margin:3px 0}#pim-card .pr span:nth-child(odd){color:var(--muted)}'+
  '#pim-card .pw{display:block;margin-top:4px;color:var(--muted);font-style:italic;font-size:13px;line-height:16px}'+
  '#pim-card .pl{display:flex;flex-direction:column;gap:4px;margin-top:6px}#pim-card .pl .btn{text-align:left;font-size:13px}#pim-card .pl .on{font-weight:600;color:var(--primary,#0F6CBD)}'+
  '#pim-ring{position:absolute;z-index:5;box-sizing:border-box;width:20px;height:20px;margin:-10px 0 0 -10px;border:2px solid var(--ink,#16202F);border-radius:50%;background:rgba(255,255,255,.35);pointer-events:none}#pim-ring[hidden]{display:none}';
 document.head.appendChild(s)}
/* no switch on the title line (the owner's word, 26 Nov 2026, issue 270): the drawing only by the address, &plant=2d */
function pimSay(){TW.pim={on:PIM.on,ready:PIM.ready,shown:PIM.hid&&PIM.ready,waiting:PIM.hid&&!PIM.ready,box:PIM.box,rect:PIM.rect,follow:PIM.follow,aspect:PIM.aspect,sent:PIM.n,alarm:PIM.pa,card:typeof PIC!=='undefined'?pimCardSay():null,last:PIM.last||null}}
/* (wave 4 picture pass) while the model shows its four alarm labels (the frame says dairy-inmap-alarm) the map's pulse ring at the dairy and the
   drawing's alarm words kept under the box are put away: label 1 says the same; they come back when the labels go */
/* (26 Nov 2026) and while the frame has not yet answered: from the moment this page's own alarm ring or words would show over the
   model, they wait up to PIM_WAIT ms for the labels (the frame reads the scope first); a plate too small for labels does not wait */
var PIM_WAIT=5000,PIM_TINY=400;
function pimOwn(){return (GAPD&&GAPD.classList.contains('on'))||alm.el.style.visibility==='visible'||trg.el.style.visibility==='visible'}
function pimAlarm(){var up=PIM.on&&PIM.hid&&PIM.op>0,own=up&&pimOwn(),now=performance.now();if(own&&!PIM.own)PIM.t0=now;PIM.own=own;
 var wait=own&&!PIM.alarm&&!!PIM.rect&&PIM.rect.w>=PIM_TINY&&now-PIM.t0<PIM_WAIT,pa=up&&(PIM.alarm||wait)||(PIM.on&&PIM.hid&&!PIM.ready&&pimOwn());if(pa===PIM.pa)return;PIM.pa=pa;stage.classList.toggle('pim-alarm',pa);pimSay()}
/* what gives way: every top-level drawn shape and every fixed label whose middle is inside PIM_BOX (the box itself, its
   title and the alarm's words excepted), the laboratory link into the halls, the alarm ring on the drawn slicer 3 */
function pimBB(e){if(e.tagName==='rect'&&!e.getAttribute('transform')&&e.hasAttribute('width')){var x=+e.getAttribute('x'),y=+e.getAttribute('y');return [x,y,x+(+e.getAttribute('width')),y+(+e.getAttribute('height'))]}
 var r=e.getBoundingClientRect(),M=svg.getScreenCTM();if(!(r.width>0||r.height>0)||!M)return null;M=M.inverse();
 var p=svg.createSVGPoint();p.x=r.left;p.y=r.top;var a=p.matrixTransform(M);p.x=r.right;p.y=r.bottom;var b=p.matrixTransform(M);return [a.x,a.y,b.x,b.y]}
function pimIn(b){var B=PIM_BOX;if(!b)return false;var cx=(b[0]+b[2])/2,cy=(b[1]+b[3])/2;return cx>B[0]&&cx<B[2]&&cy>B[1]&&cy<B[3]&&b[2]-b[0]<=(B[2]-B[0])*1.1&&b[3]-b[1]<=(B[3]-B[1])*1.1}
function pimMark(){if(PIM.marked)return;PIM.marked=true;
 [].forEach.call(svg.children,function(e){var id=e.id;if(e===PIM.plate||e.tagName==='defs'||id==='simveil'||id==='simtanks'||id==='simtrucks')return;
  if(id==='simflows'){[].forEach.call(e.children,function(c){if(c.getAttribute('data-g')==='lab'||pimIn(pimBB(c)))c.setAttribute('data-pim','')});return}
  if(id==='simlablink'||id==='simalarm'||pimIn(pimBB(e)))e.setAttribute('data-pim','')});
 OV.forEach(function(o){if(o.el.classList.contains('alarm'))o.el.setAttribute('data-pim-alarm','');if(o.dyn||o===PIM.title||o.el.classList.contains('alarm'))return;if(inBox(o.x,o.y,PIM_BOX,0))o.el.setAttribute('data-pim','')})}
/* the drawn tankers at the bays and trucks at the dock (and their tags) give way too; those on the drawn roads stay */
function pimVehicles(){function f(p){var m=/translate\(([-\d.]+) ([-\d.]+)\)/.exec(p.g.getAttribute('transform')||''),inn=!!m&&inBox(+m[1],+m[2],PIM_BOX,0);
  if(p.pim!==inn){p.pim=inn;[p.g,p.pill.el].forEach(function(e){if(inn)e.setAttribute('data-pim','');else e.removeAttribute('data-pim')})}}
 for(var i in TKP)f(TKP[i]);for(var j in TRP)f(TRP[j]);
 if(typeof s2Pool!=='undefined'){s2Pool.tk.forEach(f);s2Pool.tr.forEach(f)}}/* the twin draws its vehicles from its own pools (45-s2-cold-store.js) */
function pimHide(on){PIM.hid=on;stage.classList.toggle('pim',on);
 if(PIM.plate)PIM.plate.setAttribute('width',on?PIM_BOX[2]-PIM_BOX[0]:DAIRY[2]-DAIRY[0]);
 PIM.op=-1;applyCam();pimAlarm();pimSay()}/* the labels are laid out again: those the hidden ones covered come back */
/* the note in the middle of the box's part on screen, while the box waits for the model */
function pimNote(on){var n=PIM.note;if(on&&!n){n=PIM.note=document.createElement('div');n.id='pim-note';n.setAttribute('role','status');n.textContent='Opening the 3D model…';n.hidden=true;lay.parentNode.insertBefore(n,lay)}
 if(!n)return;if(on){pimRect();var b=PIM.box,W=PIM.frame.clientWidth,H=PIM.frame.clientHeight,x0=Math.max(0,b.x),x1=Math.min(W,b.x+b.w),y0=Math.max(0,b.y),y1=Math.min(H,b.y+b.h);
  on=x1-x0>170&&y1-y0>40&&!(GEO_ON&&GEO_O<.5);if(on){n.style.left=((x0+x1)/2).toFixed(0)+'px';n.style.top=((y0+y1)/2).toFixed(0)+'px'}}
 if(n.hidden===on)n.hidden=!on}
function pimPost(m){m.src='twin';try{PIM.frame.contentWindow.postMessage(m,location.origin)}catch(e){}}
/* the box and the plate's rectangle, in CSS pixels of the frame's view (the frame covers the drawing's view exactly) */
function pimRect(){var k=SW/cam.w,h=cam.w*SH/SW,x0=cam.cx-cam.w/2,y0=cam.cy-h/2,B=PIM_BOX,s=svg.getBoundingClientRect(),f=PIM.frame.getBoundingClientRect(),ox=s.left-f.left,oy=s.top-f.top;
 var bx=(B[0]-x0)*k+ox,by=(B[1]-y0)*k+oy,bw=(B[2]-B[0])*k,bh=(B[3]-B[1])*k,pad=Math.max(4,bw*.012),top=pad+Math.min(PIM_TITLE,bh*.1);
 var iw=Math.max(1,bw-2*pad),ih=Math.max(1,bh-top-pad),A=PIM.aspect,w=iw/ih>A?ih*A:iw,hh=w/A,r=function(v){return Math.round(v*10)/10};
 PIM.box={x:r(bx),y:r(by),w:r(bw),h:r(bh)};return {x:r(bx+pad+(iw-w)/2),y:r(by+top+(ih-hh)/2),w:r(w),h:r(hh)}}
/* once per drawn frame while on: hide or show the drawing, fade with it, send the rectangle when the view or the lot changed */
function pimLoop(){PIM.raf=0;if(!PIM.on)return;PIM.raf=requestAnimationFrame(pimLoop);
 var hide=(PIM.ready||performance.now()-PIM.t1<PIM_LATE)&&!V3.on;if(hide!==PIM.hid)pimHide(hide);
 pimNote(hide&&!PIM.ready);if(hide)pimVehicles();
 pimCardTick();
 if(!PIM.hello||V3.on){pimAlarm();return}
 var op=PIM.ready?(GEO_ON?Math.max(0,GEO_O):1):0;if(op!==PIM.op){PIM.op=op;PIM.frame.style.opacity=String(op)}pimAlarm();
 /* the tilted country views put the drawing away (GEO_O 0, its view box no longer follows): the model goes with it, no rectangle */
 if(PIM.ready&&op===0)return;
 var fol=FOL>=0&&LOTS[FOL]?LOTS[FOL].id:null,key=[cam.cx,cam.cy,cam.w,SW,SH,fol,PIM.aspect].join();
 if(key===PIM.key)return;PIM.key=key;PIM.rect=pimRect();PIM.follow=fol;PIM.n++;
 pimPost({type:'dairy-inmap',rect:PIM.rect,follow:fol});pimSay()}
/* four times a second: the records when this page has read them again, the clock when it changed (as for the 3D frame) */
function pimFeed(){if(!PIM.on||!PIM.hello||V3.on||!TW.ready||!TW.as_of)return;
 if(PIM.d!==S1.d||PIM.c!==s2Cold||PIM.m!==twMoves){PIM.d=S1.d;PIM.c=s2Cold;PIM.m=twMoves;pimPost(v3Records())}
 var c=v3Clock(GEOSTOP[curPre]?curPre:'whole',true),k=JSON.stringify(c);if(k!==PIM.clk){PIM.clk=k;pimPost(c)}}
function pimSet(on){on=!!on;if(on===PIM.on)return;PIM.on=on;
 if(on){pimCss();
  /* the frame is made once the ground is settled (the map moves the drawing into its own container when it loads) */
  var go=function(){if(!PIM.on)return;pimMark();
   if(!PIM.frame){var f=document.createElement('iframe');f.id='pim-frame';f.title='The dairy as a 3D model on the map';f.setAttribute('aria-hidden','true');f.tabIndex=-1;
    f.src='twin-dairy.html?embed=1&inmap=1'+(TW.run?'&run='+encodeURIComponent(TW.run):'&db='+encodeURIComponent(TW.db||'twin'));
    lay.parentNode.insertBefore(f,lay);PIM.frame=f;PIM.t1=performance.now()}
   PIM.frame.style.display='';PIM.key='';PIM.clk='';PIM.d=PIM.c=PIM.m=null;PIM.op=-1;
   if(!PIM.raf)PIM.raf=requestAnimationFrame(pimLoop);if(!PIM.iv)PIM.iv=setInterval(pimFeed,250);pimFeed()};
  if(GEO_DONE)go();else GEOQ.push(go)}
 else{if(PIM.raf)cancelAnimationFrame(PIM.raf);PIM.raf=0;clearInterval(PIM.iv);PIM.iv=0;if(PIM.hid)pimHide(false);if(PIM.frame)PIM.frame.style.display='none';pimNote(false);PIM.alarm=false;pimAlarm();pimCardClose(false)}
 pimSay()}
window.addEventListener('message',function(e){var d=e.data;if(!PIM.frame||e.source!==PIM.frame.contentWindow||e.origin!==location.origin||!d)return;
 if(d.src==='twin-3d'&&d.kind==='hello'){PIM.hello=true;PIM.key='';PIM.clk='';PIM.d=PIM.c=PIM.m=null;pimFeed()}/* the 3D page listens: records, clock, then the rectangle on the next frame */
 else if(d.type==='dairy-inmap-alarm'){PIM.alarm=!!d.on;pimAlarm()}
 else if(d.type==='dairy-inmap-ready'){if(+d.aspect>0&&isFinite(+d.aspect))PIM.aspect=+d.aspect;PIM.ready=true;PIM.key='';pimNote(false);pimSay()}});
pimSay();
if(!/^(2d|0)$/.test(QG.get('plant')||''))setTimeout(function(){pimSet(true)},0);/* the default; &plant=2d (or 0) keeps the drawing */
/* ==== A click on the plant model: its record card, and Follow its lot (issue 281) ====
   The drawing's pick (a click on a line's band, a pallet cell or a truck followed its lot) finds nothing under the model,
   and the model's frame takes no pointer. So the map keeps the mouse, and a click (no drag) on the model is handed to the
   frame, which says what is under the point (twin-dairy/inmap.js pickAt, synchronous: same origin). The old pick runs
   unchanged unless ALL hold: the model is shown and ready, not the full-screen 3D, not a tilted country view (GEO_O < .5),
   the point is on the frame's view, and the first element there is the drawing (not a tile, badge, marker, the drawer or
   a card). Outside the model's rectangle only a label of the frame is the frame's (no pick); elsewhere the map's own pick.
   - The card: the full-screen 3D's own record card (panels.cardFor), drawn here beside the clicked point, on the first of
     right, left, below, above that stays inside the model's view and clear of the alarm's labels; it moves with the map
     (the point is a fraction of the rectangle: the frame's camera is orthographic and set from it), and is read again
     each time the frame applies a new clock step; it closes when the thing is gone at the clock, on Esc, its ×, a click
     on the model's empty ground or outside it, a tilted view, the full-screen 3D.
   - Follow, as the drawing did when it is plain: a thing with exactly ONE recorded pack lot, while no lot is followed
     and the drawer is not open on another tab (the alarm, the notice, Ask), is followed at once (twFollow: the drawer's
     lot tab, the chain on the map, the amber in the frame). Otherwise (a truck with several lots, another lot followed,
     the alarm's tab open) one button "Follow lot X" per lot, and nothing moves until one is pressed. A lot the page's
     lot list does not hold gets no button. A vat, pasteuriser, silo or tanker has no
     pack lot yet in most cases: the card says so (inmap.js words).
   Checks: TWIN.pim.card = { kind, id, lots, auto, shown, words, x, y } and TWIN.pim.last (the last forwarded click). */
var PIC={el:null,ring:null,a:null,fx:0,fy:0,as:'',fol:null,auto:null,prev:null,pk:'',n:0,sig:''};
function pimDoor(){try{var d=PIM.frame&&PIM.frame.contentWindow&&PIM.frame.contentWindow.DAIRY;return d&&d.inmap&&d.inmap.pickAt?d:null}catch(e){return null}}
function pimCan(){return PIM.on&&PIM.hid&&PIM.ready&&PIM.op>0&&!V3.on&&(!GEO_ON||GEO_O>=.5)&&!!PIM.rect}
function pimFollowed(){return FOL>=0&&LOTS[FOL]?LOTS[FOL].id:null}
function pimCardSay(){var a=PIC.a,e=PIC.el;if(!a)return null;return {kind:a.kind,id:a.id,lots:a.lots.map(function(l){return l.lot}),auto:PIC.auto,words:a.words||'',
 shown:!!e&&!e.hidden&&e.style.visibility!=='hidden',x:e?parseFloat(e.style.left)||0:0,y:e?parseFloat(e.style.top)||0:0,as_of:a.as_of}}
function pimForward(x,y){if(!pimCan())return false;var d=pimDoor();if(!d)return false;
 var e=document.elementFromPoint(x,y);if(!e||!(e===svg||svg.contains(e)))return false;/* a tile, a badge, a marker, the drawer: their own */
 var f=PIM.frame.getBoundingClientRect(),px=x-f.left,py=y-f.top,r=PIM.rect,inside=px>=r.x&&px<=r.x+r.w&&py>=r.y&&py<=r.y+r.h;
 if(px<0||py<0||px>f.width||py>f.height){pimCardClose(false);return false}
 var a=null;try{a=d.inmap.pickAt(px,py,r)}catch(err){console.error(err);return false}
 PIM.last={x:Math.round(px),y:Math.round(py),hit:!!(a&&a.hit),blocked:!!(a&&a.blocked),ready:!(a&&a.ready===false),kind:a&&a.kind||null,id:a&&a.id||null,inside:inside};
 /* a label of the frame (beside the model too) is the frame's: no pick, the card stays; elsewhere outside the model the map's own pick */
 if(a&&!a.hit&&!a.blocked&&!inside){pimCardClose(false);pimSay();return false}
 if(a&&a.hit)pimCardOpen(a,(px-r.x)/r.w,(py-r.y)/r.h);else if(a&&a.ready!==false&&!a.blocked)pimCardClose(false);
 pimSay();return true}
var pimPick0=pick;pick=function(x,y){if(pimForward(x,y))return;return pimPick0.apply(this,arguments)};
/* the card is neither a pick nor a drag of the map; Esc closes it first */
var pimOnUi0=onUi;onUi=function(e){return pimOnUi0(e)||!!(e.target.closest&&e.target.closest('#pim-card'))};
var pimEsc0=miEsc;miEsc=function(){if(PIC.a){pimCardClose(true);return true}return pimEsc0.apply(this,arguments)};
function pimCardMake(){var c=PIC.el=document.createElement('div');c.id='pim-card';c.className='micard';c.hidden=true;c.tabIndex=-1;c.setAttribute('role','region');c.setAttribute('aria-label','Record of the thing clicked on the plant model');
 c.addEventListener('click',function(e){e.stopPropagation();var b=e.target.closest('button');if(!b)return;
  if(b.classList.contains('mix')){pimCardClose(true);return}
  var lot=b.getAttribute('data-pim-lot');if(lot&&LIDX[lot]!=null){twFollow(lot);pimCardFill();pimSay()}});
 ['pointerdown','pointerup','dblclick','wheel'].forEach(function(k){c.addEventListener(k,function(e){e.stopPropagation()},{passive:true})});
 var g=PIC.ring=document.createElement('div');g.id='pim-ring';g.hidden=true;stage.appendChild(g);stage.appendChild(c)}
function pimCardOpen(a,fx,fy){if(!PIC.el)pimCardMake();var first=!PIC.a,d=pimDoor(),s=null;try{s=d&&d.data&&d.data.state}catch(e){}
 PIC.a=a;PIC.fx=fx;PIC.fy=fy;PIC.as=s?s.as_of+'|'+s.records_as_of:a.as_of;PIC.n++;PIC.auto=null;
 if(first)PIC.prev=document.activeElement;
 var one=a.lots.length===1?a.lots[0].lot:null,busy=drw.classList.contains('on')&&TAB!=='lot';/* the drawer open on the alarm, the notice or Ask: not moved */
 if(one&&!pimFollowed()&&!busy&&LIDX[one]!=null){twFollow(one);PIC.auto=one}
 pimCardFill();PIC.el.hidden=false;PIC.pk='';pimCardPlace();try{PIC.el.focus({preventScroll:true})}catch(e){}}
function pimCardClose(back){if(!PIC.a)return;PIC.a=null;PIC.auto=null;if(PIC.el){PIC.el.hidden=true;PIC.el.textContent=''}if(PIC.ring)PIC.ring.hidden=true;
 var p=PIC.prev;PIC.prev=null;if(back&&p&&p.focus&&document.contains(p))try{p.focus({preventScroll:true})}catch(e){}pimSay()}
function pimCardFill(){var a=PIC.a,c=a.card,el=PIC.el,fol=pimFollowed();PIC.fol=fol;PIC.sig=JSON.stringify([a.card,a.lots,a.words]);el.textContent='';
 function add(p,tag,cls,t){var e=document.createElement(tag);if(cls)e.className=cls;if(t!=null)e.textContent=t;p.appendChild(e);return e}
 var x=add(el,'button','mix','×');x.type='button';x.setAttribute('aria-label','Close the record');x.title='Close (Esc)';
 add(el,'h5','',c.kicker);
 if(c.value||c.unit||c.pass!=null){var v=add(el,'span','pv');add(v,'b','',c.value);if(c.unit)add(v,'small','',c.unit);
  if(c.pass!=null)add(v,'span','pb'+(c.pass===false?' no':c.pass===true?'':' aw'),c.pass===true?'PASS':c.pass===false?'FAIL':'RESULT AWAITED')}
 if(c.hold)add(el,'span','mil mired',c.hold);
 if(c.sub)add(el,'span','mis',c.sub);
 if(c.rows.length){var g=add(el,'div','pr');c.rows.forEach(function(r){add(g,'span','',r[0]);add(g,'span','',r[1])})}
 if(c.record)add(el,'span','mig',c.record);
 add(el,'span','mig',c.source_words+(c.note?': '+c.note:''));
 if(a.words)add(el,'span','pw',a.words);
 if(a.lots.length){var l=add(el,'div','pl');a.lots.forEach(function(o){var q=o.pallets!=null?' ('+o.pallets+(o.pallets===1?' pallet':' pallets')+' in the cold store)':o.packs!=null?' ('+o.packs.toLocaleString('en-GB')+' packs)':'';
  if(fol===o.lot)add(l,'span','on','Following lot '+o.lot+q);
  else if(LIDX[o.lot]!=null){var b=add(l,'button','btn','Follow lot '+o.lot+q);b.type='button';b.setAttribute('data-pim-lot',o.lot)}
  else add(l,'span','mig','Lot '+o.lot+q+': not in this run’s lot list')})}
 PIC.pk=''}
/* the alarm's labels in the frame, in the stage's pixels: the card keeps off them */
function pimAlarmRects(ox,oy){var d=pimDoor(),A=[];try{A=d&&d.alarm&&d.alarm.rects?d.alarm.rects():[]}catch(e){}return A.map(function(b){return {x:b.x+ox,y:b.y+oy,w:b.w,h:b.h}})}
function pimCardPlace(){var el=PIC.el,r=PIM.rect;if(!el||!PIC.a||!r)return;
 var f=PIM.frame.getBoundingClientRect(),s=stage.getBoundingClientRect(),ox=f.left-s.left,oy=f.top-s.top,ax=ox+r.x+PIC.fx*r.w,ay=oy+r.y+PIC.fy*r.h;
 var key=[Math.round(ax),Math.round(ay),Math.round(f.width),Math.round(f.height),PIC.n,el.childNodes.length,PIM.pa].join();if(key===PIC.pk)return;PIC.pk=key;
 /* the point gone from the stage (panned away): the card waits; under the drawer (it narrows the model's view): the card stays at the edge, without its ring */
 var view=ax>=ox&&ax<=ox+f.width&&ay>=oy&&ay<=oy+f.height;if(ax<0||ax>s.width||ay<0||ay>s.height){el.style.visibility='hidden';PIC.ring.hidden=true;pimSay();return}
 var w=el.offsetWidth,h=el.offsetHeight,G=18,M=6,X0=ox+M,Y0=oy+M,X1=ox+f.width-M,Y1=oy+f.height-M,A=pimAlarmRects(ox,oy),best=null,bs=Infinity,C=[];
 /* beside the point first (right, left, below, above), then farther and on the diagonals: the nearest place that covers neither the point nor an alarm label */
 [G,G+70,G+150,G+240].forEach(function(g){C.push([ax+g,ay-h/2],[ax-g-w,ay-h/2],[ax-w/2,ay+g],[ax-w/2,ay-g-h],[ax+g,ay+g*.5],[ax-g-w,ay+g*.5],[ax+g,ay-g*.5-h],[ax-g-w,ay-g*.5-h])});
 C.forEach(function(c,i){var x=Math.min(Math.max(c[0],X0),Math.max(X0,X1-w)),y=Math.min(Math.max(c[1],Y0),Math.max(Y0,Y1-h));
  var cover=ax>=x-4&&ax<=x+w+4&&ay>=y-4&&ay<=y+h+4?1e8:0,ov=A.reduce(function(t,b){return t+Math.max(0,Math.min(x+w,b.x+b.w)-Math.max(x,b.x))*Math.max(0,Math.min(y+h,b.y+b.h)-Math.max(y,b.y))},0);
  var sc=cover+ov*50+Math.hypot(x+w/2-ax,y+h/2-ay)+i*.01;if(sc<bs){bs=sc;best=[x,y]}});
 el.style.left=Math.round(best[0])+'px';el.style.top=Math.round(best[1])+'px';el.style.visibility='';
 PIC.ring.style.left=Math.round(ax)+'px';PIC.ring.style.top=Math.round(ay)+'px';PIC.ring.hidden=!view;pimSay()}
/* every drawn frame while a card is open: gone with the model; read again when the frame has applied a new clock step;
   the buttons again when the followed lot changed; placed again when the map moved */
function pimCardTick(){if(!PIC.a)return;if(!pimCan()){pimCardClose(false);return}
 var d=pimDoor(),s=null;try{s=d&&d.data&&d.data.state}catch(e){}
 /* the clock and the records reach the frame apart (a jump: the clock first): read again when either changed */
 var k=s?s.as_of+'|'+s.records_as_of:'';
 if(s&&k!==PIC.as){PIC.as=k;var a=null;try{a=d.inmap.cardOf(PIC.a.kind,PIC.a.id)}catch(e){console.error(e)}
  /* gone: closed, unless the records are later than the clock (a jump back: the new records are still on their way) */
  if(a&&a.ready!==false){if(!a.hit){if(!(String(s.records_as_of)>String(s.as_of))){pimCardClose(false);return}}else{var sig=JSON.stringify([a.card,a.lots,a.words]);PIC.a=a;if(sig!==PIC.sig)pimCardFill()}}}
 else if(pimFollowed()!==PIC.fol)pimCardFill();
 pimCardPlace()}
