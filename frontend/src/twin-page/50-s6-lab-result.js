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
