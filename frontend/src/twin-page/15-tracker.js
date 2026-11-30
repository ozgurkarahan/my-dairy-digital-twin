/* ---------- the lot tracker: one lot followed from its line to the customers ---------- */
/* the moves of one lot at t: places, cumulative deliveries per customer, packs made */
function lotFold(li,t){var ti=Math.floor(t),P={},D={dc:0,wh:0,cg:0,importer:0},pk=0,l=LEV[li]||[];
 for(var i=0;i<l.length;i++){var e=l[i];if(e[0]>ti)break;var a=amt(e,ti);if(!a)continue;if(e[4])P[e[4]]=(P[e[4]]||0)-a;if(e[5])P[e[5]]=(P[e[5]]||0)+a;if(e[2]==='delivered')D[e[5]]=(D[e[5]]||0)+a;if(e[2]==='packed')pk+=a}
 var road=0,cust=0,gone=0;for(var k in P){if(k.indexOf('road_')===0)road+=P[k];else if(ZONE[k]==='customer')cust+=P[k];else if(ZONE[k]==='nobody')gone+=P[k]}
 return {P:P,D:D,packed:pk,cold:P.cold||0,held:P.cold_held||0,road:road,cust:cust,gone:gone}}
function partsOf(f){return {cold:f.cold,held:f.held,road:f.road,dc:f.D.dc||0,wh:f.D.wh||0,cg:f.D.cg||0,importer:f.D.importer||0}}
function delRows(li,t){var ti=Math.floor(t);return (TRL[li]||[]).filter(function(r){return ti>=r.tr.loadStart}).map(function(r){var tr=r.tr,dl=0;
 (DELEV[tr.id]||[]).forEach(function(e){if(e[3]===li)dl+=amt(e,ti)});
 return {tr:tr,packs:ti<tr.depart?lotOnTruck(tr,li,ti):r.packs,del:dl,st:ti<tr.depart?'loading':(ti<tr.arrive?'on the road':'delivered '+fmtDT(tr.arrive))}})}
function hm(t){var ti=Math.floor(t),m=ti-(dayOf(ti)+7)*1440;return pad(Math.floor(m/60))+':'+pad(m%60)}
function fmtDT(t){var d=dayOf(Math.floor(t)),dt=new Date(D0+d*86400000);return WD[dt.getUTCDay()]+' '+dt.getUTCDate()+' '+MON[dt.getUTCMonth()]+' '+hm(t)}
function palS(n){var p=Math.ceil(n/1200);return fmt(p)+' pallet'+(p===1?'':'s')}
var drw=document.createElement('aside');drw.id='simdrawer';
drw.innerHTML='<div class="simdh"><div class="simtabs"><button data-tab="alarm">The alarm</button><button data-tab="lot">Follow a lot</button><button data-tab="not">The notice</button><button data-tab="ask">Ask</button></div><button class="btn" id="simdrx">Close</button></div><div id="simpK" class="simpane" style="display:none"></div>'+
 '<div id="simpA" class="simpane"><div id="simahd"></div><section><h4>What has happened</h4><div id="simalog"></div></section>'+
 '<section><h4>The lots</h4><p class="sub">25 Oct to 3 Nov. Only known lots are drawn. Rule totals below cover all visible history.</p><div id="simagrid" class="simlg"></div><div class="simgl"><span class="shn">each day: shift A, then shift B</span><span><i class="ka"></i>affected</span><span><i class="ku"></i>uncertain</span><span><i class="ks"></i>suspect</span><span><i class="kc"></i>clear</span><span class="shn">click a lot for its recorded trace</span></div><p id="simacnt" class="simcnt"></p><div id="simasel"></div></section>'+
 '<section id="simasecD"></section><section id="simasecCall"><h4>Customers in the trace</h4><p class="sub">Affected or uncertain lots, from the dairy’s despatch records</p><div id="simacall"></div></section>'+
 '<section id="simasecClock"><h4>The recall clock</h4><p class="sub">illustrative figures</p><div id="simaclock"></div></section><section id="simasecBlank"><h4>Without narrowing</h4><div id="simablank"></div></section></div>'+
 '<div id="simpN" class="simpane"></div><div id="simpL" class="simpane"><div id="simgrid" class="simlg"></div><div class="simgl"><span class="shn">each day: shift A, then shift B</span><span><i class="k1"></i>at the dairy</span><span><i class="k2"></i>left the dairy</span><span><i class="k3"></i>being packed</span><span><i class="k4"></i>not packed yet</span></div>'+
 '<section id="simrec"></section><div id="simtrace" class="simtrace"></div>'+
 '<section><h4>Where its packs are now</h4><p class="sub">from the dairy’s own records</p><div class="simbar" id="simbc"></div><div class="simleg" id="simlc"></div></section>'+
 '<section class="est"><h4>Past the customer’s door</h4><p class="sub">an estimate: only the simulator knows this</p><div class="simbar" id="simbd"></div><div class="simleg" id="simld"></div></section>'+
 '<section><h4>Hour by hour</h4><p class="sub">click to move the clock</p><svg id="simch" viewBox="0 0 320 108" width="320" height="108"></svg></section>'+
 '<section><h4>Deliveries</h4><p class="sub">the dairy’s despatch records</p><div id="simdel"></div></section>'+
 '<section><h4>Back to the farm</h4><p class="sub">from the production records and the milk collection system</p><div id="simfarm"></div></section></div>';
stage.appendChild(drw);
var GDAYS=[-7,-6,-5,-4,-3,-2,-1,0,1,2],GCELL={};
/* a lot grid: 5 lines x 10 days x 2 shifts (A then B); returns {lotIndex: cell} */
function makeLotGrid(el){var map={},h='<div class="simgh">Day</div>'+GDAYS.map(function(d){return '<div class="simgh s2">'+(d<0?MINUS+(-d):(d>0?'+'+d:'0'))+'</div>'}).join('');
 for(var n=1;n<=5;n++){h+='<div class="simgr">Line '+n+'</div>';GDAYS.forEach(function(d){['A','B'].forEach(function(sh){var li=-1;SIM.lots.forEach(function(l,i){if(l.line===n&&l.day===d&&(l.shift||'A')===sh)li=i});h+='<div class="simgc sh'+sh+'"'+(li>=0?' data-li="'+li+'" title="'+SIM.lots[li].id+'"':'')+'><i></i></div>'})})}
 el.innerHTML=h;[].slice.call(el.querySelectorAll('.simgc[data-li]')).forEach(function(c){map[c.getAttribute('data-li')]=c});return map}
GCELL=makeLotGrid($('simgrid'));var AGRID=makeLotGrid($('simagrid'));
$('simagrid').onclick=function(e){var c=e.target.closest('.simgc[data-li]');if(c){ASEL=+c.getAttribute('data-li');textDue=true;dirty=true;render()}};
drw.querySelector('.simtabs').onclick=function(e){var b=e.target.closest('[data-tab]');if(b)openTab(b.getAttribute('data-tab'))};
$('simgrid').onclick=function(e){var c=e.target.closest('.simgc[data-li]');if(c)follow(+c.getAttribute('data-li'))};
$('simdrx').onclick=function(){closeDrawer()};
$('simch').addEventListener('click',function(e){var r=this.getBoundingClientRect();setT(Math.round(clamp((e.clientX-r.left)/r.width,0,1)*TMAX/5)*5);render()});
var RBADGE=LANES.map(function(l,i){var n=NODES.filter(function(q){return q.lane===i&&q.col===0})[0],b=L('',n.x-n.w/2-40,n.y,{cls:'simbadge red',ax:-100,ay:-50,lod:1,pr:9,c:RED,pw:150});b.el.style.display='none';return b});
var RIPB=L('',(RIPEN[0]+RIPEN[2])/2,RIPEN[1]-40,{cls:'simbadge red nw',ay:-100,lod:1,pr:9,c:RED});RIPB.el.style.display='none';
var BADGE=LANES.map(function(l,i){var n=NODES.filter(function(q){return q.lane===i&&q.col===0})[0],b=L('',n.x-n.w/2-40,n.y,{cls:'simbadge',ax:-100,ay:-50,lod:1,pr:8,c:AMB,pw:150});b.el.style.display='none';return b});
var CHD={};
function chartData(li){if(CHD[li])return CHD[li];var a=[];for(var t=0;t<=TMAX;t+=60){var p=partsOf(lotFold(li,t));a.push(PARTS.map(function(q){return p[q[0]]}))}return CHD[li]=a}
function chartBuild(){var a=chartData(FOL),W=320,H=88,n=a.length,mx=1,base=[],s='<defs><pattern id="simchh" width="5" height="5" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><rect width="5" height="5" fill="#0F6CBD"/><path d="M0 0V5" stroke="#D13438" stroke-width="2.4"/></pattern></defs><rect width="320" height="'+H+'" fill="#F7F9FC"/>';
 a.forEach(function(r){var q=r.reduce(function(x,y){return x+y},0);if(q>mx)mx=q});for(var i=0;i<n;i++)base.push(0);
 PARTS.forEach(function(p,j){var top=[],bot=[],any=false;for(var i=0;i<n;i++){var x=(i*60/TMAX*W).toFixed(1);bot.push(x+' '+(H-base[i]/mx*H).toFixed(1));if(a[i][j])any=true;base[i]+=a[i][j];top.push(x+' '+(H-base[i]/mx*H).toFixed(1))}
  if(any)s+='<path d="M'+top.join('L')+'L'+bot.reverse().join('L')+'Z" fill="'+(j===1?'url(#simchh)':p[2])+'"/>'});
 for(var d=-7;d<=5;d++){var x=((d+7)*1440/TMAX*W).toFixed(1);s+='<path d="M'+x+' '+H+'v5" stroke="#98A6BE"/><text x="'+x+'" y="104" text-anchor="middle">'+(d<0?MINUS+(-d):d)+'</text>'}
 s+='<line id="simchm" x1="0" x2="0" y1="0" y2="'+(H+5)+'" stroke="#16202F" stroke-width="1.5"/>';$('simch').innerHTML=s}
