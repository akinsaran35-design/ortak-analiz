(function(){
"use strict";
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
  const res=await fetch("./current_xg_public_summary.json?ts="+Date.now(),{cache:"no-store"});
  if(!res.ok)throw Error("unavailable");
  const r=await res.json(),now=Date.now();
  if(id!==serial)return;
  if(!validate(r,now))throw Error("invalid");
  const age=now-Date.parse(r.updatedAt);
  const fmt=v=>"%"+(v*100).toLocaleString("tr-TR",{maximumFractionDigits:2});
  const parts=[el("p",r.replayMatches+" geçmiş maç · "+(age>86400000?"Eski rapor":"Son araştırma raporu")),
    el("p","Güncelleme: "+new Date(r.updatedAt).toLocaleString("tr-TR",{timeZone:"Europe/Istanbul"})+" TSİ"),
    el("p","İleriye dönük doğrulama: 0 maç. Üretim modeli kapalı.")];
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