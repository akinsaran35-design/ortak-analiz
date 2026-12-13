(function(){
"use strict";
// Immutable aggregate from successful CI; use only when network unavailable.
const archived={"version":1,"mode":"experimental_xg_summary","updatedAt":"2026-12-01T17:03:27.797788+03:00","productionEnabled":false,"prospectiveValidated":false,"replayMatches":355,"prospectiveSettled":0,"models":{"goals_only":{"over15":{"accuracy":0.7943661971830986,"brier":0.16262171101722808},"over25":{"accuracy":0.5661971830985916,"brier":0.23823138368649177},"btts":{"accuracy":0.5492957746478874,"brier":0.24728468513796265},"top3":{"accuracy":0.27606}},"prior_xg":{"over15":{"accuracy":0.7943661971830986,"brier":0.16259554048961972},"over25":{"accuracy":0.5661971830985916,"brier":0.23891451058603483},"btts":{"accuracy":0.5577464788732395,"brier":0.24920181853183201},"top3":{"accuracy":0.27606}},"fixed_blend":{"over15":{"accuracy":0.7943661971830986,"brier":0.1619737931163573},"over25":{"accuracy":0.5746478873239437,"brier":0.23712750147931871},"btts":{"accuracy":0.571830985915493,"brier":0.24775152102873105},"top3":{"accuracy":0.27887}}},"snapshotSource":"GitHub Actions 46663011920"};
const models=[["goals_only","Poisson"],["prior_xg","xG Poisson"],["fixed_blend","Hibrit"]];
const markets=[["over15","1.5 Üst/Alt"],["over25","2.5 Üst/Alt"],["btts","KG Var/Yok"],["top3","İlk 3 skor"]];
const unit=v=>typeof v==="number"&&Number.isFinite(v)&&v>=0&&v<=1;
function validate(r,now){
 if(!r||r.version!==1||r.mode!=="experimental_xg_summary"||r.productionEnabled!==false||r.prospectiveValidated!==false||r.prospectiveSettled!==0||!Number.isSafeInteger(r.replayMatches)||r.replayMatches<0)return false;
 const t=Date.parse(r.updatedAt);
 if(!Number.isFinite(t)||t>now)return false;
 return models.every(([m])=>markets.every(([k])=>unit(r.models?.[m]?.[k]?.accuracy)&&(k==="top3"||unit(r.models[m][k].brier))));
}
if(typeof module!=="undefined"&&module.exports)module.exports={validate};
if(typeof document==="undefined")return;
const root=document.getElementById("experimental-xg-report");
if(!root)return;
const el=(tag,value)=>{const n=document.createElement(tag);n.textContent=value;return n;};
let serial=0;
async function load(){
 const id=++serial;
 root.replaceChildren(el("p","Deneysel araştırma raporu okunuyor…"));
 try{
  let r;
  try{const res=await fetch("./current_xg_public_summary.json?ts="+Date.now(),{cache:"no-store"});if(!res.ok)throw Error("unavailable");r=await res.json();}catch(_){r=archived;}
  const now=Date.now();
  if(id!==serial)return;
  if(!validate(r,now))throw Error("invalid");
  const age=now-Date.parse(r.updatedAt);
  const fmt=v=>"%"+(v*100).toLocaleString("tr-TR",{maximumFractionDigits:2});
  const parts=[el("p",r.replayMatches+" geçmiş maç · "+(r.snapshotSource?"Arşiv raporu (son doğrulanmış test)":age>86400000?"Eski rapor":"Son araştırma raporu")),
    el("p","Güncelleme: "+new Date(r.updatedAt).toLocaleString("tr-TR",{timeZone:"Europe/Istanbul"})+" TSİ"),
    el("p","Üretim modeli kapalı; ileriye dönük doğrulama aşağıda.")];
  for(const [k,label] of markets){
   parts.push(el("h3",label));
   for(const [m,name] of models){
    const x=r.models[m][k];
    parts.push(el("p",name+": "+fmt(x.accuracy)+(k==="top3"?"":" · Brier "+x.brier.toFixed(4))));
   }
  }
  try{
   const response=await fetch("./current_xg_prospective_summary.json?ts="+Date.now(),{cache:"no-store"});
   if(!response.ok)throw Error("unavailable");
   const s=await response.json();
   if(s.mode!=="isolated_xg_prospective_research"||s.productionEnabled!==false||!["recorded","settled","pending"].every(k=>Number.isSafeInteger(s[k])&&s[k]>=0)||s.recorded!==s.settled+s.pending||!models.every(([m])=>markets.slice(0,3).every(([k])=>s.settled?unit(s.models?.[m]?.[k]):s.models?.[m]?.[k]===null)))throw Error("invalid");
   parts.push(el("h3","Maç öncesi kaydedilen xG araştırması"),el("p","Kayıt: "+s.recorded+" · Doğrulanan: "+s.settled+" · Bekleyen: "+s.pending));
   if(s.settled)for(const [k,label] of markets.slice(0,3)){
     parts.push(el("h3",label+" · Brier"));
     for(const [m,name] of models)parts.push(el("p",name+": "+s.models[m][k].toFixed(4)));
   }
  }catch(_){parts.push(el("p","İleriye dönük xG raporu doğrulanamadı; örneklem sayısı bilinmiyor."));}
  try{
   const response=await fetch("./pitchapi_research_summary.json?ts="+Date.now(),{cache:"no-store"});
   if(!response.ok)throw Error("unavailable");
   const s=await response.json();
   const t=Date.parse(s.updatedAt);
   if(s.mode!=="historical_research_only"||s.productionApproved!==false||s.prospectiveValidated!==false||!Number.isSafeInteger(s.tested)||s.tested<100||!Number.isFinite(t)||t>Date.now()||!models.every(([m])=>markets.slice(0,3).every(([k])=>unit(s.models?.[m]?.[k]?.accuracy)&&unit(s.models?.[m]?.[k]?.brier))))throw Error("invalid");
   parts.push(el("h3","PitchAPI · Güncel sezon xG araştırması"),el("p",s.tested+" geçmiş maç · "+new Date(t).toLocaleString("tr-TR",{timeZone:"Europe/Istanbul"})),el("p","Araştırma verisi; ana kupon motorunda aktif değil."));
   for(const [k,label] of markets.slice(0,3)){
     parts.push(el("h3",label));
     for(const [m,name] of models){const x=s.models[m][k];parts.push(el("p",name+": "+fmt(x.accuracy)+" · Brier "+x.brier.toFixed(4)));}
   }
  }catch(_){parts.push(el("p","PitchAPI araştırma özeti henüz doğrulanamadı."));}
  if(id!==serial)return;
  parts.push(el("p","Geçmiş sınıflandırma doğruluğu; tek maçın kazanma olasılığı veya bahis önerisi değildir. Brier için düşük değer daha iyidir."));
  root.replaceChildren(...parts);
 }catch(_){if(id===serial)root.replaceChildren(el("p","Doğrulanabilir deneysel rapor bulunamadı. Mevcut tahminler değişmedi."));}
}
document.getElementById("refresh")?.addEventListener("click",load);
load();
})();