function gridUpdate(t,s){var LP=s.f.LP,ti=Math.floor(t);for(var k in GCELL){var li=+k,l=LOTS[li],c=GCELL[k],pk=packsSoFar(l,ti),st,fr=0;
 if(pk<=0)st='np';else if(ti<l.end)st='bp';else{var o=LP[li]||{c:0,h:0};fr=clamp((o.c+o.h)/pk,0,1);st='dn'}
 var key=st+(st==='dn'?Math.round(fr*50):'')+(li===FOL?'f':'');if(c.__k===key)continue;c.__k=key;
 c.className='simgc '+st+(li===FOL?' fol':'')+(st==='dn'?' h'+(l.hall||hallOf(l.line)):'');c.firstChild.style.width=st==='dn'?(fr*100).toFixed(1)+'%':''}}
function legRow(col,label,v,hollow,hatch){return '<div class="simlr'+(v?'':' z')+'"><i class="sw'+(hollow?' ho':'')+(hatch?' ha':'')+'" style="'+(hollow?'border-color:':'background:')+col+'"></i><span class="l">'+label+'</span><span class="v">'+fmt(v)+'</span><span class="p">'+(v?palS(v):'')+'</span></div>'}
var FARMLOT=-1;
function drawerUpdate(t,s){var f=lotFold(FOL,t),l=LOTS[FOL],ti=Math.floor(t),hl=l.hall||hallOf(l.line),pk=f.packed,p=partsOf(f),h;
 gridUpdate(t,s);
 h='<div class="simlotid">Lot '+l.id+'</div><p>'+(l.product==='grated'?'Grated cheese, 200 g bags':'Sliced cheese, 150 g packs')+'</p>';
 h+='<p>Line '+l.line+', hall '+hl+', shift '+(l.shift||'A')+' ('+(l.shift==='B'?'14:30 to 22:30':'06:00 to 14:00')+')</p><p>'+(l.gone?'Not packed in this run: hall '+hl+' was stopped by the alarm':(ti<l.start?'Not packed yet: packing starts '+fmtDT(l.start):(ti<l.end?'Being packed now, since '+fmtDT(l.start):'Packed '+fmtDT(l.start)+' to '+(dayOf(l.end)===dayOf(l.start)?hm(l.end):fmtDT(l.end))+(STOPH===hl&&l.end===ALARM?', cut short by the alarm':''))))+'</p>';
 if(pk>0)h+='<p class="num">'+fmt(pk)+' packs = '+fmt(Math.ceil(pk/20))+' cases = '+palS(pk)+(ti<l.end?' so far':'')+'</p>';
 if(l.slicer)h+='<p>Slicer '+l.slicer+'</p><p>Cut from make-lots '+joinList(l.makeLots||[])+', cheese made about six weeks earlier</p>';
 else h+='<p>Grater of line 5</p><p>'+(l.offcutSources&&l.offcutSources.length?'Offcuts from lots '+joinList(l.offcutSources):'Offcut record missing for this day')+'</p>';
 var vs=statusAt(l.id,t),vg=vs&&scopeAt(t)>=0?SC.scopes[scopeAt(t)].groups[l.id]:null;if(vs&&vs!=='checking'&&vg)h+='<p class="simverd">'+chip(vs)+' '+esc(vg.why)+'</p>';else if(vs==='checking')h+='<p class="simverd">'+chip('checking')+' held in our cold store until the scope is signed</p>';
 $('simrec').innerHTML=h;
 if(FARMLOT!==FOL){FARMLOT=FOL;FOLBF=backToFarm(l);$('simfarm').innerHTML=FOLBF.h;TRKEY=''}
 traceApply();
 var bc='',lc='';PARTS.forEach(function(q){var v=p[q[0]];if(v)bc+='<i class="'+(q[0]==='held'?'ha':'')+'" style="width:'+(v/pk*100).toFixed(2)+'%;background:'+(q[0]==='held'?'':q[2])+'" title="'+q[1]+'"></i>';if(q[0]!=='held'||v)lc+=legRow(q[2],q[1],v,false,q[0]==='held')});
 $('simbc').innerHTML=pk?bc:'<span class="none">nothing packed yet</span>';$('simlc').innerHTML=lc+'<div class="simlr tot"><i class="sw" style="background:none"></i><span class="l">made so far</span><span class="v">'+fmt(pk)+'</span><span class="p">'+(pk?palS(pk):'')+'</span></div>';
 var dt=p.dc+p.wh+p.cg+p.importer;
 $('simbd').innerHTML=dt?'<i style="width:'+(f.cust/dt*100).toFixed(2)+'%;background:#C9D3E3"></i><i style="width:'+(f.gone/dt*100).toFixed(2)+'%;background:#E9EDF4"></i>':'<span class="none">nothing delivered yet</span>';
 $('simld').innerHTML=legRow('#8A94A6','still inside the customers’ businesses',f.cust,true)+legRow('#B6C1D4','sold or used',f.gone,true)+'<div class="simlr tot"><i class="sw" style="background:none"></i><span class="l">delivered</span><span class="v">'+fmt(dt)+'</span><span class="p"></span></div>';
 var rows=delRows(FOL,t);
 $('simdel').innerHTML=rows.length?rows.map(function(r){var c=CUSTN[r.tr.channel]||['',''];return '<div class="simdr"><div><b>'+r.tr.id+'</b> to '+c[0]+' <span class="loc">('+c[1]+')</span></div><div class="simdr2"><span>'+r.st+'</span><span class="num">'+palS(r.packs)+' · '+fmt(r.packs)+' packs</span></div></div>'}).join(''):'<p class="none">No truck has carried this lot yet.</p>';
 var mk=$('simchm');if(mk){var x=(clamp(t/TMAX,0,1)*320).toFixed(1);mk.setAttribute('x1',x);mk.setAttribute('x2',x)}
 LANES.forEach(function(ln,i){var v=f.D[DESTS[i]]||0,b=BADGE[i];b.on=!!v;if(v){var tx=l.id+': <b>'+fmt(v)+'</b> packs delivered';if(b.txt!==tx){b.txt=tx;b.el.innerHTML=tx}}})}
/* badges: left of the lane's first place, or in its headline slot at the whole-chain zoom */
function placeBadges(){var k=kNow(),h=cam.w*SH/SW,x0=cam.cx-cam.w/2,y0=cam.cy-h/2,whole=lvNow===1;
 function put(b,x,y,ax,ay){b.x=x;b.y=y;b.ax=ax;b.ay=ay;b.el.style.transform='translate('+((x-x0)*k).toFixed(1)+'px,'+((y-y0)*k).toFixed(1)+'px) translate('+ax+'%,'+ay+'%)'}
 LANES.forEach(function(ln,i){var a=BADGE[i],r=RBADGE[i],n=NODES.filter(function(q){return q.lane===i&&q.col===0})[0],aon=FOL>=0&&a.on,ron=!!r.on;
  a.el.style.display=aon?'':'none';r.el.style.display=ron?'':'none';HEADL[i].el.style.display=(aon||ron)&&whole?'none':'';
  if(whole){put(r,12600,n.y+n.h/2+30,0,0);put(a,12600,n.y+n.h/2+(ron?330:30),0,0)}else{put(a,n.x-n.w/2-40,n.y-(ron?150:0),-100,-50);put(r,n.x-n.w/2-40,n.y+(aon?150:0),-100,-50)}});
 var dON=ALM!=='none'&&(SC.trigger||{}).type==='farm'&&T>=SIGN&&SC.clock;RIPB.el.style.display=dON?'':'none';if(dON){var tx=SC.clock.t1.makeLots+' make-lots blocked, '+(SC.clock.t1.kg/1000).toFixed(1)+' t';if(RIPB.txt!==tx){RIPB.txt=tx;RIPB.el.textContent=tx}}}
