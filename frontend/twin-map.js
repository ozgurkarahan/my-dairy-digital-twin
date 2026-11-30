(function(){
"use strict";
var C=window.CHAIN;
var $=function(id){return document.getElementById(id)};
function esc(s){return String(s==null?'':s).replace(/[&<>"]/g,function(c){return{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]})}
function clamp(v,a,b){return Math.max(a,Math.min(b,v))}
function wrap(txt,maxc,maxl){var w=String(txt).split(/\s+/),lines=[],cur='';
  w.forEach(function(x){if((cur+' '+x).trim().length>maxc&&cur){lines.push(cur);cur=x}else cur=(cur+' '+x).trim()});
  if(cur)lines.push(cur);
  if(maxl&&lines.length>maxl){lines=lines.slice(0,maxl);var l=lines[maxl-1];lines[maxl-1]=(l.length>maxc-1?l.slice(0,maxc-1):l)+'\u2026'}
  return lines}
function kg(x,y,inner,cls,extra){return '<g class="kk '+(cls||'')+'" data-x="'+x+'" data-y="'+y+'" '+(extra||'')+'>'+inner+'</g>'}
function T(x,y,s,sz,cls,anc){var cd=/\d/.test(s)&&!/[a-z]{3,}/.test(s)?'cd':'',cc=((cls||'')+' '+cd).trim();return '<text x="'+x+'" y="'+y+'" font-size="'+(sz||13)+'"'+(cc?' class="'+cc+'"':'')+(anc?' text-anchor="'+anc+'"':'')+'>'+esc(s)+'</text>'}

/* ---------- barcodes ---------- */
var EL=['0001101','0011001','0010011','0111101','0100011','0110001','0101111','0111011','0110111','0001011'],EPAR=['LLLLLL','LLGLGG','LLGGLG','LLGGGL','LGLLGG','LGGLLG','LGGGLL','LGLGLG','LGLGGL','LGGLGL'];
function cmp(b){return b.replace(/[01]/g,function(c){return c==='0'?'1':'0'})}
function rev(b){return b.split('').reverse().join('')}
function ean13(code,x,y,u,hh){var d=code.split('').map(Number),b='101',i;
  for(i=1;i<=6;i++)b+=EPAR[d[0]].charAt(i-1)==='L'?EL[d[i]]:rev(cmp(EL[d[i]]));
  b+='01010';for(i=7;i<=12;i++)b+=cmp(EL[d[i]]);b+='101';
  var s='',run=0;for(i=0;i<=b.length;i++){if(b.charAt(i)==='1')run++;else{if(run){s+='<rect x="'+(x+(i-run)*u).toFixed(1)+'" y="'+y+'" width="'+(run*u).toFixed(1)+'" height="'+hh+'" fill="#16202F"/>';run=0}}}
  return s}
function bars(seed,x,y,w,hh){var s='',a=7,i,cx=x;for(i=0;i<seed.length;i++)a=(a*31+seed.charCodeAt(i))%9973;
  while(cx<x+w-2){a=(a*1103+12345)%9973;var bw=1+a%3;s+='<rect x="'+cx+'" y="'+y+'" width="'+bw+'" height="'+hh+'" fill="#16202F"/>';cx+=bw+1+(a>>3)%2}return s}

/* ---------- parties ---------- */
var PARTY={
 coop:{n:'Cooperative',c:'#0F6CBD'},farm:{n:'Farms',c:'#2E9E57'},log:{n:'Logistics',c:'#6B4FBB'},
 lab:{n:'Laboratories',c:'#0F9AA8'},sup:{n:'Suppliers',c:'#8A6A3A'},ret:{n:'Retail and wholesale',c:'#D6336C'},
 mfr:{n:'Food manufacturers',c:'#7A8B12'},con:{n:'Consumers',c:'#E0A100'},pub:{n:'Public authorities',c:'#44546A'},
 agent:{n:'The agents (stories only)',c:'#C2620A'}};
var GREY='#8A94A6';
var G2P={Cooperative:'coop',Farm:'farm',Logistics:'log',Laboratories:'lab',Suppliers:'sup',Retail:'ret',Customers:'mfr',Consumer:'con',Public:'pub'};
function gcol(g){return G2P[g]?PARTY[G2P[g]].c:GREY}
var ORGP={farm:'farm','hauler-milk':'log',dairy:'coop',copacker:'sup',tpl:'log',hauler:'log','retail-dc':'ret',wholesaler:'ret',cg:'mfr',store:'ret',consumer:'con',authority:'pub'};
var ACT={},STEP={},STAGE={},ORG={};
C.actors.forEach(function(a){ACT[a.id]=a});C.steps.forEach(function(s){STEP[s.id]=s});
C.stages.forEach(function(s){STAGE[s.id]=s});C.orgs.forEach(function(o){ORG[o.id]=o});
var STAGEP={S01:'farm',S02:'log',S03:'coop',S04:'coop',S05:'coop',S06:'coop',S07:'coop',S08:'coop',S09:'ret',S10:'ret',S11:'con',R:'pub'};
function pc(k){return PARTY[k].c}

/* ---------- layout (world 3300 x 1500) ---------- */
var FARMS=[[110,200],[370,215],[220,400],[450,330],[100,620],[360,600],[180,840],[420,1000],[120,1120],[330,1300]];
var FN=['F-0388','F-0436','F-0488','F-0519','F-0526','F-0412','F-0457','F-0503','F-0557','F-0579'];
var ROUTES=[['T-1034','M60 120C200 80 380 100 420 220C460 340 300 330 260 430C230 520 400 480 470 560C540 640 600 700 650 780',55],
 ['T-1031','M50 720C180 650 280 720 360 670C440 630 520 740 650 780',60],
 ['T-1040','M60 1340C200 1280 300 1200 340 1100C380 1000 330 940 420 900C500 860 580 840 650 780',50]];
var P=[
 {id:'farms',party:'farm',stage:'S01',org:'farm',name:'Member farms',sub:'10 shown',x:0,y:0,w:0,h:0,kind:'farms',lab:[290,60],mc:30,badge:[150,60]},
 {id:'tanker',party:'log',stage:'S02',org:'hauler-milk',name:'Milk tankers',x:600,y:900,w:130,h:64,kind:'tanker',lab:[600,945],mc:16},
 {id:'cold',party:'coop',stage:'S08',org:'dairy',name:'Cold store',x:2585,y:755,w:200,h:140,kind:'cold',lab:[2585,840],mc:14},
 {id:'dock',party:'log',org:'hauler',name:'Loading dock',x:2800,y:755,w:150,h:110,kind:'dock',lab:[2800,825],mc:14},
 {id:'dc',party:'ret',stage:'S09',org:'retail-dc',name:'Retailer distribution centre',x:3040,y:300,w:200,h:130,kind:'dc',lab:[3040,385],mc:14},
 {id:'wh',party:'ret',org:'wholesaler',name:'Wholesaler',x:3040,y:620,w:200,h:120,kind:'wh',lab:[3040,700],mc:16},
 {id:'outlets',party:'ret',name:'Small shops, restaurants, canteens, hospitals',x:3400,y:620,w:280,h:120,kind:'outlets',lab:[3400,700],mc:22},
 {id:'store',party:'ret',stage:'S10',org:'store',name:'Shops',x:3330,y:300,w:180,h:120,kind:'store',lab:[3330,380],mc:14},
 {id:'home',party:'con',stage:'S11',org:'consumer',name:'Homes',x:3620,y:300,w:180,h:130,kind:'home',lab:[3620,385],mc:12},
 {id:'cg',party:'mfr',org:'cg',name:'Food manufacturer',x:3040,y:940,w:200,h:120,kind:'factory',lab:[3040,1020],mc:10},
 {id:'own',party:'mfr',name:'Its own products',x:3330,y:940,w:180,h:110,kind:'ownprod',lab:[3330,1015],mc:14},
 {id:'mshops',party:'ret',name:'Shops (its products)',x:3620,y:940,w:180,h:120,kind:'store',lab:[3620,1020],mc:14},
 {id:'export',party:'log',name:'Export',sub:'Illustrative, not the chain data',x:3040,y:1260,w:220,h:110,kind:'export',lab:[3040,1335],mc:24},
 {id:'auth',party:'pub',org:'authority',name:'Food authority',x:2700,y:170,w:190,h:90,kind:'auth',lab:[2700,95],mc:16},
 {id:'cop',party:'sup',org:'copacker',name:'Co-packer or external store',x:1250,y:170,w:200,h:80,kind:'factory',lab:[1250,72],mc:16},
 {id:'tpl',party:'log',org:'tpl',name:'3PL warehouse',x:2740,y:470,w:180,h:80,kind:'whs',lab:[2740,525],mc:16},
 {id:'lab',party:'lab',name:'Laboratory',x:1790,y:1370,w:170,h:70,kind:'lab',lab:[1790,1416],mc:16},
 {id:'sup',party:'sup',name:'Suppliers',x:1150,y:1370,w:190,h:70,kind:'sup',lab:[1150,1412],mc:16},
 {id:'R',party:'pub',stage:'R',name:'Reverse path: recall desk',x:900,y:170,w:200,h:70,kind:'rec',lab:[900,225],mc:18}
];
var PL={};P.forEach(function(p){PL[p.id]=p});
var ROOMX={S03:730,S04:1070,S05:1410,S06:1750,S07:2090},ROOMY=330,ROOMW=330,ROOMH=960;
var ROOMN={S03:'Dairy intake',S04:'Separation and heat',S05:'Product making',S06:'Ripening and finishing',S07:'Packing and coding'};
var PANEL={S01:{x:560,y:40,w:260},S02:{x:480,y:980,w:220},S08:{x:2480,y:900,w:240},S09:{x:2950,y:420,w:215},S10:{x:3230,y:420,w:215},S11:{x:3520,y:420,w:230},R:{x:880,y:260,w:240}};
Object.keys(ROOMX).forEach(function(k){PANEL[k]={x:ROOMX[k]+10,y:380,w:310,room:true}});
var ROWH=34,STH=30,stPos={};
Object.keys(PANEL).forEach(function(sid){var pn=PANEL[sid];C.steps.filter(function(s){return s.stage===sid}).forEach(function(s,i){stPos[s.id]={x:pn.x,y:pn.y+i*ROWH,w:pn.w}})});

/* ---------- icons (nominal 150 x 90, centred) ---------- */
function crates(x,y,n,w,h){var s='';for(var i=0;i<n;i++)s+='<rect class="b" x="'+(x+i*(w+3))+'" y="'+y+'" width="'+w+'" height="'+h+'"/><rect class="t" x="'+(x+i*(w+3))+'" y="'+y+'" width="'+w+'" height="'+h+'"/>';return s}
var ICON={
 whs:function(){var d='';for(var i=0;i<4;i++)d+='<rect class="b" x="'+(-58+i*30)+'" y="2" width="22" height="38"/>';return '<rect class="b" x="-70" y="-30" width="140" height="70"/><rect class="t" x="-70" y="-30" width="140" height="16"/>'+d},
 cold:function(){var s='<rect class="b" x="-72" y="-44" width="144" height="88"/><path class="s" d="M-72-14H72M-72 16H72"/>';[-40,-10,20].forEach(function(y){for(var c=0;c<4;c++)s+='<rect class="t" x="'+(-66+c*35)+'" y="'+(y+2)+'" width="30" height="22"/><rect class="b" x="'+(-66+c*35)+'" y="'+(y+2)+'" width="30" height="22"/><rect x="'+(-58+c*35)+'" y="'+(y+10)+'" width="14" height="7" fill="#fff" stroke="var(--c)" stroke-width="1.2"/>'});return s},
 dock:function(){return '<rect class="b" x="-72" y="-36" width="70" height="72"/><rect class="t" x="-72" y="-36" width="70" height="72"/><rect class="b" x="-62" y="-10" width="50" height="46"/><g transform="translate(-30 14) scale(.62)">'+ICON.truck()+'</g><rect x="14" y="-38" width="56" height="72" fill="#fff" stroke="var(--c)" stroke-width="3"/><path class="s" d="M22-24H62M22-12H62M22 0H54M22 12H62M22 24H48" stroke-width="2.5"/>'},
 dc:function(){var d='';for(var i=0;i<3;i++)d+='<rect class="b" x="'+(-62+i*28)+'" y="-2" width="22" height="42"/>';var cg='';[34,56].forEach(function(x){cg+='<rect class="b" x="'+x+'" y="-4" width="20" height="44"/><path class="s" d="M'+x+' 10H'+(x+20)+'M'+x+' 24H'+(x+20)+'M'+(x+10)+' -4V40" stroke-width="1.8"/>'});return '<rect class="b" x="-70" y="-38" width="104" height="78"/><rect class="t" x="-70" y="-38" width="104" height="16"/>'+d+cg},
 wh:function(){var s='<rect class="b" x="-70" y="-42" width="140" height="84"/><path class="s" d="M-70-14H70M-70 14H70"/>';[-40,-12,16].forEach(function(y){s+=crates(-64,y+2,5,22,24)});return s},
 store:function(){var d='';for(var i=0;i<5;i++)d+='<rect class="'+(i%2?'b':'t')+'" x="'+(-66+i*26.4)+'" y="-36" width="26.4" height="20"/>';return '<rect class="b" x="-58" y="-16" width="116" height="56"/>'+d+'<path class="s" d="M-50 2H-12M-50 18H-12"/><rect x="-48" y="-8" width="8" height="10" fill="#F6D77A" stroke="var(--c)"/><rect x="-34" y="-8" width="8" height="10" fill="#F6D77A" stroke="var(--c)"/><rect x="-20" y="-8" width="8" height="10" fill="#F6D77A" stroke="var(--c)"/><rect class="b" x="6" y="8" width="44" height="32"/><rect class="t" x="14" y="-6" width="26" height="14"/>'},
 home:function(){return '<polygon class="b" points="-66,-6 -20,-44 26,-6"/><rect class="b" x="-58" y="-6" width="76" height="46"/><rect class="b" x="-20" y="8" width="18" height="32"/><rect class="b" x="30" y="-12" width="38" height="52" rx="4"/><path class="s" d="M30 8H68"/><rect x="40" y="14" width="18" height="20" rx="2" fill="#F6D77A" stroke="var(--c)" stroke-width="2"/>'+ean13('0614141000128',41,24,.18,9)},
 truck:function(){return '<rect class="b" x="-72" y="-30" width="88" height="46" rx="4"/><rect class="t" x="-72" y="-30" width="88" height="46"/><path class="b" d="M22-14h26l20 16v14H22z"/><circle class="w" cx="-48" cy="20" r="9"/><circle class="w" cx="-14" cy="20" r="9"/><circle class="w" cx="46" cy="20" r="9"/>'},
 tanker:function(){return '<rect class="b" x="-72" y="-26" width="96" height="40" rx="20"/><rect class="t" x="-72" y="-26" width="96" height="40" rx="20"/><path class="b" d="M30-12h24l18 14v12H30z"/><circle class="w" cx="-48" cy="20" r="9"/><circle class="w" cx="-6" cy="20" r="9"/><circle class="w" cx="52" cy="20" r="9"/><path class="s" d="M-50-6h50"/>'},
 factory:function(){return '<rect class="b" x="38" y="-44" width="16" height="48"/><rect class="b" x="-62" y="-8" width="124" height="48"/><polygon class="t" points="-62,-8 -62,-30 -30,-8 -30,-30 2,-8 2,-30 34,-8"/><polygon class="b" points="-62,-8 -62,-30 -30,-8 -30,-30 2,-8 2,-30 34,-8"/><rect class="b" x="-14" y="14" width="28" height="26"/>'},
 outlets:function(){var d='';[-57,-19,19,57].forEach(function(x,i){d+='<polygon class="b" points="'+(x-18)+',-4 '+x+',-26 '+(x+18)+',-4"/><rect class="b" x="'+(x-15)+'" y="-4" width="30" height="40"/><rect class="'+(i%2?'t':'b')+'" x="'+(x-5)+'" y="12" width="10" height="24"/>'});return d},
 export:function(){return '<circle class="b" cx="-14" cy="0" r="38"/><ellipse class="s" cx="-14" cy="0" rx="16" ry="38"/><path class="s" d="M-52 0H24M-46-18H18M-46 18H18"/><path class="f" d="M30-14l36 14-36 14z"/>'},
 auth:function(){var d='';for(var i=0;i<4;i++)d+='<rect class="b" x="'+(-44+i*29)+'" y="-12" width="12" height="42"/>';return '<polygon class="b" points="-62,-12 0,-42 62,-12"/><polygon class="t" points="-62,-12 0,-42 62,-12"/>'+d+'<rect class="b" x="-66" y="30" width="132" height="10"/>'},
 lab:function(){return '<path class="b" d="M-14-40L-14-10L-38 32Q-42 42 -30 42L30 42Q42 42 38 32L14-10L14-40Z"/><path class="t" d="M-24 14L24 14L38 32Q42 42 30 42L-30 42Q-42 42 -38 32Z"/><circle class="f" cx="-6" cy="28" r="3"/><circle class="f" cx="8" cy="22" r="2.5"/>'},
 sup:function(){return '<rect class="b" x="-66" y="2" width="56" height="38"/><rect class="b" x="-4" y="2" width="56" height="38"/><rect class="b" x="-36" y="-36" width="56" height="38"/><rect class="t" x="-36" y="-36" width="56" height="38"/><path class="s" d="M-66 2L-10 40M-4 2L52 40"/>'},
 rec:function(){return '<path class="s" d="M-28 -8A30 30 0 0 1 26 -18"/><path class="f" d="M34 -30L36 -6L14 -14z"/><path class="s" d="M28 10A30 30 0 0 1 -26 20"/><path class="f" d="M-34 32L-36 8L-14 16z"/>'}
};
var RICON={
 S03:'<rect class="b" x="-16" y="-30" width="32" height="56" rx="12"/><path class="s" d="M-16 -6H16M-16 12H16"/>',
 S04:'<rect class="b" x="-8" y="-34" width="16" height="50" rx="8"/><circle class="b" cx="0" cy="22" r="14"/><circle class="f" cx="0" cy="22" r="8"/>',
 S05:'<path class="b" d="M-30 -20L30 -20L22 30L-22 30Z"/>',
 S06:'<ellipse class="b" cx="0" cy="18" rx="30" ry="11"/><ellipse class="b" cx="0" cy="-8" rx="22" ry="8"/>',
 S07:'<rect class="b" x="-30" y="-14" width="60" height="44"/><path class="s" d="M-30 0H30M0 -14V0"/>'};

/* production line drawings (nominal +-60) */
var IC={
 bay:function(){return '<g transform="translate(-8 6) scale(.62)">'+ICON.tanker()+'</g><path class="s" d="M24 8H46V34"/><circle class="f" cx="46" cy="36" r="4"/><path class="s" d="M-60 40H60"/>'},
 silo:function(){return '<rect class="b" x="-24" y="-36" width="48" height="82" rx="4"/><path class="b" d="M-24-36Q0-62 24-36Z"/><rect class="t" x="-24" y="2" width="48" height="44"/><path class="s" d="M-24-8H24M-24 20H24M34-30V46M34-30h6M34-6h6M34 18h6M34 42h6"/>'},
 past:function(){var s='';for(var i=0;i<9;i++)s+='<rect class="b" x="'+(-52+i*8)+'" y="-26" width="5" height="58" rx="2"/>';return '<rect class="t" x="-56" y="-32" width="84" height="70" rx="4"/>'+s+'<path class="s" d="M-56-12H-72M28 18H46"/><rect class="b" x="40" y="-52" width="12" height="42" rx="6"/><rect x="44" y="-42" width="4" height="30" fill="#D13438"/><circle cx="46" cy="-4" r="10" fill="#D13438" stroke="var(--c)" stroke-width="3"/>'},
 vat:function(){var s='';[[-26,0],[-8,6],[10,0],[26,8],[-16,18],[8,20]].forEach(function(q){s+='<rect x="'+q[0]+'" y="'+q[1]+'" width="14" height="12" rx="2" fill="#FFF3C4" stroke="var(--c)" stroke-width="1.5"/>'});return '<path class="b" d="M-46-20H46L34 40H-34Z"/><path class="t" d="M-44-6H44L34 40H-34Z"/>'+s+'<rect class="b" x="-52" y="-26" width="104" height="9" rx="4"/><path class="s" d="M0-50V12M-14 12H14"/>'},
 brine:function(){return '<rect class="b" x="-54" y="-8" width="108" height="50" rx="6"/><rect class="t" x="-54" y="4" width="108" height="38" rx="4"/><path class="s" d="M-46 14q6-5 12 0t12 0t12 0t12 0t12 0t12 0t12 0t12 0" stroke-width="2"/><ellipse cx="-28" cy="-2" rx="17" ry="8" fill="#F6D77A" stroke="var(--c)" stroke-width="2.5"/><ellipse cx="0" cy="2" rx="17" ry="8" fill="#F6D77A" stroke="var(--c)" stroke-width="2.5"/><ellipse cx="28" cy="-2" rx="17" ry="8" fill="#F6D77A" stroke="var(--c)" stroke-width="2.5"/>'},
 ripen:function(){var s='';[-16,14,44].forEach(function(y){s+='<path class="s" d="M-48 '+y+'H48" stroke-width="3"/>';[-30,0,30].forEach(function(x){s+='<ellipse cx="'+x+'" cy="'+(y-7)+'" rx="12" ry="6" fill="#F6D77A" stroke="var(--c)" stroke-width="2"/>'})});return '<rect class="b" x="-54" y="-46" width="108" height="94" rx="6"/>'+s},
 slice:function(){var s='';for(var i=0;i<5;i++)s+='<rect x="'+(24+i*4)+'" y="'+(4+i*7)+'" width="30" height="5" rx="1" fill="#F6D77A" stroke="var(--c)" stroke-width="1.5"/>';return '<rect class="b" x="-52" y="-6" width="66" height="46" rx="6"/><rect class="t" x="-52" y="-6" width="66" height="46" rx="6"/><rect x="-64" y="12" width="16" height="22" rx="2" fill="#F6D77A" stroke="var(--c)" stroke-width="2"/><circle class="b" cx="-8" cy="-20" r="22"/><path class="s" d="M-8-20L-24-28M-8-20L2-40M-8-20L12-10M-8-20L-14 0" stroke-width="2"/><circle class="f" cx="-8" cy="-20" r="4"/>'+s},
 pack:function(){return '<path class="b" d="M-34-6H34V24H-34Z"/><rect class="t" x="-34" y="-6" width="68" height="30"/><path class="s" d="M-34-6L-24-22H24L34-6"/><rect class="b" x="-58" y="28" width="116" height="12" rx="6"/><circle class="w" cx="-50" cy="34" r="6"/><circle class="w" cx="50" cy="34" r="6"/><rect class="b" x="-50" y="14" width="22" height="12" rx="2"/><rect class="b" x="30" y="14" width="22" height="12" rx="2"/>'},
 grate:function(){var s='';for(var i=0;i<6;i++)s+='<path d="M'+(22+i*6)+' '+(6+i*5)+'q3 3 6 0" stroke="var(--c)" stroke-width="2" fill="none"/>';return '<rect class="b" x="-52" y="-6" width="66" height="46" rx="6"/><rect class="t" x="-52" y="-6" width="66" height="46" rx="6"/><circle class="b" cx="-8" cy="-20" r="22"/><circle cx="-8" cy="-20" r="13" fill="none" stroke="var(--c)" stroke-width="2" stroke-dasharray="2 4"/><circle class="f" cx="-8" cy="-20" r="4"/>'+s},
 coder:function(t){return '<rect class="b" x="-16" y="-46" width="32" height="24" rx="4"/><path class="s" d="M0-22V6M-6 -2L0 6L6 -2"/><rect class="b" x="-32" y="12" width="64" height="26" rx="3"/><text x="-27" y="30" font-size="10" font-weight="700" fill="var(--c)" style="font-family:Consolas,monospace">'+(t||'')+'</text><rect class="b" x="-58" y="40" width="116" height="8" rx="4"/>'},
 case:function(){return '<path class="b" d="M-38-14L-26-30H42L30-14Z"/><rect class="b" x="-38" y="-14" width="68" height="54"/><rect class="t" x="-38" y="-14" width="68" height="54"/><rect class="b" x="-24" y="2" width="38" height="26"/><path class="s" d="M-19 8H9M-19 14H3M-19 20H7" stroke-width="2"/>'},
 pallet:function(){var s='';for(var r=0;r<2;r++)for(var c=0;c<3;c++)s+='<rect class="b" x="'+(-52+c*35)+'" y="'+(-22+r*25)+'" width="34" height="24"/><rect class="t" x="'+(-52+c*35)+'" y="'+(-22+r*25)+'" width="34" height="24"/>';return s+'<rect class="b" x="-56" y="30" width="112" height="8"/><path class="b" d="M-52 38v8h12v-8M-6 38v8h12v-8M40 38v8h12v-8"/><rect x="-2" y="-14" width="22" height="14" fill="#fff" stroke="var(--c)" stroke-width="2"/>'}
};
ICON.ownprod=function(){return IC.case()};
var LINE='M700 755H1320C1370 755 1370 1030 1420 1030H2160Q2200 1030 2200 990V795Q2200 755 2240 755H2485';
function lrt(fy,row){return 'M1700 '+fy+'H1740C1770 '+fy+' 1760 '+row+' 1800 '+row+'H2200'}
var RDEF=[['r-trunk','M700 755H1320'],['r-fa','M1320 755H1360Q1400 755 1400 715V620Q1400 580 1440 580H1700'],['r-fb','M1320 755H1360Q1400 755 1400 795V990Q1400 1030 1440 1030H1700'],
 ['r-l1',lrt(580,515)],['r-l2',lrt(580,645)],['r-l4',lrt(1030,900)],['r-l3',lrt(1030,1030)],['r-l5',lrt(1030,1160)],['r-bus','M2200 515V1160'],['r-tail','M2200 755H2450']];
/* [icon, stage, step id, x, y, name, sub, instance id, icon scale, coder text] */
var IT=[['bay','S03','S03-screen',800,755,'Tanker bay','','bay',.8],['silo','S03','S03-silo',940,755,'Silo','S2: T-1031, T-1034','silo',.8],['past','S04','S04-past',1080,755,'Pasteuriser','72 \u00b0C, 15 s','past',.8],['vat','S05','S05-cheese',1220,755,'Cheese vat','Vat 2: M2609-14','vat',.8],
 ['brine','S06','S06-brine',1495,580,'Brine bath','hall A','brA',.62],['ripen','S06','S06-ripen',1625,580,'Ripening room','hall A','rpA',.62],
 ['slice','S06','S06-slice',1840,515,'Slicer 1','','sl1',.62],['pack','S07','S07-wrap',1960,515,'Packing 1','','pk1',.62],['coder','S07','S07-code',2080,515,'Coder 1','','cd1',.62,''],
 ['slice','S06','S06-slice',1840,645,'Slicer 2','','sl2',.62],['pack','S07','S07-wrap',1960,645,'Packing 2','','pk2',.62],['coder','S07','S07-code',2080,645,'Coder 2','','cd2',.62,''],
 ['brine','S06','S06-brine',1495,1030,'Brine bath','B2','brB',.62],['ripen','S06','S06-ripen',1625,1030,'Ripening room','R4','rpB',.62],
 ['slice','S06','S06-slice',1840,900,'Slicer 4','','sl4',.62],['pack','S07','S07-wrap',1960,900,'Packing 4','','pk4',.62],['coder','S07','S07-code',2080,900,'Coder 4','','cd4',.62,''],
 ['slice','S06','S06-slice',1840,1030,'Slicer 3','','sl3',.62],['pack','S07','S07-wrap',1960,1030,'Packing 3','','pk3',.62],['coder','S07','S07-code',2080,1030,'Coder 3','','cd3',.62,'L263053'],
 ['grate','S06','S06-slice',1840,1160,'Grater','','gr5',.62],['pack','S07','S07-wrap',1960,1160,'Packing 5','','pk5',.62],['coder','S07','S07-code',2080,1160,'Coder 5','','cd5',.62,''],
 ['case','S07','S07-pallet',2280,755,'Case','','case',.8],['pallet','S07','S07-pallet',2380,755,'Pallet','','pallet',.8]];

/* ---------- handoff paths ---------- */
var H={
 'farm>hauler-milk':{d:'M560 780H640',s:.5},
 'hauler-milk>dairy':{d:'M640 780C675 780 680 755 705 755',s:.5},
 'dairy>hauler':{d:'M2685 755H2725',s:.5},
 'dairy>copacker':{d:'M1250 300V212',s:.5},
 'dairy>tpl':{d:'M2585 685V560Q2585 470 2650 470',s:.5},
 'dairy>cg':{d:'M2875 755H2905V920Q2905 940 2925 940H2940',s:.1,from:'hauler'},
 'hauler>retail-dc':{d:'M2875 755H2905V320Q2905 300 2925 300H2940',s:.5},
 'hauler>wholesaler':{d:'M2875 755H2905V640Q2905 620 2925 620H2940',s:.5},
 'retail-dc>store':{d:'M3140 300H3240',s:.5},
 'store>consumer':{d:'M3420 300H3530',s:.5}
};
var DECO={
 'wholesaler>outlets':{d:'M3140 620H3260',a:'ret',b:'ret',s:.5,t:'Wholesaler to its own customers (from the storyboard)'},
 'hauler>export':{d:'M2875 755H2905V1240Q2905 1260 2925 1260H2930',a:'log',b:'log',s:.5,t:'Export route (illustrative)'},
 'cg>own':{d:'M3140 940H3240',a:'mfr',b:'mfr',s:.5,t:'The cheese goes into the manufacturer\u2019s own products'},
 'own>mshops':{d:'M3420 940H3530',a:'mfr',b:'ret',s:.5,t:'Its products go to shops'},
 'sup>dairy':{d:'M1150 1335V1312',a:'sup',b:'coop',s:.5,t:'Suppliers deliver ingredients and packaging'},
 'slicer>lab':{d:'M1790 1075V1335',a:'coop',b:'lab',s:.5,t:'Swabs go to the lab'},
 'line':{d:LINE,a:'coop',b:'coop',s:.25,t:'Production line: milk, then cheese'},
 'tpl>spine':{d:'M2830 470H2905',a:'log',b:'log',s:.5,t:'3PL to the distribution spine',nodots:1},
 'auth>dairy':{d:'M2605 170C2500 170 2450 220 2420 300',a:'pub',b:'pub',s:.5,t:'Notification to the authority',nodots:1}
};
var pathList=[];
Object.keys(H).forEach(function(k){var f=k.split('>')[0],t=k.split('>')[1];if(H[k].from)f=H[k].from;
  pathList.push({key:k,d:H[k].d,a:pc(ORGP[f]),b:pc(ORGP[t]),s:H[k].s,hand:1})});
Object.keys(DECO).forEach(function(k){var o=DECO[k];pathList.push({key:k,d:o.d,a:pc(o.a),b:pc(o.b),s:o.s,deco:1,nodots:o.nodots,t:o.t})});
pathList.forEach(function(p){if(p.key==='line'){p.a='#9CC4F0';p.b='#E8B422';p.ghost=1;p.sp=70}});

/* ---------- build world ---------- */
var out=[];
out.push('<rect x="-4000" y="-4000" width="11800" height="9740" fill="#F3F6FB"/>');
out.push('<g fill="none" stroke="#E4EAF3" stroke-width="18" stroke-linecap="round" stroke-linejoin="round">'+ROUTES.map(function(r){return '<path d="'+r[1]+'"/>'}).join('')+'</g>');
[[180,300,'ret'],[500,290,'ret'],[820,280,'mfr'],[1140,270,'log']].forEach(function(q){out.push('<rect x="2925" y="'+q[0]+'" width="835" height="'+q[1]+'" rx="18" fill="'+pc(q[2])+'" fill-opacity=".05"/>')});
out.push('<rect class="cx" x="700" y="300" width="1750" height="1010" rx="22" fill="#EAF3FC" stroke="#0F6CBD" stroke-width="3"/>');
out.push('<rect id="hallA" x="1430" y="405" width="710" height="300" rx="14" fill="#F4F8FD" stroke="#9CC4F0" stroke-width="2"/><rect id="hallB" x="1430" y="790" width="710" height="450" rx="14" fill="#F4F8FD" stroke="#9CC4F0" stroke-width="2"/>');
out.push('<g fill="none" stroke="#E6EFF9" stroke-width="14" stroke-linecap="round" stroke-linejoin="round" opacity=".9">'+RDEF.map(function(q){return '<path data-rid="'+q[0]+'" d="'+q[1]+'"/>'}).join('')+'</g>');
pathList.forEach(function(p,i){out.push('<path id="hp'+i+'" class="hand'+(p.deco?' deco':'')+'" data-hk="'+p.key+'"'+(p.ghost?' style="opacity:0;pointer-events:none"':'')+' d="'+p.d+'"><title>'+esc(p.t||'')+'</title></path>')});
out.push('<path d="'+LINE+'" fill="none" stroke="#D9E7F7" stroke-width="26" stroke-linecap="round" stroke-linejoin="round" opacity=".8"/>');
function farmSVG(fx,fy,k){var fl=k%2?-1:1;
  return '<g transform="translate('+fx+' '+fy+')"><polygon class="b" points="-36,-28 0,-52 36,-28"/><rect class="b" x="-30" y="-28" width="60" height="30"/><rect class="t" x="-30" y="-28" width="60" height="30"/><rect class="b" x="-6" y="-14" width="12" height="16"/><rect class="b" x="38" y="-30" width="16" height="32" rx="8"/><path class="s" d="M42 -18h8"/>'+
   '<use href="#cow" transform="translate(-30 24) scale(.7)"/><use href="#cow" transform="translate(2 32) scale('+(fl*.7)+' .7)"/><use href="#cow" transform="translate(32 22) scale(-.7 .7)"/></g>'}
P.forEach(function(p){
  var c=pc(p.party),inner='';
  if(p.kind==='farms'){FARMS.forEach(function(f,i){inner+=farmSVG(f[0],f[1],i)})}
  else{inner='<rect class="plate" x="'+(-p.w/2)+'" y="'+(-p.h/2)+'" width="'+p.w+'" height="'+p.h+'" rx="14"/>';var sc=Math.min((p.w-20)/150,(p.h-10)/90);inner+='<g transform="scale('+sc.toFixed(3)+')">'+ICON[p.kind]()+'</g>'}
  out.push('<g class="pl" data-id="'+p.id+'" data-party="'+p.party+'" data-click="1" style="--c:'+c+'" transform="translate('+p.x+' '+p.y+')">'+inner+'<title>'+esc(p.name+' ('+PARTY[p.party].n+')')+'</title></g>')});
Object.keys(ROOMX).forEach(function(sid){var x=ROOMX[sid];
  out.push('<g class="room" data-id="'+sid+'" data-party="coop" data-click="1" style="--c:'+pc('coop')+'"><rect class="rb" x="'+x+'" y="'+ROOMY+'" width="'+ROOMW+'" height="'+ROOMH+'" rx="10"/><g class="r1" transform="translate('+(x+ROOMW/2)+' 800)"><g class="pl" style="--c:'+pc('coop')+'">'+RICON[sid]+'</g></g></g>')});
/* labels */
var lab=[];
P.forEach(function(p){var lines=wrap(p.name,p.mc,3),t='';
  lines.forEach(function(l,i){t+='<text x="0" y="'+(i*14+10)+'" text-anchor="middle" font-size="12">'+esc(l)+'</text>'});
  if(p.sub)wrap(p.sub,24,2).forEach(function(l,i){t+='<text class="sub'+(p.id==='export'?' minor':'')+'" x="0" y="'+((lines.length+i)*14+10)+'" text-anchor="middle" font-size="10.5">'+esc(l)+'</text>'});
  lab.push('<g class="lbl" data-id="'+p.id+'" data-party="'+p.party+'" style="--c:'+pc(p.party)+'">'+kg(p.lab[0],p.lab[1],t)+'</g>');
  if(p.stage){var bx=p.badge?p.badge[0]:p.x-p.w/2+4,by=p.badge?p.badge[1]:p.y-p.h/2+4;
    lab.push('<g class="lbl" data-id="'+p.id+'" data-party="'+p.party+'" style="--c:'+pc(p.party)+'">'+kg(bx,by,'<circle r="11" fill="'+pc(p.party)+'"/><text x="0" y="4.2" text-anchor="middle" font-size="12" style="paint-order:normal;stroke:none;fill:#fff">'+(p.stage==='R'?'R':STAGE[p.stage].n)+'</text>')+'</g>')}});
FARMS.forEach(function(f,i){lab.push('<g class="lbl minor" data-id="farms" data-party="farm" style="--c:#2E8B3A">'+kg(f[0],f[1]+62,'<text text-anchor="middle" x="0" y="10" font-size="11">'+FN[i]+'</text>')+'</g>')});
Object.keys(ROOMX).forEach(function(sid){var x=ROOMX[sid],lines=wrap(ROOMN[sid],11,3),t='';
  lines.forEach(function(l,i){t+='<text x="0" y="'+(i*14)+'" text-anchor="middle" font-size="12">'+esc(l)+'</text>'});
  lab.push('<g class="lbl lvl1" data-id="'+sid+'" data-party="coop" style="--c:'+pc('coop')+'">'+kg(x+ROOMW/2,870,t)+'</g>');
  lab.push('<g class="hdr" data-id="'+sid+'" data-party="coop" style="--c:'+pc('coop')+'" opacity="0"><text x="'+(x+ROOMW/2)+'" y="'+(ROOMY+30)+'" text-anchor="middle" font-size="12.5" font-weight="700" fill="'+pc('coop')+'">'+STAGE[sid].n+'  '+esc(wrap(ROOMN[sid],24,1)[0])+'</text></g>')});
lab.push('<g class="lbl" data-id="dairyname" style="--c:'+pc('coop')+'">'+kg(720,1288,'<text x="0" y="0" font-size="13" text-anchor="start">The cooperative\u2019s dairy</text>')+'</g>');
lab.push('<g class="lbl" data-id="S06" style="--c:'+pc('coop')+'">'+kg(1446,432,'<text x="0" y="0" text-anchor="start">Hall A</text>')+'</g>');
lab.push('<g class="lbl" data-id="S06" style="--c:'+pc('coop')+'">'+kg(1446,817,'<text x="0" y="0" text-anchor="start">Hall B</text>')+'</g>');
[432,817].forEach(function(y){[['slicer',1840],['packing',1960],['coder',2080]].forEach(function(q){lab.push('<g class="lbl sm mid" data-id="S06" style="--c:'+pc('coop')+'">'+kg(q[1],y,'<text class="sub" x="0" y="0" text-anchor="middle">'+q[0]+'</text>')+'</g>')})});
[[515,'Line 1'],[645,'Line 2'],[900,'Line 4'],[1030,'Line 3'],[1160,'Line 5']].forEach(function(q){lab.push('<g class="lbl sm" data-id="S06" style="--c:'+pc('coop')+'">'+kg(1795,q[0]-14,'<text x="0" y="0" text-anchor="end">'+q[1]+'</text>')+'</g>')});
[[200,'Retailer','dc','ret'],[520,'Wholesaler','wh','ret'],[840,'Food manufacturer','cg','mfr'],[1160,'Export','export','log']].forEach(function(q){lab.push('<g class="lbl sm" data-id="lane" data-party="'+q[3]+'" style="--c:'+pc(q[3])+'">'+kg(2940,q[0],'<text x="0" y="0" text-anchor="start">'+q[1].toUpperCase()+'</text>')+'</g>')});
out=out.concat(lab);
/* production steps (instances) */
var lineS='<g class="line">';
IT.forEach(function(q){var sc=q[8],t='',nm=wrap(q[5],11,2);nm.forEach(function(l,i){t+='<text class="mid" x="0" y="'+(i*14+10)+'" text-anchor="middle" font-size="12">'+esc(l)+'</text>'});
  if(q[6])wrap(q[6],14,2).forEach(function(l,i){t+='<text class="sub dsub mid" x="0" y="'+((nm.length+i)*14+10)+'" text-anchor="middle" font-size="10.5">'+esc(l)+'</text>'});
  lineS+='<g class="it pl" data-id="'+q[1]+'" data-iid="'+q[7]+'" data-party="coop" data-step="'+q[2]+'" transform="translate('+q[3]+' '+q[4]+') scale('+sc+')" style="--c:'+pc('coop')+'"><rect class="ring" x="-64" y="-60" width="128" height="122" rx="12"/><rect class="sr" x="-68" y="-64" width="136" height="130" rx="14"/>'+(q[0]==='coder'?IC.coder(q[9]):IC[q[0]]())+'<title>'+esc(q[5])+'</title></g>';
  lineS+='<g class="lbl" data-id="'+q[1]+'" data-iid="'+q[7]+'" data-party="coop" style="--c:'+pc('coop')+'">'+kg(q[3],q[4]+54*sc+8,t)+'</g>'});
out.push(lineS+'</g>');
/* all-steps panels */
(function(){var s='';Object.keys(PANEL).forEach(function(sid){var pn=PANEL[sid],col=pc(STAGEP[sid]);if(sid==='R')col='#44546A';
  s+='<g class="panel" data-stage="'+sid+'" opacity="0" style="--c:'+col+'">'+(pn.room?'':'<text x="'+pn.x+'" y="'+(pn.y-8)+'" font-size="11" font-weight="700" fill="'+col+'">'+(sid==='R'?'R':STAGE[sid].n)+'  '+esc(STAGE[sid].name)+'</text>');
  C.steps.filter(function(x){return x.stage===sid}).forEach(function(stp){var q=stPos[stp.id],nm=stp.identity.length,tw=q.w-14-nm*12,mc=Math.floor(tw/5.6),lines=wrap(stp.name,mc,2),t='';
    lines.forEach(function(l,i){t+='<text x="7" y="'+(lines.length===1?18:12+i*10.5)+'">'+esc(l)+'</text>'});
    var m='';stp.identity.forEach(function(k,i){m+='<g class="mk" transform="translate('+(q.w-9-(nm-1-i)*12)+' '+(STH/2)+')"><circle r="5.4"/><text x="0" y="2.6" text-anchor="middle">'+esc(k.mark)+'</text></g>'});
    var ch=(stp.families.indexOf('*')>=0||stp.families.indexOf('softch')>=0||stp.families.indexOf('hardch')>=0)?1:0;
    s+='<g class="st" data-step="'+stp.id+'" data-ch="'+ch+'" transform="translate('+q.x+' '+q.y+')"><rect width="'+q.w+'" height="'+STH+'" rx="6"/>'+t+m+'<title>'+esc(stp.name)+'</title></g>'});
  s+='</g>'});out.push(s)})();
/* system pills */
function pillW(t,fs){return t.length*fs*.56+16}
function pill(x,y,t,cls,fs,extra){fs=14;var w=pillW(t,fs);
  return kg(x,y,'<g class="pill '+(cls||'')+'"><rect x="'+(-w/2)+'" y="-11" width="'+w+'" height="22" rx="11"/><text x="0" y="4.2" text-anchor="middle" font-size="'+fs+'">'+esc(t)+'</text></g>',(cls||'')+' '+(extra||''))}
function pillS(x,y,t,cls){var w=pillW(t,14);return kg(x,y,'<g class="pill '+(cls||'')+'"><rect x="'+(-w/2)+'" y="-11" width="'+w+'" height="22" rx="11"/><text x="0" y="4.2" text-anchor="middle" font-size="14">'+esc(t)+'</text></g>',(cls||''),'data-km="0.7"')}
var SYS=[['ERP: stock and sales',900,345],['MES: production',1500,345],['Maintenance: repairs, cleaning',2100,345],['WMS: warehouse',2585,900],['Lab system: results',2140,1372]];
var sysh='<g class="sysl">';SYS.forEach(function(s){sysh+=pill(s[1],s[2],s[0],'sys',12,'sys')});out.push(sysh+'</g>');
out.push('<g data-id="export" data-party="log">'+pill(3330,1225,'UK','',14)+pill(3330,1295,'Gulf','',14)+'</g>');
/* moving tankers */
var TRK='';ROUTES.forEach(function(q,i){TRK+='<path id="rt'+i+'" d="'+q[1]+'" fill="none" stroke="none"/><g id="trk'+i+'" class="pl" style="--c:#6B4FBB"><g transform="scale(.5)">'+ICON.tanker()+'</g></g><g id="tl'+i+'" class="tlab"><rect x="-33" y="-12" width="66" height="24" rx="12"/><text x="0" y="5" text-anchor="middle">'+q[0]+'</text></g>'});
out.push('<g id="spurs"></g><g id="dots"></g>'+TRK);
/* lot grid */
var GRIDHTML='';var GX=58,GY=44,CW=36,CH=26,NL=['Line 1','Line 2','Line 3','Line 4','Line 5'],DL=['\u22127','\u22126','\u22125','\u22124','\u22123','\u22122','\u22121','0','+1','+2'];
(function(){var s='<g id="lotgrid">'+T(0,16,'The 100 lots: 5 lines, 10 days, 2 shifts',14,'gt');
  s+=T(GX-6,GY-8,'Day',13,'gd','end');
  DL.forEach(function(d,i){s+=T(GX+i*CW+CW/2-1,GY-8,d,13,'gd')});
  NL.forEach(function(n,l){s+=T(GX-6,GY+l*CH+CH/2+5,n,13,'gl','end')});
  for(var l=0;l<5;l++)for(var d=0;d<10;d++)s+='<g class="gc" id="gc'+l+'_'+d+'" transform="translate('+(GX+d*CW)+' '+(GY+l*CH)+')"><rect width="'+(CW-3)+'" height="'+(CH-2)+'" rx="4"/><text x="'+((CW-3)/2)+'" y="'+((CH-2)/2+5)+'"></text></g>';
  s+='<g id="gcnt"></g><g id="gev"></g></g>';GRIDHTML=s})();
out.push('<g id="dyn"></g>');
var world=$('world');world.innerHTML=out.join('');$('gpan').innerHTML='<svg id="gsvg" viewBox="0 0 420 380">'+GRIDHTML+'</svg>';

/* ---------- dots ---------- */
var SVGNS='http://www.w3.org/2000/svg',dotsG=$('dots'),dots=[];
function addDots(p,el,n){var len=el.getTotalLength();n=n||Math.max(2,Math.round(len/120));
  for(var j=0;j<n;j++){var g=document.createElementNS(SVGNS,'g');g.setAttribute('class','dot');g.innerHTML='<circle r="5.5" fill="'+p.a+'"/>';dotsG.appendChild(g);
    dots.push({g:g,c:g.firstChild,p:p,el:el,len:len,ph:j/n+(p.ph0||0),sp:p.sp||(p.deco?90:110)})}}
pathList.forEach(function(p,i){if(p.nodots)return;addDots(p,$('hp'+i))});
/* spurs: farm tank to nearest road point */
(function(){var spurs=$('spurs'),rs=ROUTES.map(function(r,i){var e=$('rt'+i),L=e.getTotalLength(),Q=[];for(var s=0;s<=L;s+=20)Q.push(e.getPointAtLength(s));return Q});/* each road measured once, not once per farm */
  FARMS.forEach(function(f,i){var tx=f[0]+46,ty=f[1]-14,best=1e9,bp=null;
    rs.forEach(function(Q){for(var k=0;k<Q.length;k++){var q=Q[k],d=(q.x-tx)*(q.x-tx)+(q.y-ty)*(q.y-ty);if(d<best){best=d;bp=q}}});
    var el=document.createElementNS(SVGNS,'path');el.setAttribute('d','M'+tx+' '+ty+'L'+bp.x.toFixed(0)+' '+bp.y.toFixed(0));el.setAttribute('style','opacity:0');spurs.appendChild(el);
    addDots({a:pc('farm'),b:pc('log'),s:.9,sp:35+(i%5)*5,ph0:i/18,deco:1},el,1)})})();
var RP=ROUTES.map(function(q,i){var e=$('rt'+i);return {el:e,len:e.getTotalLength(),g:$('trk'+i),l:$('tl'+i),sp:q[2]}});

/* ---------- camera ---------- */
var svg=$('map'),stage=$('stage');
var cam={cx:1900,cy:870,w:3800},tween=null,dirty=true,SW=1,SH=1,scale=.4,K=1;
var kks=[];
function sizeUpdate(){var r=svg.getBoundingClientRect();SW=Math.max(1,r.width);SH=Math.max(1,r.height);dirty=true}
function fitW(){return Math.max(3800,1740*SW/SH)}
function vbOf(c){var h=c.w*SH/SW;return{x:c.cx-c.w/2,y:c.cy-h/2,w:c.w,h:h}}
var cardOpen=false;
function applyCam(){
  var v=vbOf(cam);svg.setAttribute('viewBox',v.x.toFixed(2)+' '+v.y.toFixed(2)+' '+v.w.toFixed(2)+' '+v.h.toFixed(2));
  scale=SW/v.w;K=clamp(1/scale,.4,2.3);
  var i,ds=svg.querySelectorAll('.dsub');for(i=0;i<ds.length;i++)ds[i].style.display=scale<.9?'none':'';
  var md=svg.querySelectorAll('.mid');for(i=0;i<md.length;i++)md[i].style.display=scale<.45?'none':'';
  var mn=svg.querySelectorAll('.minor');for(i=0;i<mn.length;i++)mn[i].style.display=scale<.8?'none':'';
  for(i=0;i<kks.length;i++){var e=kks[i];e.setAttribute('transform','translate('+e.getAttribute('data-x')+' '+e.getAttribute('data-y')+') scale('+(K*(+e.getAttribute('data-km')||1)).toFixed(3)+')')}
  var po=clamp((scale-.9)/.25,0,1),panels=svg.querySelectorAll('.panel');
  for(i=0;i<panels.length;i++){panels[i].setAttribute('opacity',po.toFixed(2));panels[i].classList.toggle('vis',po>.5)}
  var l1=svg.querySelectorAll('.lvl1'),hd=svg.querySelectorAll('.hdr'),r1=svg.querySelectorAll('.r1');
  for(i=0;i<l1.length;i++)l1[i].style.display=po>.5?'none':'';
  for(i=0;i<r1.length;i++)r1[i].style.display=po>.5?'none':'';
  for(i=0;i<hd.length;i++)hd[i].setAttribute('opacity',po.toFixed(2));
  var lvl=cardOpen?3:(scale>=1?2:1);
  $('lvl').textContent='Zoom level '+lvl+' of 3: '+(lvl===1?'whole chain':lvl===2?'one stage':'one step');
  dirty=false}
function recollect(){kks=Array.prototype.slice.call(svg.querySelectorAll('.kk'));dirty=true}
function ease(t){return t<.5?4*t*t*t:1-Math.pow(-2*t+2,3)/2}
function flyTo(t,dur,instant){
  var tg={cx:t[0],cy:t[1],w:clamp(t[2],160,fitW()*1.7)};
  if(instant||!dur){cam=tg;tween=null;dirty=true;return}
  tween={f:{cx:cam.cx,cy:cam.cy,w:cam.w},t:tg,t0:performance.now(),d:dur}}
function setCamVB(vx,vy,w){var h=w*SH/SW;cam.w=w;cam.cx=vx+w/2;cam.cy=vy+h/2;dirty=true}
function zoomAt(px,py,f){tween=null;var v=vbOf(cam),wx=v.x+px/SW*v.w,wy=v.y+py/SH*v.h;
  var nw=clamp(cam.w*f,160,fitW()),nh=nw*SH/SW;setCamVB(wx-px/SW*nw,wy-py/SH*nh,nw)}
svg.addEventListener('wheel',function(e){e.preventDefault();var r=svg.getBoundingClientRect();zoomAt(e.clientX-r.left,e.clientY-r.top,Math.exp(e.deltaY*.0016))},{passive:false});
var ptrs={},drag=null,moved=0,pinch=null;
svg.addEventListener('pointerdown',function(e){ptrs[e.pointerId]={x:e.clientX,y:e.clientY};moved=0;tween=null;
  var ids=Object.keys(ptrs);
  if(ids.length===1){drag={x:e.clientX,y:e.clientY}}
  else if(ids.length===2){var a=ptrs[ids[0]],b=ptrs[ids[1]];pinch={d:Math.hypot(a.x-b.x,a.y-b.y),w:cam.w};drag=null}});
window.addEventListener('pointermove',function(e){var p=ptrs[e.pointerId];if(!p)return;
  var ids=Object.keys(ptrs);
  if(ids.length===1&&drag){var dx=e.clientX-drag.x,dy=e.clientY-drag.y;moved+=Math.abs(dx)+Math.abs(dy);
    if(moved>6){var v=vbOf(cam);setCamVB(v.x-dx/SW*v.w,v.y-dy/SH*v.h,cam.w)}drag={x:e.clientX,y:e.clientY};p.x=e.clientX;p.y=e.clientY}
  else if(ids.length===2&&pinch){p.x=e.clientX;p.y=e.clientY;var a=ptrs[ids[0]],b=ptrs[ids[1]],d=Math.hypot(a.x-b.x,a.y-b.y),r=svg.getBoundingClientRect();
    moved=99;var target=clamp(pinch.w*pinch.d/Math.max(d,1),160,fitW());zoomAt((a.x+b.x)/2-r.left,(a.y+b.y)/2-r.top,target/cam.w)}});
function pend(e){delete ptrs[e.pointerId];if(Object.keys(ptrs).length<2)pinch=null;if(Object.keys(ptrs).length===0)drag=null}
window.addEventListener('pointerup',pend);window.addEventListener('pointercancel',pend);
svg.addEventListener('click',function(e){if(moved>6)return;
  var st=e.target.closest('[data-step]');if(st){openStep(st.getAttribute('data-step'));return}
  var hk=e.target.closest('[data-hk]');if(hk){openHand(hk.getAttribute('data-hk'));return}
  var pl=e.target.closest('[data-click]');if(pl){var id=pl.getAttribute('data-id'),p=PL[id];
    if(p&&scale<1&&p.stage){flyTo([p.x||420,p.y||620,p.kind==='farms'?1100:Math.max(900,p.w*4.5)],900)}else if(p)openOrg(p)}});
$('bIn').onclick=function(){zoomAt(SW/2,SH/2,.6)};
$('bOut').onclick=function(){zoomAt(SW/2,SH/2,1/.6)};
$('bFit').onclick=function(){flyTo([1900,870,fitW()],700)};

/* ---------- legend, dim, layer ---------- */
var partyFocus=null,lg=$('legend');
Object.keys(PARTY).forEach(function(k){var b=document.createElement('button');b.className='lg';b.setAttribute('data-p',k);
  b.innerHTML='<i style="background:'+PARTY[k].c+'"></i>'+esc(PARTY[k].n);
  b.onclick=function(){partyFocus=partyFocus===k?null:k;applyDim()};lg.appendChild(b)});
var focusSet=null,cheeseOn=false,hlSet={};
function applyDim(){
  Array.prototype.forEach.call(lg.children,function(b){b.classList.toggle('on',b.getAttribute('data-p')===partyFocus)});
  svg.querySelectorAll('[data-id]').forEach(function(e){var id=e.getAttribute('data-id'),pt=e.getAttribute('data-party'),d=false;
    var ii=e.getAttribute('data-iid');if(focusSet&&!focusSet[id]&&!(ii&&focusSet[ii]))d=true;
    if(partyFocus&&pt&&pt!==partyFocus)d=true;
    e.classList.toggle('dim',d)})}
function applyHl(){svg.querySelectorAll('.st').forEach(function(e){var id=e.getAttribute('data-step');
  e.classList.toggle('hl',!!hlSet[id]);e.classList.toggle('nc',cheeseOn&&e.getAttribute('data-ch')!=='1');e.classList.toggle('cz',cheeseOn&&e.getAttribute('data-ch')==='1'&&/^S0[3-7]$/.test(e.parentNode.getAttribute('data-stage')||''))});
  svg.querySelectorAll('.it').forEach(function(e){e.classList.toggle('hl',!!hlSet[e.getAttribute('data-iid')])});
  $('bChe').classList.toggle('on',cheeseOn)}
$('bChe').onclick=function(){cheeseOn=!cheeseOn;applyHl()};
var layerOn=false;
function setLayer(v){layerOn=v;svg.classList.toggle('layer-on',v);$('bSys').classList.toggle('on',v)}
$('bSys').onclick=function(){setLayer(!layerOn)};
$('bAll').onclick=function(){var on=!svg.classList.contains('allsteps');svg.classList.toggle('allsteps',on);$('marks').classList.toggle('show',on);$('bAll').classList.toggle('on',on);setTimeout(sizeUpdate,30)};

/* ---------- cards ---------- */
var card=$('card');
function closeCard(){$('dyn').classList.remove('hideobj');cardOpen=false;card.style.display='none';svg.querySelectorAll('.st.sel').forEach(function(e){e.classList.remove('sel')});dirty=true}
function showCard(h){$('dyn').classList.add('hideobj');card.innerHTML='<button class="x" aria-label="Close">&times;</button>'+h;card.style.display='block';card.scrollTop=0;cardOpen=true;dirty=true;card.querySelector('.x').onclick=closeCard}
function openStep(id){var s=STEP[id];if(!s)return;svg.querySelectorAll('.st.sel').forEach(function(e){e.classList.remove('sel')});
  var el=svg.querySelector('.st[data-step="'+id+'"]');if(el)el.classList.add('sel');
  var h='<h2>'+esc(s.name)+'</h2><div style="color:var(--muted)">Stage '+(STAGE[s.stage].n===12?'R':STAGE[s.stage].n)+': '+esc(STAGE[s.stage].name)+'</div>';
  h+='<h3>What happens</h3><div>'+esc(s.what)+'</div>';
  h+='<h3>Who holds the goods</h3><div>'+esc(s.custody)+(s.ownership?'<br><span style="color:var(--muted)">Ownership: '+esc(s.ownership)+'</span>':'')+'</div>';
  if(s.identity.length){h+='<h3>Identity marks</h3>';s.identity.forEach(function(k){var m=C.identityMarks.filter(function(x){return x.id===k.mark})[0]||{};h+='<div class="mkc"><b>'+esc(k.mark)+'</b><div><span style="font-weight:600">'+esc(m.name||'')+'</span>: '+esc(k.note)+'</div></div>'})}
  h+='<h3>Actors</h3><div>';s.actors.forEach(function(a){var o=ACT[a];h+='<span class="ac"><i style="background:'+gcol(o?o.group:'')+'"></i>'+esc(o?o.name:a)+'<span style="color:var(--muted)"> ('+esc(o?o.group:'')+')</span></span>'});h+='</div>';
  if(s.records.length){h+='<h3>Records</h3><ul>';s.records.forEach(function(r){h+='<li>'+esc(r)+'</li>'});h+='</ul>'}
  if(s.failures.length){h+='<h3>What can go wrong</h3>';s.failures.forEach(function(f){var ft=C.failureTypes.filter(function(x){return x.id===f.type})[0];
    h+='<div class="fl"><span class="ty">'+esc(ft?ft.short:f.type)+'</span><div>'+esc(f.text)+'</div><small>Detected by: '+esc(f.detect)+'</small><small>Decided by: '+esc(f.decide)+'</small></div>'})}
  showCard(h)}
function openOrg(p){var o=ORG[p.org],h='<h2>'+esc(p.name)+'</h2><div style="color:var(--muted)">'+esc(PARTY[p.party].n)+'</div>';
  if(o){h+='<h3>Business</h3><div>'+esc(o.name)+'. '+esc(o.kind)+'</div><h3>Holds</h3><div>'+esc(o.holds)+'</div>'}
  else if(p.id==='export')h+='<h3>Note</h3><div>Comes from the project\u2019s case, not from the chain data.</div>';
  else if(p.id==='outlets')h+='<h3>Note</h3><div>The wholesaler\u2019s own customers. The dairy does not know them.</div>';
  else if(p.id==='lab')h+='<h3>Note</h3><div>Receives swabs from the plant. A result takes about two days.</div>';
  else if(p.id==='sup')h+='<h3>Note</h3><div>Feed, packaging and cleaning chemicals reach farms and the dairy from suppliers.</div>';
  var sid=p.stage;if(sid){var ss=C.steps.filter(function(x){return x.stage===sid});h+='<h3>Steps in this stage ('+ss.length+')</h3><ul>';ss.forEach(function(x){h+='<li>'+esc(x.name)+'</li>'});h+='</ul><h3>Gate</h3><div>'+esc(STAGE[sid].gate)+'</div>'}
  showCard(h)}
function openHand(k){var f=k.split('>')[0],t=k.split('>')[1],hh=C.handoffs.filter(function(x){return x.from===f&&x.to===t})[0];
  if(!hh)return;showCard('<h2>Handoff</h2><div style="color:var(--muted)">'+esc((ORG[f]||{}).name)+' to '+esc((ORG[t]||{}).name)+'</div><h3>Goods</h3><div>'+esc(hh.goods)+'</div><h3>Identifiers passed</h3><div>'+esc(hh.ids)+'</div><h3>Legal position</h3><div>'+esc(hh.law)+'</div>')}
window.addEventListener('keydown',function(e){if(e.key==='Escape')closeCard()});

/* ---------- traceability callouts ---------- */
var CK='style="--c:#0F6CBD"';
function G(x,y,sc,inner){return '<g class="pl" '+CK+' transform="translate('+x+' '+y+') scale('+sc+')">'+inner+'</g>'}
var OBJ={
 tanker:function(){var s=T(14,26,'Tanker T-1031, compartment B',16,'ti');
  [['F-0412','S-260920-0412'],['F-0457','S-260920-0457'],['F-0503','S-260920-0503']].forEach(function(q,i){var x=12+i*122;
   s+='<rect x="'+(x+34)+'" y="40" width="22" height="10" rx="2" fill="#6B4FBB"/><rect x="'+(x+28)+'" y="50" width="34" height="50" rx="8" fill="#EAF3FC" stroke="#6B4FBB" stroke-width="2.5"/><rect x="'+(x+32)+'" y="64" width="26" height="22" fill="#fff" stroke="#6B4FBB"/><path class="ln" d="M'+(x+36)+' 71h18M'+(x+36)+' 77h12"/>'+T(x+45,118,q[0],15,'bd','middle')+T(x+45,134,q[1],11,'','middle')});
  s+='<g class="pl" '+CK+'><rect class="b" x="14" y="150" width="252" height="44" rx="22"/><rect x="100" y="152" width="84" height="40" fill="#BBD7F0" stroke="#6B4FBB" stroke-width="2"/><path class="s" d="M100 150V194M184 150V194"/></g>'+T(57,178,'A',16,'bd','middle')+T(142,178,'B',18,'bd','middle')+T(225,178,'C',16,'bd','middle')+T(278,178,'T-1031',13,'bd');
  return {w:390,h:252,s:s+T(14,222,'Milk of three farms is mixed in compartment B',12.5,'cp')+T(14,240,'One sample bottle per farm',12.5,'cp')}},
 past:function(){return {w:360,h:220,s:T(14,26,'Pasteuriser',16,'ti')+G(96,112,1.5,IC.past())+T(196,104,'72 \u00b0C',42,'bd')+T(196,134,'for 15 seconds',18)+T(14,206,'Heat kills the bacteria',13,'cp')}},
 vat:function(){return {w:380,h:262,s:T(14,26,'Cheese vat 2: the make-lot',18,'ti')+G(94,112,1.4,IC.vat())+T(188,84,'make-lot',14,'cp')+T(188,112,'M2609-14',26,'bd')+T(188,134,'one vat of cheese, one day',14)+'<path d="M14 154H366" stroke="#E2E8F2" stroke-width="2"/>'+T(14,180,'The pack lot comes later, at packing:',14,'cp')+T(14,206,'L263053',22,'bd')+T(150,206,'one packing run on one line',14)+T(14,240,'Several make-lots can end up in one pack lot.',14,'cp')}},
 slicer:function(){var s=T(14,26,'Slicer, line 3',16,'ti')+'<path d="M28 60V152M392 60V152" stroke="#D13438" stroke-width="3"/>'+T(28,52,'cleaning 05:30',12,'bd')+T(392,52,'cleaning 14:10',12,'bd','end');
  [[34,90,'M2609-14'],[154,210,'M2609-15'],[274,330,'M2609-16']].forEach(function(m){s+='<rect x="'+m[0]+'" y="66" width="112" height="36" rx="6" fill="#EAF3FC" stroke="#0F6CBD" stroke-width="2.5"/>'+T(m[1],89,m[2],15,'bd','middle')});
  s+='<path d="M90 104V122M210 104V122M330 104V122M81 116l9 9l9-9M201 116l9 9l9-9M321 116l9 9l9-9" stroke="#C2620A" stroke-width="3" fill="none"/><rect x="34" y="128" width="352" height="36" rx="6" fill="#FFF4E4" stroke="#C2620A" stroke-width="2.5"/>'+T(210,151,'one pack lot  L263053',16,'bd','middle');
  return {w:420,h:226,s:s+T(14,190,'Three make-lots, one run, between two cleanings:',12.5,'cp')+T(14,208,'they end up under one lot number',12.5,'cp')}},
 pack:function(){var s=T(14,26,'Pack of sliced cheese, 150 g',16,'ti')+'<rect x="14" y="42" width="236" height="146" rx="8" fill="#fff" stroke="#16202F" stroke-width="2.5"/><rect x="24" y="52" width="216" height="50" rx="4" fill="#F6D77A" stroke="#C2620A"/>';
  for(var i=0;i<4;i++)s+='<path d="M'+(24+i*54)+' 52V102" stroke="#C2620A" stroke-width="1.5"/>';
  s+=ean13('0614141000128',28,112,1.35,38)+T(28,164,'0 614141 000128',9.5,'')+T(166,128,'L263053',12.5,'bd')+T(166,146,'12.12.2026',12.5,'bd')+'<ellipse cx="205" cy="172" rx="30" ry="11" fill="none" stroke="#16202F" stroke-width="2"/>'+T(205,175,'XX 000 EC',8.5,'','middle');
  [[28,106,1],[160,122,2],[160,140,3],[170,170,4]].forEach(function(m){s+='<circle cx="'+m[0]+'" cy="'+m[1]+'" r="8" fill="#C2620A"/><text x="'+m[0]+'" y="'+(m[1]+4)+'" text-anchor="middle" font-size="11" style="fill:#fff;font-weight:700">'+m[2]+'</text>'});
  [['0614141000128','1 barcode: the product only'],['L263053','2 the lot: which batch'],['12.12.2026','3 best before'],['oval mark','4 approved production site']].forEach(function(q,i){s+=T(262,62+i*44,q[0],15,'bd')+T(262,80+i*44,q[1],12,'cp')});
  return {w:470,h:236,s:s}},
 case:function(){var s=T(14,26,'Case label',16,'ti')+G(70,98,1.2,IC.case())+'<rect x="120" y="46" width="196" height="94" rx="4" fill="#fff" stroke="#16202F" stroke-width="2"/>'+bars('0614141000125',128,54,180,26)+T(128,98,'(01)10614141000125',12.5,'bd')+T(128,116,'(10)L263053',12.5,'bd')+T(128,134,'(15)261212',12.5,'bd');
  return {w:330,h:214,s:s+T(14,168,'(01) product  (10) lot  (15) best before',12.5,'cp')+T(14,188,'The case label repeats the pack codes',12.5,'cp')}},
 pallet:function(){var s=T(14,26,'Pallet label',16,'ti')+G(66,98,.9,IC.pallet())+'<rect x="130" y="44" width="186" height="62" rx="4" fill="#fff" stroke="#16202F" stroke-width="2"/>'+bars('306141411234567891',136,50,174,24)+T(138,98,'(00)306141411234567891',10.5,'bd');
  return {w:330,h:250,s:s+T(14,160,'the pallet\u2019s own number',13,'cp')+T(14,184,'60 cases of lot L263053',14,'bd')+T(14,208,'Despatch advice links pallet and lot',12.5,'cp')+T(14,226,'to the customer',12.5,'cp')}},
 cold:function(){var s=T(14,26,'Cold store',16,'ti')+G(100,100,1.05,ICON.cold())+T(206,70,'pallet',12,'cp')+T(206,88,'(00)306141411234567891',11,'bd')+T(206,116,'lot',12,'cp')+T(206,134,'L263053',15,'bd')+T(206,160,'60 cases',14,'bd');
  return {w:440,h:222,s:s+T(14,190,'Knows: pallet number, lot, quantity, location',13,'cp')}},
 dock:function(){var s=T(14,26,'Loading dock: despatch advice',16,'ti')+G(86,98,1.0,ICON.dock())+'<rect x="170" y="44" width="220" height="130" rx="6" fill="#fff" stroke="#16202F" stroke-width="2"/>'+T(180,64,'DESPATCH ADVICE',12,'bd')+T(180,86,'lot  L263053',13,'')+T(180,106,'sent  2026-11-02',13,'')+T(180,126,'to  4012345000016',13,'')+T(180,150,'(customer location)',11.5,'cp');
  return {w:410,h:232,s:s+T(14,198,'Knows: which pallet and lot went to which customer,',12.5,'cp')+T(14,216,'and when',12.5,'cp')}},
 dc:function(){var s=T(14,26,'Retailer distribution centre',16,'ti')+'<rect x="20" y="48" width="110" height="76" fill="#fff" stroke="#16202F" stroke-width="2"/><rect x="30" y="58" width="90" height="42" fill="#F6D77A" stroke="#C2620A"/>'+bars('306141411234567891',34,104,80,14)+'<path d="M20 86H150" stroke="#D13438" stroke-width="3"/><rect x="132" y="70" width="26" height="30" rx="4" fill="#EAF3FC" stroke="#0F6CBD" stroke-width="2.5"/>'+T(14,146,'pallet in',12,'cp')+T(14,164,'(00)306141411234567891',12,'bd')+
   '<path d="M170 86H196M188 78L196 86L188 94" stroke="#C2620A" stroke-width="3" fill="none"/>';
  for(var i=0;i<3;i++)s+='<rect x="'+(210+i*58)+'" y="52" width="46" height="70" fill="#fff" stroke="#D6336C" stroke-width="2.5"/><path d="M'+(210+i*58)+' 74H'+(256+i*58)+'M'+(210+i*58)+' 98H'+(256+i*58)+'" stroke="#D6336C" stroke-width="2"/>';
  s+=T(210,146,'roll cages out, new numbers',12,'cp')+T(210,164,'040123459876543214',12,'bd');
  return {w:420,h:232,s:s+T(14,196,'Knows: the pallet number it received. Whether the lot is carried',12.5,'cp')+T(14,214,'over to each shop depends on the retailer',12.5,'cp')}},
 wh:function(){var s=T(14,26,'Wholesaler',16,'ti')+G(90,100,1.15,ICON.wh())+'<path d="M180 96H210M202 88L210 96L202 104" stroke="#C2620A" stroke-width="3" fill="none"/>';
  [['small shops',0],['restaurants',1],['canteens',2],['hospitals',3]].forEach(function(q){var y=44+q[1]*34;s+='<rect x="220" y="'+y+'" width="30" height="24" fill="#fff" stroke="#D6336C" stroke-width="2"/><path d="M216 '+y+'L235 '+(y-9)+'L254 '+y+'" fill="none" stroke="#D6336C" stroke-width="2"/>'+T(262,y+17,q[0],13,'cp')});
  return {w:420,h:226,s:s+T(14,184,'Knows: the pallets it received',12.5,'cp')+T(14,202,'What it sells on is usually recorded by product, not by lot',12.5,'cp')}},
 shop:function(){var s=T(14,26,'Shop shelf and checkout',16,'ti')+'<rect x="20" y="46" width="150" height="62" fill="#fff" stroke="#D6336C" stroke-width="2.5"/><path d="M20 78H170" stroke="#D6336C" stroke-width="2.5"/>';
  for(var i=0;i<5;i++)s+='<rect x="'+(28+i*28)+'" y="52" width="22" height="22" rx="2" fill="#F6D77A" stroke="#C2620A"/><rect x="'+(28+i*28)+'" y="83" width="22" height="22" rx="2" fill="#F6D77A" stroke="#C2620A"/>';
  s+='<g class="pl" style="--c:#D6336C"><rect class="b" x="20" y="132" width="110" height="54" rx="6"/><rect class="b" x="30" y="108" width="46" height="26" rx="4"/><rect class="b" x="86" y="140" width="40" height="10"/></g><path d="M88 146H124" stroke="#D13438" stroke-width="3"/>'+
   T(190,70,'till reads',13,'cp')+T(190,92,'0614141000128',17,'bd')+T(190,112,'the product only',13)+T(190,146,'L263053',16,'')+'<path d="M188 142H262" stroke="#D13438" stroke-width="3"/>'+T(190,164,'the lot: not read',13,'cp');
  return {w:390,h:222,s:s+T(14,208,'The shop cannot tell lots apart',12.5,'cp')}},
 home:function(){var s=T(14,26,'At home',16,'ti')+'<rect x="20" y="44" width="130" height="176" rx="10" fill="#EAF3FC" stroke="#0F6CBD" stroke-width="3"/><path d="M20 100H150" stroke="#0F6CBD" stroke-width="3"/><path d="M30 60v20" stroke="#0F6CBD" stroke-width="4"/>'+
   '<rect x="38" y="112" width="94" height="86" rx="5" fill="#fff" stroke="#16202F" stroke-width="2"/><rect x="44" y="118" width="82" height="22" fill="#F6D77A" stroke="#C2620A"/>'+ean13('0614141000128',46,146,.66,26)+T(46,184,'L263053  12.12.2026',7.5,'bd')+
   T(170,66,'The pack in the fridge',14,'bd')+T(170,92,'0614141000128',15,'bd')+T(170,110,'barcode: the product only',12,'cp')+T(170,142,'L263053',15,'bd')+T(170,160,'12.12.2026',15,'bd')+T(170,178,'printed for people to read',12,'cp')+T(170,196,'no machine reads them',12,'cp');
  return {w:420,h:236,s:s}}
};
function Tc(x,y,s,sz,col,wt){var cd=/\d/.test(s)&&!/[a-z]{3,}/.test(s);return '<text x="'+x+'" y="'+y+'" font-size="'+sz+'" style="fill:'+col+(wt?';font-weight:700':'')+(cd?';font-family:Consolas,monospace':'')+'">'+esc(s)+'</text>'}
function pcol(x,o){var s=T(x,50,o.head,14,'ti')+'<g class="pl" style="--c:'+o.col+'" transform="translate('+(x+215)+' 76) scale(.42)">'+ICON[o.icon]()+'</g>';
  var y=88;s+=Tc(x,y,'Sees',11,'#53617A');o.sees.forEach(function(t){y+=16;s+=Tc(x+8,y,'+ '+t,12,'#107C10',1)});
  y+=22;s+=Tc(x,y,'Cannot see',11,'#53617A');o.cant.forEach(function(t){y+=16;s+=Tc(x+8,y,'\u2717 '+t,12,'#D13438',1)});
  y+=22;s+=Tc(x,y,'Does',11,'#53617A');wrap(o.does,o.wr||40,7).forEach(function(l){y+=15;s+=Tc(x+8,y,l,12,'#16202F')});
  return {s:s,y:y}}
var PR='#D6336C';
OBJ.ret=function(){var a=pcol(16,{head:'Distribution centre',col:PR,icon:'dc',wr:30,sees:['pallet number','product code'],cant:['the lot, in the shop systems'],does:'Finds the whole pallets by pallet number and blocks them'});
  var b=pcol(286,{head:'Shop',col:PR,icon:'store',wr:30,sees:['product code at the till'],cant:['the lot: it is on the pack only'],does:'The product is blocked at the till. Staff pull every pack and read the printed lot. A notice goes on the shelf'});
  return {w:560,h:Math.max(a.y,b.y)+22,s:T(14,24,'Retailer',16,'ti')+a.s+b.s+'<path d="M272 40V'+(Math.max(a.y,b.y)+6)+'" stroke="#E2E8F2" stroke-width="2"/>'}};
OBJ.whp=function(){var a=pcol(16,{head:'Wholesaler',col:PR,icon:'wh',sees:['product code','pallets received'],cant:['the lot of each sale'],does:'Records the product, not the lot. Contacts every customer who bought that product in the window; they read the printed lot themselves'});
  return {w:310,h:a.y+22,s:a.s}};
OBJ.mfr=function(){var a=pcol(16,{head:'Food manufacturer',col:'#7A8B12',icon:'factory',sees:['our lot, from the despatch advice','its own batch numbers'],cant:['the scope, until the dairy tells it'],does:'The cheese went into another product. It traces which of its own batches contain our lots and starts its own withdrawal'});
  return {w:330,h:a.y+22,s:a.s}};
var S=1.2;
function objSize(o){var d=OBJ[o[0]]();return {w:d.w*S,h:d.h*S}}
function callAbove(id,cx,ytop,ix){var d=objSize([id]);return [id,cx,ytop-26-d.h,'down',ix||cx]}
function callBelow(id,cx,yb,ix){return [id,cx,yb+26,'up',ix||cx]}
function calloutSVG(o){var d=OBJ[o[0]](),x=o[1]-d.w*S/2,y=o[2],pt='';
  if(o[3]){var ix=clamp(((o[4]||o[1])-x)/S,16,d.w-16);pt=o[3]==='up'?'<path d="M'+(ix-12)+' 0L'+ix+' -16L'+(ix+12)+' 0Z" fill="#fff" stroke="#16202F" stroke-width="2.5"/>':'<path d="M'+(ix-12)+' '+d.h+'L'+ix+' '+(d.h+16)+'L'+(ix+12)+' '+d.h+'Z" fill="#fff" stroke="#16202F" stroke-width="2.5"/>'}
  return '<g class="obj" transform="translate('+x+' '+y+') scale('+S+')">'+pt+'<rect class="bg" width="'+d.w+'" height="'+d.h+'" rx="12"/>'+d.s+'</g>'}

/* ---------- the 100 lots: one square is one line on one day (two lots, two shifts) ---------- */
var BLK2=[[2,9],[4,9]];
function cls(l,d){if(l<2||l===3)return 'e';if(l===2)return d<4?'e':'a';return(d===6||d===7)?'a':'u'}
function rule(l,d){if(l<2)return 1;if(l===2)return 2;if(l===3)return 3;return(d===6||d===7)?4:5}
function inList(a,l,d){return a.some(function(q){return q[0]===l&&q[1]===d})}
function lots20(n){var b=BLK2,bl=[],wd=[];for(var l=2;l<5;l++)for(var d=0;d<10;d++){var k=cls(l,d);if(k==='e')continue;if(inList(b,l,d))bl.push([l,d]);else wd.push([l,d])}return {bl:bl,wd:wd}}
function setGrid(g){
  var on=!!g&&g.m!=='hidden';$('gpan').style.display=on?'block':'none';if(!on)return;
  var cnt={a:0,u:0,e:0,rel:0},L=g.twenty?lots20(g.twenty):null;
  for(var l=0;l<5;l++)for(var d=0;d<10;d++){var el=$('gc'+l+'_'+d),k='',sym='',extra='',c0=cls(l,d);
    if(g.m==='red'){k='r';sym='!'}
    else if(g.m==='step'||g.m==='final'){var st=g.m==='final'?5:g.step,ru=rule(l,d);if(ru<=st){k=c0;sym=k==='e'?'\u2713':k==='a'?'!':'?';cnt[k]++}
      if(g.m==='step'&&ru===st)extra=' cur'}
    else if(g.m==='tri'){var ok=(g.step>=1&&c0==='e')||(g.step>=2&&c0==='a')||(g.step>=3&&c0==='u'),mine=(g.step===1&&c0==='e')||(g.step===2&&c0==='a')||(g.step===3&&c0==='u');if(ok){k=c0;sym=k==='e'?'\u2713':k==='a'?'!':'?';cnt[k]++}if(mine)extra=' cur'}
    if(L){if(inList(L.bl,l,d))extra+=' bl';else if(inList(L.wd,l,d))extra+=' wd';else extra+=' off'}
    el.setAttribute('class','gc '+k+extra);el.lastChild.textContent=sym}
  var rows=[];
  if(g.m==='red')rows=[['r','100 of 100 recalled']];
  else if(g.m==='plain')rows=[['n','100 lots, none judged yet']];
  else rows=[['a',2*cnt.a+' affected',cnt.a],['u',2*cnt.u+' uncertain, recalled',cnt.u],['e',2*cnt.e+' clear by the records',cnt.e]].filter(function(r){return r[2]>0});
  if(g.m==='tri'||g.m==='step')rows.push(['cur','outlined: this step']);
  if(g.twenty)rows=[['bl',2*L.bl.length+' in our cold store'],['wd',2*L.wd.length+' with customers']];
  var h='',y0=GY+5*CH+14;
  rows.forEach(function(r,i){var col={a:'#D13438',r:'#D13438',u:'#E8A317',e:'#2E8B3A',e2:'#2E8B3A',rl:'#9AD7A6',n:'#C9D6E8',bl:'#16202F',wd:'#0F6CBD',cur:'#16202F'}[r[0]],y=y0+i*20,ol=(r[0]==='bl'||r[0]==='wd'||r[0]==='cur');
    h+='<rect x="2" y="'+y+'" width="15" height="15" rx="3" fill="'+(ol?'#fff':col)+'" stroke="'+(r[0]==='rl'?'#2E8B3A':col)+'" stroke-width="2.5"'+(r[0]==='wd'?' stroke-dasharray="4 2"':'')+'/>'+T(24,y+12,r[1],13,'ge')});
  var yb=y0+rows.length*20;
  h+='<text x="2" y="'+(yb+14)+'" font-size="13" font-weight="700" fill="#3B4A63">illustrative</text>';yb+=22;
  var ev='';(g.ev||[]).forEach(function(l){wrap(l,52,3).forEach(function(w){yb+=17;ev+=T(2,yb,w,13,'ge')})});
  if(g.src&&g.src.length){yb+=8;var sx=2;g.src.forEach(function(s){var w=s.length*6.8+20;if(sx+w>418){sx=2;yb+=24}ev+='<rect x="'+sx+'" y="'+yb+'" width="'+w+'" height="20" rx="10" fill="#F3F5F9" stroke="#5A6A85" stroke-dasharray="4 3"/>'+T(sx+w/2,yb+14,s,13,'gs');sx+=w+6});yb+=22}
  $('gcnt').innerHTML=h;$('gev').innerHTML=ev;
  $('gsvg').setAttribute('viewBox','0 0 420 '+(yb+8))}

/* ---------- scenes ---------- */
var OPEN=null;var HALLS=[1420,380,2230,1260],DAIRYBOX=[700,300,2700,1320];
var AG={qs:'Quality Signal',sup:'Incident Supervisor',ls:'Lot Scoping',te:'Trace engine',qa:'QA director',rc:'Recall Coordination',rn:'Regulatory Notification',rcz:'Root-Cause'};
var WHOLE=[1900,870,99999],DAIRY=[1575,790,2340];
function sc(id,cap,o){o=o||{};o.id=id;o.cap=cap;o.act=+id.charAt(0);return o}
OPEN=sc('2.0','When an alarm comes: most alarms come from the company\u2019s own check. Door 1 starts the story',{cam:WHOLE,panel:'chooser',panelPos:'right',trail:10});OPEN.act=0;
var DAI=['S03','S04','S05','S06','S07'];
var SC=[
 sc('1.1','From member farms to customers at home and abroad. Each colour is a different business',{cam:WHOLE,trail:0}),
 sc('1.2','Cows are milked; the milk waits in a cooled tank on the farm. Each farm has a number',{box:[20,60,700,1520],focus:['farms'],trail:1}),
 sc('1.3','Tanker T-1031 collects from several farms. Their milk is now mixed',{box:[0,600,800,1080],focus:['farms','tanker'],objs:[callBelow('tanker',420,960)],trail:2}),
 sc('1.4','Inside the dairy: intake, heating, cheese making, ripening, slicing, packing',{cam:DAIRY,focus:DAI,panel:'words',panelPos:'right',word:['brine','ripen'],trail:2}),
 sc('1.5','The milk is heated to 72 \u00b0C for 15 seconds, which kills bacteria',{at:[1080,755],focus:['S04'],hl:['past'],objs:[callBelow('past',1080,870)],trail:2}),
 sc('1.6','One vat of cheese on one day is one make-lot: M2609-14. The pack lot comes later',{at:[1220,755],focus:['S05'],hl:['vat'],objs:[callBelow('vat',1220,870)],trail:3}),
 sc('1.7','The slicer cuts the cheese into slices. Several make-lots can pass through it in one run',{at:[1840,1030],focus:['sl3'],hl:['sl3'],objs:[callAbove('slicer',1840,985)],trail:3}),
 sc('1.8','Five packing lines in two halls, each with its own slicer and one pack lot a day. Line 5 grates offcuts',{box:HALLS,focus:['S06','S07'],trail:3}),
 sc('1.9','The pack lot L263053 and the best-before date are printed here, next to the product barcode',{at:[2080,1030],focus:['cd3'],hl:['cd3'],objs:[callAbove('pack',2080,985)],trail:4}),
 sc('1.10','Packs go into cases and cases onto pallets. Each label has its own code',{at:[2330,755],focus:['case','pallet'],hl:['case','pallet'],objs:[callAbove('case',2230,700,2280),callAbove('pallet',2640,700,2380)],trail:5}),
 sc('1.11','Pallets wait in the cold store. Each pallet is known by its own number and its lot',{at:[2585,755],focus:['cold'],objs:[callAbove('cold',2585,685)],trail:6}),
 sc('1.12','At the loading dock a despatch advice records which pallet and lot go to which customer',{at:[2800,755],focus:['dock','cold'],objs:[callAbove('dock',2750,700,2800)],trail:7}),
 sc('1.13','Pallets leave by four routes: retailer distribution centres, wholesalers, food manufacturers, export',{cam:WHOLE,focus:['cold','dock','dc','wh','cg','export','outlets','own','mshops','tpl'],know:1,trail:7}),
 sc('1.14','The distribution centre scans the pallet label and breaks the pallet into roll cages with new numbers',{at:[3040,300],focus:['dc'],objs:[callBelow('dc',3040,440)],know:1,trail:8}),
 sc('1.15','A wholesaler resells to small shops, restaurants, canteens and hospitals. The dairy knows only the wholesaler',{at:[3110,620],focus:['wh','outlets','dock'],objs:[callBelow('wh',3100,740,3040)],know:1,trail:8}),
 sc('1.16','The barcode at the checkout carries the product, not the lot. The shop cannot tell lots apart',{at:[3330,300],focus:['store'],objs:[callBelow('shop',3330,420)],know:1,trail:10}),
 sc('1.17','At home, the lot and the date are printed on the pack for people to read; no machine reads them',{at:[3620,300],focus:['home'],objs:[callBelow('home',3560,430,3620)],know:1,trail:10}),
 sc('1.18','Which system knows what: production (MES), stock and sales (ERP), warehouse (WMS), lab, maintenance',{cam:WHOLE,layer:1,know:1,trail:10}),
 sc('1.19','Which records write themselves, and which depend on a person',{cam:[2000,810,2500],focus:DAI.concat(['cold']),layer:1,panel:'records',panelPos:'right',trail:10}),
 sc('1.20','The whole number chain, and who can still read the lot at each step',{cam:WHOLE,panel:'recap',panelPos:'right',trail:10}),
 OPEN,
 sc('2.1','The dairy\u2019s routine checks: swabs on the machines and product tests on the cheese. Every sample has a number',{box:DAIRYBOX,focus:DAI,panel:'lab',panelPos:'bottom'}),
 sc('2.2','Day 0. A routine swab is taken on slicer 3; the one before, on Day \u22124, was negative',{cam:DAIRY,focus:DAI,hl:['sl3'],time:'Day 0',badges:[[1812,998,1]],tags:[[1000,1120,'1: swab today on slicer 3. Day \u22124: negative (illustrative)',2]]}),
 sc('2.3','Day 2, 15:00. The swab is positive. It names the machine, not the lots. Which of the 100 lots?',{box:[1420,780,2220,1500],focus:['lab','sl3'],grid:{m:'plain'},st:'swab',swabline:1,time:'Day 2, 15:00',tags:[[1990,1285,'Swab: positive',1]]}),
 sc('2.4','Today: people search five systems and paper by hand, to find which lots passed through slicer 3',{cam:DAIRY,focus:DAI,layer:1,hand:1,suspect:1,time:'Day 2'}),
 sc('2.5','Days later they still cannot prove which lots are safe. All 100 are recalled',{box:DAIRYBOX,focus:DAI,suspect:1,allred:1,grid:{m:'red'},st:'red',clock:72,canim:1,banner:'Every lot recalled'}),
 sc('2.6','The same moment with the solution. A positive swab always raises a signal (a rule). Cold-store stock is blocked',{cam:[1700,780,2400],focus:DAI.concat(['cold']),time:'Day 2, 15:00',agents:[['sup',1400,335,1400,345],['ls',2585,640,2585,690]],tags:[[2585,585,'Hall B stock held here (illustrative)',2]]}),
 sc('2.7','The agent gathers evidence from the production, planning, warehouse, lab and maintenance systems',{cam:DAIRY,focus:DAI,layer:1,time:'Day 2, 15:10',agents:[['ls',1100,292,900,335],['te',1700,292,1500,335]]}),
 sc('2.8','Clear by the records: 68 lots. Another hall, or another slicer, or made before the last verified cleaning',{box:[1420,270,2230,1260],focus:['S06','S07'],st:'excl',grid:{m:'tri',step:1,ev:['Lines 1 and 2: other hall, own slicers, their own swabs were negative','Line 3 before the last verified cleaning; line 4 on all ten days, on its own slicer 4'],src:['Production log','Cleaning record','Lab']},time:'Day 2, 15:15',agents:[['ls',1840,292]]}),
 sc('2.9','Affected: 16 lots. Sliced on slicer 3 after its last verified cleaning, or made from offcuts of those lots',{box:[1420,270,2230,1260],focus:['S06','S07'],st:'aff',grid:{m:'tri',step:2,ev:['Line 3 after that cleaning: 12 lots','Line 5 on the two days it took offcuts from those lots: 4 lots'],src:['Production log','Cleaning record','Rework record']},time:'Day 2, 15:15',agents:[['ls',1840,292]]}),
 sc('2.10','Uncertain: 16 lots. No record, so no proof: they are recalled too. Ready at 15:20',{box:[1420,270,2230,1260],focus:['S06','S07'],st:'unc',grid:{m:'tri',step:3,ev:['Line 5 on the days with no rework record','No proof either way, so they stay in the scope'],src:['Rework record (missing)']},time:'Day 2, 15:20',agents:[['ls',1840,292]]}),
 sc('2.11','15:35. One named person signs this exact scope version',{cam:DAIRY,focus:DAI,time:'Day 2, 15:35',agents:[['qa',1575,292,1575,300]],panel:'sign',panelPos:'right'}),
 sc('2.12','The 32 lots: 4 in our cold store, 28 with customers. Instructions go out by lot and pallet number',{box:[2480,60,3800,1420],focus:['cold','dock','dc','wh','store','outlets','auth'],grid:{m:'final',twenty:2},twenty:2,agents:[['rc',2610,620,2800,700],['rn',2600,270,2700,215]],chips:['retailer','wholesaler','manufacturer','notify']}),
 sc('2.13','Today: days, 100 of 100 lots. With the solution: minutes from the lab result, 32 of 100',{cam:WHOLE,fin:1,chips:['rootcause']})
];
var N=SC.length;
function dsc(key,cap,o){o.id='';o.cap=cap;o.act=2;o.detail=key;o.trail=10;return o}
var DET={
 retailer:dsc('retailer','What the retailer does: the distribution centre finds whole pallets by number; in the shops staff pull every pack',{at:[3185,300],focus:['dc','store'],objs:[callBelow('ret',3185,440,3040)],know:1}),
 wholesaler:dsc('wholesaler','What the wholesaler does: it records the product, not the lot, so it calls every customer who bought that product',{at:[3110,620],focus:['wh','outlets'],objs:[callBelow('whp',3040,740,3040)],know:1}),
 manufacturer:dsc('manufacturer','What the food manufacturer does: it traces its own batches that contain our lots and starts its own withdrawal',{at:[3185,940],focus:['cg','own','mshops'],objs:[callAbove('mfr',3150,875,3040)],know:1}),
 rootcause:dsc('rootcause','Why was the slicer contaminated? Not known this week. The records give one lead: a cleaning that was cut short. A person decides',{at:[1840,1030],focus:['sl3'],hl:['sl3'],panel:'rootcause',panelPos:'right',agents:[['rcz',1700,975,1790,1010]]}),
 notify:dsc('notify','Who is notified: the Danish authority, which files in RASFF, and the UK and the Gulf',{box:[2480,60,3800,560],focus:['auth'],agents:[['rn',2600,270,2700,215]],tags:[[3100,110,'Also to the UK and the Gulf']]})
};
var HOMEOF={retailer:'2.12',wholesaler:'2.12',manufacturer:'2.12',notify:'2.12',rootcause:'2.13'};
function homeFor(k){for(var i=0;i<SC.length;i++)if(SC[i].id===HOMEOF[k])return i;return 0}
var CHIPNAME={retailer:'What the retailer does',wholesaler:'What the wholesaler does',manufacturer:'What the food manufacturer does',rootcause:'What the records say about the cause',notify:'Who is notified'};

/* people querying by hand (scene 2.5) */
function person(x,y){return kg(x,y,'<circle cx="0" cy="-9" r="6" fill="#16202F"/><path d="M-9 8Q-9 -3 0 -3Q9 -3 9 8Z" fill="#16202F"/>')}
function viewFor(s){
  var x0=1e9,y0=1e9,x1=-1e9,y1=-1e9,fit=fitW(),marg=1;function add(a,b,c,d){x0=Math.min(x0,a);y0=Math.min(y0,b);x1=Math.max(x1,c);y1=Math.max(y1,d)}
  if(s.cam){var w0=Math.min(s.cam[2],fit),h0=w0*SH/SW;add(s.cam[0]-w0/2,s.cam[1]-h0/2,s.cam[0]+w0/2,s.cam[1]+h0/2)}
  else{marg=1.12;
    if(s.box)add(s.box[0],s.box[1],s.box[2],s.box[3]);
    if(s.at){var am=s.objs?[45,75]:[90,80];add(s.at[0]-am[0],s.at[1]-am[1],s.at[0]+am[0],s.at[1]+(s.objs?130:am[0]*.9))}
    (s.objs||[]).forEach(function(o){var d=objSize(o);add(o[1]-d.w/2,o[2]-12,o[1]+d.w/2,o[2]+d.h+16)})}
  var gp=$('gpan'),pn=$('panel'),pbPx=0,pr=0,whole=s.cam&&s.cam[2]>3000;
  if(!whole&&$('legend').classList.contains('on'))pbPx+=$('legend').offsetHeight+6;
  if($('know').style.display==='block')pbPx+=$('know').offsetHeight+6;
  if(gp.style.display==='block')pr=Math.max(pr,.34,gp.offsetWidth/SW+.02);
  if(pn.style.display==='block'){if(pn.className==='pn-bottom')pbPx=Math.max(pbPx,pn.offsetHeight+6);else pr=Math.max(pr,pn.offsetWidth/SW+.02)}
  var pb=pbPx?pbPx/SH+.01:0;
  var bw=(x1-x0)*marg,bh=(y1-y0)*marg,bcx=(x0+x1)/2,bcy=(y0+y1)/2;
  var w=Math.max(bw/(1-pr),bh*SW/(SH*(1-pb)),s.at&&!s.objs?700:300);w=Math.min(w,fit*1.7);var h2=w*SH/SW;
  return [bcx+pr*w/2,bcy+pb*h2/2,w]}

/* ---------- apply a scene ---------- */
var cur=0,playing=false,timer=null,clockAnim=null;
function chip20(x,y,k){return '<g class="chip20"><rect x="'+x+'" y="'+y+'" width="22" height="22" rx="4" fill="'+(k==='a'?'#D13438':'#E8A317')+'"/><text x="'+(x+11)+'" y="'+(y+16)+'" text-anchor="middle" font-size="14" font-weight="700" style="fill:#fff;font-family:Segoe UI,sans-serif">'+(k==='a'?'!':'?')+'</text></g>'}

/* ---------- Story 1 colour states on the map ---------- */
var RED='#D13438',AMB='#E8A317',GRN='#2E8B3A';
function stateInfo(st){var it={},rt={},hallA=null,hallB=null;
  function g(a,c){a.forEach(function(k){it[k]=c})}
  var A1=['brA','rpA','sl1','pk1','cd1','sl2','pk2','cd2'];
  if(st==='swab')it.sl3='r';
  if(st==='excl'||st==='aff'||st==='unc'){g(A1,'g');['r-fa','r-l1','r-l2'].forEach(function(k){rt[k]=GRN});hallA=['#E6F4EA',GRN];it.sl4='g';it.sl3='r'}
  if(st==='aff'||st==='unc'){it.pk3='-:rR';it.cd3='-:rR';rt['r-l3']=RED;it.gr5='-:rR'}
  if(st==='unc'){it.gr5='a:aD';it.pk5='a:aD';it.cd5='a:aD';rt['r-l5']=AMB}
  if(st==='red'){['sl1','pk1','cd1','sl2','pk2','cd2','sl4','pk4','cd4','sl3','pk3','cd3','gr5','pk5','cd5'].forEach(function(k){it[k]='r'});['r-l1','r-l2','r-l3','r-l4','r-l5'].forEach(function(k){rt[k]=RED});hallA=['#FBE3E5',RED];hallB=['#FBE3E5',RED]}
  return {it:it,rt:rt,hallA:hallA,hallB:hallB}}
function applyStates(st){var info=stateInfo(st||'');
  svg.querySelectorAll('.it').forEach(function(e){var v=info.it[e.getAttribute('data-iid')],c='',rg='';if(v){var a=v.split(':');c=a[0]==='-'?'':a[0];rg=a[1]||''}
    if(c)e.setAttribute('data-st',c);else e.removeAttribute('data-st');if(rg)e.setAttribute('data-ring',rg);else e.removeAttribute('data-ring')});
  svg.querySelectorAll('[data-rid]').forEach(function(e){var c=info.rt[e.getAttribute('data-rid')];e.style.stroke=c||'';e.style.opacity=c?1:''});
  [['hallA',info.hallA],['hallB',info.hallB]].forEach(function(q){var e=$(q[0]);e.style.fill=q[1]?q[1][0]:'';e.style.stroke=q[1]?q[1][1]:'';e.style.strokeWidth=q[1]?'4':''})}
function stateDyn(st){var h='';if(!st)return h;
  h+='<defs><marker id="arR" markerWidth="8" markerHeight="8" refX="6" refY="4" orient="auto"><path d="M0 0L8 4L0 8Z" fill="#D13438"/></marker><marker id="arA" markerWidth="8" markerHeight="8" refX="6" refY="4" orient="auto"><path d="M0 0L8 4L0 8Z" fill="#E8A317"/></marker></defs>';
  function ar(d,c,dash){return '<path d="'+d+'" fill="none" stroke="'+(c==='R'?RED:AMB)+'" stroke-width="5"'+(dash?' stroke-dasharray="9 6"':'')+' marker-end="url(#ar'+c+')"/>'}
  if(st==='excl'||st==='aff'||st==='unc')h+='<path d="M1775 995V1045" stroke="#2E8B3A" stroke-width="9"/>'+pillS(1650,1275,'cleaned Day \u22124, swab negative \u2713','green');
  if(st==='aff'||st==='unc')h+=ar('M1828 1067V1121','R')+pillS(2020,1275,'2 days recorded','red');
  if(st==='unc')h+=ar('M1856 1067V1121','A',1)+'<circle cx="1885" cy="1095" r="12" fill="#fff" stroke="#E8A317" stroke-width="3"/><text x="1885" y="1101" text-anchor="middle" font-size="16" font-weight="700" fill="#7a4a00">?</text>'+pillS(2290,1275,'8 days, no record','amber');
  return h}

function setDyn(s){var h='',i;h+=stateDyn(s.st);if(s.swabline)h+='<path d="M1790 1075V1335" stroke="#0F9AA8" stroke-width="5" stroke-dasharray="9 6" fill="none"/>';(s.badges||[]).forEach(function(b){h+=kg(b[0],b[1],'<circle r="14" fill="var(--accent)" stroke="#fff" stroke-width="2"/><text x="0" y="5" text-anchor="middle" font-size="14" font-weight="700" style="fill:#fff;stroke:none">'+b[2]+'</text>')});
  (s.tags||[]).forEach(function(t){h+=pill(t[0],t[1],t[2],t[3]===1?'red':t[3]===2?'ill':t[3]===3?'green':'',12)});
  if(s.hand)SYS.forEach(function(q){h+=person(q[1]-pillW(q[0],12)/2-14,q[2])});
  (s.agents||[]).forEach(function(a){var nm=AG[a[0]],cls2=a[0]==='te'?'eng':a[0]==='qa'?'per':'',txt=a[0]==='qa'?nm+' (a person)':nm,w2=pillW(txt,14.5);
    if(a.length>3)h+='<line class="ptr" x1="'+a[1]+'" y1="'+(a[2]-10)+'" x2="'+a[3]+'" y2="'+a[4]+'"/><circle cx="'+a[3]+'" cy="'+a[4]+'" r="6" fill="var(--accent)"/>';
    h+=kg(a[1],a[2],'<g class="ag '+cls2+'"><rect x="'+(-w2/2)+'" y="-12" width="'+w2+'" height="24" rx="12"/><text x="0" y="4.5" text-anchor="middle" font-size="12.5">'+esc(txt)+'</text></g>')});
  if(s.twenty){var L=lots20(s.twenty);L.bl.forEach(function(q,i){h+=chip20(2543+(i%3)*28,725+Math.floor(i/3)*28,cls(q[0],q[1]))});
    var rows=Math.ceil(L.wd.length/6),bh=rows*30+14;
    h+='<rect x="3556" y="545" width="204" height="'+bh+'" rx="10" fill="#fff" stroke="#0F6CBD" stroke-width="2.5" stroke-dasharray="6 4"/>';
    L.wd.forEach(function(q,i){h+=chip20(3568+(i%6)*30,560+Math.floor(i/6)*30,cls(q[0],q[1]))});
    h+=kg(3658,545+bh+22,'<text text-anchor="middle" x="0" y="0" font-size="12" font-weight="700" fill="#0F6CBD">'+2*L.wd.length+' lots with customers (illustrative)</text>')}
  if(s.trace)h+='<path class="trace" d="'+LINE+'"/>';
  (s.calls||[]).forEach(function(d){h+='<path class="ptr" stroke-width="4" d="'+d+'"/>'});
  if(s.grow){for(i=0;i<8;i++)h+='<circle class="gw" cx="'+(3110+i*14)+'" cy="500" r="3" fill="var(--red)" opacity="0"/>'}
  (s.objs||[]).forEach(function(o){h+=calloutSVG(o)});
  $('dyn').innerHTML=h;recollect()}

var PARTNAME=['1 The chain and its numbers','2 When an alarm comes'],STORYN={1:'Step by step, with the numbers',0:'Choose a trigger',2:'Story 1: our routine check finds it on a machine'};
function partOf(s){return s.act===1?1:2}
var inDetail=null,retIdx=0,lastAct=-1,lastPartNo=0;
function partRange(act){var lo=-1,hi=-1;SC.forEach(function(s,i){if(s.act===act){if(lo<0)lo=i;hi=i}});return [lo,hi]}
function idxOf(id){for(var k=0;k<SC.length;k++)if(SC[k].id===id)return k;return 0}
function buildProg(act){var pr=$('prog');pr.innerHTML='';var rg=partRange(act);for(var k=rg[0];k<=rg[1];k++)(function(k){var d=document.createElement('div');d.title=SC[k].id;d.onclick=function(){applyScene(k)};pr.appendChild(d)})(k)}
var TRAIL=[['farm','F-0412'],['tanker','T-1031'],['make-lot','M2609-14'],['pack lot','L263053'],
 ['case label','<span class="ai">(01)</span>10614141000125<span class="ai">(10)</span><b>L263053</b><span class="ai">(15)</span>261212'],['pallet number, 60 cases','(00)306141411234567891'],['despatch advice, 2026-11-02','to 4012345000016'],['roll cage at the DC','040123459876543214'],['shop','4012345001235'],['product barcode','0614141000128']];
(function(){var s='';TRAIL.forEach(function(t,i){s+=(i?'<span class="a" data-i="'+i+'">\u203a</span>':'')+'<span class="t" data-i="'+i+'"><span class="l">'+t[0]+'</span><span class="n">'+t[1]+'</span></span>'});$('trail').innerHTML=s})();
var trailTimers=[],lastTrailN=0;
function showTrail(s,instant){var n=s.trail!=null?s.trail:(s.act===1?0:10);trailTimers.forEach(clearTimeout);trailTimers=[];var prev=lastTrailN;lastTrailN=n;
  Array.prototype.forEach.call($('trail').children,function(e){var i=+e.getAttribute('data-i'),vis=i<n;e.classList.toggle('on',vis);e.classList.toggle('new',vis&&i>=prev&&s.act===1&&n>prev&&e.classList.contains('t'));e.classList.remove('lit')});
  if(s.trailTrace){var els=$('trail').querySelectorAll('.t');for(var i=9;i>=0;i--)(function(i){var f=function(){els[i].classList.add('lit')};if(instant)f();else trailTimers.push(setTimeout(f,(9-i)*350))})(i)}}
function showPanel(s){var p=$('panel'),kind=s.panel||(s.word?'words':null);if(!kind){p.style.display='none';p.className='';return}
  p.innerHTML=PANELS[kind](s);p.className='pn-'+(s.panelPos||'right');p.style.display='block';
  Array.prototype.forEach.call(p.querySelectorAll('[data-go]'),function(b){b.onclick=function(){applyScene(idxOf(b.getAttribute('data-go')))}})}
function applyScene(i,instant){inDetail=null;cur=i;renderScene(SC[i],instant,i)}
function openDetail(key,instant){if(!DET[key])return;playing=false;$('bPlay').textContent='Play';clearTimeout(timer);if(inDetail===null)retIdx=cur;inDetail=key;renderScene(DET[key],instant,-1)}
function closeDetail(){if(inDetail===null)return;applyScene(retIdx,false)}
function renderScene(s,instant,i){
  closeCard();
  var pno=partOf(s);
  Array.prototype.forEach.call($('tabs').children,function(b,k){b.classList.toggle('on',k+1===pno)});
  if(pno!==lastPartNo){lastPartNo=pno;legendUser=false}if(!legendUser)setLegend(s.id==='1.1');
  $('sid').textContent=s.id;
  $('ct').innerHTML='<span>'+esc(s.cap)+(s.ill?' <i class="ill">illustrative: '+esc(s.ill)+'</i>':'')+'</span>';
  showPanel(s);showTrail(s,instant);
  if(s.act!==lastAct){buildProg(s.act);lastAct=s.act}
  if(i>=0){var rg=partRange(s.act);Array.prototype.forEach.call($('prog').children,function(d,k){var q=rg[0]+k;d.className=q<i?'done':q===i?'cur':''})}
  var inDet=!!s.detail;$('bStory').style.display=inDet?'':'none';$('bBack').style.display=$('bNext').style.display=$('bPlay').style.display=inDet?'none':'';
  $('storyname').textContent=STORYN[s.act]+(inDet?' \u00b7 detail':'');
  var ch=$('chips');if(s.chips&&!inDet){ch.innerHTML=s.chips.map(function(c){return '<button class="btn" data-d="'+c+'">'+CHIPNAME[c]+'</button>'}).join('');ch.className=s.fin?'cb':'';ch.style.display='flex';Array.prototype.forEach.call(ch.querySelectorAll('button'),function(b){b.onclick=function(){openDetail(b.getAttribute('data-d'))}})}else ch.style.display='none';
  svg.classList.toggle('allred',!!s.allred);svg.classList.toggle('suspect',!!s.suspect);svg.classList.toggle('incident',s.act>=2);
  setLayer(!!s.layer);cheeseOn=false;
  focusSet=null;if(s.focus&&s.focus.length){focusSet={};s.focus.forEach(function(k){focusSet[k]=1})}
  hlSet={};(s.hl||[]).forEach(function(k){hlSet[k]=1});
  applyDim();applyHl();applyStates(s.st);setDyn(s);setGrid(s.grid);
  $('know').style.display=s.know?'block':'none';
  var tb=$('timeBox');if(s.time&&!s.plan){tb.style.display='';tb.innerHTML=esc(s.time)}else tb.style.display='none';
  var cb=$('clockBox');
  if(s.clock){cb.style.display='';var tgt=s.clock;if(instant||!s.canim){$('clock').textContent=tgt+' hours'}
    else{var t0=performance.now();clockAnim=function(now){var f=clamp((now-t0)/3500,0,1);$('clock').textContent=Math.round(tgt*f)+' hours';if(f>=1)clockAnim=null}}}
  else{cb.style.display='none';clockAnim=null}
  var bn=$('banner');bn.className='';if(s.banner){bn.style.display='';bn.textContent=s.banner}else bn.style.display='none';
  $('fin').innerHTML=s.fin===2?FIN2:FIN1;$('fin').classList.toggle('on',!!s.fin);
  (window.__seen=window.__seen||{})[s.id||('d:'+s.detail)]=1;
  flyTo(viewFor(s),1700,instant);
  clearTimeout(timer);
  if(playing&&i>=0){var rg2=partRange(s.act);timer=setTimeout(function(){if(cur<rg2[1])applyScene(cur+1);else setPlay(false)},Math.max(6500,s.cap.length*70+2500))}}
function setPlay(v){if(inDetail!==null)v=false;playing=v;$('bPlay').textContent=v?'Pause':'Play';clearTimeout(timer);if(v){var rg=partRange(SC[cur].act);if(cur>=rg[1])applyScene(rg[0]);else applyScene(cur)}}
$('bPlay').onclick=function(){setPlay(!playing)};
$('bNext').onclick=function(){if(inDetail!==null)return;var rg=partRange(SC[cur].act);if(cur<rg[1])applyScene(cur+1)};
$('bBack').onclick=function(){if(inDetail!==null)return;var rg=partRange(SC[cur].act);if(cur>rg[0])applyScene(cur-1)};
$('bStory').onclick=closeDetail;
window.addEventListener('keydown',function(e){
  if(inDetail!==null){if(e.key==='Escape')closeDetail();return}
  if(e.key==='ArrowRight'||e.key==='ArrowDown'){$('bNext').onclick();e.preventDefault()}
  else if(e.key==='ArrowLeft'||e.key==='ArrowUp'){$('bBack').onclick();e.preventDefault()}
  else if(e.key===' '){setPlay(!playing);e.preventDefault()}});
PARTNAME.forEach(function(t,k){var b=document.createElement('button');b.className='tab';b.textContent=t;
  b.onclick=function(){legendUser=false;playing=false;$('bPlay').textContent='Play';clearTimeout(timer);applyScene(k?idxOf('2.0'):0)};$('tabs').appendChild(b)});
var DOORS=[['The company\u2019s own check',180],['Official control on the market',41],['Authority in a non-EU country',7],['Sick people (food poisoning)',4],['Monitoring programme',4],['Border control',2],['Not stated',2]];

$('bMenu').onclick=function(){$('legend').classList.remove('on');$('menu').classList.toggle('on')};
var legendUser=false;
function setLegend(v){$('legend').classList.toggle('on',v);document.body.classList.toggle('leg-open',v)}
$('bLeg').onclick=function(){legendUser=true;$('menu').classList.remove('on');setLegend(!$('legend').classList.contains('on'))};
window.addEventListener('keydown',function(e){if(e.key==='Escape'){$('menu').classList.remove('on');$('legend').classList.remove('on')}});
/* ---------- end frame ---------- */
var FIN1='',FIN2='';
(function(){function grid(f){var s='<div class="grid"><span></span>';for(var d=0;d<10;d++)s+='<span style="text-align:center">'+DL[d]+'</span>';
    for(var l=0;l<5;l++){s+='<span>'+NL[l]+'</span>';for(var d2=0;d2<10;d2++){var k=f(l,d2);s+='<div class="c '+k+'">'+(k==='e'?'\u2713':k==='u'?'?':'!')+'</div>'}}return s+'</div>'}
  FIN1='<section><h2 style="color:var(--red)">Today</h2><div class="big">Days</div><div class="mid">to scope the recall</div>'+grid(function(){return 'r'})+
   '<div class="mid">100 of 100 lots recalled</div></section>'+
   '<section><h2 style="color:var(--green)">With the solution</h2><div class="big">Under an hour</div><div class="mid">from the lab result to a signed scope</div>'+grid(cls)+
   '<div class="mid">32 of 100 lots: 16 affected, 16 uncertain <i class="ill">illustrative</i></div><div>68 lots clear by the records.</div></section>';})();


/* ---------- plain words ---------- */
var WORDS=[['swab','Swab','A sterile sponge on a stick, wiped over a machine surface and sent to the lab. About two days later: positive (listeria found there) or negative. It tests the machine, not the cheese'],
 ['product','Product test','A pack of cheese sent to the lab. It tests the cheese, not the machine'],
 ['slicer','Slicer','The machine that cuts a cheese block into slices just before packing. Its blade touches every slice'],
 ['brine','Brine bath','A big tank of salt water. The young cheeses float in it for hours or days to take up salt. The same water is used for months'],
 ['ripen','Ripening room','A cool, damp room where cheeses rest on racks for weeks to develop taste'],
 ['lot','Lot','Everything packed in one run on one line; the number printed on the pack']];
function wsvg(id){var g=function(ic,sc){return '<g class="pl" style="--c:#0F6CBD" transform="translate(70 52) scale('+sc+')">'+ic+'</g>'};
  if(id==='slicer')return g(IC.slice(),.8);if(id==='brine')return g(IC.brine(),.85);if(id==='ripen')return g(IC.ripen(),.75);
  if(id==='lot')return '<rect x="26" y="22" width="88" height="60" rx="5" fill="#fff" stroke="#16202F" stroke-width="2.5"/><rect x="32" y="28" width="76" height="20" fill="#F6D77A" stroke="#C2620A"/>'+ean13('0614141000128',36,54,.5,14)+'<text x="70" y="78" font-size="10" font-weight="700" text-anchor="middle" style="font-family:Consolas,monospace">L263053</text>';
  if(id==='product')return '<rect x="6" y="30" width="54" height="40" rx="4" fill="#fff" stroke="#16202F" stroke-width="2.5"/><rect x="11" y="35" width="44" height="14" fill="#F6D77A"/><path d="M66 50H86M80 44L86 50L80 56" stroke="#C2620A" stroke-width="3" fill="none"/><g class="pl" style="--c:#0F9AA8" transform="translate(108 52) scale(.6)">'+ICON.lab()+'</g>';
  return ''}
function seqSVG(kind){var A=function(x){return '<path d="M'+x+' 60H'+(x+26)+'M'+(x+19)+' 53L'+(x+26)+' 60L'+(x+19)+' 67" stroke="#C2620A" stroke-width="3" fill="none"/>'},L=function(x,t){return '<text x="'+x+'" y="122" font-size="13" font-weight="700" text-anchor="middle">'+t+'</text>'};
  var first=kind==='swab'?'<g class="pl" style="--c:#0F6CBD"><circle class="b" cx="62" cy="68" r="34"/><path class="s" d="M62 68L42 48M62 68L82 50M62 68L50 96"/><circle class="f" cx="62" cy="68" r="4"/></g><path d="M10 14L52 40" stroke="#8A6A3A" stroke-width="5" stroke-linecap="round"/><rect x="46" y="36" width="20" height="12" rx="6" transform="rotate(30 56 42)" fill="#F6D77A" stroke="#8A6A3A" stroke-width="2"/>'+L(62,'wipe the blade')
    :'<rect x="22" y="38" width="80" height="56" rx="5" fill="#fff" stroke="#16202F" stroke-width="2.5"/><rect x="28" y="44" width="68" height="20" fill="#F6D77A" stroke="#C2620A"/><text x="62" y="84" font-size="12" font-weight="700" text-anchor="middle">L263053</text>'+L(62,'take a pack');
  return '<svg viewBox="0 0 640 130" style="display:block;width:100%;height:auto;margin-top:4px">'+first+A(108)+
   '<rect x="176" y="26" width="26" height="74" rx="12" fill="#fff" stroke="#16202F" stroke-width="2.5"/><rect x="173" y="20" width="32" height="10" rx="3" fill="#16202F"/><rect x="183" y="56" width="12" height="30" rx="6" fill="#F6D77A" stroke="#8A6A3A"/>'+L(189,kind==='swab'?'sealed tube':'sealed bag')+A(224)+
   '<g class="pl" style="--c:#0F9AA8" transform="translate(300 62) scale(.95)">'+ICON.lab()+'</g>'+L(300,'the lab')+A(342)+
   '<circle cx="418" cy="62" r="32" fill="#fff" stroke="#16202F" stroke-width="2.5"/><path d="M418 62V40M418 62L434 70" stroke="#16202F" stroke-width="3" stroke-linecap="round"/>'+L(418,'about 2 days')+A(460)+
   '<rect x="500" y="30" width="62" height="34" rx="6" fill="#D13438"/><text x="531" y="54" font-size="22" font-weight="700" text-anchor="middle" fill="#fff">+</text><text x="568" y="52" font-size="13" font-weight="700">positive</text><text x="568" y="65" font-size="11" fill="#53617A">found</text>'+
   '<rect x="500" y="76" width="62" height="34" rx="6" fill="#2E8B3A"/><text x="531" y="100" font-size="22" font-weight="700" text-anchor="middle" fill="#fff">\u2212</text><text x="568" y="98" font-size="13" font-weight="700">negative</text><text x="568" y="111" font-size="11" fill="#53617A">not found</text></svg>'}
var PANELS={
 chooser:function(){var s='<h3>Who can raise the alarm?</h3><div class="tiny">Dairy listeria alerts in the EU, 2020 to 2025: 240 alerts, by who found them first (research library, RASFF extract)</div><div class="doors">';
  DOORS.forEach(function(q,i){var go=i<1,lab=i===0?'Story 1: our routine check finds it on a machine':q[0],tg=go?'button':'div';
    s+='<'+tg+' class="door '+(go?'go':'off')+'"'+(go?' data-go="2.1"':'')+'><span>Door '+(i+1)+'</span><span>'+esc(lab)+(go?'<small>'+esc(q[0])+'</small>':'')+'</span><span class="bar"><i style="width:'+(q[1]/180*100)+'%"></i></span><b>'+q[1]+(go?' of 240':'')+'</b></'+tg+'>'});
  return s+'</div>'},
 words:function(s){return '<h3>In plain words</h3>'+(s.word||[]).map(wordHTML).join('')},
 sign:function(){return '<h3>Scope version 1</h3><div class="sign"><div><b>32 lots</b> in scope, out of 100 <i class="ill">illustrative</i></div><div class="tiny" style="margin-top:6px">Assumptions the QA director accepts:</div><ul><li>Slicer 3 is the source</li><li>Lines 1 and 2 ran in another hall</li><li>Line 5 rework record is missing: those lots stay in the scope</li></ul><div class="tiny">Role: the agents propose, the QA director decides and signs.</div><svg viewBox="0 0 300 60" style="width:100%;max-width:300px;display:block;margin-top:4px"><path d="M10 40C30 5 45 55 65 25S95 10 110 38 140 50 160 22 190 40 230 30" fill="none" stroke="#16202F" stroke-width="3" stroke-linecap="round"/></svg><div class="sg">Signed: QA director, 15:35</div></div>'},
 recap:function(){var R=[['Farm','F-0412','y','dairy'],['Tanker','T-1031, compartment B','y','dairy'],['Make-lot','M2609-14','y','dairy'],['Pack lot','L263053, printed on the pack','y','dairy'],['Case label','(10)L263053','y','dairy'],['Pallet','(00)306141411234567891, with its lot','y','cold store'],['Despatch advice','lot to customer','y','dairy'],['Distribution centre','pallet number; lot only if the retailer keeps it','p','partly'],['Shop','0614141000128: product only','n','no'],['Home','lot printed on the pack','h','by eye']],c={y:'y',p:'p',n:'n',h:'h'};
  var s='<h3>Who can read the lot?</h3><table>';R.forEach(function(q){s+='<tr><td><b>'+q[0]+'</b></td><td>'+esc(q[1])+'</td><td><span class="chp '+c[q[2]]+'">'+({y:'yes',p:'partly',n:'no',h:'by reading'}[q[2]])+'</span></td></tr>'});return s+'</table>'},
 rootcause:function(){return '<h3>What the records say about the cause</h3><ul><li><b>Day 0, before the start:</b> the cleaning of slicer 3 was cut short; the disinfection step is not signed (cleaning record)</li><li><b>Day 0:</b> the routine swab is taken on slicer 3</li><li><b>Day 2:</b> the swab is positive</li></ul><p>This is a lead, not a proof. The cause is not known inside this week, and the lead does not narrow the scope.</p><h4>Proposed action</h4><p>A full cleaning of slicer 3, checked by a swab, before it runs again.</p><p class="tiny">A person decides. The agent only proposes.</p>'},

 lab:function(){return '<div class="two"><div class="card"><h3>Swab: tests the machine</h3>'+seqSVG('swab')+'<p class="rec"><b>Sample W-261102-0031</b>. Its record says which machine and when: <b>slicer 3, Day 0</b></p></div><div class="card"><h3>Product test: tests the cheese</h3>'+seqSVG('prod')+'<p class="rec"><b>Sample P-261102-0007</b>. Its record says which lot: <b>L263053</b></p></div></div>'},
 records:function(){return '<h3>Records in the dairy</h3><div class="tiny">Typical picture; varies by plant</div><h4 class="ok">Automatic</h4><ul><li>Lot and best-before date sent from the production order to the printer</li><li>Case label</li><li>Pallet number made at the palletiser</li><li>Pallets scanned at loading</li><li>Automatic cleaning cycles</li></ul><h4 class="hand">By hand or on paper</h4><ul><li>Hand cleaning of a slicer (checklist)</li><li>Repair jobs</li><li>Reuse of offcuts (rework)</li><li>Brine bath and ripening rack logs</li></ul><p><b>The weak records are the ones around the machines.</b></p>'}
};
function wordHTML(id){var w=WORDS.filter(function(x){return x[0]===id})[0];
  return '<div class="w">'+(id==='swab'?'':'<svg viewBox="0 0 140 100" width="84" height="60">'+wsvg(id)+'</svg>')+'<div><b>'+esc(w[1])+'</b><br>'+esc(w[2])+'</div></div>'+(id==='swab'?seqSVG('swab'):'')}
$('bWords').onclick=function(){var w=$('words');if(w.style.display==='block'){w.style.display='none';return}
  w.innerHTML='<button class="x" aria-label="Close">&times;</button><h2>Words</h2>'+WORDS.map(function(x){return wordHTML(x[0])}).join('');w.style.display='block';w.querySelector('.x').onclick=function(){w.style.display='none'}};

/* ---------- main loop ---------- */
function frame(now){
  if(tween){var f=clamp((now-tween.t0)/tween.d,0,1),e=ease(f);
    cam.cx=tween.f.cx+(tween.t.cx-tween.f.cx)*e;cam.cy=tween.f.cy+(tween.t.cy-tween.f.cy)*e;
    cam.w=Math.exp(Math.log(tween.f.w)+(Math.log(tween.t.w)-Math.log(tween.f.w))*e);dirty=true;if(f>=1)tween=null}
  if(dirty)applyCam();
  /* the moving dots, trucks and growth rings are placed only while the map can be seen (the twin page keeps it hidden):
     each place is computed from the time alone, so the first frame it is shown again puts them where they would be */
  if(getComputedStyle(svg).visibility!=='hidden'){
  var kd=clamp(.9/scale,.5,2.2),red=svg.classList.contains('allred');
  for(var i=0;i<dots.length;i++){var d=dots[i],t=((now/1000*d.sp/d.len)+d.ph)%1,pt=d.el.getPointAtLength(t*d.len);
    d.g.setAttribute('transform','translate('+pt.x.toFixed(1)+' '+pt.y.toFixed(1)+') scale('+kd.toFixed(2)+')');
    d.c.setAttribute('fill',red?'#D13438':(t<d.p.s?d.p.a:d.p.b))}
  for(var ti=0;ti<RP.length;ti++){var rp=RP[ti],L2=rp.len,u=(now/1000*rp.sp+ti*170)%(2*L2),out2=u<L2,s2=out2?L2-u:u-L2,pp=rp.el.getPointAtLength(s2),pq=rp.el.getPointAtLength(clamp(s2+(out2?-4:4),0,L2)),fl=(pq.x-pp.x)<0?-1:1;
    rp.g.setAttribute('transform','translate('+pp.x.toFixed(1)+' '+(pp.y-12).toFixed(1)+') scale('+fl+' 1)');
    rp.l.setAttribute('transform','translate('+pp.x.toFixed(1)+' '+(pp.y-26-10*K).toFixed(1)+') scale('+(K*.85).toFixed(3)+')')}
  var gw=svg.querySelectorAll('.gw');if(gw.length){var ph=(now/1000)%4;gw.forEach(function(c,j){c.setAttribute('opacity',ph>j/4?.9:0);  c.setAttribute('r',3+(ph*2)%5)})}}
  if(clockAnim)clockAnim(now);
  requestAnimationFrame(frame)}

/* ---------- init ---------- */
function onResize(){sizeUpdate()}
window.addEventListener('resize',onResize);
if(window.ResizeObserver)new ResizeObserver(sizeUpdate).observe(svg);
sizeUpdate();recollect();
var qp=new URLSearchParams(location.search),q=qp.get('scene'),qd=qp.get('detail'),start=0,pq=qp.get('part');
if(pq==='alarm')start=idxOf('2.0');
if(q)for(var j=0;j<N;j++)if(SC[j].id===q)start=j;
if(qd&&DET[qd]){applyScene(homeFor(qd),true);openDetail(qd,true)}else applyScene(start,true);
requestAnimationFrame(frame);

window.__MAP={ICON:ICON,IC:IC,pc:pc,PARTY:PARTY,esc:esc,wrap:wrap,$:$};
})();
