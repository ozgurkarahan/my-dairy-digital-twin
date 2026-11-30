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