function follow(li){if(li==null||li<0||!LOTS[li])return;if(li!==FTRACE)FTRACE=-1;FOLLAST=li;openTab('lot');drw.scrollTop=0}
function openTab(tab){TAB=tab;FOL=tab==='lot'?(FOLLAST>=0?FOLLAST:LIDX.L263053A):-1;if(FOL<0){FOLFARMS={};FOLROUTES={};FARMLOT=-1;TRKEY=''}
 [].slice.call(drw.querySelectorAll('.simtabs button')).forEach(function(b){b.classList.toggle('sel',b.getAttribute('data-tab')===tab)});$('simpA').style.display=tab==='alarm'?'':'none';$('simpL').style.display=tab==='lot'?'':'none';$('simpN').style.display=tab==='not'?'':'none';if(tab==='not')noticeRender();
 $('simpK').style.display=tab==='ask'?'':'none';if(tab==='ask'){if(window.TWA&&TWA.askRender)TWA.askRender();else $('simpK').innerHTML='<p role="alert">The agents’ controls could not be loaded, so no question can be asked here.</p>'}/* Ask: twin-agents.js */
 openDrawer();$('simfolb').classList.toggle('sel',tab==='lot');$('simalmb').classList.toggle('sel',tab==='alarm');$('simnotb').classList.toggle('sel',tab==='not');if(FOL>=0)chartBuild();CELLAMB=[];textDue=true;dirty=true;render()}
function openDrawer(){if(drw.classList.contains('on'))return;drw.classList.add('on');stage.classList.add('simdr');sizeNow()}
function closeDrawer(){FOL=-1;FOLFARMS={};FOLROUTES={};FARMLOT=-1;FTRACE=-1;TRKEY='';drw.classList.remove('on');stage.classList.remove('simdr');$('simfolb').classList.remove('sel');$('simalmb').classList.remove('sel');$('simnotb').classList.remove('sel');sizeNow();textDue=true;dirty=true;render()}
$('simfolb').onclick=function(){if(drw.classList.contains('on')&&TAB==='lot')closeDrawer();else openTab('lot')};
$('simalmb').onclick=function(){if(drw.classList.contains('on')&&TAB==='alarm')closeDrawer();else openTab('alarm')};
$('simnotb').onclick=function(){if(drw.classList.contains('on')&&TAB==='not')closeDrawer();else openTab('not')};
$('simpN').addEventListener('click',function(e){noticeClick(e)});
$('simtrace').addEventListener('click',function(e){if(e.target.closest('#simtrb')){FTRACE=FTRACE===FOL?-1:FOL;TRKEY='';textDue=true;dirty=true;render();return}
 if(e.target.closest('#simtrgo')){e.preventDefault();goPre('farms')}});
/* ---------- Step 3: the alarm picker, the alarm tab and the recall clock ---------- */
var ALMS=['A','C','none'],ALM='A',TAB='lot',ASEL=-1,AMSEL=null,ASTATIC='';
var NONE_SC={id:'none',timeline:'none',alarmT:1e9,signT:1e9,alarm72T:1e9,stoppedHall:null,scopes:[],markers:[],groups:{},held:{},counts:null,title:'No alarm in this run',door:'',trigger:null};
function scOf(id){return id==='none'?NONE_SC:(SIM.scenarios.filter(function(s){return s.id===id})[0]||NONE_SC)}
var GWORD={affected:'affected',uncertain:'uncertain',suspect:'suspect',clear:'clear',checking:'being checked'};
var WINLOTS=[];SIM.lots.forEach(function(l,i){if(l.window)WINLOTS.push(i)});
var MH={};(SIM.makeHistory||[]).forEach(function(m){MH[m.id]=m});
var MKBY={};SIM.makeLots.forEach(function(m){MKBY[m.id]=m});
var REACH=['at_dairy','on_trucks','customer_store','shops','sold','not_made'];
var REACHW={at_dairy:'in our cold store',on_trucks:'on our trucks',customer_store:'in their warehouses',shops:'in shops and kitchens',sold:'sold or used: beyond reach',not_made:'not packed yet'};
var REACHC={at_dairy:'#0F6CBD',on_trucks:'#6B4FBB',customer_store:'#D6336C',shops:'#EE8FB2',sold:'#8A94A6',not_made:'#E3E9F2'};
var REACHO={at_dairy:1,on_trucks:1,customer_store:1};/* solid marker: from the dairy's own records */
var DESTW={dc:['the retailer’s distribution centre',LOC.retailer_dc],wh:['the wholesaler',LOC.wholesaler_wh],cg:['the food manufacturer',LOC.manufacturer_store],importer:['the importer abroad',LOC.importer]};
function scopeAt(t){var si=-1;if(t<ALARM)return -1;(SC.scopes||[]).forEach(function(s,i){if(s.signT<=t)si=i});return si}
function statusAt(id,t){if(!SC||t<ALARM)return null;var si=scopeAt(t);if(si<0)return SC.held&&SC.held[id]?'checking':null;var g=SC.scopes[si].groups[id];return g?g.g:null}
var RECSET={},RECKEY='';
/* the recalled lots of the scope in force at t (B's first scope recalls its suspect lots too) */
function recalledAt(t){var si=scopeAt(t),key=ALM+'|'+si;if(key===RECKEY)return RECSET;RECKEY=key;RECSET={};
 if(si>=0){var gr=SC.scopes[si].groups;for(var id in gr){var g=gr[id].g;if((g==='affected'||g==='uncertain'||g==='suspect')&&LIDX[id]!=null)RECSET[LIDX[id]]=1}}return RECSET}
function recList(set){return Object.keys(set).map(Number)}
/* where the packs of a set of lots are at t, in the recall clock's six classes */
function reachOf(list,t){var c={at_dairy:0,on_trucks:0,customer_store:0,shops:0,sold:0,not_made:0};
 list.forEach(function(li){var f=lotFold(li,t),P=f.P;c.at_dairy+=f.cold+f.held;c.on_trucks+=f.road;
  c.customer_store+=(P.dc||0)+(P.wh||0)+(P.cg||0)+(P.importer||0);c.shops+=(P.shops||0)+(P.outlets||0);
  c.sold+=(P.homes||0)+(P.outlets_used||0)+(P.cg_used||0)+(P.export_sold||0);c.not_made+=Math.max(0,(LOTS[li].packs||0)-f.packed)});return c}
/* customers to call: delivered packs of the lots per customer, from the despatch records */
function callRows(list,t){var ti=Math.floor(t),cust={},held=0,road=0;DESTS.forEach(function(d){cust[d]={dest:d,packs:0,trucks:{}}});
 list.forEach(function(li){var f=lotFold(li,ti);held+=f.cold+f.held;road+=f.road;(LEV[li]||[]).forEach(function(e){if(e[2]!=='delivered'||e[0]>ti)return;var a=amt(e,ti);if(a&&cust[e[5]]){cust[e[5]].packs+=a;cust[e[5]].trucks[e[7]]=1}})});
 return {cust:DESTS.map(function(d){var r=cust[d];r.n=Object.keys(r.trucks).length;return r}),held:held,road:road}}
function useAlarmGeo(){var trig=SC.trigger||{},sl=alarmSlicer();
 if(sl){var d='M'+LABP[0]+' '+(LABP[1]-140)+'V6080H'+LABX+'V'+LY[sl]+'H7975';$('simlablink').setAttribute('d',d);FLEL.forEach(function(e){if(e.getAttribute('data-g')==='lab')e.setAttribute('d',d)});
  $('simalarm').setAttribute('transform','translate(0 '+(LY[sl]-LY[3])+')');var lyw=window.TWIN&&TWIN.ly&&TWIN.ly.on&&TWIN.ly.foundWords?TWIN.ly.foundWords(TW.scope&&TW.scope.trigger):null;/* layout=b only (wave L, task L6b): the result in its stage's words */
  alm.el.innerHTML=lyw?esc(lyw.label):'Positive swab on slicer '+sl+' (a wipe test of the machine)';alm.x=8250;alm.y=6080}
 ALMSL=sl;
 /* a product test: the first marker's words at its source, a pulse there, and from the food authority a dashed line to the stopped hall */
 var ag=$('simauthg'),h='';
 if(trig.type==='product'){var m0=(SC.markers||[])[0];var mt=m0?m0.text:'A pack tests positive',ma=mt.replace(/^Food authority:\s*/i,'');trg.el.textContent=mt;$('simtrga').textContent=ma.charAt(0).toUpperCase()+ma.slice(1);
  if(trigSrc()==='lab')h='<circle class="simpulse2" cx="'+LABP[0]+'" cy="'+LABP[1]+'" r="260"/>';
  else{var hb=STOPH==='A'?HALLA:HALLB;
   h='<circle class="simpulse2" cx="'+AUTHP[0]+'" cy="'+AUTHP[1]+'" r="260"/>'+(STOPH?'<path d="M'+AUTHP[0]+' '+(AUTHP[1]+180)+'C'+AUTHP[0]+' '+Math.min(1700,hb[1]+250)+' 10300 '+(hb[1]-650)+' '+hb[2]+' '+(hb[1]+250)+'" fill="none" stroke="'+RED+'" stroke-width="12" stroke-dasharray="40 30"/>':'')}}
 ag.innerHTML=h;applyCam()}
