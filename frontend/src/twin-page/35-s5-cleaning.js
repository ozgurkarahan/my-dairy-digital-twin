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
