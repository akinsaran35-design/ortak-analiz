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
function validateProspective(r,now){
 const counts=x=>x&&["recorded","settled","pending"].every(k=>Number.isSafeInteger(x[k])&&x[k]>=0)&&x.recorded===x.settled+x.pending;
 if(!r||r.version!==1||r.mode!=="experimental_xg_prospective_aggregate"||r.productionEnabled!==false||r.automaticApproval!==false||r.upstreamRightsVerified!==false||!Number.isFinite(Date.parse(r.updatedAt))||Date.parse(r.updatedAt)>now||!counts(r.overall)||!counts(r.matched)||r.matched.recorded>r.overall.recorded)return false;
 return ["archived_daily",...models.map(([m])=>m)].every(m=>markets.slice(0,3).every(([k])=>r.matched.settled===0?r.brier?.[m]?.[k]===null:unit(r.brier?.[m]?.[k])));
}
if(typeof module!=="undefined"&&module.exports)module.exports={validate,validateProspective};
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
    el("p","Üretim modeli kapalı. Geçmiş test ve ileriye dönük doğrulama ayrı değerlendirilir.")];
  try{
   const res=await fetch("./current_xg_prospective_public.json?ts="+Date.now(),{cache:"no-store"});
   if(!res.ok)throw Error("missing ledger");
   const p=await res.json();
   if(!validateProspective(p,Date.now()))throw Error("invalid ledger");
   parts.push(el("h3","İleriye dönük xG sonuç takibi"),el("p","Kayıt: "+p.overall.recorded+" · Sonuçlanan: "+p.overall.settled+" · Bekleyen: "+p.overall.pending),
    el("p","Ana modelle eşleşen: "+p.matched.recorded+" · Sonucu doğrulanan: "+p.matched.settled),
    el("p","Son araştırma kaydı: "+new Date(p.updatedAt).toLocaleString("tr-TR",{timeZone:"Europe/Istanbul"})+" TSİ. "+(Date.now()-Date.parse(p.updatedAt)>86400000?"Rapor eski olabilir.":"")),
    el("p",p.matched.settled?"Aynı maç grubunda Brier hata karşılaştırması; düşük değer daha iyi.":"Henüz eşleşmiş sonuç yok; başarı oranı hesaplanamaz."));
   if(p.matched.settled)for(const [k,label] of markets.slice(0,3)){parts.push(el("h3",label+" · İleriye dönük"));for(const [m,name] of [["archived_daily","Ana model"],...models])parts.push(el("p",name+": "+p.brier[m][k].toFixed(4)));}
  }catch(_){parts.push(el("p","İleriye dönük xG kayıt raporu doğrulanamadı; sayı gösterilmiyor."));}
  if(id!==serial)return;
  for(const [k,label] of markets){
   parts.push(el("h3",label));
   for(const [m,name] of models){
    const x=r.models[m][k];
    parts.push(el("p",name+": "+fmt(x.accuracy)+(k==="top3"?"":" · Brier "+x.brier.toFixed(4))));
   }
  }
  parts.push(el("p","Geçmiş sınıflandırma doğruluğu; tek maçın kazanma olasılığı veya bahis önerisi değildir. Brier için düşük değer daha iyidir."));
  root.replaceChildren(...parts);
 }catch(_){if(id===serial)root.replaceChildren(el("p","Doğrulanabilir deneysel rapor bulunamadı. Mevcut tahminler değişmedi."));}
}
document.getElementById("refresh")?.addEventListener("click",load);
load();
})();