var ALMSL=3;
function setAlarm(id,quiet){if(ALMS.indexOf(id)<0)id='A';ALM=id;useTimeline(scOf(id));rebuildIdx();
 ST=null;CELLST=[];CELLAMB=[];CELLRED=[];CHD={};RECKEY='';ASEL=-1;AMSEL=null;ASTATIC='';BASE=fold(0).P;
 var sel=$('simalm');if(sel)sel.value=id;$('simjal').disabled=!(ALARM<TMAX);buildMarks();layTl();useAlarmGeo();
 if(FOL>=0)chartBuild();textDue=true;dirty=true;if(!quiet)render()}
/* ---- on the map ---- */
var FOLFARMS={},FOLROUTES={};
function alarmMap(t,s){var al=t>=ALARM,trig=SC.trigger||{},lastS=SIGNS.length?SIGNS[SIGNS.length-1]:1e9;
 var swabT=trig.type==='swab'?ALARM:(((SC.markers||[]).filter(function(m){return m.type==='swab_result'})[0])||{t:1e9}).t,ring=al&&ALMSL&&t>=swabT;
 var g=$('simalarm');if(g.__on!==ring){g.__on=ring;g.style.display=ring?'':'none'}
 var lk=$('simlablink');lk.setAttribute('opacity',ring?1:.35);lk.setAttribute('stroke-width',ring?14:8);
 ['A','B'].forEach(function(h){var r=$('simh'+h),c=null;if(al&&STOPH===h)c=(trig.type==='product'&&t<lastS)?'sus':'red';
  r.setAttribute('stroke',c==='red'?RED:(c==='sus'?'#E0A100':'#9CC4F0'));r.setAttribute('stroke-width',c?24:8);r.setAttribute('fill',c==='red'?'#FDF0F1':(c==='sus'?'#FFF8E6':'#F4F8FD'))});
 $('simauthg').setAttribute('display',al&&trig.type==='product'?'inline':'none');
 var ff=al&&trig.type==='farm'?trig.farm:null,fr=null;ROUNDS.forEach(function(rd){if(ff&&rd.farms.indexOf(ff)>=0)fr=rd.id});
 Object.keys(FARMPOS).forEach(function(f){var e=$('simfr_'+f),c=f===ff?RED:(FOLFARMS[f]?AMB:null);if(e.__c!==c){e.__c=c;e.setAttribute('display',c?'inline':'none');if(c)e.setAttribute('stroke',c)}});
 ROUNDS.forEach(function(rd){var e=$('simrt_'+rd.id),c=rd.id===fr?RED:(FOLROUTES[rd.id]?AMB:null);if(e&&e.__c!==c){e.__c=c;e.setAttribute('display',c?'inline':'none');if(c)e.setAttribute('stroke',c)}})}
/* ---- the alarm tab ---- */
function pct(x){return Math.round(x*100)+' %'}
function dtLab(t){return 'Day '+dayLab(dayOf(t))+' '+hm(t)}
function chip(g){return '<span class="simvchip g-'+g+'">'+GWORD[g]+'</span>'}
function scopeCounts(si){var sc=SC.scopes[si],c={},tl=0,tp=0;WINLOTS.forEach(function(li){var id=SIM.lots[li].id,g=(sc.groups[id]||{}).g;if(!g)return;c[g]=c[g]||{lots:0,packs:0};c[g].lots++;c[g].packs+=LOTS[li].packs;tl++;tp+=LOTS[li].packs});return {c:c,lots:tl,packs:tp}}
function alarmStatic(){if(ASTATIC===ALM)return;ASTATIC=ALM;var sc=SC,ck=sc.clock,trig=sc.trigger||{},h='';
 var isD=trig.type==='farm',none=ALM==='none';
 $('simasecCall').style.display=none||isD?'none':'';$('simasecBlank').style.display=none||isD||!ck?'none':'';$('simasecClock').style.display=none?'none':'';$('simasecD').style.display=isD?'':'none';
 if(ck&&ck.recalled){var cols=[['t1','Alarm + 1 hour','the scope is known',ck.recalled.t1],['t72','Alarm + 72 hours','if finding the scope took three days',ck.recalled.t72]];
  if(ck.firstScope)cols.splice(1,0,['f1','First scope, + 1 hour',ck.firstScope.lots+' lots from the production records, before the new swabs',ck.firstScope.t1]);
  h='<div class="simrcols c'+cols.length+'">'+cols.map(function(c){var tot=0;REACH.forEach(function(k){tot+=c[3][k].packs});
   return '<div class="simrcol"><b>'+c[1]+'</b><span class="sub">'+c[2]+'</span><div class="simbar">'+REACH.map(function(k){var v=c[3][k].packs;return v?'<i class="'+(REACHO[k]?'':'ho')+'" style="width:'+(v/tot*100).toFixed(2)+'%;background:'+REACHC[k]+'" title="'+REACHW[k]+'"></i>':''}).join('')+'</div></div>'}).join('')+'</div>';
  var grp=[['HOLD inside the dairy',['at_dairy','on_trucks']],['WITHDRAWAL from customers',['customer_store','shops']],['RECALL from consumers by public notice',['sold']],['',['not_made']]];
  h+='<table class="simrct"><tr><th></th>'+cols.map(function(c){return '<th>'+(c[0]==='t1'?'+1 h':(c[0]==='t72'?'+72 h':'first scope'))+'</th>'}).join('')+'</tr>';
  grp.forEach(function(g){if(g[0])h+='<tr class="grp"><td colspan="'+(cols.length+1)+'">'+g[0]+'</td></tr>';g[1].forEach(function(k){h+='<tr><td><i class="sw'+(REACHO[k]?'':' ho')+'" style="'+(REACHO[k]?'background:':'border-color:')+REACHC[k]+'"></i>'+REACHW[k]+'</td>'+cols.map(function(c){return '<td>'+fmt(c[3][k].packs)+'</td>'}).join('')+'</tr>'})});
  h+='<tr class="tot"><td>packs of the recalled lots</td>'+cols.map(function(c){return '<td>'+fmt(c[0]==='f1'?ck.firstScope.packs:ck.recalled.packs)+'</td>'}).join('')+'</tr></table>';
  var n=ck.recalled.t72.sold.packs-ck.recalled.t1.sold.packs,lo=ck.low.t72.sold.packs-ck.low.t1.sold.packs,hi=ck.high.t72.sold.packs-ck.high.t1.sold.packs;
  h+='<p class="simsent">Three days later, <b>'+fmt(n)+'</b> more packs are beyond reach (between '+fmt(Math.min(lo,hi))+' and '+fmt(Math.max(lo,hi))+', depending on how fast shops sell).</p>';
  if(ck.firstScope){var swm=(sc.markers||[]).filter(function(m){return m.type==='swab_result'})[0],swh=swm?Math.round((swm.t-ALARM)/60):null;
   h+='<p class="sub">The pack names its lot but not the machine. The first scope recalls the positive lot and the lots the production records tie to it ('+ck.firstScope.lots+' in all), not the whole hall. '+(swh!=null?'The lab needs '+swh+' hours for the new swabs, so the second scope waits for them.':'The second scope waits for the new swabs.')+'</p>'}
  h+='<p class="sub">Solid marker: from the dairy’s own records. Hollow: an estimate.</p>';
  var b=ck.blanket;$('simablank').innerHTML='<p>Recalling every lot of the ten days means <b>'+fmt(b.packs)+'</b> packs in '+b.lots+' lots.</p><p><b>'+fmt(b.clearNotSold.t1.packs)+'</b> of them, from lots the scope clears, would be pulled for nothing (at alarm + 1 hour; '+fmt(b.clearNotSold.t72.packs)+' at alarm + 72 hours).</p>'}
 else if(ck&&ck.unit){h='<p>The clock counts kilograms of cheese, not packs.</p><table class="simrct"><tr><th></th><th>+1 h</th><th>+72 h</th></tr><tr><td>make-lots blocked</td><td>'+ck.t1.makeLots+'</td><td>'+ck.t72.makeLots+'</td></tr><tr><td><i class="sw" style="background:#0F6CBD"></i>kg at the dairy</td><td>'+fmt(ck.t1.at_dairy_kg)+'</td><td>'+fmt(ck.t72.at_dairy_kg)+'</td></tr><tr><td>kg with customers</td><td>0</td><td>0</td></tr><tr><td>kg sold</td><td>0</td><td>0</td></tr></table><p class="simsent">Three days later nothing more is beyond reach: all of this cheese is still in the dairy (vats, brine baths, ripening rooms).</p>'}
 $('simaclock').innerHTML=h;
 if(isD){var s0=sc.scopes[0],cm=s0.counts.makeLots,runs=sc.tankerRuns||s0.tankerRuns||[],fp=ck.firstPackDay||{};
  var d='<h4>The farm</h4><p>Farm <b>'+trig.farm+'</b>: its milk sample of Day '+dayLab(trig.failedSampleDay)+' fails (result on Day '+dayLab(trig.resultDay)+').</p><p>Cause: '+esc(sc.cause||'')+'.</p>';
  d+='<p>Last clean sample: Day '+dayLab(trig.lastCleanDay)+'. Suspect period: Day '+dayLab(trig.lastCleanDay+1)+' to the alarm.</p>';
  var byT={},lit=0;runs.forEach(function(r){byT[r.id]=(byT[r.id]||0)+1;lit+=r.litres});var dmin=Math.min.apply(null,runs.map(function(r){return r.day})),dmax=Math.max.apply(null,runs.map(function(r){return r.day}));
  d+='<p><b>'+runs.length+'</b> tanker runs carried its milk, Day '+dayLab(dmin)+' to Day '+dayLab(dmax)+', '+fmt(lit)+' L in all: '+Object.keys(byT).sort().map(function(k){return k+' ('+byT[k]+' runs)'}).join(', ')+'.</p>';
  d+='<p><b>'+cm.affected+'</b> make-lots affected ('+fmt(cm.kgAffected)+' kg), '+cm.clear+' clear ('+fmt(cm.kgClear)+' kg).</p>';
  d+='<div id="simmkg" class="simmkg"></div><div class="simgl"><span><i class="ka"></i>affected</span><span><i class="kc"></i>clear</span><span class="shn">click a make-lot for why</span></div><div id="simmsel"></div>';
  d+='<p class="simsent">All still in the dairy: no pack lot touched; no pack with a customer.</p><p>The first of this cheese would have been sliced on Day '+fp.day+' ('+(function(x){var q=new Date(x+'T00:00:00Z');return isNaN(q)?x:q.getUTCDate()+' '+MON[q.getUTCMonth()]+' '+q.getUTCFullYear()})(fp.date)+'), after 42 days of ripening.</p>';
  $('simasecD').innerHTML=d;buildMakeGrid()}}
