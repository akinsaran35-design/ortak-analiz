/* Direct browser scoreboard observation, no keys, no proxy, no forecast. */
(function(){
"use strict";
const BASE="https://site.api.espn.com/apis/site/v2/sports/soccer/";
const CODES=["eng.1","eng.2","ger.1","esp.1","ita.1","fra.1","ned.1","por.1","tur.1","eng.3","ger.2","esp.2","ita.2","fra.2","den.1","nor.1","jpn.1","aus.1","ind.1","rsa.1","uefa.europa","eng.4","sco.1","swe.1","gre.1","arg.1","uefa.champions","afc.champions","ned.2","sco.2"];
const INTERVAL=120000, MAX_AGE=120000;
const dateTR=t=>new Intl.DateTimeFormat("sv-SE",{timeZone:"Europe/Istanbul",year:"numeric",month:"2-digit",day:"2-digit"}).format(new Date(t));
function parse(doc,day,now){
 if(!Array.isArray(doc?.events))throw Error("schema");
 const rows=new Map(),duplicates=new Set();
 for(const e of doc.events){
  const c=e?.competitions?.length===1?e.competitions[0]:null,k=c?.status?.type;
  if(k?.state!=="in"||!c||!Array.isArray(c.competitors)||c.competitors.length!==2)continue;
  const id=String(e.id??""),start=Date.parse(c.date??e.date);
  if(!/^[0-9]+$/.test(id)||!Number.isFinite(start)||start>now||dateTR(start)!==day)continue;
  const h=c.competitors.find(t=>t?.homeAway==="home"),a=c.competitors.find(t=>t?.homeAway==="away");
  if(!h||!a)continue;
  const names=[h.team?.displayName,a.team?.displayName],scores=[h.score,a.score].map(v=>String(v??""));
  if(names.some(v=>typeof v!=="string"||!v.trim())||names[0]===names[1]||scores.some(v=>!/^\d+$/.test(v)||!Number.isSafeInteger(Number(v))))continue;
  const clock=c.status?.displayClock;
  if(typeof clock!=="string"||!clock.trim())continue;
  if(rows.has(id))duplicates.add(id);
  rows.set(id,{id,home:names[0],away:names[1],score:scores.map(Number),clock,kickoff:start});
 }
 return [...rows.values()].filter(r=>!duplicates.has(r.id));
}
async function request(url,fetcher){
 const controller=new AbortController(),timer=setTimeout(()=>controller.abort(),8000);
 try{
  const response=await fetcher(url,{cache:"no-store",credentials:"omit",signal:controller.signal});
  if(!response.ok)throw Error("HTTP "+response.status);
  return await response.json();
 }finally{clearTimeout(timer);}
}
async function collect(fetcher=fetch,now=()=>Date.now(),codes=CODES){
 const started=now(),day=dateTR(started),previous=dateTR(started-86400000),results=[];
 // Query the prior Istanbul day only during the midnight carry-over window.
 const hour=Number(new Intl.DateTimeFormat("en-GB",{timeZone:"Europe/Istanbul",hour:"2-digit",hourCycle:"h23"}).format(new Date(started)));
 const days=hour<4?[day,previous]:[day];
 const groups=codes.flatMap(code=>days.map(queryDay=>({code,queryDay})));
 for(let i=0;i<groups.length;i+=6){
  const batch=groups.slice(i,i+6);
  results.push(...await Promise.all(batch.map(async ({code,queryDay})=>{
   try{
    const doc=await request(BASE+code+"/scoreboard?dates="+queryDay.replace(/-/g,""),fetcher);
    const receivedAt=now();
    return {code,queryDay,ok:true,receivedAt,rows:parse(doc,queryDay,receivedAt)};
   }catch(e){return {code,queryDay,ok:false,rows:[],failure:e?.name==="AbortError"?"Zaman aşımı":e?.name==="TypeError"?"Ağ veya CORS":/^HTTP [1-5][0-9]{2}$/.test(e?.message??"")?e.message:"Yanıt biçimi veya diğer hata"};}
  })));
 }
 return {day,results,updatedAt:now(),sourceTimestampVerified:false,predictionsEnabled:false};
}
const METRICS={wonCorners:"Korner",totalShots:"Şut",shotsOnTarget:"İsabetli şut",yellowCards:"Sarı kart",redCards:"Kırmızı kart",possessionPct:"Topa sahip olma"};
function parseStats(doc,row){
 const c=doc?.header?.competitions?.length===1?doc.header.competitions[0]:null;
 if(!c||String(c.id)!==row.id||Date.parse(c.date)!==row.kickoff||c.status?.type?.state!=="in"||!Array.isArray(c.competitors)||c.competitors.length!==2)throw Error("summary identity");
 const h=c.competitors.find(t=>t.homeAway==="home"),a=c.competitors.find(t=>t.homeAway==="away");
 if(h?.team?.displayName!==row.home||a?.team?.displayName!==row.away)throw Error("team identity");
 const ids=[h.team.id,a.team.id].map(x=>String(x??""));
 if(ids.some(x=>!/^\d+$/.test(x))||ids[0]===ids[1])throw Error("team id");
 const score=[h.score,a.score].map(x=>String(x??""));
 if(score.some(x=>!/^\d+$/.test(x)||!Number.isSafeInteger(Number(x)))||typeof c.status.displayClock!=="string"||!c.status.displayClock.trim())throw Error("summary score");
 const teams=doc?.boxscore?.teams;
 if(!Array.isArray(teams)||teams.length!==2)throw Error("boxscore");
 const values=[{},{}],seen=new Set();
 for(const t of teams){
  const i=ids.indexOf(String(t?.team?.id??""));
  if(i<0||seen.has(i))throw Error("boxscore team");seen.add(i);
  for(const x of t.statistics??[]){
   if(!Object.hasOwn(METRICS,x.name))continue;
   const raw=String(x.displayValue??"").trim().replace(/%$/,"");
   if(!/^\d+(?:\.\d+)?$/.test(raw))continue;
   const n=Number(raw),pos=x.name==="possessionPct";
   if(!Number.isFinite(n)||(pos?n>100:!Number.isSafeInteger(n)))continue;
   if(Object.hasOwn(values[i],x.name)&&values[i][x.name]!==n)throw Error("metric conflict");
   values[i][x.name]=n;
  }
 }
 const metrics={};
 for(const k of Object.keys(METRICS))if(values.every(v=>Object.hasOwn(v,k)))metrics[k]=values.map(v=>v[k]);
 if(metrics.possessionPct&&Math.abs(metrics.possessionPct[0]+metrics.possessionPct[1]-100)>2)delete metrics.possessionPct;
 if(metrics.totalShots&&metrics.shotsOnTarget&&metrics.shotsOnTarget.some((v,i)=>v>metrics.totalShots[i]))delete metrics.shotsOnTarget;
 return {score:score.map(Number),clock:c.status.displayClock,metrics};
}
async function collectStats(report,fetcher=fetch,now=()=>Date.now()){
 const rows=visible(report,now()).slice(0,8),details={};
 for(let i=0;i<rows.length;i+=4)await Promise.all(rows.slice(i,i+4).map(async row=>{
  try{
   const doc=await request(BASE+row.league+"/summary?event="+row.id,fetcher),parsed=parseStats(doc,row);
   details[row.league+":"+row.id]={...parsed,receivedAt:now()};
  }catch(_){/* Keep the valid scoreboard observation; never substitute zeros. */}
 }));
 return details;
}
function retryDelay(report,manual=false){
 if(report&&report.results.length&&report.results.every(g=>!g.ok))return manual?60000:900000;
 return manual?30000:INTERVAL;
}
function visible(report,now){
 if(!report||report.day!==dateTR(now)||report.predictionsEnabled!==false)return [];
 const rows=report.results.flatMap(g=>g.ok&&now>=g.receivedAt&&now-g.receivedAt<=MAX_AGE?g.rows.map(r=>({...r,league:g.code,receivedAt:g.receivedAt})):[]);
 const counts=new Map();for(const r of rows){const k=r.league+":"+r.id;counts.set(k,(counts.get(k)||0)+1);}
 return rows.filter(r=>counts.get(r.league+":"+r.id)===1);
}
if(typeof module!=="undefined"&&module.exports)module.exports={parse,collect,visible,CODES,retryDelay,parseStats,collectStats};
if(typeof document==="undefined")return;
const host=document.getElementById("direct-radar"),view=document.getElementById("view-live");
if(!host||!view)return;
let report=null,details={},busy=false,lastAttempt=0;
const el=(tag,txt,cls)=>{const n=document.createElement(tag);n.textContent=txt;if(cls)n.className=cls;return n;};
const allowed=()=>!document.hidden&&!view.hidden&&view.querySelector('[data-sport="football"]')?.getAttribute("aria-pressed")==="true";
const time=t=>new Intl.DateTimeFormat("tr-TR",{timeZone:"Europe/Istanbul",hour:"2-digit",minute:"2-digit",second:"2-digit"}).format(t);
function render(){
 host.hidden=!allowed();
 if(host.hidden)return;
 const now=Date.now(),rows=visible(report,now);
 const title=el("h3","Doğrudan skor kaynağı · ESPN");
 const note=el("p","Tarayıcıdan skor ve en fazla 8 maçın istatistikleri sorgulanır. Sağlayıcı zaman damgası doğrulanmadı; tahmin ve xG üretilmez.","subtle");
 const refresh=el("button",busy?"Sorgulanıyor…":"Skorları yenile");refresh.type="button";refresh.disabled=busy||now-lastAttempt<retryDelay(report,true);refresh.onclick=()=>run(true);
 const state=el("p",busy?"Kaynak kontrol ediliyor…":report?report.results.filter(g=>g.ok).length+"/"+report.results.length+" kaynak grubu yanıt verdi · Alım "+time(report.updatedAt)+" TSİ":"Sorgu bekleniyor.","subtle");
 host.replaceChildren(title,note,refresh,state);
 if(report){const failures={};for(const g of report.results)if(!g.ok){const k=g.failure??"Bilinmeyen";failures[k]=(failures[k]??0)+1;}if(Object.keys(failures).length)host.append(el("p","Bağlantı tanısı: "+Object.entries(failures).map(([k,n])=>k+" ("+n+")").join(" · "),"subtle"));}
 if(report&&!rows.length)host.append(el("p",report.results.some(g=>g.ok)?"Taze maç gözlemi yok; diğer kaynak aşağıda.":"Doğrudan erişim başarısız; otomatik sorgu 15 dakika ertelendi. Yayımlanmış radar aşağıda.","subtle"));
 for(const r of rows){
  const item=el("article","","panel");
  item.append(el("h3",r.home+" – "+r.away),el("p",r.score.join(" – ")+" · "+r.clock),el("p",r.league+" · Alım "+time(r.receivedAt)+" TSİ","subtle"));
  const d=details[r.league+":"+r.id];
  if(d&&now>=d.receivedAt&&now-d.receivedAt<=MAX_AGE){
   item.append(el("p","İstatistik alımı: "+time(d.receivedAt)+" TSİ · "+d.score.join(" – ")+" · "+d.clock,"subtle"));
   for(const [k,label] of Object.entries(METRICS))item.append(el("p",label+": "+(d.metrics[k]?d.metrics[k].join(" – ")+(k==="possessionPct"?" %":""):"Veri yok")));
  }else item.append(el("p","Yeni doğrulanmış detay istatistiği yok.","subtle"));
  host.append(item);
 }
}
async function run(manual=false){
 if(!allowed()||busy||Date.now()-lastAttempt<retryDelay(report,manual))return;
 lastAttempt=Date.now();busy=true;render();
 try{report=await collect();details={};render();details=await collectStats(report);}finally{busy=false;render();}
}
document.addEventListener("click",e=>{
 if(e.target.closest?.("[data-tab],[data-sport]")){render();void run();}
});
document.addEventListener("visibilitychange",()=>{render();void run();});
setInterval(()=>{if(allowed()){render();void run();}},15000);
render();
})();
