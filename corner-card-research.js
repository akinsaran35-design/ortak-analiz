(function(){
"use strict";
// Immutable aggregate from successful CI; use only when network unavailable.
const archived={"version":1,"mode":"corner_card_research_summary","updatedAt":"2026-12-01T14:16:42.4702411Z","productionEnabled":false,"independentResultVerification":false,"cohorts":{"historical":{"season":"2025/26","markets":{"corners_over95":{"tested":3222,"leagues":9,"models":{"league_poisson":{"correct":1726,"incorrect":1496,"accuracy":0.5356921166977033,"brier":0.24783797797162443,"logLoss":0.6888127353309891},"team_poisson":{"correct":1780,"incorrect":1442,"accuracy":0.5524518932340161,"brier":0.24707714915686008,"logLoss":0.6872938583972419},"team_negative_binomial":{"correct":1782,"incorrect":1440,"accuracy":0.553072625698324,"brier":0.24696925321690116,"logLoss":0.6870685681175155}}},"corners_home_over45":{"tested":3222,"leagues":9,"models":{"league_poisson":{"correct":1842,"incorrect":1380,"accuracy":0.5716945996275605,"brier":0.24637831057973925,"logLoss":0.6861716113791693},"team_poisson":{"correct":1938,"incorrect":1284,"accuracy":0.6014897579143389,"brier":0.2356715407864105,"logLoss":0.6635460686097743},"team_negative_binomial":{"correct":1948,"incorrect":1274,"accuracy":0.6045934202358784,"brier":0.23504997124455115,"logLoss":0.6625813086590153}}},"corners_away_over45":{"tested":3222,"leagues":9,"models":{"league_poisson":{"correct":1801,"incorrect":1421,"accuracy":0.5589695841092489,"brier":0.24470515912960425,"logLoss":0.682488893551148},"team_poisson":{"correct":1923,"incorrect":1299,"accuracy":0.5968342644320298,"brier":0.2352341116973594,"logLoss":0.6629247645356463},"team_negative_binomial":{"correct":1920,"incorrect":1302,"accuracy":0.595903165735568,"brier":0.23590980999211286,"logLoss":0.6643256612052266}}},"yellow_total_over45":{"tested":3222,"leagues":9,"models":{"league_poisson":{"correct":2050,"incorrect":1172,"accuracy":0.6362507759155804,"brier":0.22385807840442148,"logLoss":0.6394515971982289},"team_poisson":{"correct":2078,"incorrect":1144,"accuracy":0.6449410304158908,"brier":0.22169825169626417,"logLoss":0.6342575487839048},"team_negative_binomial":{"correct":2081,"incorrect":1141,"accuracy":0.6458721291123526,"brier":0.22145542262483595,"logLoss":0.6337467200316886}}},"home_yellow_under25":{"tested":3222,"leagues":9,"models":{"league_poisson":{"correct":2337,"incorrect":885,"accuracy":0.7253258845437617,"brier":0.19337909862260766,"logLoss":0.5738221364234842},"team_poisson":{"correct":2337,"incorrect":885,"accuracy":0.7253258845437617,"brier":0.19089328504386652,"logLoss":0.5671652225596867},"team_negative_binomial":{"correct":2337,"incorrect":885,"accuracy":0.7253258845437617,"brier":0.19089191719331441,"logLoss":0.5671651135175227}}},"away_yellow_under25":{"tested":3222,"leagues":9,"models":{"league_poisson":{"correct":2081,"incorrect":1141,"accuracy":0.6458721291123526,"brier":0.22701036075256947,"logLoss":0.6462059483288873},"team_poisson":{"correct":2072,"incorrect":1150,"accuracy":0.6430788330229671,"brier":0.22482568990293222,"logLoss":0.6413529070497547},"team_negative_binomial":{"correct":2069,"incorrect":1153,"accuracy":0.6421477343265053,"brier":0.22484282182840434,"logLoss":0.6413860017886451}}}}},"current":{"season":"2026/27","markets":{"corners_over95":{"tested":1162,"leagues":9,"models":{"league_poisson":{"correct":621,"incorrect":541,"accuracy":0.5344234079173839,"brier":0.24940605241106897,"logLoss":0.6919690359657763},"team_poisson":{"correct":658,"incorrect":504,"accuracy":0.5662650602409639,"brier":0.24629270837515782,"logLoss":0.6857989637008876},"team_negative_binomial":{"correct":660,"incorrect":502,"accuracy":0.5679862306368331,"brier":0.24646461723125407,"logLoss":0.6861257500031445}}},"corners_home_over45":{"tested":1162,"leagues":9,"models":{"league_poisson":{"correct":660,"incorrect":502,"accuracy":0.5679862306368331,"brier":0.24638818165374554,"logLoss":0.6861397048020106},"team_poisson":{"correct":691,"incorrect":471,"accuracy":0.5946643717728055,"brier":0.23355291442504522,"logLoss":0.6589720075188927},"team_negative_binomial":{"correct":694,"incorrect":468,"accuracy":0.5972461273666093,"brier":0.232822612862186,"logLoss":0.6579808383651029}}},"corners_away_over45":{"tested":1162,"leagues":9,"models":{"league_poisson":{"correct":644,"incorrect":518,"accuracy":0.5542168674698795,"brier":0.24766055442038976,"logLoss":0.6885154916177807},"team_poisson":{"correct":695,"incorrect":467,"accuracy":0.5981067125645438,"brier":0.23587306463459667,"logLoss":0.6641266866965527},"team_negative_binomial":{"correct":671,"incorrect":491,"accuracy":0.5774526678141136,"brier":0.2368750239135737,"logLoss":0.6661803142752605}}},"yellow_total_over45":{"tested":1162,"leagues":9,"models":{"league_poisson":{"correct":750,"incorrect":412,"accuracy":0.6454388984509466,"brier":0.22205201216580564,"logLoss":0.6353478099948507},"team_poisson":{"correct":746,"incorrect":416,"accuracy":0.6419965576592083,"brier":0.21917484550180838,"logLoss":0.6284499538864292},"team_negative_binomial":{"correct":755,"incorrect":407,"accuracy":0.6497418244406197,"brier":0.21857175039488527,"logLoss":0.6272402134068441}}},"home_yellow_under25":{"tested":1162,"leagues":9,"models":{"league_poisson":{"correct":853,"incorrect":309,"accuracy":0.73407917383821,"brier":0.19505326691125544,"logLoss":0.5779836238083952},"team_poisson":{"correct":849,"incorrect":313,"accuracy":0.7306368330464716,"brier":0.19330209915041388,"logLoss":0.5734738544629431},"team_negative_binomial":{"correct":849,"incorrect":313,"accuracy":0.7306368330464716,"brier":0.1933065593919597,"logLoss":0.5734891708948011}}},"away_yellow_under25":{"tested":1162,"leagues":9,"models":{"league_poisson":{"correct":768,"incorrect":394,"accuracy":0.6609294320137694,"brier":0.22008515998902567,"logLoss":0.6314985548432712},"team_poisson":{"correct":771,"incorrect":391,"accuracy":0.6635111876075731,"brier":0.21631767096071056,"logLoss":0.6228539728350503},"team_negative_binomial":{"correct":771,"incorrect":391,"accuracy":0.6635111876075731,"brier":0.21631667046645617,"logLoss":0.6228513674992264}}}}}},"snapshotSource":"GitHub Actions 46665484597"};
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
 const parts=[controls];
 const cohort=report.cohorts[selected],past=report.cohorts.historical;
 const percent=v=>"%"+(v*100).toLocaleString("tr-TR",{maximumFractionDigits:1});
 const common=markets.map(([k])=>cohort.markets[k]);
 const equal=common.every(a=>a.tested===common[0].tested&&a.leagues===common[0].leagues);
 const meta=el("div","","cc-overview");
 meta.append(el("strong",equal?number(common[0].tested)+" test kaydı · "+common[0].leagues+" lig":"Kategori bazlı test kapsamı"),el("small","Geçmiş veri testi · Üretim kapalı","subtle"));
 parts.push(meta);
 const technical=el("details","","cc-technical");
 technical.append(el("summary","3 modelin ayrıntıları"));
 for(const [group,title] of [[markets.slice(0,3),"Korner"],[markets.slice(3),"Sarı kart"]]){
  const section=el("section","","cc-group");
  section.append(el("h3",title));
  for(const [k,label] of group){
   const a=cohort.markets[k],prev=past.markets[k],card=el("article","","cc-compact");
   const name=label.split(" · ")[0],limit=label.split(" · ")[1];
   const heading=el("div","","cc-heading");
   heading.append(el("h4",name),el("small",limit));
   card.append(heading);
   if(a.tested&&prev.tested){
    const [id,model]=models.reduce((best,next)=>prev.models[next[0]].brier<prev.models[best[0]].brier?next:best);
    const s=a.models[id],result=el("div","","cc-result");
    result.append(el("strong",percent(s.accuracy),"cc-rate"),el("small",model,"cc-model"));
    card.append(result);
    const bar=el("div","","cc-bar"),fill=el("div","","cc-fill");
    fill.style.width=(s.accuracy*100)+"%";bar.append(fill);bar.setAttribute("aria-hidden","true");
    card.append(bar);
    const counts=el("div","","cc-counts");
    counts.append(el("span",number(s.correct)+" doğru","cc-correct"),el("span",number(s.incorrect)+" yanlış","cc-incorrect"));
    card.append(counts);
   }else card.append(el("p","Yeterli veri yok.","subtle"));
   if(!equal)card.append(el("small",number(a.tested)+" test kaydı · "+a.leagues+" lig","subtle"));
   section.append(card);
   const detail=el("div","","cc-detail");
   detail.append(el("h4",label),el("p",number(a.tested)+" test kaydı · "+a.leagues+" lig","subtle"));
   if(a.tested)for(const [id,model] of models){
    const s=a.models[id],row=el("div","","corner-model-row");
    row.append(el("strong",model),el("span",percent(s.accuracy)+" · "+number(s.correct)+" doğru / "+number(s.incorrect)+" yanlış"),el("small","Brier "+s.brier.toFixed(4)+" · Log loss "+s.logLoss.toFixed(4),"subtle"));detail.append(row);
   }
   technical.append(detail);
  }
  parts.push(section);
 }
 parts.push(el("p","Özet: 2025/26 Brier hatası en düşük model. %50 karar eşiği. Tek kaynaklı geçmiş test; bağımsız doğrulama yok.","cc-note"),technical,el("p",(report.snapshotSource?"Arşiv raporu (son doğrulanmış test): ":"Rapor: ")+new Date(report.updatedAt).toLocaleString("tr-TR",{timeZone:"Europe/Istanbul"})+" TSİ","cc-note"));
 root.replaceChildren(...parts);
}
async function load(){
 const id=++serial;
 try{let a;try{const r=await fetch("./corner_card_public_summary.json?ts="+Date.now(),{cache:"no-store"});if(!r.ok)throw Error("unavailable");a=await r.json();}catch(_){a=archived;}if(id!==serial)return;if(!validate(a,Date.now()))throw Error("invalid");report=a;render();}
 catch(_){if(id===serial){report=null;root.replaceChildren(el("p","Doğrulanabilir araştırma raporu bulunamadı. Üretim modeli kapalı.","subtle"));}}
}
document.getElementById("refresh")?.addEventListener("click",load);load();
})();