function buildMakeGrid(){var el=$('simmkg');if(!el)return;var h='<div class="simgh">Day</div>'+GDAYS.map(function(d){return '<div class="simgh">'+dayLab(d)+'</div>'}).join('')+'<div class="simgr">make-lots</div>';
 GDAYS.forEach(function(d){var ms=SIM.makeLots.filter(function(m){return m.day===d}).sort(function(a,b){return a.start-b.start});h+='<div class="simmkd">'+ms.map(function(m){return '<i data-mk="'+m.id+'" title="'+m.id+'"></i>'}).join('')+'</div>'});
 el.innerHTML=h;el.onclick=function(e){var c=e.target.closest('[data-mk]');if(c){AMSEL=c.getAttribute('data-mk');textDue=true;dirty=true;render()}}}
function alarmUpdate(t,s){alarmStatic();var sc=SC,ti=Math.floor(t),al=t>=ALARM,trig=sc.trigger||{},isD=trig.type==='farm',h='';
 if(ALM==='none')h='<div class="simatitle">No alarm in this run</div><p>All five lines run to the end; nothing is held. Pick an alarm in the top row.</p>';
 else{h='<div class="simatitle">'+esc(sc.title)+'</div><p class="sub">Alarm '+ALM+' · comes from: '+esc(sc.door)+'</p>';
  if(!al)h+='<p class="simanone">Nothing has happened yet. The alarm comes on Day '+dayLab(dayOf(ALARM))+' at '+hm(ALARM)+'.</p><button class="btn" id="simago">Go to the alarm</button>'}
 $('simahd').innerHTML=h;var go=$('simago');if(go)go.onclick=function(){setT(ALARM);render()};
 var lg=[];if(al){(sc.markers||[]).forEach(function(m,i){if(m.t<=ti){lg.push([m.t,m.text]);if(i===0)lg.push([m.t,'The food authority is informed at once.'])}})}
 $('simalog').innerHTML=lg.length?lg.map(function(r){return '<div class="simlogr"><span class="tm">'+dtLab(r[0])+'</span><span>'+esc(r[1])+'</span></div>'}).join(''):'<p class="none">'+(ALM==='none'?'No alarm.':'Nothing yet.')+'</p>';
 var si=scopeAt(t);
 for(var k in AGRID){var li=+k,c=AGRID[k],id=SIM.lots[li].id,st=statusAt(id,t),key=(st||'n')+(li===ASEL?'s':'');if(c.__k===key)continue;c.__k=key;c.className='simgc g-'+(st||'n')+(li===ASEL?' sel':'')+(c.classList.contains('shB')?' shB':'')}
 var cnt='';if(si>=0){var sct=scopeCounts(si),cc=sct.c,parts=[],rl=0,rp=0;['affected','uncertain','suspect','clear'].forEach(function(g){if(cc[g]&&cc[g].lots){parts.push(cc[g].lots+' '+g);if(g!=='clear'){rl+=cc[g].lots;rp+=cc[g].packs}}});
  var shL=rl/sct.lots,shP=rp/sct.packs;if(si===SC.scopes.length-1&&sc.counts&&sc.counts.share){shL=sc.counts.share.lots;shP=sc.counts.share.packs}
  cnt='<b>'+parts.join(', ')+'</b>'+(isD?'<br>No pack lot is touched: the cheese packed in these ten days was made weeks before the suspect period.':'<br>'+pct(shL)+' of the lots, '+pct(shP)+' of the packs; '+pct(1-shL)+' of the lots are cleared.')}
 else if(al){var nh=Object.keys(sc.held||{}).length;cnt=nh?'<b>'+nh+' lots in our cold store are held</b> and being checked until the scope is signed.':'Waiting for the scope.'}
 else cnt='No verdict before the alarm.';
 $('simacnt').innerHTML=cnt;
 var sh='';if(ASEL>=0){var id2=SIM.lots[ASEL].id,st2=statusAt(id2,t),gr=si>=0?SC.scopes[si].groups[id2]:null;
  sh='<div class="simasel"><b>Lot '+id2+'</b> '+(st2?chip(st2):'')+(gr?'<p>'+esc(gr.why)+'</p><ul>'+(gr.evidence||[]).map(function(e){return '<li><b>'+esc(e.system)+'</b>: '+esc(e.text)+'</li>'}).join('')+'</ul>':'<p class="none">No verdict yet: the scope is not signed.</p>')+'<a href="#" id="simafol">Follow this lot</a></div>'}
 $('simasel').innerHTML=sh;var fa=$('simafol');if(fa)fa.onclick=function(e){e.preventDefault();follow(ASEL)};
 if(!isD&&ALM!=='none'){var ch='';if(si>=0){var r=callRows(recList(recalledAt(t)),t);
   ch=r.cust.map(function(c){var w=DESTW[c.dest];return '<div class="simcall'+(c.packs?'':' z')+'"><div><b>'+w[0]+'</b> <span class="loc">('+w[1]+')</span></div><div class="simdr2"><span>'+c.n+' deliver'+(c.n===1?'y':'ies')+'</span><span class="num">'+fmt(c.packs)+' packs · '+palS(c.packs)+'</span></div></div>'}).join('')+
    '<div class="simcall"><div><b>still in our cold store (held)</b></div><div class="simdr2"><span></span><span class="num">'+fmt(r.held)+' packs · '+palS(r.held)+'</span></div></div>'+
    '<div class="simcall"><div><b>on our trucks (call them back)</b></div><div class="simdr2"><span></span><span class="num">'+fmt(r.road)+' packs · '+palS(r.road)+'</span></div></div>'}
  else ch='<p class="none">Known once the scope is signed.</p>';$('simacall').innerHTML=ch}
 if(isD){var mg=sc.scopes[0].makeGroups,signed=si>=0;[].slice.call(document.querySelectorAll('#simmkg [data-mk]')).forEach(function(e){var g=signed&&mg[e.getAttribute('data-mk')]?mg[e.getAttribute('data-mk')].g:'n',key=g+(e.getAttribute('data-mk')===AMSEL?'s':'');if(e.__k!==key){e.__k=key;e.className='g-'+g+(e.getAttribute('data-mk')===AMSEL?' sel':'')}});
  var ms=$('simmsel');if(ms){var m=AMSEL&&mg[AMSEL],mk=AMSEL&&MKBY[AMSEL];ms.innerHTML=AMSEL?'<div class="simasel"><b>'+AMSEL+'</b> '+(mk?'· vat '+mk.vat+' · '+fmt(mk.kg)+' kg ':'')+(signed&&m?chip(m.g)+'<p>'+esc(m.why)+'</p><ul>'+(m.evidence||[]).map(function(e){return '<li><b>'+esc(e.system)+'</b>: '+esc(e.text)+'</li>'}).join('')+'</ul>':'<p class="none">No verdict yet.</p>')+'</div>':''}}}
