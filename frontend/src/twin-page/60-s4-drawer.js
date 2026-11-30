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
