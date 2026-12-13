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
   o?.state!=="in"||!["STATUS_FIRST_HALF","STATUS_HALFTIME","STATUS_SECOND_HALF","STATUS_IN_PROGRESS"].includes(o.status)||!pair(o.score)||
   !["shots","shotsOnTarget","corners","yellowCards","redCards"].every(k=>pair(m?.[k]))||m.redCards.some(Boolean)||m.shotsOnTarget.some((v,i)=>v>m.shots[i])||
   !Array.isArray(m.possession)||m.possession.length!==2||!m.possession.every(v=>typeof v==="number"&&Number.isFinite(v)&&v>=0&&v<=100)||Math.abs(m.possession[0]+m.possession[1]-100)>2)continue;
  const regular=/^([0-9]{1,2})['′]$/.exec(o.clock);
  // ESPN uses 45'+2' as well as 45+2'. First-half added time is exposure,
  // not second-half regulation time. No unsupported 90+ projection.
  const added=/^45['′]?\+([1-9][0-9]?)['′]$/.exec(o.clock);
  const minute=regular?Number(regular[1]):added?45:NaN;
  const firstHalfAdded=added?Number(added[1]):0;
  if(!Number.isInteger(minute)||minute<10||minute>=90||firstHalfAdded>20||
   (added&&!["STATUS_FIRST_HALF","STATUS_HALFTIME"].includes(o.status))||
   (o.status==="STATUS_HALFTIME"&&minute!==45)||
   (o.status==="STATUS_FIRST_HALF"&&minute>45)||
   (o.status==="STATUS_SECOND_HALF"&&minute<45))continue;
  const elapsed=minute+firstHalfAdded;
  // Remaining regulation excludes added time; include observed added time in exposure.
  const remaining=m.shotsOnTarget.map(s=>(.30*s+1.3*30/90)/(elapsed+30)*(90-minute));
  const lambda=remaining[0]+remaining[1];
  const total=o.score[0]+o.score[1];
  const atLeast=n=>{if(n<=0)return 1;let p=Math.exp(-lambda),sum=p;for(let k=1;k<n;k++){p*=lambda/k;sum+=p;}return Math.max(0,Math.min(1,1-sum));};
  out.push({league:r.league,eventId:r.eventId,kickoff:r.kickoff,receivedAt:r.receivedAt,home:r.home,away:r.away,minute,observedClock:o.clock,observedStatus:o.status,elapsed,firstHalfAdded,score:o.score,shots:m.shots,on:m.shotsOnTarget,corners:m.corners,possession:m.possession,yellowCards:m.yellowCards,remaining,atLeastOne:atLeast(1),over15:atLeast(2-total),over25:atLeast(3-total),mode:"uncalibrated_research_scenario"});
 }
 return out;
}
// Historical reconstruction only: never passed to the prospective ledger.
function snapshotScenarios(q,now){
 const t=Date.parse(q?.updatedAt);
 if(!Number.isFinite(t)||t>now||now-t>20*60000)return [];
 return goalActivity(q,t).filter(s=>now-Date.parse(s.receivedAt)<=20*60000).map(s=>({...s,snapshotOnly:true,ageSeconds:Math.floor((now-Date.parse(s.receivedAt))/1000)}));
}
if(typeof module!=="undefined"&&module.exports)module.exports={summarize,goalActivity,snapshotScenarios};
if(typeof document==="undefined")return;
const panel=document.getElementById("live-validation-panel"),root=document.getElementById("live-validation-status");
if(!panel||!root)return;
const visible=()=>!document.hidden&&!document.getElementById("view-live").hidden&&document.querySelector("#view-live [data-sport=football]")?.getAttribute("aria-pressed")==="true";
let running=false,last=0,cache=null;
const el=(tag,value)=>{const n=document.createElement(tag);n.textContent=value;return n;};
const ts=v=>new Date(v).toLocaleString("tr-TR",{timeZone:"Europe/Istanbul"})+" TSİ";
function element(tag,cls,content){const n=el(tag,content||"");if(cls)n.className=cls;return n;}
function tile(label,value){const n=element("div","live-stat-tile");n.append(el("small",label),el("strong",value));return n;}
function resultRow(label,value){const n=element("div","live-goal-row");n.append(el("span",label),el("strong",value));return n;}
function fmt(v){return v.toLocaleString("tr-TR",{maximumFractionDigits:2});}
function cumulativeReport(r,now){
 if(!valid(r,"cumulative_live_research_only",now)||r.version!=="1.0"||r.model!=="cumulative-sot-v1"||r.modelCalibrated!==false||r.threshold!==.5||r.policy!=="first_eligible_observation_per_event"||!count(r.recorded)||!["evaluated","pending","conflict","invalid"].every(k=>count(r.counts?.[k]))||Object.values(r.counts).reduce((a,b)=>a+b,0)!==r.recorded)return null;
 for(const k of ["atLeastOne","over15","over25"]){
  const m=r.markets?.[k];
  if(!m||!["tested","correct","incorrect","excludedAlreadyReached"].every(x=>count(m[x]))||m.correct+m.incorrect!==m.tested||m.tested+m.excludedAlreadyReached!==r.counts.evaluated)return null;
 }
 return r;
}
function render(){
 const now=Date.now();
 const {performance:p,windows:w,cadence:c,windowsFresh:f}=summarize(...(cache?cache.slice(0,3):[null,null,null]),now);
 const q=cache?.[3],signals=goalActivity(q,now);
 const parts=[element("p","radar-caption","Maç geneli · deneysel gol analizi"),element("h3","radar-section-title","Canlı maçlar ve radar akışı")];
 // Historical scenarios are explicitly reconstructed at receipt, never live forecasts.
 const candidates=valid(q,"live_analysis_quality_only",now)&&q.version==="5.15"&&q.sourceTimestampVerified===false&&Array.isArray(q.rows)&&q.rows.length<=48?q.rows:[];
 const pairs=a=>Array.isArray(a)&&a.length===2&&a.every(v=>Number.isFinite(v)&&v>=0);
 const rows=candidates.filter(r=>r&&r.quality==="observation_ready"&&r.observation?.state==="in"&&typeof r.home==="string"&&typeof r.away==="string"&&Number.isFinite(Date.parse(r.receivedAt))&&Date.parse(r.receivedAt)<=Date.parse(q.updatedAt)&&now-Date.parse(r.receivedAt)<=6*3600000&&pairs(r.observation.score)&&typeof r.observation.clock==="string"&&["shots","shotsOnTarget","corners","possession","yellowCards"].every(k=>pairs(r.observation.metrics?.[k]))&&candidates.filter(x=>x?.league===r.league&&x?.eventId===r.eventId).length===1);
 const cov=q?.coverage,age=now-Date.parse(q?.updatedAt),reportValid=valid(q,"live_analysis_quality_only",now)&&q.version==="5.15",currentReport=reportValid&&Number.isFinite(age)&&age>=0&&age<=120000;
 const health=element("section","live-validation-box radar-source-health");
 health.append(el("h3","Canlı veri durumu"));
 health.append(element("p","subtle",reportValid?"Son yayımlanan rapor: "+ts(q.updatedAt)+(currentReport?" · Yeni rapor":" · Güncel değil"):"Geçerli kaynak raporu alınamadı."));
 const keys=["configuredCompetitions","scoreboardGroups","failedGroups","detected","requested","unrequested","observationReady"];
 if(reportValid&&cov&&keys.every(k=>count(cov[k]))&&cov.configuredCompetitions>0&&cov.scoreboardGroups===2*cov.configuredCompetitions&&cov.failedGroups<=cov.scoreboardGroups&&cov.requested+cov.unrequested===cov.detected&&cov.requested===candidates.length&&cov.observationReady<=cov.requested){
  const grid=element("div","radar-expected-split");
  grid.append(tile("Kaynak grubu yanıtı",(cov.scoreboardGroups-cov.failedGroups)+" / "+cov.scoreboardGroups),tile("Tespit edilen maç",String(cov.detected)),tile("Yeterli gözlem",String(cov.observationReady)),tile("Sorgulanmayan maç",String(cov.unrequested)));health.append(grid);
  health.append(element("p","subtle",currentReport?"Bugün ve önceki gün için "+cov.configuredCompetitions+" yarışma tarandı; gruplar maç sayısı değildir.":"Sayılar eski rapora aittir; güncel maç sayısı değildir."));
  if(currentReport&&cov.failedGroups)health.append(element("p","subtle","Bazı kaynak grupları başarısız veya geçersiz; maç kapsamı eksik olabilir."));
 }else health.append(element("p","subtle","Kaynak kapsamı raporlanmadı; sıfır maç sonucu çıkarılamaz."));
 parts.push(health);
 if(!currentReport)parts.push(element("p","radar-empty","Yeni veri bekleniyor. "+(Number.isFinite(age)&&age>=0?Math.floor(age/60000)+" dakika önce yayımlandı. ":"")+"Eski maçlar yalnızca gözlem arşivi olarak gösterilir; gol senaryoları kapalıdır."));
 if(!rows.length)parts.push(element("p","radar-empty","Güncel ve yeterli maç geneli verisi yok; senaryo hesaplanmadı."));
 for(const r of rows){
  const o=r.observation,m=o.metrics,match=x=>x.league===r.league&&x.eventId===r.eventId&&x.receivedAt===r.receivedAt;
  const current=signals.find(match),s=current,old=false;
  const fresh=currentReport&&now-Date.parse(r.receivedAt)<=120000;
  const card=element("article","live-goal-match");
  const header=element("div","live-match-head");
  header.append(element("span",fresh?"radar-receipt fresh-receipt":"radar-receipt stale-receipt",fresh?"● Yeni gözlem":"● Son bilinen maç"),element("span","live-receipt-label","Alım: "+ts(r.receivedAt)));
  const score=element("div","live-match-score");
  const middle=element("div","radar-score-center");
  middle.append(element("span","live-minute",(fresh?"":"Son: ")+o.clock),element("b","live-score",o.score.join(" – ")));
  function radarTeam(name){const side=element("div","radar-team");side.append(element("span","radar-team-mark",name.trim().split(/\s+/).slice(0,2).map(x=>x[0]).join("").toLocaleUpperCase("tr")),el("strong",name));return side;}
  score.append(radarTeam(r.home),middle,radarTeam(r.away));
  const stats=element("div","live-stat-grid");
  for(const [label,value] of [["Şut",m.shots.join(" – ")],["İsabetli şut",m.shotsOnTarget.join(" – ")],["Korner",m.corners.join(" – ")],["Topa sahip olma",m.possession.join(" – ")+" %"],["Sarı kart",m.yellowCards.join(" – ")]])stats.append(tile(label,value));
  card.append(header,score);
  if(!fresh)card.append(element("p","radar-info","Arşiv görüntüsü — maç bitmiş olabilir. Güncel dakika, skor ve gol olasılığı doğrulanmadı."));
  else if(s&&m.shotsOnTarget[0]===m.shotsOnTarget[1])card.append(element("p","subtle","İki takımın isabetli şut sayısı eşit; bu deneysel model aynı gol öncülünü kullanır. Topa sahip olma, tek başına gol beklentisini değiştirmez."));
  const possession=element("section","radar-possession"),posTotal=m.possession[0]+m.possession[1];
  if(posTotal>0&&Math.abs(posTotal-100)<=2&&m.possession.every(x=>x<=100)){
   const labels=element("div","radar-possession-labels"),track=element("div","radar-possession-track"),fill=element("div","radar-possession-fill");
   labels.append(el("strong","%"+fmt(m.possession[0])),el("strong","%"+fmt(m.possession[1])));fill.style.width=(100*m.possession[0]/posTotal)+"%";track.append(fill);possession.append(el("strong","Topa sahip olma"),labels,track);card.append(possession);
  }
  const split=element("div","radar-expected-split");
  split.append(tile("Kalan gol · ev sahibi",s?fmt(s.remaining[0]):"—"),tile("Kalan gol · deplasman",s?fmt(s.remaining[1]):"—"));
  card.append(split);
  const goal=element("section","live-goal-box");
  goal.append(el("h3","Gol beklentisi · maç geneli"),element("p",old?"radar-info radar-old-scenario":"radar-info",old?"ESKİ SENARYO — "+o.clock+" · "+ts(r.receivedAt)+" verisinden yeniden hesaplandı. Şu anki maç için geçerli değildir.":s?(s.observedStatus==="STATUS_HALFTIME"?"Devre arası senaryosu · ikinci yarının 45 normal dakikası.":"Maç başından itibaren biriken veriler ve kalan süre dikkate alınır."):"Güncel ve yeterli maç geneli verisi yok; senaryo hesaplanmadı."));
  if(old)goal.classList.add("radar-historical");
  goal.append(element("p","radar-model-label","Deneysel Poisson senaryosu"),element("p","subtle","Kalibre edilmiş tahmin değildir."));
  const results=element("div","live-goal-results");
  for(const [label,value] of [["Kalan gol beklentisi",s?fmt(s.remaining.reduce((a,b)=>a+b,0)):"—"],["En az bir gol daha · koşullu senaryo",s?"%"+Math.round(s.atLeastOne*100):"—"],["1.5 üst · koşullu senaryo",s?"%"+Math.round(s.over15*100):"—"],["2.5 üst · koşullu senaryo",s?"%"+Math.round(s.over25*100):"—"]])results.append(resultRow(label,value));
  goal.append(results);card.append(goal);
  const observations=element("details","radar-observations");observations.append(el("summary","Maç istatistikleri · maç geneli"),stats);card.append(observations);parts.push(card);
 }
 parts.push(element("p","subtle","Canlı tahmin motoru: onay bekliyor."));
 const validation=element("section","live-validation-box");
 validation.append(el("h3","Canlı doğrulama ilerlemesi"));
 const grid=element("div","live-validation-grid");
 grid.append(element("p","live-validation-cell",p?p.recorded+" senaryo · "+p.counts.evaluated+" doğrulanmış sonuç":"Canlı doğrulama raporu yok."));
 grid.append(element("p","live-validation-cell",w?w.archivedEvents+" arşiv maç · "+w.archivedPoints+" gözlem":"Gözlem raporu yok."));
 grid.append(element("p","live-validation-cell",c?"Planlanan: "+c.scheduledIntervalMinutes+" dk · Ölçülen medyan aralık: "+fmt(c.within180Minutes.median)+" dk":"Yenileme sıklığı ölçümü yok."));
 validation.append(grid,element("p","subtle","Önceki sabit oranlı senaryo modeli; bu yeni modelin doğrulama sayısı değildir."));
 const cumulative=cumulativeReport(cache?.[4],now);
 const outcomes=element("section","live-validation-box");
 outcomes.append(el("h3","Yeni canlı model · başarı / başarısızlık"));
 if(!cumulative)outcomes.append(element("p","subtle","Yeni modelin doğrulama kaydı henüz yayımlanmadı."));
 else{
  const counts=element("div","radar-outcome-counts");
  for(const [label,value] of [["Kayıt",cumulative.recorded],["Sonuçlanan",cumulative.counts.evaluated],["Bekleyen",cumulative.counts.pending],["İnceleme",cumulative.counts.conflict+cumulative.counts.invalid]])counts.append(tile(label,String(value)));
  outcomes.append(counts);
  for(const [k,label] of [["atLeastOne","En az bir gol daha"],["over15","1.5 Üst/Alt"],["over25","2.5 Üst/Alt"]]){
   const m=cumulative.markets[k],line=element("div","live-goal-row");
   line.append(el("span",label+" · "+m.correct+" doğru / "+m.incorrect+" yanlış"),el("strong",m.tested?("%"+fmt(100*m.correct/m.tested)):"—"));
   outcomes.append(line);
  }
  outcomes.append(element("p","subtle","Son rapor: "+ts(cumulative.updatedAt)));
 }
 outcomes.append(element("p","subtle","Maç başına ilk uygun gözlem sabitlenir. %50 sınıflandırma eşiği; önceden gerçekleşmiş gol limitleri başarıya dahil edilmez. İki kaynakla doğrulanmayan skorlar bekler."));
 const detail=element("details","live-goal-technical");
 detail.append(el("summary","Teknik detaylar ve veri durumu"));
 if(p)detail.append(element("p","subtle","Son sonuç raporu: "+ts(p.updatedAt)));
 if(w){detail.append(element("p","subtle",f?"Son veri pencereleri (5/10/15 dk): "+["5","10","15"].map(k=>w.windowCounts[k]).join(" / "):"Güncel dakika penceresi doğrulanamadı."),element("p","subtle","Son gözlem raporu: "+ts(w.updatedAt)));}
 detail.append(element("p","subtle","Kalibrasyonsuz Poisson senaryosu: maç başından itibaren isabetli şutlar, skor, dakika ve kalan normal süre. Sabit varsayımlar: takım başına 90 dakikada 1,3 gol öncülü (30 dakika ağırlık), isabetli şut başına 0,30 gol. Diğer istatistikler bağlamdır; katsayıları öğrenilmedi. İlk yarı ek dakikaları gözlem süresine dahil edilir; kalan ek süre, skor taktikleri ve kırmızı kart etkisi modellenmedi."));
 validation.append(detail);
 parts.push(outcomes,validation,element("p","subtle","Kaynağın anlık zaman damgası doğrulanmadı. Senaryolar gerçek gol olasılığı veya bahis önerisi değildir."));
 const wasOpen=root.querySelector(".live-goal-technical")?.open; if(wasOpen)detail.open=true;
 root.replaceChildren(...parts);
}
async function load(force=false){
 panel.hidden=!visible();
 if(panel.hidden||running)return;
 render();
 if(Date.now()-last<(force?5000:15000))return;
 last=Date.now();running=true;
 try{
 const reports=await Promise.all(["live_performance_research","live_observation_windows","live_cadence_report","live_analysis_quality","live_cumulative_performance"].map(async k=>{
 const controller=new AbortController(),timer=setTimeout(()=>controller.abort(),8000);
 try{const res=await fetch(BASE+k+".json?ts="+Date.now(),{cache:"no-store",signal:controller.signal});return res.ok?await res.json():null;}catch(_){return null;}finally{clearTimeout(timer);}
 }));
 // Do not replace a newer snapshot with a failed or older response.
 cache=reports.map((next,i)=>{const prior=cache?.[i],n=Date.parse(next?.updatedAt),p=Date.parse(prior?.updatedAt);return Number.isFinite(n)&&n<=Date.now()&&(!Number.isFinite(p)||n>=p)?next:prior||null;});render();
 }finally{running=false;}
}
document.addEventListener("click",e=>{if(e.target.closest?.("[data-tab],[data-sport],#refresh"))void load(!!e.target.closest("#refresh"));});
document.addEventListener("visibilitychange",()=>void load());
setInterval(()=>void load(),15000);
void load();
})();