/* the big recall clock on the stage */
function recallClock(t){var e=$('simrclock'),on=ALM!=='none'&&t>=ALARM;e.style.display=on?'':'none';if(!on)return;var m=Math.floor(t)-ALARM,h=Math.floor(m/60);e.textContent='Alarm + '+(h?h+' h':'')+(m%60||!h?(h?' ':'')+(m%60)+' min':'')}
/* badges: amber for the followed lot, red for recalled lots delivered */
/* GEO: the delivered packs of a set of lots per customer (the badges' sum, shared with the map's red lines and columns) */
function recTot(list,t){var tot={dc:0,wh:0,cg:0,importer:0};list.forEach(function(li){var f=lotFold(li,t);DESTS.forEach(function(d){tot[d]+=f.D[d]||0})});return tot}
function badgeUpdate(t){var rec=recList(recalledAt(t)),tot=recTot(rec,t);/* GEO: same sum as before, via recTot */
 LANES.forEach(function(ln,i){var v=tot[DESTS[i]],b=RBADGE[i];b.on=v>0;if(v){var tx='Affected or uncertain lots delivered: <b>'+fmt(v)+'</b> packs';if(b.txt!==tx){b.txt=tx;b.el.innerHTML=tx}}});
 GEOBT=tot;if(GEO_ON)geoAlarm(t)}/* GEO: the map's red lines read these very numbers, at the same moment */
/* ---- back to the farm (lot tracker) ---- */
function farmMakeLots(l){if(l.makeLots&&l.makeLots.length)return l.makeLots.slice();var src=(l.offcutSources||[]).map(function(id){return LOTS[LIDX[id]]}).filter(Boolean);
 if(!src.length)src=LOTS.filter(function(x){return x&&(x.line===3||x.line===4)&&x.day===l.day&&x.shift===l.shift});var a=[];src.forEach(function(x){(x.makeLots||[]).forEach(function(m){if(a.indexOf(m)<0)a.push(m)})});return a}
function backToFarm(l){var ms=farmMakeLots(l),farms={},routes={},h='',nMk=0,tks={};
 ms.forEach(function(id){var m=MH[id];if(m){nMk++;m.tankers.forEach(function(k){tks[k.id+'|'+m.madeDate]=1})}});
 if(!l.makeLots||!l.makeLots.length)h+='<p class="sub">A grated lot: traced through the lots its offcuts came from'+((l.offcutSources||[]).length?'':' (record missing: lines 3 and 4 of the same shift)')+'.</p>';
 ms.forEach(function(id){var m=MH[id];if(!m){h+='<p class="none">'+id+': no production record in the story.</p>';return}
  var dd=new Date(m.madeDate+'T00:00:00Z');h+='<div class="simmk"><div><b>'+id+'</b> · made '+dd.getUTCDate()+' '+MON[dd.getUTCMonth()]+' · vat '+m.vat+' · '+fmt(m.kg)+' kg</div>'+
   m.tankers.map(function(k){routes[k.route]=1;k.farms.forEach(function(f){farms[f]=1});return '<div class="simmkt">'+k.id+', '+k.route+' round: '+fmt(k.litres)+' L · farms '+k.farms.join(', ')+'</div>'}).join('')+'</div>'});
 var fl=Object.keys(farms).sort();if(fl.length)h+='<p>Farms: <b class="amb">'+fl.join(', ')+'</b></p>';
 h+='<p class="simsent">Milk from several tankers is mixed in a silo, so a lot leads back to a group of farms, never to one.</p>';
 return {h:h,farms:farms,routes:routes,nMk:nMk,nTk:Object.keys(tks).length}}

function ringOn(t){var trig=SC.trigger||{};if(t<ALARM||!ALMSL)return false;var swabT=trig.type==='swab'?ALARM:(((SC.markers||[]).filter(function(m){return m.type==='swab_result'})[0])||{t:1e9}).t;return t>=swabT}
/* ---------- Step 5 ---------- */
/* a product-test alarm comes from our routine check (reported by the contract lab) or from the food authority, by the data, not by the alarm's letter; data version 12 says 'our routine check', earlier versions used the older words (both accepted) */
function trigSrc(){var tr=SC.trigger||{},L={'our routine check':1};return L[tr.by]||L[SC.door]?'lab':'auth'}
/* its words show from the alarm; at our lab they give way to the swab result, which is shown at the same place */
function trigOn(t,rg){var tr=SC.trigger||{};if(tr.type!=='product'||t<ALARM)return false;return trigSrc()==='auth'||!rg}
/* the machine named by the swab result (the marker), else the machine of the named lot */
function alarmSlicer(){var tr=SC.trigger||{};if(tr.type==='swab')return tr.slicer||0;if(tr.type!=='product')return 0;
 var m=(SC.markers||[]).filter(function(x){return x.type==='swab_result'})[0],mm=m&&(m.slicer||(/slicer (\d)/.exec(m.text||'')||[])[1]);if(mm)return +mm;
 var l=LOTS[LIDX[tr.lot]];return l&&l.slicer||0}
/* the followed lot on the map: a tag under its line (region and close-up), a tag on its hall (whole chain) */
function folState(l,ti){if(l.gone)return 'not packed in this run';if(ti<l.start)return 'not packed yet';if(ti<l.end)return 'being packed now';return 'packed on Day '+dayLab(dayOf(l.start))}
function folTags(t){var fl=FOL>=0?LOTS[FOL]:null,ti=Math.floor(t),n,e,tx;
 for(n=1;n<=5;n++){e=$('simft'+n);tx=fl&&fl.line===n?'Followed lot '+fl.id+', '+folState(fl,ti):'';if(e.__t!==tx){e.__t=tx;e.textContent=tx;e.classList.toggle('on',!!tx)}}
 ['A','B'].forEach(function(h){var e2=$('simfh'+h),t2=fl&&(fl.hall||hallOf(fl.line))===h?'following lot '+fl.id+', line '+fl.line:'';if(e2.__t!==t2){e2.__t=t2;e2.textContent=t2;e2.classList.toggle('on',!!t2)}})}
/* the farm trace of the followed lot: only on request, off again when another lot is chosen */
var FTRACE=-1,FOLBF=null,TRKEY='';
function traceApply(){var on=!!(FOL>=0&&FTRACE===FOL&&FOLBF);FOLFARMS=on?FOLBF.farms:{};FOLROUTES=on?FOLBF.routes:{};
 var key=FOL+'|'+(on?1:0);if(key===TRKEY)return;TRKEY=key;var el=$('simtrace');if(!el)return;if(FOL<0){el.innerHTML='';return}
 var h='<button class="btn'+(on?' sel':'')+'" id="simtrb" aria-pressed="'+on+'">'+(on?'Hide':'Show')+' where its milk came from</button>';
 if(on){var b=FOLBF,nf=Object.keys(b.farms).length;h+=nf?'<p><b>'+nf+' farms</b> light up: this lot’s cheese came from '+b.nMk+' make-lot'+(b.nMk===1?'':'s')+' (batches of cheese), made with the milk of '+b.nTk+' tanker'+(b.nTk===1?'':'s')+', and each tanker collects from several farms on its round. <a href="#" id="simtrgo">Show the farms</a></p>':'<p class="none">The trace gives no farm for this lot.</p>'}
 el.innerHTML=h}
