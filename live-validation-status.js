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
// Descriptive research indicator only; thresholds are fixed, not calibrated.
function goalActivity(w,q,now){
 const fresh=t=>Number.isFinite(Date.parse(t))&&Date.parse(t)<=now&&now-Date.parse(t)<=120000;
 if(!valid(w,"observed_deltas_only",now)||w.version!=="5.29"||w.sourceTimestampVerified!==false||w.modelCalibrated!==false||
 !valid(q,"live_analysis_quality_only",now)||q.version!=="5.15"||q.sourceTimestampVerified!==false||q.modelCalibrated!==false||
 !fresh(w.updatedAt)||!fresh(q.updatedAt)||w.sourceUpdatedAt!==q.updatedAt||!Array.isArray(w.rows)||!Array.isArray(q.rows)||w.rows.length>48||q.rows.length>48)return [];
 const pair=a=>Array.isArray(a)&&a.length===2&&a.every(count);
 const key=r=>JSON.stringify([r?.league,r?.eventId]);
 const unique=(rows,r)=>rows.filter(x=>key(x)===key(r)).length===1;
 const out=[];
 for(const r of w.rows){
  if(!r||!unique(w.rows,r)||!fresh(r.receivedAt)||!Number.isInteger(r.minute)||r.minute<5||r.minute>=90)continue;
  const matches=q.rows.filter(x=>key(x)===key(r));if(matches.length!==1)continue;
  const x=matches[0],o=x.observation;
  if(!x||x.quality!=="observation_ready"||x.home!==r.home||x.away!==r.away||x.kickoff!==r.kickoff||!Number.isFinite(Date.parse(x.kickoff))||Date.parse(x.kickoff)>Date.parse(x.receivedAt)||
   typeof r.home!=="string"||typeof r.away!=="string"||r.home===r.away||typeof r.eventId!=="string"||!/^\d+$/.test(r.eventId)||
   x.receivedAt!==r.receivedAt||o?.state!=="in"||!new RegExp("^"+r.minute+"['′]$").test(o.clock)||!pair(o.score)||!pair(o.metrics?.redCards)||o.metrics.redCards.some(Boolean))continue;
  for(const target of [5,10]){
   const d=r.windows?.[String(target)],ch=d?.changes;
   if(!d||d.targetMinutes!==target||d.toMinute!==r.minute||!Number.isInteger(d.fromMinute)||d.fromMinute<0||d.fromMinute>=r.minute||d.fromMinute<45&&r.minute>=45||
    d.observedMatchMinutes!==r.minute-d.fromMinute||Math.abs(d.observedMatchMinutes-target)>1||!count(d.receiptGapSeconds)||Math.abs(d.receiptGapSeconds/60-d.observedMatchMinutes)>3||
    !["score","shots","shotsOnTarget","corners","redCards"].every(k=>pair(ch?.[k]))||ch.redCards.some(Boolean)||ch.shotsOnTarget.some((v,i)=>v>ch.shots[i])||
    !["shots","shotsOnTarget","corners","redCards"].every(k=>pair(o.metrics?.[k])&&ch[k].every((v,i)=>v<=o.metrics[k][i]))||ch.score.some((v,i)=>v>o.score[i]))continue;
   const shots=ch.shots.reduce((a,b)=>a+b,0),on=ch.shotsOnTarget.reduce((a,b)=>a+b,0);
   out.push({home:r.home,away:r.away,minute:r.minute,span:d.observedMatchMinutes,shots,on,corners:ch.corners.reduce((a,b)=>a+b,0),high:shots>=(target===5?3:5)&&on>=(target===5?1:2)});
   break;
  }
 }
 return out;
}
if(typeof module!=="undefined"&&module.exports)module.exports={summarize,goalActivity};
if(typeof document==="undefined")return;
const panel=document.getElementById("live-validation-panel"),root=document.getElementById("live-validation-status");
if(!panel||!root)return;
const visible=()=>!document.hidden&&!document.getElementById("view-live").hidden&&document.querySelector("#view-live [data-sport=football]")?.getAttribute("aria-pressed")==="true";
let running=false,last=0,cache=null;
const el=(tag,value)=>{const n=document.createElement(tag);n.textContent=value;return n;};
const ts=v=>new Date(v).toLocaleString("tr-TR",{timeZone:"Europe/Istanbul"})+" TSİ";
function render(){
 const {performance:p,windows:w,cadence:c,windowsFresh:f}=summarize(...(cache?cache.slice(0,3):[null,null,null]),Date.now());
 const parts=[el("p","Canlı tahmin motoru: onay bekliyor.")];
 parts.push(el("p",p?p.recorded+" senaryo · "+p.counts.evaluated+" doğrulanmış sonuç":"Canlı doğrulama raporu yok."));
 if(p)parts.push(el("p","Son sonuç raporu: "+ts(p.updatedAt)));
 if(w){parts.push(el("p",w.archivedEvents+" arşiv maç · "+w.archivedPoints+" gözlem"));
 parts.push(el("p",f?"Son veri pencereleri (5/10/15 dk): "+["5","10","15"].map(k=>w.windowCounts[k]).join(" / "):"Güncel dakika penceresi doğrulanamadı."));
 parts.push(el("p","Son gözlem raporu: "+ts(w.updatedAt)));}
 if(c)parts.push(el("p","Planlanan: "+c.scheduledIntervalMinutes+" dk · Ölçülen medyan aralık: "+c.within180Minutes.median.toLocaleString("tr-TR",{maximumFractionDigits:2})+" dk"));
 const signals=goalActivity(w,cache?.[3],Date.now());
 parts.push(el("h3","Gol beklentisi · araştırma sinyali"));
 if(!signals.length)parts.push(el("p","Güncel eşleşen dakika verisi yok; gol sinyali üretilmedi."));
 for(const s of signals){
  parts.push(el("p",s.home+" – "+s.away+" · "+s.minute+". dakika"));
  parts.push(el("p",s.high?"Hücum yoğunluğu yüksek (deneysel)":"Belirlenen hücum eşiği aşılmadı"));
  parts.push(el("p","Son "+s.span+" maç dakikası: "+s.shots+" şut, "+s.on+" isabetli şut, "+s.corners+" korner."));
 }
 parts.push(el("p","Deneysel eşikler: yaklaşık 5 dakikada 3 şut ve 1 isabet veya yaklaşık 10 dakikada 5 şut ve 2 isabet. Gol olasılığı değildir; doğrulanmış tahmin modeli yok."));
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
 const reports=await Promise.all(["live_performance_research","live_observation_windows","live_cadence_report","live_analysis_quality"].map(async k=>{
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