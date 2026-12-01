(function(){
"use strict";
const markets=[["corners_over95","Toplam korner · 9,5 Üst/Alt"],["corners_home_over45","Ev sahibi korner · 4,5 Üst/Alt"],["corners_away_over45","Deplasman korner · 4,5 Üst/Alt"],["yellow_total_over45","Toplam sarı kart · 4,5 Üst/Alt"],["home_yellow_under25","Ev sahibi sarı kart · 2,5 Üst/Alt"],["away_yellow_under25","Deplasman sarı kart · 2,5 Üst/Alt"]];
const models=[["league_poisson","Lig Poisson"],["team_poisson","Takım Poisson"],["team_negative_binomial","Negatif binom"]];
const int=v=>Number.isSafeInteger(v)&&v>=0,unit=v=>typeof v==="number"&&Number.isFinite(v)&&v>=0&&v<=1;
function validate(r,now){
 if(!r||r.version!==1||r.mode!=="corner_card_research_summary"||r.productionEnabled!==false||r.independentResultVerification!==false||!Number.isFinite(Date.parse(r.updatedAt))||Date.parse(r.updatedAt)>now)return false;
 return [["historical","2025/26"],["current","2026/27"]].every(([k,season])=>{
  const c=r.cohorts?.[k];if(c?.season!==season)return false;
  return markets.every(([m])=>{const a=c.markets?.[m];if(!a||!int(a.tested)||!int(a.leagues)||a.leagues>9||a.leagues>a.tested||!a.models)return false;
   if(!a.tested)return a.leagues===0&&Object.keys(a.models).length===0;
   return a.leagues>0&&models.every(([key])=>{const s=a.models[key];return s&&int(s.correct)&&int(s.incorrect)&&s.correct+s.incorrect===a.tested&&unit(s.accuracy)&&Math.abs(s.accuracy-s.correct/a.tested)<1e-9&&unit(s.brier)&&typeof s.logLoss==="number"&&Number.isFinite(s.logLoss)&&s.logLoss>=0;});
  });
 });
}
if(typeof module!=="undefined"&&module.exports)module.exports={validate};
if(typeof document==="undefined")return;
const root=document.getElementById("corner-card-report");if(!root)return;
const el=(tag,text,cls)=>{const n=document.createElement(tag);if(cls)n.className=cls;n.textContent=text;return n;};
let report=null,serial=0,selected="current";
const number=v=>v.toLocaleString("tr-TR");
function render(){
 if(!report)return;
 const controls=el("div","","sport-switch");
 for(const [k,label] of [["current","2026/27 · Güncel"],["historical","2025/26 · Geçmiş"]]){
  const b=el("button",label);b.type="button";b.setAttribute("aria-pressed",String(selected===k));b.onclick=()=>{selected=k;render();};controls.append(b);
 }
 const parts=[controls,el("p","Geçmiş maç testi · tek kaynaklı istatistikler · üretim kapalı","subtle"),el("p","Rapor: "+new Date(report.updatedAt).toLocaleString("tr-TR",{timeZone:"Europe/Istanbul"})+" TSİ","subtle")];
 const cohort=report.cohorts[selected];
 for(const [k,label] of markets){
  const a=cohort.markets[k],card=el("article","","live-validation-box");
  card.append(el("h3",label),el("p",number(a.tested)+" test kaydı · "+a.leagues+" lig","subtle"));
  if(!a.tested)card.append(el("p","Yeterli veri yok.","subtle"));
  else for(const [id,name] of models){
   const s=a.models[id],row=el("div","","corner-model-row");
   row.append(el("strong",name),el("span","%"+(100*s.accuracy).toLocaleString("tr-TR",{maximumFractionDigits:1})+" · "+number(s.correct)+" doğru / "+number(s.incorrect)+" yanlış"),el("small","Brier "+s.brier.toFixed(4)+" · Log loss "+s.logLoss.toFixed(4),"subtle"));
   card.append(row);
  }
  parts.push(card);
 }
 parts.push(el("p","Sınıflandırma doğruluğu %50 eşiklidir. Aynı maç farklı kategorilerde sayılabilir. Brier düşük oldukça daha iyidir; bağımsız sonuç doğrulaması ve ileriye dönük kalibrasyon yapılmadı.","subtle"));
 root.replaceChildren(...parts);
}
async function load(){
 const id=++serial;
 try{const r=await fetch("./corner_card_public_summary.json?ts="+Date.now(),{cache:"no-store"});if(!r.ok)throw Error("unavailable");const a=await r.json();if(id!==serial)return;if(!validate(a,Date.now()))throw Error("invalid");report=a;render();}
 catch(_){if(id===serial){report=null;root.replaceChildren(el("p","Doğrulanabilir araştırma raporu bulunamadı. Üretim modeli kapalı.","subtle"));}}
}
document.getElementById("refresh")?.addEventListener("click",load);load();
})();