/* ---- the scoreboard: the value of the solution, on the stage from the alarm on ---- */
var VD=null,VALMIN=/(^|[?&])val=0(&|$)/.test(location.search),VALINST=true,CHECK='<em>✓</em>';
function fmtDur(m){m=Math.max(0,Math.round(m));var h=Math.floor(m/60),r=m%60;return h?h+' h'+(r?' '+r+' min':''):r+' min'}
function cnt0(c,g){var x=c&&c[g];return x==null?0:(typeof x==='number'?x:x.lots)}
function valData(){if(VD&&VD.alm===ALM)return VD;var sc=SC,ck=sc.clock||{},sco=sc.scopes||[],s0=sco[0]||{},isD=(sc.trigger||{}).type==='farm';
 VD={alm:ALM,D:isD,sign0:s0.signT!=null?s0.signT:SIGN,signL:sco.length?sco[sco.length-1].signT:SIGN,two:sco.length>1,win:WINLOTS.length,cache:{}};
 if(isD){var cm=s0.counts.makeLots;VD.mkA=cm.affected;VD.mkAll=cm.affected+cm.clear;VD.kgA=cm.kgAffected;VD.pwc=ck.packsWithCustomers||0;VD.fpd=ck.firstPackDay||{}}
 else if(sco.length){var c=sc.counts,fg=sco[sco.length-1].groups,rec=[];for(var id in fg)if((fg[id].g==='affected'||fg[id].g==='uncertain')&&LIDX[id]!=null)rec.push(LIDX[id]);
  VD.rec=rec;VD.recL=cnt0(c,'affected')+cnt0(c,'uncertain');VD.clearL=c.clear.lots;VD.clearP=c.clear.packs;VD.base=reachOf(rec,VD.sign0).sold;VD.fin=reachOf(rec,A72).sold-VD.base;
  if(VD.two){var c0=s0.counts;VD.firstL=cnt0(c0,'affected')+cnt0(c0,'uncertain')+cnt0(c0,'suspect');VD.firstClearL=c0.clear.lots;VD.firstClearP=c0.clear.packs}}
 return VD}
/* recalled packs (final list) sold or used since the first signature; frozen at alarm + 72 h */
function valCount(t){var v=valData();if(v.D||!v.rec||t<v.sign0)return 0;var tt=Math.min(Math.floor(t),A72);if(v.cache.t!==tt){v.cache={t:tt,n:reachOf(v.rec,tt).sold-v.base}}return v.cache.n}
function setV(id,big,small,pend){var e=$(id),b=e.firstChild,s=e.lastChild;if(b.__h!==big){b.__h=big;b.innerHTML=big}if(s.__h!==small){s.__h=small;s.innerHTML=small}e.classList.toggle('pend',!!pend)}
function setL(id,h){var e=$(id);if(e.__h!==h){e.__h=h;e.innerHTML=h}}
function valUpdate(t){var e=$('simval');if(!e)return;var on=!!(SC&&ALM!=='none'&&t>=ALARM&&ALARM<TMAX);e.classList.toggle('on',on);
 if(on){var v=valData(),ti=Math.floor(t),signed=ti>=v.sign0,done72=ti>=A72,days=Math.round((A72-ALARM)/1440);
  setV('simv1a',fmtDur(v.sign0-ALARM)+(signed?CHECK:''),signed?'with the solution':'with the solution: list due in '+fmtDur(v.sign0-ti),!signed);
  setV('simv1b',fmtDur(A72-ALARM)+(done72?CHECK:''),done72?'today':'today: list ready in '+fmtDur(A72-ti));
  setL('simv1l','The same dairy records, read in minutes instead of '+days+' days.');
  var bar=$('simv2b');
  if(v.D){bar.style.display='none';setV('simv2a',fmt(v.pwc)+'<u>packs</u>','<i class="sq s"></i>with customers, from our records');
   setL('simv2l','All affected cheese is still at the dairy; the first of it would be sliced on '+nIso(v.fpd.date)+'.');
   if(!signed){setV('simv3a','…<u>of '+v.mkAll+' make-lots</u>','being worked out',true);setL('simv3l','A make-lot is one batch of cheese, made in one vat.')}
   else{setV('simv3a',v.mkA+'<u>of '+v.mkAll+' make-lots</u>','held (batches of cheese)');setL('simv3l','<b>'+fmt(v.kgA)+' kg</b> of cheese held. The '+v.win+' pack lots are untouched.')}}
  else{bar.style.display='';var n=valCount(t),fr=clamp((Math.min(ti,A72)-ALARM)/(A72-ALARM),0,1),pc2=(fr*100).toFixed(2)+'%',tr=bar.firstChild;tr.firstChild.style.width=pc2;tr.lastChild.style.left=pc2;
   setV('simv2a',fmt(n)+'<u>packs</u>','<i class="sq"></i>simulator estimate');
   setL('simv2l',!signed?'Counts from the moment our list is signed.':(!done72?'Recalled packs sold or used while today’s list is still being made.':'More recalled packs with shoppers by the time today’s list is ready.'));
   if(!signed){setV('simv3a','…<u>of '+v.win+' lots</u>','being worked out',true);setL('simv3l','Stock in our cold store is held until the list is signed.')}
   else if(v.two&&ti<v.signL){setV('simv3a',v.firstL+'<u>of '+v.win+' lots</u>','recalled, first scope');setL('simv3l','<b>'+v.firstClearL+' lots, '+fmt(v.firstClearP)+' packs,</b> are clear by the production records. Those still in our cold store stay held until the new swabs of the machines are back.')}
   else{setV('simv3a',v.recL+'<u>of '+v.win+' lots</u>','recalled');setL('simv3l','<b>'+v.clearL+' lots, '+fmt(v.clearP)+' packs,</b> stay on sale. A blanket recall would pull them all.')}}}
 setInset(valH(),VALINST)}
/* the band's width decides the numeral size (never under 24 px); collapsed = the three figures only */
function valFit(){var e=$('simval');if(!e)return;var w=stage.clientWidth-(stage.classList.contains('simdr')?376:0);e.classList.toggle('nar',w<1000);e.classList.toggle('nar2',w<780);e.classList.toggle('min',VALMIN);
 var x=$('simvalx');x.textContent=VALMIN?'▴':'▾';x.title=VALMIN?'Show more':'Show less';x.setAttribute('aria-label',x.title)}
$('simvalx').onclick=function(){VALMIN=!VALMIN;valFit();try{var q=new URLSearchParams(location.search);q.set('val',VALMIN?'0':'1');history.replaceState(null,'','?'+q.toString()+location.hash)}catch(x){}textDue=true;dirty=true;render()};
/* ---------- Step 4: the notice, who is told what and when, built only from the dairy's own records ---------- */
var NV=-1,NCUST=null,NKEY='';
/* with us = the dairy's blue; customers in the channel colours the tracker already uses */
var NCOL={withUs:'#0F6CBD',retailer:'#D6336C',wholesaler:'#EE8FB2',manufacturer:'#7A8B12',importer:'#A33A78',export:'#A33A78'};
var NLEFT=[['retailer','Retailer'],['wholesaler','Wholesaler'],['manufacturer','Food manufacturer'],['importer','Importer']];
function nDT(t){return 'Day '+dayLab(dayOf(t))+', '+hm(t)}
function nDay(t){var d=dayOf(t),dt=new Date(D0+d*86400000);return 'Day '+dayLab(d)+', '+WD[dt.getUTCDay()]+' '+dt.getUTCDate()+' '+MON[dt.getUTCMonth()]}
function nIso(s){var q=new Date(s+'T00:00:00Z');return isNaN(q)?s:q.getUTCDate()+' '+MON[q.getUTCMonth()]+' '+q.getUTCFullYear()}
function pNum(n){var s=String(n);while(s.length<6)s='0'+s;return 'P'+s}
/* the pallet rule (DATA.md): walk the truck's lots in stored order; each lot takes ceil(packs / 1200) pallets from the running
   number, which starts at pal0 and counts every lot on the truck; only the lots on the list are returned */
