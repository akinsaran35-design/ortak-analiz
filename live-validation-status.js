(function(){
"use strict";
const BASE="https://raw.githubusercontent.com/akinsaran35-design/ortak-analiz/live-data/";
const count=x=>Number.isSafeInteger(x)&&x>=0;
function valid(r,mode,now){
 if(!r||r.mode!==mode||r.predictionsEnabled!==false)return false;
 const t=Date.parse(r.updatedAt);
 return Number.isFinite(t)&&t<=now;
}
function summarize(perf,windows,cadence,now){
 const p=valid(perf,"research_only",now)&&perf.version==="5.19"&&perf.modelCalibrated===false&&count(perf.recorded)&&count(perf.counts?.evaluated)&&perf.counts.evaluated<=perf.recorded?perf:null;
 const w=valid(windows,"observed_deltas_only",now)&&windows.version==="5.29"&&windows.modelCalibrated===false&&count(windows.archivedEvents)&&count(windows.archivedPoints)&&["5","10","15"].every(k=>count(windows.windowCounts?.[k]))?windows:null;
 const c=valid(cadence,"collection_cadence_audit_only",now)&&cadence.scheduleGuaranteed===false&&count(cadence.runs)&&typeof cadence.within180Minutes?.median==="number"&&Number.isFinite(cadence.within180Minutes.median)&&cadence.within180Minutes.median>=0?cadence:null;
 return {performance:p,windows:w,cadence:c,windowsFresh:!!w&&now-Date.parse(w.updatedAt)<=120000};
}
if(typeof module!=="undefined"&&module.exports)module.exports={summarize};
if(typeof document==="undefined")return;
const panel=document.getElementById("live-validation-panel"),root=document.getElementById("live-validation-status");
if(!panel||!root)return;
const visible=()=>!document.hidden&&!document.getElementById("view-live").hidden&&document.querySelector("#view-live [data-sport=football]")?.getAttribute("aria-pressed")==="true";
let running=false,last=0,cache=null;
const el=(tag,value)=>{const n=document.createElement(tag);n.textContent=value;return n;};
const ts=v=>new Date(v).toLocaleString("tr-TR",{timeZone:"Europe/Istanbul"})+" TSİ";
function render(){
 const {performance:p,windows:w,cadence:c,windowsFresh:f}=summarize(...(cache||[null,null,null]),Date.now());
 const parts=[el("p","Canlı tahmin motoru: onay bekliyor.")];
 parts.push(el("p",p?p.recorded+" senaryo · "+p.counts.evaluated+" doğrulanmış sonuç":"Canlı doğrulama raporu yok."));
 if(p)parts.push(el("p","Son sonuç raporu: "+ts(p.updatedAt)));
 if(w){parts.push(el("p",w.archivedEvents+" arşiv maç · "+w.archivedPoints+" gözlem"));
 parts.push(el("p",f?"Son veri pencereleri (5/10/15 dk): "+["5","10","15"].map(k=>w.windowCounts[k]).join(" / "):"Güncel dakika penceresi doğrulanamadı."));
 parts.push(el("p","Son gözlem raporu: "+ts(w.updatedAt)));}
 if(c)parts.push(el("p","Planlanan: "+c.scheduledIntervalMinutes+" dk · Ölçülen medyan aralık: "+c.within180Minutes.median.toLocaleString("tr-TR",{maximumFractionDigits:2})+" dk"));
 parts.push(el("p","Veri sağlayıcısının anlık zaman damgası doğrulanmadı. Geçmiş senaryolar ve gözlemler bahis önerisi değildir."));
 root.replaceChildren(...parts);
}
async function load(){
 panel.hidden=!visible();
 if(panel.hidden||running)return;
 render();
 if(Date.now()-last<60000)return;
 last=Date.now();running=true;
 try{
 const reports=await Promise.all(["live_performance_research","live_observation_windows","live_cadence_report"].map(async k=>{
 const controller=new AbortController(),timer=setTimeout(()=>controller.abort(),8000);
 try{const res=await fetch(BASE+k+".json?ts="+Date.now(),{cache:"no-store",signal:controller.signal});return res.ok?await res.json():null;}catch(_){return null;}finally{clearTimeout(timer);}
 }));
 cache=reports;render();
 }finally{running=false;}
}
document.addEventListener("click",e=>{if(e.target.closest?.("[data-tab],[data-sport],#refresh"))void load();});
document.addEventListener("visibilitychange",()=>void load());
setInterval(()=>void load(),15000);
void load();
})();