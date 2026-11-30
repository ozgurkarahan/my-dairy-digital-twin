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
