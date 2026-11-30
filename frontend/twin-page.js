/* === PLANT SIMULATOR START === */
(function(){
"use strict";
var M=window.__MAP,SIM=window.SIM;if(!M||!SIM){return}
var ICON=M.ICON,IC=M.IC,pc=M.pc,esc=M.esc,$=M.$;
/* the timeline in use: alarm scenario, its moves, lots and trucks (rebuilt by useTimeline) */
var SC=null,EV=[],LOTS=[],TRUCKS=[],ALARM=0,SIGN=0,A72=0,STOPH=null,SIGNS=[],TMAX=SIM.meta.tEnd,TL='A';
var SHIFTB=870;/* 14:30: the second shift starts */
function clamp(v,a,b){return Math.max(a,Math.min(b,v))}
function fmt(n){return String(Math.round(n)).replace(/\B(?=(\d{3})+(?!\d))/g,',')}
var MINUS='−';
/* ---------- core: the fold of the moves ---------- */
function amt(e,t){var t0=e[0],t1=e[1],p=e[6];if(t1<=t0)return t>=t0?p:0;if(t<=t0)return 0;if(t>=t1)return p;return Math.floor(p*(t-t0)/(t1-t0))}
function dayOf(t){return Math.floor(t/1440)-7}
function minOfDay(t){return Math.floor(t)-(dayOf(t)+7)*1440}
function shiftOf(t){return minOfDay(t)<SHIFTB?'A':'B'}
/* the lot of a line for the shift running at t (A before 14:30, B after) */
function lineLot(line,t){var li=LOTBY[line+'|'+dayOf(t)+'|'+shiftOf(t)];return li==null?-1:li}
function packsSoFar(l,t,fl){var s=0,g=l.segments;for(var i=0;i<g.length;i++){var a=g[i];if(t<=a[0])break;s+=(t>=a[1])?a[2]:(fl?a[2]*(t-a[0])/(a[1]-a[0]):Math.floor(a[2]*(t-a[0])/(a[1]-a[0])))}return s}
function lineState(line,t){var li=lineLot(line,t),l=li>=0?LOTS[li]:null;
 var out={line:line,state:'idle',lot:null,li:-1,packsSoFar:0,packsF:0,after:false};
 if(l&&t>=l.start){out.lot=l.id;out.li=li;out.packsSoFar=packsSoFar(l,t);out.packsF=packsSoFar(l,t,true);out.after=t>=l.end}
 if(STOPH&&(line<=2?'A':'B')===STOPH&&t>=ALARM){out.state='halted';return out}
 if(!l||t<l.start||t>=l.end)return out;
 out.state='running';for(var i=0;i<l.stops.length;i++)if(t>=l.stops[i][0]&&t<l.stops[i][1]){out.state='stopped';break}
 return out}
var KEY={'delivered:dc':'delivered_dc','delivered:wh':'delivered_wh','delivered:cg':'delivered_cg','delivered:importer':'delivered_imp','sold:homes':'sold_homes','used:outlets_used':'used_outlets','used:cg_used':'used_cg','sold:export_sold':'sold_export','packed:cold':'packed','loaded:road_r':'loaded','loaded:road_w':'loaded','loaded:road_m':'loaded','loaded:road_x':'loaded'};
var EVK=[],LOADEV={},LOTBY={};
var EVORD=[0,3,2,1,4,5,6,7];/* sort key: t0, lot, type, t1, from, to, packs, ref */
function evCmp(a,b){for(var j=0;j<8;j++){var i=EVORD[j],x=a[i],y=b[i];if(x===y)continue;if(x==null)return -1;if(y==null)return 1;return x<y?-1:1}return 0}
/* build the moves, lots and trucks of a timeline (A = SIM.events; B, C, none = A minus dropLots plus their own moves) */
function buildTimeline(tl){var ev=SIM.events,lots=SIM.lots.map(function(l){return l}),trucks=SIM.trucks.slice();
 if(tl!=='A'){var se=SIM.scenarioEvents[tl],drop={};se.dropLots.forEach(function(i){drop[i]=1});
  ev=SIM.events.filter(function(e){return !drop[e[3]]}).concat(se.events).sort(evCmp);
  var sl=SIM.scenarioLots[tl]||{};Object.keys(sl).forEach(function(k){var i=+k,r=sl[k];
   if(r===null){if(lots[i])lots[i]=Object.assign({},lots[i],{segments:[],stops:[],packs:0,start:1e9,end:1e9,gone:true})}
   else if(lots[i])lots[i]=Object.assign({},lots[i],r);else lots[i]=Object.assign({},r)});
  var st=SIM.scenarioTrucks[tl]||{drop:[],trucks:[]},dt={};st.drop.forEach(function(id){dt[id]=1});
  trucks=SIM.trucks.filter(function(k){return !dt[k.id]}).concat(st.trucks)}
 return {ev:ev,lots:lots,trucks:trucks}}
function useTimeline(sc){SC=sc;TL=sc.timeline||'none';var b=buildTimeline(TL);EV=b.ev;LOTS=b.lots;TRUCKS=b.trucks;
 ALARM=sc.alarmT;A72=sc.alarm72T;SIGN=sc.signT;STOPH=sc.stoppedHall||null;SIGNS=(sc.scopes||[]).map(function(s){return s.signT});
 EVK=EV.map(function(e){return KEY[e[2]+':'+e[5]]||null});
 LOADEV={};EV.forEach(function(e){if(e[2]==='loaded')(LOADEV[e[7]]=LOADEV[e[7]]||[]).push(e)});
 LOTBY={};LOTS.forEach(function(l,i){if(l&&!l.gone)LOTBY[l.line+'|'+l.day+'|'+(l.shift||'A')]=i})}
useTimeline(SIM.scenarios[0]);
function fold(t){
 var ti=Math.floor(t),P={},LP={},F={packed:0,loaded:0,delivered_dc:0,delivered_wh:0,delivered_cg:0,delivered_imp:0,sold_homes:0,used_outlets:0,used_cg:0,sold_export:0};
 for(var i=0;i<EV.length;i++){var e=EV[i];if(e[0]>ti)break;var a=amt(e,ti);
  var k=EVK[i];if(k&&e[1]>ti-1440){F[k]+=a-amt(e,ti-1440)}
  if(!a)continue;
  if(e[4]){P[e[4]]=(P[e[4]]||0)-a;if(e[4]==='cold'||e[4]==='cold_held'){var o=LP[e[3]]||(LP[e[3]]={c:0,h:0});if(e[4]==='cold')o.c-=a;else o.h-=a}}
  if(e[5]){P[e[5]]=(P[e[5]]||0)+a;if(e[5]==='cold'||e[5]==='cold_held'){var o2=LP[e[3]]||(LP[e[3]]={c:0,h:0});if(e[5]==='cold')o2.c+=a;else o2.h+=a}}}
 return {t:ti,P:P,LP:LP,F:F}}
function milkToday(t){var d=dayOf(t),s=0;SIM.tankers.forEach(function(k){if(k.day!==d||t<=k.arrive)return;var p=t>=k.unloadEnd?1:(t-k.arrive)/(k.unloadEnd-k.arrive);s+=Math.floor(k.litres*p)});return s}
function tankersAt(t){var on=[],un=[];SIM.tankers.forEach(function(k,i){if(t>=k.depart&&t<k.arrive)on.push(i);else if(t>=k.arrive&&t<k.unloadEnd)un.push(i)});return{on:on,un:un}}
function trucksAt(t){var ld=[],on=[];TRUCKS.forEach(function(k,i){if(t>=k.loadStart&&t<k.depart)ld.push(i);else if(t>=k.depart&&t<k.arrive)on.push(i)});return{ld:ld,on:on}}
function palletsOf(f){var n=0,h=0;for(var k in f.LP){var o=f.LP[k],tot=Math.ceil((o.c+o.h)/1200),hc=Math.min(tot,Math.ceil(o.h/1200));n+=tot;h+=hc}return{n:n,h:h}}
function truckLoaded(tr,t){var s=0,l=LOADEV[tr.id]||[];for(var i=0;i<l.length;i++)s+=amt(l[i],t);return tr.packs?clamp(s/tr.packs,0,1):0}
function makeLotsAt(t){var d=dayOf(t),n=0,kg=0,vat={};SIM.makeLots.forEach(function(m,i){if(m.day===d&&t>=m.start){n++;kg+=Math.floor(m.kg*Math.min(1,(t-m.start)/(m.end-m.start)))}if(t>=m.start&&t<m.end)vat[m.vat]=i});return{n:n,kg:kg,vat:vat}}
function todayTotals(t){var d=dayOf(t),tk=0,tt=0,tout=0;SIM.tankers.forEach(function(k){if(k.day===d){tt++;if(t>=k.arrive)tk++}});TRUCKS.forEach(function(k){if(k.day===d&&t>=k.depart)tout++});return{tank:tk,tankAll:tt,tout:tout}}
function palletsRoad(t){var n=0,c=0,x=0;TRUCKS.forEach(function(k){if(t>=k.depart&&t<k.arrive){n+=k.pallets;c++;if(k.channel==='export')x++}});return{pal:n,n:c,exp:x}}

/* ---------- the table of places: world 16,000 x 7,200 units, every chain-map size x 4 ---------- */
var NS='http://www.w3.org/2000/svg';
var CO=pc('coop'),FC=pc('farm'),LG=pc('log'),LBC=pc('lab'),PUB=pc('pub'),RED='#D13438';
/* two blues by hall: lines, belts, end-of-line bars and pallet cells */
var HALLC={A:'#0F6CBD',B:'#5BA3E6'},HALLT={A:'#FFFFFF',B:'#0B3D73'};
function hallOf(n){return n<=2?'A':'B'}
function lineC(n){return HALLC[hallOf(n)]}
var WORLD=[0,0,16000,7200],FARMK=5.5,DS=3.2,STS=2.9,FLOWPX=40,VEHW=140,VEHMINPX=26;
var RD='#E4EAF3',RDIN='#D3E1F1',PIPE='#DCE8F6',HD='#EAF3FC',HH='#F4F8FD';
/* farms and the three collection rounds; roads pass about 440 above each farm, spurs join the farm tank */
var GATE=[2950,3600];
var FARMPOS={'F-0388':[450,1450],'F-0436':[1100,1250],'F-0488':[1750,1500],'F-0519':[2350,1300],
 'F-0412':[500,3700],'F-0457':[1250,3500],'F-0503':[2000,3750],
 'F-0526':[550,5700],'F-0557':[1300,5500],'F-0579':[2050,5750]};
var ROADPTS={north:[[150,950],[450,1010],[1100,810],[1750,1060],[2350,860],[2700,1400],[2860,2500],GATE],
 west:[[150,3270],[500,3260],[1250,3060],[2000,3310],[2550,3500],GATE],
 south:[[150,5270],[550,5260],[1300,5060],[2050,5310],[2600,5000],[2860,4400],GATE]};
var ROUNDS=(((SIM.params||{}).upstream||{}).routes)||[{id:'north',farms:['F-0388','F-0436','F-0488','F-0519']},{id:'west',farms:['F-0412','F-0457','F-0503']},{id:'south',farms:['F-0526','F-0557','F-0579']}];
var ROUNDN={north:'North round',west:'West round',south:'South round'};
var BAYRD={1:[[3180,3585],[3400,3290],[3600,3250]],2:[[3180,3615],[3400,3910],[3600,3950]]};
/* the dairy */
var DAIRY=[3200,900,10000,6300];
var BAYS=[[3600,3250],[3600,3950]],SILOS=[[4150,3250],[4150,3950]],PAST=[4750,3600];
/* vats: as many as the data uses (7), one column with air between them */
var NVAT=SIM.expect.vats||7,VATX=5400,VS=2.6,VATY=[];for(var vi=0;vi<NVAT;vi++)VATY.push(Math.round(1900+vi*(3240/Math.max(1,NVAT-1))));
var VLAST=VATY[NVAT-1],BRINE=[6100,3600],RIPEN=[6450,2900,6950,4300],RIPY=[3230,3600,3970],BUSX=7150;
var HALLA=[7300,1150,9750,2850],HALLB=[7300,3150,9750,5850];
var LY={1:1800,2:2400,4:3850,3:4500,5:5150},ROWS=[1,2,4,3,5];
var STX={block:7700,slicer:8150,pack:8600,box:9050,pallet:9450},ROWX0=7540,ROWX1=9640,COLX=9870,EXIT=[10000,3600],OFFX=8375,LABX=7890;
var LABP=[8600,6750],AUTHP=[11000,450];
/* cold store, dock, the door, customers */
var COLD=[10150,2300,11350,4800],DOCK=[11550,2150,11950,5050],DOCKX=11750,BAYY=[2400,3000,3600,4200,4800];
var DOORX=12250,SPINEX=12400;
var LANES=[{nm:'Retailer',y0:500,y1:1950,p:'ret',key:'dcd'},{nm:'Wholesaler',y0:2100,y1:3550,p:'ret',key:'whd'},{nm:'Food manufacturer',y0:3700,y1:5150,p:'mfr',key:'cgd'},{nm:'Export',y0:5300,y1:6750,p:'log',key:'impd'}];
LANES.forEach(function(l){l.ny=l.y0+560});
var NX=[12950,14150,15350];
var NODES=[{id:'dc',lane:0,col:0,nm:'Distribution centre',ic:'dc',p:'ret',w:800,h:520},
 {id:'shops',lane:0,col:1,nm:'Shops',ic:'store',p:'ret',w:720,h:480},
 {id:'homes',lane:0,col:2,nm:'Homes',ic:'home',p:'con',w:720,h:520},
 {id:'wh',lane:1,col:0,nm:'Wholesaler',ic:'wh',p:'ret',w:800,h:480},
 {id:'outlets',lane:1,col:1,nm:'Restaurants and small shops',ic:'outlets',p:'ret',w:1000,h:480},
 {id:'cg',lane:2,col:0,nm:'Food manufacturer',ic:'factory',p:'mfr',w:800,h:480},
 {id:'cgu',lane:2,col:1,nm:'Its own products',ic:'ownprod',p:'mfr',w:720,h:440},
 {id:'exp',lane:3,col:0,nm:'Export',ic:'export',p:'log',w:880,h:440},
 {id:'importer',lane:3,col:1,nm:'Importer abroad',ic:'whs',p:'ret',w:720,h:440}];
NODES.forEach(function(n){n.x=NX[n.col];n.y=LANES[n.lane].ny});
var NODE={};NODES.forEach(function(n){NODE[n.id]=n});
var CHW={retailer:'to the retailer',wholesaler:'to the wholesaler',manufacturer:'to the food manufacturer',export:'to the importer abroad'};
/* the six stops: boxes x0,y0,x1,y1 (stops 2 and 6 cropped to their content) */
var STOPS=['whole','farms','cheese','halls','cold','customers'],STOPN=['Whole<br>chain','Farms and<br>tankers','Milk to<br>cheese','Packing<br>halls','Cold store<br>and dock','Customers'];
var PRE={whole:[0,0,16000,7200],farms:[60,330,3950,6150],cheese:[2800,1700,7300,5650],halls:[6300,900,10200,6300],cold:[9800,1900,12600,5300],customers:[12100,220,15850,6820]};
var ALIAS={dairy:'cheese',lines:'halls'};
var REC=(SIM.params&&SIM.params.records)||{},CLEAN=REC.verified_cleanings||[];
/* the lot tracker: followed lot index (-1 = drawer closed), per-lot moves, place zones */
var AMB='#C2620A',FOL=-1,FOLLAST=-1,DRW=376;
var LIDX={},LEV={},DELEV={},TRL={},TRBYID={};
function rebuildIdx(){LIDX={};LOTS.forEach(function(l,i){if(l)LIDX[l.id]=i});LEV={};DELEV={};EV.forEach(function(e){(LEV[e[3]]=LEV[e[3]]||[]).push(e);if(e[2]==='delivered')(DELEV[e[7]]=DELEV[e[7]]||[]).push(e)});
 TRL={};TRBYID={};TRUCKS.forEach(function(tr){TRBYID[tr.id]=tr;tr.lots.forEach(function(q){(TRL[q[0]]=TRL[q[0]]||[]).push({tr:tr,packs:q[1]})})});Object.keys(TRL).forEach(function(k){TRL[k].sort(function(a,b){return a.tr.loadStart-b.tr.loadStart})})}
rebuildIdx();
var ZONE={};(SIM.places||[]).forEach(function(p){ZONE[p.id]=p.zone});
var LOC=(SIM.meta&&SIM.meta.locations)||{};
var CUSTN={retailer:['the retailer’s distribution centre',LOC.retailer_dc],wholesaler:['the wholesaler',LOC.wholesaler_wh],manufacturer:['the food manufacturer',LOC.manufacturer_store],export:['the importer abroad',LOC.importer]};
var DESTS=['dc','wh','cg','importer'];
var PARTS=[['cold','in our cold store','#0F6CBD'],['held','held in our cold store','#0F6CBD'],['road','on our trucks','#6B4FBB'],['dc','delivered to the retailer','#D6336C'],['wh','delivered to the wholesaler','#EE8FB2'],['cg','delivered to the food manufacturer','#7A8B12'],['importer','delivered to the importer abroad','#A33A78']];

/* ---------- drawing helpers ---------- */
function cr(pts){var d='M'+pts[0][0]+' '+pts[0][1];for(var i=0;i<pts.length-1;i++){var p0=pts[i-1]||pts[i],p1=pts[i],p2=pts[i+1],p3=pts[i+2]||p2;
 d+='C'+(p1[0]+(p2[0]-p0[0])/6).toFixed(0)+' '+(p1[1]+(p2[1]-p0[1])/6).toFixed(0)+' '+(p2[0]-(p3[0]-p1[0])/6).toFixed(0)+' '+(p2[1]-(p3[1]-p1[1])/6).toFixed(0)+' '+p2[0]+' '+p2[1]}return d}
function routePts(r,bay){return bay?ROADPTS[r].concat(BAYRD[bay]):ROADPTS[r]}
function ic(kind,x,y,s,col,attr){return '<g class="pl" style="--c:'+col+'"'+(attr||'')+' transform="translate('+x+' '+y+') scale('+s+')">'+(ICON[kind]?ICON[kind]():IC[kind]())+'</g>'}
function plateR(x0,y0,x1,y1,col,rx,op){return '<rect x="'+x0+'" y="'+y0+'" width="'+(x1-x0)+'" height="'+(y1-y0)+'" rx="'+(rx||56)+'" fill="'+col+'" fill-opacity="'+(op||.07)+'" stroke="'+col+'" stroke-width="6" stroke-dasharray="24 20"/>'}
function place(kind,x,y,w,h,col){var sc=Math.min((w-80)/150,(h-40)/90);return '<g class="pl" style="--c:'+col+'" transform="translate('+x+' '+y+')">'+plateR(-w/2,-h/2,w/2,h/2,col)+'<g transform="scale('+sc.toFixed(3)+')">'+(ICON[kind]?ICON[kind]():IC[kind]())+'</g></g>'}
function farmSVG(fx,fy,k){var fl=k%2?-1:1;
 return '<g class="pl" style="--c:'+FC+'" transform="translate('+fx+' '+fy+') scale('+FARMK+')"><polygon class="b" points="-36,-28 0,-52 36,-28"/><rect class="b" x="-30" y="-28" width="60" height="30"/><rect class="t" x="-30" y="-28" width="60" height="30"/><rect class="b" x="-6" y="-14" width="12" height="16"/><rect class="b" x="38" y="-30" width="16" height="32" rx="8"/><path class="s" d="M42 -18h8"/>'+
  '<use href="#simcow" transform="translate(-30 24) scale(.7)"/><use href="#simcow" transform="translate(2 32) scale('+(fl*.7)+' .7)"/><use href="#simcow" transform="translate(32 22) scale(-.7 .7)"/></g>'}
function block(){return '<rect class="b" x="-56" y="30" width="112" height="10" rx="5"/><path d="M-40 -18L-26 -32H48L34 -18Z" fill="#F6D77A" stroke="var(--c)" stroke-width="3" stroke-linejoin="round"/><path d="M34 -18L48 -32V14L34 28Z" fill="#E8C35A" stroke="var(--c)" stroke-width="3" stroke-linejoin="round"/><rect x="-40" y="-18" width="74" height="46" rx="3" fill="#F6D77A" stroke="var(--c)" stroke-width="3"/>'}
function packer(){return '<g transform="translate(0 14)">'+IC.pack()+'</g><g transform="translate(34 -38) scale(.55)">'+IC.coder('')+'</g>'}
function bay(x,y){return '<g class="pl" style="--c:'+CO+'" transform="translate('+x+' '+y+')">'+plateR(-280,-200,280,200,CO,48)+'<path d="M-210 150H210" stroke="'+CO+'" stroke-width="8" stroke-linecap="round" opacity=".45"/><path d="M200 -40H280" stroke="'+CO+'" stroke-width="16" stroke-linecap="round"/><circle cx="200" cy="-40" r="20" fill="'+CO+'"/></g>'}

/* ---------- the world ---------- */
var svg=document.createElementNS(NS,'svg');svg.id='simmap';svg.setAttribute('xmlns',NS);
var stage=$('stage'),lay=document.createElement('div');lay.id='simlay';
var S=[],FLOWS=[],ICONS=[];
function fl(g,d,col){FLOWS.push('<path class="simfl" data-g="'+g+'" d="'+d+'" stroke="'+col+'"/>')}
S.push('<defs><g id="simcow"><ellipse cx="0" cy="0" rx="14" ry="8" fill="#fff" stroke="#1F6B3B" stroke-width="1.6"/><ellipse cx="-4" cy="-2" rx="4" ry="3" fill="#2a3a30"/><ellipse cx="5" cy="2" rx="3" ry="2.4" fill="#2a3a30"/><circle cx="15" cy="-5" r="5" fill="#fff" stroke="#1F6B3B" stroke-width="1.6"/><circle cx="17" cy="-6" r="1" fill="#2a3a30"/><path d="M-9 7v8M-3 8v8M5 8v8M10 7v8M-14 -2q-6 2 -6 8" stroke="#1F6B3B" stroke-width="1.8" fill="none" stroke-linecap="round"/></g>'+
 '<pattern id="simhatch" width="26" height="26" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><path d="M0 0V26" stroke="'+RED+'" stroke-width="10"/></pattern></defs>');
/* customer lanes */
LANES.forEach(function(l){S.push('<rect x="12550" y="'+l.y0+'" width="3250" height="'+(l.y1-l.y0)+'" rx="72" fill="'+pc(l.p)+'" fill-opacity=".05"/>')});
/* farm roads, spurs, farms */
S.push('<g fill="none" stroke="'+RD+'" stroke-width="72" stroke-linecap="round" stroke-linejoin="round">'+['north','west','south'].map(function(r){return '<path d="'+cr(ROADPTS[r])+'"/>'}).join('')+'</g><g id="simspurs" fill="none" stroke="'+RD+'" stroke-width="40" stroke-linecap="round"></g>');
S.push(ROUNDS.map(function(rd){return ROADPTS[rd.id]?'<path id="simrt_'+rd.id+'" d="'+cr(ROADPTS[rd.id])+'" fill="none" stroke="'+AMB+'" stroke-width="130" stroke-opacity=".28" stroke-linecap="round" display="none"/>':''}).join(''));
Object.keys(FARMPOS).forEach(function(f,i){var p=FARMPOS[f];S.push(farmSVG(p[0],p[1],i))});
Object.keys(FARMPOS).forEach(function(f){var p=FARMPOS[f];S.push('<circle id="simfr_'+f+'" cx="'+(p[0]+40)+'" cy="'+(p[1]-10)+'" r="390" fill="none" stroke="'+AMB+'" stroke-width="24" display="none"/>')});
/* the dairy plate, roads to the tanker bays, halls, ripening room */
S.push('<rect x="'+DAIRY[0]+'" y="'+DAIRY[1]+'" width="'+(DAIRY[2]-DAIRY[0])+'" height="'+(DAIRY[3]-DAIRY[1])+'" rx="88" fill="#EAF3FC" stroke="'+CO+'" stroke-width="12"/>');
S.push('<g fill="none" stroke="'+RDIN+'" stroke-width="72" stroke-linecap="round" stroke-linejoin="round">'+[1,2].map(function(b){return '<path d="'+cr([GATE].concat(BAYRD[b]))+'"/>'}).join('')+'</g>');
function hall(id,b){return '<rect id="'+id+'" x="'+b[0]+'" y="'+b[1]+'" width="'+(b[2]-b[0])+'" height="'+(b[3]-b[1])+'" rx="56" fill="#F4F8FD" stroke="#9CC4F0" stroke-width="8"/>'}
S.push(hall('simhA',HALLA)+hall('simhB',HALLB)+hall('simrip',RIPEN));
/* pipes: bays > silos > pasteuriser > vats > brine > ripening > bus > rows */
var PIPES='M3880 3250H4080M3880 3950H4080M4270 3250H4450V3950M4270 3950H4450M4450 3600H4560M4910 3600H5100M5100 '+VATY[0]+'V'+VLAST+
 VATY.map(function(y){return 'M5100 '+y+'H5270M5530 '+y+'H5750'}).join('')+'M5750 '+VATY[0]+'V'+VLAST+'M5750 3600H5940M6270 3600H6450M6950 3600H'+BUSX+'M'+BUSX+' '+LY[1]+'V'+LY[5]+
 ROWS.map(function(n){return 'M'+BUSX+' '+LY[n]+'H'+ROWX0}).join('');
S.push('<path d="'+PIPES+'" fill="none" stroke="'+PIPE+'" stroke-width="56" stroke-linecap="round" stroke-linejoin="round"/>');
fl('in1','M3880 3250H4080',CO);fl('in2','M3880 3950H4080',CO);
fl('milk','M4270 3250H4450V3950M4270 3950H4450M4450 3600H4560M4910 3600H5100M5100 '+VATY[0]+'V'+VLAST,CO);
VATY.forEach(function(y,i){fl('v'+(i+1),'M5100 '+y+'H5270',CO)});
fl('bus','M6950 3600H'+BUSX+'M'+BUSX+' '+LY[1]+'V'+LY[5],CO);
/* collector: pallet end of each row > exit > cold store */
S.push('<path d="'+ROWS.map(function(n){return 'M9700 '+LY[n]+'H'+COLX}).join('')+'M'+COLX+' '+LY[1]+'V'+LY[5]+'M'+COLX+' '+EXIT[1]+'H'+COLD[0]+'" fill="none" stroke="'+PIPE+'" stroke-width="40" stroke-linecap="round" stroke-linejoin="round"/>');
fl('col','M'+COLX+' '+LY[1]+'V'+LY[5]+'M'+COLX+' '+EXIT[1]+'H'+COLD[0],CO);
/* upstream stations (drawn above the flows) */
BAYS.forEach(function(b){ICONS.push(bay(b[0],b[1]))});
SILOS.forEach(function(s){ICONS.push(ic('silo',s[0],s[1],DS,CO))});
ICONS.push(ic('past',PAST[0],PAST[1],DS,CO));
VATY.forEach(function(y,i){ICONS.push(ic('vat',VATX,y,VS,CO)+'<rect x="'+(VATX-140)+'" y="'+(y+118)+'" width="280" height="32" rx="10" fill="#fff" stroke="#BBD7F0" stroke-width="4"/><rect id="simvf'+(i+1)+'" x="'+(VATX-140)+'" y="'+(y+118)+'" width="0" height="32" rx="10" fill="#F0B429"/>')});
ICONS.push(ic('brine',BRINE[0],BRINE[1],DS,CO));
RIPY.forEach(function(y){ICONS.push(ic('ripen',(RIPEN[0]+RIPEN[2])/2,y,2.6,CO))});
/* line rows: band, lot bar, belt, five stations, pallet gauge */
ROWS.forEach(function(n){var y=LY[n],c=lineC(n);
 S.push('<rect id="simfol'+n+'" x="7395" y="'+(y-232)+'" width="2370" height="464" rx="60" fill="'+AMB+'" fill-opacity=".2" stroke="'+AMB+'" stroke-width="12" display="none"/>');
 S.push('<rect id="simb'+n+'" x="7440" y="'+(y-190)+'" width="2280" height="380" rx="40" fill="#F4F8FD" stroke="#D6E4F3" stroke-width="4" style="cursor:pointer"/>');
 S.push('<path d="M'+ROWX0+' '+y+'H'+ROWX1+'" stroke="'+PIPE+'" stroke-width="48" stroke-linecap="round"/>');
 fl('r'+n,'M'+BUSX+' '+y+'H'+ROWX0,c);fl('b'+n,'M'+ROWX0+' '+y+'H'+ROWX1,c);fl('c'+n,'M9700 '+y+'H'+COLX,c);
 ICONS.push('<g class="pl" style="--c:'+CO+'" transform="translate('+STX.block+' '+y+') scale('+STS+')">'+block()+'</g>');
 ICONS.push(ic(n===5?'grate':'slice',STX.slicer,y,STS,CO,' id="simslc'+n+'"'));
 ICONS.push('<g class="pl" style="--c:'+CO+'" transform="translate('+STX.pack+' '+y+') scale('+STS+')">'+packer()+'</g>');
 ICONS.push(ic('case',STX.box,y,STS,CO)+ic('pallet',STX.pallet,y,STS,CO));
 ICONS.push('<rect x="9660" y="'+(y-130)+'" width="34" height="260" rx="8" fill="#fff" stroke="#BBD7F0" stroke-width="4"/><rect id="simpb'+n+'" x="9660" y="'+(y+130)+'" width="34" height="0" rx="8" fill="'+c+'"/>')});
/* offcuts belt: slicers 4 and 3 down to the grater of line 5 */
var OFFD='M8290 '+(LY[4]+70)+'H'+OFFX+'V'+(LY[5]+70)+'H8250M8290 '+(LY[3]+70)+'H'+OFFX;
S.push('<path d="'+OFFD+'" fill="none" stroke="#EAD8A8" stroke-width="26" stroke-linecap="round" stroke-linejoin="round"/>');fl('off',OFFD,'#B7841F');
/* laboratory (link to slicer 3, faint until the alarm), food authority */
var LABD='M'+LABP[0]+' '+(LABP[1]-140)+'V6080H'+LABX+'V'+LY[3]+'H7975';
S.push('<path id="simlablink" d="'+LABD+'" fill="none" stroke="'+LBC+'" stroke-width="8" stroke-dasharray="28 22" opacity=".35"/>');fl('lab',LABD,LBC);
S.push('<g id="simflows">'+FLOWS.join('')+'</g>'+ICONS.join(''));
S.push(place('lab',LABP[0],LABP[1],680,280,LBC)+place('auth',AUTHP[0],AUTHP[1],760,360,PUB));
S.push('<g id="simauthg" display="none"><circle class="simpulse2" cx="'+AUTHP[0]+'" cy="'+AUTHP[1]+'" r="260"/><path d="M'+AUTHP[0]+' '+(AUTHP[1]+180)+'C'+AUTHP[0]+' 1700 10300 2500 '+HALLB[2]+' 3400" fill="none" stroke="'+RED+'" stroke-width="12" stroke-dasharray="40 30"/></g>');
/* cold store and dock */
S.push(plateR(COLD[0],COLD[1],COLD[2],COLD[3],CO)+'<g id="simcells"></g>');
S.push('<path d="M'+COLD[2]+' 3600H'+DOCK[0]+'" stroke="'+PIPE+'" stroke-width="56" stroke-linecap="round"/>');
S.push(plateR(DOCK[0],DOCK[1],DOCK[2],DOCK[3],LG));
BAYY.forEach(function(y){S.push('<rect x="'+(DOCKX-150)+'" y="'+(y-210)+'" width="300" height="420" rx="24" fill="#fff" fill-opacity=".6" stroke="'+LG+'" stroke-width="5" stroke-dasharray="16 12"/>')});
/* road spine and lane branches */
S.push('<g fill="none" stroke="'+RD+'" stroke-linecap="round" stroke-linejoin="round"><path stroke-width="72" d="'+BAYY.map(function(y){return 'M'+DOCK[2]+' '+y+'H'+SPINEX}).join('')+LANES.map(function(l,i){var n=NODES.filter(function(q){return q.lane===i&&q.col===0})[0];return 'M'+SPINEX+' '+l.ny+'H'+(n.x-n.w/2-30)}).join('')+'"/><path stroke-width="96" d="M'+SPINEX+' '+Math.min(BAYY[0],LANES[0].ny)+'V'+LANES[3].ny+'"/></g>');
/* customer places and the links inside each lane */
NODES.forEach(function(n){if(n.col>0){var pv=NODES.filter(function(q){return q.lane===n.lane&&q.col===n.col-1})[0];S.push('<path d="M'+(pv.x+pv.w/2+30)+' '+n.y+'H'+(n.x-n.w/2-30)+'" stroke="#98A6BE" stroke-width="12" stroke-dasharray="6 30" stroke-linecap="round" fill="none"/>')}
 S.push(place(n.ic,n.x,n.y,n.w,n.h,pc(n.p)))});
/* the customer's door */
S.push('<path d="M'+DOORX+' 400V6800" stroke="#8A94A6" stroke-width="10" stroke-dasharray="44 32" fill="none"/>');
S.push('<g id="simtanks"></g><g id="simtrucks"></g><g id="simalarm" style="display:none"><circle class="simpulse" cx="'+STX.slicer+'" cy="'+LY[3]+'" r="230"/><circle cx="'+STX.slicer+'" cy="'+LY[3]+'" r="230" fill="none" stroke="'+RED+'" stroke-width="22"/></g>');
S.push('<path id="simveil" fill="#F3F6FB" fill-rule="evenodd" opacity="0" d="M0 0Z"/>');
svg.innerHTML=S.join('');stage.appendChild(svg);stage.appendChild(lay);
var FLEL=[].slice.call(svg.querySelectorAll('.simfl'));
/* spurs: from each farm tank to the nearest point of its round */
(function(){var g=$('simspurs'),tmp=document.createElementNS(NS,'path'),h='';g.appendChild(tmp);
 ROUNDS.forEach(function(rd){if(!ROADPTS[rd.id])return;tmp.setAttribute('d',cr(ROADPTS[rd.id]));var len=tmp.getTotalLength(),Q=[];
  for(var s=0;s<=len;s+=15)Q.push(tmp.getPointAtLength(s));/* the road is measured once, not once per farm (same points, same answer) */
  rd.farms.forEach(function(f){var p=FARMPOS[f];if(!p)return;var tx=p[0]+253,ty=p[1]-165,best=1e18,bp=null;
   for(var i=0;i<Q.length;i++){var q=Q[i],d=(q.x-tx)*(q.x-tx)+(q.y-ty)*(q.y-ty);if(d<best){best=d;bp=q}}
   h+='<path d="M'+tx+' '+ty+'L'+bp.x.toFixed(0)+' '+bp.y.toFixed(0)+'"/>'})});
 g.innerHTML=h})();

/* ---------- labels and numbers (HTML, constant size on screen) ---------- */
var OV=[];
function ov(html,cls,x,y,ax,ay,w){var e=document.createElement('div');e.className='simc '+(cls||'');e.innerHTML=html;lay.appendChild(e);var o={el:e,x:x,y:y,ax:ax==null?-50:ax,ay:ay==null?-100:ay,w:w||0,pr:0};OV.push(o);return o}
/* L: a label below (or beside) its object; lod 1 = always, 2 = region and close-up, 3 = close-up only; pr = who wins a collision */
function L(html,x,y,o){o=o||{};var lod=o.lod||2,e=ov(html,'lb '+(o.cls||'')+' sim-lod'+lod,x,y,o.ax==null?-50:o.ax,o.ay==null?0:o.ay);e.pr=o.pr||3;
 var s=e.el.style;s.setProperty('--c',o.c||CO);if(o.h)s.setProperty('--h',o.h);if(o.pw){s.maxWidth=o.pw+'px';s.whiteSpace='normal'}return e}
function N(k,t){return '<b data-k="'+k+'">'+(t==null?'0':t)+'</b>'}
/* region names and one headline number per region */
L('<span class="rn">Member farms</span><span class="n">10 shown of the member farms</span>',200,560,{cls:'rg',ax:0,ay:-100,lod:1,pr:9,c:FC});
L('<span class="rn">The cooperative’s dairy</span><span class="n">Packs today: '+N('packed')+'</span>',DAIRY[0],DAIRY[1],{cls:'rg',ax:0,ay:0,lod:1,pr:9,h:HD});
['A','B'].forEach(function(h){var b=h==='A'?HALLA:HALLB;L('<span class="rn">Hall '+h+'</span><span class="n2 sim-lod2"> · '+N('hp'+h)+' packs today · '+N('hn'+h)+' lines running</span><span class="simfh sim-lod1only" id="simfh'+h+'"></span>',b[0],b[1],{cls:'rg inl',ax:0,ay:0,lod:1,pr:8,h:HH})});
L('<span class="rn">Our cold store</span><span class="n sim-notiny">'+N('pal')+' pallets<span class="red" data-hide="held"> · '+N('held')+' held</span></span>',COLD[0],COLD[1],{cls:'rg',ax:0,ay:0,lod:1,pr:9});
L('<span class="rn">Loading dock</span><span class="n">'+N('tout')+' recorded departures today</span><span class="n">'+N('proad')+' pallets on the road</span>',DOCK[2],DOCK[1],{cls:'rg ar',ax:-100,ay:-100,lod:1,pr:9,c:LG});
L('<span class="rn">Sample room</span><span class="x sim-lod3">our quality team registers and packs the samples; the contract lab in Vejen tests them</span>',LABP[0],LABP[1]+150,{lod:1,pr:8,c:LBC,pw:170});
L('<span class="rn">Food authority</span><span class="red" id="simtrga" style="display:none"></span>',AUTHP[0],AUTHP[1]+190,{lod:1,pr:8,c:PUB,pw:270});
L('<span class="rn">The customer’s door</span><span class="x sim-lod2">the dairy’s own records end here</span>',DOORX,380,{ay:-100,lod:1,pr:9,c:'#44546A'});
L('The customer’s door<span class="x">the dairy’s own records end here</span>',DOORX,5070,{pr:7,c:'#44546A',pw:220});
var HEADL=[];
LANES.forEach(function(l,i){L('<span class="lhn">'+l.nm.toUpperCase()+'</span>',12550,l.y0,{cls:'lh',ax:0,ay:0,lod:1,pr:8,c:pc(l.p)});
 var n=NODES.filter(function(q){return q.lane===i&&q.col===0})[0];
 HEADL[i]=L('<span class="n"><i class="sq s"></i> '+N(l.key)+' delivered, last 24 h</span>',12600,n.y+n.h/2+30,{cls:'sim-lod1only al',ax:0,lod:1,pr:7,c:pc(l.p)})});
/* farms and rounds */
ROUNDS.forEach(function(rd){var p=ROADPTS[rd.id];if(p)L(ROUNDN[rd.id]||rd.id,p[0][0],p[0][1]-70,{ax:0,ay:-100,pr:5,c:LG})});
Object.keys(FARMPOS).forEach(function(f){var p=FARMPOS[f];L(f,p[0],p[1]+262,{pr:4,c:FC})});
/* milk to cheese */
L('Tanker bay 1<span class="x sim-lod3">where milk tankers unload</span>',BAYS[0][0],BAYS[0][1]+212,{h:HD,pr:4,pw:150});
L('<span class="sim-lod2">Tanker bay 2</span><span class="n">'+N('milk')+' L of milk in today</span><span class="n sim-lod2">'+N('tank')+' of '+N('tankAll')+' tankers today</span>',BAYS[1][0],BAYS[1][1]+212,{lod:1,h:HD,pr:7});
SILOS.forEach(function(s,i){L('Silo '+(i+1)+'<span class="x sim-lod3">a big tank that holds the milk</span>',s[0],s[1]+160,{h:HD,pr:4,pw:120})});
L('Pasteuriser<span class="x sim-lod3">heats the milk to kill germs</span>',PAST[0]-60,PAST[1]+135,{h:HD,pr:4,pw:120});
L('<span class="n">'+N('ml')+' make-lots completed today</span><span class="n">'+N('mkg')+' kg recorded at completion</span><span class="x sim-lod3">a vat is the tub where one batch of cheese, a make-lot, is made</span>',5600,VATY[0]-40,{ax:0,ay:-50,h:HD,pr:5,pw:200,cls:'al'});
VATY.forEach(function(y,i){L('Vat '+(i+1)+'<span class="n"><span data-k="vt'+(i+1)+'">idle</span></span>',VATX,y+158,{h:HD,pr:4,pw:200})});
L('Brine baths<span class="x sim-lod3">salt water the cheese soaks in</span>',BRINE[0],BRINE[1]+150,{h:HD,pr:4,pw:120});
L('Ripening rooms<span class="n">about '+N('rip')+' t of cheese ripening</span><span class="x sim-lod3">The cheese sliced today was made about six weeks ago.</span>',(RIPEN[0]+RIPEN[2])/2,RIPEN[3]+25,{h:HD,pr:4,pw:160});
L('six weeks later',BUSX,3000,{ay:-50,h:HD,pr:5,c:'#A3520A'});
/* packing halls: column headers, line labels, slicer records, offcuts */
var COLS=[['block','Cheese','a ripened block comes in'],['slicer','Slicer','cuts the block into slices'],['pack','Packing','packs the slices and prints the lot code'],['box','Case','packs go into cases'],['pallet','Pallet','cases stacked on a pallet']];
[1460,3460].forEach(function(y){COLS.forEach(function(c){L(c[1]+'<span class="x sim-lod3">'+c[2]+'</span>',STX[c[0]],y,{ay:-50,h:HH,pr:5,pw:105})})});
ROWS.forEach(function(n){L('<span><span data-k="ln'+n+'">Line '+n+'</span><span data-k="lot'+n+'"></span><span class="n2"> · '+N('lp'+n)+' packs</span><span class="simlbar"><i id="simlbi'+n+'"></i></span></span><span class="simft" id="simft'+n+'"></span><span class="nt" data-k="nt'+n+'" style="display:none"></span><span class="n sim-lod3"><span class="chip idle" data-k="ls'+n+'">idle</span> '+N('lr'+n)+' packs an hour</span><span class="x sim-lod3" data-k="su'+n+'"></span>',ROWX0,LY[n]+148,{ax:0,h:HH,pr:6,cls:'al'})});
var CLL={};[1,2,3,4].forEach(function(sl){CLL[sl]=L('<span class="x" data-k="cl'+sl+'"></span>',STX.slicer,LY[sl]-150,{ay:-100,lod:3,h:HH,pr:4,pw:160});CLL[sl].el.style.display='none'});
L('grater',STX.slicer,LY[5]+130,{lod:3,h:HH,pr:3});
L('offcuts<span class="x sim-lod3">offcuts from lines 3 and 4 go to the grater of line 5</span>',OFFX+30,4890,{ax:0,ay:-50,h:HH,pr:5,c:'#A3520A',pw:180,cls:'al'});
/* customers: one number per node; the first node is the dairy's own record, the rest are estimates */
function own(k){return '<span class="n"><i class="sq s"></i> '+N(k)+' delivered,</span><span class="n">last 24 h</span>'}
function est(k,unit,mean){return '<span class="n est"><i class="sq"></i> '+N(k)+' '+unit+'</span><span class="x sim-lod3">'+mean+'</span>'}
var CUST={dc:own('dcd'),shops:est('shops','packs','on the shelves'),homes:est('homes','packs','sold to shoppers since Day '+MINUS+'7'),
 wh:own('whd'),outlets:est('outlets','packs','in small shops and kitchens'),
 cg:own('cgd'),cgu:est('cgu','packs','used in other foods since Day '+MINUS+'7'),
 exp:own('impd'),importer:est('impsold','sold','abroad, last 24 h')};
NODES.forEach(function(n){L('<span class="nm2">'+n.nm+'</span>'+CUST[n.id],n.x,n.y+n.h/2+30,{c:pc(n.p),pw:n.col===0?118:104,pr:6})});
/* the alarm tag on the laboratory link */
var alm=L('Positive swab on slicer 3 (a wipe test of the machine)',8250,6080,{cls:'alarm',ay:-50,lod:1,pr:10,c:RED,h:HD});alm.el.style.visibility='hidden';
/* a product-test alarm: the data's own words at the source (our lab: on the lab link; the food authority: under its place) */
var trg=L('',8250,6080,{cls:'alarm',ay:-50,lod:1,pr:10,c:RED,h:HD,pw:240});trg.el.style.visibility='hidden';
var KEYS={};lay.querySelectorAll('[data-k]').forEach(function(e){(KEYS[e.getAttribute('data-k')]=KEYS[e.getAttribute('data-k')]||[]).push(e)});
var KVAL={};
function joinList(a){return a.length<2?a.join(''):a.slice(0,-1).join(', ')+' and '+a[a.length-1]}
function setK(k,v){if(KVAL[k]===v)return;KVAL[k]=v;var a=KEYS[k];if(!a)return;for(var i=0;i<a.length;i++)a[i].textContent=v}
var HIDEL=[].slice.call(lay.querySelectorAll('[data-hide]'));

/* ---------- camera: stops, zoom, levels of detail, veil, mini-map ---------- */
var SW=1280,SH=560,cam={cx:8000,cy:3600,w:16000},curPre='whole',lastStop=0,camA=null,lvNow=-1,dirty=true,VEIL=null,KEEP=[],STR=null;
function k0(){return Math.min(SW/(WORLD[2]-WORLD[0]),SH/(WORLD[3]-WORLD[1]))}
/* fit a stop box, then clamp to the world edge (small margin) so no empty band outside the world shows */
/* BOT: the scoreboard's height; every stop is fitted into the stage above it */
/* TOPI: below the big "Alarm + ..." clock, kept clear at the five close stops (the whole chain has nothing under it) */
var BOT=0,TOPI=0;
function fitOf(b){var T0=b===PRE.whole?0:TOPI,SHB=Math.max(80,SH-BOT-T0);if(b===PRE.whole){var w0=Math.max(16000,7200*SW/SHB);return{cx:8000,cy:3600+BOT*w0/SW/2,w:w0}}
 var M=150,bw=(b[2]-b[0])*1.03,bh=(b[3]-b[1])*1.03,w=Math.max(bw,bh*SW/SHB),h=w*SHB/SW,cx=(b[0]+b[2])/2,cy=(b[1]+b[3])/2;
 if(w<16000+2*M)cx=clamp(cx,w/2-M,16000+M-w/2);if(h<7200+2*M)cy=clamp(cy,h/2-M,7200+M-h/2);return{cx:cx,cy:cy+(BOT-T0)*w/SW/2,w:w}}
function valH(){var v=$('simval');return v&&v.classList.contains('on')?v.offsetHeight:0}
function clockH(){var c=$('simrclock');return c&&c.style.display!=='none'?c.offsetTop+c.offsetHeight+4:0}
/* a new scoreboard height: move the mini-map above it and refit the current stop (gently, unless instant) */
function setInset(h,instant){var tp=clockH();if(Math.abs(h-BOT)<1&&Math.abs(tp-TOPI)<1)return;BOT=h;TOPI=tp;mini.style.bottom=(10+h)+'px';if(typeof geoOffAt==='function')geoOffAt();if(GEO_ON){geoInsets();if(curPre)geoGo(curPre,GEOSTOP[curPre]||instant?instant:'ease');return}/* GEO: on the map ground the map refits every stop (the country stops gently) */if(curPre==null)return;var f=fitOf(PRE[curPre]);
 if(instant){camA=null;cam.cx=f.cx;cam.cy=f.cy;cam.w=f.w;applyCam()}else camA={t0:performance.now(),ms:520,a:{cx:cam.cx,cy:cam.cy,w:cam.w},b:f}}
function kNow(){return SW/cam.w}
/* whole chain below 0.11 px per unit (or just above the whole-chain fit on a short screen), close-up from 0.28 */
function levelOf(k){return k>=0.28?3:(k>=Math.min(0.11,k0()*1.05)?2:1)}
function selStops(){Array.prototype.forEach.call(document.querySelectorAll('#simstops button'),function(b){b.classList.toggle('sel',b.getAttribute('data-v')===curPre)})}
function setVeil(b){if(GEO_ON)b=null;/* GEO: no veil on the map ground */VEIL=b;var v=$('simveil');if(!b){v.setAttribute('opacity','0');return}
 var r=220,A='A'+r+' '+r+' 0 0 1 ';
 v.setAttribute('d','M-40000 -40000H56000V47200H-40000ZM'+(b[0]+r)+' '+b[1]+'H'+(b[2]-r)+A+b[2]+' '+(b[1]+r)+'V'+(b[3]-r)+A+(b[2]-r)+' '+b[3]+'H'+(b[0]+r)+A+b[0]+' '+(b[3]-r)+'V'+(b[1]+r)+A+(b[0]+r)+' '+b[1]+'Z');v.setAttribute('opacity','.7')}
function freeCam(){if(curPre!==null){curPre=null;setVeil(null);selStops();mini.classList.remove('r')}}
function inBox(x,y,b,m){return x>=b[0]-m&&x<=b[2]+m&&y>=b[1]-m&&y<=b[3]+m}
function hit(r,list){for(var j=0;j<list.length;j++){var q=list[j];if(r.left<q.right&&r.right>q.left&&r.top<q.bottom&&r.bottom>q.top)return true}return false}
function cull(){var st=svg.getBoundingClientRect(),i,o,e,r,items=[],keep=[];STR=st;
 for(i=0;i<OV.length;i++)if(!OV[i].dyn)OV[i].el.classList.remove('cull');
 for(i=0;i<OV.length;i++){o=OV[i];e=o.el;if(o.dyn||e.offsetParent===null||e.style.visibility==='hidden')continue;
  if(VEIL&&!inBox(o.x,o.y,VEIL,-10)){e.classList.add('cull');continue}
  r=e.getBoundingClientRect();if(r.width<2||r.height<2)continue;
  var vw=Math.max(0,Math.min(r.right,st.right)-Math.max(r.left,st.left)),vh=Math.max(0,Math.min(r.bottom,st.bottom)-Math.max(r.top,st.top));
  if(vw*vh<.85*r.width*r.height){e.classList.add('cull');continue}
  items.push({o:o,r:r,i:i})}
 var rce=$('simrclock');if(rce&&rce.style.display!=='none'){var rr=rce.getBoundingClientRect();keep.push(rr)}
 var vbe=$('simval');if(vbe&&vbe.classList.contains('on'))keep.push(vbe.getBoundingClientRect());
 items.sort(function(a,b){return (b.o.pr-a.o.pr)||(a.i-b.i)});
 items.forEach(function(it){if(hit(it.r,keep))it.o.el.classList.add('cull');else keep.push(it.r)});KEEP=keep}
function applyCam(){var k=kNow(),h=cam.w*SH/SW,x0=cam.cx-cam.w/2,y0=cam.cy-h/2;
 svg.setAttribute('viewBox',x0.toFixed(1)+' '+y0.toFixed(1)+' '+cam.w.toFixed(1)+' '+h.toFixed(1));
 var lv=levelOf(k);if(lv!==lvNow){lvNow=lv;lay.className='simL'+lv;mini.style.display=lv>=2?'block':'none';if(BADGE)placeBadges()}
 lay.classList.toggle('simtiny',k<0.07);svg.classList.toggle('simcn',CW*k>=11.5);svg.classList.toggle('simclot',k>=0.4);
 for(var i=0;i<OV.length;i++){var o=OV[i],e=o.el;if(o.dyn)continue;e.style.transform='translate('+((o.x-x0)*k).toFixed(1)+'px,'+((o.y-y0)*k).toFixed(1)+'px) translate('+o.ax+'%,'+o.ay+'%)';if(o.w)e.style.width=(o.w*k).toFixed(1)+'px'}
 var mv=$('simmv');mv.setAttribute('x',x0.toFixed(0));mv.setAttribute('y',y0.toFixed(0));mv.setAttribute('width',cam.w.toFixed(0));mv.setAttribute('height',h.toFixed(0));
 cull();if(ST)motion(T,ST);dirty=true;csPlace()}// CLEAN SHEETS hook: the badges and cards follow the camera
function sizeNow(){var r=svg.getBoundingClientRect();SW=Math.max(100,r.width);SH=Math.max(100,r.height);if(typeof valFit==='function')valFit();BOT=valH();TOPI=clockH();mini.style.bottom=(10+BOT)+'px';if(typeof geoOffAt==='function')geoOffAt();if(GEO_ON){lvNow=-1;geoSized();return}/* GEO: the map keeps the camera */if(curPre){var f=fitOf(PRE[curPre]);cam.cx=f.cx;cam.cy=f.cy;cam.w=f.w}lvNow=-1;applyCam()}
function goPre(name,instant){name=ALIAS[name]||name;if(!PRE[name])name='whole';curPre=name;lastStop=STOPS.indexOf(name);selStops();if(GEO_ON){geoGo(name,instant);return}/* GEO: the stops are map flights */mini.classList.toggle('r',name==='farms');setVeil(name==='whole'?null:PRE[name]);var f=fitOf(PRE[name]);
 if(instant){camA=null;cam.cx=f.cx;cam.cy=f.cy;cam.w=f.w;applyCam();return}
 camA={t0:performance.now(),ms:450,a:{cx:cam.cx,cy:cam.cy,w:cam.w},b:f}}
function stepStop(d){goPre(STOPS[clamp((curPre?STOPS.indexOf(curPre):lastStop)+d,0,STOPS.length-1)])}
/* the followed lot's own line: a ring on its row at every zoom (solid while it is being packed, dashed otherwise) */
function folRing(n,t){var fl=FOL>=0?LOTS[FOL]:null,on=!!(fl&&fl.line===n),e=$('simfol'+n),k=on?(t>=fl.start&&t<fl.end?'p':'w'):'';if(e.__k===k)return;e.__k=k;
 e.setAttribute('display',on?'inline':'none');if(on){e.setAttribute('fill-opacity',k==='p'?.2:.07);e.setAttribute('stroke-dasharray',k==='p'?'none':'44 30')}}
function stepCam(now){if(!camA)return;if(GEO_ON){camA=null;return}/* GEO: the map animates the camera */var p=clamp((now-camA.t0)/camA.ms,0,1),e=p<.5?2*p*p:1-Math.pow(-2*p+2,2)/2,a=camA.a,b=camA.b;
 cam.cx=a.cx+(b.cx-a.cx)*e;cam.cy=a.cy+(b.cy-a.cy)*e;cam.w=Math.exp(Math.log(a.w)+(Math.log(b.w)-Math.log(a.w))*e);if(p>=1)camA=null;applyCam()}
function zoomAt(mx,my,f){var k=kNow(),h=cam.w*SH/SW,wx=cam.cx-cam.w/2+mx/k,wy=cam.cy-h/2+my/k;
 var nw=clamp(cam.w*f,SW/0.9,(WORLD[2]-WORLD[0])*1.3),nk=SW/nw,nh=nw*SH/SW;
 cam.cx=wx-mx/nk+nw/2;cam.cy=wy-my/nk+nh/2;cam.w=nw;freeCam();applyCam()}
/* mini-map: region blocks and the current view; click jumps there */
var mini=document.createElement('div');mini.id='simmini';
(function(){var B=[[200,600,2700,6600,FC],[DAIRY[0],DAIRY[1],DAIRY[2],DAIRY[3],CO],[LABP[0]-340,LABP[1]-140,LABP[0]+340,LABP[1]+140,LBC],[AUTHP[0]-380,AUTHP[1]-180,AUTHP[0]+380,AUTHP[1]+180,PUB],[COLD[0],COLD[1],COLD[2],COLD[3],CO],[DOCK[0],DOCK[1],DOCK[2],DOCK[3],LG]].concat(LANES.map(function(l){return [12550,l.y0,15800,l.y1,pc(l.p)]}));
 mini.innerHTML='<svg viewBox="0 0 16000 7200" preserveAspectRatio="none">'+B.map(function(b){return '<rect x="'+b[0]+'" y="'+b[1]+'" width="'+(b[2]-b[0])+'" height="'+(b[3]-b[1])+'" rx="160" fill="'+b[4]+'" fill-opacity=".3"/>'}).join('')+'<path d="M'+DOORX+' 400V6800" stroke="#8A94A6" stroke-width="60" stroke-dasharray="200 160"/><rect id="simmv" fill="rgba(15,108,189,.1)" stroke="#16202F" stroke-width="90" rx="80"/></svg>';
 stage.appendChild(mini);
 mini.addEventListener('click',function(e){if(GEO_ON)return;/* GEO: no mini-map on the map ground */var r=mini.getBoundingClientRect(),wx=(e.clientX-r.left)/r.width*16000,wy=(e.clientY-r.top)/r.height*7200;freeCam();camA={t0:performance.now(),ms:350,a:{cx:cam.cx,cy:cam.cy,w:cam.w},b:{cx:wx,cy:wy,w:cam.w}}})})();
function onUi(e){return e.target.closest&&e.target.closest('#simasm,#simmini,#simdrawer,#simval,.csui')}// CLEAN SHEETS hook: a badge, card or paper sheet (.csui) is neither a pick nor a drag
stage.addEventListener('wheel',function(e){if(GEO_ON||onUi(e))return;/* GEO: MapLibre zooms on the map ground */e.preventDefault();camA=null;var r=stage.getBoundingClientRect();zoomAt(e.clientX-r.left,e.clientY-r.top,Math.exp(e.deltaY*.0015))},{passive:false});
var drag=null,down=null;
stage.addEventListener('pointerup',function(e){if(onUi(e)){down=null;return}if(down&&Math.abs(e.clientX-down.x)+Math.abs(e.clientY-down.y)<5)pick(e.clientX,e.clientY);down=null});
stage.addEventListener('pointerdown',function(e){if(onUi(e))return;down={x:e.clientX,y:e.clientY};if(GEO_ON)return;/* GEO: only the click test; MapLibre drags */drag={x:e.clientX,y:e.clientY};camA=null;try{stage.setPointerCapture(e.pointerId)}catch(x){}svg.classList.add('drag')});
stage.addEventListener('pointermove',function(e){if(!drag||GEO_ON)return;/* GEO: MapLibre drags */var k=kNow(),dx=e.clientX-drag.x,dy=e.clientY-drag.y;if(!dx&&!dy)return;cam.cx-=dx/k;cam.cy-=dy/k;drag.x=e.clientX;drag.y=e.clientY;freeCam();applyCam()});
function endDrag(){drag=null;svg.classList.remove('drag')}
stage.addEventListener('pointerup',endDrag);stage.addEventListener('pointercancel',endDrag);
stage.addEventListener('dblclick',function(e){if(GEO_ON||onUi(e))return;/* GEO: MapLibre zooms */var r=stage.getBoundingClientRect();camA=null;zoomAt(e.clientX-r.left,e.clientY-r.top,.5)});
/* ---------- clock, caption, controls ---------- */
var MON=['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'],WD=['Sun','Mon','Tue','Wed','Thu','Fri','Sat'];
var D0=Date.UTC(2026,10,1);
function pad(n){return (n<10?'0':'')+n}
function clockText(t){var ti=Math.floor(t),d=dayOf(ti),m=ti-(d+7)*1440,dt=new Date(D0+d*86400000);
 return 'Day '+(d<0?MINUS+(-d):d)+' · '+WD[dt.getUTCDay()]+' '+dt.getUTCDate()+' '+MON[dt.getUTCMonth()]+' · '+pad(Math.floor(m/60))+':'+pad(m%60)}
var capEl=$('ct'),sidEl=$('sid');
(function(){var h=document.createElement('div');h.id='simctl';
 h.innerHTML='<div class="grp" id="simstops">'+STOPS.map(function(s,i){return '<button class="btn" data-v="'+s+'" title="Key '+(i+1)+'"><b>'+(i+1)+'</b>'+STOPN[i]+'</button>'}).join('')+'</div>'+
  '<button class="btn" id="simplay">Play</button><div class="grp" id="simspd"><button class="btn" data-s="10">10 min/s</button><button class="btn sel" data-s="60">1 h/s</button><button class="btn" data-s="360">6 h/s</button></div>'+
  '<div id="simtl"><input id="simsl" type="range" min="0" max="'+TMAX+'" step="5" value="0" aria-label="Time"></div>'+
  '<div class="grp" id="simjmp"><button class="btn" data-j="alarm" id="simjal">Alarm</button><button class="btn" data-j="h1">+1 h</button><button class="btn" data-j="h72">+72 h</button></div><label class="simalml" title="Pick the alarm"><select id="simalm" aria-label="Alarm">'+['A','C','none'].map(function(a){return '<option value="'+a+'">'+({A:'Alarm A: routine swab, slicer 3',C:'Alarm C: routine pack test',none:'No alarm'})[a]+'</option>'}).join('')+'</select></label><button class="btn" id="simalmb">The alarm</button><button class="btn" id="simfolb">Follow a lot</button><button class="btn" id="simnotb">The notice</button><button class="btn" id="simasmb">Assumptions</button><button class="btn" id="simwordb">Words</button>';
 stage.parentNode.insertBefore(h,stage);
 var tg=document.createElement('div');tg.id='simtag';tg.innerHTML='Synthetic data, illustrative figures<br>■ from the dairy’s own records<br>□ simulator only; in reality an estimate';$('cap').appendChild(tg);
 var as=document.createElement('div');as.id='simasm';stage.appendChild(as);var rc=document.createElement('div');rc.id='simrclock';rc.style.display='none';stage.appendChild(rc);
 /* the scoreboard: three tiles docked at the bottom of the stage, from the alarm on */
 var vb=document.createElement('div');vb.id='simval';vb.setAttribute('aria-label','What the solution changes');
 vb.innerHTML='<button id="simvalx" title="Show less" aria-label="Show less">▾</button>'+
  '<div class="simvt" id="simv1"><div class="simvl">To know which lots</div><div class="simvn"><div class="simvf g" id="simv1a"><b class="bl"></b><small></small></div><span class="simvvs">vs</span><div class="simvf g" id="simv1b"><b class="rd"></b><small></small></div></div><div class="simvline" id="simv1l"></div></div>'+
  '<div class="simvt" id="simv2"><div class="simvl">The cost of waiting</div><div class="simvn"><div class="simvf" id="simv2a"><b class="rd"></b><small></small></div><div class="simvbar" id="simv2b"><div class="tr"><i></i><em></em></div><div class="ax"><span>alarm</span><span>+72 h</span></div></div></div><div class="simvline" id="simv2l"></div></div>'+
  '<div class="simvt" id="simv3"><div class="simvl">A narrow recall</div><div class="simvn"><div class="simvf" id="simv3a"><b class="bl"></b><small></small></div></div><div class="simvline" id="simv3l"></div></div>';
 stage.appendChild(vb);
 var tl=$('simtl');
 buildMarks();
 for(var d=-7;d<=5;d++){var s=(d+7)*1440,e2=document.createElement('div');e2.className='dl';e2.textContent=d<0?MINUS+(-d):String(d);e2.setAttribute('data-t',s+Math.min(720,(TMAX-s)/2));tl.appendChild(e2)}
})();
function layTl(){var tl=$('simtl'),W=tl.clientWidth-16,thin=W/13<20;Array.prototype.forEach.call(tl.querySelectorAll('[data-t]'),function(e,i){e.style.left=(8+(+e.getAttribute('data-t')/TMAX)*W).toFixed(1)+'px'});
 Array.prototype.forEach.call(tl.querySelectorAll('.dl'),function(e,i){e.style.visibility=thin&&i%2?'hidden':''});
 var mk=tl.querySelector('.mk.red');if(mk)mk.textContent=W<260?'Alarm':mk.getAttribute('data-full')}
/* slider marks of the alarm in use: the alarm, each signature, alarm + 72 h */
function buildMarks(){var tl=$('simtl');[].slice.call(tl.querySelectorAll('.mk')).forEach(function(e){e.remove()});if(!SC||!(ALARM<TMAX))return;
 var M=[[ALARM,'Alarm '+hm(ALARM)+(SIGNS.length?', signed '+hm(SIGNS[0]):''),'l red']];SIGNS.forEach(function(t,i){M.push([t,i&&t-SIGNS[0]>600?(i===1?'second scope':'')+' '+hm(t):'','r'])});M.push([A72,'+72 h','l']);
 M.forEach(function(m){var e=document.createElement('div');e.className='mk '+m[2];e.textContent=m[1];e.setAttribute('data-full',m[1]);e.setAttribute('data-t',m[0]);tl.appendChild(e)})}
var T=0,playing=false,spd=60,lastNow=0,lastText=-1e9,phase=0;
/* the clock follows real elapsed time while playing, so it keeps pace even when frames are dropped */
var anchor=null;
function reanchor(){anchor=playing?{T0:T,p0:performance.now()}:null}
function setPlay(on){playing=on;reanchor();$('simplay').textContent=on?'Pause':'Play'}
function setT(v){T=clamp(v,0,TMAX);reanchor();dirty=true;textDue=true}
function tick(){if(!playing||!anchor)return;T=clamp(anchor.T0+(performance.now()-anchor.p0)/1000*spd,0,TMAX);dirty=true;if(T>=TMAX)setPlay(false)}
var textDue=true;
$('simplay').onclick=function(){if(!playing&&T>=TMAX)setT(0);setPlay(!playing)};
function setSpd(v){spd=v;reanchor();svg.classList.toggle('solid',spd>=360);Array.prototype.forEach.call($('simspd').children,function(x){x.classList.toggle('sel',+x.getAttribute('data-s')===v)});dirty=true}
$('simspd').onclick=function(e){var b=e.target.closest('button');if(!b)return;setSpd(+b.getAttribute('data-s'))};
$('simsl').oninput=function(){setT(+this.value)};
$('simctl').addEventListener('click',function(e){var b=e.target.closest('[data-j]');if(!b)return;var j=b.getAttribute('data-j');/* the three jumps are fixed moments of the chosen alarm: the alarm, alarm + 1 hour, alarm + 72 hours */
 var a0=isFinite(ALARM)?ALARM:T;if(j==='alarm')setT(a0);else if(j==='h1')setT(a0+60);else setT(a0+4320);});
$('simalm').onchange=function(){setAlarm(this.value)};
$('simstops').onclick=function(e){var b=e.target.closest('button');if(b)goPre(b.getAttribute('data-v'))};
window.addEventListener('keydown',function(e){var tg=e.target;if(tg&&(tg.tagName==='TEXTAREA'||(tg.tagName==='INPUT'&&tg.type!=='range')))return;
 if(e.key==='Escape'&&csEsc()){e.stopImmediatePropagation();e.preventDefault();return}// CLEAN SHEETS hook: Escape closes the paper sheet first, then the card
 if(e.key==='Escape'&&miEsc()){e.stopImmediatePropagation();e.preventDefault();return}// MAP INFO hook: Escape closes the open info card first
 if((e.key===' '||e.key==='Enter')&&window.TWIN&&TWIN.ly&&TWIN.ly.on&&TWIN.ly.keyLocal(tg)){e.stopImmediatePropagation();return}// layout L (wave L, trap 1; only with layout=b): a tile, the sheet, a box has the focus: the key is its own (not prevented; no other handler takes it)
 var k=e.key,h=false,onSl=tg&&tg.id==='simsl';
 if(k===' '){setPlay(!playing);h=true}
 else if((k==='ArrowLeft'||k==='ArrowRight'||k==='ArrowUp'||k==='ArrowDown')&&onSl)return;
 else if(k==='ArrowLeft'){stepStop(-1);h=true}else if(k==='ArrowRight'){stepStop(1);h=true}
 else if(/^[1-6]$/.test(k)){goPre(STOPS[+k-1]);h=true}
 else if(k==='+'||k==='='){if(GEO_ON){GEOWHEEL=performance.now();GEOMAP.zoomIn()}else zoomAt(SW/2,SH/2,.8);h=true}else if(k==='-'||k==='_'){if(GEO_ON){GEOWHEEL=performance.now();GEOMAP.zoomOut()}else zoomAt(SW/2,SH/2,1.25);h=true}/* GEO: map zoom keys */
 else if(k==='0'){goPre('whole');h=true}
 else if(k==='Escape'){closeAsm();h=true}
 else if(k==='ArrowUp'||k==='ArrowDown'||k==='Enter')h=true;
 if(h){e.stopImmediatePropagation();e.preventDefault()}},true);

/* ---------- cold-store cells: 10 x 14 pallet places, two blues by hall, line number, lot code ---------- */
var CELLS=[],CG=[],cgr=document.getElementById('simcells'),cs='';
/* enough cells for the most pallets the cold store ever holds (expect.maxColdPallets) */
var CCOL=14,CROW=Math.max(1,Math.ceil((SIM.expect.maxColdPallets||140)/CCOL)),CW=66,CH=Math.min(96,Math.floor((COLD[3]-COLD[1]-560)/CROW)-14),CPX=(COLD[2]-COLD[0]-2*40)/CCOL,CPY=CH+14;
for(var r=0;r<CROW;r++)for(var c=0;c<CCOL;c++)cs+='<g class="simcell" transform="translate('+(COLD[0]+40+(CPX-CW)/2+c*CPX).toFixed(0)+' '+(COLD[1]+540+r*CPY)+')"><rect class="cr" width="'+CW+'" height="'+CH+'" rx="9" fill="#fff" stroke="#D6E1EE" stroke-width="4"/><rect class="ch" width="'+CW+'" height="'+CH+'" rx="9" fill="url(#simhatch)" display="none"/><text class="cn" x="'+CW/2+'" y="'+(CH/2+13)+'" font-size="36"></text><text class="cl" transform="translate('+(CW-15)+' '+CH/2+') rotate(-90)" y="6" font-size="16"></text><rect class="ca" x="-7" y="-7" width="'+(CW+14)+'" height="'+(CH+14)+'" rx="14" fill="none" stroke="'+AMB+'" stroke-width="12" display="none"/><rect class="cx" x="-3" y="-3" width="'+(CW+6)+'" height="'+(CH+6)+'" rx="11" fill="none" stroke="'+RED+'" stroke-width="8" display="none"/><title></title></g>';
cgr.innerHTML=cs;CG=[].slice.call(cgr.children);CELLS=CG.map(function(g){return g.firstChild});var CELLST=[],CELLLI=[],CELLAMB=[];
var CELLRED=[];
function paintFollowCells(){var rs=recalledAt(T);for(var i=0;i<CG.length;i++){var rd=CELLLI[i]>=0&&!!rs[CELLLI[i]];if(CELLRED[i]!==rd){CELLRED[i]=rd;CG[i].children[5].setAttribute('display',rd?'inline':'none')}var on=FOL>=0&&CELLLI[i]===FOL;if(CELLAMB[i]!==on){CELLAMB[i]=on;CG[i].children[4].setAttribute('display',on?'inline':'none')}}}
function setCells(f){var list=[],keys=Object.keys(f.LP).map(Number).sort(function(a,b){return a-b});
 keys.forEach(function(li){var o=f.LP[li],tot=Math.ceil((o.c+o.h)/1200),hc=Math.min(tot,Math.ceil(o.h/1200));for(var i=0;i<tot;i++)list.push([li,i<hc?1:0])});
 for(var i=0;i<CELLS.length;i++){var s=list[i],e=CELLS[i],g=CG[i],v=s?s[0]+(s[1]?'h':''):'';CELLLI[i]=s?s[0]:-1;if(CELLST[i]===v)continue;CELLST[i]=v;
  if(s)g.setAttribute('data-li',s[0]);else g.removeAttribute('data-li');
  var ch=g.children[1],cn=g.children[2],cl=g.children[3],ti=g.lastChild;
  if(s){var lot=LOTS[s[0]],hl=lot.hall||hallOf(lot.line);e.setAttribute('fill',HALLC[hl]);e.setAttribute('stroke',s[1]?RED:'#fff');e.setAttribute('stroke-width',s[1]?14:4);e.setAttribute('data-f','1');g.setAttribute('data-f','1');
   ch.setAttribute('display',s[1]?'inline':'none');cn.textContent=lot.line;cn.setAttribute('fill',HALLT[hl]);cl.textContent=lot.id;cl.setAttribute('fill',HALLT[hl]);ti.textContent=lot.id+' · line '+lot.line+' · hall '+hl+(s[1]?' · held':'')}
  else{e.setAttribute('fill','#fff');e.setAttribute('stroke','#D6E1EE');e.setAttribute('stroke-width',4);e.removeAttribute('data-f');g.removeAttribute('data-f');ch.setAttribute('display','none');cn.textContent='';cl.textContent='';ti.textContent=''}}
 return list.length}
/* ---------- vehicles: logistics purple, never under 26 px wide ---------- */
var tanks=$('simtanks'),trucks=$('simtrucks'),PATHS={};
function mkPath(id,d){var p=document.createElementNS(NS,'path');p.setAttribute('d',d);p.setAttribute('fill','none');p.setAttribute('stroke','none');tanks.appendChild(p);PATHS[id]={el:p,len:p.getTotalLength()};return PATHS[id]}
/* farm stops along each round (arc length of the road point nearest the farm tank) */
var FSTOP={};
['north','west','south'].forEach(function(r){[1,2].forEach(function(b){var P=mkPath('t'+r+b,cr(routePts(r,b))),m={},S=[],Q=[];
 for(var s=0;s<=P.len;s+=20){S.push(s);Q.push(P.el.getPointAtLength(s))}/* the road is measured once, not once per farm (same points, same answer) */
 Object.keys(FARMPOS).forEach(function(f){var p=FARMPOS[f],tx=p[0]+253,ty=p[1]-165,best=1e18,bs=0;
  for(var i=0;i<Q.length;i++){var q=Q[i],d=(q.x-tx)*(q.x-tx)+(q.y-ty)*(q.y-ty);if(d<best){best=d;bs=S[i]}}if(best<700*700)m[f]=bs});FSTOP[r+b]=m})});
function truckD(by,n){var ny=n.y,ex=n.x-n.w/2-170;
 if(Math.abs(ny-by)<320)return 'M'+DOCKX+' '+by+'H'+(SPINEX-120)+'C'+(SPINEX+40)+' '+by+' '+(SPINEX-40)+' '+ny+' '+(SPINEX+120)+' '+ny+'H'+ex;
 var s=ny>by?1:-1;return 'M'+DOCKX+' '+by+'H'+(SPINEX-160)+'Q'+SPINEX+' '+by+' '+SPINEX+' '+(by+s*160)+'V'+(ny-s*160)+'Q'+SPINEX+' '+ny+' '+(SPINEX+160)+' '+ny+'H'+ex}
BAYY.forEach(function(by,bi){['dc','wh','cg','importer'].forEach(function(d){mkPath('r'+(bi+1)+d,truckD(by,NODE[d]))})});
var TKBAY={};(function(){var busy=[0,0],o=SIM.tankers.map(function(k,i){return i}).sort(function(a,b){return SIM.tankers[a].arrive-SIM.tankers[b].arrive});
 o.forEach(function(i){var k=SIM.tankers[i],b=busy[0]<=k.arrive?0:(busy[1]<=k.arrive?1:(busy[0]<=busy[1]?0:1));busy[b]=k.unloadEnd;TKBAY[i]=k.bay||b+1})})();
var TKP={},TRP={},TKPLAN={};
function mkG(parent,id,inner){var g=document.createElementNS(NS,'g');g.setAttribute('data-id',id);g.innerHTML='<g class="vs">'+inner+'</g>';parent.appendChild(g);return g}
function tagOv(col){var o=ov('','tag sim-lod2',0,0,-50,-100);o.dyn=true;o.el.style.setProperty('--c',col);o.el.style.visibility='hidden';o.txt='';return o}
function getTk(i){var p=TKP[i];if(p)return p;var k=SIM.tankers[i];
 var g=mkG(tanks,k.id,'<g class="pl" style="--c:'+LG+'">'+ICON.tanker()+'</g><rect class="bb" x="-60" y="34" width="120" height="13" rx="4" fill="#fff" stroke="'+LG+'" stroke-width="2.5"/><rect class="bf" x="-60" y="34" width="0" height="13" rx="4" fill="#F0B429"/>');
 p=TKP[i]={g:g,vs:g.firstChild,bar:g.querySelector('.bf'),barBg:g.querySelector('.bb'),pill:tagOv(LG)};return p}
function getTr(i){var k=TRUCKS[i],p=TRP[k.id];if(p)return p;
 var g=mkG(trucks,k.id,'<rect class="trec" x="-92" y="-50" width="180" height="110" rx="26" fill="#FDECEC" stroke="'+RED+'" stroke-width="7" display="none"/><rect class="tamb" x="-86" y="-44" width="168" height="98" rx="22" fill="#FFF4E4" stroke="'+AMB+'" stroke-width="7" display="none"/><g class="pl" style="--c:'+LG+'">'+ICON.truck()+'</g><rect class="bb" x="-55" y="33" width="110" height="13" rx="4" fill="#fff" stroke="'+LG+'" stroke-width="2.5"/><rect class="bf" x="-55" y="33" width="0" height="13" rx="4" fill="'+LG+'"/>');
 p=TRP[k.id]={g:g,vs:g.firstChild,amb:g.querySelector('.tamb'),rec:g.querySelector('.trec'),bar:g.querySelector('.bf'),barBg:g.querySelector('.bb'),pill:tagOv(LG)};return p}
function tkPlan(i){var p=TKPLAN[i];if(p)return p;var k=SIM.tankers[i],b=TKBAY[i],P=PATHS['t'+k.route+b],fs=FSTOP[k.route+b]||{};
 var ss=(k.farms||[]).map(function(f){return fs[f]}).filter(function(x){return x!=null}).sort(function(a,b){return a-b});
 var D=Math.max(1,k.arrive-k.depart),n=ss.length,pz=n?Math.min(.3*D/n,20):0,v=P.len/Math.max(1,D-pz*n);
 return TKPLAN[i]={P:P,ss:ss,pz:pz,v:v}}
function tkPos(p,e){var s=0,tm=0;for(var j=0;j<p.ss.length;j++){var dt=(p.ss[j]-s)/p.v;if(e<tm+dt)return s+(e-tm)*p.v;tm+=dt;s=p.ss[j];if(e<tm+p.pz)return s;tm+=p.pz}return Math.min(p.P.len,s+(e-tm)*p.v)}
function setTag(o,t){if(o.txt!==t){o.txt=t;o.el.innerHTML=t}}
function showG(p,x,y,sc,op,attr,on){p.g.style.display='';p.g.style.opacity=op;p.g.setAttribute('transform','translate('+x.toFixed(1)+' '+y.toFixed(1)+')');p.vs.setAttribute('transform','scale('+sc.toFixed(3)+')');
 if(on)p.g.setAttribute(attr,'1');else p.g.removeAttribute(attr)}
function hideP(p){if(p.g.style.display!=='none'){p.g.style.display='none';p.pill.el.style.visibility='hidden'}}
var DRAWN={tk:[],tr:[]};
function drawVehicles(t,s,tags){
 var shownT={},shownR={},sc=Math.max(2,VEHMINPX/(VEHW*kNow()));
 (GEO_ON?s.tk.un:s.tk.on.concat(s.tk.un)).forEach(function(i){/* GEO: on the map ground a tanker on the road is on the map */var k=SIM.tankers[i],p=getTk(i),pl=tkPlan(i),un=t>=k.arrive,pt;shownT[i]=1;
  pt=pl.P.el.getPointAtLength(un?pl.P.len:tkPos(pl,t-k.depart));
  showG(p,pt.x,pt.y,sc,1,'data-tk',true);
  var pr=un?clamp((t-k.arrive)/(k.unloadEnd-k.arrive),0,1):0;p.bar.setAttribute('width',(120*pr).toFixed(1));p.barBg.style.display=un?'':'none';p.bar.style.display=un?'':'none';
  setTag(p.pill,'<b>'+k.id+'</b>'+(un?' · '+fmt(k.litres)+' L':''));tags.push({o:p.pill,x:pt.x,y:pt.y-36*sc})});
 /* after unloading: drive back out for about 30 minutes and fade */
 SIM.tankers.forEach(function(k,i){if(GEO_ON||t<k.unloadEnd||/* GEO: no drive-back on the map ground */t>=k.unloadEnd+30||shownT[i])return;var p=getTk(i),pl=tkPlan(i),e=t-k.unloadEnd,pt=pl.P.el.getPointAtLength(Math.max(0,pl.P.len-e*pl.v));shownT[i]=1;
  showG(p,pt.x,pt.y,sc,(1-e/30).toFixed(2),'data-tk',false);p.barBg.style.display='none';p.bar.style.display='none';p.pill.el.style.visibility='hidden'});
 for(var i in TKP)if(!shownT[i])hideP(TKP[i]);
 (GEO_ON?s.tr.ld:s.tr.ld.concat(s.tr.on)).forEach(function(i){/* GEO: on the map ground a truck on the road is on the map */var k=TRUCKS[i],p=getTr(i),ld=t<k.depart,pt,op=1;shownR[k.id]=1;
  if(ld){pt={x:DOCKX,y:BAYY[k.bay-1]}}else{var P=PATHS['r'+k.bay+k.dest];pt=P.el.getPointAtLength(P.len*clamp((t-k.depart)/(k.arrive-k.depart),0,1));op=clamp((k.arrive-t)/12,0,1)}
  showG(p,pt.x,pt.y,sc,op.toFixed(2),'data-tr',true);
  var fr=ld?truckLoaded(k,Math.floor(t)):1;p.bar.setAttribute('width',(110*fr).toFixed(1));p.barBg.style.display=ld?'':'none';p.bar.style.display=ld?'':'none';
  var tg=truckTag(k,t,ld,fr);/* GEO: the tag text comes from truckTag, shared with the map */
  p.amb.setAttribute('display',tg.fp>0?'inline':'none');p.rec.setAttribute('display',tg.rp>0?'inline':'none');setTag(p.pill,tg.h);
  p.pill.el.classList.toggle('amb',tg.amb);p.pill.el.classList.toggle('red',tg.red);tags.push({o:p.pill,x:pt.x,y:pt.y-36*sc})});
 for(var j in TRP)if(!shownR[j])hideP(TRP[j])}
/* GEO: a truck's tag (follow-a-lot amber, recalled red, loading, on the road), one text for the drawing and the map; fr = share loaded */
function truckTag(k,t,ld,fr){var ti=Math.floor(t),pal=ld?Math.round(k.pallets*fr):k.pallets,nl=lotsOn(k,ti),fp=FOL>=0?lotOnTruck(k,FOL,ti):0,rset=recalledAt(t),rp=0;
 k.lots.forEach(function(q){if(rset[q[0]])rp+=lotOnTruck(k,q[0],ti)});
 var h=fp>0?'carries <b>'+LOTS[FOL].id+'</b>: '+Math.ceil(fp/1200)+' pallet'+(Math.ceil(fp/1200)===1?'':'s')
  :rp>0?'carries recalled lots: <b>'+Math.ceil(rp/1200)+'</b> pallet'+(Math.ceil(rp/1200)===1?'':'s')
  :ld?'loading '+CHW[k.channel].replace(/^to /,'for ')+' · <b>'+pal+'</b> of '+k.pallets+' pallets'
  :CHW[k.channel]+' · <b>'+pal+'</b> pallets · '+nl+' lot'+(nl===1?'':'s');
 return {h:h,fp:fp,rp:rp,amb:fp>0,red:!(fp>0)&&rp>0}}
function lotOnTruck(tr,li,t){var l=LOADEV[tr.id]||[],s=0;for(var i=0;i<l.length;i++)if(l[i][3]===li)s+=amt(l[i],t);return s}
function lotsOn(tr,t){var l=LOADEV[tr.id]||[],seen={},n=0;for(var i=0;i<l.length;i++)if(amt(l[i],t)>0&&!seen[l[i][3]]){seen[l[i][3]]=1;n++}return n}
/* tags: shown at region level and closer, never over a fixed label or another tag, hidden at 6 h/s */
function placeTags(tags){var st=STR||stage.getBoundingClientRect(),k=kNow(),h=cam.w*SH/SW,x0=cam.cx-cam.w/2,y0=cam.cy-h/2,placed=[];
 tags.forEach(function(it){var o=it.o,e=o.el,ok=lvNow>=2&&spd<360&&(!VEIL||inBox(it.x,it.y,VEIL,-10));
  if(ok){o.x=it.x;o.y=it.y;var px=(it.x-x0)*k,py=(it.y-y0)*k;e.style.transform='translate('+px.toFixed(1)+'px,'+py.toFixed(1)+'px) translate(-50%,-100%)';
   var w=e.offsetWidth,hh=e.offsetHeight,r={left:st.left+px-w/2,right:st.left+px+w/2,top:st.top+py-hh,bottom:st.top+py};
   if(r.left<st.left||r.right>st.right||r.top<st.top||r.bottom>st.bottom||hit(r,KEEP)||hit(r,placed))ok=false;else placed.push(r)}
  e.style.visibility=ok?'visible':'hidden'})}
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
/* === CLEAN SHEETS START === */
/* Cleaning records inside the drawn dairy, as simulated paper, from data/map-info.js (MAPINFO.cleanSheets and MAPINFO.pasteurisation, alarm A's world).
   A small clipboard badge beside each slicer and the grater toggles a compact card (look C) next to the machine with the latest sheet at the clock;
   a click on the card opens the photographed paper form (look A) with previous and next through that machine's sheets. A chart badge at the
   pasteuriser toggles a strip with the latest make-lot's heat treatment. The badges, not the machines, are the click targets: a click on a line's
   band or a slicer still follows its lot (pick). Shown only while the drawing is visible, at region level or closer; without MAPINFO nothing here runs.
   Hooks, each marked CLEAN SHEETS hook: applyCam -> csPlace; text -> csUpdate; onUi (.csui: no pick, no drag); the key handler -> csEsc.
   URL: sheet=SL-1|SL-2|SL-3|SL-4|GR-5|PAST opens that card at load; sheet=<machine>&full=1 opens the paper sheet. */
var CSD=(window.MAPINFO&&window.MAPINFO.cleanSheets&&window.MAPINFO.cleanSheets.sheets)?window.MAPINFO.cleanSheets:null,CSP=(window.MAPINFO&&window.MAPINFO.pasteurisation&&window.MAPINFO.pasteurisation.rows)?window.MAPINFO.pasteurisation:null;
var CSBOX=null,CSB={},CSCARD=null,CSLEAD=null,CSFULL=null,CSSEL=null,CSOPEN=false,CSIDX=-1,CSPIN=false,CSKEY='',CSFKEY='',CSWARN=false,CSCUT=null;
var CSAT={'SL-1':[STX.slicer+225,LY[1]-120],'SL-2':[STX.slicer+225,LY[2]-120],'SL-3':[STX.slicer+225,LY[3]-120],'SL-4':[STX.slicer+225,LY[4]-120],'GR-5':[STX.slicer+225,LY[5]-120],PAST:[PAST[0]+175,PAST[1]-150]};
var CSKIND={deep:['Weekly deep clean','WEEKLY DEEP CLEAN'],full:['Daily full clean','DAILY FULL CLEAN'],short:['Short clean between runs','SHORT CLEAN BETWEEN RUNS']};
function csWarn(e){if(!CSWARN){CSWARN=true;if(window.console)console.warn('clean sheets: '+(e&&e.message))}}
function csName(id){var m=/^(SL|GR)-(\d)$/.exec(id||'');return m?(m[1]==='SL'?'Slicer '+m[2]:'Grater, line '+m[2]):String(id)}
function csLine(id){return +String(id).slice(-1)}
function csCap(s){s=String(s||'');return s.charAt(0).toUpperCase()+s.slice(1)}
function csDT(t){return 'Day '+dayLab(dayOf(t))+', '+hm(t)}
/* the data is alarm A's world: with another alarm, nothing from the first positive lab report on (as the map's info cards) */
function csCut(){if(ALM==='A')return Infinity;if(CSCUT===null){CSCUT=Infinity;((window.MAPINFO||{}).reports||[]).forEach(function(r){if(r.positives>0&&r.t<CSCUT)CSCUT=r.t})}return CSCUT}
/* the sheets of a machine filled in by t (a clean shows once it has ended) */
function csList(id,t){var c=csCut();return ((CSD&&CSD.sheets[id])||[]).filter(function(x){return x.end<=t&&x.start<c})}
/* where a sheet stands at t: ok (verified), no (not verified), or the verification still running: due, taken, sent */
function csState(x,t){if(x.kind!=='deep')return 'no';if(x.report!=null&&t>=x.report)return x.verified?'ok':'no';
 var sw=x.swabs||[];if(!sw.length||t<sw[0].taken)return 'due';return x.sent!=null&&t>=x.sent?'sent':'taken'}
function csStateTxt(x,st){return st==='ok'?'<span class="ok">Verified</span>, swabs negative':st==='no'?'<span class="no">Not verified</span>'+(x.kind==='deep'?'':', no swabs taken'):
 st==='sent'?'<span class="aw">Swabs sent, result awaited</span>':st==='taken'?'<span class="aw">Swabs taken, result awaited</span>':'<span class="aw">Swabs due 3 hours into the next run</span>'}
/* the small paper picture of the compact card: lines, ticks and the stamp */
function csThumb(st,kind){var s='<svg class="csth" width="62" height="86" viewBox="0 0 70 96" aria-hidden="true"><rect x="1" y="1" width="68" height="94" fill="#fbf8ef" stroke="#9aa6b4"/><rect x="8" y="8" width="'+(kind==='short'?44:38)+'" height="4" fill="#555"/><rect x="8" y="17" width="54" height="2" fill="#bbb"/><rect x="8" y="23" width="54" height="2" fill="#bbb"/>'+
 '<path d="M9 34 l2 3 l4 -6 M9 44 l2 3 l4 -6 M9 54 l2 3 l4 -6" fill="none" stroke="#1f3fa8" stroke-width="1.5" stroke-linecap="round"/><rect x="20" y="33" width="34" height="2" fill="#bbb"/><rect x="20" y="43" width="28" height="2" fill="#bbb"/><rect x="20" y="53" width="32" height="2" fill="#bbb"/>';
 if(st==='ok')s+='<g transform="rotate(-8 35 80)"><rect x="9" y="71" width="52" height="18" rx="2" fill="none" stroke="#1d7a4a" stroke-width="1.8"/><text x="35" y="83.5" text-anchor="middle" font-family="Arial,sans-serif" font-weight="700" font-size="8.5" fill="#1d7a4a">VERIFIED</text></g>';
 else if(st==='no')s+='<g transform="rotate(6 35 82)"><rect x="5" y="73" width="60" height="18" rx="2" fill="none" stroke="#b3261e" stroke-width="1.8"/><text x="35" y="85.5" text-anchor="middle" font-family="Arial,sans-serif" font-weight="700" font-size="7.5" fill="#b3261e">NOT VERIFIED</text></g>';
 else s+='<text x="35" y="84" text-anchor="middle" font-family="Arial,sans-serif" font-size="7.5" fill="#8a5a00">result awaited</text>';
 return s+'</svg>'}
/* the paper form (look A), built from one sheet at t */
function csPaper(id,x,t){var st=csState(x,t),o=[],y,ln=csLine(id);
 function T(a,b,c,s,ex){o.push('<text x="'+a+'" y="'+b+'" class="'+c+'"'+(ex||'')+'>'+esc(s)+'</text>')}
 function B(a,b,w,h){o.push('<rect x="'+a+'" y="'+b+'" width="'+w+'" height="'+h+'" class="bx"/>')}
 function K(a,b){o.push('<path d="M'+(a+2)+' '+(b+7)+' l4 5 l9 -14" class="tk"/>')}
 function H(a,b,c){o.push('<line x1="'+a+'" y1="'+b+'" x2="'+c+'" y2="'+b+'" class="ln"/>')}
 T(16,30,'prh',CSKIND[x.kind][1]);T(16,46,'prs','Hall '+hallOf(ln)+', cleaning record');H(16,54,344);
 T(16,82,'pr','Machine');B(70,64,112,26);T(78,83,'hw',csName(id).replace(/, line \d$/,''));T(196,82,'pr','Day');B(224,64,80,26);T(232,83,'hw','Day '+dayLab(dayOf(x.start)));
 T(16,114,'pr','Start');B(70,96,90,26);T(78,115,'hw',hm(x.start));T(196,114,'pr','End');B(224,96,90,26);T(232,115,'hw',hm(x.end));y=122;
 if(x.cutShort){y+=28;T(16,y,'pr','Planned');H(70,y+4,344);T(74,y,'hw',(x.plannedMin?x.plannedMin+' min, ':'')+'cut short'+(x.actualMin?' after '+x.actualMin+' min':''))}
 y+=30;T(16,y,'prb','Steps done (tick each)');
 (x.steps||[]).forEach(function(s){y+=24;B(16,y-12,14,14);if(s[1])K(16,y-12);T(40,y,'pr',csCap(s[0]))});
 y+=34;T(16,y,'pr','Signed (role)');H(92,y+4,344);T(96,y,'hw',x.signedByRole||'');
 if(x.kind==='deep'){var p=x.preStart||{},ps=p.t!=null&&t>=p.t;y+=14;B(16,y,328,52);T(24,y+17,'prb','Pre-start check, next morning');
  if(ps){T(24,y+42,'hw',hm(p.t));B(88,y+30,14,14);if(p.result==='pass')K(88,y+30);T(108,y+42,'pr',p.result==='pass'?'Passed':csCap(p.result||''))}else T(24,y+42,'hws','not yet');
  y+=64;var sw=x.swabs||[],rep=x.report!=null&&t>=x.report,h=86;B(16,y,328,h);T(24,y+16,'prb','Verification: swabs, 3 hours into next run');
  sw.slice(0,3).forEach(function(w,i){var cx=24+i*104;T(cx,y+36,'pr',csCap(w.site));
   T(cx,y+54,rep?'hws':'hwa',rep?(w.result==='not_detected'?'negative':w.result==='detected'?'positive':String(w.result||'')):t>=w.taken?(x.sent!=null&&t>=x.sent?'sent':'taken '+hm(w.taken)):'')});
  if(!sw.length)T(24,y+40,'hws','none recorded');
  T(24,y+76,'pr','Lab report received');T(136,y+76,rep?'hws':'hwa',rep?csDT(x.report)+(x.verified?', all negative':''):'awaited');y+=h}
 else{y+=14;B(16,y,328,44);T(24,y+17,'prb','Verification: swabs');T(24,y+35,'hws','none taken');y+=44}
 y+=12;
 if(st==='ok')o.push('<g transform="rotate(-6 272 '+(y+16)+')"><rect x="196" y="'+y+'" width="152" height="32" rx="4" class="sok"/><text x="272" y="'+(y+23)+'" text-anchor="middle" class="sokt">VERIFIED</text></g>');
 else if(st==='no')o.push('<g transform="rotate(5 262 '+(y+16)+')"><rect x="164" y="'+y+'" width="184" height="32" rx="4" class="sno"/><text x="256" y="'+(y+22)+'" text-anchor="middle" class="snot">NOT VERIFIED</text></g>');
 else T(24,y+22,'hwa',st==='due'?'swabs due 3 hours into the next run':st==='taken'?'swabs taken, result awaited':'swabs sent, result awaited');
 y+=44;return {h:y,svg:o.join('')}}
/* ---------- the elements ---------- */
function csBadgeSVG(past){return past?'<svg viewBox="0 0 20 24" aria-hidden="true"><rect class="cbb" x="1" y="3" width="18" height="18" rx="3" fill="#fdfbf3" stroke="#6b7785" stroke-width="1.4"/><path d="M3 8H17M3 13H17M3 18H17" stroke="#d9cfb2" stroke-width=".8"/><path d="M3 18 L6 17 L8 9 L12 8.5 L14 9 L16 17 L18 18" fill="none" stroke="#b3261e" stroke-width="1.5" stroke-linejoin="round"/></svg>'
 :'<svg viewBox="0 0 20 24" aria-hidden="true"><rect class="cbb" x="1.5" y="2.5" width="17" height="20.5" rx="2.5" fill="#8a6a45" stroke="#5e4630" stroke-width="1.2"/><rect x="4" y="5.5" width="12" height="15.5" fill="#fbf8ef"/><rect x="6" y="1" width="8" height="4" rx="1.2" fill="#a9adb2" stroke="#6c7075" stroke-width=".8"/><path d="M6 10 l1.3 1.6 l2.6 -3.4 M6 15 l1.3 1.6 l2.6 -3.4" fill="none" stroke="#1f3fa8" stroke-width="1.1" stroke-linecap="round"/><path d="M11 10.5H14.5M11 15.5H14.5" stroke="#999" stroke-width=".9"/></svg>'}
function csInit(){if(CSBOX||(!CSD&&!CSP))return;
 try{CSBOX=document.createElement('div');CSBOX.id='csbox';stage.appendChild(CSBOX);
  Object.keys(CSAT).forEach(function(id){if(id==='PAST'?!CSP:!(CSD.sheets||{})[id])return;var b=document.createElement('div');b.className='csbadge csui';b.setAttribute('data-cs',id);
   b.title=id==='PAST'?'Pasteuriser record: click':'Cleaning sheets of '+csName(id).toLowerCase()+': click';b.innerHTML=csBadgeSVG(id==='PAST');CSBOX.appendChild(b);CSB[id]=b;
   b.addEventListener('click',function(e){e.stopPropagation();csToggle(id)})});
  CSLEAD=document.createElement('div');CSLEAD.className='cslead';CSBOX.appendChild(CSLEAD);
  CSCARD=document.createElement('div');CSCARD.className='cscard csui';CSBOX.appendChild(CSCARD);
  CSCARD.addEventListener('click',function(e){e.stopPropagation();var tg=e.target;if(tg.closest('.csx')){csClose();return}if(CSSEL==='PAST')return;
   var dp=tg.closest('[data-deep]');csFull(dp?+dp.getAttribute('data-deep'):-1)});
  CSFULL=document.createElement('div');CSFULL.className='cssheet csui';CSBOX.appendChild(CSFULL);
  CSFULL.addEventListener('click',function(e){e.stopPropagation();var b=e.target.closest('button');if(!b)return;var a=b.getAttribute('data-a');
   if(a==='x')csFullClose();else if(a==='p'||a==='n'){var n=csList(CSSEL,T).length;if(!n)return;var i=CSIDX<0||CSIDX>=n?n-1:CSIDX;i=clamp(i+(a==='p'?-1:1),0,n-1);CSIDX=i;CSPIN=i<n-1;CSFKEY='';csUpdate(T)}});
  ['pointerdown','mousedown','dblclick','wheel'].forEach(function(n){[CSCARD,CSFULL].forEach(function(el){el.addEventListener(n,function(e){e.stopPropagation()},n==='wheel'?{passive:true}:false)})});
  /* slider marks: each deep clean (thin teal tick) and its verification report (small green dot), quieter than the alarm marks */
  var tl=$('simtl');if(tl&&CSD)(CSD.machines||Object.keys(CSD.sheets)).forEach(function(id){(CSD.sheets[id]||[]).forEach(function(x){if(x.kind!=='deep')return;
   var m=document.createElement('div');m.className='csmk d';m.setAttribute('data-t',x.start);m.title=csName(id)+': weekly deep clean, '+csDT(x.start);tl.appendChild(m);
   if(x.report!=null){var v=document.createElement('div');v.className='csmk v';v.setAttribute('data-t',x.report);v.title=csName(id)+': deep clean '+(x.verified?'verified':'not verified')+' by the lab report, '+csDT(x.report);tl.appendChild(v)}})});
  var q=new URLSearchParams(location.search),sq=q.get('sheet');if(sq&&CSB[sq]){CSSEL=sq;CSOPEN=q.get('full')==='1'&&sq!=='PAST';CSIDX=-1;CSPIN=false}
  window.__CS={open:function(id,full){if(!CSB[id])return false;CSSEL=id;CSOPEN=!!full&&id!=='PAST';CSIDX=-1;CSPIN=false;CSKEY=CSFKEY='';csUpdate(T);return true},close:function(){csClose()},
   prev:function(){var b=CSFULL.querySelector('[data-a=p]');if(b)b.click()},next:function(){var b=CSFULL.querySelector('[data-a=n]');if(b)b.click()},
   state:function(){return {sel:CSSEL,full:CSOPEN,idx:CSIDX,card:CSCARD.style.display!=='none'?CSCARD.textContent:'',sheet:CSFULL.style.display!=='none'?CSFULL.textContent:''}}}/* test-only */
 }catch(e){csWarn(e)}}
function csToggle(id){if(CSSEL===id){csClose();return}CSSEL=id;CSOPEN=false;CSIDX=-1;CSPIN=false;CSKEY=CSFKEY='';dirty=true;csUpdate(T)}
function csClose(){CSSEL=null;CSOPEN=false;CSKEY=CSFKEY='';if(CSCARD){CSCARD.style.display='none';CSFULL.style.display='none';CSLEAD.style.display='none'}csPlace()}
function csFull(i){if(!CSSEL||CSSEL==='PAST')return;var n=csList(CSSEL,T).length;CSOPEN=true;CSIDX=i>=0&&i<n?i:n-1;CSPIN=i>=0&&i<n-1;CSFKEY='';csUpdate(T)}
function csFullClose(){CSOPEN=false;CSFKEY='';CSKEY='';CSFULL.style.display='none';csUpdate(T)}
function csEsc(){if(!CSSEL)return false;if(CSOPEN)csFullClose();else csClose();return true}/* hook in the page's key handler */
/* ---------- the words ---------- */
function csCardHTML(id,t){if(id==='PAST')return csPastHTML(t);var L=csList(id,t),x=L[L.length-1];
 var h='<button class="csx" type="button" title="Close" aria-label="Close">&times;</button>';
 if(!x)return h+'<div class="csfacts"><b>'+esc(csName(id))+'</b>No cleaning sheet yet in this run.</div>';
 var st=csState(x,t),kd=CSKIND[x.kind][0]+(x.cutShort?', cut short':'');
 h+='<div class="csmini">'+csThumb(st,x.kind)+'<ul class="csfacts"><li><b>Machine</b>'+esc(csName(id))+'</li><li><b>Kind of clean</b>'+esc(kd)+'</li><li><b>Start to end</b>'+esc(csDT(x.start)+' to '+hm(x.end))+'</li><li><b>Signed by</b>'+esc(x.signedByRole||'')+'</li><li><b>Verified</b>'+csStateTxt(x,st)+'</li></ul></div>';
 if(x.kind!=='deep'){var di=-1;L.forEach(function(s,i){if(s.kind==='deep')di=i});
  if(di>=0){var d=L[di],ds=csState(d,t);h+='<div class="csdeep">Last deep clean: <a data-deep="'+di+'">Day '+dayLab(dayOf(d.start))+'</a>, '+(ds==='ok'?'<span class="ok">verified</span> '+esc(csDT(d.report)):ds==='no'?'<span class="no">not verified</span>':'<span class="aw">result awaited</span>')+'</div>'}}
 if(x.fromAssumptions)h+='<div class="csgrey">times from the cleaning schedule</div>';
 return h+'<div class="cshint">Click the card for the paper sheet</div>'}
function csPastHTML(t){var F=CSP.fields,R=CSP.rows,ix={},r=null,c=csCut();F.forEach(function(f,i){ix[f]=i});
 R.forEach(function(x){if(x[ix.start]<=t&&(!r||x[ix.start]>r[ix.start]))r=x});
 var h='<button class="csx" type="button" title="Close" aria-label="Close">&times;</button>';if(!r)return h+'<h5>Pasteuriser</h5><span class="csl">No make-lot heated yet in this run.</span>';
 var run=t<r[ix.end],tn=r[ix.tempMinC],tx=r[ix.tempMaxC],hs=r[ix.holdS],dv=r[ix.diversions],ok=r[ix.result]==='passed',lc=CSP.limitC,ls=CSP.limitHoldS;
 /* a printed chart-recorder strip: grid, the limit (dashed red), a trace that rises, holds between the lowest and highest recorded temperature, and falls */
 function Y(c){return (52-(clamp(c,60,80)-60)*2.2).toFixed(1)}
 var pts=[[0,52],[30,52],[52,Y(tn+.2)],[80,Y(tx)],[110,Y(tn)],[140,Y((tn+tx)/2)],[170,Y(tx-.1)],[200,Y(tn+.1)],[222,Y((tn+tx)/2)],[244,52],[266,52]];if(run)pts=pts.slice(0,1+Math.max(2,Math.round(9*clamp((t-r[ix.start])/Math.max(1,r[ix.end]-r[ix.start]),0,1))));
 var s='<svg class="csstrip" width="266" height="58" viewBox="0 0 266 58" aria-hidden="true"><rect width="266" height="58" fill="#fdfbf3" stroke="#c9bfa0"/>';
 for(var g=10;g<266;g+=22)s+='<path d="M'+g+' 0V58" stroke="#ece3c8" stroke-width="1"/>';[12,23,34,45].forEach(function(gy){s+='<path d="M0 '+gy+'H266" stroke="#ece3c8" stroke-width="1"/>'});
 s+='<path d="M0 '+Y(lc)+'H266" stroke="#b3261e" stroke-width="1" stroke-dasharray="4 3"/><text x="262" y="'+(+Y(lc)-3)+'" text-anchor="end" font-family="Arial,sans-serif" font-size="8.5" fill="#b3261e">'+lc+' °C limit</text>';
 s+='<polyline points="'+pts.map(function(p){return p[0]+','+p[1]}).join(' ')+'" fill="none" stroke="#1f3fa8" stroke-width="1.6" stroke-linejoin="round"/></svg>';
 var np={};R.forEach(function(x){np[x[ix.pasteuriser]]=1});h+='<h5>Pasteuriser '+esc(String(r[ix.pasteuriser]).replace(/^PAST-/,''))+' of '+Object.keys(np).length+' · make-lot '+esc(r[ix.makeLot])+'</h5>'+s;
 h+='<span class="csl">'+esc(csDT(r[ix.start])+(run?', heating now':' to '+hm(r[ix.end])))+' · vat '+r[ix.vat]+' · '+fmt(r[ix.litres])+' L</span>';
 if(run)h+='<span class="csl">Heating to at least '+lc+' °C for '+ls+' s</span>';
 else h+='<span class="csl">Heated <b>'+tn.toFixed(1)+(tx!==tn?' to '+tx.toFixed(1):'')+' °C</b> for <b>'+(+hs)+' s</b>, limit '+lc+' °C for '+ls+' s</span><span class="csl">'+(dv?'<span class="no">'+dv+' diversion'+(dv===1?'':'s')+'</span>':'No diversion')+', '+(ok?'<span class="ok">passed</span>':'<span class="no">'+esc(r[ix.result])+'</span>')+'</span>';
 return h+'<div class="csgrey">recorded by the '+esc(CSP.checkedByRole||'process operator')+'; the trace is drawn from the lowest and highest temperature only</div>'}
function csFullHTML(id,t){var L=csList(id,t),n=L.length,i=CSPIN&&CSIDX>=0&&CSIDX<n?CSIDX:n-1;CSIDX=i;
 var h='<div class="cshd"><b>'+esc(csName(id))+': cleaning sheets</b><span class="csn">'+(n?(i+1)+' of '+n:'')+'</span><button type="button" data-a="p"'+(i<=0?' disabled':'')+'>previous</button><button type="button" data-a="n"'+(i>=n-1?' disabled':'')+'>next</button><button type="button" class="csx" data-a="x" title="Close" aria-label="Close">&times;</button></div>';
 if(!n)return {h:h+'<div class="csempty">No cleaning sheet yet in this run.</div>',ph:0};
 var x=L[i],p=csPaper(id,x,t);
 h+='<div class="csdesk"><div class="csboard'+(i%2?' r2':'')+'"><div class="csclip"></div><svg class="cspaper" viewBox="0 0 360 '+p.h+'" role="img" aria-label="'+esc('Paper form: '+CSKIND[x.kind][0]+', '+csName(id)+', '+csDT(x.start))+'">'+p.svg+'</svg></div></div>';
 if(x.fromAssumptions)h+='<div class="csnote">times from the cleaning schedule</div>';
 return {h:h,ph:p.h}}
/* ---------- every text update (hook in text) and every camera move (hook in applyCam) ---------- */
function csUpdate(t){if(!CSBOX)return;
 try{if(CSSEL){var L=CSSEL==='PAST'?null:csList(CSSEL,t),x=L&&L[L.length-1],k=CSSEL+'|'+ALM+'|'+(L?L.length+'|'+(x?csState(x,t)+'|'+(x.preStart&&x.preStart.t<=t?1:0):''):Math.floor(t/5));
   if(k!==CSKEY){CSKEY=k;CSCARD.innerHTML=csCardHTML(CSSEL,t);CSCARD.classList.toggle('cspast',CSSEL==='PAST');CSCARD.setAttribute('data-cs',CSSEL)}
   if(CSOPEN){var n=L.length,i=CSPIN&&CSIDX>=0&&CSIDX<n?CSIDX:n-1,y=L[i],fk=CSSEL+'|'+i+'|'+n+'|'+(y?[csState(y,t),y.preStart&&y.preStart.t<=t?1:0,(y.swabs||[]).filter(function(w){return w.taken<=t}).length].join(','):'');
    if(fk!==CSFKEY){CSFKEY=fk;var f=csFullHTML(CSSEL,t);CSFULL.innerHTML=f.h;CSFULL.__ph=f.ph}}}
  csPlace()}catch(e){csWarn(e)}}
/* region level or closer; the two dairy stops always (with the alarm clock and the value band open, their fit can fall to the whole-chain level) */
function csVisible(){if(!CSBOX||(lvNow<2&&curPre!=='halls'&&curPre!=='cheese'))return false;if(document.body.classList.contains('geowait'))return false;var o=lay.style.opacity;return o===''||+o>=.5}
function csPlace(){if(!CSBOX)return;
 try{var vis=csVisible(),k=kNow(),h=cam.w*SH/SW,x0=cam.cx-cam.w/2,y0=cam.cy-h/2,top=clockH()+4,bot=SH-BOT-4,anc=null;
  for(var id in CSB){var b=CSB[id],p=CSAT[id],px=(p[0]-x0)*k,py=(p[1]-y0)*k,on=vis&&px>8&&px<SW-8&&py>top+10&&py<bot-10&&(!VEIL||inBox(p[0],p[1],VEIL,-10));
   if(on){b.style.transform='translate('+(px-10).toFixed(1)+'px,'+(py-12).toFixed(1)+'px) scale('+(lvNow>=3?1:lvNow===2?.9:.75)+')';/* smaller on a small drawing */if(id===CSSEL)anc=[px,py]}
   var d=on?'block':'none';if(b.style.display!==d)b.style.display=d;b.classList.toggle('on',id===CSSEL)}
  /* the paper sheet: left of the stage, below the alarm clock when it would reach it, above the value band */
  if(CSSEL&&CSOPEN&&vis){CSFULL.style.display='block';var rc=$('simrclock'),t0=8;CSFULL.style.top=t0+'px';
   var avail=Math.max(160,bot-t0-6),ph=CSFULL.__ph||0,sv=CSFULL.querySelector('svg.cspaper');
   if(sv&&ph){var s=clamp((avail-112)/ph,.45,1);sv.setAttribute('width',(360*s).toFixed(0));sv.setAttribute('height',(ph*s).toFixed(0))}
   if(rc&&rc.style.display!=='none'){var r1=CSFULL.getBoundingClientRect(),r2=rc.getBoundingClientRect();if(r1.right>r2.left-6&&r1.left<r2.right+6&&r1.top<r2.bottom+4){t0=clockH()+6;CSFULL.style.top=t0+'px';avail=Math.max(160,bot-t0-6);if(sv&&ph){s=clamp((avail-112)/ph,.45,1);sv.setAttribute('width',(360*s).toFixed(0));sv.setAttribute('height',(ph*s).toFixed(0))}}}}
  else if(CSFULL.style.display!=='none')CSFULL.style.display='none';
  /* the compact card: beside its badge (right, else left), inside the free area; hidden while the paper sheet is open */
  if(CSSEL&&anc&&!CSOPEN){CSCARD.style.display='block';var w=CSCARD.offsetWidth,hh=CSCARD.offsetHeight,R=SW-6,xl=anc[0]+22,side=1;
   if(xl+w>R){xl=anc[0]-22-w;side=-1}xl=clamp(xl,6,Math.max(6,R-w));var yt=clamp(anc[1]-hh/2,top,Math.max(top,bot-hh));
   CSCARD.style.transform='translate('+xl.toFixed(1)+'px,'+yt.toFixed(1)+'px)';
   var lx0=side>0?anc[0]+9:xl+w,lx1=side>0?xl:anc[0]-9,ly=clamp(anc[1],yt+8,yt+hh-8);
   if(lx1-lx0>2){CSLEAD.style.display='block';CSLEAD.style.width=(lx1-lx0).toFixed(1)+'px';CSLEAD.style.transform='translate('+lx0.toFixed(1)+'px,'+(ly-1).toFixed(1)+'px)'}else CSLEAD.style.display='none'}
  else{if(CSCARD.style.display!=='none')CSCARD.style.display='none';CSLEAD.style.display='none'}}catch(e){csWarn(e)}}
csInit();
/* === CLEAN SHEETS END === */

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
/* ==== s5: cleaning sheets from the records ==== */
/* The simulator's own badges, cards, paper sheets and slider marks (CLEAN SHEETS block above), fed from one read,
   /api/clean-sheets: every machine's hand cleans of the last S5DAYS days as recorded at the clock (cip_manual_cleans,
   cip_clean_steps, the linked check swabs in lims_samples, lims_submissions, lims_results) and the rule's verdict.
   The read is turned into the shape MAPINFO.cleanSheets had. A sheet shows once its clean has ended. Calculated,
   not recorded: "cut short" (ended before its planned minutes) and the VERIFIED stamp (the rule's exact clean test).
   The paper also shows what the record holds per step: the time done and who signed, or that it was not done. */
var S5IDS=['SL-1','SL-2','SL-3','SL-4','GR-5'],S5DAYS=14,s5Sig='',s5Raw=null;
CSD={machines:S5IDS.slice(),sheets:{}};S5IDS.forEach(function(id){CSD.sheets[id]=[]});
csCut=function(){return Infinity};/* one world of records: nothing is cut at a positive report */
function s5Read(at){if(TW.noSheets)return Promise.resolve({s5:null});
 return twReadOpt('clean-sheets',at,{days:S5DAYS}).then(function(d){if(d===null)TW.noSheets=true;return {s5:d}})}
function s5Sheet(c){var k=c.clean_type==='daily_full'?'full':String(c.clean_type);if(!CSKIND[k]){var kw=k.replace(/_/g,' ');CSKIND[k]=[csCap(kw),kw.toUpperCase()]}
 var sw=(c.check_swabs||[]).map(function(w){return {id:w.sample_id,site:w.site,taken:twMinute(w.t_taken),sent:twM(w.t_sent),rep:twM(w.t_result_recorded),result:w.result}});
 var bad=sw.filter(function(w){return w.rep!=null&&w.result!=='not_detected'}),all=sw.length>0&&sw.every(function(w){return w.rep!=null}),rep=null;
 if(bad.length)rep=Math.min.apply(null,bad.map(function(w){return w.rep}));else if(all)rep=Math.max.apply(null,sw.map(function(w){return w.rep}));
 var sent=sw.length>0&&sw.every(function(w){return w.sent!=null})?Math.max.apply(null,sw.map(function(w){return w.sent})):null;
 var p=c.pre_start_check,pv=p?String(p.value||''):'',pm=/^(.*):\s*(\w+)\s*$/.exec(pv);
 return {id:c.clean_id,kind:k,start:twMinute(c.t_start),end:twMinute(c.t_end),plannedMin:c.planned_minutes,actualMin:c.actual_minutes,cutShort:!!c.cut_short,
  steps:(c.steps||[]).map(function(s){return [s.step,!!s.done,s.signed_by||'',twM(s.t_done)]}),signedByRole:c.signed_by||'',
  preStart:p?{t:twMinute(p.t_check),result:pm?pm[2]:pv,what:pm?pm[1]:''}:null,swabs:sw,sent:sent,report:rep,
  allNeg:all&&!bad.length,verified:!!(c.verification&&c.verification.verified)}}
/* slider marks, as csInit draws them, for the deep cleans and lab reports known at the clock and inside the slider */
function s5Marks(){var tl=$('simtl');if(!tl)return;[].slice.call(tl.querySelectorAll('.csmk')).forEach(function(e){e.remove()});
 S5IDS.forEach(function(id){CSD.sheets[id].forEach(function(x){if(x.kind!=='deep')return;
  if(x.start>=0&&x.start<=TMAX){var m=document.createElement('div');m.className='csmk d';m.setAttribute('data-t',x.start);m.setAttribute('data-s5',x.id);m.title=csName(id)+': weekly deep clean, '+csDT(x.start);tl.appendChild(m)}
  if(x.report!=null&&x.report>=0&&x.report<=TMAX){var v=document.createElement('div');v.className='csmk v';v.setAttribute('data-t',x.report);v.setAttribute('data-s5',x.id);v.title=csName(id)+': deep clean '+(x.verified?'verified':'not verified')+' by the lab report, '+csDT(x.report);tl.appendChild(v)}})});
 layTl()}
/* one answer of the read (found by its own mark in the list of reads, whatever its place) */
function s5Apply(reads){var a=(reads||[]).find(function(x){return x&&x.s5!==undefined}),d=a&&a.s5;if(!CSBOX)return;
 CSBOX.style.display=d?'':'none';if(!d||!d.machines)return;
 var sig=JSON.stringify(d.machines);if(sig===s5Sig)return;s5Sig=sig;s5Raw=d;
 var pin=CSPIN&&CSSEL&&CSD.sheets[CSSEL]?(csList(CSSEL,T)[CSIDX]||{}).id:null,by={};
 d.machines.forEach(function(m){by[m.equipment]=m.cleans});
 S5IDS.forEach(function(id){CSD.sheets[id]=(by[id]||[]).filter(function(c){return c.t_end}).map(s5Sheet).sort(function(a,b){return a.end-b.end||a.start-b.start})});
 if(pin){var L=csList(CSSEL,T),i=-1;L.forEach(function(x,j){if(x.id===pin)i=j});if(i>=0){CSIDX=i;CSPIN=i<L.length-1}else{CSIDX=-1;CSPIN=false}}
 CSKEY=CSFKEY='';
 /* the slicer labels: the last deep clean the rule counts as verified (its check swabs reported negative) */
 CLEAN.length=0;[1,2,3,4].forEach(function(sl){CSD.sheets['SL-'+sl].forEach(function(x){if(x.kind==='deep'&&x.verified&&x.report!=null)CLEAN.push({slicer:sl,day:dayOf(x.start),id:x.id})})});
 s5Marks()}
/* the paper form: the simulator's, plus per step the time done and who signed (or not done, no signature),
   the pre-start check of any clean that has one recorded, and each swab's own state */
csPaper=function(id,x,t){var st=csState(x,t),o=[],y,ln=csLine(id);
 function T(a,b,c,s,ex){o.push('<text x="'+a+'" y="'+b+'" class="'+c+'"'+(ex||'')+'>'+esc(s)+'</text>')}
 function B(a,b,w,h){o.push('<rect x="'+a+'" y="'+b+'" width="'+w+'" height="'+h+'" class="bx"/>')}
 function K(a,b){o.push('<path d="M'+(a+2)+' '+(b+7)+' l4 5 l9 -14" class="tk"/>')}
 function H(a,b,c){o.push('<line x1="'+a+'" y1="'+b+'" x2="'+c+'" y2="'+b+'" class="ln"/>')}
 T(16,30,'prh',CSKIND[x.kind][1]);T(16,46,'prs','Hall '+hallOf(ln)+', cleaning record');H(16,54,344);
 T(16,82,'pr','Machine');B(70,64,112,26);T(78,83,'hw',csName(id).replace(/, line \d$/,''));T(196,82,'pr','Day');B(224,64,80,26);T(232,83,'hw','Day '+dayLab(dayOf(x.start)));
 T(16,114,'pr','Start');B(70,96,90,26);T(78,115,'hw',hm(x.start));T(196,114,'pr','End');B(224,96,90,26);T(232,115,'hw',hm(x.end));y=122;
 if(x.cutShort){y+=28;T(16,y,'pr','Planned');H(70,y+4,344);T(74,y,'hw',(x.plannedMin?x.plannedMin+' min, ':'')+'cut short'+(x.actualMin?' after '+x.actualMin+' min':''))}
 y+=30;T(16,y,'prb','Steps done (tick each)');T(176,y,'prs','time');T(232,y,'prs','signed (role)');
 (x.steps||[]).forEach(function(s){y+=24;o.push('<g class="s5st" data-step="'+esc(s[0])+'" data-done="'+(s[1]?1:0)+'" data-signed="'+esc(s[2]||'')+'" data-time="'+(s[3]!=null?hm(s[3]):'')+'">');
  B(16,y-12,14,14);if(s[1])K(16,y-12);T(40,y,'pr',csCap(s[0]));
  if(s[3]!=null)T(176,y,'hws',hm(s[3]));else if(!s[1])T(176,y,'prs','not done');
  if(s[2])T(232,y,'hws',s[2]);else T(232,y,'prs','no signature');o.push('</g>')});
 y+=34;T(16,y,'pr','Signed (role)');H(92,y+4,344);T(96,y,'hw',x.signedByRole||'');
 var p=x.preStart,ps=!!p&&p.t!=null&&t>=p.t;y+=14;
 if(x.kind==='deep'||ps){B(16,y,328,52);T(24,y+17,'prb','Pre-start check, next morning');
  if(ps){T(24,y+42,'hw',hm(p.t));B(88,y+30,14,14);if(p.result==='pass')K(88,y+30);T(108,y+42,'pr',p.result==='pass'?'Passed':csCap(p.result||''));if(p.what)T(164,y+42,'prs',p.what)}else T(24,y+42,'hws','not yet');
  y+=64}
 if(x.kind==='deep'){var sw=x.swabs||[],rep=x.report!=null&&t>=x.report,h=86;B(16,y,328,h);T(24,y+16,'prb','Verification: swabs, 3 hours into next run');
  sw.slice(0,3).forEach(function(w,i){var cx=24+i*104,wr=w.rep!=null&&t>=w.rep,ws=wr?(w.result==='not_detected'?'negative':w.result==='detected'?'positive':String(w.result||'')):t>=w.taken?(w.sent!=null&&t>=w.sent?'sent':'taken '+hm(w.taken)):'';
   o.push('<g class="s5sw" data-sample="'+esc(w.id)+'" data-state="'+esc(wr?'reported':t>=w.taken?(w.sent!=null&&t>=w.sent?'sent':'taken'):'')+'">');T(cx,y+36,'pr',csCap(w.site));T(cx,y+54,wr?'hws':'hwa',ws);o.push('</g>')});
  if(!sw.length)T(24,y+40,'hws','none recorded');
  T(24,y+76,'pr','Lab report received');T(136,y+76,rep?'hws':'hwa',rep?csDT(x.report)+(x.allNeg?', all negative':''):'awaited');y+=h}
 else{B(16,y,328,44);T(24,y+17,'prb','Verification: swabs');T(24,y+35,'hws','none taken');y+=44}
 y+=12;
 if(st==='ok')o.push('<g transform="rotate(-6 272 '+(y+16)+')"><rect x="196" y="'+y+'" width="152" height="32" rx="4" class="sok"/><text x="272" y="'+(y+23)+'" text-anchor="middle" class="sokt">VERIFIED</text></g>');
 else if(st==='no')o.push('<g transform="rotate(5 262 '+(y+16)+')"><rect x="164" y="'+y+'" width="184" height="32" rx="4" class="sno"/><text x="256" y="'+(y+22)+'" text-anchor="middle" class="snot">NOT VERIFIED</text></g>');
 else T(24,y+22,'hwa',st==='due'?'swabs due 3 hours into the next run':st==='taken'?'swabs taken, result awaited':'swabs sent, result awaited');
 y+=44;return {h:y,svg:o.join('')}};
/* the words that were the simulator's own: no "run" in the history, and where the sheet comes from */
var S5NONE='No cleaning sheet in the records of the last '+S5DAYS+' days.',S5FROM='from the cleaning and lab records; the stamp and "cut short" are calculated';
var s5CardHTML=csCardHTML,s5FullHTML=csFullHTML;
csCardHTML=function(id,t){return s5CardHTML(id,t).replace('No cleaning sheet yet in this run.',S5NONE).replace('<div class="cshint">','<div class="csgrey">'+S5FROM+'</div><div class="cshint">')};
csFullHTML=function(id,t){var f=s5FullHTML(id,t);f.h=f.h.replace('No cleaning sheet yet in this run.',S5NONE);if(f.ph)f.h+='<div class="csnote">Sheets of the last '+S5DAYS+' days, '+S5FROM+'.</div>';return f};
csInit();
window.__S5={raw:function(){return s5Raw},sheets:function(id){return csList(id,T)},labels:function(){return CLEAN.slice()}};/* test-only */
/* ==== s5 end ==== */
/* ==== s1: inside the dairy (vats, packs so far, ripening, pasteuriser record, line source, stopped line and hall, held stock, dairy card side) ====
   Fed by /api/dairy (production records at the clock), asked with the other reads. The simulator's own drawing code does the work: this block gives it
   the shapes it reads (SIM.makeLots, the lots' rate, stops, make-lots and offcut sources, CSP for the pasteuriser strip, moves to and from cold_held).
   Calculated, and marked so on the page: packs so far of a running line (recorded rate x minutes run less recorded stops), the totals that hold them,
   the cheese ripening (made, not yet sliced), the length of a vat's fill bar (time since the start over the usual length of a make). */
var S1={d:null,holds:[],fl:{},mark:{},rip:null,usual:null,sideT:0};
(function(){var css=document.createElement('style');css.textContent=
 '.s1calc::after{content:" (calculated)";font-weight:400;font-size:.86em;color:#53617A}'+
 '.cscard .s1grey{display:block;color:#53617A;font-size:11px;line-height:14px;margin-top:3px}';document.head.appendChild(css);
 /* the words this block writes itself: the simulator's and the adapter's text() still set their value, on no element */
 function mine(k){if(KEYS[k]&&!KEYS['s1'+k]){KEYS['s1'+k]=KEYS[k];KEYS[k]=[]}}
 for(var n=1;n<=5;n++){mine('lr'+n);mine('su'+n)}for(n=1;n<=NVAT;n++)mine('vt'+n);mine('rip');
 /* the milk flows to the vats light while milk is recorded going in, not for the whole make: taken out of the simulator's list, driven below */
 for(var i=FLEL.length-1;i>=0;i--){var g=FLEL[i].getAttribute('data-g');if(g==='milk'||/^v\d+$/.test(g)){(S1.fl[g]=S1.fl[g]||[]).push(FLEL[i]);FLEL.splice(i,1)}}})();
function s1Read(at){if(TW.noDairy)return Promise.resolve({s1dairy:null});
 return twReadOpt('dairy',at,{days:2}).then(function(d){if(d===null)TW.noDairy=true;return {s1dairy:d}})}
/* a stock row of /api/plant as a move: put away, held (cold > cold_held) or released (back) */
function s1Stock(moves,e,i,t){var k=e.event_type;
 if(k==='hold')moves.push([t,t,'held',i,'cold','cold_held',e.qty,e.subject_id]);
 else if(k==='release')moves.push([t,t,'released',i,'cold_held','cold',e.qty,e.subject_id]);
 else moves.push([t,t,'stored',i,'production','cold',e.qty,e.subject_id])}
function s1Num(id){return +String(id||'').replace(/\D/g,'')}
function s1Apply(r){var d=null;(r.reads||[]).forEach(function(x){if(x&&x.s1dairy!==undefined)d=x.s1dairy});S1.d=d;ST=null;
 /* production stops a person has confirmed (mes_production_holds, in /api/plant events): a line, or a hall */
 S1.holds=[];((twPlant&&twPlant.events)||[]).forEach(function(e){if(e.event_type!=='production_hold')return;
  var id=String(e.location_id||e.subject_id||''),m=/^LN-(\d)$/.exec(id),h=/^(?:HALL-)?([AB])$/.exec(id);if(m||h)S1.holds.push({t:twMinute(e.t_event),line:m?+m[1]:0,hall:h?h[1]:null,id:id})});
 if(!d){SIM.makeLots=[];S1.rip=null;S1.usual=null;return}
 var usual=d.make_usual&&d.make_usual.minutes;S1.usual=usual||null;
 SIM.makeLots=(d.make_orders||[]).map(function(m){var a=twMinute(m.t_start),b=m.t_end?twMinute(m.t_end):null;
  return {id:m.make_lot_id,vat:s1Num(m.vat_id),day:dayOf(a),start:a,end:b!=null?b:(usual?a+usual:Infinity),run:b!=null?b:Infinity,kg:m.kg||0,litres:m.litres,
   fa:m.t_milk_start?twMinute(m.t_milk_start):a,fb:m.t_milk_end?twMinute(m.t_milk_end):(m.t_milk_start?Infinity:a)}});
 (d.pack_runs||[]).forEach(function(p){var i=LIDX[p.lot_id];if(i==null)return;var l=LOTS[i];
  l.rate=p.rate_per_h||0;l.makeLots=(p.make_lots||[]).map(function(x){return x.make_lot_id});l.offcutSources=(p.offcut_sources||[]).map(function(x){return x.lot_id});l.s1feed=p.offcut_feeders||[];
  l.stops=(p.stops||[]).map(function(x){return [twMinute(x.t_start),x.t_end?twMinute(x.t_end):Infinity]});
  l.s1calc=!p.t_end&&l.rate>0;if(l.s1calc)l.progressUnknown=false});
 S1.rip=d.ripening&&d.ripening.kg!=null?d.ripening.kg/1000:null;
 /* the pasteuriser's records in the shape the simulator's strip reads (CSP); what is recorded only at the end stays null while heating */
 var rows=(d.pasteurisation||[]).map(function(p){return [twMinute(p.t_start),p.t_end?twMinute(p.t_end):Infinity,p.temp_min_c,p.temp_max_c,p.hold_s,p.flow_diversions,p.result,p.pasteuriser_id,p.make_lot_id,s1Num(p.vat_id),p.litres,p.checked_by_role,p.temp_limit_c,p.hold_limit_s]});
 var lastRow=rows[rows.length-1];
 CSP=rows.length?{fields:['start','end','tempMinC','tempMaxC','holdS','diversions','result','pasteuriser','makeLot','vat','litres','role','limitC','limitS'],rows:rows,
  limitC:lastRow[12],limitHoldS:lastRow[13],units:(d.pasteurisers||[]).length}:null;
 s1Badge();
 if(usual&&!S1.vatNote){S1.vatNote=true;for(var n=1;n<=NVAT;n++){var e=(KEYS['s1vt'+n]||[])[0];if(e&&e.parentNode&&e.parentNode.parentNode)e.parentNode.parentNode.insertAdjacentHTML('beforeend','<span class="x sim-lod3">bar: time since the start over the usual '+usual+' min of a make (calculated)</span>')}}}
/* the chart badge at the pasteuriser, made as the simulator's csInit makes it; the cleaning sheets' badges are another lane's (CSD) */
function s1Badge(){if(!CSP)return;
 if(!CSBOX){if(!CSD)CSD={sheets:{},machines:[]};csInit()}
 if(CSBOX&&!CSB.PAST){var b=document.createElement('div');b.className='csbadge csui';b.setAttribute('data-cs','PAST');b.title='Pasteuriser record: click';b.innerHTML=csBadgeSVG(true);
  CSBOX.insertBefore(b,CSBOX.firstChild);CSB.PAST=b;b.addEventListener('click',function(e){e.stopPropagation();csToggle('PAST')});
  if(new URLSearchParams(location.search).get('sheet')==='PAST'&&!CSSEL)CSSEL='PAST'}
 CSKEY=''}
/* the simulator's strip (csPastHTML), with the records' gaps: while heating, the litres, the temperatures and the operator are not recorded yet */
csPastHTML=function(t){var F=CSP.fields,R=CSP.rows,ix={},r=null;F.forEach(function(f,i){ix[f]=i});
 R.forEach(function(x){if(x[ix.start]<=t&&(!r||x[ix.start]>r[ix.start]))r=x});
 var h='<button class="csx" type="button" title="Close" aria-label="Close">&times;</button>';if(!r)return h+'<h5>Pasteuriser</h5><span class="csl">No make-lot heated yet in this run.</span>';
 var run=t<r[ix.end]||r[ix.tempMinC]==null,tn=r[ix.tempMinC],tx=r[ix.tempMaxC],hs=r[ix.holdS],dv=r[ix.diversions],ok=r[ix.result]==='passed',lc=r[ix.limitC],ls=r[ix.limitS];
 function Y(c){return (52-(clamp(c,60,80)-60)*2.2).toFixed(1)}
 var pts=run?[[0,52],[30,52]]:[[0,52],[30,52],[52,Y(tn+.2)],[80,Y(tx)],[110,Y(tn)],[140,Y((tn+tx)/2)],[170,Y(tx-.1)],[200,Y(tn+.1)],[222,Y((tn+tx)/2)],[244,52],[266,52]];
 var s='<svg class="csstrip" width="266" height="58" viewBox="0 0 266 58" aria-hidden="true"><rect width="266" height="58" fill="#fdfbf3" stroke="#c9bfa0"/>';
 for(var g=10;g<266;g+=22)s+='<path d="M'+g+' 0V58" stroke="#ece3c8" stroke-width="1"/>';[12,23,34,45].forEach(function(gy){s+='<path d="M0 '+gy+'H266" stroke="#ece3c8" stroke-width="1"/>'});
 s+='<path d="M0 '+Y(lc)+'H266" stroke="#b3261e" stroke-width="1" stroke-dasharray="4 3"/><text x="262" y="'+(+Y(lc)-3)+'" text-anchor="end" font-family="Arial,sans-serif" font-size="8.5" fill="#b3261e">'+lc+' °C limit</text>';
 s+='<polyline points="'+pts.map(function(p){return p[0]+','+p[1]}).join(' ')+'" fill="none" stroke="#1f3fa8" stroke-width="1.6" stroke-linejoin="round"/></svg>';
 h+='<h5>Pasteuriser '+esc(String(r[ix.pasteuriser]).replace(/^PAST-/,''))+' of '+(CSP.units||1)+' · make-lot '+esc(r[ix.makeLot])+'</h5>'+s;
 h+='<span class="csl">'+esc(twTime(twISO(r[ix.start]))+(run?', heating now':' to '+hm(r[ix.end])))+' · vat '+r[ix.vat]+(r[ix.litres]!=null?' · '+fmt(r[ix.litres])+' L':'')+'</span>';
 if(run)h+='<span class="csl">Heating to at least '+lc+' °C for '+ls+' s</span>';
 else h+='<span class="csl">Heated <b>'+tn.toFixed(1)+(tx!==tn?' to '+tx.toFixed(1):'')+' °C</b> for <b>'+(+hs)+' s</b>, limit '+lc+' °C for '+ls+' s</span><span class="csl">'+(dv?'<span class="no">'+dv+' diversion'+(dv===1?'':'s')+'</span>':'No diversion')+', '+(ok?'<span class="ok">passed</span>':'<span class="no">'+esc(r[ix.result])+'</span>')+'</span>';
 return h+'<div class="csgrey">'+(run?'the litres, the temperatures and the result are recorded when the heating ends':'recorded by the '+esc(r[ix.role]||'process operator')+'; the trace is drawn from the lowest and highest temperature only')+'</div>'};
/* packs so far of a running lot: calculated from the recorded rate and the minutes run less the recorded stops (as /api/dairy packs_so_far) */
var s1PacksBase=packsSoFar;
packsSoFar=function(l,t,fl){if(l&&l.s1calc&&t<l.end){if(t<=l.start)return 0;var run=t-l.start;
  for(var i=0;i<l.stops.length;i++){var a=Math.max(l.stops[i][0],l.start),b=Math.min(l.stops[i][1],t);if(b>a)run-=b-a}
  var v=l.rate*Math.max(0,run)/60;return fl?v:Math.floor(v)}
 return s1PacksBase(l,t,fl)};
/* which make-lot each vat is running: from its recorded start until its end is recorded */
var s1MakeBase=makeLotsAt;
makeLotsAt=function(t){var o=s1MakeBase(t),M=SIM.makeLots;o.vat={};for(var i=0;i<M.length;i++)if(t>=M[i].start&&t<M[i].run)o.vat[M[i].vat]=i;return o};
/* a line or hall a person has stopped: the simulator's halted state (red band, red chip, note) and red hall outline */
function s1Held(line,t){for(var i=0;i<S1.holds.length;i++){var h=S1.holds[i];if(t>=h.t&&(h.line===line||h.hall===hallOf(line)))return h}return null}
function s1HallHeld(hall,t){var ln=hall==='A'?[1,2]:[3,4,5];
 return S1.holds.some(function(h){return t>=h.t&&h.hall===hall})||ln.every(function(n){return S1.holds.some(function(h){return t>=h.t&&h.line===n})})}
var s1LineBase=lineState;
lineState=function(line,t){var o=s1LineBase(line,t);if(S1.holds.length&&s1Held(line,t))o.state='halted';return o};
var s1AlarmMapBase=alarmMap;
alarmMap=function(t,s){s1AlarmMapBase(t,s);if(!S1.holds.length)return;
 ['A','B'].forEach(function(h){if(!s1HallHeld(h,t))return;var r=$('simh'+h);r.setAttribute('stroke',RED);r.setAttribute('stroke-width',24);r.setAttribute('fill','#FDF0F1')})};
/* the milk flows: lit from the recorded start of the milk going into a vat (pasteurisation) to its recorded end */
function s1Flow(g,on){var a=S1.fl[g];if(!a)return;for(var i=0;i<a.length;i++)if(a[i].__on!==on){a[i].__on=on;a[i].classList.toggle('on',on)}}
var s1MotionBase=motion;
motion=function(t,s){s1MotionBase(t,s);var any=false;
 for(var n=1;n<=NVAT;n++){var mi=s.mk.vat[n],m=mi!=null?SIM.makeLots[mi]:null,on=!!m&&t>=m.fa&&t<m.fb;if(on)any=true;s1Flow('v'+n,on)}
 s1Flow('milk',any)};
var s1FlowStepBase=flowStep;
flowStep=function(){s1FlowStepBase();var d=(-phase).toFixed(1);for(var g in S1.fl){var a=S1.fl[g];for(var i=0;i<a.length;i++)if(a[i].__on)a[i].style.strokeDashoffset=d}};
/* the words: line rate, line source, vat state, ripening; the mark "calculated" on the worked-out numbers */
function s1Mark(k,on){var a=KEYS[k]||[],sig=on+'|'+a.length;if(S1.mark[k]===sig)return;S1.mark[k]=sig;a.forEach(function(e){e.classList.toggle('s1calc',on)})}
var s1TextBase=text;
text=function(t,s){s1TextBase(t,s);var ok=!!S1.d,ti=Math.floor(t),dd=dayOf(ti),n,c={A:false,B:false};
 for(n=1;n<=5;n++){var l=s.L[n-1],lot=l.li>=0?LOTS[l.li]:null,calc=!!(lot&&l.lot&&lot.s1calc&&ti<lot.end);
  s1Mark('lp'+n,calc);if(calc)$('simlbi'+n).parentNode.style.display='none';/* the share of the lot packed: no planned quantity is recorded */
  setK('s1lr'+n,!ok?'not read':fmt(l.state==='running'&&lot?lot.rate:0));
  var su='';if(ok&&lot&&l.lot){var feed=(lot.s1feed||[]).map(s1Num);
   su=lot.line===5||!lot.slicer?'grater · offcuts of '+(lot.offcutSources.length?joinList(lot.offcutSources):feed.length?'lines '+joinList(feed)+'; the lots are on the offcut sheet, not recorded yet':'lots not recorded yet')
    :'slicer '+lot.slicer+' · '+(lot.makeLots.length?'cheese from make-lots '+joinList(lot.makeLots):'no make-lot scanned yet')}
  setK('s1su'+n,su);
  if(l.state==='halted'&&!(t>=ALARM))setK('nt'+n,'stopped by a person’s decision')}
 for(n=1;n<=NVAT;n++){var mi=s.mk.vat[n],m=mi!=null?SIM.makeLots[mi]:null;
  setK('s1vt'+n,!ok?'not read':m?m.id+' · since '+twHM(m.start)+(m.litres!=null?' · '+fmt(m.litres)+' L':''):'idle')}
 setK('s1rip',S1.rip==null?'not read':fmt(S1.rip));s1Mark('s1rip',S1.rip!=null);
 LOTS.forEach(function(x){if(x&&x.day===dd&&x.s1calc&&ti>x.start&&ti<x.end)c[x.hall||hallOf(x.line)]=true});
 s1Mark('hpA',c.A);s1Mark('hpB',c.B);s1Mark('packed',c.A||c.B)};
/* the dairy card's side (upper right, or upper left when the right has no room): the simulator's own check, at most four times a second */
var s1SideBase=miDairySide;
miDairySide=function(){var n=performance.now();if(n-S1.sideT<250)return;S1.sideT=n;s1SideBase()};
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
/* ==== s6: after a lab result is taken in: per-customer figures, scope shares, evidence list, the calculated notice ==== */
/* Everything here is calculated by rule from the reads scope, alarms, cases and notice (records visible at the clock).
   Nothing is sent, no agent drafts anything, and nothing of the simulator's prepared notice or prepared times is used. */
var S6={n:null,ver:0,gk:'',ak:'',nk:'',nh:'',dom:false,at:''};
var S6CH={retailer:'Retailer',wholesaler:'Wholesaler',manufacturer:'Food manufacturer',export:'Importer'};
var S6COL={withUs:NCOL.withUs,road:'#6B4FBB',retailer:NCOL.retailer,wholesaler:NCOL.wholesaler,manufacturer:NCOL.manufacturer,export:NCOL.export,diff:'#D13438'};
function s6Read(at,lots){return twReadOpt('notice',at,{lots:lots.join(',')})}
function s6Place(c){return c.place_id&&(c.place_id==='importer'||GPL[c.place_id])?c.place_id:twPlaceOf(c.customer_gln,c.channel)}
function s6N(n,one,many){return fmt(n)+' '+(n===1?one:many)}
function s6Apply(r){S6.n=r.scope&&r.s6?r.s6:null;S6.at=r.at;S6.ver++;GAKEY='';
 document.body.classList.toggle('s6on',!!S6.n);
 /* the shape the map's own notice code reads (geoNoticeCust): the customers a card can be picked for */
 if(SC)SC.notice=S6.n?{steps:[],versions:[{customers:S6.n.customers.map(function(c){return {id:s6Place(c),channel:c.channel}})}]}:null}
function s6Dom(){if(S6.dom)return;S6.dom=true;
 $('simahd').insertAdjacentHTML('afterend','<p class="sub" id="s6door"></p>');
 $('simacnt').insertAdjacentHTML('afterend','<div id="s6cnt"></div>');
 $('simacall').insertAdjacentHTML('afterend','<div id="s6call"></div>');
 $('simasecBlank').insertAdjacentHTML('afterend','<section id="s6blank"><h4>Without narrowing</h4><div id="s6blankp"></div></section>');
 var css=document.createElement('style');css.textContent=
 'body.s6on #simacall{display:none}body.s6on #simnotb{display:inline-block!important}'+
 '#s6door{margin:0 0 4px}#s6door:empty,#s6cnt:empty{display:none}#s6cnt{font-size:12px;line-height:17px;margin:6px 0}'+
 '#s6blank{display:none}body.s6on #s6blank{display:block}#s6blankp{font-size:12px;line-height:17px}'+
 '#simdrawer .s6sub{color:var(--muted);font-size:11px;line-height:15px}#simdrawer .s6bal{margin-top:6px;font-size:12px;line-height:17px}'+
 '#simdrawer .s6draft{border:2px solid #111;border-radius:8px;padding:8px 10px;margin:8px 0;background:#fff;font-size:12px;line-height:17px}#simdrawer .s6draft h3{margin:6px 0 2px;font-size:14px}'+
 '#simdrawer .s6ev{margin:4px 0 8px}#simdrawer .s6ev li{overflow-wrap:anywhere}';
 document.head.appendChild(css)}
/* O-079: which door the alarm came through, from the alarm's own lab evidence */
function s6Door(a){var d=(a.evidence||{}).detail||{},prog=({routine:'our routine check',check_after_clean:'our check after a clean',follow_up:'our follow-up check'})[d.programme]||d.programme||'a lab result';
 return 'Comes from: '+esc(prog)+' · '+(a.kind==='product_result'?'finished pack of lot '+esc(a.lot_id):'swab of '+esc(a.equipment)+(d.site?' ('+esc(d.site)+')':''))+
  ' · sample '+esc(a.sample_id)+' · lab report '+esc(a.report_id)+' recorded '+esc(twTime(a.t_recorded))}
/* O-090, O-115: the scope's share of the lots drawn (25 Oct to 3 Nov) and of their packs; an open packing run has no recorded quantity */
function s6Shares(){var sc=TW.scope,o={wl:0,wp:0,nl:0,np:0,open:0,nopen:0,from:Infinity,to:-Infinity};
 LOTS.forEach(function(l){if(!l.window)return;o.wl++;o.from=Math.min(o.from,l.start);o.to=Math.max(o.to,l.start);if(l.progressUnknown)o.open++;else o.wp+=l.packs;var g=sc.groups[l.id];
  if(g&&g.g!=='clear'){o.nl++;if(l.progressUnknown)o.nopen++;else o.np+=l.packs}});
 o.all=sc.affected.length+sc.uncertain.length+sc.suspect.length;o.older=o.all-o.nl;
 o.from=o.wl?twISO(o.from):'';o.to=o.wl?twISO(o.to):'';o.days=o.wl?twTime(o.from).replace(/ \d\d:\d\d$/,'')+' to '+twTime(o.to).replace(/ \d\d:\d\d$/,''):'';return o}
function s6AlarmTab(){var sc=TW.scope,n=S6.n,key=S6.ver+'|'+!!sc+'|'+!!n;if(key===S6.ak)return;S6.ak=key;s6Dom();
 if(!sc||!n){$('s6door').innerHTML='';$('s6cnt').innerHTML='';$('s6call').innerHTML='';$('s6blankp').innerHTML='';return}
 $('s6door').innerHTML=s6Door(sc.trigger||{});
 var o=s6Shares(),t=n.totals,rule='<span class="tw-mark rule">= Calculated by rule</span> ';S6.shares=o;
 $('s6cnt').innerHTML=rule+'<span id="s6share">'+pct(o.nl/o.wl)+' of the lots, '+(o.wp?pct(o.np/o.wp):'0 %')+' of the packs; '+pct(1-o.nl/o.wl)+' of the lots are cleared.</span>'+
  '<div class="s6sub" id="s6sharen" data-from="'+o.from+'" data-to="'+o.to+'">'+o.nl+' of the '+o.wl+' lots drawn (packed '+o.days+'); '+fmt(o.np)+' of '+fmt(o.wp)+' packs of finished runs.'+
  (o.open?' '+s6N(o.open,'lot is','lots are')+' still being packed ('+o.nopen+' of the scope): no quantity is recorded for an open run, so they are not in the pack figures.':'')+
  (o.older>0?' '+s6N(o.older,'lot','lots')+' of the scope '+(o.older===1?'is':'are')+' not among the lots drawn.':'')+'</div>';
 $('s6blankp').innerHTML='<p id="s6blanket">Recalling every lot drawn ('+o.days+') means <b>'+fmt(o.wp)+'</b> packs in '+o.wl+' lots.</p>'+
  '<p class="s6sub">The calculated scope keeps '+o.nl+' of them ('+fmt(o.np)+' packs). Finished runs only'+(o.open?'; '+s6N(o.open,'open run has','open runs have')+' no recorded quantity yet':'')+'.</p>';
 /* O-099, O-100, O-102: each customer with its own figures, then our cold store, then our trucks */
 var held=0;(TW.cases||[]).forEach(function(c){(c.holds||[]).forEach(function(h){held+=h.packs||0})});
 var h=n.customers.map(function(c){
  return '<div class="simcall" data-s6c="'+esc(c.customer_gln)+'"><div><b>'+esc(c.name||c.customer_gln)+'</b> <span class="loc">('+esc(S6CH[c.channel]||c.channel||'')+(c.town?', '+esc(c.town):'')+' · '+s6N(c.lots.length,'lot','lots')+')</span></div>'+
   '<div class="simdr2"><span>'+s6N(c.deliveries,'delivery','deliveries')+'</span><span class="num">'+fmt(c.packs)+' packs · '+s6N(c.pallets,'pallet','pallets')+'</span></div>'+
   (c.on_road.trucks?'<div class="simdr2"><span>of these still on the road ('+s6N(c.on_road.trucks,'truck','trucks')+')</span><span class="num">'+fmt(c.on_road.packs)+' packs · '+s6N(c.on_road.pallets,'pallet','pallets')+'</span></div>':'')+'</div>'}).join('');
 h+='<div class="simcall" id="s6cold"><div><b>still in our cold store</b>'+(held?' <span class="loc">('+fmt(held)+' packs on hold, awaiting confirmation by a person)</span>':'')+'</div><div class="simdr2"><span></span><span class="num">'+fmt(t.packs_in_cold_store)+' packs · '+s6N(t.pallets_in_cold_store,'pallet','pallets')+'</span></div></div>'+
  '<div class="simcall" id="s6road"><div><b>on our trucks (call them back)</b> <span class="loc">('+s6N(t.trucks_on_road,'truck','trucks')+' with no recorded arrival; counted in the customers’ figures above)</span></div><div class="simdr2"><span></span><span class="num">'+fmt(t.packs_on_trucks)+' packs · '+s6N(t.pallets_on_trucks,'pallet','pallets')+'</span></div></div>'+
  '<p class="s6bal" id="s6bal">'+rule+'<b>'+fmt(t.packs_made)+'</b> packs left the line in '+(t.lots-t.lots_packing)+' finished lots = <b>'+fmt(t.packs_at_customers)+'</b> at customers’ doors + <b>'+fmt(t.packs_on_trucks)+'</b> on our trucks + <b>'+fmt(t.packs_in_cold_store)+'</b> in our cold store'+
  (t.difference?'. <b style="color:#A4262C">Difference: '+fmt(t.difference)+' packs are not accounted for by these records.</b>':'. The records add up.')+
  (t.lots_packing?' '+s6N(t.lots_packing,'lot of the scope is','lots of the scope are')+' still being packed: no quantity recorded yet.':'')+'</p>';
 $('s6call').innerHTML=h}
/* A-20, A-25: every customer that received lots of the scope carries its own red line and its own column */
var s6GeoValues0=geoValues,s6GeoAlarm0=geoAlarm;
geoValues=function(t,today){if(today||!S6.n)return s6GeoValues0(t,today);var v={dc:0,wh:0,cg:0,importer:0,x_uk:0,x_de:0,x_se:0,x_gulf:0};
 if(geoAlarmOn(t))S6.n.customers.forEach(function(c){var id=s6Place(c);if(id)v[id]=(v[id]||0)+c.packs});return v};
function s6CardLine(c){var road=c.on_road.trucks>0;
 return '<i class="sq s"></i> affected or uncertain lots '+(road?'despatched':'delivered')+':<br><b>'+fmt(c.packs)+'</b> packs · '+s6N(c.deliveries,'delivery','deliveries')+' · '+s6N(c.pallets,'pallet','pallets')+
  (road?'<br>of these still on the road: <b>'+fmt(c.on_road.packs)+'</b> packs on '+s6N(c.on_road.trucks,'truck','trucks'):'')}
geoAlarm=function(t){var k0=GAKEY;s6GeoAlarm0(t);if(!GEO_ON||!GAL.src||!GP)return;
 var on=geoAlarmOn(t)&&!!S6.n&&!(GAV&&GAV.today),key=S6.ver+'|'+on;if(GAKEY===k0&&key===S6.gk)return;S6.gk=key;
 var by={},ids=DESTS.slice();if(on)S6.n.customers.forEach(function(c){var id=s6Place(c);if(id)by[id]=c});
 GP.places.forEach(function(p){if(p.type==='customer'&&GLBL[p.id]&&ids.indexOf(p.id)<0)ids.push(p.id)});
 if(on)GACOL=[];
 ids.forEach(function(id){var c=by[id],own=DESTS.indexOf(id)>=0;
  if(!GAL[id]){if(!GLBL[id])return;gAdd(GLBL[id],'<span class="geoal"></span>','.geok');GAL[id]=GLBL[id].querySelector('.geoal')}
  if(!on){if(!own)gSet(GAL[id],'');return}
  gSet(GAL[id],c&&c.packs>0?s6CardLine(c):'');
  if(c&&c.packs>0&&id!=='importer'&&GPL[id])GACOL.push({id:id,p:[GPL[id].lon,GPL[id].lat],v:c.packs})});
 dirty=true};
/* O-094: the evidence behind a lot's verdict, as "<system>: <text>", from the scope read (record ids, windows, verification) and the notice read */
function s6Evidence(id){var sc=TW.scope,g=sc&&sc.groups[id];if(!g)return '';var L=[],tg=sc.trigger||{},ev=tg.evidence||{},d=ev.detail||{},l=LOTS[LIDX[id]];
 L.push([ev.source||'Lab system','sample '+tg.sample_id+' ('+(tg.kind==='product_result'?'finished pack of lot '+tg.lot_id:(d.site||'swab')+' of '+tg.equipment)+'), taken '+twTime(ev.t_event)+(TW.ly&&TW.ly.on?', result recorded '+twTime(tg.t_recorded)+': '+TW.ly.foundWords(tg).result:', positive result recorded '+twTime(tg.t_recorded))+' (report '+tg.report_id+')']);
 (g.evidence||[]).forEach(function(e){var w=(sc.windows||[]).filter(function(x){return x.clean&&x.clean.clean_id===e})[0];
  if(w){var c=w.clean;L.push([c.source||'Cleaning records','clean '+e+' of '+w.machine+' ended '+twTime(c.t_end)+': '+w.from_basis+'. Window '+twTime(w.from)+' to '+twTime(w.to)+(w.running?' (still running, nobody has stopped it)':'')]);
   (c.verification_evidence||[]).forEach(function(v){L.push(['Cleaning check',v])});
   (c.linked_swab_results||[]).forEach(function(r){var x=r.detail||{};L.push([r.source||'Lab system','check swab '+(x.sample||r.report_id)+(x.site?' ('+x.site+')':'')+': '+(r.result||r.value)+', recorded '+twTime(r.t_recorded)])})}
  else if(e!==tg.report_id&&e!==tg.sample_id)L.push([/^(SL|GR)-\d+$/.test(e)?'MES (production)':'Record',/^(SL|GR)-\d+$/.test(e)?'ran on '+e:e])});
 if(l&&l.line===5){(sc.grater_windows||[]).forEach(function(w){L.push(['Offcut sheets','grater '+w.machine+' from '+twTime(w.from)+', first lot '+w.first_lot+' fed from '+(w.offcut_sources||[]).join(', ')+': '+w.basis])});
  if(g.g==='uncertain')(sc.uncertainty_windows||[]).forEach(function(w){L.push(['Offcut sheets','no sheet for this lot; '+w.machine+' from '+twTime(w.from)+': '+w.basis])})}
 if(l)L.push(['MES (production)','packed on line '+l.line+' from '+twTime(twISO(l.start))+(l.end<Infinity?' to '+twTime(twISO(l.end))+', '+fmt(l.packs)+' packs':', still running: no quantity recorded yet')]);
 var q=S6.n&&S6.n.lots.filter(function(x){return x.lot_id===id})[0];
 if(q)L.push(['ERP and WMS',fmt(q.packs_despatched)+' packs on despatch lines, '+fmt(q.packs_in_cold_store)+' packs ('+s6N(q.pallets_in_cold_store,'pallet','pallets')+') in our cold store'+(q.best_before?'; best before '+nIso(q.best_before):'')]);
 return '<div class="simasel s6ev" data-s6ev="'+esc(id)+'"><b>Evidence behind this verdict</b><ul>'+L.map(function(e){return '<li><b>'+esc(e[0])+'</b>: '+esc(e[1])+'</li>'}).join('')+'</ul></div>'}
var s6Selected0=twSelectedHTML;
twSelectedHTML=function(id){var h=s6Selected0(id),e=s6Evidence(id),i=e?h.indexOf('</p>'):-1;return i<0?h:h.slice(0,i+4)+e+h.slice(i+4)};
/* the notice tab: the calculated content of a notice, as a draft nobody has sent. Before a scope exists: the fixed text only. */
var S6NONE='<h3>No notice is sent by this screen</h3><p>A calculated scope is not a signed recall decision. Only own stock may be held automatically. No customer or authority is contacted.</p>';
function s6Pallets(l){if(!l.pallets)return '';var a=+String(l.pallet_first).replace(/\D/g,''),b=+String(l.pallet_last).replace(/\D/g,'');
 return '<span class="pal" title="'+esc(l.pallet_ids.join(', '))+'">'+esc(l.pallet_first)+(l.pallets>1?(b-a+1===l.pallets?' to ':' … ')+esc(l.pallet_last):'')+'</span>'+(l.pallets>1&&b-a+1!==l.pallets?' ('+l.pallets+' pallets)':'')}
noticeRender=function(){var el=$('simpN'),n=S6.n,sc=TW.scope,key=S6.ver+'|'+NCUST+'|'+(window.TWD?TWD.noticeKey():'');if(key===S6.nk)return;S6.nk=key;if(GEO_ON)geoNotice();
 var h;if(!n||!sc)h=S6NONE;else{var t=n.totals,ch=t.packs_at_customers_by_channel||{};
  h='<div class="simatitle">Who would be told what</div><p class="sub">Built only from the dairy’s own records. What each customer does next is its own job.</p>'+
  '<div class="s6draft" id="s6draft"><span class="tw-mark rule">= Calculated by rule</span> <b>Draft, not sent.</b> The rule’s content below (each customer’s list, the public notice, what our records prove) is calculated from the records as of '+esc(twTime(S6.at))+' for the '+t.lots+' lots of the calculated scope. No agent wrote it and no person has decided it.'+S6NONE+'</div>';
  h+='<section><h4>Each customer gets its own list</h4><p class="sub">Click a customer for its trucks, pallet numbers and lots.</p>'+n.customers.map(function(c){var id=s6Place(c),open=NCUST===id;
   var s='<div class="simncard'+(open?' open':'')+'" style="--cc:'+(NCOL[c.channel]||'#53617A')+'"><div class="simnch" data-nc="'+esc(id)+'" data-gln="'+esc(c.customer_gln)+'"><b>'+esc(c.name||c.customer_gln)+'</b> <span class="loc" title="The number that identifies this customer’s delivery address on our despatch records">(delivery address no. '+esc(c.customer_gln)+')</span>'+
   '<div class="simnnum">'+s6N(c.lots.length,'lot','lots')+' · '+s6N(c.pallets,'pallet','pallets')+' · '+fmt(c.cases)+' cases · '+fmt(c.packs)+' packs</div>'+
   '<div class="sub">'+s6N(c.deliveries,'delivery','deliveries')+', arriving '+esc(twTime(c.t_first_arrive))+' to '+esc(twTime(c.t_last_arrive))+(c.on_road.trucks?' (planned, for the trucks on the road)':'')+'</div>'+
   (c.on_road.trucks?'<div class="simnroad">'+s6N(c.on_road.trucks,'truck','trucks')+' still on the road, '+fmt(c.on_road.packs)+' packs: to call back</div>':'')+'</div>';
   if(open)s+='<div class="simntr">'+c.trucks.map(function(tr){
    return '<div class="simntrk"><div class="simntrh">Sent '+esc(twTime(tr.t_depart))+' · <b>'+esc(tr.truck_id)+'</b> · '+(tr.arrived?'arrived '+esc(twTime(tr.t_arrive)):'on the road, planned arrival '+esc(twTime(tr.t_planned_arrive)))+'</div>'+
     tr.lines.map(function(l){return '<div class="simnl"><span>'+s6Pallets(l)+'<br><b>'+esc(l.lot_id)+'</b></span><span class="r">'+fmt(l.cases)+' cases<br>'+fmt(l.packs)+' packs</span></div>'}).join('')+'</div>'}).join('')+'</div>';
   return s+'</div>'}).join('')+'</section>';
  h+='<section><h4>The public notice</h4><p class="sub">The facts a notice for consumers would carry. The dairy’s records end at the customer’s door.</p>'+n.products.map(function(p){
   return '<div class="simnprod" data-s6p="'+esc(p.material_no)+'"><b>'+esc(p.product)+'</b><div class="sub">pack '+esc(p.pack_g)+' g · barcode '+esc(p.barcode)+'</div><div class="sub">'+s6N(p.lots.length,'lot code','lot codes')+', each with its best-before date:</div><div class="simnlots">'+
    p.lots.map(function(l){return '<span>'+esc(l.lot_id)+' <i>'+esc(nIso(l.best_before))+'</i></span>'}).join('')+'</div></div>'}).join('')+
   '<p class="sub">The barcode names the product only and is the same on every lot. The lot code and best-before date printed on the pack single out the packs of the listed lots.</p></section>';
  var parts=[['withUs','still with us',t.packs_in_cold_store],['road','on our trucks',t.packs_on_trucks]].concat(['retailer','wholesaler','manufacturer','export'].map(function(k){return [k,S6CH[k],ch[k]||0]}));
  if(t.difference)parts.push(['diff','not accounted for',Math.abs(t.difference)]);var sum=0;parts.forEach(function(p){sum+=p[2]});
  h+='<section><h4>What our own records prove</h4><p class="sub" id="s6made">'+fmt(t.packs_made)+' packs made of the listed lots</p><div class="simbar simnbar">'+parts.map(function(p){return p[2]?'<i style="width:'+(p[2]/sum*100).toFixed(3)+'%;background:'+S6COL[p[0]]+'" title="'+p[1]+': '+fmt(p[2])+' packs"></i>':''}).join('')+'</div>'+
   '<div class="simnnums">'+parts.map(function(p){return '<span data-s6part="'+p[0]+'"><i style="background:'+S6COL[p[0]]+'"></i>'+p[1]+' <b>'+fmt(p[2])+'</b></span>'}).join('')+'</div>'+
   (t.difference?'<p id="s6proof"><b style="color:#A4262C">'+fmt(t.difference)+' packs of the listed lots are not accounted for by these records.</b></p>':'<p id="s6proof">Every pack of the listed lots is either in our cold store, on one of our trucks or on a despatch record to a named customer.</p>')+
   (t.lots_packing?'<p class="sub">'+s6N(t.lots_packing,'listed lot is','listed lots are')+' still being packed: no quantity is recorded yet, so '+(t.lots_packing===1?'it is':'they are')+' not in these figures.</p>':'')+
   '<p class="sub">Records read: packing runs (MES), put-away and loading (WMS), despatch lines (ERP), arrivals (TMS), product master (ERP).</p></section>'+
   (window.TWD?TWD.noticeHTML(n):'')}/* twin-decisions.js: the agents' drafts, under their own mark */
 if(h!==S6.nh){S6.nh=h;el.innerHTML=h}};
var s6Text0=text;
text=function(t,s){s6Text0(t,s);if(TW.ready)s6AlarmTab()};
/* ==== s3: caption line, words panel, assumptions tables, address parameters, customers' normal day, deliveries rows, slider marks ==== */
/* Screen lane S3 (16 Nov 2026). Everything here wraps the adapter's functions from this block; no shared spot is edited.
   Reads asked with the others (never per frame): assumptions (once), the events of the last two hours (the short cleans
   under way), and the followed lot's cold store while playing. */
var S3={asm:null,noAsm:false,cleans:[],alarm:null,events:[],stops:[],mvDay:null,loaded:false,open:null};TW.s3=S3;
(function(){var css=document.createElement('style');css.textContent=
 '#simctl button#simwordb{display:inline-block!important}'+
 '#simtl .mk.s3hold{color:#A3520A}#simtl .mk.s3dec{color:#111}'+
 '.s3calc{display:block;font-size:11px;line-height:14px;font-weight:400;color:#53617A}'+
 '#simasm .s3note{font-size:13px;color:#53617A;margin:0 0 8px}#simasm ul.s3list{margin:4px 0 0 18px;padding:0;font-size:13.5px}#simasm td a{white-space:nowrap}';
 document.head.appendChild(css)})();
function s3Reads(target){var at=twISO(target),sel=TW.selected;
 return Promise.all([S3.asm||S3.noAsm?Promise.resolve(S3.asm):twReadOpt('assumptions',at),
  twReadOpt('events',at,{from:twISO(target-120),to:at}),
  sel?twReadOpt('cold-store',at,{lot:sel}):Promise.resolve(null)]).then(function(a){return {asm:a[0],events:a[1],cold:a[2],sel:sel}})}
var s3ReadAll0=twReadAll;
twReadAll=function(target){var mine=s3Reads(target);mine.catch(function(){});
 return s3ReadAll0(target).then(function(r){return mine.then(function(x){r.s3=x;return r},function(){r.s3=null;return r})})};
var s3ApplyRead0=twApplyRead;
twApplyRead=function(r,exact){var x=r.s3||{},fresh=false;
 if(x.asm&&x.asm.rows){fresh=!S3.asm;S3.asm=x.asm}else if(r.s3&&x.asm===null)S3.noAsm=true;
 S3.alarm=r.alarm||null;
 s3ApplyRead0(r,exact);
 /* the short cleans (cleaning records) started in the last two hours: under way from clean_start to clean_end */
 var st={};(x.events||[]).forEach(function(e){if(e.source_table!=='cip_manual_cleans'||!/\/short$/.test(e.ref_id||''))return;
  var c=st[e.ref_id]||(st[e.ref_id]={id:e.ref_id,a:null,b:null});if(e.event_type==='clean_start')c.a=twMinute(e.t_event);else if(e.event_type==='clean_end')c.b=twMinute(e.t_event)});
 S3.cleans=Object.keys(st).map(function(k){return st[k]}).filter(function(c){return c.a!=null});
 if(!exact&&x.cold&&x.sel&&TW.selected===x.sel)twCold[x.sel]=x.cold;
 S3.mvDay=twMoves?dayOf(twMinute(twMovesFor(r.target).at)):null;
 s3AlarmEvents();s3Marks();layTl();
 if(fresh&&S3.open==='asm'&&asm.classList.contains('on'))openAsm('asm')};
/* ---- caption line: the simulator's sentence of the moment, each part from what the records hold at the clock ---- */
/* after a lab result on a run: what the records hold of the alarm, in time order: the result recorded (with the calculated scope),
   own stock held by rule (case holds), decisions a person confirmed */
function s3AlarmEvents(){var ev=[],a=S3.alarm,c=TW.scope&&TW.scope.counts;S3.events=ev;S3.stops=[];if(!a)return;
 var n=c?c.affected+c.uncertain+c.suspect:0;
 ev.push({t:twMinute(a.t_recorded),mark:null,text:'Result recorded: '+(TW.ly&&TW.ly.on?TW.ly.foundWords(a).sentence:a.kind==='product_result'?'positive product test for '+a.lot_id:'positive swab on '+a.equipment)+' (sample '+a.sample_id+')'+/* layout=b: L6b */
  (c?'; calculated scope '+n+' lot'+(n===1?'':'s')+' ('+['affected','uncertain','suspect'].filter(function(g){return c[g]}).map(function(g){return c[g]+' '+g}).join(', ')+')':'')});
 var hb={};(TW.cases||[]).forEach(function(cs){(cs.holds||[]).forEach(function(h){var t=twMinute(h.t_recorded);if(t!=null&&isFinite(t))hb[t]=(hb[t]||0)+1})});
 Object.keys(hb).forEach(function(k){ev.push({t:+k,mark:'hold',text:'Own stock held by rule: '+hb[k]+' lot'+(hb[k]===1?'':'s')})});
 (TW.decisions||[]).forEach(function(d){var t=twMinute(d.decided_at);if(t==null||!isFinite(t))return;
  ev.push({t:t,mark:'decision',text:d.action==='start-investigation'?'Start of the investigation confirmed by a person':'Confirmed by a person: '+twActionLabel(d.action).toLowerCase()+' '+d.target});if(d.action==='stop')S3.stops.push({t:t,target:d.target})});
 ev.sort(function(x,y){return x.t-y.t})}
/* the lines a person has stopped (a confirmed stop decision on a line, its machine or a hall); the records hold no restart */
function s3Stopped(t){var L={};S3.stops.forEach(function(x){if(x.t>t)return;var h=/^HALL-([AB])$/.exec(x.target),n=/^(?:LN|SL|GR)-(\d)$/.exec(x.target);
 if(h)[1,2,3,4,5].forEach(function(i){if(hallOf(i)===h[1])L[i]=1});else if(n)L[+n[1]]=1});return L}
function s3Caption(t,s){if(!TW.ready)return 'Synthetic records twin.';
 var ti=Math.floor(t),d=dayOf(ti),m=minOfDay(ti),parts=[],ev=S3.events,al=ev.length&&ti>=ev[0].t;
 if(al&&ti<ev[ev.length-1].t+180){var mt=-1;ev.forEach(function(x){if(x.t<=ti&&x.t>mt)mt=x.t});
  if(mt>=0)return twTime(twISO(mt))+'. '+ev.filter(function(x){return x.t===mt}).slice(0,2).map(function(x){return x.text}).join('. ')+'.'}
 var run=function(l){return l.state==='running'||l.state==='stopped'},sl=al?s3Stopped(ti):{},ns=Object.keys(sl).map(Number).sort(),
  nr=s.L.filter(function(l,i){return run(l)&&!sl[i+1]}).length,today=LOTS.filter(function(l){return l&&!l.gone&&l.day===d}),
  done=today.length&&today.every(function(l){return ti>=l.end}),cleaning=S3.cleans.some(function(c){return ti>=c.a&&(c.b==null||ti<c.b)});
 if(ns.length){var hall=ns.every(function(i){return hallOf(i)===hallOf(ns[0])})&&ns.length===(hallOf(ns[0])==='A'?2:3)?hallOf(ns[0]):null,oh=hall==='A'?'B':'A';
  parts.push(hall?'Hall '+hall+' is stopped by a confirmed decision'+(nr?'; '+nr+' of '+(oh==='A'?2:3)+' hall '+oh+' lines are packing':''):
   (ns.length===1?'Line '+ns[0]+' is':'Lines '+joinList(ns)+' are')+' stopped by a confirmed decision'+(nr?'; '+nr+' of the '+(5-ns.length)+' other lines are packing':''))}
 else if(nr)parts.push(nr+' of 5 lines are packing');else if(cleaning)parts.push('Short cleaning between shifts');
 else if(done)parts.push(m<SHIFTB+30&&!today.some(function(l){return l.shift==='B'})?'The lines have not started the second shift yet':'The lines have finished for today');
 else parts.push('The lines have not started yet');
 if(s.tr.ld.length)parts.push(m<720?'trucks are loading for the morning deliveries':s.tr.ld.length+' truck'+(s.tr.ld.length>1?'s are':' is')+' loading');
 else if(s.tr.on.length)parts.push(s.tr.on.length+' truck'+(s.tr.on.length>1?'s':'')+' on the road');
 if(s.tk.un.length)parts.push(s.tk.un.length>1?s.tk.un.length+' milk tankers are unloading':'a milk tanker is unloading');else if(s.tk.on.length)parts.push(s.tk.on.length+(s.tk.on.length>1?' milk tankers are on their rounds':' milk tanker is on its round'));
 var c=parts.slice(0,al?2:3).join(' · ');return c.charAt(0).toUpperCase()+c.slice(1)+'.'}
caption=s3Caption;
/* ---- slider marks after an alarm on a run: own stock held by rule, decisions confirmed (the alarm's own mark stays the adapter's) ---- */
function s3Marks(){var tl=$('simtl');[].slice.call(tl.querySelectorAll('.s3mk')).forEach(function(e){e.remove()});if(!S3.alarm||!(ALARM<1e9))return;
 var by={},near=[],nh=null,nd=0,ld=null;S3.events.forEach(function(e){if(!e.mark)return;var g=by[e.t]||(by[e.t]={hold:0,decision:0,full:[]});g[e.mark]++;g.full.push(e.text)});
 Object.keys(by).map(Number).sort(function(a,b){return a-b}).forEach(function(t){var g=by[t],e=document.createElement('div'),
   lab=[g.hold?'hold':'',g.decision?(g.decision>1?g.decision+' decisions':'decision'):''].filter(Boolean).join(' and ')+' '+hm(t);
  e.className='mk r s3mk '+(g.decision?'s3dec':'s3hold');e.setAttribute('data-t',t);e.setAttribute('data-full',lab);e.setAttribute('data-hold',g.hold);e.setAttribute('data-decision',g.decision);
  e.title=twTime(twISO(t))+'. '+g.full.join('. ')+'.';
  /* as in the simulator, marks within ten hours of the alarm share one label, on the last of them */
  if(t-ALARM>600)e.textContent=lab;else{near.push(e);if(g.hold&&nh==null)nh=t;if(g.decision){nd+=g.decision;ld=t}}tl.appendChild(e)});
 if(near.length)near[near.length-1].textContent=[nh!=null?'hold '+hm(nh):'',nd?(nd>1?nd+' decisions to '+hm(ld):'decision '+hm(ld)):''].filter(Boolean).join(', ')}
var s3BuildMarks0=buildMarks;buildMarks=function(){s3BuildMarks0();s3Marks()};
/* ---- the customer card's normal day: an average over the whole days before today in the trips read (moves, 4 days), calculated ---- */
function s3NormalDay(pid,t){if(S3.mvDay==null)return null;var lo=S3.mvDay-3,hi=Math.min(S3.mvDay,dayOf(t)-1),n=hi-lo+1,tr=0,pal=0;if(n<1)return null;
 TRUCKS.forEach(function(k){if(k.dest===pid&&k.day>=lo&&k.day<=hi){tr++;pal+=k.pallets}});return {days:n,trucks:tr/n,pallets:pal/n}}
/* the export trips read: days from the recorded departure to the arrival at the importer (median) */
function s3RoadDays(){var ds=TRUCKS.filter(function(k){return k.dest==='importer'}).map(function(k){return (k.arrive-k.depart)/1440}).sort(function(a,b){return a-b});
 return ds.length?{days:Math.round(ds[Math.floor(ds.length/2)]),n:ds.length}:null}
var s3MiCard0=miCard;
miCard=function(sel,t){var c=s3MiCard0(sel,t);
 if(sel.kind==='cust'||sel.kind==='exp'){var nd=s3NormalDay(sel.kind==='exp'?'importer':sel.id,t);
  if(nd)c.l.unshift('Normal day: <b>'+miN1(nd.trucks)+'</b> truck'+(nd.trucks===1?'':'s')+', <b>'+miN1(nd.pallets)+'</b> pallets<span class="s3calc">calculated: average of the '+nd.days+' day'+(nd.days===1?'':'s')+' before today</span>');
  var rd=sel.kind==='exp'&&s3RoadDays();
  if(rd){var at=c.l.length;c.l.forEach(function(x,i){if(x.indexOf('Ways out')===0)at=i});
   c.l.splice(at,0,'About <b>'+rd.days+'</b> day'+(rd.days===1?'':'s')+' by road<span class="s3calc">calculated from the '+rd.n+' export trip'+(rd.n===1?'':'s')+' read: departure to arrival at the importer</span>')}}
 return c};
/* ---- deliveries rows of the followed lot, in the simulator's row: the delivery, the customer, on the road or delivered, pallets and packs ---- */
function s3Deliveries(id,t){if(!twPlant)return '';
 if(!twPlant.s3del){twPlant.s3del={};twPlant.events.forEach(function(e){if(e.event_type==='delivered'&&e.subject_type==='delivery')twPlant.s3del[e.subject_id]=e.t_event})}
 var pal={},cs=twCold[id]||(S4&&S4.id===id?S4.cs:null);(cs&&cs.pallets_loaded||[]).forEach(function(p){pal[p.truck_id]=(pal[p.truck_id]||0)+1});
 var h=(twPlant.deliveryRows||[]).filter(function(d){return d.lot_id===id}).map(function(d){
  var c=(TW.customers||[]).find(function(x){return x.gln===d.customer_gln}),ta=twPlant.s3del[d.delivery_id],n=pal[d.truck_id],
   st=ta&&twMinute(ta)<=t?'delivered '+twTime(ta):'on the road, despatched '+twTime(d.t_depart);
  return '<div class="simdr" data-s3-delivery="'+esc(d.delivery_id)+'"><div><b>'+esc(d.delivery_id)+'</b> to '+esc(c&&c.name?c.name:d.customer_gln)+(c&&c.town?' <span class="loc">('+esc(c.town)+')</span>':'')+'</div>'+
   '<div class="simdr2"><span>'+esc(st)+'</span><span class="num">'+(n?fmt(n)+' pallet'+(n===1?'':'s')+' · ':'')+fmt(d.packs)+' packs</span></div></div>'}).join('')||'<p>No despatch visible.</p>';
 return h}
/* combined page: the drawer is lane s4's (its drawerUpdate replaces this wrap); it writes these rows into its deliveries section */
var s3Drawer0=drawerUpdate;drawerUpdate=function(t,s){s3Drawer0(t,s);if(FOL>=0)$('simdel').innerHTML=s3Deliveries(LOTS[FOL].id,Math.floor(T))};
/* ---- words panel and assumptions tables ---- */
/* the assumptions are the engine's own, read through /api/assumptions from the two files the engine reads; the words are the
   simulator's, kept where they are true for the twin, with the pallet size and the ripening time taken from that read */
var s3OpenAsm0=openAsm;
function s3Raw(key){var r=S3.asm&&S3.asm.rows.filter(function(x){return x.source_record_id===key})[0];return r?r.raw:null}
openAsm=function(kind){var h='<button class="btn x" id="simasx">Close</button>';S3.open=kind==='words'?'words':'asm';
 if(kind==='words'){var sp=s3Raw('products.sliced'),rd=s3Raw('upstream.ripening_days'),wk=['','one','two','three','four','five','six','seven','eight'][Math.round(rd/7)]||String(Math.round(rd/7));
  h+='<h2>Plain words</h2><p class="lead">The dairy terms used on this page.</p><table><tr><th>Word</th><th>What it means</th></tr>'+[['Tanker','The milk truck that collects milk from the farms and brings it to the dairy.'],['Silo','A big tank that holds the milk.'],['Pasteuriser','The machine that heats the milk to kill germs.'],['Vat','The tub where one batch of cheese, a make-lot, is made.'],['Make-lot','One batch of cheese, made in one vat.'],['Brine bath','Salt water the cheese soaks in.'],
   ['Ripening room','A room where the cheese rests'+(rd?' for about '+wk+' weeks':'')+'.'],['Slicer','The machine that cuts a block of cheese into slices. Line 5 grates the offcuts, the trimmings left over from slicing, instead.'],['Case packer','Puts the packs into cases.'],
   ['Palletiser','Stacks the cases on a pallet.'+(sp?' One pallet holds '+fmt(sp.packs_per_case*sp.cases_per_pallet)+' packs here.':'')],['Cold store','The chilled warehouse where the pallets wait before they leave.'],['Wipe test (swab)','A sterile sponge wiped over a machine and sent to the lab.'],['The customer’s door','The line where the dairy’s own records stop. Past it the dairy knows only what it delivered.'],
   ['Scope','The list of lots the fixed rule works out from a positive lab result: affected, uncertain or suspect. It is calculated, not a signed decision.'],['Own-stock hold','Stock still in the dairy’s cold store that may not leave until a person lifts the hold.'],['Run','A private copy of the records on which a lab result can be taken in. The history itself is never changed.']
  ].map(function(r){return '<tr><td><b>'+r[0]+'</b></td><td>'+r[1]+'</td></tr>'}).join('')+'</table>'}
 else{s3OpenAsm0();var known=[].slice.call(asm.querySelectorAll('p')).map(function(p){return p.outerHTML}).join(''),A=S3.asm;
  h+='<h2>Assumptions</h2><p class="lead">Every figure here is illustrative: synthetic data for a fictional cooperative.</p>';
  if(A){var g={},order=[];A.rows.forEach(function(a){if(!g[a.group]){g[a.group]=[];order.push(a.group)}g[a.group].push(a)});
   h+='<p class="s3note">The figures the plant engine was built with, read from '+esc(A.files.map(function(f){return f.file+' (version '+f.version+')'}).join(' and '))+'. They are assumptions, not records.</p>';
   order.forEach(function(k){h+='<h3>'+esc(k)+'</h3><table><tr><th>Figure</th><th>Value</th><th>In plain words</th><th>Source</th></tr>'+g[k].map(function(a){
    return '<tr data-s3-key="'+esc(a.source_record_id)+'"><td>'+esc(a.label)+'</td><td>'+esc(a.value)+'</td><td>'+esc(a.plain)+'</td><td>'+esc(a.source)+(a.url?' <a href="'+esc(a.url)+'" target="_blank" rel="noopener">source page</a>':'')+'</td></tr>'}).join('')+'</table>'});
   if(A.not_listed&&A.not_listed.length)h+='<h3>Not listed here</h3><ul class="s3list">'+A.not_listed.map(function(x){return '<li>'+esc(x)+'</li>'}).join('')+'</ul>';
   if(A.gaps&&A.gaps.length)h+='<h3>Gaps</h3><ul class="s3list">'+A.gaps.map(function(x){return '<li>'+esc(x)+'</li>'}).join('')+'</ul>'}
  else h+='<p class="s3note">'+(S3.noAsm?'This records server has no assumptions read.':'Reading the assumptions...')+'</p>';
  h+='<h3>What this screen knows</h3>'+known}
 asm.innerHTML=h;asm.classList.add('on');asm.scrollTop=0;$('simasx').onclick=closeAsm};
/* ---- address parameters at load: ?lot=, ?asel=, ?info= (and ?panel=words), applied once the first records are in ---- */
function s3AtLoad(){var q=new URLSearchParams(location.search),lot=q.get('asel')||q.get('lot'),info=q.get('info'),tries=0;
 if(q.get('panel')==='words')openAsm('words');
 if(lot&&LIDX[lot]!=null)twFollow(lot);
 /* the card of a farm, vehicle or the laboratory needs the records and the map: the map may start after the first read */
 if(info)(function again(){if(MISEL&&MISEL.id.indexOf(info)===0)return;if(typeof MI_ON!=='undefined'&&MI_ON&&MICARD&&miOpen(info,false))return;if(++tries<80)setTimeout(again,250)})()}
var s3Pump0=twPump;
twPump=async function(){await s3Pump0();if(!S3.loaded&&TW.ready&&!TW.busy&&!TW.error){S3.loaded=true;s3AtLoad()}};
/* ==== s3 end ==== */
/* ==== s4: the follow-a-lot drawer from the records ==== */
/* For the followed lot: three existing reads at the records' clock (trace, lot-status, cold-store), the plant read already held and,
   once per make-lot, its events (for the vat). From them: the lot's record lines, where its packs are and whether the parts add up,
   the hour-by-hour chart (the lot's recorded moves up to the clock, nothing after it), the way back to the farms with its show/hide
   button, and the lot at its customers (lane badges and map cards). Nothing comes from a prepared file; nothing is read per frame. */
var S4={key:'',busy:'',err:'',id:null,at:null,tr:null,ls:null,cs:null,vat:{},vatAsk:{},dom:{},parts:null,bf:null,chart:null,chartDrawn:'',am:{},amKey:''};
/* the farm trace is off when the drawer opens, as on the simulator (decided 16 November 2026): the button shows or hides it;
   it goes off when another lot is followed and on Close. Set true to light the farms as soon as the drawer opens on its default lot */
var S4_TRACE_ON_OPEN=false;
TW.s4=S4;
var S4CH={retailer:'#D6336C',wholesaler:'#EE8FB2',manufacturer:'#7A8B12',export:'#A33A78'},S4ORD=['retailer','wholesaler','manufacturer','export'];
function s4Set(id,h){if(S4.dom[id]!==h){S4.dom[id]=h;$(id).innerHTML=h}}
function s4Pal(n){return fmt(n)+' pallet'+(n===1?'':'s')}
function s4Day(iso){var d=new Date(iso.slice(0,10)+'T00:00:00Z');return d.getUTCDate()+' '+MON[d.getUTCMonth()]}
function s4TraceOn(){return FOL>=0&&FTRACE===FOL}
function s4Chan(gln,ch){if(ch)return ch;var c=(TW.customers||[]).find(function(x){return x.gln===gln});return c&&(c.channel||c.kind)||''}
/* the three reads of one lot at the records' clock; asked once per lot and clock, never while an answer for the same is on its way */
function s4Read(id){var at=TW.as_of,key=id+'|'+at;if(!at||S4.key===key||S4.busy===key||S4.err===key)return;S4.busy=key;
 Promise.all([twRead('trace',at,{lots:id}),twRead('lot-status',at,{lot:id}),twRead('cold-store',at,{lot:id})]).then(function(rows){
  if(S4.busy!==key)return;S4.busy='';dirty=true;textDue=true;if(at!==TW.as_of)return;
  S4.key=key;S4.id=id;S4.at=at;S4.tr=rows[0];S4.ls=rows[1];S4.cs=rows[2];twTrace[id]=rows[0];twLotStatus[id]=rows[1];twCold[id]=rows[2];
  S4.parts=null;S4.bf=null;FARMLOT=-1;TRKEY='';GLK='';s4Vats();render()
 }).catch(function(e){if(S4.busy===key)S4.busy='';S4.err=key;dirty=true;textDue=true;twStatus('Trace failed: '+e.message,true)})}
/* the vat of each make-lot: the location of its recorded run start (asked once per make-lot) */
function s4Vats(){var at=S4.at,rec={};(S4.tr.nodes||[]).forEach(function(n){rec[n.id]=n.record});
 (S4.tr.make_lots||[]).forEach(function(m){if(S4.vat[m]!==undefined||S4.vatAsk[m]||!rec[m]||!rec[m].t_event)return;S4.vatAsk[m]=1;
  twRead('events',at,{from:rec[m].t_event,to:at,subject:m}).then(function(ev){var e=(ev||[]).filter(function(x){return x.event_type==='run_start'&&x.location_id})[0];
   S4.vat[m]=e?e.location_id:null;S4.vatAsk[m]=0;S4.bf=null;FARMLOT=-1;dirty=true;textDue=true}).catch(function(){S4.vatAsk[m]=0;S4.vat[m]=null})})}
/* where the lot's packs are, at the records' clock: unrestricted and held stock in our cold store (cold-store), despatch lines not yet
   delivered (lot-status: on our trucks), delivered lines per customer (lot-status); pallets counted from the pallet records.
   made: the recorded count of the ended run. diff: what the parts do not explain (shown, never hidden). */
function s4Parts(l){if(S4.parts)return S4.parts;var cs=S4.cs,ls=S4.ls,st=cs.stock_by_type||{},held=(st['quality hold']||0)+(st.blocked||0),cold=st.unrestricted||0,
  byTruck={},cust={},order=[],road=0,roadPal=0,del=0,coldPal=0,heldPal=0,pallets=0,asof=Math.floor(twMinute(S4.at));
 (cs.pallets_loaded||[]).forEach(function(p){byTruck[p.truck_id]=(byTruck[p.truck_id]||0)+1});
 function C(gln,ch){if(!cust[gln]){ch=s4Chan(gln,ch);cust[gln]={gln:gln,channel:ch,packs:0,pallets:0,road:0,last:null,place:twPlaceOf(gln,ch)};order.push(gln)}return cust[gln]}
 (cs.pallets_in_cold_store||[]).forEach(function(p){if(p.stock_type&&p.stock_type!=='unrestricted')heldPal++;else coldPal++;if(p.customer_gln)C(p.customer_gln)});
 (ls.lines||[]).forEach(function(x){var c=C(x.customer_gln,x.channel),pal=byTruck[x.truck_id]||0;
  if(x.state==='delivered'){c.packs+=x.packs||0;c.pallets+=pal;del+=x.packs||0;if(!c.last||x.t_delivered>c.last)c.last=x.t_delivered}
  else{c.road+=x.packs||0;road+=x.packs||0;roadPal+=pal}});
 (cs.goods_receipts||[]).forEach(function(g){pallets+=g.pallets||0});
 order.sort(function(a,b){return S4ORD.indexOf(cust[a].channel)-S4ORD.indexOf(cust[b].channel)||a.localeCompare(b)});
 var ended=isFinite(l.end)&&!l.progressUnknown,made=ended?l.packs:packsSoFar(l,asof);
 return S4.parts={made:made,ended:ended,cold:cold,held:held,coldPal:coldPal,heldPal:heldPal,road:road,roadPal:roadPal,delivered:del,pallets:pallets,
  cust:order.map(function(g){return cust[g]}),diff:made-(cold+held+road+del)}}
/* the lot's record lines, in the simulator's order; below them what the twin already showed (farms, customers, pallets, stored status) */
function s4Rec(l){var id=l.id,p=S4.parts,tr=S4.tr,rec={},eq=((twPlant&&twPlant.equipment)||[]).filter(function(e){return e.line_id==='LN-'+l.line})[0],
  grated=eq?eq.kind==='grated':l.product==='grated',hl=eq&&eq.hall||l.hall,mk=tr.make_lots||[],off=[],days=[],h;
 (tr.nodes||[]).forEach(function(n){rec[n.id]=n.record});
 (tr.links||[]).forEach(function(k){if(k.link_type==='offcut_from'&&k.to_id===id)off.push(k.from_id)});off.sort();
 mk.forEach(function(m){var d=rec[m]&&rec[m].t_event&&s4Day(rec[m].t_event);if(d&&days.indexOf(d)<0)days.push(d)});
 h='<div class="simlotid">Lot '+esc(id)+'</div><p id="s4prod">'+(grated?'Grated cheese':'Sliced cheese')+(rec[id]&&rec[id].product?', product '+esc(rec[id].product):'')+'</p>';
 h+='<p id="s4line">Line '+l.line+', hall '+esc(hl)+', shift '+(l.shift||'A')+'</p>';
 h+='<p id="s4pack">'+(isFinite(l.end)?'Packed '+fmtDT(l.start)+' to '+(dayOf(l.end)===dayOf(l.start)?hm(l.end):fmtDT(l.end)):'Being packed now, since '+fmtDT(l.start))+'</p>';
 if(p.ended)h+='<p class="num" id="s4qty">'+fmt(p.made)+' packs'+(p.pallets?' = '+s4Pal(p.pallets):'')+'</p>';
 else if(p.made>0)h+='<p class="num" id="s4qty">'+fmt(p.made)+' packs so far (calculated)</p>';
 else h+='<p id="s4qty" class="none">No pack count yet: the run’s count is recorded when the run ends.</p>';
 if(!grated)h+='<p id="s4mach">Slicer '+esc(eq&&eq.machine_id?String(eq.machine_id).replace('SL-','')+' ('+eq.machine_id+')':l.line)+'</p><p id="s4make">'+
  (mk.length?'Cut from make-lot'+(mk.length===1?' ':'s ')+esc(joinList(mk))+(days.length?', cheese made '+joinList(days):''):'No make-lot is linked to this lot in the records at this clock.')+'</p>';
 else h+='<p id="s4mach">Grater'+(eq&&eq.machine_id?' '+esc(eq.machine_id):'')+' of line '+l.line+'</p><p id="s4off">'+
  (off.length?'Offcuts from lot'+(off.length===1?' ':'s ')+esc(joinList(off)):'No offcut sheet for this lot in the records at this clock.')+'</p>';
 return h+'<div id="s4more">'+twSelectedHTML(id).replace(/^<h3>[^<]*<\/h3>/,'')+'</div>'}
function s4Row(col,label,v,pal,hatch,key){return '<div class="simlr'+(v?'':' z')+'" data-s4="'+key+'"><i class="sw'+(hatch?' ha':'')+'" style="background:'+col+'"></i><span class="l">'+label+'</span><span class="v">'+fmt(v)+'</span><span class="p">'+(v&&pal?s4Pal(pal):'')+'</span></div>'}
/* "Where its packs are now": the stacked bar, its rows, the total and whether the parts add up to the packs made */
function s4Where(l){var p=S4.parts,pk=p.made,sum=p.cold+p.held+p.road+p.delivered,tot=Math.max(pk,sum),bc='',lc='';
 function seg(v,col,title,ha){if(v>0)bc+='<i class="'+(ha?'ha':'')+'" style="width:'+(v/tot*100).toFixed(2)+'%;background:'+(ha?'':col)+'" title="'+esc(title)+'"></i>'}
 seg(p.cold,'#0F6CBD','in our cold store');lc+=s4Row('#0F6CBD','in our cold store',p.cold,p.coldPal,false,'cold');
 if(p.held){seg(p.held,'','held in our cold store',true);lc+=s4Row('#0F6CBD','held in our cold store',p.held,p.heldPal,true,'held')}
 seg(p.road,'#6B4FBB','on our trucks');lc+=s4Row('#6B4FBB','on our trucks',p.road,p.roadPal,false,'road');
 p.cust.forEach(function(c){var lab='delivered to '+esc(twCustomer(c.gln)),col=S4CH[c.channel]||'#8A94A6';seg(c.packs,col,'delivered to '+twCustomer(c.gln));
  lc+=s4Row(col,lab+(c.packs&&c.last?' <span class="s4t">'+esc(twTime(c.last))+'</span>':''),c.packs,c.pallets,false,'del:'+esc(c.gln))});
 if(p.ended&&p.diff)lc+='<div class="simlr s4diff" data-s4="diff"><i class="sw" style="background:#D13438"></i><span class="l">'+(p.diff>0?'made, but in none of these places':'in these places, but more than was made')+'</span><span class="v">'+fmt(Math.abs(p.diff))+'</span><span class="p"></span></div>';
 if(!p.ended&&pk>sum){seg(pk-sum,'#C9D3E3','on the packing line, not put away yet');lc+=s4Row('#C9D3E3','on the packing line, not put away yet',pk-sum,0,false,'line')}
 lc+='<div class="simlr tot" data-s4="made"><i class="sw" style="background:none"></i><span class="l">made so far</span><span class="v">'+(p.ended||pk?fmt(pk):'')+'</span><span class="p">'+(p.ended&&p.pallets?s4Pal(p.pallets):'')+'</span></div>';
 lc+='<p class="s4sum'+(p.ended&&p.diff?' bad':'')+'" id="s4sum">'+(!p.ended?(pk?'':'The run is still open: its pack count is recorded when it ends. ')+'Nothing of an open run is put away yet.':
  (p.diff?'The parts do not add up: '+fmt(pk)+' packs made, '+fmt(sum)+' in these places, a difference of '+fmt(Math.abs(p.diff))+' packs.':
   'The parts add up: '+fmt(pk)+' made = '+fmt(p.cold+p.held)+' in our cold store + '+fmt(p.road)+' on our trucks + '+fmt(p.delivered)+' delivered.'))+
  ' Records as of '+esc(twTime(S4.at))+'.</p>';
 s4Set('simbc',tot?bc:'<span class="none">'+(p.ended?'nothing packed':'being packed: no pack count yet')+'</span>');s4Set('simlc',lc)}
/* the way back to the farms, from the trace: make-lots (made date, vat, kg), the raw-milk silo lots they drew from, the tanker loads
   unloaded into those silos (tanker, round, litres, farms). A grated lot goes through the lots its offcuts came from; a missing sheet is not guessed. */
function s4BackToFarm(l){var tr=S4.tr,rec={},h='',farms={},routes={},mk=tr.make_lots||[],off=[],mkSilo={},siloRuns={},runFarms={},frnd={},nMk=0,seen={},
  eq=((twPlant&&twPlant.equipment)||[]).filter(function(e){return e.line_id==='LN-'+l.line})[0],grated=eq?eq.kind==='grated':l.product==='grated';
 (tr.nodes||[]).forEach(function(n){rec[n.id]=n.record});twFarmRows.forEach(function(f){frnd[f.farm_id]=f.round_id});
 (tr.links||[]).forEach(function(k){
  if(k.link_type==='offcut_from'&&k.to_id===l.id)off.push(k.from_id);
  else if(k.link_type==='drawn_from')(mkSilo[k.to_id]=mkSilo[k.to_id]||[]).push(k.from_id);
  else if(k.link_type==='unloaded_into')(siloRuns[k.to_id]=siloRuns[k.to_id]||[]).push(k.from_id);
  else if(k.link_type==='collected_from')(runFarms[k.to_id]=runFarms[k.to_id]||[]).push(k.from_id)});
 off.sort();
 if(grated)h+='<p class="sub">A grated lot: traced through the lots its offcuts came from ('+(off.length?esc(joinList(off)):'no offcut sheet for this lot in the records at this clock: its farms are not guessed')+').</p>';
 mk.forEach(function(id){var m=rec[id];if(!m){h+='<p class="none">'+esc(id)+': no production record at this clock.</p>';return}nMk++;
  var v=S4.vat[id],sl=(mkSilo[id]||[]).filter(function(x,i,a){return a.indexOf(x)===i}).sort();
  h+='<div class="simmk" data-s4mk="'+esc(id)+'"><div><b>'+esc(id)+'</b>'+(m.t_event?' · made '+s4Day(m.t_event):'')+(v?' · vat '+esc(String(v).replace('VAT-','')):'')+(m.qty!=null?' · '+fmt(m.qty)+' '+esc(m.unit||'kg'):'')+'</div>'+
   (sl.length?'<div class="simmkt">milk drawn from raw-milk silo lot'+(sl.length===1?' ':'s ')+esc(joinList(sl))+'</div>':'')+'</div>'});
 function tk(run){seen[run]=1;var m=rec[run],fs=(runFarms[run]||[]).slice().sort(),rd=[];fs.forEach(function(f){var r=frnd[f];if(r&&rd.indexOf(r)<0)rd.push(r)});
  return '<div class="simmkt" data-s4tk="'+esc(run)+'">'+esc(run.split('/')[0])+(rd.length?', round '+esc(rd.join(', ')):'')+(run.split('/')[1]?', '+s4Day(run.split('/')[1]):'')+': '+(m&&m.qty!=null?fmt(m.qty)+' L':'litres not in the trace')+' · farms '+esc(fs.join(', ')||'none linked')+'</div>'}
 (tr.silo_lots||[]).forEach(function(s){var m=rec[s],runs=(siloRuns[s]||[]).slice().sort();
  h+='<div class="simmk" data-s4silo="'+esc(s)+'"><div><b>'+esc(s)+'</b> · raw-milk silo lot'+(m&&m.qty!=null?' · '+fmt(m.qty)+' '+esc(m.unit||'L'):'')+' · '+runs.length+' tanker load'+(runs.length===1?'':'s')+'</div>'+runs.map(tk).join('')+'</div>'});
 var rest=(tr.tanker_runs||[]).filter(function(r){return !seen[r]});if(rest.length)h+='<div class="simmk">'+rest.map(tk).join('')+'</div>';
 (tr.farms||[]).forEach(function(f){farms[f]=1});ROUNDS.forEach(function(r){if(r.farms.some(function(f){return farms[f]}))routes[r.id]=1});
 var fl=Object.keys(farms).sort();if(fl.length)h+='<p id="s4farms">Farms ('+fl.length+'): <b class="amb">'+esc(fl.join(', '))+'</b></p>';
 if(mk.length||fl.length)h+='<p class="simsent">Milk from several tankers is mixed in a silo, so a lot leads back to a group of farms, never to one.</p>';
 else if(!grated)h+='<p class="none">No make-lot is linked to this lot in the records at this clock.</p>';
 return {h:h,farms:farms,routes:routes,nMk:nMk,nTk:(tr.tanker_runs||[]).length}}
/* hour by hour: the lot's recorded moves from the plant read (put-away, hold and release, despatch, delivery), one sample an hour up to
   the records' clock and one at that clock; nothing is drawn after it */
function s4ChartData(id){var end=Math.floor(twMinute(TW.as_of)),ev=[],delv={},cols=[],ci={};
 function col(k,c){if(ci[k]==null){ci[k]=cols.length;cols.push({k:k,c:c})}return ci[k]}
 col('cold','#0F6CBD');col('held','hatch');col('road','#6B4FBB');
 (twPlant.events||[]).forEach(function(e){if(e.event_type==='delivered'&&e.subject_type==='delivery')delv[e.subject_id]=e});
 (twPlant.stock||[]).forEach(function(e){if(e.subject_id!==id)return;var t=twMinute(e.t_event);
  if(e.event_type==='stock_in')ev.push([t,0,null,'cold',e.qty||0]);else if(e.event_type==='hold')ev.push([t,1,'cold','held',e.qty]);else if(e.event_type==='release')ev.push([t,1,'held','cold',e.qty])});
 (twPlant.deliveries||[]).forEach(function(d){if(d.lot_id!==id)return;var k='c:'+d.customer_gln;col(k,S4CH[d.channel]||'#8A94A6');
  ev.push([twMinute(d.t_depart),2,'cold','road',d.packs||0]);var e=delv[d.delivery_id];if(e)ev.push([twMinute(e.t_event),3,'road',k,d.packs||0])});
 ev.sort(function(a,b){return a[0]-b[0]||a[1]-b[1]});
 var v=cols.map(function(){return 0}),rows=[],i=0;
 function upTo(t){while(i<ev.length&&ev[i][0]<=t){var e=ev[i++],q=e[4];if(e[2]){var a=ci[e[2]];if(q==null)q=v[a];v[a]-=q}v[ci[e[3]]]+=q}rows.push({t:t,v:v.slice()})}
 for(var t=0;t<=end;t+=60)upTo(t);if(end%60)upTo(end);
 return {id:id,at:TW.as_of,end:end,cols:cols,rows:rows}}
function s4Chart(id){var key=id+'|'+TW.as_of+'|'+twBg.sig;if(S4.chartDrawn===key||!twPlant)return;S4.chartDrawn=key;
 var d=S4.chart=s4ChartData(id),a=d.rows,W=320,H=88,n=a.length,mx=1,base=[],s='<defs><pattern id="simchh" width="5" height="5" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><rect width="5" height="5" fill="#0F6CBD"/><path d="M0 0V5" stroke="#D13438" stroke-width="2.4"/></pattern></defs><rect width="320" height="'+H+'" fill="#F7F9FC"/>';
 a.forEach(function(r){var q=r.v.reduce(function(x,y){return x+y},0);if(q>mx)mx=q});for(var i=0;i<n;i++)base.push(0);
 d.cols.forEach(function(p,j){var top=[],bot=[],any=false;for(var i=0;i<n;i++){var x=(a[i].t/TMAX*W).toFixed(1);bot.push(x+' '+(H-base[i]/mx*H).toFixed(1));if(a[i].v[j])any=true;base[i]+=a[i].v[j];top.push(x+' '+(H-base[i]/mx*H).toFixed(1))}
  if(any)s+='<path data-s4="'+esc(p.k)+'" d="M'+top.join('L')+'L'+bot.reverse().join('L')+'Z" fill="'+(p.c==='hatch'?'url(#simchh)':p.c)+'"/>'});
 for(var dd=-7;dd<=5;dd++){var x2=((dd+7)*1440/TMAX*W).toFixed(1);s+='<path d="M'+x2+' '+H+'v5" stroke="#98A6BE"/><text x="'+x2+'" y="104" text-anchor="middle">'+(dd<0?MINUS+(-dd):dd)+'</text>'}
 s+='<line id="simchm" x1="0" x2="0" y1="0" y2="'+(H+5)+'" stroke="#16202F" stroke-width="1.5"/>';$('simch').innerHTML=s}
chartBuild=function(){S4.chartDrawn=''};
function s4Blank(id){s4Set('simrec','<div class="simlotid">Lot '+esc(id)+'</div><p>'+(S4.err===id+'|'+TW.as_of?'The records of this lot could not be read at this clock. Use Refresh records.':'Reading the lot trace...')+'</p>');
 ['simfarm','simbc','simlc','simbd','simld','simdel'].forEach(function(k){s4Set(k,'')});$('simch').innerHTML='';S4.chartDrawn='';S4.chart=null;FOLBF=null;TRKEY='';
 BADGE.forEach(function(b){b.on=false})}
drawerUpdate=function(t,s){
 gridUpdate(t,s||derive(t));
 if(FOL<0||!LOTS[FOL])return;
 var l=LOTS[FOL],id=l.id,key=id+'|'+TW.as_of;
 TW.selected=id;$('simch').style.display='';
 if(S4.key!==key){s4Read(id);if(S4.id!==id||S4.dom.simrec===undefined||S4.err===key)s4Blank(id);traceApply()}
 else{var p=s4Parts(l);
  s4Set('simrec',s4Rec(l));
  if(FARMLOT!==FOL||!S4.bf){FARMLOT=FOL;S4.bf=FOLBF=s4BackToFarm(l);TRKEY=''}
  s4Set('simfarm',S4.bf.h);traceApply();
  s4Where(l);
  s4Set('simbd','');s4Set('simld','<p>No beyond-door observation is held. Selling estimates are not shown.</p>');
  s4Set('simdel',s3Deliveries(id,Math.floor(T)));/* the deliveries rows are lane s3's (delivery, customer and town, state, pallets and packs) */
  s4Chart(id);
  /* the lot at its customers: the drawing's lane badges, by channel (a lot goes to one customer of a channel) */
  LANES.forEach(function(ln,i){var v=0,b=BADGE[i];p.cust.forEach(function(c){if(c.channel===S4ORD[i])v+=c.packs});b.on=!!v;
   if(v){var tx=esc(id)+': <b>'+fmt(v)+'</b> packs delivered';if(b.txt!==tx){b.txt=tx;b.el.innerHTML=tx}}})}
 var mk=$('simchm');if(mk){var x=(clamp(t/TMAX,0,1)*320).toFixed(1);mk.setAttribute('x1',x);mk.setAttribute('x2',x)}};
/* the map cards: an amber line on the card of each customer the followed lot was delivered to (nine customers, by place), and on the dairy */
geoFollow=function(t){if(!GFOL.dairy)return;var l=FOL>=0?LOTS[FOL]:null,p=l&&S4.id===l.id&&S4.key===l.id+'|'+TW.as_of?S4.parts:null,by={},k='';
 if(p)p.cust.forEach(function(c){if(c.packs&&c.place)by[c.place]=(by[c.place]||0)+c.packs});
 ((GP&&GP.places)||[]).filter(function(q){return q.type==='customer'}).map(function(q){return q.id}).concat(['importer']).forEach(function(pid){
  var el=GFOL[pid]||S4.am[pid],card=pid==='importer'?GCARD.exp:GLBL[pid];if(!card)return;if(!el){gAdd(card,'<span class="geoam"></span>','.geoal');el=S4.am[pid]=card.querySelector('.geoam');if(!el)return}
  var h=by[pid]?'<i class="sq s"></i> '+esc(l.id)+':<br><b>'+fmt(by[pid])+'</b> packs delivered':'';gSet(el,h);k+=pid+h.length+',';
  if(!el.__s4){el.__s4=1;el.setAttribute('data-s4place',pid)}
  /* a card that carries the lot's line is placed before the other customers' cards when labels compete for room */
  if(h&&card.__s4pr===undefined){card.__s4pr=card.getAttribute('data-pr');card.setAttribute('data-pr','9.5')}
  else if(!h&&card.__s4pr!==undefined){if(card.__s4pr==null)card.removeAttribute('data-pr');else card.setAttribute('data-pr',card.__s4pr);card.__s4pr=undefined}});
 var hd='';if(l){var bits=[];if(!isFinite(l.end))bits.push('being packed now');
  if(p){if(p.cold)bits.push('<b>'+fmt(p.cold)+'</b> in our cold store');if(p.held)bits.push('<b>'+fmt(p.held)+'</b> held in our cold store');if(!bits.length)bits.push('left the dairy')}
  if(bits.length)hd='<i class="sq s"></i> Lot '+esc(l.id)+', line '+l.line+':<br>'+bits.join(' · ')}
 gSet(GFOL.dairy,hd);if(!GFOL.dairy.__s4){GFOL.dairy.__s4=1;GFOL.dairy.setAttribute('data-s4place','dairy')}GLBL.dairy.classList.toggle('geofolon',!!hd);k+=hd;if(k!==GFKEY){GFKEY=k;dirty=true}};
/* the lot the drawer opens on: the simulator's (L263053A) when the records hold it at the clock; else a lot being packed (lowest line), else the lot packed last */
function s4Default(){var a=LIDX.L263053A;if(a!=null&&LOTS[a])return a;var run=-1,best=-1;
 LOTS.forEach(function(l,i){if(!l||l.start>T)return;if(!isFinite(l.end)){if(run<0||l.line<LOTS[run].line)run=i}
  else if(best<0||l.end>LOTS[best].end||(l.end===LOTS[best].end&&l.line<LOTS[best].line))best=i});
 return run>=0?run:best}
var s4OpenTab=openTab;
openTab=function(tab){
 if(tab==='lot'&&!(FOLLAST>=0&&LOTS[FOLLAST])){var d=s4Default();FOLLAST=d;if(d>=0&&S4_TRACE_ON_OPEN)FTRACE=d}
 s4OpenTab(tab);
 if(tab==='lot'&&!(FOL>=0&&LOTS[FOL])){FOL=-1;s4Set('simrec','<p>No lot is in the records at this clock.</p>')}
 if(FOL>=0)TW.selected=LOTS[FOL].id};
/* a lot picked in a grid or in a list: the simulator's own follow (the farm trace goes off when it is another lot) */
twFollow=function(id){var li=LIDX[id];if(li==null)return;TW.selected=id;follow(li)};
/* a completed exact read resets the page's selection: the lot in the open drawer stays followed when the records still hold it at the new clock */
var s4ApplyRead=twApplyRead;
twApplyRead=function(r,exact){var open=drw.classList.contains('on')&&TAB==='lot',keep=open&&FOL>=0&&LOTS[FOL]?LOTS[FOL].id:null,tron=!!keep&&FTRACE===FOL;
 s4ApplyRead(r,exact);S4.parts=null;S4.bf=null;S4.err='';
 if(exact){S4.key='';S4.dom={};S4.chartDrawn='';TRKEY='';/* an exact read, also at the same clock (a run step, Refresh records): the lot is read again */
  if(keep&&LIDX[keep]!=null){var li=LIDX[keep];FOL=li;FOLLAST=li;FTRACE=tron?li:-1;TW.selected=keep;FARMLOT=-1}
  else if(open){$('simch').innerHTML='';BADGE.forEach(function(b){b.on=false})}}};
(function(){var css=document.createElement('style');css.textContent=
 '#simdrawer .s4sum{margin:6px 0 0;font-size:12px;line-height:16px;color:#44546A}#simdrawer .s4sum.bad{color:#A4262C;font-weight:700}'+
 '#simdrawer .simlr.s4diff{color:#A4262C;font-weight:700}#simdrawer .simlr .s4t{color:var(--muted);font-size:11px;white-space:nowrap}'+
 '#simdrawer #s4more{margin-top:8px;padding-top:6px;border-top:1px dashed var(--line)}#simdrawer #simch{cursor:pointer}';
 document.head.appendChild(css)})();
/* ==== end s4 ==== */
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
/* ==== L: the layout "the brief on top" (wave L, docs/plan-alarm-view-layout.md) ==== */
/* Behind the flag until the last wave: without `layout=b` in the address nothing here changes the page. The object is LYT, not LY:
   the page already has a global LY (the y of the packing lines in the drawing, line 1795). It is TWIN.ly for the scripts and checks. */
/* part a (L1): the flag, the public object, one pure function of what the page has read, the layout's CSS place */
function lyFlag(){return new URLSearchParams(location.search).get('layout')!=='0'}/* the one place of the default (LZ1, #89): on unless layout=0 (today's page, kept one wave more); layout=b still means on */
var LYT={on:lyFlag(),st:{text:'',bad:false},mk:null,mv:null};TW.ly=LYT;
document.body.classList.toggle('lyB',LYT.on);
/* the server's status as twStatus last wrote it: the chip reads it without the DOM */
var lyStatus0=twStatus;twStatus=function(message,bad){LYT.st={text:String(message||''),bad:!!bad};return lyStatus0.apply(this,arguments)};
/* the finding in plain words, from the alarm's own lab record (never stronger than the record's stage) */
var LYSURE={screen:'First lab test, not confirmed yet.',presumptive:'Presumptive positive: the lab’s confirmation follows.',confirmed:'Confirmed by the lab.'};
function lySure(stage){return stage?LYSURE[stage]||'Stage of the lab record: '+stage+'.':'The lab record gives no stage.'}
function lyFound(a){if(!a)return null;var ev=a.evidence||{},d=ev.detail||{},txt=String(d.result_text||''),germ=null,m,re=/(^|[^a-z])([A-Z][a-z]+ [a-z]{3,})\s+detected/g;
 while((m=re.exec(txt))){if(!/ not$/.test(m[2])&&!/\bnot\s*$/i.test(txt.slice(0,m.index+m[1].length))){germ=m[2];break}}/* "X detected", never the "Y" of "Y not detected" */
 if(!germ)germ=d.species||(d.listeria_spp==='detected'?'Listeria':null);
 var mach=a.equipment?csName(a.equipment):'';if(/^(Slicer|Grater) /.test(mach))mach=mach.charAt(0).toLowerCase()+mach.slice(1);
 var place=a.kind==='product_result'?'in a finished pack of lot '+(a.lot_id||ev.subject_id||''):'on '+(mach||'the sampled surface'),
  site=a.kind==='product_result'||!d.site?'':' ('+d.site+')',head=germ?germ+' detected ':'Lab result '+(txt?'“'+txt+'” ':'');
 var shortPlace=a.kind==='product_result'?'in a pack of lot '+(a.lot_id||ev.subject_id||''):place;/* the narrow tile: "finished" is the long form's */
 return {label:'Lab record',text:head+place+site,short:(germ?germ.split(' ')[0]+' detected ':head)+shortPlace+site,sure:lySure(ev.stage),
  stage:ev.stage==null?null:ev.stage,sample:a.sample_id||null,kind:a.kind||null,equipment:a.equipment||null,
  /* L6a: the facts of the record the sheet "What was found" says (and L6b's places) */
  germ:germ,value:ev.value||null,resultText:txt||null,takenAt:ev.t_event||null,site:d.site||null,context:d.context||null,programme:d.programme||null,
  reportId:a.report_id||null,recordedAt:a.t_recorded||ev.t_recorded||null,source:ev.source||null,contactBasis:a.contact_basis||[],productContact:a.product_contact==null?null:a.product_contact,
  lot:a.lot_id||(ev.subject_type==='lot'?ev.subject_id:null)||null,zone:a.zone==null?null:a.zone}}
/* LYT.model(): no DOM, no fetch. Built from TW.scope, TW.cases, TW.proposals, TW.decisions, TW.alarms, S6.n (notice), G1.inbox (inbox)
   and the last status. Cached on the same inputs (every read gives new objects), so a pass of `text` costs a comparison. Do not change
   the object it returns. A figure whose read is not there is null, never 0. */
var LYSTEP={hold:'Hold only',withdrawal:'Withdrawal',recall:'Recall'};/* the words of the three steps in twin-decisions.js (STEPS) */
LYT.model=function(){var inp=[TW.ready,TW.run,TW.scope,TW.cases,TW.proposals,TW.decisions,TW.alarms,S6.n,G1.inbox,LYT.st];
 if(LYT.mk&&inp.every(function(v,i){return v===LYT.mk[i]}))return LYT.mv;
 var ready=!!TW.ready,sc=TW.scope||null,cases=ready&&TW.run?TW.cases||[]:[],trig=sc&&sc.trigger&&sc.trigger.sample_id;
 var cs=cases.filter(function(c){return c.sample_id===trig})[0]||cases[0]||null;
 var waiting=ready?(TW.run?(G1.inbox||[]).filter(function(m){return !m.decision}).length:0):null;
 var found=sc&&sc.trigger?lyFound(sc.trigger):cs?lyFound((TW.alarms||[]).filter(function(a){return a.sample_id===cs.sample_id})[0]):null;
 var far=null;if(sc&&sc.counts){var k=sc.counts,n=S6.n,t=n&&n.totals;
  far={lots:(k.affected||0)+(k.uncertain||0)+(k.suspect||0),affected:k.affected,uncertain:k.uncertain,suspect:k.suspect,
   packs:t?t.packs_made:null,customers:n?n.customers.length:null,held:t?t.packs_in_cold_store:null,trucks:t?t.packs_on_trucks:null,atCustomers:t?t.packs_at_customers:null}}
 var waits=null;if(ready&&TW.run&&Array.isArray(TW.proposals)){var by={},signed=false;
  TW.proposals.forEach(function(p){by[p.action]=(by[p.action]||0)+1});
  var sig=cs?(TW.decisions||[]).filter(function(d){return d.action==='sign_scope'&&d.target===cs.case_id&&d.in_force===true}).pop()||null:null;/* twin-decisions.js inForceOf */
  signed=!!sig;
  /* a signature in force, in the facts twin-decisions.js shows for it (sigHTML): the step's word, the name, the time */
  var sb=sig?{step:LYSTEP[sig.step]||String(sig.step||'step not recorded'),name:sig.name,at:twTime(sig.decided_at)}:null,
   signedLine=sb?'Scope signed: '+sb.step+' by '+sb.name+', '+sb.at:null;
  waits={proposals:TW.proposals.length,kinds:Object.keys(by).length,byKind:by,signed:signed,signedBy:sb,signedLine:signedLine,line:cs?(signed?signedLine:'The scope (the list of lots) to sign'):null}}
 var summary=!ready?null:sc?'Calculated scope: '+['affected','uncertain','suspect','clear'].map(function(g){return sc.counts[g]+' '+twGroupWord(sc,g)}).join(' · '):
  twNoAlarmWords();/* the words of #twin-summary */
 /* the chip (the lead's decision, 17 Nov): a case open, else the e-mails waiting, else today's words for the day */
 var state=cs?'case':waiting>0?'mail':'none',chip=summary==null?null:'Synthetic records · '+(state==='case'?cases.length+(cases.length===1?' case open':' cases open'):
  state==='mail'?waiting+(waiting===1?' lab e-mail waiting':' lab e-mails waiting'):summary);
 LYT.mk=inp;LYT.mv={state:state,caseId:cs?cs.case_id:null,moreCases:cs?cases.length-1:0,found:found,far:far,waits:waits,
  mail:{waiting:waiting},chip:chip,fault:!!LYT.st.bad};
 return LYT.mv};
/* part b (L2a): the top row in one line, and "More". The controls of today's other rows are MOVED into the menu (same elements,
   same ids), so every script and check that looks them up still finds them. Only under the flag: twInstallControls runs after
   this block and is wrapped here. */
var LYSHORT=['Chain','Farms','Cheese','Halls','Dock','Customers'];
/* the small boxes of the row (More, the speed, the clock): one open at a time; a click outside or Esc closes it */
var LYPOPS={more:['ly-more','ly-morebox'],speed:['ly-speed','ly-speedbox'],clock:['ly-clock','ly-clockbox']};
function lyPopOpen(name){var b=$(LYPOPS[name][1]);return !!b&&b.classList.contains('on')}
function lyPopAny(){for(var k in LYPOPS)if(lyPopOpen(k))return k;return ''}
function lyPop(name,on){var p=LYPOPS[name],b=$(p[1]),k=$(p[0]);if(!b)return;
 if(on)for(var o in LYPOPS)if(o!==name&&lyPopOpen(o))lyPop(o,false);
 b.classList.toggle('on',!!on);k.setAttribute('aria-expanded',on?'true':'false')}
function lyMoreOpen(){return lyPopOpen('more')}
function lyMore(on){if(on){var d=$('ly-more-decisions');if(d)d.classList.toggle('ly-off',!lyOtherDecisions())}/* nothing to show: not drawn */
 lyPop('more',on)}
/* "Other decisions": the block of the alarm panel that confirms a decision tied to no proposal (twActionsHTML); drawn on a run only */
function lyOtherDecisions(){return !!(TW.run&&TW.ready)}
function lyShowOtherDecisions(){LYT.want='waits';openTab('alarm');requestAnimationFrame(function(){var s=$('tw-action'),d=s&&s.closest('details');if(!d)return;d.open=true;d.scrollIntoView({block:'center'})})}/* not 'start': the drawer's sticky head would cover it */
/* the inactive views take their short names when the row has no room for the long ones */
function lyFitTop(){var c=$('simctl');if(!LYT.on||!c)return;c.classList.remove('lyCompact');if(c.scrollWidth>c.clientWidth+1||$('simtl').clientWidth<LYTLMIN)c.classList.add('lyCompact');layTl()}
var LYTLMIN=300;/* the line keeps at least this much before the views shorten their names */
function lyTopInstall(){var ctl=$('simctl'),stops=$('simstops');
 [].forEach.call(stops.children,function(b,i){b.innerHTML='<b>'+(i+1)+'</b><span class="ly-wf">'+STOPN[i].replace(/<br>/g,' ')+'</span><span class="ly-ws">'+LYSHORT[i]+'</span>';
  b.title='Key '+(i+1)+': '+STOPN[i].replace(/<br>/g,' ')});
 var sep=document.createElement('span');sep.className='ly-sep';stops.after(sep);
 var w=document.createElement('div');w.id='ly-morew';
 w.innerHTML='<button class="btn" id="ly-more" type="button" aria-haspopup="true" aria-expanded="false" aria-controls="ly-morebox">More <span aria-hidden="true">▾</span></button>'+
  '<div id="ly-morebox" role="group" aria-label="More"><div class="ly-mb"></div><hr><div class="ly-mb"></div><hr><div class="ly-mb"></div></div>';
 ctl.appendChild(w);
 var box=$('ly-morebox'),sec=box.querySelectorAll('.ly-mb');
 sec[0].appendChild($('twin-tools'));/* the label, As of and Jump (to the clock's box in L2b), Refresh records, the helper link, the run's name, the status, the farm note */
 sec[1].appendChild($('simasmb'));sec[1].appendChild($('simwordb'));
 var od=document.createElement('button');od.className='btn';od.id='ly-more-decisions';od.type='button';od.textContent='Other decisions';sec[1].appendChild(od);
 sec[2].appendChild($('simtag'));
 if(!TW.run)$('twin-db').textContent='History: published records';
 $('ly-more').onclick=function(){lyMore(!lyMoreOpen())};
 od.onclick=lyShowOtherDecisions;
 box.addEventListener('click',function(e){if(e.target.closest('#simasmb,#simwordb,#ly-more-decisions,#twin-helper-link'))lyMore(false)});
 lyClockInstall();lyBarInstall();lyStripInstall();lySheetInstall();lySectionsInstall();lyReaderInstall();lyApproveInstall();lyFarInstall();
 /* the page's key handler lets keys typed in a field through: Esc in a box closes it here */
 ctl.addEventListener('keydown',function(e){var o=lyPopAny();if(e.key==='Escape'&&o){lyPop(o,false);$(LYPOPS[o][0]).focus()}});
 window.addEventListener('pointerdown',function(e){var o=lyPopAny();if(!o)return;var p=LYPOPS[o];
  if(!(e.target.closest&&e.target.closest('#'+p[0]+',#'+p[1])))lyPop(o,false)},true);
 window.addEventListener('resize',lyFitTop);
 lyFitTop()}
/* part c (L2b): one speed chip, the slider as a thin line, the clock as a button with its box "Go to a date and hour", and the
   place of the notes by the clock (#ly-clocknote, where twin-agents.js mounts "the clock waits" and its banner) */
function lyClockInstall(){var ctl=$('simctl'),spd=$('simspd'),tl=$('simtl');
 var sw=document.createElement('div');sw.id='ly-speedw';
 sw.innerHTML='<button class="btn" id="ly-speed" type="button" aria-haspopup="true" aria-expanded="false" aria-controls="ly-speedbox" title="Speed of Play"></button><div id="ly-speedbox" role="group" aria-label="Speed of Play"></div>';
 spd.before(sw);$('ly-speedbox').appendChild(spd);
 var cw=document.createElement('div');cw.id='ly-clockw';
 cw.innerHTML='<button class="btn" id="ly-clock" type="button" aria-haspopup="dialog" aria-expanded="false" aria-controls="ly-clockbox" title="Go to a date and hour"><span id="ly-clockt"></span><span class="ly-car" aria-hidden="true">▾</span></button>'+
  '<div id="ly-clockpop"><div id="ly-clockbox" role="dialog" aria-label="Go to a date and hour"><h4>Go to a date and hour</h4><div class="ly-cbrow"></div></div><div id="ly-clocknote"></div></div>';
 tl.appendChild(cw);/* on the line's right end, above it, as in the sample */
 var row=cw.querySelector('.ly-cbrow'),jump=$('twin-jump');row.appendChild(jump.closest('label')||jump);row.appendChild($('twin-go'));
 $('ly-speed').onclick=function(){lyPop('speed',!lyPopOpen('speed'))};
 spd.addEventListener('click',function(e){if(e.target.closest('button')){lyPop('speed',false);lySpeedSync()}});
 $('ly-clock').onclick=function(){lyPop('clock',!lyPopOpen('clock'));if(lyPopOpen('clock'))jump.focus()};
 /* Jump keeps its own handler (set by twInstallControls, so it runs first); a time it accepts closes the box */
 $('twin-go').addEventListener('click',function(){if(jump.value&&jump.checkValidity()&&!(window.TWA&&TWA.running&&TWA.running()))lyPop('clock',false)});/* while an agent reads (a look back only) the box stays open for the next date */
 $('simsl').addEventListener('input',lySliderPast);
 lySpeedSync();lyRowSync()}
/* the chip says the selected speed in today's words; while an agent reads, lockClock switches the speed buttons off: so is the chip, with their reason */
function lySpeedSync(){var k=$('ly-speed');if(!k)return;var bs=[].slice.call($('simspd').children),sel=bs.filter(function(b){return b.classList.contains('sel')})[0],
  off=bs.length>0&&bs.every(function(b){return b.disabled}),txt=sel?sel.textContent:'',ti=off?(bs[0].title||'The speed cannot be changed now.'):'Speed of Play';
 if(k.textContent!==txt){k.textContent=txt;if($('ly-clockt'))lyFitTop()}if(k.disabled!==off)k.disabled=off;if(k.title!==ti)k.title=ti;if(off&&lyPopOpen('speed'))lyPop('speed',false)}
function lySliderPast(){var sl=$('simsl'),p=(Math.max(0,Math.min(1,(+sl.value-(+sl.min))/((+sl.max-(+sl.min))||1)))*100).toFixed(2)+'%';if(sl.style.getPropertyValue('--lyp')!==p)sl.style.setProperty('--lyp',p)}
/* on every pass of text: the clock button says the clock shown (the words of #sid without its day number), the chip its speed, the line its past part;
   the marks keep their whole words in a title (their labels are not drawn on the thin line) */
function lyRowSync(){var c=$('ly-clockt');if(!c)return;var s=sidEl.textContent.replace(/^Day [^·]*·\s*/,'');if(c.textContent!==s){var refit=c.textContent.length!==s.length;c.textContent=s;if(refit)lyFitTop()}
 lySpeedSync();lySliderPast();
 [].forEach.call($('simtl').querySelectorAll('.mk'),function(e){var f=e.getAttribute('data-full')||e.textContent;if(f&&!e.title)e.title=f});lyMarkSync()}
/* part d (L2c): the bottom line. From the left: the day and hour (#sid), the sentence fitted (#ly-said; #ct keeps the whole sentence,
   hidden, for the checks), the chip (#ly-chip; red on a fault of the server), the four marks (#ly-marks: today's spans of #tw-legend, moved).
   Only the sentence gives way: whole, else its first whole clause that fits, else nothing; never cut with dots. */
var LYBAR={key:'',cv:null};
function lyBarInstall(){var cap=$('cap'),ct=$('ct');
 var said=document.createElement('span');said.id='ly-said';ct.after(said);
 var chip=document.createElement('button');chip.id='ly-chip';chip.type='button';said.after(chip);
 var mk=document.createElement('span');mk.id='ly-marks';mk.innerHTML='<span class="ly-who">Who speaks:</span>';chip.after(mk);
 [].slice.call($('tw-legend').children).forEach(function(e){mk.appendChild(e)});
 chip.onclick=function(){LYT.open('found',chip)};
 window.addEventListener('resize',lyBarSync);
 lyBarSync()}
/* the chip: the model's words; on a fault the status's first sentence (the whole status in its title) */
function lyChipSync(){var c=$('ly-chip');if(!c)return;var m=LYT.model(),st=LYT.st.text,f=m.fault,
  t=f?(st.split(/(?<=\.)\s/)[0]||st):(m.chip||'Synthetic records'),ti=f?st:'What was found: '+(m.chip||'Synthetic records');
 if(c.textContent!==t)c.textContent=t;if(c.title!==ti)c.title=ti;c.classList.toggle('ly-fault',!!f)}
/* the longest beginning of the sentence that ends a whole clause (". ", "; ", " · ", ", " outside brackets) and fits */
function lyClauses(s){var out=[],re=/(\.)\s|;\s|\s·\s|,\s/g,m;while((m=re.exec(s))){if(/^(first lab test|presumptive|confirmed by the lab)\b/.test(s.slice(m.index+m[0].length)))continue;/* L6b: a result is never cut from its stage */var p=s.slice(0,m.index+(m[1]?1:0)),o=(p.match(/\(/g)||[]).length,c=(p.match(/\)/g)||[]).length;if(o===c&&p.trim()&&!/^\d{1,2} [A-Z][a-z]{2} \d\d:\d\d\.$/.test(p))out.push(p)}return out}/* a time alone ("3 Nov 15:00.") says nothing the clock does not */
function lyTextW(el,txt){var cv=LYBAR.cv||(LYBAR.cv=document.createElement('canvas')),x=cv.getContext('2d'),cs=getComputedStyle(el);
 x.font=cs.fontStyle+' '+cs.fontWeight+' '+cs.fontSize+' '+cs.fontFamily;return Math.ceil(x.measureText(txt).width)+2}
function lyBarSync(){var said=$('ly-said');if(!LYT.on||!said)return;lyChipSync();
 var cap=$('cap'),full=($('ct').textContent||'').trim(),W=cap.clientWidth,key=full+'|'+W+'|'+$('ly-chip').textContent+'|'+innerWidth;if(key===LYBAR.key)return;LYBAR.key=key;
 var cs=getComputedStyle(cap),gap=parseFloat(cs.columnGap)||0,
  room=W-parseFloat(cs.paddingLeft)-parseFloat(cs.paddingRight)-sidEl.offsetWidth-$('ly-chip').offsetWidth-$('ly-marks').offsetWidth-3*gap-4,
  pick='';
 if(full&&lyTextW(said,full)<=room)pick=full;else{var cl=lyClauses(full);for(var i=cl.length-1;i>=0;i--)if(lyTextW(said,cl[i])<=room){pick=cl[i];break}}
 if(said.textContent!==pick)said.textContent=pick;said.hidden=!pick;if(said.title!==full)said.title=full}
var lyText0=text;text=function(t,s){lyText0.apply(this,arguments);if(LYT.on){lyRowSync();lyBarSync()}};
/* a fault can come between two passes of text: the chip follows the status at once */
var lyStatus1=twStatus;twStatus=function(){var r=lyStatus1.apply(this,arguments);if(LYT.on&&$('ly-chip')){LYBAR.key='';lyBarSync()}return r};
/* part e (L3): the strip under the top row, only while a case is open at the clock shown (three tiles and Notices, Ask) or a
   laboratory e-mail waits (one tile). Every figure from LYT.model(). Built as a string on every pass of text, written only when it
   changed (trap 2); then each line takes its long or its short words by measure (never dots). */
var LYSTRIP={h:null};
function lyN(n,one,many){return fmt(n)+' '+(n===1?one:many)}
function lyFig(n,words){return n==null?words+' reading…':'<b>'+fmt(n)+'</b> '+words}/* a figure not read yet is never 0 */
function lyMk(k){var w={rule:['=','= Calculated by rule'],proposal:['?','? Proposed by rule'],agent:['~','~ Proposed by an agent'],person:['!','! Decided by a person']}[k];
 return '<span class="tw-mark '+k+' ly-mks" title="'+w[1]+'" aria-label="'+w[1]+'">'+w[0]+'</span>'}
function lyAlt(){var a=[].slice.call(arguments).filter(function(x,i,all){return x!=null&&all.indexOf(x)===i});/* the alternatives, longest first: the first that fits is shown */
 return a.map(function(x,i){return '<span class="ly-t ly-alt'+(i?'':' ly-on')+'">'+x+'</span>'}).join('')}
function lyTile(id,name,label,cls,body,title){return '<button type="button" id="'+id+'" class="ly-tile'+(cls?' '+cls:'')+'" data-ly-open="'+name+'" aria-pressed="false" title="'+esc(title)+'">'+
 '<span class="ly-lbl">'+esc(label)+'<span class="ly-arr" aria-hidden="true"></span></span>'+body+'</button>'}
function lyStripHTML(m){
 if(m.state==='mail'){var n=m.mail.waiting;
  return lyTile('ly-tile-mail','found','Laboratory e-mail','ly-cta ly-wide',
   '<span class="ly-line"><span class="ly-t ly-strong">Laboratory e-mail waiting: '+fmt(n)+'</span></span>'+
   '<span class="ly-line ly-mut">'+lyAlt('An e-mail is not a lab result until a person has confirmed which sample it is about.','Not a lab result until a person confirms its sample.')+'</span>'+
   lySlot('mail',{caseId:m.caseId,where:'strip'},'span'),
   'Laboratory e-mail waiting: '+n+'. An e-mail is not a lab result until a person has confirmed which sample it is about.')}
 if(m.state!=='case')return '';
 var f=m.found,far=m.far,w=m.waits,h='';
 /* 1. what was found: a lab record, not a calculation (no "=") */
 h+=lyTile('ly-tile-found','found','What was found'+(m.moreCases>0&&f&&f.sample?' · '+f.sample:''),'',
  '<span class="ly-line"><span class="ly-src">Lab record</span>'+(f?lyAlt('<b>'+esc(f.text)+'</b>','<b>'+esc(f.short)+'</b>'):'<span class="ly-t">Reading the lab record…</span>')+'</span>'+
  '<span class="ly-line ly-mut"><span class="ly-t">'+esc(f?f.sure:'')+'</span></span>',f?f.text+'\n'+f.sure:'What was found');
 /* 2. how far: the rule's counts, the notice's packs and customers, one bar in three parts */
 if(far){var groups=['affected','uncertain','suspect'].filter(function(g){return far[g]>0}).map(function(g){return fmt(far[g])+' '+g}).join(', ');
  var tail=' · '+lyFig(far.packs,'packs')+' · '+(far.customers==null?'customers reading…':'<b>'+fmt(far.customers)+'</b> '+(far.customers===1?'customer':'customers'));
  var parts=[['ly-seg-store',far.held,'held in our store','held'],['ly-seg-truck',far.trucks,'on our trucks','on trucks'],['ly-seg-cust',far.atCustomers,'at customers','at customers']],
   known=parts.every(function(p){return p[1]!=null}),tot=known?parts.reduce(function(a,p){return a+p[1]},0):0;
  function leg(i){return parts.map(function(p){return '<span><i class="'+p[0]+'"></i>'+lyFig(p[1],p[i])+'</span>'}).join('')}
  h+=lyTile('ly-tile-far','far','How far','',
   '<span class="ly-line">'+lyMk('rule')+lyAlt('<b>'+fmt(far.lots)+'</b> '+(far.lots===1?'lot':'lots')+(groups?': '+groups:'')+tail,'<b>'+fmt(far.lots)+'</b> '+(far.lots===1?'lot':'lots')+tail)+'</span>'+
   '<span class="ly-bar" role="img" aria-label="Where the packs are">'+(known&&tot>0?parts.filter(function(p){return p[1]>0}).map(function(p){return '<span class="'+p[0]+'" style="flex:'+Math.max(1.5,100*p[1]/tot).toFixed(2)+' 1 0"></span>'}).join(''):'')+'</span>'+
   '<span class="ly-line ly-leg">'+lyAlt(leg(2),leg(3))+'</span>','How far');
 }else h+=lyTile('ly-tile-far','far','How far','','<span class="ly-line"><span class="ly-t">Reading the scope…</span></span>','How far');
 /* 3. waits for you: the call to action; its third line is the Supervisor's place "status" (task L4c) */
 var pr=w?(w.proposals?fmt(w.proposals)+' proposed '+(w.proposals===1?'action':'actions')+' in '+lyN(w.kinds,'kind','kinds'):'No proposed action waits'):'Reading the proposals…';
 h+=lyTile('ly-tile-waits','waits','Waits for you','ly-cta',
  '<span class="ly-line">'+lyMk('proposal')+'<span class="ly-t"><b>'+esc(pr)+'</b></span></span>'+
  (w&&w.line?'<span class="ly-line">'+lyMk('person')+(w.signedBy?lyAlt('<b>'+esc(w.line)+'</b>','<b>'+esc('Signed: '+w.signedBy.step+' by '+w.signedBy.name)+'</b>','<b>'+esc('Scope signed: '+w.signedBy.step)+'</b>'):'<span class="ly-t"><b>'+esc(w.line)+'</b></span>')+'</span>':'<span class="ly-line"></span>')+
  '<span class="ly-line ly-slotrow" id="ly-slot-status">'+lySlotAnswer('status',{caseId:m.caseId,where:'tile'})+'</span>',pr+(w&&w.line?'\n'+w.line:''));
 /* the fourth cell: the two small buttons; another case open at this clock is named */
 h+='<div class="ly-small"><button type="button" id="ly-b-notices" class="ly-sb" data-ly-open="notices" aria-pressed="false">Notices<span class="ly-arr" aria-hidden="true"></span></button>'+
  '<button type="button" id="ly-b-ask" class="ly-sb" data-ly-open="ask" aria-pressed="false">Ask<span class="ly-arr" aria-hidden="true"></span></button>'+
  (m.moreCases>0?'<span id="ly-morecases">'+lyN(m.moreCases,'more case open','more cases open')+'</span>':'')+'</div>';
 return h}
/* each line shows the first of its alternatives (longest first) that fits */
function lyStripFit(){var s=$('ly-strip');if(!s)return;[].forEach.call(s.querySelectorAll('.ly-line'),function(l){var a=l.querySelectorAll('.ly-alt');if(a.length<2)return;
 for(var i=0;i<a.length;i++){for(var k=0;k<a.length;k++)a[k].classList.toggle('ly-on',k===i);if(l.scrollWidth<=l.clientWidth+1)break}})}
function lyStripSync(){var s=$('ly-strip');if(!s)return;var h=lyStripHTML(LYT.model());if(h===LYSTRIP.h)return;LYSTRIP.h=h;
 s.innerHTML=h;s.hidden=!h;s.classList.toggle('ly-one',/id="ly-tile-mail"/.test(h));lyStripFit();lyPressSync();lySlotMounted(s)}
function lyStripInstall(){var s=document.createElement('div');s.id='ly-strip';s.setAttribute('role','group');s.setAttribute('aria-label','The brief');s.hidden=true;
 stage.parentNode.insertBefore(s,stage);
 s.addEventListener('click',function(e){var b=e.target.closest('[data-ly-open]');if(!b)return;var n=b.getAttribute('data-ly-open');if(LYT.sheet===n)LYT.close();else LYT.open(n,b)});/* a second click on the pressed tile closes */
 window.addEventListener('resize',lyStripFit)}
var lyText1=text;text=function(t,s){lyText1.apply(this,arguments);if(LYT.on){lyStripSync();lyPanelSettle()}};
/* part f (L4a): the sheet's shell. #simdrawer stays the element (360 px, its own scroll); it gets a title and a Close; its tab row is
   hidden, not removed. Every way the drawer opens goes through openTab and every way it closes through closeDrawer (the tab row,
   twin-decisions.js's links that click a tab, Follow a lot and its grid, a lot picked anywhere, the address, the alarm and notice
   buttons, today's Close): both are wrapped here, so LYT.sheet, the pressed tile and the title follow the drawer. */
var LYSHEET={found:['alarm','What was found'],far:['alarm','How far'],waits:['alarm','Waits for you'],notices:['not','Notices'],ask:['ask','Ask'],lot:['lot','Follow a lot']};
var LYTAB={not:'notices',ask:'ask',lot:'lot'};
LYT.sheet='';LYT.want='';LYT.opener='';LYT.panelPending=false;LYT.scrolls={};LYT.backFar=false;
/* the name of the alarm pane when code (or ?panel=alarm) asks for it: "waits" while a case is open at the clock shown, else "found" */
function lyAlarmName(){return LYT.model().state==='case'?'waits':'found'}
LYT.open=function(name,from){if(!LYSHEET[name])return;LYT.want=name;LYT.opener=from&&from.id?from.id:'';var was=LYT.sheet;openTab(LYSHEET[name][0]);
 if(was!==name&&name!=='lot')drw.scrollTop=LYT.scrolls[name]||0;/* each sheet where it was left; the first time at its top (a followed lot: follow() scrolls) */
 if(from){var t=$('ly-sheet-title');if(t)t.focus({preventScroll:true})}};
LYT.close=function(){if(drw.classList.contains('on'))closeDrawer();else lySheetSet('')};
/* trap 1: where Space and Enter belong to the focused element (the page's key handler asks this); later tasks add to the list */
var LYKEYLOCAL=['#ly-strip .ly-tile','#ly-strip .ly-sb','#simdrawer','#ly-morebox','#ly-speedbox','#ly-clockbox','#ly-more','#ly-speed','#ly-clock','#ly-chip'];
function lyKeyLocal(el){return !!(el&&el.closest&&el.closest(LYKEYLOCAL.join(',')))}
LYT.keyLocal=lyKeyLocal;
function lySheetSet(name){if(LYT.sheet&&LYT.sheet!==name&&drw.classList.contains('on'))LYT.scrolls[LYT.sheet]=drw.scrollTop;LYT.sheet=name;if(name)drw.setAttribute('data-ly-sheet',name);else drw.removeAttribute('data-ly-sheet');
 var t=$('ly-sheet-title');if(t)t.textContent=name?LYSHEET[name][1]:'';lyPressSync()}
function lyPressSync(){[].forEach.call(document.querySelectorAll('#ly-strip [data-ly-open]'),function(b){var on=String(!!LYT.sheet&&b.getAttribute('data-ly-open')===LYT.sheet);if(b.getAttribute('aria-pressed')!==on)b.setAttribute('aria-pressed',on)});
 var f=$('simfolb');if(f&&LYT.on)f.setAttribute('aria-pressed',String(LYT.sheet==='lot'))}
var lyOpenTab0=openTab;openTab=function(tab){var r=lyOpenTab0.apply(this,arguments);if(!LYT.on)return r;
 var w=LYT.want;LYT.want='';var name=w&&LYSHEET[w]&&LYSHEET[w][0]===tab?w:LYTAB[tab]||
  (LYT.sheet&&LYSHEET[LYT.sheet][0]==='alarm'?LYT.sheet:TW.ready?lyAlarmName():(LYT.panelPending=true,'found'));/* before the first read the state is not known */
 var prev=LYT.sheet;lySheetSet(name);
 /* a lot followed from "How far" has its way back */
 if(name==='lot')lyBack(prev==='far'||(prev==='lot'&&LYT.backFar));else lyBack(false);
 return r};
function lyBack(on){LYT.backFar=!!on;var b=$('ly-back');if(b)b.hidden=!on}
var lyCloseDrawer0=closeDrawer;closeDrawer=function(){if(LYT.on&&LYT.sheet)LYT.scrolls[LYT.sheet]=drw.scrollTop;/* before the drawer hides */
 var r=lyCloseDrawer0.apply(this,arguments);if(!LYT.on)return r;lyBack(false);
 var o=LYT.opener;LYT.opener='';LYT.panelPending=false;lySheetSet('');if(o&&$(o))$(o).focus({preventScroll:true});return r};
/* ?panel=alarm before the first read: once the model has a state, the sheet takes its name (once; a person who closed it meanwhile keeps it closed) */
function lyPanelSettle(){if(!LYT.panelPending||!TW.ready)return;LYT.panelPending=false;if(LYT.sheet&&LYSHEET[LYT.sheet][0]==='alarm')lySheetSet(lyAlarmName())}
function lySheetInstall(){var hd=drw.querySelector('.simdh');if(!hd)return;var d=document.createElement('div');d.id='ly-sheethd';
 d.innerHTML='<h2 id="ly-sheet-title" tabindex="-1"></h2><button type="button" class="btn" id="ly-sheet-close">Close</button>';hd.insertBefore(d,hd.firstChild);
 $('ly-sheet-close').onclick=function(){LYT.close()}}
/* part g (L4b): "What was found" and "How far" each show their part of today's alarm pane, built by today's functions; "Waits for you"
   keeps the rest (task L4c rebuilds it). #simpA stays the container. The elements today's code writes by id (the lots and the grid,
   the shares, the customers, without narrowing, "comes from", what has happened) are MOVED into the sheet that holds them; the one
   string today's text writes into #simasel (twScopeHTML) is split: under the flag it builds only the rule's part (counts, the lists,
   the notes, the trace of affected lots), and the e-mails, the cases with their holds, the agents, "Your decisions" and the proposals
   are built here, by today's builders, into "found" and "waits", each written only when its string changed (trap 2). */
var LYSPLIT=0;/* 1: twScopeHTML builds the rule's part only; 2: the cases without the e-mails and the agents (for "waits") */
var lyG1Inbox0=g1InboxHTML;g1InboxHTML=function(){return LYSPLIT?'':lyG1Inbox0.apply(this,arguments)};
var lyActions0=twActionsHTML;twActionsHTML=function(){return LYSPLIT===1?'':lyActions0.apply(this,arguments)};
var lyCases0=twCasesHTML;twCasesHTML=function(){return LYSPLIT===1?'':lyCases0.apply(this,arguments)};
var lyAgents0=twAgentsHTML;twAgentsHTML=function(){return LYSPLIT===2?'':lyAgents0.apply(this,arguments)};
var lyScope0=twScopeHTML;twScopeHTML=function(){if(!LYT.on)return lyScope0.apply(this,arguments);LYSPLIT=1;try{return lyScope0.apply(this,arguments)}finally{LYSPLIT=0}};
var LYSEC={found:'',waits:'',planned:'',fhead:'',fhist:''};
function lySectionsInstall(){var A=$('simpA');if(!A)return;
 function sec(id){var e=document.createElement('div');e.id=id;e.className='ly-s';A.appendChild(e);return e}
 var sf=sec('ly-s-found'),sa=sec('ly-s-far'),sw=sec('ly-s-waits');
 /* found: (the pane's title, hidden: the sheet's title says it) "comes from" (s6Dom puts #s6door after the title), what has happened, the e-mails and the agents */
 sf.appendChild($('simahd'));if($('s6door'))sf.appendChild($('s6door'));sf.appendChild($('simalog').closest('section'));
 var fh=document.createElement('div');fh.id='ly-found-head';sf.insertBefore(fh,$('simalog').closest('section'));/* L6a: beside today's #s6door and #simalog, which keep their text (hidden) */
 $('simalog').closest('section').classList.add('ly-hist-sec');var hi=document.createElement('div');hi.id='ly-history';$('simalog').after(hi);
 var fm=document.createElement('div');fm.id='ly-found-more';sf.appendChild(fm);
 /* far: the lots (the grid, the shares #s6cnt, the rule's list in #simasel), the customers (#s6call, #s6cold, #s6road, #s6bal), without narrowing (#s6blank) */
 sa.appendChild($('simagrid').closest('section'));['simasecD','simasecCall','simasecClock','simasecBlank','s6blank'].forEach(function(id){if($(id))sa.appendChild($(id))});
 var wb=document.createElement('div');wb.id='ly-waits-body';sw.appendChild(wb);
 /* the way back from a lot followed from "How far" */
 var bk=document.createElement('p');bk.id='ly-back';bk.hidden=true;bk.innerHTML='<button type="button" class="btn">‹ Back to How far</button>';$('simpL').insertBefore(bk,$('simpL').firstChild);
 bk.querySelector('button').onclick=function(){if(LYT.farPin!=null)LYT.scrolls.far=LYT.farPin;LYT.open('far',{id:''})}}
function lySectionsSync(){var fm=$('ly-found-more'),wb=$('ly-waits-body');if(!fm||!TW.ready)return;var f='',w='',cs=TW.cases||[],m=LYT.model(),cid=m.caseId;
 if(TW.run){f+=lySlot('mail',{caseId:cid,where:'sheet'})+((G1.inbox||[]).length?lyG1Inbox0():'');/* the place "mail", then the e-mails; with none, nothing */
  cs.forEach(function(c){f+=(cs.length>1?'<h4 class="ly-caseh">Case '+esc(c.case_id)+'</h4>':'')+lyAgentsLinesHTML(c.case_id)});/* L6c: one line per agent; the full text in the reader */
  w=lyWaitsHTML(cs,cid)}
 else if(TW.scope)f+='<p>This reference file is read-only. No hold is placed here.</p>';/* the history with an alarm: no case, so in "found" */
 lyFoundSync();var ch=false;if(f!==LYSEC.found){LYSEC.found=f;fm.innerHTML=f;ch=true;lySlotMounted(fm)}lyAgentCut(fm);lyReaderSync();lyFarSync();if(w!==LYSEC.waits){LYSEC.waits=w;wb.innerHTML=w;ch=true;lySlotMounted(wb)}lyKindsSync();/* the ticks, the open lists and Approve's count: after a write, and on every pass (it writes only a difference) */
 var np=TW.run?lySlot('planned',{caseId:cid,where:'sheet'}):'',nt=$('ly-notices-top');if(nt&&np!==LYSEC.planned){LYSEC.planned=np;nt.innerHTML=np;lySlotMounted(nt)}
 if(ch&&window.TWD)TWD.mounted()}/* what a person typed in Your decisions is put back, as after today's write of the panel */
/* "Waits for you": [sup-head] · the rule's proposals (#ly-kinds; their grouping by kind is task L5a) · [steps] · "Your decisions" once ·
   [after-sign] · the holds of the case and the recorded decisions · Other decisions · [docs] · [log]. The parts of today's
   twActionsHTML are taken at its fixed headings (recorded decisions, proposed actions, other decisions); the holds are today's lines of twCasesHTML. */
function lyWaitsHTML(cs,cid){var a=lyActions0(),i1=a.indexOf('<h4>Proposed actions</h4>'),i2=a.indexOf('<details><summary>Other decisions</summary>');
 var other=i2>=0?a.slice(i2):a,ctx={caseId:cid,where:'sheet'},kinds=lyKinds();/* L5a: the proposals by kind (lyKindsHTML) and the recorded decisions by lyDecisionLine replace today's cards and lines */
 var pl=lySlotAnswer('planned',ctx),h=lySlot('sup-head',ctx)+(pl?'<p class="ly-planned-link"><a href="#" data-ly-go="notices">Planned actions: see Notices</a></p>':'');
 if(!cs.length)h+='<p>No case at this clock.</p>';
 if(cs.length||kinds.length)h+='<h4>Proposed by the rule at the alarm</h4><p class="ly-kinds-note">Nothing below writes to a system until a person confirms.</p>'+(kinds.length&&TW.cursor&&TW.as_of&&TW.as_of<TW.cursor?'<p class="ly-kinds-back" role="status">'+esc(lyActWhy())+'</p>':'')+'<div id="ly-kinds">'+lyKindsHTML(kinds)+'</div>';
 var decided=lyDecidedHTML();
 var steps=!!LYSLOTS.steps;h+=lySlot('steps',ctx);/* the contract: today's "Your decisions" only until a script registers the place "steps" */
 cs.forEach(function(c){h+=(!steps&&window.TWD?TWD.blockHTML(c):'')+(c.case_id===cid?lySlot('after-sign',ctx):'')});/* "Your decisions": its five steps and its signature, once */
 cs.forEach(function(c){h+='<section class="twin-case ly-holds">'+(cs.length>1?'<h4>Case '+esc(c.case_id)+'</h4>':'')+lyHoldsHTML(c)+'</section>'});
 return h+decided+other+lySlot('docs',ctx)+lySlot('log',ctx)}
/* the holds of a case: the same lines as today's twCasesHTML */
function lyHoldsHTML(c){var holds=c.holds||[];
 return '<p><span class="tw-mark rule">= Calculated by rule</span> Own stock is held at once. Each lot below shows whether a person has confirmed or released it.</p>'+
  (holds.length?'<p>'+holds.length+' lots have a hold record in the mock stock system.</p><details><summary>Held lots and recorded packs</summary>'+
   holds.map(function(h){return '<p>'+esc(h.lot_id)+' · '+esc(h.packs)+' packs · '+esc(h.status)+' · '+esc(h.confirmation)+' · '+esc(twTime(h.t_recorded))+'</p>'}).join('')+'</details>':
   '<p>No eligible cold-store stock is recorded at this clock.</p>')+
  '<p class="sub">Held and blocked stock stays here. Production runs until a person confirms a stop. No notice is sent.</p>'}
var lyText2=text;text=function(t,s){lyText2.apply(this,arguments);if(LYT.on)lySectionsSync()};
/* part h (L4c): the places the layout gives to the Supervisor (TWIN.slot) and the reader (TWIN.lib.reader).
   A script registers fn(ctx) for a place; the page calls it when it builds that part, puts the answer in <div id="ly-slot-NAME">
   (the place "check": <div class="ly-slot-check" data-run="...">), counts it in the part's "has it changed" test, and after writing
   calls mounted(name, element). '' draws nothing. A function that throws draws nothing, with one console.warn per place.
   TWIN.slot exists without the flag too (nothing is drawn then). twin-agents.js and twin-decisions.js load before TWIN exists:
   they register later (on DOMContentLoaded), or push [name, fn, mounted] to window.TWIN_SLOTS before, which is read here. */
var LYSLOTS={},LYSLOTNAMES=['status','sup-head','mail','steps','after-sign','log','docs','planned','check'],LYSLOTWARN={};
TW.slot=function(name,fn,mounted){if(LYSLOTNAMES.indexOf(name)<0){console.warn('TWIN.slot: no place named '+name);return false}
 if(typeof fn!=='function'){delete LYSLOTS[name];TW.lib.redraw();return true}/* the page no longer redraws every frame (#88 A): say it */LYSLOTS[name]={fn:fn,mounted:typeof mounted==='function'?mounted:null};TW.lib.redraw();return true};
(window.TWIN_SLOTS||[]).forEach(function(a){TW.slot(a[0],a[1],a[2])});window.TWIN_SLOTS={push:function(a){TW.slot(a[0],a[1],a[2])}};
function lySlotAnswer(name,ctx){var s=LYSLOTS[name];if(!LYT.on||!s)return '';
 try{var h=s.fn(ctx);return typeof h==='string'?h:''}catch(e){if(!LYSLOTWARN[name]){LYSLOTWARN[name]=1;console.warn('TWIN.slot '+name+': '+e)}return ''}}
/* ids stay single: the place "mail" is drawn twice (the sheet and the strip's tile): the strip's is #ly-slot-mail-strip */
function lySlot(name,ctx,tag,run){var h=lySlotAnswer(name,ctx);if(!h)return '';tag=tag||'div';
 return name==='check'?'<'+tag+' class="ly-slot-check" data-run="'+esc(run)+'">'+h+'</'+tag+'>':'<'+tag+' id="ly-slot-'+name+(name==='mail'&&ctx&&ctx.where==='strip'?'-strip':'')+'" class="ly-slot">'+h+'</'+tag+'>'}
/* after a part was written: each registered place in it is told, once per write */
function lySlotMounted(root){LYSLOTNAMES.forEach(function(n){var s=LYSLOTS[n];if(!s||!s.mounted)return;
 [].forEach.call(root.querySelectorAll(n==='check'?'.ly-slot-check':n==='mail'?'#ly-slot-mail,#ly-slot-mail-strip':'#ly-slot-'+n),function(el){try{s.mounted(n,el)}catch(e){if(!LYSLOTWARN['m'+n]){LYSLOTWARN['m'+n]=1;console.warn('TWIN.slot '+n+' (mounted): '+e)}}})})}
/* the reader: an agent's full text, later a document of the procedure; over the map, left of the sheet, as high as the map, at most
   720 px wide; the map does not move. The html is the CALLER's: trusted page code that escapes every text from the records or a
   document before it builds it (TWIN.lib.esc). The title is set as text. Without the flag it does nothing and answers false. */
TW.lib.reader=function(o){var r=$('ly-reader');if(!LYT.on||!r)return false;
 if(!o){if(!r.hidden){r.hidden=true;$('ly-reader-body').innerHTML='';var b=LYT.readerFrom;LYT.readerFrom=null;if(b&&document.contains(b))b.focus({preventScroll:true})}return true}
 LYT.readerFrom=document.activeElement&&document.activeElement!==document.body?document.activeElement:null;
 $('ly-reader-title').textContent=String(o.title||'');$('ly-reader-body').innerHTML=String(o.html||'');$('ly-reader-body').scrollTop=0;r.hidden=false;$('ly-reader-close').focus({preventScroll:true});return true};
function lyReaderInstall(){var r=document.createElement('section');r.id='ly-reader';r.hidden=true;r.setAttribute('role','dialog');r.setAttribute('aria-labelledby','ly-reader-title');
 r.innerHTML='<div id="ly-reader-hd"><h2 id="ly-reader-title"></h2><button type="button" class="btn" id="ly-reader-close">Close</button></div><div id="ly-reader-body"></div>';
 stage.appendChild(r);$('ly-reader-close').onclick=function(){TW.lib.reader(null)};
 var top=document.createElement('div');top.id='ly-notices-top';$('simpN').parentNode.insertBefore(top,$('simpN'));/* the place "planned", above the notice's drafts */
 document.addEventListener('click',function(e){var a=e.target.closest&&e.target.closest('[data-ly-go]');if(a){e.preventDefault();LYT.open(a.getAttribute('data-ly-go'),a)}})}
LYKEYLOCAL.push('#ly-reader');
/* part i (L5a): "Waits for you": the rule's proposals, one line per kind (#ly-kinds), each with its targets behind a click (a tick per
   target, all ticked at first: the owner's answer 1) and one Approve; and a recorded decision's line, lyDecisionLine (TWIN.lib.decisionLine).
   Generic: the kinds are the actions of the open rows of the read `proposals`; a kind the page does not know reads by twActionLabel and
   works like the others. Every figure comes from a read the page already has: proposals, scope (groups), cases (holds), notice (S6.n.lots:
   line, state, packs in our store, product), plant (twPlant.equipment: the machine of a line). A figure that is not there is left out.
   Trap 2: the strings hold no state. The ticks and the open lists live in LYK (keyed by proposal id, by list) and are put on the elements
   after every write, on every pass and on every click (lyKindsSync), so a rewrite of the sheet or a step of the clock keeps them. */
var LYK={tick:{},open:{}};/* tick[proposal_id]=false: unticked by a person (absent: ticked); open[key]=true: that list is shown */
var LYKORDER=['start-investigation','stop','confirm-hold','swab','block'];/* the sample's order; kinds the page does not know come last, in the read's order */
function lyUniq(a){return a.filter(function(x,i){return a.indexOf(x)===i})}
function lyAnd(a){return a.length<2?a.join(''):a.slice(0,-1).join(', ')+' and '+a[a.length-1]}
function lyCap(s){return s?s.charAt(0).toUpperCase()+s.slice(1):s}
function lyOpenRows(){return TW.run?(TW.proposals||[]).filter(function(p){return p&&!p.retired_at}):[]}
function lyKindRows(k){return lyOpenRows().filter(function(p){return String(p.action)===k})}
function lyKinds(){var by={},order=[],ids={};
 lyOpenRows().forEach(function(p){var k=String(p.action);if(!by[k]){by[k]=[];order.push(k)}by[k].push(p);ids[p.proposal_id]=1});
 order.sort(function(a,b){var x=LYKORDER.indexOf(a),y=LYKORDER.indexOf(b);return (x<0?99:x)-(y<0?99:y)});/* stable: unknown kinds keep the read's order */
 Object.keys(LYK.tick).forEach(function(id){if(!ids[id])delete LYK.tick[id]});/* a proposal gone from the read drops out */
 return order.map(function(k){return {kind:k,rows:by[k].slice().sort(function(a,b){return String(a.target).localeCompare(String(b.target))})}})}
/* what the page knows of a target, from its reads */
function lyNLot(id){var l=S6.n&&S6.n.lots||[];for(var i=0;i<l.length;i++)if(l[i].lot_id===id)return l[i];return null}
function lyGrp(id){var g=TW.scope&&TW.scope.groups&&TW.scope.groups[id];return g&&g.g&&g.g!=='clear'?g.g:null}
function lyOnLine(line){var at=TW.as_of||'';/* the machines of a line: the plant read's equipment master, the rows in force at the clock */
 return ((twPlant&&twPlant.equipment)||[]).filter(function(e){return e.line_id===line&&(!at||!e.valid_from||e.valid_from<=at)&&(!at||!e.valid_to||e.valid_to>at)}).map(function(e){return e.machine_id})}
function lyMachine(id){var m=/^(SL|GR)-(\d+)$/.exec(id||'');return m?(m[1]==='SL'?'slicer '+m[2]:'the grater of line '+m[2]):''}
function lyTarget(t){t=String(t==null?'':t);var m=/^LN-(\d+)$/.exec(t);
 if(m){var w=lyUniq(lyOnLine(t).map(function(x){return /^SL-/.test(x)?'slicer':/^GR-/.test(x)?'grater':''}).filter(Boolean));return 'line '+m[1]+(w.length?' ('+w.join(', ')+')':'')}
 m=/^HALL-([A-Z])$/.exec(t);if(m)return 'hall '+m[1];return lyMachine(t)||t}
function lyPackingOn(line){return S6.n&&S6.n.lots?S6.n.lots.filter(function(l){return l.line_id===line&&l.state==='packing'}).map(function(l){return l.lot_id}):null}/* null: the notice is not read */
function lyIsLot(t){return !!(lyGrp(t)||lyNLot(t)||(LIDX&&LIDX[t]!=null))}
function lyNoun(P){var t=P.map(function(p){return String(p.target)});
 return t.every(lyIsLot)?['lot','lots']:t.every(function(x){return /^LN-\d+$/.test(x)})?['line','lines']:t.every(function(x){return /^(SL|GR)-\d+$/.test(x)})?['machine','machines']:['target','targets']}
/* the words of a kind: its title (with the count in .ly-kind-n), its one sentence, the noun of its list, whether the read's shared reason is said in the line */
function lyKindText(K){var k=K.kind,P=K.rows,n=P.length,one=n===1,p0=P[0],reasons=lyUniq(P.map(function(p){return String(p.reason||'')})),same=reasons.length===1?reasons[0]:'',
  N='<span class="ly-kind-n" data-n="'+n+'">'+fmt(n)+'</span>',Nq='<span class="ly-kind-n" data-n="'+n+'"></span>',o={noun:lyNoun(P),s:[],sayWhy:one};
 var names=P.map(function(p){return lyTarget(p.target)});o.touch='';/* touch: what the kind touches, in one sentence (the box of task L5b says it for the ticked targets) */
 if(k==='start-investigation'){o.t=Nq+'Start the investigation';if(one)o.s.push('Case '+esc(p0.target)+'.');o.touch=(one?'Case ':'Cases ')+esc(lyAnd(P.map(function(p){return String(p.target)})))+'.'}
 else if(k==='stop'){o.t=Nq+'Stop production: '+esc(lyAnd(P.map(function(p){return lyTarget(p.target)})));
  var pk=P.map(function(p){return lyPackingOn(p.target)});
  if(pk.every(function(x){return x!=null})){var busy=P.filter(function(p,i){return pk[i].length});
   if(busy.length===n)o.s.push(one?'It is packing a lot of this list now ('+esc(pk[0].join(', '))+').':'Each is packing a lot of this list now.');
   else if(busy.length)o.s.push(esc(lyCap(lyAnd(busy.map(function(p){return lyTarget(p.target)}))))+(busy.length===1?' is':' are')+' packing a lot of this list now.')}
  o.touch=esc(lyCap(lyAnd(names)))+'.'+(o.s.length?' '+o.s[0]:'')}
 else if(k==='confirm-hold'){var hs=[];(TW.cases||[]).forEach(function(c){(c.holds||[]).forEach(function(h){hs.push(h)})});
  var mine=P.map(function(p){return hs.filter(function(h){return h.lot_id===p.target})}),packs=mine.every(function(x){return x.length&&x.every(function(h){return typeof h.packs==='number'})})?
   mine.reduce(function(a,x){return a+x.reduce(function(b,h){return b+h.packs},0)},0):null,all=[].concat.apply([],mine);
  o.t=(one?Nq+'Keep our lot '+esc(p0.target)+' held':'Keep our '+N+' lots held')+' in the cold store'+(packs!=null?' ('+fmt(packs)+' packs)':'');
  if(all.length){var at=lyUniq(all.map(function(h){return h.placed_at}).filter(Boolean));
   o.s.push('Held by rule'+(at.length?' at '+esc(at.map(twTime).join(', ')):'')+(all.some(function(h){return /awaiting/.test(h.confirmation||'')})?', waiting for a person to confirm':'')+'.')}
  o.touch=(packs!=null?fmt(packs)+' packs in our cold store. ':'')+(o.s.length?o.s[0]:'')}
 else if(k==='swab'){o.t=Nq+(one?'Take a new swab of ':'Take new swabs of ')+esc(lyAnd(names));o.touch=esc(lyCap(lyAnd(names)))+'.'}
 else if(k==='block'){var gs=['affected','uncertain','suspect'].map(function(g){return [g,P.filter(function(p){return lyGrp(p.target)===g}).length]}).filter(function(x){return x[1]});
  o.t=(one?Nq+'Block lot '+esc(p0.target)+(gs.length?' ('+gs[0][0]+')':''):'Block '+N+' lots'+(gs.length?': '+gs.map(function(x){return '<span class="ly-g-'+x[0]+'">'+fmt(x[1])+' '+x[0]+'</span>'}).join(', '):''));
  var ls=P.map(function(p){return lyNLot(p.target)});
  if(ls.every(Boolean)){var left=ls.reduce(function(a,l){return a+(l.packs_in_cold_store||0)},0),packing=ls.filter(function(l){return l.state==='packing'}).length,
    shipped=ls.filter(function(l){return l.state!=='packing'&&l.packs_despatched>0&&!l.packs_in_cold_store}).length,parts=[];
   if(shipped)parts.push(lyN(shipped,'lot','lots')+' shipped');if(packing)parts.push(fmt(packing)+' still being packed');
   o.s.push(left===0?lyCap((one?'none of its packs':'none of their packs')+' is left in our store'+(parts.length?': '+parts.join(', '):''))+'.':fmt(left)+' of '+(one?'its':'their')+' packs are still in our store.')}
  var split=gs.map(function(x){return fmt(x[1])+' '+x[0]}).join(', ');o.touch=split?split+(o.s.length?'; '+o.s[0].charAt(0).toLowerCase()+o.s[0].slice(1):'.'):(o.s[0]||'')}
 else{o.t=(one?Nq+esc(twActionLabel(k))+': '+esc(lyTarget(p0.target)):esc(twActionLabel(k))+': '+N+' '+o.noun[1]);o.sayWhy=true;o.touch=esc(lyCap(lyAnd(names)))+'.'}/* a kind the page does not know */
 if(o.sayWhy&&same)o.s.push(esc(same));
 if(one)o.s.push('<span class="ly-kind-at">Proposed '+esc(twTime(p0.proposed_at))+'.</span>');
 o.same=same;return o}
/* a lot's group from the scope read, as a mark: only the three known groups (a value of the records goes into a class name) */
function lyGrpTag(g){return g==='affected'||g==='uncertain'||g==='suspect'?' <span class="ly-g-'+g+'">'+g+'</span>':''}
function lyKindRowHTML(k,p,why){var t=String(p.target),g=lyGrp(t),nl=lyNLot(t),plain=lyTarget(t),sub=[];
 if(lyIsLot(t)){if(nl&&nl.product)sub.push(esc(nl.product))}
 if(/^LN-\d+$/.test(t)){var pk=lyPackingOn(t);if(pk&&pk.length)sub.push('now packing '+esc(pk.join(', ')))}
 if(k==='confirm-hold'){var ps=0,hit=false;(TW.cases||[]).forEach(function(c){(c.holds||[]).forEach(function(h){if(h.lot_id===t&&typeof h.packs==='number'){ps+=h.packs;hit=true}})});if(hit)sub.push(fmt(ps)+' packs held in our cold store')}
 return '<label class="ly-krow"><input type="checkbox" class="ly-tick" data-proposal="'+esc(p.proposal_id)+'" data-target="'+esc(t)+'" checked>'+
  '<span class="ly-kr-m"><b>'+esc(plain)+'</b>'+lyGrpTag(g)+'</span><span class="ly-kr-at">'+esc(twTime(p.proposed_at))+'</span>'+
  (sub.length?'<span class="ly-kr-sub">'+sub.join(' · ')+'</span>':'')+(why?'<span class="ly-kr-why">'+esc(p.reason||'')+'</span>':'')+'</label>'}
function lyKindsHTML(kinds){if(!kinds.length)return '<p class="ly-kinds-none">No proposed action waits.</p>';
 return kinds.map(function(K,i){var k=K.kind,P=K.rows,n=P.length,o=lyKindText(K),key='kind|'+k,id='ly-kl-'+i,list='';
  if(n>1){var show='Show the '+fmt(n)+' '+o.noun[1],hide='Hide the '+fmt(n)+' '+o.noun[1];
   list='<button type="button" class="ly-kind-toggle" data-ly-list="'+esc(key)+'" aria-expanded="false" aria-controls="'+id+'" data-show="'+esc(show)+'" data-hide="'+esc(hide)+'">'+esc(show)+'</button>'+
    '<div class="ly-kind-list" id="'+id+'" hidden>'+(o.same&&!o.sayWhy?'<p class="ly-kl-why">'+esc(o.same)+'</p>':'')+P.map(function(p){return lyKindRowHTML(k,p,!o.same)}).join('')+'</div>'}
  return '<div class="ly-kind" data-kind="'+esc(k)+'"><div class="ly-kind-hd"><span class="tw-mark proposal">? Proposed by rule</span>'+
   '<button type="button" class="btn ly-kind-approve" data-kind="'+esc(k)+'">Approve</button></div>'+
   '<p class="ly-kind-t">'+o.t+'</p>'+(o.s.length?'<p class="ly-kind-s">'+o.s.join(' ')+'</p>':'')+list+'<p class="ly-kind-msg" role="status"></p></div>'}).join('')}
/* the run's clock is the only time a decision is made at (twin-decisions.js lookingBack) */
function lyCanAct(){return !!(TW.run&&TW.ready&&TW.as_of&&!(TW.cursor&&TW.as_of<TW.cursor))}
function lyTicked(k){return lyKindRows(k).filter(function(p){return LYK.tick[p.proposal_id]!==false})}
function lyKindsSync(){var root=$('ly-waits-body');if(!LYT.on||!root)return;
 [].forEach.call(root.querySelectorAll('input.ly-tick'),function(c){var on=LYK.tick[c.getAttribute('data-proposal')]!==false;if(c.checked!==on)c.checked=on});
 [].forEach.call(root.querySelectorAll('[data-ly-list]'),function(b){var on=!!LYK.open[b.getAttribute('data-ly-list')],l=$(b.getAttribute('aria-controls')),tx=b.getAttribute(on?'data-hide':'data-show');
  if(b.getAttribute('aria-expanded')!==String(on))b.setAttribute('aria-expanded',String(on));if(tx&&b.textContent!==tx)b.textContent=tx;if(l&&l.hidden===on)l.hidden=!on});
 var act=lyCanAct(),why=lyActWhy(),busy=LYAPP.running||!!TW.deciding,seen={};
 [].forEach.call(root.querySelectorAll('.ly-kind'),function(e){var b=e.querySelector('.ly-kind-approve');if(!b)return;var k=e.getAttribute('data-kind'),n=lyKindRows(k).length,t=lyTicked(k).length;seen[k]=1;
  var tx=n<2?'Approve':t===n?'Approve '+fmt(n):'Approve '+fmt(t)+' of '+fmt(n),off=!act||t===0||busy,
   ti=!act?why:busy?'A decision is being recorded.':t===0?'Tick at least one to approve.':'Approve: the next box shows what you approve and asks your name and role.';
  if(b.textContent!==tx)b.textContent=tx;if(b.disabled!==off)b.disabled=off;if(b.title!==ti)b.title=ti;
  var m=e.querySelector('.ly-kind-msg'),mh=LYAPP.msg[k]||'';if(m&&(m.__lyh||'')!==mh){m.innerHTML=mh;m.__lyh=mh}});/* compared with the last string written, not innerHTML (a quote mark reads back changed) */
 Object.keys(LYAPP.msg).forEach(function(k){if(!seen[k]&&TW.ready&&!TW.busy&&!LYAPP.running)delete LYAPP.msg[k]})}/* the kind is gone: so is its message */
/* why Approve is off: the history; looking at an earlier hour than the run's clock (the server records a decision only at its clock); reading */
function lyActWhy(){if(!TW.run)return 'The history is read only: no decision is recorded here.';
 if(TW.cursor&&TW.as_of&&TW.as_of<TW.cursor)return 'You are looking at an earlier hour: decisions are recorded at the run’s clock, '+twTime(TW.cursor)+'.';
 return lyCanAct()?'':'Reading the records…'}
function lyKindApprove(k,from){var ps=lyTicked(k);if(!LYT.on||!ps.length||!lyCanAct()||LYAPP.running||TW.busy||TW.deciding)return;lyApproveOpen(k,ps,from)}
document.addEventListener('change',function(e){var c=e.target;if(!LYT.on||!c||!c.matches||!c.matches('#ly-waits-body input.ly-tick'))return;
 var id=c.getAttribute('data-proposal');if(c.checked)delete LYK.tick[id];else LYK.tick[id]=false;lyKindsSync()});
document.addEventListener('click',function(e){if(!LYT.on||!e.target.closest)return;var b=e.target.closest('#ly-waits-body [data-ly-list]');
 if(b){var key=b.getAttribute('data-ly-list');if(LYK.open[key])delete LYK.open[key];else LYK.open[key]=true;lyKindsSync();return}
 b=e.target.closest('#ly-waits-body .ly-kind-approve');if(b&&!b.disabled)lyKindApprove(b.getAttribute('data-kind'),b)});
/* part i2 (L5b): Approve. The box #ly-approve (decision 6): before the name and the role it says the kind, the count, what the ticked targets
   touch, their list and "Nothing is sent…". lyApprove(kind) is the loop: it holds TW.deciding and the clock (no read, no step of the clock:
   twPump waits) for all of its work, sends ONE POST /api/actions per ticked target IN TURN, each built exactly as twConfirmDecision builds
   today's (same body, same headers, its own request_id in today's style), and reads the records ONCE at the end, as today after a decision.
   Point 6: a refusal (4xx, the server's sentence) is noted and the loop goes on; a network failure or a 5xx stops it. The message under the
   kind (LYAPP.msg[kind]) is block state, put on the element by lyKindsSync, so the rewrite after the read keeps it. Today's box and
   twAskDecision stay for "Other decisions" and for today's layout. */
var LYAPP={running:false,msg:{},kind:'',rows:[],from:null};
var LYKNAME={'start-investigation':'Start the investigation',stop:'Stop production','confirm-hold':'Keep our lots held in the cold store',swab:'Take a new swab',block:'Block lots in the stock system'};
var lyPump0=twPump;twPump=function(){if(LYAPP.running)return Promise.resolve();return lyPump0.apply(this,arguments)};/* the clock and the reads wait for the loop */
function lyApproveInstall(){var d=document.createElement('dialog');d.id='ly-approve';d.setAttribute('aria-labelledby','ly-approve-title');
 d.innerHTML='<form id="ly-approve-form" novalidate autocomplete="off"><h3 id="ly-approve-title">Approve</h3><div id="ly-approve-what"></div>'+
  '<label class="ly-ap-in">Your name <input id="ly-approve-name" required maxlength="120"></label><label class="ly-ap-in">Your role <input id="ly-approve-role" required maxlength="100"></label>'+
  '<p id="ly-approve-error" role="alert"></p><p id="ly-approve-progress" role="status"></p>'+
  '<div class="ly-ap-btns"><button class="btn" id="ly-approve-ok" type="submit">Approve</button><button class="btn" id="ly-approve-cancel" type="button">Cancel</button></div></form>';
 document.body.appendChild(d);
 $('ly-approve-form').onsubmit=function(e){e.preventDefault();lyApprove(LYAPP.kind)};
 $('ly-approve-cancel').onclick=function(){if(!LYAPP.running)d.close()};
 d.addEventListener('cancel',function(e){if(LYAPP.running)e.preventDefault()});/* Esc in a field: the dialog's own cancel; never while it records */
 d.addEventListener('close',function(){var f=LYAPP.from;LYAPP.from=null;if(!LYAPP.running)LYAPP.rows=[];
  var b=f&&document.contains(f)&&!f.disabled?f:null;if(!b)[].forEach.call(document.querySelectorAll('#ly-kinds .ly-kind'),function(e){if(!b&&e.getAttribute('data-kind')===LYAPP.kind)b=e.querySelector('.ly-kind-approve')});
  if(!b||b.disabled)b=$('ly-sheet-title');if(b)b.focus({preventScroll:true})})}
LYKEYLOCAL.push('#ly-approve');
/* what the box says before the name and the role: for the ticked targets only */
function lyApproveWhatHTML(k,ps){var all=lyKindRows(k).length,n=ps.length,o=lyKindText({kind:k,rows:ps}),noun=o.noun[n===1?0:1],
  reasons=lyUniq(ps.map(function(p){return String(p.reason||'')})),same=reasons.length===1?reasons[0]:'';
 return '<p class="ly-ap-kind"><span class="tw-mark proposal">? Proposed by rule</span> <b>'+esc(LYKNAME[k]||twActionLabel(k))+'</b></p>'+
  '<p class="ly-ap-count" data-n="'+n+'" data-of="'+all+'">'+(n===all?fmt(n)+' '+noun:fmt(n)+' of '+fmt(all)+' '+o.noun[all===1?0:1])+'</p>'+
  (o.touch?'<p class="ly-ap-touch">'+o.touch+'</p>':'')+(same?'<p class="ly-ap-why">'+esc(same)+'</p>':'')+
  '<ul class="ly-ap-list">'+ps.map(function(p){var t=String(p.target),g=lyGrp(t),nl=lyNLot(t),sub=[];if(nl&&nl.product)sub.push(esc(nl.product));
   if(/^LN-\d+$/.test(t)){var pk=lyPackingOn(t);if(pk&&pk.length)sub.push('now packing '+esc(pk.join(', ')))}
   return '<li data-target="'+esc(t)+'"><b>'+esc(lyTarget(t))+'</b>'+lyGrpTag(g)+(sub.length?' · '+sub.join(' · '):'')+(same?'':'<br><span class="ly-ap-rwhy">'+esc(p.reason||'')+'</span>')+'</li>'}).join('')+'</ul>'+
  (n<all?'<p class="ly-ap-left">'+fmt(all-n)+' not ticked '+(all-n===1?'stays':'stay')+' proposed.</p>':'')+
  '<p class="ly-ap-note"><b>Nothing is sent to a customer or an authority by this approval.</b></p>'}
function lyApproveOpen(k,ps,from){var d=$('ly-approve');if(!d)return;setPlay(false);
 LYAPP.kind=k;LYAPP.rows=ps.slice();LYAPP.from=from||null;
 $('ly-approve-title').textContent='Approve';
 $('ly-approve-what').innerHTML=lyApproveWhatHTML(k,ps);
 $('ly-approve-name').value='';twRoleField('ly-approve-role',k==='start-investigation'?twRoleWords('propose_start'):null);/* as today's box: empty each time; #122: the start takes a role of AP-01's list */
 $('ly-approve-error').textContent='';$('ly-approve-progress').textContent='';lyApproveButtons(false);
 d.showModal();$('ly-approve-name').focus()}
function lyApproveButtons(busy){var n=LYAPP.rows.length;$('ly-approve-ok').textContent='Approve '+fmt(n);$('ly-approve-ok').disabled=busy;$('ly-approve-cancel').disabled=busy;
 $('ly-approve-name').disabled=busy;$('ly-approve-role').disabled=busy}
/* one decision, the call of twConfirmDecision: {run, as_of, action, target, name, role, proposal_id}, then request_id (its own per approval) */
async function lyApproveCall(p,name,role,stamp){var args={run:TW.run,as_of:TW.as_of,action:p.action,target:p.target,name:name,role:role};
 if(p.proposal_id)args.proposal_id=p.proposal_id;
 var digest=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(JSON.stringify(args)+'#'+stamp));
 args.request_id='person-'+Array.from(new Uint8Array(digest)).map(function(x){return x.toString(16).padStart(2,'0')}).join('').slice(0,40);
 var response;try{response=await fetch('/api/actions',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(args)})}catch(e){return {stop:true}}/* no answer */
 var body=null;try{body=await response.json()}catch(e){}
 if(response.ok&&body)return {ok:true};
 if(response.status>=400&&response.status<500)return {refused:(body&&body.error)||('HTTP '+response.status)};
 return {stop:true}}/* a 5xx, or an answer that cannot be read */
async function lyApprove(k){var d=$('ly-approve');if(!LYT.on||!d||!d.open||LYAPP.running||k!==LYAPP.kind)return;
 var name=$('ly-approve-name').value.trim(),role=$('ly-approve-role').value.trim(),miss=[!name?'your name':'',!role?'your role':''].filter(Boolean);
 if(miss.length){$('ly-approve-error').textContent='Give '+miss.join(' and ')+'. Nothing was sent.';$(!name?'ly-approve-name':'ly-approve-role').focus();return}
 if(!lyCanAct()||TW.busy||TW.deciding){$('ly-approve-error').textContent=lyActWhy()||'The records are being read. Try again in a moment.';return}
 var ps=LYAPP.rows.slice(),n=ps.length,done=0,refused=[],stopped=false,stamp=Date.now().toString(36)+Math.random().toString(36).slice(2,8);
 LYAPP.running=true;TW.deciding=true;setPlay(false);delete LYAPP.msg[k];$('ly-approve-error').textContent='';lyApproveButtons(true);lyKindsSync();
 try{for(var i=0;i<n;i++){$('ly-approve-progress').textContent='Recording '+fmt(i+1)+' of '+fmt(n)+'…';
   var r=await lyApproveCall(ps[i],name,role,stamp);
   if(r.ok)done++;else if(r.refused!=null)refused.push([ps[i].target,r.refused]);else{stopped=true;break}}
 }finally{LYAPP.running=false;TW.deciding=false}
 var left=n-done-refused.length,msg='';
 if(stopped)msg=fmt(done)+' of '+fmt(n)+' recorded, then the connection failed.'+(refused.length?' Not recorded: '+lyRefusedHTML(refused)+'.':'')+' The other '+fmt(left)+' '+(left===1?'is':'are')+' still proposed.';
 else if(refused.length)msg=fmt(done)+' of '+fmt(n)+' recorded. Not recorded: '+lyRefusedHTML(refused)+'.';
 if(msg)LYAPP.msg[k]=msg;
 d.close();lyKindsSync();
 twWanted=T;await twPump()}/* the one read at the end, as today after a decision */
function lyRefusedHTML(rf){return rf.map(function(x){return esc(lyTarget(x[0]))+': '+esc(String(x[1]).replace(/\.\s*$/,''))}).join('; ')}
TW.ly.approving=function(){return LYAPP.running};
/* part j (L6a): "What was found" by the record's stage (decision 5), and what happened before in words. Two strings, written only when
   they changed (trap 2): #ly-found-head (where the result comes from: what was tested and when; what the laboratory reported, by its
   stage, with the label "Lab record"; where it is recorded; why it counts as product contact, when the record says so) and #ly-history
   (each earlier record in words from its own fields, one computed sentence when it is true, the alarm's own row last). Every fact from
   LYT.model().found (the trigger's record) and the alarms read; a field the record lacks makes a row say less. Today's #s6door and
   #simalog keep their text (hidden under the flag). */
var LYPROG={routine:'routine check',check_after_clean:'check after a clean',follow_up:'follow-up check'};
function lyWords(v){return String(v==null?'':v).replace(/_/g,' ')}
function lyStageWords(stage){var s=lySure(stage);return s.charAt(0).toLowerCase()+s.slice(1).replace(/\.$/,'')}/* "first lab test, not confirmed yet" */
function lyStageShort(stage){return ({screen:'first lab test',presumptive:'presumptive',confirmed:'confirmed by the lab'})[stage]||(stage?'stage '+stage:'')}
function lyPlace(equipment){var e=String(equipment||'');return lyTarget(e)}/* "slicer 3", "hall A", "the grater of line 5" */
function lyOnIn(equipment){return /^(SL|GR)-/.test(equipment||'')?'on':'in'}
function lyDayHour(iso){var t=twTime(iso),m=/^(.*) (\d\d:\d\d)$/.exec(t);return m?'on '+m[1]+' at '+m[2]:t}
function lyContact(cb){/* "equipment master: SL-3 is a slicer machine, site blade" reads "the blade of a slicer" */
 return (cb||[]).map(function(x){var m=/^equipment master:\s*\S+ is an? (.+?) machine, site (.+)$/.exec(String(x));return m?'the '+m[2]+' of a '+m[1]:String(x)}).join('; ')}
function lyFoundHeadHTML(f){if(!f)return '<p class="ly-f-none">No alarm at this clock.</p>';
 var what=f.kind==='product_result'?'A finished pack of lot '+(f.lot||''):(f.kind==='swab_result'?'A swab of ':'A sample of ')+(f.site?'the '+f.site+' of ':'')+(lyPlace(f.equipment)||'the sampled surface'),
  taken=[f.takenAt?'taken '+lyDayHour(f.takenAt):'',f.context?lyWords(f.context):''].filter(Boolean).join(' '),prog=f.programme?LYPROG[f.programme]||lyWords(f.programme):'',
  res=(f.germ?f.germ+' '+(f.value?lyWords(f.value):'detected'):'Lab result'+(f.resultText?' “'+f.resultText+'”':''))+' · '+lyStageWords(f.stage),
  rec=['Sample '+(f.sample||''),f.reportId?'report '+f.reportId+(f.recordedAt?', recorded '+twTime(f.recordedAt):''):(f.recordedAt?'recorded '+twTime(f.recordedAt):''),f.source?'source: '+f.source:''].filter(Boolean).join(' · ');
 return '<p class="ly-f-what">'+esc(what+(taken?', '+taken:'')+(prog?' ('+prog+')':'')+'.')+'</p>'+
  '<p class="ly-f-res"><span class="ly-src">'+esc(f.label)+'</span> <b>'+esc(res)+'</b></p>'+
  '<p class="ly-f-rec">'+esc(rec)+'</p>'+
  (f.productContact===true&&f.contactBasis&&f.contactBasis.length?'<p class="ly-f-contact">'+esc('Product-contact surface: '+lyContact(f.contactBasis)+'.')+'</p>':'')}
/* one earlier record in words, from its own fields */
function lyAlarmWords(a){var ev=a.evidence||{},d=ev.detail||{},txt=String(d.result_text||''),g=lyFound(a),germ=d.species||(g&&g.germ)||null,
  where=a.kind==='product_result'?'in a finished pack of lot '+(a.lot_id||ev.subject_id||''):lyOnIn(a.equipment)+' '+(d.site?(/^(SL|GR)-/.test(a.equipment||'')?'the ':'')+d.site+' of ':'')+(lyPlace(a.equipment)||'the sampled surface');
 var rest=txt.split(/;\s*/).filter(function(c){return c&&!(germ&&c.indexOf(germ)===0&&/ detected\.?$/.test(c))}).map(function(c){return c.replace(/\.$/,'')});
 if(!germ)return (txt?'“'+txt+'” ':'Lab result ')+where;
 return germ+' '+where+(rest.length?' ('+rest.join('; ')+')':'')+(ev.stage&&ev.stage!=='confirmed'?' · '+lyStageWords(ev.stage):'')}
function lyContactOf(a){return a.product_contact===true||a.zone===1?true:a.product_contact===false||(a.product_contact==null&&a.zone>=2)?false:null}
/* the one sentence the list shows, when it is true of the rows */
function lyHistSum(rows){var n=rows.length;if(!n)return '';var c=rows.map(lyContactOf);if(c.some(function(x){return x===null}))return '';
 function at(a){var d=(a.evidence||{}).detail||{};return a.kind==='product_result'?'a finished pack':(d.site?(/^(SL|GR)-/.test(a.equipment||'')?'the ':'')+d.site+' of ':'')+lyPlace(a.equipment)}
 var non=rows.filter(function(a,i){return !c[i]}),con=rows.filter(function(a,i){return c[i]}),mach=rows.some(function(a){return /^(SL|GR)-/.test(a.equipment||'')});
 var places=lyUniq(non.map(at));
 if(!con.length&&!mach)return n===1?'The earlier finding was in '+places[0]+', not on a machine that touches product.':
  'The '+fmt(n)+' earlier findings were '+(places.length===1?'all in '+places[0]:'at sites that do not touch product ('+places.join(', ')+')')+', not on a machine that touches product.';
 return fmt(con.length)+' of the '+fmt(n)+' earlier findings '+(con.length===1?'was':'were')+' on a surface that touches product ('+lyUniq(con.map(at)).join(', ')+')'+(non.length?'; the others in '+places.join(', '):'')+'.'}
function lyHistoryHTML(m){var f=m.found,all=TW.alarms||[],own=f&&f.sample?all.filter(function(a){return a.sample_id===f.sample}):[],
  before=all.filter(function(a){return own.indexOf(a)<0&&(!own.length||String(a.t_recorded)<=String(own[0].t_recorded))}).slice().sort(function(a,b){return String(a.t_recorded)<String(b.t_recorded)?-1:1});
 function row(t,txt,cls){return '<li'+(cls?' class="'+cls+'"':'')+'><span class="ly-h-t">'+esc(twTime(t))+'</span> '+txt+'</li>'}
 var h='<h4>What happened before</h4>';
 if(!before.length&&!own.length)return h+'<p class="ly-h-none">No finding in the records before this clock.</p>';
 var sum=lyHistSum(before);
 return h+(sum?'<p class="ly-h-sum">'+esc(sum)+'</p>':'')+'<ul class="ly-hist">'+before.map(function(a){return row(a.t_recorded,esc(lyAlarmWords(a))+(a.sample_id?' · sample '+esc(a.sample_id):'')+(a.follow_up?' · '+esc(twFollowWords(a)):''))}).join('')+
  (own.length&&f?row(own[0].t_recorded,'<b>this result: '+esc(f.text)+(f.stage?' · '+esc(lyStageShort(f.stage)):'')+'</b>'+(f.sample?' · sample '+esc(f.sample):''),'ly-h-own'):'')+'</ul>'}
function lyFoundSync(){var hd=$('ly-found-head'),hi=$('ly-history');if(!LYT.on||!hd||!hi||!TW.ready)return;var m=LYT.model();
 var a=lyFoundHeadHTML(m.found),b=lyHistoryHTML(m);
 if(a!==LYSEC.fhead){LYSEC.fhead=a;hd.innerHTML=a}if(b!==LYSEC.fhist){LYSEC.fhist=b;hi.innerHTML=b}}
/* part j2 (L6b): the one source of the words of a lab result by its stage (decision 5), for every place outside the sheet: the dairy's
   label, the first marker, the slider's mark, the bottom sentence, #simalog's alarm line, a lot's evidence. Built by lyFound from the record
   (the same function as LYT.model().found); never "positive" alone at the stage "screen". With no record: the model's found. */
var LYSTL={screen:'first test',presumptive:'presumptive',confirmed:'confirmed by the lab'};
LYT.foundWords=function(a){var f=a?lyFound(a):LYT.model().found;if(!f)return null;
 var st=f.stage,stl=LYSTL[st]||(st?'stage '+st:'stage not recorded'),germ=f.germ||'',g1=germ?germ.split(' ')[0]:'',det=f.value?lyWords(f.value):'detected',
  mach=lyPlace(f.equipment),pack=f.kind==='product_result',head=g1?g1+' '+det:'Lab result';
 return {
  label:pack?'Lot '+(f.lot||'')+': '+head+' in a finished pack ('+stl+')':lyCap(mach||'the sampled surface')+': '+head+' ('+stl+')',/* the dairy's label */
  long:f.text+' · '+lyStageWords(st),/* "… detected on slicer 3 (blade) · first lab test, not confirmed yet" */
  sentence:f.text+', '+lyStageShort(st),/* the bottom sentence */
  result:(germ?germ+' '+det:'lab result')+', '+lyStageShort(st),/* a lot's evidence */
  mark:head+' '+(pack?'in a pack of lot '+(f.lot||''):'on '+(mach||'the sampled surface'))+' · '+lyStageShort(st),
  stage:st}};
/* the slider's red mark: its title says what was recorded (its label stays "Alarm recorded HH:MM") */
function lyMarkSync(){var e=$('simtl').querySelector('.mk.red'),w=LYT.foundWords(),t=e&&e.getAttribute('data-t');if(!e||!w||t==null)return;
 var ti='Lab result recorded '+hm(+t)+': '+w.mark;if(e.title!==ti)e.title=ti}
/* part k (L6c): "What the agents say" in one line per agent; the full text of a run in the reader. The lines: today's lines of
   twin-agents.js (TWA.linesHTML: "Run live", the running line with its seconds) for an agent with no run, its latest run's main finding
   (an agent's text: cut at a word to two lines, "…", whole in the title) with "Read", the place "check" (where "line") or today's short
   sentence about dropped statements; the draft agents' lines of twin-decisions.js (TWD.agentLinesHTML). The reader holds the place "check"
   (where "reader"), "Run again live" (today's element) and TODAY'S MARKUP of that run (twAgentsHTML cut at its runs), then the other runs
   of the agent. It is rebuilt only when its string changed, keeping its scroll (trap 2). */
var LYANAME={'lot-scoping':'Lot Scoping','root-cause':'Root-Cause','quality-signal':'Quality Signal','regulatory-notification':'Regulatory Notification','recall-coordination':'Recall Coordination'};
function lyAgentName(a){var x=window.TWA&&(TWA.AGENTS||[]).filter(function(g){return g.id===a})[0];return x?x.name:LYANAME[a]||lyCap(lyWords(a).replace(/-/g,' '))}
function lyAgentRuns(caseId){return (TW.agentRuns||[]).filter(function(r){return r.case_id===caseId&&r.agent!=='chat'&&!(window.TWD&&TWD.isDraftAgent(r.agent))})}/* read order: oldest first */
function lyTwaLines(caseId,runs){var o={},h=window.TWA?TWA.linesHTML(caseId,runs.slice().reverse()):'';
 h.replace(/<p class="twa-line" data-twa-line="([^"|]*)\|[\s\S]*?<\/p>/g,function(m,a){o[a]=m;return m});return o}/* agent -> today's <p class="twa-line"> */
/* today's markup of ONE run: twAgentsHTML of the case, cut at its runs (today's order: the latest first) */
function lyRunMarkup(caseId,runId){var h=lyAgents0(caseId),k='<div class="tw-agent-run">',parts=h.split(k),runs=lyAgentRuns(caseId).slice().reverse(),i=-1;
 runs.forEach(function(r,j){if(r.agent_run_id===runId)i=j});if(i<0||!parts[i+1])return '';var p=parts[i+1];
 if(i+1===parts.length-1)p=p.slice(0,p.lastIndexOf('</div>'));/* the last run carries the close of the block */
 return k+p}
function lyDropped(r){return (r.refused||[]).filter(function(x){return x&&/dropped/.test(x.reason||'')}).length}
function lyAgentLineHTML(caseId,a,rs,twa){var r=rs[rs.length-1],name=lyAgentName(a),run=twa&&/data-twa-state="running"/.test(twa)?twa:'';
 if(!r)return '<div class="ly-agent" data-agent="'+esc(a)+'">'+(twa||'')+'</div>';
 var f0=(r.findings||[])[0],main=r.status!=='completed'?'':f0?String(f0.title||String(f0.text||'').split(/(?<=\.)\s/)[0]||''):'',
  meta='recorded '+twTime(r.recorded_at)+' · '+lyN((r.findings||[]).length,'finding','findings')+' · '+lyN((r.tool_calls||[]).length,'reading','readings'),
  chk=lySlot('check',{caseId:caseId,where:'line',run:r},'div',r.agent_run_id),dr=lyDropped(r);
 return '<div class="ly-agent" data-agent="'+esc(a)+'" data-run="'+esc(r.agent_run_id)+'"><div class="ly-agent-hd"><span class="tw-mark agent">~ Proposed by an agent</span> <b>'+esc(name)+'</b>'+
  '<button type="button" class="btn ly-agent-read" data-case="'+esc(caseId)+'" data-agent="'+esc(a)+'">Read</button></div>'+
  (r.status!=='completed'?'<p class="ly-agent-main">This run failed; nothing is proposed.</p>':main?'<p class="ly-agent-main ly-cut" title="'+esc(main)+'" data-full="'+esc(main)+'">'+esc(main)+'</p>':'')+
  '<p class="ly-agent-meta">'+esc(meta)+'</p>'+run+
  (chk||(function(){try{return window.TWA&&typeof TWA.checkHTML==='function'?TWA.checkHTML(r,'line')||'':''}catch(e){return ''}})())+'</div>'}/* task 1A: no place drawn: the Supervisor's head line, or nothing */
function lyAgentsLinesHTML(caseId){var runs=lyAgentRuns(caseId),twa=lyTwaLines(caseId,runs),seen={},order=[],h='';
 Object.keys(twa).forEach(function(a){if(!seen[a]){seen[a]=1;order.push(a)}});runs.forEach(function(r){if(!seen[r.agent]){seen[r.agent]=1;order.push(r.agent)}});
 order.forEach(function(a){h+=lyAgentLineHTML(caseId,a,runs.filter(function(r){return r.agent===a}),twa[a])});
 var dl=window.TWD?TWD.agentLinesHTML(caseId):'';/* the draft agents: today's line, its link opens Notices */
 dl.replace(/<p class="twd-line" data-twd-line="([^"]*)">[\s\S]*?<\/p>/g,function(m,a){h+='<div class="ly-agent" data-agent="'+a+'">'+m.replace('see the Notice tab','see Notices')+'</div>';return m});
 return '<div class="tw-agents ly-agents"><h4 class="ly-agents-hd">What the agents say</h4><p>Agents read the records and give an opinion. They do not change the lot list.</p>'+
  h+(runs.length||dl?'':'<p>No agent has looked at this case yet.</p>')+'</div>'}/* today's rule: the sentence when no run and no draft line, under the "Run live" lines */
/* an agent's text cut at a word to two lines, with "…" (its whole text is in the title and in the reader) */
function lyAgentCut(root){[].forEach.call((root||document).querySelectorAll('.ly-agent-main.ly-cut'),function(e){var full=e.getAttribute('data-full')||'';if(!e.offsetParent||e.getAttribute('data-cutw')===String(e.clientWidth))return;
 e.setAttribute('data-cutw',String(e.clientWidth));e.textContent=full;var lh=parseFloat(getComputedStyle(e).lineHeight)||17,max=2*lh+2;if(e.scrollHeight<=max)return;
 var w=full.split(' '),lo=1,hi=w.length-1,best=1;while(lo<=hi){var mid=(lo+hi)>>1;e.textContent=w.slice(0,mid).join(' ')+'…';if(e.scrollHeight<=max){best=mid;lo=mid+1}else hi=mid-1}
 e.textContent=w.slice(0,best).join(' ').replace(/[,;:]$/,'')+'…'})}
/* the reader of an agent's run */
var LYRD={caseId:'',agent:'',runId:null,html:'',title:''};
function lyReaderParts(){var runs=lyAgentRuns(LYRD.caseId).filter(function(r){return r.agent===LYRD.agent});if(!runs.length)return null;
 var r=LYRD.runId?runs.filter(function(x){return x.agent_run_id===LYRD.runId})[0]:runs[runs.length-1];if(!r)return null;
 var twa=lyTwaLines(LYRD.caseId,lyAgentRuns(LYRD.caseId))[LYRD.agent]||'',latest=r===runs[runs.length-1],others=runs.filter(function(x){return x!==r}).reverse();
 var h=lySlot('check',{caseId:LYRD.caseId,where:'reader',run:r},'div',r.agent_run_id)+(twa?'<div class="ly-rd-run">'+twa+'</div>':'')+lyRunMarkup(LYRD.caseId,r.agent_run_id)+
  (others.length?'<details class="ly-rd-others"><summary>'+(latest?'Earlier runs':'Other runs')+' ('+others.length+')</summary><ul>'+others.map(function(x){
   return '<li><button type="button" class="ly-agent-read ly-rd-other" data-case="'+esc(LYRD.caseId)+'" data-agent="'+esc(LYRD.agent)+'" data-run="'+esc(x.agent_run_id)+'">'+
    esc((x===runs[runs.length-1]?'The latest run, recorded ':'Recorded ')+twTime(x.recorded_at)+' · '+lyN((x.findings||[]).length,'finding','findings'))+'</button></li>'}).join('')+'</ul></details>':'');
 return {title:lyAgentName(LYRD.agent)+' · recorded '+twTime(r.recorded_at),html:h}}
var lyReader0=TW.lib.reader;TW.lib.reader=function(o){LYRD.agent='';return lyReader0.apply(this,arguments)};/* another caller's content: not an agent's run */
function lyReaderOpen(caseId,agent,runId){if(!LYT.on)return;var keep=LYRD.agent===agent&&LYRD.caseId===caseId&&!$('ly-reader').hidden;
 LYRD.caseId=caseId;LYRD.agent=agent;LYRD.runId=runId||null;var p=lyReaderParts();if(!p){LYRD.agent='';return}
 if(keep){$('ly-reader-title').textContent=p.title;$('ly-reader-body').innerHTML=p.html;$('ly-reader-body').scrollTop=0}else lyReader0({title:p.title,html:p.html});
 LYRD.html=p.html;LYRD.title=p.title;lySlotMounted($('ly-reader-body'))}
function lyReaderSync(){var r=$('ly-reader');if(!LYT.on||!r||r.hidden||!LYRD.agent||!TW.ready)return;var p=lyReaderParts();if(!p)return;
 if(p.title!==LYRD.title){LYRD.title=p.title;$('ly-reader-title').textContent=p.title}
 if(p.html!==LYRD.html){var b=$('ly-reader-body'),y=b.scrollTop;LYRD.html=p.html;b.innerHTML=p.html;b.scrollTop=y;lySlotMounted(b)}}
document.addEventListener('click',function(e){if(!LYT.on||!e.target.closest)return;var b=e.target.closest('.ly-agent-read');
 if(b){lyReaderOpen(b.getAttribute('data-case'),b.getAttribute('data-agent'),b.getAttribute('data-run'));return}
 /* "What the agents say" from Your decisions: the sheet "What was found", at the agents' head */
 var g=e.target.closest('[data-twd-found],[data-twd-goto]');if(g){if(g.hasAttribute('data-twd-goto')){e.preventDefault();LYT.open('found',g)}
  requestAnimationFrame(function(){var hd=document.querySelector('#ly-s-found .ly-agents-hd');if(hd)drw.scrollTop+=hd.getBoundingClientRect().top-drw.getBoundingClientRect().top-56})}});
window.addEventListener('resize',function(){if(LYT.on)lyAgentCut($('ly-found-more'))});
/* L7b: a lot followed from "How far": the sheet's scroll at the click (the drawer clamps it when the lot's pane replaces the sheet), for "Back to How far" */
document.addEventListener('click',function(e){if(LYT.on&&LYT.sheet==='far'&&e.target.closest&&e.target.closest('[data-twin-lot]'))LYT.farPin=drw.scrollTop},true);
/* part l (L7a, L7b): "How far". From the top: where the packs are (the bar of the tile, larger, with its three figures; the scope's
   counts), the customers as rows (a click selects the customer on the map, as a click on its map card does), today's detail of our cold
   store, our trucks and the balance (#s6cold, #s6road, #s6bal, in #s6call), the rule's list with its notes and its reasons grouped, the lots
   behind "Show the N lots" (today's grid and lists, moved), the shares (#s6cnt), "Without narrowing" (#s6blank), where the milk came from
   (#twin-farms, #twin-customers) and the place #ly-milk-place for task L9. Today's twScopeHTML is cut at its fixed parts (lyFarCut): its
   lists stay in #simasel; its notes and its trace are written here, each id once. Figures: the notice read's totals and customers (the
   tile's source), the scope's counts and groups. Written only when changed (trap 2); the toggles' state in LYK.open. */
function lyFarCut(s){var i0=s.indexOf('<p id="twin-counts"'),t=s.indexOf('<h4>Trace of affected lots</h4>'),c=[s.indexOf('<p id="twin-zone-note"'),s.indexOf('<p class="twin-narrowing"'),s.indexOf('<p id="twin-clearance"')].filter(function(x){return x>=0});
 if(i0<0)return null;var te=t<0?s.length:t,n0=c.length?Math.min.apply(null,c):te;
 return {lists:s.slice(i0,n0),notes:s.slice(n0,te),milk:t<0?'':s.slice(t+'<h4>Trace of affected lots</h4>'.length)}}
twScopeHTML=(function(prev){return function(){var s=prev.apply(this,arguments);if(!LYT.on||!TW.scope)return s;var k=lyFarCut(s);return k?k.lists:s}})(twScopeHTML);/* under the flag #simasel holds the lists only */
function lyScopeParts(){if(!TW.scope)return null;LYSPLIT=1;try{return lyFarCut(lyScope0())}finally{LYSPLIT=0}}
function lyFarTopHTML(){var sc=TW.scope,n=S6.n;if(!sc||!sc.counts)return '';var k=sc.counts,lots=(k.affected||0)+(k.uncertain||0)+(k.suspect||0),
  groups=['affected','uncertain','suspect'].filter(function(g){return k[g]>0}).map(function(g){return fmt(k[g])+' '+g}).join(', '),t=n&&n.totals;
 var h='<h4>Where the packs are</h4><p class="ly-far-line"><span class="tw-mark rule">= Calculated by rule</span> '+lyN(lots,'lot','lots')+(groups?': '+groups:'')+(t?' · '+fmt(t.packs_made)+' packs made':'')+'</p>';
 if(!t)return h;
 var parts=[['ly-seg-store',t.packs_in_cold_store,'held in our cold store'],['ly-seg-truck',t.packs_on_trucks,'on our trucks'+(t.trucks_on_road?' ('+lyN(t.trucks_on_road,'truck','trucks')+')':'')],['ly-seg-cust',t.packs_at_customers,'at customers']],
  tot=parts.reduce(function(a,p){return a+p[1]},0);
 h+='<span class="ly-bar ly-bar-big" role="img" aria-label="Where the packs are">'+(tot>0?parts.filter(function(p){return p[1]>0}).map(function(p){return '<span class="'+p[0]+'" style="flex:'+Math.max(1.5,100*p[1]/tot).toFixed(2)+' 1 0"></span>'}).join(''):'')+'</span>'+
  '<ul class="ly-far-leg">'+parts.map(function(p){return '<li><i class="'+p[0]+'"></i><span>'+esc(p[2])+'</span><b>'+fmt(p[1])+'</b></li>'}).join('')+'</ul>';
 var cs=(n.customers||[]).slice().sort(function(a,b){return b.packs-a.packs});
 if(!cs.length)return h;
 h+='<h4 class="ly-far-ch">Sent to '+lyN(cs.length,'customer','customers')+'<span class="ly-far-ph">packs sent</span></h4><div class="ly-cust-rows">'+cs.map(function(c){var id=s6Place(c),road=c.on_road&&c.on_road.trucks>0,
   name=String(c.name||c.customer_gln||''),town=c.town?String(c.town):c.channel==='export'?'Export':'',
   sub=[S6CH[c.channel]||c.channel||'',road?fmt(c.packs)+' packs despatched · of these '+fmt(c.on_road.packs)+' still on our trucks ('+lyN(c.on_road.trucks,'truck','trucks')+')':'',lyN(c.deliveries,'delivery','deliveries'),lyN(c.pallets,'pallet','pallets')].filter(Boolean).join(' · ');
   return '<button type="button" class="ly-cust" data-ly-cust="'+esc(id||'')+'" aria-pressed="false"><span class="ly-cust-n"><b>'+esc(name)+'</b>'+(town?' · '+esc(town):'')+'</span><span class="ly-cust-p">'+fmt(c.packs)+'</span>'+
    '<span class="ly-cust-s">'+esc(sub)+'</span></button>'}).join('')+'</div><p class="ly-far-foot">From the dairy’s despatch records. A click shows the customer on the map.</p>';
 return h}
/* the rule's list: today's sentence, the notes of today's twScopeHTML (zone, narrowing, clearance), the reasons grouped (the read's own words), the lots' toggle */
function lyFarRuleHTML(parts){var sc=TW.scope;if(!sc||!sc.counts)return '';var k=sc.counts,lots=(k.affected||0)+(k.uncertain||0)+(k.suspect||0),
  groups=['affected','uncertain','suspect'].filter(function(g){return k[g]>0}).map(function(g){return fmt(k[g])+' '+g}).join(', ');
 var rs={},order=[];['affected','uncertain','suspect'].forEach(function(g){(sc[g]||[]).forEach(function(id){var w=String((sc.groups[id]||{}).why||''),key=g+'|'+w;
  if(!rs[key]){rs[key]={g:g,why:w,lots:[]};order.push(key)}rs[key].lots.push(id)})});
 var h='<h4>The rule’s list</h4><p class="ly-far-line"><span class="tw-mark rule">= Calculated by rule</span> The rule’s list: '+lyN(lots,'lot','lots')+(groups?' ('+groups+')':'')+'. Not a signed recall decision.</p>'+
  (parts&&parts.notes?'<div class="ly-far-notes">'+parts.notes+'</div>':'')+
  '<ul class="ly-why">'+order.map(function(key,i){var r=rs[key],show='Show the '+lyN(r.lots.length,'lot','lots'),hide='Hide the '+lyN(r.lots.length,'lot','lots');
   return '<li data-ly-why="'+i+'"><b>'+lyN(r.lots.length,'lot','lots')+'</b> · <span class="ly-g-'+r.g+'">'+r.g+'</span> · '+esc(r.why||'no reason given by the record')+
    ' <button type="button" class="ly-kind-toggle" data-ly-list="'+esc('why|'+key)+'" aria-expanded="false" aria-controls="ly-why-'+i+'" data-show="'+esc(show)+'" data-hide="'+esc(hide)+'">'+esc(show)+'</button>'+
    '<span class="ly-why-lots" id="ly-why-'+i+'" hidden>'+r.lots.map(function(id){return '<button class="btn twin-lot g-'+r.g+'" data-twin-lot="'+esc(id)+'">'+esc(id)+'</button>'}).join(' ')+'</span></li>'}).join('')+'</ul>'+
  '<p class="ly-far-lots-t"><button type="button" class="ly-kind-toggle" data-ly-list="far|lots" aria-expanded="false" aria-controls="ly-far-lots" data-show="Show the '+lyN(lots,'lot','lots')+'" data-hide="Hide the '+lyN(lots,'lot','lots')+'">Show the '+lyN(lots,'lot','lots')+'</button>'+
  ' <span class="sub">the grid of the lots drawn and the lists by group</span></p>';
 return h}
function lyFarMilkHTML(parts){if(!parts||!parts.milk)return '';
 return '<h4>Where the milk came from</h4><p><a href="#" class="ly-milk-go" data-ly-milk="1">Show the farms on the map</a></p>'+parts.milk}
var LYFAR={top:'',rule:'',milk:''};
function lyFarInstall(){var sa=$('ly-s-far');if(!sa)return;function el(id,hidden){var e=document.createElement('div');e.id=id;if(hidden)e.hidden=true;return e}
 var lots=el('ly-far-lots',true);lots.appendChild($('simagrid').closest('section'));
 [el('ly-far-top'),$('simasecCall'),el('ly-far-rule'),lots,el('ly-far-shares'),$('simasecD'),$('simasecClock'),$('simasecBlank'),$('s6blank'),el('ly-far-milk'),el('ly-milk-place')].forEach(function(e){if(e)sa.appendChild(e)})}
function lyFarSync(){var sa=$('ly-s-far'),top=$('ly-far-top');if(!LYT.on||!sa||!top||!TW.ready)return;var parts=lyScopeParts();
 var a=lyFarTopHTML(),b=lyFarRuleHTML(parts),c=lyFarMilkHTML(parts);
 if(a!==LYFAR.top){LYFAR.top=a;top.innerHTML=a}if(b!==LYFAR.rule){LYFAR.rule=b;$('ly-far-rule').innerHTML=b}if(c!==LYFAR.milk){LYFAR.milk=c;$('ly-far-milk').innerHTML=c}
 var s6=$('s6cnt'),sh=$('ly-far-shares');if(s6&&sh&&s6.parentNode!==sh)sh.appendChild(s6);/* s6Dom puts it after #simacnt when it first runs */
 lyToggleSync(sa);
 var sel=typeof MISEL!=='undefined'&&MISEL?MISEL.id:null;[].forEach.call(top.querySelectorAll('[data-ly-cust]'),function(r){var on=String(!!sel&&r.getAttribute('data-ly-cust')===sel);if(r.getAttribute('aria-pressed')!==on)r.setAttribute('aria-pressed',on)})}
function lyToggleSync(root){[].forEach.call(root.querySelectorAll('[data-ly-list]'),function(b){var on=!!LYK.open[b.getAttribute('data-ly-list')],l=$(b.getAttribute('aria-controls')),tx=b.getAttribute(on?'data-hide':'data-show');
 if(b.getAttribute('aria-expanded')!==String(on))b.setAttribute('aria-expanded',String(on));if(tx&&b.textContent!==tx)b.textContent=tx;if(l&&l.hidden===on)l.hidden=!on})}
document.addEventListener('click',function(e){if(!LYT.on||!e.target.closest)return;var b=e.target.closest('#ly-s-far [data-ly-list]');
 if(b){var key=b.getAttribute('data-ly-list');if(LYK.open[key])delete LYK.open[key];else LYK.open[key]=true;lyToggleSync($('ly-s-far'));return}
 b=e.target.closest('#ly-s-far [data-ly-cust]');if(b){var id=b.getAttribute('data-ly-cust');if(id&&typeof miToggle==='function')miToggle(id);lyFarSync();return}
 b=e.target.closest('#ly-s-far [data-ly-milk]');if(b){e.preventDefault();goPre(STOPS[1])}});
/* a recorded decision's line (the plan's point 5): the mark, what was decided in today's words, by whom, when; a second line, which wraps,
   for where it came from when the row says it (channel, signed_in_as; the server does not send them yet). A pure function of the row;
   it escapes every value. Its source record is in the title, as today's third line said it. TWIN.lib.decisionLine, with or without the flag. */
var LYSRC={mes_production_holds:'Production record',erp_stock_status:'Stock record',lims_samples:'Lab sample',lims_results:'Lab result','ledger.proposals':'Proposal of the rule','ledger.snapshots':'Signed list','ledger.agent_findings':'Drafts approved, hash of their text'};
/* wave 5 (issue #63): the kinds of planned action, in the words of recall_procedure.json (actions.kinds[].title) */
var LYAKIND={first_notice:'First notice to the authority',authority_update:'Update to the authority',customer_notices:'Customer notices',consumer_notice:'Consumer notice',customer_instructions:'Customer instructions'};
function lyDecWhat(d){var a=d.action,t=String(d.target==null?'':d.target);
 if(a==='start-investigation')return ['Start of the investigation, case '+t,'confirmed by'];/* today: "Start of the investigation confirmed by NAME (ROLE), TIME" */
 if(a==='sign_scope')return [LYSTEP[d.step]||String(d.step||'step not recorded'),'signed by'];
 if(a==='approve_action')return [(LYAKIND[d.kind]||String(d.kind||'an action'))+', case '+t+(d.drafts?' ('+d.drafts.length+' '+(d.drafts.length===1?'draft':'drafts')+')':''),'approved by'];/* today's signature: the step's word (sigHTML) */
 if(a==='confirm_match'&&!d.sample_id){/* the decisions read's row names the e-mail only: the sample and result are its inbox decision's (#63, point 4) */
  var mi=(G1.inbox||[]).find(function(x){return x&&x.message_id===d.target}),md=mi&&mi.decision;if(md)d={action:a,target:t,outcome:md.outcome,sample_id:md.sample_id,verdict:md.verdict}}
 if(a==='confirm_match')return [(d.outcome==='corrected'?'Corrected to sample ':'Confirmed: sample ')+(d.sample_id||'not recorded')+(d.verdict?', '+g1Verdict(d.verdict):''),d.outcome==='corrected'?'corrected by':'confirmed by'];/* today's e-mail block */
 return [twActionLabel(a)+' '+t,d.proposal_id?'approved by':'decided by']}/* today's "Recorded decisions": "Block lot L…", "Stop production at LN-3" */
function lyDecisionLine(d,what){d=d||{};var x=lyDecWhat(d),ch=d.channel==null?'':String(d.channel),
  via=ch&&ch.toLowerCase()!=='page'?'through '+({teams:'Teams',copilot:'Copilot'}[ch.toLowerCase()]||ch)+(d.signed_in_as?', signed in as '+d.signed_in_as:''):'',
  src=d.source_record_id?(LYSRC[d.source_table]||'System record')+' / '+d.source_record_id:'',
  who=x[1]+' '+(d.name||'a person whose name is not in the record')+(d.role?' ('+d.role+')':'')+(d.decided_at?', '+twTime(d.decided_at):'');
 return '<div class="ly-decision" data-action="'+esc(d.action)+'"'+(src?' title="'+esc(src)+'"':'')+'><span class="ly-dec-l1"><span class="tw-mark person">! Decided by a person</span> <b>'+esc(what||x[0])+'</b> · '+esc(who)+
  (d.in_force===false?' · not in force':'')+'</span>'+(via?'<span class="ly-dec-via">'+esc(via)+'</span>':'')+'</div>'}
TW.lib.decisionLine=function(d){return lyDecisionLine(d)};
/* "Recorded decisions": most recent first; rows recorded by one approval (same action, person, role, time, channel) read as one line with their list behind a click */
var LYDECN={block:['Block','lots'],'confirm-hold':['Confirm own-stock hold on','lots'],'lift-hold':['Lift own-stock hold on','lots'],release:['Release','lots'],stop:['Stop production at','lines'],swab:['Take new swabs on','machines']};
function lyDecidedHTML(){var ds=(TW.decisions||[]).map(function(d,i){return [d,i]}).filter(function(x){return x[0].action!=='sign_scope'}),groups=[],at={};/* a signature is shown in Your decisions, once */
 ds.sort(function(a,b){var x=String(a[0].decided_at||''),y=String(b[0].decided_at||'');return x<y?1:x>y?-1:b[1]-a[1]});/* on a tie, the later row of the read first */
 ds.forEach(function(x){var d=x[0];if(d.action==='start-investigation'||d.action==='confirm_match'||d.action==='approve_action'){groups.push([d]);return}
  var k=[d.action,d.name,d.role,d.decided_at,d.channel||'',d.signed_in_as||''].join('|');if(at[k]==null){at[k]=groups.length;groups.push([])}groups[at[k]].push(d)});
 var h='<h4>Recorded decisions</h4>';if(!groups.length)return h+'<p>No person has decided yet.</p>';
 return h+'<div id="ly-decisions">'+groups.map(function(g,i){if(g.length===1)return lyDecisionLine(g[0]);
  var d=g[0],w=LYDECN[d.action],n=g.length,what=w?w[0]+' '+fmt(n)+' '+w[1]:twActionLabel(d.action)+': '+fmt(n)+' targets',noun=w?w[1]:'targets',
   key='dec|'+[d.action,d.name,d.role,d.decided_at].join('|'),show='Show the '+fmt(n)+' '+noun,hide='Hide the '+fmt(n)+' '+noun;
  return '<div class="ly-decgroup">'+lyDecisionLine(d,what)+'<button type="button" class="ly-kind-toggle ly-dec-toggle" data-ly-list="'+esc(key)+'" aria-expanded="false" aria-controls="ly-dl-'+i+'" data-show="'+esc(show)+'" data-hide="'+esc(hide)+'">'+esc(show)+'</button>'+
   '<ul class="ly-dec-list" id="ly-dl-'+i+'" hidden>'+g.slice().sort(function(a,b){return String(a.target).localeCompare(String(b.target))}).map(function(r){
    return '<li><b>'+esc(lyTarget(r.target))+'</b>'+(r.source_record_id?' · '+esc((LYSRC[r.source_table]||'System record')+' / '+r.source_record_id):'')+'</li>'}).join('')+'</ul></div>'}).join('')+'</div>'}
/* the agents' controls did not load: the page's own note goes by the clock too */
var lyNoAgents0=twNoAgents;twNoAgents=function(){var r=lyNoAgents0.apply(this,arguments),n=$('tw-noagents'),m=$('ly-clocknote');if(LYT.on&&n&&m)m.appendChild(n);return r};
var lyInstall0=twInstallControls;twInstallControls=function(){lyInstall0.apply(this,arguments);if(LYT.on)lyTopInstall()};
/* Esc closes an open box first (the page's key handler asks miEsc); trap 3: the boxes and the note are floating things, neither a pick nor a drag */
var LYFLOAT='#ly-morebox,#ly-speedbox,#ly-clockpop,#ly-reader,#ly-approve';
/* Esc, in this order: an open card of the map (today's miEsc), a box, (the reader, task L6c), the sheet; the assumptions panel keeps its own Esc */
var lyMiEsc0=miEsc;miEsc=function(){if(!LYT.on)return lyMiEsc0.apply(this,arguments);var ap=$('ly-approve');if(ap&&ap.open){if(!LYAPP.running)ap.close();return true}/* the approval box first: Esc closes it (not while it records) */if(lyMiEsc0.apply(this,arguments))return true;
 var o=lyPopAny();if(o){lyPop(o,false);return true}
 var rd=$('ly-reader');if(rd&&!rd.hidden){TW.lib.reader(null);return true}
 if(LYT.sheet&&!$('simasm').classList.contains('on')){LYT.close();return true}return false};
var lyOnUi0=onUi;onUi=function(e){return lyOnUi0(e)||!!(LYT.on&&e.target.closest&&e.target.closest(LYFLOAT))};
var lyPick0=pick;pick=function(x,y){if(LYT.on&&document.elementsFromPoint(x,y).some(function(el){return el.closest&&el.closest(LYFLOAT)}))return;return lyPick0.apply(this,arguments)};
/* part m (L8a): the customers on the map as badges (plan: "Customer badges"; decision 8). Only with the map's icons on (look C on the
   map ground: DLOOK). Each customer's card of today becomes one small pill beside its icon: red, with the packs of the lots of the list
   sent to it (the first figure of its red line), when the notice lists it; else grey, with its packs delivered in the last 24 h (the
   sample's normal day). The card keeps all its lines in the page (the red line .geoal keeps its whole text, hidden); the pill is a
   button whose click opens today's click card through miToggle, the one door. The placer of lane W1 places the pills (its threshold of
   four is lifted under the flag: the guarded line in w1Cards), never drops one (no room: drawn at its icon, listed in LYPILL.atIcon),
   and keeps them clear of each other, of the panels and of the other labels. The export has no icon: its pill ("Export 31,220") sits
   by the Port of Esbjerg, as the sample's; with no figure of the list it is not drawn (the sample's normal day draws no export).
   The columns of the alarm are not drawn: the layer stays in the list, switched off. Without the flag nothing here changes the page. */
LYT.pills=LYT.on&&DLOOK;
var LYPILL={atIcon:[],cols:null},LYPAD=4;
function lyPillEls(){var L=[];if(!GP)return L;GP.places.forEach(function(p){if(p.type==='customer'&&GLBL[p.id])L.push([p.id,GLBL[p.id]])});if(GCARD.exp)L.push(['importer',GCARD.exp]);return L}
function lyPillName(id,el){if(id==='importer')return 'Export';var n=((el.querySelector('.geon')||{}).textContent||id).trim(),t=((el.querySelector('.geot')||{}).textContent||'').trim();return t&&n.indexOf(t)<0?n+', '+t:n}
/* the pill of each customer from its red line (s6's geoAlarm) or from today's figure (TW.custPacks); rewritten only when it changed */
function lyPillSync(){var cp=TW.custPacks||{},ch=false;
 lyPillEls().forEach(function(x){var id=x[0],el=x[1],box=el.firstChild;if(!box)return;
  var a=GAL[id],red=!!(a&&a.classList.contains('on')&&/packs/.test(a.textContent)),b=red?a.querySelector('b'):null,
   n=red?(b?+String(b.textContent).replace(/\D/g,'')||0:0):(cp[id]!=null?+cp[id]||0:null),has=n!==null,
   name=lyPillName(id,el),key=(red?'r':'n')+'|'+n+'|'+name;
  if(el.__lyk===key)return;el.__lyk=key;ch=true;
  var bt=box.querySelector(':scope>.ly-fig');
  if(!bt){bt=document.createElement('button');bt.type='button';bt.className='ly-fig';box.insertBefore(bt,box.firstChild);
   /* the map does not take a press on the pill as a drag or a pick of what lies under it */
   ['mousedown','pointerdown','pointerup','mouseup','touchstart','dblclick','contextmenu'].forEach(function(t){bt.addEventListener(t,function(e){e.stopPropagation()},t==='touchstart'?{passive:true}:false)});
   bt.addEventListener('click',function(e){e.stopPropagation();e.preventDefault();miToggle(id)})}
  el.classList.add('ly-pill');el.setAttribute('data-ly-id',id);el.classList.toggle('ly-badge',red);el.classList.toggle('ly-npill',!red&&has);el.classList.toggle('ly-nofig',!red&&!has);
  if(red)el.setAttribute('data-ly-packs',String(n));else el.removeAttribute('data-ly-packs');
  if(has)el.setAttribute('data-ly-fig',String(n));else el.removeAttribute('data-ly-fig');
  var tt=has?name+': '+fmt(n)+(red?' packs of the lots in the scope sent to this customer':' packs delivered to this customer in the last 24 hours'):'';
  bt.innerHTML=(id==='importer'?'<span class="ly-fw">Export</span> ':'')+'<b>'+(has?fmt(n):'')+'</b>';bt.title=tt;bt.setAttribute('aria-label',tt);bt.tabIndex=has?0:-1});
 if(ch)dirty=true}/* a redraw only when a pill really changed (else the page redraws every frame, even paused) */
var lyW1Cards0=w1Cards;w1Cards=function(){if(LYT.pills&&GEOEL&&GP){lyPillSync();
  /* the map's box changes size after the first frame (the layout's rows replace today's, the strip comes and goes): the customers view
     is framed again for the new box, unless the person has moved the map (freeCam clears curPre) */
  if(!LYPILL.rs&&GEOMAP){LYPILL.rs=true;GEOMAP.on('resize',function(){if(LYT.pills&&curPre==='customers')geoGo('customers',true)})}
  /* the records add customers to the map after the first frame (twPlaceCustomers): framed again when their number changes */
  var nc=GP.places.filter(function(p){return p.type==='customer'}).length;if(nc!==LYPILL.nc){var was=LYPILL.nc;LYPILL.nc=nc;if(was!=null&&curPre==='customers'&&GEOMAP)geoGo('customers',true)}}
 return lyW1Cards0.apply(this,arguments)};
/* the badges to place: the red ones first (the export by the Port of Esbjerg), then the grey ones */
var lyW1Marked0=w1Marked;w1Marked=function(){var M=lyW1Marked0.apply(this,arguments);if(!LYT.pills)return M;var seen={};
 M.forEach(function(m){seen[m.id]=1;m.red=true;if(m.id==='importer'&&GPL.x_uk)m.ll=[GPL.x_uk.lon,GPL.x_uk.lat]});
 lyPillEls().forEach(function(x){var id=x[0],el=x[1],p=id==='importer'?GPL.x_uk:GPL[id];if(seen[id]||!p||!el.classList.contains('ly-npill'))return;
  M.push({id:id,el:el,ll:[p.lon,p.lat],packs:+el.getAttribute('data-ly-fig')||0,name:lyPillName(id,el),red:false})});
 return M.sort(function(a,b){return (b.red?1:0)-(a.red?1:0)||b.ll[1]-a.ll[1]||a.ll[0]-b.ll[0]})};
/* the placer under the flag: the open click card is not a thing the badges move away from (they stay put; the card keeps off them,
   task L8b); the ways out and the laboratory count as icons not to cover; a badge with no free place is drawn at its icon */
var lyW1Try0=w1Try;w1Try=function(M,obs,pts,room,mr){if(!LYT.pills)return lyW1Try0.apply(this,arguments);
 if(MICARD&&MISEL&&MICARD.style.visibility==='visible'){var c=MICARD.getBoundingClientRect();obs=obs.filter(function(o){return !(o.left===c.left&&o.top===c.top&&o.right===c.right&&o.bottom===c.bottom)})}
 pts=pts.slice();obs=obs.slice();function icon(id,ll){var q=GEOMAP.project(ll);pts.push({id:id,left:mr.left+q.x-15,right:mr.left+q.x+15,top:mr.top+q.y-15,bottom:mr.top+q.y+15});
  obs.push({left:mr.left+q.x-15,right:mr.left+q.x+15,top:mr.top+q.y-15,bottom:mr.top+q.y+15})}/* a way out or the lab: a pill never covers its icon (G, #88) */
 GP.places.forEach(function(p){if(p.type==='exit')icon(p.id,[p.lon,p.lat])});if(MILAB)icon('lab',[MILAB.lon,MILAB.lat]);
 if(DKEYEL){var kr=DKEYEL.getBoundingClientRect();obs=obs.filter(function(o){return !(o.left===kr.left&&o.top===kr.top&&o.right===kr.right&&o.bottom===kr.bottom)})}
 var kb=$('ly-keyb');if(kb&&!kb.hidden){var kbr=kb.getBoundingClientRect();if(kbr.width>1)obs.push(kbr)}
 /* a pill keeps LYPAD px more room on its left and right (its own icon beside it, the icons and pills in its row): it is placed as a box
    LYPAD wider on each side, then drawn at its size */
 M.forEach(function(m){m.w+=2*LYPAD});
 var res;try{res=lyW1Try0.call(this,M,obs,pts,room,mr)}finally{M.forEach(function(m){m.w-=2*LYPAD})}
 res.placed=res.placed.map(function(r){var o={left:r.left+LYPAD,top:r.top,right:r.right-LYPAD,bottom:r.bottom};o.m=r.m;return o});
 LYPILL.atIcon=res.more.map(function(m){return m.id});
 res.more.forEach(function(m){var q=GEOMAP.project(m.ll),x=mr.left+q.x+16,y=mr.top+q.y-m.h/2,r={left:x,top:y,right:x+m.w,bottom:y+m.h};r.m=m;res.placed.push(r)});
 /* the thin line from a pill placed farther out to its place, as W1 draws it; a grey pill's line is grey (red is for the list) */
 res.lead=[];res.placed.forEach(function(r){var q=GEOMAP.project(r.m.ll),px=mr.left+q.x,py=mr.top+q.y,cx=clamp(px,r.left,r.right),cy=clamp(py,r.top,r.bottom);
  if(Math.hypot(cx-px,cy-py)>26)res.lead.push([px-mr.left,py-mr.top,cx-mr.left,cy-mr.top,r.m.red!==false])});
 res.more=[];return res};
var lyW1Lead0=w1Lead;w1Lead=function(list){lyW1Lead0.apply(this,arguments);if(!LYT.pills||!W1.svg)return;var ls=W1.svg.querySelectorAll('line'),cs=W1.svg.querySelectorAll('circle');
 (list||[]).forEach(function(l,i){var g=l[4]===false;if(ls[i]&&ls[i].classList.contains('ly-ln')!==g)ls[i].classList.toggle('ly-ln',g);if(cs[i]&&cs[i].classList.contains('ly-ln')!==g)cs[i].classList.toggle('ly-ln',g)})};
/* decision 8: no columns. The layer stays in the list given to the map, switched off; LYPILL.cols says what the last frame had */
var lyDesign0=geoDesign;geoDesign=function(L,t,s){if(L&&L.map)L=L.map(function(l){if(!l||l.id!=='geo-cols')return l;var n=((l.props&&l.props.data)||[]).length;
  if(!LYT.on){LYPILL.cols={data:n,visible:l.props.visible!==false};return l}LYPILL.cols={data:n,visible:false};return l.clone({visible:false})});
 return lyDesign0.call(this,L,t,s)};
LYT.cols=function(){return LYPILL.cols};
/* the camera of the customers view with the pills: today's frame keeps 150 px above and below the bounds for the big cards (and the
   export card's corner in the North Sea); on the stage under a strip (536 px high at 1280 x 720) that left 188 px for Denmark. The pills
   need only their own height: the frame is the customers, the dairy and the ways out, with the pills' room around them, and the
   sheet's width on the right only while it is open. Look 0 (cards, no pills) keeps today's frame. */
var lyGeoCust0=geoCustomers;geoCustomers=function(){if(!LYT.pills||!GEOMAP||!GP)return lyGeoCust0.apply(this,arguments);var b=new maplibregl.LngLatBounds();
 GP.places.forEach(function(p){if(p.type==='customer'||p.type==='exit'||p.id==='dairy')b.extend([p.lon,p.lat])});
 var dr=stage.classList.contains('simdr')?DRW:0,P={top:TOPI+40,bottom:BOT+60,left:120,right:dr+90},c=/* bottom: the southern way out (Padborg) stays above the map's note (G, #88) */GEOMAP.cameraForBounds(b,{padding:P});
 if(!c)return lyGeoCust0.apply(this,arguments);var v={center:[c.center.lng,c.center.lat],zoom:c.zoom,pitch:35,bearing:-8};
 /* cameraForBounds fits the view flat; tilted by 35 degrees the north rises out of the frame: fit again on a copy of the map's transform with the tilt */
 try{var W=geoMW(),H=geoMH(),bx={l:P.left,r:W-P.right,t:P.top,b:H-P.bottom},ll=[];GP.places.forEach(function(p){if(p.type==='customer'||p.type==='exit'||p.id==='dairy')ll.push(new maplibregl.LngLat(p.lon,p.lat))});
  for(var i=0;i<6&&bx.r-bx.l>100&&bx.b-bx.t>100;i++){var tr=GEOMAP.transform.clone();tr.center=new maplibregl.LngLat(v.center[0],v.center[1]);tr.zoom=v.zoom;tr.pitch=v.pitch;tr.bearing=v.bearing;
   var x0=1e9,x1=-1e9,y0=1e9,y1=-1e9;ll.forEach(function(l){var q=tr.locationPoint(l);x0=Math.min(x0,q.x);x1=Math.max(x1,q.x);y0=Math.min(y0,q.y);y1=Math.max(y1,q.y)});
   var s=Math.min((bx.r-bx.l)/Math.max(1,x1-x0),(bx.b-bx.t)/Math.max(1,y1-y0)),dx=(x0+x1)/2-(bx.l+bx.r)/2,dy=(y0+y1)/2-(bx.t+bx.b)/2;
   var m=tr.pointLocation(new maplibregl.Point(W/2+dx,H/2+dy));v.center=[m.lng,m.lat];if(Math.abs(Math.log2(s))<.01&&Math.abs(dx)<2&&Math.abs(dy)<2)break;v.zoom+=Math.log2(s)}}catch(e){}
 return v};
/* for the checks: the red badges as drawn, and the customers drawn at their icon for want of room */
LYT.badges=function(){return [].map.call(document.querySelectorAll('#geomap .geolb.ly-badge'),function(e){var b=e.querySelector('.ly-fig'),r=b?b.getBoundingClientRect():{left:0,top:0,right:0,bottom:0},cs=getComputedStyle(e);
  return {id:e.getAttribute('data-ly-id'),packs:+e.getAttribute('data-ly-packs'),text:b?b.textContent:'',rect:[r.left,r.top,r.right,r.bottom],shown:r.right-r.left>1&&cs.visibility!=='hidden'&&cs.display!=='none'}})};
LYT.atIcon=function(){return LYPILL.atIcon.slice()};
LYKEYLOCAL.push('#geomap .ly-fig');LYFLOAT+=',#geomap .ly-fig';
/* part n (L8b): the customer's click card. A customer of the list: first, under its name, the rule's line for it (from the notice read,
   the same row as its badge's red line and its row in "How far": one source), its lots, then today's lines muted under "On a normal day".
   Any other card: today's. The card is placed (miPlace's guarded first line calls LYT.place) where it covers no badge, never its own
   badge or its own place, inside the free area of the map (left of an open sheet, under the clock chip), the icons kept clear when it
   can, near its place and away from the crowd; a thin line in the card's colour joins it to its place when it sits apart. Nothing is
   found: the place that covers the fewest badges (LYCARD.cov says how many). A click on the map away from a card closes it. */
var LYCARD={key:'',pos:null,cov:0,lead:null,svg:null,click:false};
function lyNoticeRow(pid){var n=S6.n,r=null;if(!n||!n.customers)return null;n.customers.forEach(function(c){if(c.packs>0&&s6Place(c)===pid)r=c});return r}
var lyMiCard0=miCard;miCard=function(sel,t){var c=lyMiCard0(sel,t);if(!LYT.on||!c||!c.l||(sel.kind!=='cust'&&sel.kind!=='exp'))return c;
 var pid=sel.kind==='exp'?'importer':sel.id,a=GAL[pid];if(!(a&&a.classList.contains('on')&&/packs/.test(a.textContent)))return c;/* the badge is red only then */
 var r=lyNoticeRow(pid);if(!r)return c;var road=!!(r.on_road&&r.on_road.trucks>0),lots=(r.lots||[]).map(String);
 var rule='<span class="ly-mc-rule"><span class="tw-mark ly-mks rule" title="= Calculated by rule">=</span> Packs of the lots in the scope '+(road?'despatched':'sent')+' to this customer: <b>'+fmt(r.packs)+'</b> · '+
  s6N(r.deliveries,'delivery','deliveries')+' · '+s6N(r.pallets,'pallet','pallets')+(road?' · of these still on our trucks: <b>'+fmt(r.on_road.packs)+'</b> on '+s6N(r.on_road.trucks,'truck','trucks'):'')+'</span>';
 var lt=lots.length?'<span class="ly-mc-lots">The lots: '+esc((lots.length<=7?lots:lots.slice(0,6)).join(', '))+(lots.length>7?' and '+(lots.length-6)+' more (all in How far)':'')+'</span>':'';
 /* the normal day behind a small toggle, closed at first (the card stays short); its state is kept while the same card is open */
 var op=LYCARD.nd===sel.id;
 c.l=[rule].concat(lt?[lt]:[],['<button type="button" class="ly-mc-ndt" aria-expanded="'+op+'">On a normal day</button>'],c.l.map(function(x){return '<span class="ly-mc-mut">'+x+'</span>'}));
 c.lyNd=op;return c};
/* the dairy as a card kind (only with the pills): its "i" opens the day's lines of today's dairy label in the one card; a click on the dairy
   itself still goes inside (decision 7) */
var lyMiKind0=miKind;miKind=function(id){if(LYT.pills&&id==='dairy'&&GPL.dairy)return 'dairy';return lyMiKind0.apply(this,arguments)};
var lyMiCard1=miCard;miCard=function(sel,t){if(!LYT.pills||sel.kind!=='dairy')return lyMiCard1.apply(this,arguments);
 var e=GLBL.dairy,box=e&&e.firstChild,L=[],t0=((box&&box.querySelector('.geot'))||{}).textContent||'';
 if(box)[].forEach.call(box.children,function(x){if(x.classList.contains('geoal')||x.classList.contains('geotw')||x.classList.contains('geoam')||x.classList.contains('mirep')){if(x.classList.contains('on'))L.push('<span class="'+(x.classList.contains('geoal')?'mired':x.classList.contains('geoam')?'ly-mc-amb':'')+'">'+x.innerHTML+'</span>');return}
  if(x.classList.contains('geok'))L.push(x.innerHTML)});
 L.push('<span class="ly-mc-hint">A click on the dairy goes inside it.</span>');
 return {t:((box&&box.querySelector('.geon'))||{}).textContent||'Dairy',s:t0,l:L,g:'',pc:dhex(GC.coop)}};
function lyBox(a,b){return a.left<b.right&&a.right>b.left&&a.top<b.bottom&&a.bottom>b.top}
function lyCardLead(p){if(!MIBOX||!GEOMAP)return;if(!LYCARD.svg){LYCARD.svg=document.createElementNS(NS,'svg');LYCARD.svg.id='ly-cardlead';/* under the labels (as W1's lines): it never crosses a label's words */
  var h=GEOMAP.getCanvasContainer(),cv=h.querySelector('canvas');if(cv&&cv.nextSibling)h.insertBefore(LYCARD.svg,cv.nextSibling);else h.appendChild(LYCARD.svg)}
 var s=p?'<line x1="'+p[0].toFixed(1)+'" y1="'+p[1].toFixed(1)+'" x2="'+p[2].toFixed(1)+'" y2="'+p[3].toFixed(1)+'"/><circle cx="'+p[0].toFixed(1)+'" cy="'+p[1].toFixed(1)+'" r="3"/>':'';
 if(LYCARD.svg.__h!==s){LYCARD.svg.__h=s;LYCARD.svg.innerHTML=s}if(p&&MICARD)LYCARD.svg.style.setProperty('--pc',MICARD.style.getPropertyValue('--pc')||'#6B4FBB')}
LYT.place=function(){if(!MICARD)return;
 if(!MISEL||!MIPOS||GEO_O>=.5){if(MICARD.style.visibility!=='hidden')MICARD.style.visibility='hidden';LYCARD.key='';lyCardLead(null);return}
 MICARD.classList.toggle('ly-mcw',!!MICARD.querySelector('.ly-mc-rule'));
 if(!LYCARD.ndOn){LYCARD.ndOn=true;MICARD.addEventListener('click',function(ev){var b=ev.target&&ev.target.closest&&ev.target.closest('.ly-mc-ndt');if(!b||!MISEL)return;
  LYCARD.nd=LYCARD.nd===MISEL.id?null:MISEL.id;MIKEY='';LYCARD.key='';dirty=true;textDue=true;render();var nb=MICARD.querySelector('.ly-mc-ndt');if(nb)nb.focus()})}
 var ndo=!!MISEL&&LYCARD.nd===MISEL.id;if(MICARD.classList.contains('ly-nd-open')!==ndo)MICARD.classList.toggle('ly-nd-open',ndo);
 var q=GEOMAP.project(MIPOS),r0=GEOEL.getBoundingClientRect(),rm=geoRoom(),L=rm.left-r0.left+6,R=rm.right-r0.left-6,Tp=rm.top-r0.top+TOPI+6,B=rm.bottom-r0.top-6,w=MICARD.offsetWidth,h=MICARD.offsetHeight;
 if(q.x<L-30||q.x>R+30||q.y<Tp-30||q.y>B+30){MICARD.style.visibility='hidden';LYCARD.key='';lyCardLead(null);return}
 function rel(r,m){return {left:r.left-r0.left-m,top:r.top-r0.top-m,right:r.right-r0.left+m,bottom:r.bottom-r0.top+m}}
 var own=MISEL.kind==='exp'?'importer':MISEL.id,bad=[],ownR=null,soft=[];
 [].forEach.call(GEOEL.querySelectorAll('.geolb.ly-pill .ly-fig'),function(b){var r=b.getBoundingClientRect();if(r.width<2||r.height<2)return;var x=rel(r,4);if(b.closest('.geolb').getAttribute('data-ly-id')===own)ownR=x;else bad.push(x)});
 GP.places.forEach(function(p){if(p.type==='farm')return;var s=GEOMAP.project([p.lon,p.lat]);soft.push({left:s.x-16,top:s.y-16,right:s.x+16,bottom:s.y+16})});
 if(MILAB){var sl=GEOMAP.project([MILAB.lon,MILAB.lat]);soft.push({left:sl.x-16,top:sl.y-16,right:sl.x+16,bottom:sl.y+16})}
 var dl=GLBL.dairy&&GLBL.dairy.firstChild;if(dl&&!GLBL.dairy.classList.contains('geooff')){var drr=dl.getBoundingClientRect();if(drr.width>1)soft.push(rel(drr,2))}
 var hard=[];['geokey','geonote','ly-keyb'].forEach(function(id){var e=$(id);if(e&&!e.hidden&&getComputedStyle(e).display!=='none'&&getComputedStyle(e).visibility!=='hidden'){var r=e.getBoundingClientRect();if(r.width>1)(id==='geokey'?soft:hard).push(rel(r,2))}});
 var atb=GEOEL.querySelector('.maplibregl-ctrl-bottom-right');if(atb){var atr=atb.getBoundingClientRect();if(atr.width>1)hard.push(rel(atr,4))}/* the map's credit: the card never sits under it */
 var key=[MISEL.id,Math.round(q.x),Math.round(q.y),w,h,Math.round(L),Math.round(R),Math.round(Tp),Math.round(B),bad.concat(ownR?[ownR]:[],hard).map(function(r){return Math.round(r.left)+','+Math.round(r.top)}).join(';'),soft.length].join('|');
 if(key!==LYCARD.key||!LYCARD.pos){LYCARD.key=key;
  var C=[[q.x+20,q.y-h/2],[q.x-20-w,q.y-h/2],[q.x-w/2,q.y+24],[q.x-w/2,q.y-24-h]],S=10,best=null;
  for(var y=Tp;y+h<=B;y+=S)for(var x=L;x+w<=R;x+=S)C.push([x,y]);
  C.forEach(function(c){var x=clamp(c[0],L,Math.max(L,R-w)),y=clamp(c[1],Tp,Math.max(Tp,B-h)),r={left:x,top:y,right:x+w,bottom:y+h};
   if(ownR&&lyBox(r,ownR))return;if(q.x>x-10&&q.x<x+w+10&&q.y>y-10&&q.y<y+h+10)return;/* never over its own badge or its own place */
   var nb=0,ns=0,crowd=0;bad.forEach(function(b){if(lyBox(r,b))nb++;else if(lyBox({left:r.left-40,top:r.top-40,right:r.right+40,bottom:r.bottom+40},b))crowd++});soft.forEach(function(b){if(lyBox(r,b))ns++});var nh=0;hard.forEach(function(b){if(lyBox(r,b))nh++});
   var d=Math.hypot(Math.max(x-q.x,0,q.x-(x+w)),Math.max(y-q.y,0,q.y-(y+h))),s=nb*1e6+nh*1e5+ns*500+d+crowd*25;
   if(!best||s<best.s)best={x:x,y:y,s:s,nb:nb}});
  if(!best)best={x:clamp(C[0][0],L,Math.max(L,R-w)),y:clamp(C[0][1],Tp,Math.max(Tp,B-h)),nb:-1};
  LYCARD.pos=[best.x,best.y];LYCARD.cov=best.nb}
 var p=LYCARD.pos,cx=clamp(q.x,p[0],p[0]+w),cy=clamp(q.y,p[1],p[1]+h);
 MICARD.style.transform='translate('+p[0].toFixed(1)+'px,'+p[1].toFixed(1)+'px)';MICARD.style.visibility='visible';
 lyCardLead(Math.hypot(cx-q.x,cy-q.y)>28?[q.x,q.y,cx,cy]:null)};
/* part o (L8c): the map's quiet furniture, only with the pills. The key is closed at load; the button "Key" at the bottom left opens it
   whole (today's entries) with the badges' meaning, above the button; a second press, Esc (after a card) or a click on the map closes it;
   the key and a card are never open together. The note sits beside the button. The dairy's label is one line ("Dairy · slicer 3: Listeria
   detected (first test)", or "Dairy · Taulov" on a day with no case); a click on it still goes inside (decision 7); its "i" opens the
   day's lines in the one card. The laboratory and the ways out are icons: their names are not drawn; each icon is a button (title, name
   read aloud) that opens today's click card, whose title is the name. On the customers view the farms are grey and their codes hidden. */
var LYMAP={key:false,keyb:null,ico:false,v6:null,inside:null,bot:'',click:false};
function lyKeyLines(){var x=DKEYEL.querySelector(':scope>.ly-keyx');if(!x){x=document.createElement('div');x.className='ly-keyx';DKEYEL.appendChild(x)}
 var red=!!GEOEL.querySelector('.geolb.ly-badge'),grey=!!GEOEL.querySelector('.geolb.ly-npill:not(.ly-nofig)'),
  h=(red?'<span class="ly-kx"><i class="ly-kp ly-kr">packs</i>Red badge: packs of the lots in the scope sent to this customer</span>':'')+(grey?'<span class="ly-kx"><i class="ly-kp">packs</i>Grey badge: packs delivered in the last 24 hours</span>':'');
 if(x.__h!==h){x.__h=h;x.innerHTML=h}x.hidden=!h}
function lyKeyPlace(){if(!LYMAP.key||!DKEYEL||!LYMAP.keyb)return;var b=LYMAP.keyb,h=DKEYEL.offsetHeight,top=Math.max(TOPI+8,b.offsetTop-h-8);
 if(DKEYEL.style.left!=='10px')DKEYEL.style.left='10px';if(DKEYEL.style.top!==top+'px')DKEYEL.style.top=top+'px';if(DKEYEL.style.visibility)DKEYEL.style.visibility=''}
function lyKeyShow(on){on=!!on;if(!DKEYEL||!LYMAP.keyb||LYMAP.key===on)return;LYMAP.key=on;if(on&&MISEL)miClose(true);
 DKEYEL.classList.toggle('ly-open',on);LYMAP.keyb.setAttribute('aria-expanded',String(on));if(on){lyKeyLines();lyKeyPlace()}dirty=true}
LYT.key=function(on){if(on===undefined)return LYMAP.key;lyKeyShow(on)};
var lyDKeyPlace0=dKeyPlace;dKeyPlace=function(){if(!LYT.pills||!LYMAP.keyb)return lyDKeyPlace0.apply(this,arguments);DKT=performance.now();if(LYMAP.key){lyKeyLines();lyKeyPlace()}};
/* one open thing: a card closes the key; a card opened afresh shows its normal day closed */
var lyMiOpen0=miOpen;miOpen=function(id){var was=MISEL&&MISEL.id,r=lyMiOpen0.apply(this,arguments);if(r&&LYT.pills){lyKeyShow(false);if(MISEL&&MISEL.id!==was)LYCARD.nd=null}return r};
var lyMiClose0=miClose;miClose=function(){if(LYT.pills)LYCARD.nd=null;return lyMiClose0.apply(this,arguments)};
/* Esc: the approval box, a card (today's miEsc), then the key, then a box, the reader, the sheet */
var lyMiEsc2=miEsc;miEsc=function(){if(!LYT.pills||!LYMAP.key||MISEL)return lyMiEsc2.apply(this,arguments);var ap=$('ly-approve');if(ap&&ap.open)return lyMiEsc2.apply(this,arguments);lyKeyShow(false);return true};
function lyStop(el){['mousedown','pointerdown','pointerup','mouseup','touchstart','dblclick','contextmenu'].forEach(function(t){el.addEventListener(t,function(e){e.stopPropagation()},t==='touchstart'?{passive:true}:false)})}
/* the laboratory and the four ways out: a button over each icon; their names on the map are not drawn */
function lyIconsInstall(){if(!GEOMAP||!GP||!MI_ON)return;if(MILBL&&!MILBL.classList.contains('ly-nolb'))MILBL.classList.add('ly-nolb');var L=[];
 if(MILAB&&!LYMAP.labIco){LYMAP.labIco=true;L.push(['lab',[MILAB.lon,MILAB.lat],MILAB.name,MILAB.town])}
 if(!LYMAP.ico){LYMAP.ico=true;
 GP.places.forEach(function(p){if(p.type!=='exit')return;var ex=GP.exits.filter(function(e){return e.id===p.id})[0]||{};L.push([p.id,[p.lon,p.lat],miName(p.id),'to '+(ex.to||'')+' · '+(ex.mode||'')]);if(GLBL[p.id])GLBL[p.id].classList.add('ly-nolb')});
 }
 L.forEach(function(x){var b=document.createElement('button'),nm=x[2]+(x[3]?' · '+x[3]:'');b.type='button';b.className='ly-ico';b.setAttribute('data-ly-ico',x[0]);b.title=nm;b.setAttribute('aria-label',nm);lyStop(b);
  b.addEventListener('click',function(e){e.stopPropagation();e.preventDefault();miToggle(x[0])});new maplibregl.Marker({element:b,anchor:'center'}).setLngLat(x[1]).addTo(GEOMAP);
  b.setAttribute('aria-label',nm)/* the marker's addTo names its element "Map marker": the icon's own name again */})}
/* the dairy's one line, written only when it changed */
function lyDairySync(){var e=GLBL.dairy,box=e&&e.firstChild;if(!box)return;var ln=box.querySelector(':scope>.ly-dl');
 if(!ln){box.insertAdjacentHTML('afterbegin','<span class="ly-dl"><b>Dairy</b> · <span class="ly-dl-t"></span><button type="button" class="ly-di" aria-label="The dairy today: its figures" title="The dairy today: its figures">i</button></span>');
  ln=box.querySelector(':scope>.ly-dl');var bi=ln.querySelector('.ly-di');lyStop(bi);bi.addEventListener('click',function(ev){ev.stopPropagation();ev.preventDefault();miToggle('dairy')});
  e.classList.add('ly-done');e.title='A click goes inside the dairy'}
 var src=GAL.src&&GAL.src.classList.contains('on')?GAL.src.textContent.trim():'',town=(((box.querySelector('.geot')||{}).textContent)||'').split(',')[0].trim(),
  h=src?'<span class="ly-dl-f">'+esc(src.charAt(0).toLowerCase()+src.slice(1))+'</span>':esc(town),t=ln.querySelector('.ly-dl-t');
 if(t.__h!==h){t.__h=h;t.innerHTML=h;dirty=true}}
function lyMapSync(){if(!LYT.pills||!GEOEL)return;
 if(!LYMAP.keyb&&DKEYEL){var b=document.createElement('button');b.type='button';b.id='ly-keyb';b.className='btn';b.textContent='Key';b.title='The key to the map';
  b.setAttribute('aria-expanded','false');b.setAttribute('aria-controls','geokey');lyStop(b);b.addEventListener('click',function(e){e.stopPropagation();lyKeyShow(!LYMAP.key)});stage.appendChild(b);LYMAP.keyb=b}
 var inside=GEO_O>=.5;if(inside!==LYMAP.inside){LYMAP.inside=inside;GEOEL.classList.toggle('ly-in',inside);if(LYMAP.keyb)LYMAP.keyb.hidden=inside;if(inside)lyKeyShow(false)}
 var bt=(10+BOT)+'px';if(LYMAP.keyb&&LYMAP.bot!==bt){LYMAP.bot=bt;LYMAP.keyb.style.bottom=bt}
 var v6=STOPS[lastStop]==='customers';if(v6!==LYMAP.v6){LYMAP.v6=v6;GEOEL.classList.toggle('ly-v6',v6)}
 if(!LYMAP.click&&GEOMAP){LYMAP.click=true;/* a click on the map, away from any place or vehicle, closes the card and the key */
  GEOMAP.on('click',function(e){if(!LYT.pills)return;var v=typeof twVehAt==='function'&&twVehAt(e),p=typeof twPlaceAt==='function'&&twPlaceAt(e);if(!v&&!p){if(MISEL)miClose();lyKeyShow(false)}})}
 lyIconsInstall();lyDairySync()}
var lyDesign1=geoDesign;geoDesign=function(L,t,s){if(LYT.pills)try{lyMapSync()}catch(e){if(!LYMAP.err){LYMAP.err=1;console.warn('layout map: '+e.message)}}var out=lyDesign1.apply(this,arguments);
 /* the farms' icons are smaller on the customers view: the size's trigger carries the view, or deck.gl would keep the last size */
 if(LYT.pills&&out&&out.map){out=out.map(function(l){if(!l||l.id!=='geo-places'||!l.clone)return l;var u=Object.assign({},l.props.updateTriggers||{});u.getSize=String(u.getSize||'')+'|'+(LYMAP.v6?6:0);
  if(!LYMAP.v6||!Array.isArray(l.props.data))return l.clone({updateTriggers:u});
  /* on the customers view the farms are a layer of their own, faint: they are not the subject of the view */
  var fa=l.props.data.filter(function(d){return d.k==='farm'}),cu=l.props.data.filter(function(d){return d.k!=='farm'});
  return [l.clone({id:'ly-farms',data:fa,opacity:.3,updateTriggers:u}),l.clone({data:cu,updateTriggers:u})]});out=[].concat.apply([],out)}
 if(LYT.on&&out&&out.push&&window.deck)try{out=out.concat([lyMilkLayer()])}catch(e){}return out};
var lyDPx0=dPx;dPx=function(k){return LYT.pills&&LYMAP.v6&&k==='farm'?12:lyDPx0.apply(this,arguments)};
/* the farms on the customers view: grey (the icon's own "dim" state); a followed lot's farms stay amber; never red (L0b) */
var lyDState0=dState;dState=function(p){var s=lyDState0.apply(this,arguments);return LYT.pills&&LYMAP.v6&&p&&p.type==='farm'&&s==='normal'?'dim':s};
LYT.farmStates=function(){var o={};(GP?GP.places:[]).forEach(function(p){if(p.type==='farm'){var s=dState(p);o[s]=(o[s]||0)+1}});return o};
LYKEYLOCAL.push('#ly-keyb','#geokey','#geomap .ly-ico','#geomap .ly-di','.micard');LYFLOAT+=',#ly-keyb,#geokey,#geomap .ly-ico,#geomap .ly-di';
/* part p (L9): "Show where the milk came from" (decision 3). In "How far", under "Where the milk came from": the switch #ly-milk (off at
   load); pressed, the farms of the trace of the AFFECTED lots (TW.affectedTrace, read today) get a calm ring on the map, from a layer of
   its own driven by LYMILK.farms (never GTR.hex: no farm code, round or road lights), and the note #ly-milk-note says, by the kind of the
   alarm, that the milk is not suspected, with the rule's count; the farm codes (today's #twin-farms) behind "Show the N farms". Unpressed:
   no ring, no note. The state survives a rewrite, a re-open and a step of the clock; it resets when no case is open at the clock shown. */
var LYMILK={on:false,farms:[],h:'',ringN:0,key:''};LYT.milk={on:false,farms:[]};
function lyMilkEq(e){var m=/^(SL|GR)-\d+$/.exec(e||'');return m?(m[1]==='SL'?'slicer':'grater'):'machine'}
function lyMilkHTML(parts){var sc=TW.scope,tr=TW.affectedTrace||{farms:[],customers:[]},tg=(sc&&sc.trigger)||{},na=((sc&&sc.affected)||[]).length,nf=(tr.farms||[]).length,on=LYMILK.on;
 var fm=parts&&parts.milk?/<p id="twin-farms">[\s\S]*?<\/p>/.exec(parts.milk):null;
 if(fm)fm=[fm[0].replace(' The milk is not suspected: the finding was made after pasteurisation.','')];/* the note says it: once */
 var cu=parts&&parts.milk?/<p id="twin-customers">[\s\S]*?<\/p>/.exec(parts.milk):null;
 var h='<p class="ly-milk-sw"><button type="button" id="ly-milk" class="btn" aria-pressed="'+on+'" aria-controls="ly-milk-note">'+(on?'Hide':'Show')+' where the milk came from</button></p>';
 var s=[];if(tg.kind==='product_result')s.push('A positive pack does not say where the contamination came in.','The milk is not suspected: in this dairy all milk is pasteurised before the cheese is made.');
 else s.push('The milk is not suspected. In this dairy all milk is pasteurised before the cheese is made, and the finding is on the '+lyMilkEq(tg.equipment)+', after that step.');
 var rec=nf?'For the record: '+lyN(nf,'farm','farms')+' supplied the milk of the '+lyN(na,'affected lot','affected lots')+'.':'The trace gives no farm for '+(na===1?'this lot':'these lots')+'.';
 h+='<div id="ly-milk-note"'+(on?'':' hidden')+'>'+s.map(function(x){return '<p>'+esc(x)+'</p>'}).join('')+'<p><span class="tw-mark rule">= Calculated by rule</span> '+esc(rec)+'</p>'+
  (nf&&fm?'<p class="ly-milk-more"><button type="button" class="ly-kind-toggle" data-ly-list="milk|farms" aria-expanded="false" aria-controls="ly-milk-farms" data-show="Show the '+lyN(nf,'farm','farms')+'" data-hide="Hide the '+lyN(nf,'farm','farms')+'">Show the '+lyN(nf,'farm','farms')+'</button>'+
   ' · <a href="#" class="ly-milk-go" data-ly-milk="1">Show the farms on the map</a></p><div id="ly-milk-farms" hidden>'+fm[0]+'</div>':(fm?'<div hidden>'+fm[0]+'</div>':''))+'</div>'+(cu?cu[0]:'');
 return h}
/* the trace's farms on the map: positions known on the map only; the state is dropped when no case is open at the clock shown */
function lyMilkSync(parts){var pl=$('ly-milk-place');if(!LYT.on||!pl)return;var st=LYT.model().state;
 if(st!=='case'&&LYMILK.on){LYMILK.on=false;dirty=true}
 var tr=TW.affectedTrace||{farms:[]};LYMILK.farms=LYMILK.on?(tr.farms||[]).slice():[];LYT.milk={on:LYMILK.on,farms:LYMILK.farms.slice()};
 var h=st==='case'&&TW.scope?lyMilkHTML(parts||lyScopeParts()):'';if(h!==LYMILK.h){LYMILK.h=h;pl.innerHTML=h;dirty=true}lyToggleSync(pl)}
var lyFarMilk0=lyFarMilkHTML;lyFarMilkHTML=function(parts){if(!LYT.on||!parts||!parts.milk)return lyFarMilk0.apply(this,arguments);return '<h4>Where the milk came from</h4>'};
var lyFarSync0=lyFarSync;lyFarSync=function(){var r=lyFarSync0.apply(this,arguments);if(LYT.on&&TW.ready)lyMilkSync();return r};
document.addEventListener('click',function(e){if(!LYT.on||!e.target.closest)return;var b=e.target.closest('#ly-milk');if(!b)return;
 LYMILK.on=!LYMILK.on;lyMilkSync();var n=$('ly-milk');if(n)n.focus();dirty=true;render()});
/* the ring layer (views on the map ground, the map's own farms only); the farm icons keep their colour */
function lyMilkLayer(){var d=[];if(LYMILK.on&&GEO_O<.5)LYMILK.farms.forEach(function(id){var p=GPL[id];if(p&&p.type==='farm')d.push({p:[p.lon,p.lat],id:id})});LYMILK.ringN=d.length;
 var r=dPx('farm')/2+5;return new deck.ScatterplotLayer({id:'ly-milk-rings',data:d,getPosition:function(x){return x.p},radiusUnits:'pixels',getRadius:r,filled:false,stroked:true,
  lineWidthUnits:'pixels',getLineWidth:LYMAP.v6?1.6:2.2,getLineColor:[63,108,155,LYMAP.v6?190:220],billboard:true,parameters:{depthTest:false},updateTriggers:{getRadius:r,getLineWidth:LYMAP.v6,getLineColor:LYMAP.v6}})}
LYT.milkRings=function(){return LYMILK.ringN};
LYT.card=function(){if(!MICARD||!MISEL||MICARD.style.visibility!=='visible')return null;var r=MICARD.getBoundingClientRect();return {id:MISEL.id,kind:MISEL.kind,rect:[r.left,r.top,r.right,r.bottom],covers:LYCARD.cov,text:MICARD.textContent}};
/* the layout's CSS: every rule starts with body.lyB (later parts add theirs here) */
(function(){var css=document.createElement('style');css.id='ly-css';css.textContent=
 /* the one row: at most 56 px; the only solid colour is the active view */
 'body.lyB #simctl{position:relative;z-index:60;flex-wrap:nowrap;height:56px;max-height:56px;box-sizing:border-box;padding:0 12px;gap:8px;row-gap:0;overflow:visible;white-space:nowrap}'+
 'body.lyB #simstops{order:1;gap:4px}body.lyB #simctl .ly-sep{order:2;flex:none;width:1px;height:26px;background:var(--line)}body.lyB #simplay{order:3}body.lyB #simspd{order:4}'+
 'body.lyB #simtl{order:5;flex:1 1 auto;min-width:200px}body.lyB #simfolb{order:6}body.lyB #ly-morew{order:7;position:relative;flex:none}'+
 'body.lyB #simctl #simalmb,body.lyB #simctl #simnotb,body.lyB #simctl #simjmp,body.lyB #simctl .simalml{display:none!important}'+
 'body.lyB #simctl .btn{height:30px;box-sizing:border-box;padding:0 12px;border:1px solid var(--line);border-radius:6px;background:var(--paper);color:var(--ink);font:600 13px/1 var(--body);display:inline-flex;align-items:center;gap:6px}'+
 'body.lyB #simstops .btn{height:30px;padding:0 10px 0 5px;border-radius:999px;font:500 13px/1 var(--body);line-height:1}'+
 'body.lyB #simstops .btn b{width:18px;height:18px;line-height:18px;border-radius:9px;background:var(--bg);color:var(--muted);margin-right:0;font-size:11px}'+
 'body.lyB #simstops .btn.sel{background:var(--primary);border-color:var(--primary);color:#fff}body.lyB #simstops .btn.sel b{background:rgba(255,255,255,.22);color:#fff}'+
 'body.lyB .ly-ws{display:none}body.lyB #simctl.lyCompact #simstops .btn:not(.sel) .ly-wf{display:none}body.lyB #simctl.lyCompact #simstops .btn:not(.sel) .ly-ws{display:inline}'+
 'body.lyB #simplay{background:var(--paper)!important;color:var(--ink)!important;border-color:var(--line)!important;min-width:64px!important;justify-content:center}'+
 'body.lyB #simspd{gap:3px}body.lyB #simspd .btn{padding:0 9px;border-radius:999px;font-weight:500}body.lyB #simspd .btn.sel{background:#EAF3FC;color:var(--primary);border-color:var(--primary)}'+
 'body.lyB #simfolb{border-color:var(--primary);color:var(--primary)}body.lyB #simfolb.sel{background:#E6EFF8;color:var(--primary);border-color:var(--primary);box-shadow:inset 0 2px 4px rgba(15,95,168,.16)}'+
 'body.lyB #ly-more[aria-expanded="true"]{border-color:var(--primary);color:var(--primary)}'+
 /* part c: the speed chip and its box; the thin line; the clock button, its box and the notes by it */
 'body.lyB #ly-speedw{order:4;position:relative;flex:none}body.lyB #simtl #ly-clockw{position:absolute;right:0;top:2px;z-index:2}'+
 'body.lyB #simctl #ly-speed{border-radius:999px;font-weight:500;padding:0 11px}body.lyB #simctl .btn:disabled{opacity:.55;cursor:not-allowed}'+
 'body.lyB #ly-speed[aria-expanded="true"],body.lyB #ly-clock[aria-expanded="true"]{border-color:var(--primary);color:var(--primary)}'+
 'body.lyB #ly-speedbox{display:none;position:absolute;left:0;top:calc(100% + 6px);z-index:70;padding:6px;background:var(--paper);border:1px solid var(--line);border-radius:8px;box-shadow:0 4px 16px rgba(22,32,47,.16),0 1px 3px rgba(22,32,47,.1)}'+
 'body.lyB #ly-speedbox.on{display:block}body.lyB #ly-speedbox #simspd{display:flex;flex-direction:column;gap:2px}'+
 'body.lyB #ly-speedbox #simspd .btn{width:100%;justify-content:flex-start;border:0;border-radius:6px;background:none;font-weight:500;padding:0 12px}'+
 'body.lyB #ly-speedbox #simspd .btn:hover{background:var(--bg)}body.lyB #ly-speedbox #simspd .btn.sel{background:#EAF3FC;color:var(--primary);font-weight:700}'+
 'body.lyB #simtl{height:52px;margin:0 4px}'+
 'body.lyB #simsl{top:22px;height:16px;-webkit-appearance:none;appearance:none;background:transparent;cursor:pointer}'+
 'body.lyB #simsl::-webkit-slider-runnable-track{height:2px;border-radius:1px;background:linear-gradient(to right,var(--primary) 0,var(--primary) var(--lyp,0%),#C9D3DE var(--lyp,0%),#C9D3DE 100%)}'+
 'body.lyB #simsl::-webkit-slider-thumb{-webkit-appearance:none;width:12px;height:12px;margin-top:-5px;border-radius:50%;background:var(--paper);border:2px solid var(--primary);box-sizing:border-box}'+
 'body.lyB #simsl::-moz-range-track{height:2px;background:#C9D3DE}body.lyB #simsl::-moz-range-progress{height:2px;background:var(--primary)}body.lyB #simsl::-moz-range-thumb{width:12px;height:12px;border-radius:50%;background:var(--paper);border:2px solid var(--primary)}'+
 'body.lyB #simtl .mk{top:23px;width:8px;height:16px;margin-left:-4px;padding:0!important;font-size:0;line-height:0;transform:none!important;pointer-events:auto}'+
 'body.lyB #simtl .mk::after{top:0;left:3px!important;right:auto!important;height:16px;width:2px;opacity:.9}'+
 'body.lyB #simtl .csmk{top:33px;height:4px}body.lyB #simtl .csmk.v{top:33px}body.lyB #simtl .dl{top:38px;font-size:10px;line-height:12px}'+
 'body.lyB #simctl #ly-clock{height:22px;gap:4px;padding:0 7px 0 9px;border-radius:999px;font:600 12px/1 var(--body)}body.lyB #ly-clock .ly-car{font-size:11px;color:var(--muted)}'+
 'body.lyB #ly-clockpop{position:absolute;right:0;top:58px;z-index:70;width:max-content;max-width:min(400px,90vw);display:flex;flex-direction:column;align-items:flex-end;gap:6px;white-space:normal}'+
 'body.lyB #ly-clockbox{display:none;width:max-content;padding:12px 14px;background:var(--paper);border:1px solid var(--line);border-radius:8px;box-shadow:0 4px 16px rgba(22,32,47,.16),0 1px 3px rgba(22,32,47,.1)}'+
 'body.lyB #ly-clockbox.on{display:block}body.lyB #ly-clockbox h4{margin:0 0 8px;font:700 13px/1.3 var(--body);color:var(--ink)}'+
 'body.lyB #ly-clockbox .ly-cbrow{display:flex;align-items:center;gap:8px}body.lyB #ly-clockbox label{display:flex;align-items:center;gap:6px;font-size:12.5px;color:var(--muted)}'+
 'body.lyB #ly-clockbox #twin-jump{height:30px;box-sizing:border-box;padding:0 6px;border:1px solid var(--line);border-radius:6px;font:13px var(--body);color:var(--ink)}'+
 'body.lyB #ly-clockbox #twin-go{background:var(--primary);border-color:var(--primary);color:#fff}body.lyB #ly-clockbox #twin-go:disabled{background:var(--paper);color:var(--muted);border-color:var(--line);cursor:not-allowed}'+
 'body.lyB #ly-clocknote{display:flex;flex-direction:column;align-items:flex-end;gap:4px;max-width:380px}body.lyB #ly-clocknote:not(:has(>:not([hidden]))){display:none}'+
 'body.lyB #ly-clocknote>*{display:block;margin:0;padding:5px 10px;border:1px solid #F0C078;border-radius:8px;background:#FFF4E4;color:var(--ink);font:600 12px/16px var(--body);text-align:left;box-shadow:0 1px 3px rgba(22,32,47,.12)}'+
 'body.lyB #ly-clocknote>[hidden]{display:none!important}'+
 /* part d: the bottom line, 36 px; the clock strong, not huge, never red */
 'body.lyB #bar{height:36px;box-sizing:border-box;overflow:hidden}'+
 'body.lyB #bar #cap{height:35px;box-sizing:border-box;padding:0 12px;gap:14px;display:flex;align-items:center;white-space:nowrap;overflow:hidden}'+
 'body.lyB #cap #sid,body.lyB #cap #sid.al{flex:none;font:700 15px/1 var(--heading)!important;color:var(--ink)!important;min-width:0!important}'+
 'body.lyB #cap #ct{display:none!important}'+
 'body.lyB #ly-said{flex:0 1 auto;min-width:0;overflow:hidden;font:400 13px/1.2 var(--body);color:var(--ink)}body.lyB #ly-said[hidden]{display:none}'+
 'body.lyB #ly-chip{flex:none;margin-left:auto;height:22px;box-sizing:border-box;padding:0 9px;border:1px solid var(--line);border-radius:999px;background:var(--bg);color:var(--muted);font:600 12px/20px var(--body);cursor:pointer;white-space:nowrap}'+
 'body.lyB #ly-chip:hover{border-color:#b9c4cd}body.lyB #ly-chip.ly-fault{background:#FFF1F1;border-color:#A4262C;color:#A4262C}'+
 'body.lyB #ly-marks{flex:none;display:flex;align-items:center;gap:6px}body.lyB #ly-marks .ly-who{font-size:12px;color:var(--muted)}'+
 'body.lyB #ly-marks .tw-mark{padding:1px 6px;font:700 12px/16px var(--body);white-space:nowrap}'+
 '@media (max-width:1399px){body.lyB #ly-marks .ly-who{display:none}}'+
 /* part h: the places and the reader */
 'body.lyB #ly-notices-top{display:none}body.lyB #simdrawer[data-ly-sheet="notices"] #ly-notices-top{display:block}body.lyB #ly-notices-top:empty{display:none!important}'+
 'body.lyB .ly-slot:empty,body.lyB .ly-slot-check:empty{display:none}body.lyB #ly-slot-status{font-size:12px;color:var(--muted)}'+
 'body.lyB #ly-reader{position:absolute;z-index:7;top:8px;bottom:8px;left:8px;right:8px;max-width:720px;margin-left:auto;display:flex;flex-direction:column;background:#fff;border:1px solid var(--line);border-radius:12px;box-shadow:0 6px 18px rgba(22,32,47,.18)}'+
 'body.lyB #stage.simdr #ly-reader{right:384px}body.lyB #ly-reader[hidden]{display:none}'+
 'body.lyB #ly-reader-hd{flex:none;display:flex;align-items:center;gap:8px;padding:10px 12px 8px 16px;border-bottom:1px solid var(--line)}'+
 'body.lyB #ly-reader-title{flex:1;margin:0;font:700 11px/1.2 var(--body);letter-spacing:.05em;text-transform:uppercase;color:var(--muted)}'+
 'body.lyB #ly-reader-body{flex:1 1 auto;min-height:0;overflow:auto;padding:12px 16px 16px;font:13px/18px var(--body);color:var(--ink);overflow-wrap:anywhere}'+
 /* part i: the proposals by kind, their lists, a recorded decision's line */
 'body.lyB .ly-kinds-note{margin:2px 0 6px!important;font-size:12.5px;line-height:17px}body.lyB #ly-kinds{margin:0 0 12px}body.lyB .ly-kinds-none{margin:4px 0!important;color:var(--muted)}'+
 'body.lyB .ly-kind{padding:8px 0 9px;border-top:1px solid var(--line)}body.lyB .ly-kind:last-child{border-bottom:1px solid var(--line)}'+
 'body.lyB .ly-kind-hd{display:flex;align-items:center;justify-content:space-between;gap:8px}body.lyB .ly-kind-hd .tw-mark{padding:1px 6px;font:700 12px/16px var(--body)}'+
 'body.lyB #simdrawer .ly-kind-approve{flex:none;height:26px;padding:0 12px;border:1px solid var(--primary);border-radius:6px;background:var(--paper);color:var(--primary);font:600 12.5px/1 var(--body);white-space:nowrap;cursor:pointer}'+
 'body.lyB #simdrawer .ly-kind-approve:hover:not(:disabled){background:#EAF3FC}body.lyB #simdrawer .ly-kind-approve:disabled{border-color:var(--line);color:var(--muted);background:var(--bg);cursor:not-allowed}'+
 'body.lyB #simdrawer .ly-kind-t{margin:6px 0 2px;font:600 13.5px/18px var(--body);color:var(--ink);overflow-wrap:anywhere}body.lyB .ly-kind-n:empty{display:none}'+
 'body.lyB #simdrawer .ly-kind-s{margin:0;font-size:12.5px;line-height:17px;color:var(--muted);overflow-wrap:anywhere}body.lyB .ly-kind-at{white-space:nowrap}'+
 'body.lyB .ly-kind-toggle{display:inline-block;margin:3px 0 0;padding:0;border:0;background:none;color:var(--primary);font:600 12.5px/18px var(--body);text-decoration:underline;cursor:pointer}'+
 'body.lyB .ly-kind-toggle:focus-visible{outline:2px solid var(--primary);outline-offset:2px}'+
 'body.lyB .ly-kind-list{margin:6px 0 0;padding:4px 8px;border-radius:6px;background:var(--bg)}body.lyB .ly-kind-list[hidden],body.lyB .ly-dec-list[hidden]{display:none}'+
 'body.lyB #simdrawer .ly-kl-why{margin:2px 0 4px;font-size:12px;line-height:16px;color:var(--muted)}'+
 'body.lyB .ly-krow{display:grid;grid-template-columns:auto minmax(0,1fr) auto;column-gap:7px;align-items:baseline;padding:4px 0;border-top:1px solid var(--line);font-size:12.5px;line-height:17px;cursor:pointer}'+
 'body.lyB .ly-krow:first-of-type{border-top:0}body.lyB .ly-krow input{margin:0;align-self:center}body.lyB .ly-kr-m{min-width:0;overflow-wrap:anywhere}body.lyB .ly-kr-at{color:var(--muted);font-size:12px;white-space:nowrap}'+
 'body.lyB .ly-kr-sub,body.lyB .ly-kr-why{grid-column:2/4;color:var(--muted);font-size:12px;line-height:16px;overflow-wrap:anywhere}'+
 'body.lyB .ly-g-affected{color:#A4262C}body.lyB .ly-g-uncertain{color:#A3520A}body.lyB .ly-g-suspect{color:#6B4FBB}'+
 'body.lyB .ly-kind-msg{margin:4px 0 0!important;font-size:12.5px;line-height:17px}body.lyB .ly-kind-msg:empty{display:none}'+
 'body.lyB .ly-decision{padding:6px 0;border-bottom:1px solid var(--line);font-size:12.5px;line-height:18px;overflow-wrap:anywhere}body.lyB .ly-decgroup .ly-decision{border-bottom:0;padding-bottom:0}'+
 'body.lyB .ly-decision .tw-mark{padding:0 5px;font:700 11.5px/15px var(--body);margin-right:2px}body.lyB .ly-dec-l1,body.lyB .ly-dec-via{display:block}body.lyB .ly-dec-via{color:var(--muted);font-size:12px}'+
 'body.lyB .ly-decgroup{padding:0 0 6px;border-bottom:1px solid var(--line)}body.lyB .ly-dec-list{margin:4px 0 0;padding:4px 8px 4px 22px;border-radius:6px;background:var(--bg);font-size:12px;line-height:17px}'+
 /* part i2: the approval box; the signature's line inside Your decisions (twin-decisions.js sigHTML puts a <br> after it) */
 'body.lyB .ly-kinds-back{margin:0 0 6px!important;padding:5px 8px;border:1px solid #F0C078;border-radius:6px;background:#FFF4E4;font-size:12.5px;line-height:17px}'+
 'body.lyB .twd-sig>.ly-decision{padding:0;border:0}body.lyB .twd-sig>.ly-decision+br{display:none}'+
 'body.lyB #ly-approve{width:min(520px,calc(100vw - 32px));max-height:calc(100vh - 32px);box-sizing:border-box;padding:0;border:1px solid var(--line);border-radius:10px;box-shadow:0 10px 30px rgba(22,32,47,.25);color:var(--ink);font:13px/18px var(--body)}'+
 'body.lyB #ly-approve::backdrop{background:rgba(22,32,47,.28)}body.lyB #ly-approve form{display:flex;flex-direction:column;max-height:calc(100vh - 34px);box-sizing:border-box;padding:14px 18px 14px}'+
 'body.lyB #ly-approve h3{flex:none;margin:0 0 8px;font:700 15px/20px var(--heading)}body.lyB #ly-approve-what{flex:0 1 auto;min-height:0;display:flex;flex-direction:column}'+
 'body.lyB #ly-approve-what p{flex:none;margin:0 0 4px}body.lyB .ly-ap-kind .tw-mark{padding:0 5px;font:700 11.5px/15px var(--body);margin-right:2px}'+
 'body.lyB .ly-ap-count{font-weight:600}body.lyB .ly-ap-touch,body.lyB .ly-ap-why,body.lyB .ly-ap-left{color:var(--muted);overflow-wrap:anywhere}'+
 'body.lyB .ly-ap-list{flex:0 1 auto;min-height:64px;max-height:clamp(64px,calc(100vh - 470px),300px);overflow:auto;margin:2px 0 6px;padding:4px 8px 4px 24px;border:1px solid var(--line);border-radius:6px;background:var(--bg);font-size:12.5px;line-height:17px}'+
 'body.lyB .ly-ap-list li{padding:1px 0;overflow-wrap:anywhere}body.lyB .ly-ap-rwhy{color:var(--muted)}'+
 'body.lyB .ly-ap-note{padding:4px 0 2px}'+
 'body.lyB .ly-ap-in{flex:none;display:flex;flex-direction:column;gap:2px;margin:6px 0 0;font-size:12.5px;color:var(--muted)}'+
 'body.lyB .ly-ap-in input{height:30px;box-sizing:border-box;padding:0 8px;border:1px solid var(--line);border-radius:6px;font:13px var(--body);color:var(--ink)}'+
 'body.lyB #ly-approve-error{flex:none;margin:6px 0 0;color:#A4262C;font-weight:600}body.lyB #ly-approve-error:empty,body.lyB #ly-approve-progress:empty{display:none}'+
 'body.lyB #ly-approve-progress{flex:none;margin:6px 0 0;font-weight:600}'+
 'body.lyB .ly-ap-btns{flex:none;display:flex;gap:8px;margin-top:10px}body.lyB .ly-ap-btns .btn{height:30px;padding:0 14px;border:1px solid var(--line);border-radius:6px;background:var(--paper);font:600 13px/1 var(--body);cursor:pointer}'+
 'body.lyB #ly-approve-ok{background:var(--primary)!important;border-color:var(--primary)!important;color:#fff!important}body.lyB .ly-ap-btns .btn:disabled{opacity:.55;cursor:not-allowed}'+
 /* part j: What was found by the record's stage; the history in words */
 'body.lyB #ly-s-found #s6door,body.lyB #simalog,body.lyB .ly-hist-sec>h4{display:none!important}'+
 'body.lyB #ly-found-head{margin:0 0 10px;font-size:13px;line-height:18px}body.lyB #ly-found-head p{margin:0 0 4px;overflow-wrap:anywhere}'+
 'body.lyB #ly-found-head .ly-src{display:inline-block;margin-right:4px;padding:0 6px;border-radius:4px;background:#EEF1F5;color:#53617A;font:600 11px/17px var(--body)}'+
 'body.lyB .ly-f-rec,body.lyB .ly-f-contact{color:var(--muted);font-size:12px;line-height:17px}body.lyB .ly-f-none{color:var(--muted)}'+
 'body.lyB #ly-history .ly-h-sum{margin:2px 0 6px;font-size:12.5px;line-height:17px}body.lyB .ly-hist{margin:0;padding:0;list-style:none;font-size:12.5px;line-height:17px}'+
 'body.lyB .ly-hist li{padding:4px 0;border-top:1px solid var(--line);overflow-wrap:anywhere}body.lyB .ly-hist li:first-child{border-top:0}body.lyB .ly-h-t{color:var(--muted);white-space:nowrap}'+
 'body.lyB .ly-hist li.ly-h-own{color:var(--ink);border-left:3px solid #D13438;padding-left:7px}body.lyB .ly-h-none{color:var(--muted);font-size:12.5px}'+
 /* part k: the agents in one line each; the reader of a run */
 'body.lyB .ly-agents{margin-top:12px;padding-top:8px}body.lyB .ly-agents>p{margin:0 0 6px!important;font-size:12.5px;line-height:17px;color:var(--muted)}'+
 'body.lyB .ly-agent{padding:7px 0;border-top:1px solid var(--line);font-size:12.5px;line-height:17px}body.lyB .ly-agent .twa-line,body.lyB .ly-agent .twd-line{margin:0!important}'+
 'body.lyB .ly-agent-hd{display:flex;align-items:center;gap:6px}body.lyB .ly-agent-hd .tw-mark{padding:0 5px;font:700 11.5px/15px var(--body)}'+
 'body.lyB #simdrawer .ly-agent-read{margin-left:auto;flex:none;height:24px;padding:0 12px;border:1px solid var(--primary);border-radius:6px;background:var(--paper);color:var(--primary);font:600 12px/1 var(--body);cursor:pointer}'+
 'body.lyB #simdrawer .ly-agent-main{margin:4px 0 2px!important;color:var(--ink);overflow-wrap:anywhere}body.lyB #simdrawer .ly-agent-meta{margin:0!important;color:var(--muted);font-size:12px}'+
 'body.lyB .ly-agent .twa-line[data-twa-state="running"]{margin-top:4px!important}body.lyB .ly-agent-drop{margin:2px 0 0!important}'+
 'body.lyB #ly-reader-body .ly-rd-run{margin:0 0 8px}body.lyB #ly-reader-body .ly-rd-run .twa-line{margin:0}'+
 'body.lyB #ly-reader-body .tw-agent-run{border:0;padding:0;margin:0}body.lyB #ly-reader-body .ly-rd-others{margin:10px 0 0;padding-top:8px;border-top:1px solid var(--line)}'+
 'body.lyB #ly-reader-body .ly-rd-others ul{margin:6px 0 0;padding-left:18px}body.lyB #ly-reader-body .ly-rd-other{border:0;background:none;padding:2px 0;color:var(--primary);text-decoration:underline;cursor:pointer;font:13px var(--body);text-align:left}'+
 /* part l: How far; and the sheet's sticky head covers what scrolls under it (the drawer's top padding is 10 px) */
 'body.lyB #simdrawer .simdh{top:-10px}'+
 'body.lyB #ly-far-top h4,body.lyB #ly-far-rule h4,body.lyB #ly-far-milk h4{margin:10px 0 4px}body.lyB #ly-far-top h4:first-child{margin-top:0}'+
 'body.lyB .ly-far-line{margin:0 0 6px!important;font-size:12.5px;line-height:17px}body.lyB .ly-far-line .tw-mark{padding:0 5px;font:700 11.5px/15px var(--body);margin-right:2px}'+
 'body.lyB .ly-bar.ly-bar-big{display:flex;height:12px;margin:4px 0 6px;border-radius:4px}'+
 'body.lyB .ly-far-leg{margin:0 0 8px;padding:0;list-style:none;font-size:12.5px;line-height:18px}body.lyB .ly-far-leg li{display:flex;align-items:center;gap:7px}'+
 'body.lyB .ly-far-leg i{flex:none;width:10px;height:10px;border-radius:2px}body.lyB .ly-far-leg span{flex:1}body.lyB .ly-far-leg b{font-weight:700}'+
 'body.lyB .ly-cust-rows{display:flex;flex-direction:column}body.lyB .ly-cust{display:grid;grid-template-columns:minmax(0,1fr) auto;column-gap:8px;width:100%;margin:0;padding:6px 6px;border:0;border-top:1px solid var(--line);background:none;text-align:left;font:12.5px/17px var(--body);color:var(--ink);cursor:pointer;border-radius:0}'+
 'body.lyB .ly-cust:hover{background:var(--bg)}body.lyB .ly-cust[aria-pressed="true"]{background:#E6EFF8;box-shadow:inset 3px 0 0 var(--primary)}body.lyB .ly-cust:focus-visible{outline:2px solid var(--primary);outline-offset:-2px}'+
 'body.lyB .ly-cust-n{min-width:0;overflow-wrap:anywhere}body.lyB .ly-cust-p{font-weight:700;white-space:nowrap}body.lyB .ly-cust-s{grid-column:1/3;color:var(--muted);font-size:12px;overflow-wrap:anywhere}'+
 'body.lyB .ly-far-ch{display:flex;justify-content:space-between;align-items:baseline}body.lyB .ly-far-ph{font:600 11px/1 var(--body);letter-spacing:.04em;text-transform:uppercase;color:var(--muted)}body.lyB .ly-far-foot{margin:4px 0 8px!important;color:var(--muted);font-size:12px;line-height:16px}'+
 'body.lyB #simasecCall>h4,body.lyB #simasecCall>p.sub,body.lyB #s6call>.simcall[data-s6c]{display:none!important}'+
 'body.lyB .ly-far-notes p{margin:0 0 6px!important;font-size:12.5px;line-height:17px}'+
 'body.lyB .ly-why{margin:0 0 6px;padding:0;list-style:none;font-size:12.5px;line-height:17px}body.lyB .ly-why li{padding:5px 0;border-top:1px solid var(--line);overflow-wrap:anywhere}'+
 'body.lyB .ly-why-lots{display:block;margin-top:4px}body.lyB .ly-why-lots[hidden]{display:none}body.lyB .ly-far-lots-t{margin:6px 0!important}body.lyB #ly-far-lots[hidden]{display:none}'+
 'body.lyB #ly-milk-place:empty{display:none}'+
 /* part g: one section of the alarm pane per sheet */
 'body.lyB #simpA>.ly-s{display:none}body.lyB #simdrawer[data-ly-sheet="found"] #ly-s-found,body.lyB #simdrawer[data-ly-sheet="far"] #ly-s-far,body.lyB #simdrawer[data-ly-sheet="waits"] #ly-s-waits{display:block}'+
 'body.lyB #simahd{display:none}body.lyB #ly-back{margin:0 0 8px}body.lyB #ly-back[hidden]{display:none}'+
 /* part f: the sheet's head (today's tab row and Close stay in the page, hidden) */
 'body.lyB #simdrawer .simtabs,body.lyB #simdrawer #simdrx{display:none!important}body.lyB #simdrawer .simdh{margin:-10px -16px 8px;padding:10px 12px 8px 16px;border-bottom:1px solid var(--line)}'+
 'body.lyB #ly-sheethd{display:flex;align-items:center;gap:8px;width:100%}body.lyB #ly-sheet-title{flex:1;margin:0;font:700 11px/1.2 var(--body);letter-spacing:.05em;text-transform:uppercase;color:var(--muted);white-space:nowrap;outline:none}'+
 'body.lyB #ly-sheet-title:focus-visible{outline:2px solid var(--primary);outline-offset:2px}body.lyB #ly-sheet-close{flex:none}'+
 /* part e: the strip, at most 92 px; three tiles of equal width and the small cell; the waits tile is the call to action */
 'body.lyB #ly-strip{flex:none;position:relative;z-index:15;display:grid;grid-template-columns:repeat(3,minmax(0,1fr)) auto;gap:8px;height:92px;box-sizing:border-box;padding:4px 12px;background:var(--paper);border-bottom:1px solid var(--line)}'+
 'body.lyB #ly-strip[hidden]{display:none}'+
 'body.lyB .ly-tile{display:flex;flex-direction:column;justify-content:flex-start;gap:2px;min-width:0;margin:0;padding:4px 10px;border:1px solid var(--line);border-radius:8px;background:var(--paper);color:var(--ink);font:13px/1.2 var(--body);text-align:left;cursor:pointer;overflow:hidden}'+
 'body.lyB .ly-tile:hover{border-color:#b9c4cd;background:#fbfcfd}body.lyB .ly-tile:focus-visible,body.lyB .ly-sb:focus-visible{outline:2px solid var(--primary);outline-offset:2px}'+
 'body.lyB .ly-tile.ly-cta{border:2px solid var(--primary);padding:3px 9px;background:#f5f9fd}body.lyB .ly-tile.ly-cta:hover{background:#edf4fb}body.lyB .ly-cta .ly-lbl,body.lyB .ly-cta .ly-arr{color:var(--primary)}'+
 'body.lyB #ly-strip.ly-one .ly-tile.ly-wide{grid-column:span 2}'+
 'body.lyB .ly-tile[aria-pressed="true"],body.lyB .ly-sb[aria-pressed="true"]{background:#e6eff8;border-color:var(--primary);box-shadow:inset 0 2px 4px rgba(15,95,168,.16)}'+
 'body.lyB .ly-lbl{flex:none;display:flex;align-items:center;gap:6px;height:14px;font:700 10.5px/14px var(--body);letter-spacing:.05em;text-transform:uppercase;color:var(--muted);white-space:nowrap}'+
 'body.lyB .ly-arr{margin-left:auto;font:700 15px/1 var(--body);color:var(--muted)}body.lyB .ly-arr::before{content:"\\203A"}'+
 'body.lyB [aria-pressed="true"] .ly-arr::before{content:"\\00D7"}'+
 'body.lyB .ly-line{flex:none;display:flex;align-items:center;gap:6px;min-width:0;height:19px;white-space:nowrap;overflow:hidden}'+
 'body.lyB .ly-t{flex:none;white-space:nowrap}body.lyB .ly-t b{font-weight:700}body.lyB .ly-strong{font-weight:700}body.lyB .ly-alt{display:none}body.lyB .ly-alt.ly-on{display:inline}'+
 'body.lyB #ly-tile-found .ly-line:nth-child(2) .ly-t{font-size:14px}body.lyB #ly-tile-found .ly-line:nth-child(2) .ly-alt+.ly-alt{font-size:13px}'+
 'body.lyB .ly-mut{color:var(--muted);font-size:12px}body.lyB .ly-slotrow{height:15px;font-size:12px;color:var(--muted)}'+
 'body.lyB .ly-src{flex:none;padding:0 6px;border-radius:4px;background:#EEF1F5;color:#53617A;font:600 11px/17px var(--body)}'+
 'body.lyB .tw-mark.ly-mks{flex:none;display:inline-flex;align-items:center;justify-content:center;box-sizing:border-box;width:18px;height:18px;padding:0;font:700 11px/1 var(--body)}'+
 'body.lyB .tw-mark.ly-mks.person{border-width:3px}'+
 'body.lyB .ly-bar{flex:none;display:flex;gap:2px;height:6px;margin:2px 0 1px;border-radius:3px;overflow:hidden;background:#EEF1F5}body.lyB .ly-bar>span{display:block;height:100%}'+
 'body.lyB .ly-seg-store{background:repeating-linear-gradient(135deg,#6b7885 0 3px,#9aa6b1 3px 6px)}body.lyB .ly-seg-truck{background:repeating-linear-gradient(135deg,#D13438 0 3px,#f0b9ba 3px 6px)}body.lyB .ly-seg-cust{background:#D13438}'+
 'body.lyB .ly-leg{height:15px;font-size:12px;color:var(--muted)}body.lyB .ly-leg .ly-t{gap:10px}body.lyB .ly-leg .ly-t>span{display:inline-flex;align-items:center;gap:4px}'+
 'body.lyB .ly-leg .ly-alt.ly-on{display:inline-flex}'+
 'body.lyB .ly-leg i{display:inline-block;width:9px;height:9px;border-radius:2px}body.lyB .ly-leg b{color:var(--ink)}'+
 'body.lyB .ly-small{display:flex;flex-direction:column;justify-content:center;gap:5px;width:104px}'+
 'body.lyB .ly-sb{display:flex;align-items:center;justify-content:space-between;height:27px;padding:0 10px;border:1px solid var(--line);border-radius:6px;background:var(--paper);color:var(--ink);font:600 13px/1 var(--body);cursor:pointer;white-space:nowrap}body.lyB .ly-sb .ly-arr{margin-left:0;font-size:14px}body.lyB .ly-sb:hover{border-color:#b9c4cd}'+
 'body.lyB #ly-morecases{font:600 11px/13px var(--body);color:#A3520A;text-align:center;white-space:nowrap}'+
 /* the menu: a floating box under its button */
 'body.lyB #ly-morebox{display:none;position:absolute;right:0;top:calc(100% + 6px);z-index:70;width:max-content;min-width:280px;max-width:360px;padding:6px;background:var(--paper);border:1px solid var(--line);border-radius:8px;box-shadow:0 4px 16px rgba(22,32,47,.16),0 1px 3px rgba(22,32,47,.1);white-space:normal;text-align:left}'+
 'body.lyB #ly-morebox.on{display:block}body.lyB #ly-morebox hr{border:0;border-top:1px solid var(--line);margin:4px 6px}'+
 'body.lyB #ly-morebox #twin-tools{display:flex;flex-wrap:wrap;align-items:center;gap:2px 6px;padding:0;border:0;background:none;font-size:13px}'+
 'body.lyB #ly-morebox #twin-tools>*{flex:1 1 100%;box-sizing:border-box;padding:5px 10px;margin:0}'+
 'body.lyB #ly-morebox #twin-tools>b{padding-bottom:2px;font:700 12px/16px var(--body);color:var(--ink)}'+
 'body.lyB #ly-morebox #twin-tools>label{flex:1 1 auto;display:flex;align-items:center;gap:6px;color:var(--muted);font-size:12.5px}body.lyB #ly-morebox #twin-jump{font:13px var(--body)}'+
 'body.lyB #ly-morebox #twin-tools>#twin-go{flex:none;width:auto;height:28px;padding:0 12px;border:1px solid var(--line);border-radius:6px;background:var(--paper);text-align:center}'+
 'body.lyB #ly-morebox .btn,body.lyB #ly-morebox #twin-helper-link{display:block!important;width:100%;height:auto;min-width:0;text-align:left;padding:7px 10px;border:0;border-radius:6px;background:none;color:var(--ink);font:13px/1.35 var(--body);text-decoration:none;cursor:pointer}'+
 'body.lyB #ly-morebox #ly-more-decisions.ly-off{display:none!important}body.lyB #ly-morebox .btn:hover,body.lyB #ly-morebox #twin-helper-link:hover{background:var(--bg)}'+
 'body.lyB #ly-morebox #twin-db,body.lyB #ly-morebox #twin-status,body.lyB #ly-morebox #twin-farms-note{font-size:12px;line-height:16px;color:var(--muted)}body.lyB #ly-morebox #twin-status.bad{color:#A4262C;font-weight:600}'+
 'body.lyB #ly-morebox #twin-farms-note:empty,body.lyB #twin-summary,body.lyB #tw-legend{display:none!important}'+
 'body.lyB #ly-morebox #simtag{margin:0;padding:5px 10px;text-align:left;font-size:12px;line-height:16px;color:var(--muted);white-space:normal}'+
 /* part m: the customers as pills; the card's lines stay in the page, not drawn; no list "No room on the map" */
 'body.lyB.geolookC #geomap .geolb.ly-pill>div{box-sizing:border-box;width:auto!important;min-width:0!important;max-width:none!important;margin:0!important;padding:0!important;border:0!important;border-radius:999px!important;background:none!important;box-shadow:none!important;backdrop-filter:none!important;-webkit-backdrop-filter:none!important;transform:none!important;text-shadow:none!important;white-space:nowrap!important}'+
 'body.lyB.geolookC #geomap .geolb.ly-pill>div>:not(.ly-fig){display:none!important}body.lyB.geolookC #geomap .geolb.ly-pill.ly-nofig{display:none!important}'+
 'body.lyB #geomap .ly-fig{display:block;box-sizing:border-box;height:21px;margin:0;padding:0 7px;border:1.5px solid #D13438;border-radius:999px;background:#fff;color:#A4262C;font:700 12.5px/18px var(--body);white-space:nowrap;text-shadow:none;cursor:pointer;pointer-events:auto;box-shadow:0 1px 3px rgba(22,32,47,.18)}'+
 'body.lyB #geomap .ly-fig b{font-weight:700}body.lyB #geomap .ly-fig .ly-fw{color:var(--ink);font-weight:600}body.lyB #geomap .ly-fig:hover{background:#FDF3F3}'+
 'body.lyB #geomap .ly-npill .ly-fig{border:1px solid rgba(22,32,47,.2);color:var(--ink);font-weight:600}body.lyB #geomap .ly-npill .ly-fig:hover{background:var(--bg)}'+
 'body.lyB #geomap .ly-fig:focus-visible{outline:2px solid var(--primary);outline-offset:2px}'+
 'body.lyB.geolookC #geomap .geolb.ly-pill.geosel>div{outline-offset:2px}'+
 'body.lyB.geolookC #w1more{display:none!important}body.lyB #w1lead line.ly-ln{stroke:#8A96A3}body.lyB #w1lead circle.ly-ln{fill:#8A96A3}'+
 /* part n: the customer's card with the rule's line first; the line to its place when it sits apart */
 'body.lyB .micard.ly-mcw{max-width:300px}body.lyB .micard .ly-mc-rule{display:block;color:#A4262C;font-weight:600;line-height:18px}body.lyB .micard .ly-mc-rule b{font-weight:800}'+
 'body.lyB .micard .ly-mc-rule .tw-mark.ly-mks{display:inline-flex;align-items:center;justify-content:center;box-sizing:border-box;width:17px;height:17px;padding:0;margin-right:3px;vertical-align:-3px;font:700 11px/1 var(--body);color:var(--ink)}'+
 'body.lyB .micard .ly-mc-lots{display:block;font-size:13px;line-height:17px;color:var(--ink);overflow-wrap:anywhere}'+
 'body.lyB .micard .ly-mc-ndt{display:inline-block;margin:4px 0 0;padding:0;border:0;background:none;color:var(--primary);font:600 12.5px/17px var(--body);text-decoration:underline;cursor:pointer}'+
 'body.lyB .micard .ly-mc-ndt::after{content:" \\25B8";text-decoration:none}body.lyB .micard.ly-nd-open .ly-mc-ndt::after{content:" \\25BE"}body.lyB .micard .ly-mc-ndt:focus-visible{outline:2px solid var(--primary);outline-offset:2px}'+
 'body.lyB .micard:not(.ly-nd-open) .mil:has(>.ly-mc-mut){display:none}body.lyB .micard:not(.ly-nd-open) .mil:has(>.ly-mc-ndt)~.mig{display:none}body.lyB .micard .ly-mc-amb{color:#C2620A;font-weight:700}body.lyB .micard .ly-mc-hint{color:var(--muted);font-size:12.5px;font-style:italic}'+
 'body.lyB .micard .ly-mc-nd{display:block;margin-top:5px;padding-top:4px;border-top:1px solid var(--line);font:700 10.5px/14px var(--body);letter-spacing:.05em;text-transform:uppercase;color:var(--muted)}'+
 'body.lyB .micard .ly-mc-mut{display:block;color:var(--muted);font-size:13px;line-height:17px}body.lyB .micard .ly-mc-mut b{color:var(--ink)}'+
 /* part o: the Key button and the open key, the note beside the button, the dairy's one line, the icons of the laboratory and the ways out, the farms on the customers view */
 'body.lyB #ly-keyb{position:absolute;left:10px;bottom:10px;z-index:4;height:28px;padding:0 12px;border:1px solid var(--line);border-radius:6px;background:var(--paper);color:var(--ink);font:600 13px/1 var(--body);cursor:pointer;box-shadow:0 1px 3px rgba(22,32,47,.12)}'+
 'body.lyB #ly-keyb[hidden]{display:none}body.lyB #ly-keyb[aria-expanded="true"]{border-color:var(--primary);color:var(--primary)}body.lyB #ly-keyb:focus-visible{outline:2px solid var(--primary);outline-offset:2px}'+
 'body.lyB.geolookC #geokey:not(.ly-open){display:none!important}body.lyB.geolookC #geokey.ly-open{display:grid!important;grid-template-columns:repeat(2,auto)!important;grid-template-rows:none!important;grid-auto-flow:row!important;z-index:5;background:rgba(255,255,255,.96)}'+
 'body.lyB #geokey.ly-open .twnote,body.lyB #geokey.ly-open .ly-keyx{grid-column:1/-1!important;grid-row:auto!important}body.lyB #geokey.ly-open .twnote{order:98}body.lyB #geokey.ly-open .ly-keyx{order:99}body.lyB #geokey .ly-keyx[hidden]{display:none!important}'+
 'body.lyB #geokey .ly-keyx{display:flex!important;flex-direction:column;align-items:flex-start!important;gap:3px;padding-top:4px;margin-top:2px;border-top:1px solid var(--line);font-size:12.5px;line-height:16px;white-space:normal}'+
 'body.lyB #geokey .ly-kx{display:flex;align-items:center;gap:7px}body.lyB #geokey .ly-kp{flex:none;padding:0 6px;border:1px solid rgba(22,32,47,.2);border-radius:999px;background:#fff;color:var(--ink);font:600 11px/16px var(--body);font-style:normal}body.lyB #geokey .ly-kp.ly-kr{border:1.5px solid #D13438;color:#A4262C}'+
 'body.lyB.geolookC #geonote{left:62px;max-width:calc(100% - 420px);white-space:nowrap;overflow:hidden;text-overflow:clip;font-size:12px;line-height:16px;padding:3px 8px}'+
 'body.lyB.geolookC #geomap .geolb.ly-nolb{display:none!important}'+
 'body.lyB #geomap .ly-ico{width:32px;height:32px;padding:0;border:0;border-radius:50%;background:transparent;cursor:pointer;z-index:1}body.lyB #geomap .ly-ico:focus-visible{outline:2px solid var(--primary);outline-offset:1px}body.lyB #geomap.ly-in .ly-ico{display:none}'+
 'body.lyB #geomap .geolb.ly-pill{z-index:3}'+
 'body.lyB.geolookC #geomap .geolb.geodairy.ly-done>div>:not(.ly-dl):not(.geoam){display:none!important}body.lyB.geolookC #geomap .geolb.geodairy.ly-done>div{white-space:nowrap;max-width:none}'+
 'body.lyB #geomap .ly-dl{display:block;white-space:nowrap;font:600 14px/20px var(--body);color:var(--ink)}body.lyB #geomap .ly-dl b{font-weight:700}body.lyB #geomap .ly-dl-f{color:#A4262C;font-weight:700}'+
 'body.lyB #geomap .ly-di{display:inline-block;vertical-align:1px;width:18px;height:18px;margin-left:6px;padding:0;border:1px solid var(--primary);border-radius:50%;background:#fff;color:var(--primary);font:700 11px/16px var(--heading);cursor:pointer;pointer-events:auto}body.lyB #geomap .ly-di:focus-visible{outline:2px solid var(--primary);outline-offset:2px}'+
 'body.lyB.geolookC #geomap.ly-v6 .geolb.geofarm{display:none!important}'+
 /* part p: the milk's switch and note */
 'body.lyB .ly-milk-sw{margin:2px 0 6px!important}body.lyB #ly-milk{height:28px;padding:0 12px;border:1px solid #3F6C9B;border-radius:6px;background:var(--paper);color:#3F6C9B;font:600 12.5px/1 var(--body);cursor:pointer}'+
 'body.lyB #ly-milk[aria-pressed="true"]{background:#EAF0F6}body.lyB #ly-milk:focus-visible{outline:2px solid var(--primary);outline-offset:2px}'+
 'body.lyB #ly-milk-note{margin:0 0 8px;padding:6px 9px;border-left:3px solid #3F6C9B;border-radius:4px;background:#F3F6FA;font-size:12.5px;line-height:17px}body.lyB #ly-milk-note[hidden]{display:none}'+
 'body.lyB #ly-milk-note p{margin:0 0 4px!important}body.lyB #ly-milk-note .tw-mark{padding:0 5px;font:700 11.5px/15px var(--body);margin-right:2px}body.lyB #ly-milk-farms[hidden]{display:none}body.lyB #ly-milk-farms #twin-farms{margin:2px 0 0;color:var(--muted)}'+
 'body.lyB #ly-cardlead{position:absolute;left:0;top:0;width:100%;height:100%;overflow:visible;pointer-events:none}body.lyB #ly-cardlead line{stroke:var(--pc,#6B4FBB);stroke-width:1.5}body.lyB #ly-cardlead circle{fill:var(--pc,#6B4FBB)}';
 document.head.appendChild(css)})();
/* ==== end L ==== */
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