function truckLines(tr,listed){var n=tr.pal0,out=[];tr.lots.forEach(function(q){var l=LOTS[q[0]],k=Math.ceil(q[1]/1200),id=l?l.id:null;if(id&&listed[id])out.push({lot:id,p0:n,p1:n+k-1,pallets:k,packs:q[1],cases:q[1]/20});n+=k});return out}
function noticeRender(){var nt=SC&&SC.notice,vs=nt?nt.versions:[];if(NV<0||NV>=vs.length)NV=vs.length-1;var key=ALM+'|'+NV+'|'+NCUST;if(key===NKEY)return;NKEY=key;if(GEO_ON)geoNotice();/* GEO: a customer picked here flies the map to it */
 var el=$('simpN'),h='<div class="simatitle">Who is told what, and when</div><p class="sub">Built only from the dairy’s own records. What each customer does next is its own job. Illustrative.</p>';
 if(ALM==='none'||!nt||!vs.length){el.innerHTML=h+'<p class="none">No alarm is chosen, so nobody is told anything. Pick an alarm in the top row.</p>';return}
 h+='<section><h4>The order of telling</h4><p class="sub">Click a time to move the clock there.</p><ol class="simnsteps">'+nt.steps.map(function(s,i){
  return '<li'+(i===0?' class="first"':'')+'><button class="simntime" data-nt="'+s.t+'">'+nDT(s.t)+'</button><span class="simnto">'+esc(s.to)+'</span><div class="simntitle">'+(i===0?'<span class="simnfirst">first</span> ':'')+esc(s.title)+'</div><div class="simntext">'+esc(s.text)+'</div></li>'}).join('')+'</ol></section>';
 var v=vs[NV],own=v.own;
 if(own.unit==='kg'){h+='<section><h4>What our own records prove</h4><div class="simbar simnbar"><i style="width:100%;background:'+NCOL.withUs+'"></i></div><p><b>'+fmt(own.made)+' kg</b> of cheese made = <b>'+fmt(own.withUs)+' kg</b> still with us, in '+v.makeLots+' make-lots.</p><p>No pack has left for a customer.</p></section>'}
 else{
  if(vs.length>1)h+='<section><div class="simnsw">'+vs.map(function(x,i){return '<button data-nv="'+i+'"'+(i===NV?' class="sel"':'')+'>List version '+(i+1)+'</button>'}).join('')+'</div><p class="sub">Signed '+nDT(v.signT)+': '+v.lots.length+' lots on the list'+(v.released.length?'; '+v.released.length+' lots released from version '+NV+'.':'.')+'</p></section>';
  var listed={};v.lots.forEach(function(x){listed[x]=1});
  h+='<section><h4>Each customer gets its own list</h4><p class="sub">Click a customer for its trucks, pallet numbers and lots.</p>'+v.customers.map(function(c){var open=NCUST===c.id,s='<div class="simncard'+(open?' open':'')+'" style="--cc:'+(NCOL[c.channel]||'#53617A')+'"><div class="simnch" data-nc="'+c.id+'"><b>'+esc(c.name)+'</b> <span class="loc" title="The number that identifies this customer’s delivery address on our despatch records">(delivery address no. '+esc(c.location)+')</span>'+
   '<div class="simnnum">'+c.lots+' lots · '+fmt(c.pallets)+' pallets · '+fmt(c.cases)+' cases · '+fmt(c.packs)+' packs</div><div class="sub">'+c.deliveries+' deliver'+(c.deliveries===1?'y':'ies')+', arriving '+nDT(c.firstArrive)+' to '+nDT(c.lastArrive)+'</div>'+
   (c.onRoad.trucks>0?'<div class="simnroad">'+c.onRoad.trucks+' truck'+(c.onRoad.trucks===1?'':'s')+' still on the road: the driver is called</div>':'')+'</div>';
   if(open)s+='<div class="simntr">'+c.trucks.map(function(tid){var tr=TRBYID[tid];if(!tr)return '<div class="none">'+esc(tid)+': no record</div>';
    return '<div class="simntrk"><div class="simntrh">Sent '+nDay(tr.depart)+' · <b>'+esc(tid)+'</b> · '+(tr.arrive>v.signT?'on the road':'arrived '+nDT(tr.arrive))+'</div>'+truckLines(tr,listed).map(function(l){return '<div class="simnl"><span><span class="pal">'+pNum(l.p0)+(l.p1>l.p0?' to '+pNum(l.p1):'')+'</span><br><b>'+l.lot+'</b></span><span class="r">'+fmt(l.cases)+' cases<br>'+fmt(l.packs)+' packs</span></div>'}).join('')+'</div>'}).join('')+'</div>';
   return s+'</div>'}).join('')+'</section>';
  h+='<section><h4>The public notice</h4>'+(nt.product||[]).map(function(p){var ls=v.lots.filter(function(id){return v.lotLines[id]&&v.lotLines[id].product===p.kind});if(!ls.length)return '';
   return '<div class="simnprod"><b>'+esc(p.name)+'</b><div class="sub">pack '+esc(p.pack)+' · barcode '+esc(p.barcode)+'</div><div class="sub">'+ls.length+' lot codes, each with its best-before date:</div><div class="simnlots">'+ls.map(function(id){return '<span>'+id+' <i>'+nIso(v.lotLines[id].bestBefore)+'</i></span>'}).join('')+'</div></div>'}).join('')+
   '<p class="sub">The barcode names the product only and is the same on every lot. The lot code and best-before date printed on the pack single out the recalled packs.</p></section>';
  var parts=[['withUs','still with us',own.withUs]].concat(NLEFT.map(function(c){return [c[0],c[1],own.left[c[0]]||0]}));
  h+='<section><h4>What our own records prove</h4><p class="sub">'+fmt(own.made)+' packs made of the listed lots</p><div class="simbar simnbar">'+parts.map(function(p){return p[2]?'<i style="width:'+(p[2]/own.made*100).toFixed(3)+'%;background:'+NCOL[p[0]]+'" title="'+p[1]+'"></i>':''}).join('')+'</div>'+
   '<div class="simnnums">'+parts.map(function(p){return '<span><i style="background:'+NCOL[p[0]]+'"></i>'+p[1]+' <b>'+fmt(p[2])+'</b></span>'}).join('')+'</div><p>Every pack of the listed lots is either in our cold store or on a despatch record to a named customer.</p></section>'}
 if(nt.today72)h+='<p class="simnclose">'+esc(nt.today72)+'</p>';
 el.innerHTML=h}
function noticeClick(e){var t=e.target.closest('[data-nt]');if(t){setT(+t.getAttribute('data-nt'));render();return}
 var b=e.target.closest('[data-nv]');if(b){NV=+b.getAttribute('data-nv');NCUST=null;noticeRender();return}
 var c=e.target.closest('[data-nc]');if(c){var id=c.getAttribute('data-nc');NCUST=NCUST===id?null:id;noticeRender()}}
/* picking from the map: a click (no drag) on a line lane, a pallet cell or a truck */
function lineLotAt(n,t){var li=lineLot(n,t);if(li>=0&&LOTS[li].start<=t)return li;var best=-1;LOTS.forEach(function(l,i){if(l.line===n&&l.start<=t&&(best<0||l.start>LOTS[best].start))best=i});return best}
function pick(x,y){var els=document.elementsFromPoint(x,y);for(var i=0;i<els.length;i++){var el=els[i];if(!el.closest)continue;if(el.closest('#simdrawer,#simmini,#simasm,#simctl'))return;
 var c=el.closest('.simcell[data-li]');if(c){follow(+c.getAttribute('data-li'));return}
 var g=el.closest('[data-tr]');if(g){var tr=TRBYID[g.getAttribute('data-id')];if(tr&&tr.lots.length){var b=tr.lots.slice().sort(function(a,b){return b[1]-a[1]})[0];follow(b[0]);return}}
 var m=/^simb(\d)$/.exec(el.id||'');if(m){var li=lineLotAt(+m[1],T);if(li>=0)follow(li);return}}}

/* ---------- assumptions and words ---------- */
var asm=$('simasm');
function closeAsm(){asm.classList.remove('on')}
function openAsm(kind){var h='<button class="btn x" id="simasx">Close</button>';
 if(kind==='words'){h+='<h2>Plain words</h2><p class="lead">The dairy terms used on this page.</p><table><tr><th>Word</th><th>What it means</th></tr>'+[['Tanker','The milk truck that collects milk from the farms and brings it to the dairy.'],['Silo','A big tank that holds the milk.'],['Pasteuriser','The machine that heats the milk to kill germs.'],['Vat','The tub where one batch of cheese, a make-lot, is made.'],['Make-lot','One batch of cheese, made in one vat.'],['Brine bath','Salt water the cheese soaks in.'],['Ripening room','A room where the cheese rests for about six weeks.'],['Slicer','The machine that cuts a block of cheese into slices. Line 5 grates the offcuts, the trimmings left over from slicing, instead.'],['Case packer','Puts the packs into cases.'],['Palletiser','Stacks the cases on a pallet. One pallet holds 1,200 packs here.'],['Cold store','The chilled warehouse where the pallets wait before they leave.'],['Wipe test (swab)','A sterile sponge wiped over a machine and sent to the lab.'],['The customer’s door','The line where the dairy’s own records stop. Past it the dairy knows only what it delivered.']].map(function(r){return '<tr><td><b>'+r[0]+'</b></td><td>'+r[1]+'</td></tr>'}).join('')+'</table>';}
 else{h+='<h2>Assumptions</h2><p class="lead">Every figure here is illustrative: synthetic data for a fictional cooperative.</p>';var g={},order=[];
  SIM.assumptions.forEach(function(a){if(!g[a.group]){g[a.group]=[];order.push(a.group)}g[a.group].push(a)});
  order.forEach(function(k){h+='<h3>'+esc(k)+'</h3><table><tr><th>Figure</th><th>Value</th><th>In plain words</th><th>Source</th></tr>'+g[k].map(function(a){return '<tr><td>'+esc(a.label)+'</td><td>'+esc(a.value)+'</td><td>'+esc(a.plain)+'</td><td>'+esc(a.source)+'</td></tr>'}).join('')+'</table>'})}
 asm.innerHTML=h;asm.classList.add('on');asm.scrollTop=0;$('simasx').onclick=closeAsm}
$('simasmb').onclick=function(){openAsm('asm')};$('simwordb').onclick=function(){openAsm('words')};
