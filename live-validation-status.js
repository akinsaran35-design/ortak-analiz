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
// Full-match conditional scenario. Fixed assumptions, not fitted to outcomes.
// Prior: 1.3 goals/team/90, equivalent to 30 minutes; 0.30 goals per shot on target.
function goalActivity(q,now){
 const fresh=t=>Number.isFinite(Date.parse(t))&&Date.parse(t)<=now&&now-Date.parse(t)<=120000;
 if(!valid(q,"live_analysis_quality_only",now)||q.version!=="5.15"||q.sourceTimestampVerified!==false||q.modelCalibrated!==false||q.decision!=="PAS"||
 !fresh(q.updatedAt)||!Array.isArray(q.rows)||q.rows.length>48)return [];
 const pair=a=>Array.isArray(a)&&a.length===2&&a.every(count);
 const key=r=>JSON.stringify([r?.league,r?.eventId]);
 const out=[];
 for(const r of q.rows){
  const o=r?.observation,m=o?.metrics;
  if(!r||q.rows.filter(x=>key(x)===key(r)).length!==1||r.quality!=="observation_ready"||!fresh(r.receivedAt)||Date.parse(r.receivedAt)>Date.parse(q.updatedAt)||
   typeof r.league!=="string"||typeof r.eventId!=="string"||!/^\d+$/.test(r.eventId)||typeof r.home!=="string"||!r.home.trim()||typeof r.away!=="string"||!r.away.trim()||r.home===r.away||
   !Number.isFinite(Date.parse(r.kickoff))||Date.parse(r.kickoff)>Date.parse(r.receivedAt)||
   o?.state!=="in"||!["STATUS_FIRST_HALF","STATUS_SECOND_HALF","STATUS_IN_PROGRESS"].includes(o.status)||!pair(o.score)||
   !["shots","shotsOnTarget","corners","yellowCards","redCards"].every(k=>pair(m?.[k]))||m.redCards.some(Boolean)||m.shotsOnTarget.some((v,i)=>v>m.shots[i])||
   !Array.isArray(m.possession)||m.possession.length!==2||!m.possession.every(v=>typeof v==="number"&&Number.isFinite(v)&&v>=0&&v<=100)||Math.abs(m.possession[0]+m.possession[1]-100)>2)continue;
  const clock=/^([0-9]{1,2})['′]$/.exec(o.clock);
  const minute=clock?Number(clock[1]):NaN;
  if(!Number.isInteger(minute)||minute<10||minute>=90||o.status==="STATUS_FIRST_HALF"&&minute>45||o.status==="STATUS_SECOND_HALF"&&minute<45)continue;
  // Estimate scoring intensity using cumulative SOT; shrink early small samples to a fixed prior.
  // Score determines total-goal scenario; score-dependent tactics, red cards and added time not fitted.
  const remaining=m.shotsOnTarget.map(s=>(.30*s+1.3*30/90)/(minute+30)*(90-minute));
  const lambda=remaining[0]+remaining[1];
  const total=o.score[0]+o.score[1];
  const atLeast=n=>{if(n<=0)return 1;let p=Math.exp(-lambda),sum=p;for(let k=1;k<n;k++){p*=lambda/k;sum+=p;}return Math.max(0,Math.min(1,1-sum));};
  out.push({home:r.home,away:r.away,minute,score:o.score,shots:m.shots,on:m.shotsOnTarget,corners:m.corners,possession:m.possession,yellowCards:m.yellowCards,remaining,atLeastOne:atLeast(1),over15:atLeast(2-total),over25:atLeast(3-total),mode:"uncalibrated_research_scenario"});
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
 const signals=goalActivity(cache?.[3],Date.now());
 parts.push(el("h3","Gol beklentisi · maç geneli"));
 if(!signals.length)parts.push(el("p","Güncel ve yeterli maç geneli verisi yok; senaryo hesaplanmadı."));
 for(const s of signals){
  parts.push(el("p",s.home+" – "+s.away+" · "+s.minute+". dakika · "+s.score.join(" – ")));
  parts.push(el("p","Maç başından itibaren: "+s.shots.join(" – ")+" şut, "+s.on.join(" – ")+" isabetli şut, "+s.corners.join(" – ")+" korner."));
  parts.push(el("p","Topa sahip olma: "+s.possession.join(" – ")+" % · Sarı kart: "+s.yellowCards.join(" – ")));
  parts.push(el("p","Deneysel kalan gol beklentisi: "+s.remaining.reduce((a,b)=>a+b,0).toLocaleString("tr-TR",{maximumFractionDigits:2})));
  parts.push(el("p","En az bir gol daha · koşullu senaryo: %"+Math.round(s.atLeastOne*100)));
  parts.push(el("p","1.5 / 2.5 üst · koşullu senaryo: %"+Math.round(s.over15*100)+" / %"+Math.round(s.over25*100)));
 }
 parts.push(el("p","Kalibrasyonsuz Poisson senaryosu: maç başından itibaren isabetli şutlar, skor, dakika ve kalan normal süre. Sabit varsayımlar: takım başına 90 dakikada 1,3 gol öncülü (30 dakika ağırlık), isabetli şut başına 0,30 gol. Diğer istatistikler bağlamdır; katsayıları öğrenilmedi. Uzatma, skor taktikleri ve kırmızı kart etkisi modellenmedi. Gerçek gol olasılığı veya bahis önerisi değildir."));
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