/* ---------- loop and start ---------- */
var sliding=false;$('simsl').addEventListener('pointerdown',function(){sliding=true});window.addEventListener('pointerup',function(){sliding=false});
function frame(){var pn=performance.now();if(dirty){dirty=false;var s=derive(T);if(textDue||Math.abs(pn-lastText)>=250){text(T,s);lastText=pn;textDue=false}motion(T,s)}}
function loop(now){var dt=Math.min(.25,Math.max(0,(now-lastNow)/1000));lastNow=now;
 tick();if(playing)phase+=dt*FLOWPX;
 stepCam(now);frame();
 if(playing)flowStep();
 requestAnimationFrame(loop)}
/* play goes on in a tab that gets no animation frames (hidden, in the background): the timer moves the clock and draws only
   when no frame has run for 500 ms; while frames run, loop does both and a second draw would be wasted (#187) */
setInterval(function(){if(playing&&performance.now()-lastNow>=500){tick();frame()}},250);
/* The page draws on animation frames. A tab that gets none (hidden, in the background, or an embedded pane that is not
   shown while the browser still reports it visible) never drew a read that arrived after the first draw (the Supervisor's
   procedure, the list of documents) until the next reread (#63, the lead's findings on the rebased branch). So
   TWIN.lib.redraw also starts ONE timer: if no frame has drawn the page within TW_DRAW_WAIT ms (dirty is still set), the
   timer draws it, whatever document.hidden says. With frames, the frame draws first and the timer finds nothing to do:
   no double draw, and no timer at all while nothing asks for a redraw. */
var twHiddenTimer=0,TW_DRAW_WAIT=400;
function twDrawHidden(){if(twHiddenTimer)return;twHiddenTimer=setTimeout(function(){twHiddenTimer=0;if(dirty)frame()},TW_DRAW_WAIT)}
var QP=new URLSearchParams(location.search);
function parseClock(s){var m=/^D(-?\d+)T(\d{1,2}):(\d{2})$/.exec(s||'');if(!m)return null;return ((+m[1]+7)*24+(+m[2]))*60+(+m[3])}
if(window.ResizeObserver){var ro=new ResizeObserver(function(){sizeNow();layTl()});ro.observe(stage)}else window.addEventListener('resize',function(){sizeNow();layTl()});
var vw=QP.get('view');vw=ALIAS[vw]||vw;if(!PRE[vw])vw='whole';
sizeNow();layTl();goPre(vw,true);
/* test-only: ?cam=cx,cy,k (world centre and px per unit) */
var cq=(QP.get('cam')||'').split(',').map(Number);if(cq.length===3&&cq.every(function(x){return x>0})){freeCam();cam.cx=cq[0];cam.cy=cq[1];cam.w=SW/cq[2];applyCam()}
twInstallControls();
var c0=QP.has('as_of')?twMinute(QP.get('as_of')):parseClock(QP.get('clock'));c0=c0==null?13440:c0;
/* a run is never advanced from the address: a later time is read at the run's clock, and Jump moves it (twin-agents.js) */
if(TW.run&&window.TWA&&Number.isFinite(c0))TWA.load(c0,QP.has('as_of')||QP.has('clock'));else if(TW.run&&Number.isFinite(c0))twNoAgents(c0);else twGo(c0);
/* twin-agents.js did not load: never advance from the address either; read at the run's clock (or earlier when asked) and say so */
async function twNoAgents(c0){var t=$('twin-tools'),n=document.createElement('p');n.id='tw-noagents';n.setAttribute('role','alert');n.style.cssText='margin:0;padding:5px 12px;background:#FFF1F1;border-bottom:1px solid #A4262C;font-size:13px';
 n.textContent='The agents’ controls could not be loaded. The run is read at its own clock; the address does not move it.';if(t)t.after(n);
 var cur=null;try{var r=await fetch('/api/cases?'+new URLSearchParams({run:TW.run,as_of:twISO(0)})),b=await r.json();cur=r.ok&&b&&b.cursor?b.cursor:null}catch(e){}
 if(!cur){twStatus('The run’s clock could not be read. Refresh records to try again.',true);return}
 TW.cursor=cur;twGo(Math.min(c0,twMinute(cur)))}
var sp=+QP.get('speed');if(sp>0){setSpd(sp);if(!TW.run)setPlay(true)}/* the address never plays a run */
if(QP.get('panel')==='assumptions')openAsm('asm');
setAlarm('none',true);
var asq=QP.get('asel');if(asq&&LIDX[asq]!=null)ASEL=LIDX[asq];/* test-only: a lot picked in the alarm grid */
var ncq=QP.get('ncust');if(ncq)NCUST=ncq;
if(QP.get('panel')==='alarm')openTab('alarm');else if(QP.get('panel')==='notice')openTab('not');else if(QP.get('panel')==='ask')openTab('ask');/* shows the Ask tab; never sends */
var lq=QP.get('lot');if(lq&&LIDX[lq]!=null)follow(LIDX[lq]);
valFit();render();VALINST=false;
var dsq=+QP.get('dscroll');if(dsq>0)drw.scrollTop=dsq;/* test-only: scroll the drawer for screenshots */requestAnimationFrame(loop);
window.__SIM={setT:setT,render:render,goPre:goPre,fold:fold,cull:cull};
})();
/* === PLANT SIMULATOR END === */
