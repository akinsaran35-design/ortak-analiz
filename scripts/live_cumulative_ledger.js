"use strict";
// Independent prospective research ledger for exactly the model displayed by V7.44.
const fs=require("node:fs");
const {goalActivity}=require("../live-validation-status.js");
const MARKETS=["atLeastOne","over15","over25"];
const identity=r=>JSON.stringify([r.date,r.league,r.home,r.away]);
function day(t){const p=new Intl.DateTimeFormat("en-CA",{timeZone:"Europe/Istanbul",year:"numeric",month:"2-digit",day:"2-digit"}).formatToParts(new Date(t));const v=k=>p.find(x=>x.type===k).value;return v("year")+"-"+v("month")+"-"+v("day");}
const prob=v=>typeof v==="number"&&Number.isFinite(v)&&v>=0&&v<=1;
const score=v=>Array.isArray(v)&&v.length===2&&v.every(x=>Number.isSafeInteger(x)&&x>=0);
function capture(report,prior,now){
 if(!prior||Array.isArray(prior)||typeof prior!=="object")throw Error("invalid prior ledger");
 const out={...prior};
 for(const s of goalActivity(report,now)){
  const key=s.league+":"+s.eventId;
  if(Object.hasOwn(out,key))continue;
  const date=day(s.kickoff),recordedAt=new Date(now).toISOString();
  // No after-midnight / post-match backfill. Provider receipt is not provider freshness.
  if(date!==day(now)||!MARKETS.every(k=>prob(s[k])))continue;
  const total=s.score[0]+s.score[1];
  out[key]={model:"cumulative-sot-v1",date,league:s.league,eventId:s.eventId,home:s.home,away:s.away,kickoff:s.kickoff,receivedAt:s.receivedAt,recordedAt,minute:s.minute,observedClock:s.observedClock,observedStatus:s.observedStatus,elapsed:s.elapsed,firstHalfAdded:s.firstHalfAdded,score:s.score,shotsOnTarget:s.on,probabilities:Object.fromEntries(MARKETS.map(k=>[k,s[k]])),eligibleMarkets:MARKETS.filter(k=>k==="atLeastOne"||total<(k==="over15"?2:3)),sourceTimestampVerified:false};
 }
 return out;
}
function evaluate(records,verified,blocked,now){
 const results=new Map(),blockedKeys=new Set(blocked.map(r=>JSON.stringify(r)));
 for(const r of verified){
  if(!r||typeof r.date!=="string"||r.date>=day(now)||!score(r.result)||!Array.isArray(r.sources))continue;
  const hosts=new Set();
  for(const u of r.sources){try{const p=new URL(u);if(p.protocol==="https:")hosts.add(p.hostname);}catch(_){}}
  if(hosts.size<2)continue;
  const k=identity(r),row=results.get(k)||new Map();
  row.set(JSON.stringify(r.result),r);results.set(k,row);
 }
 const counts={evaluated:0,pending:0,conflict:0,invalid:0};
 const markets=Object.fromEntries(MARKETS.map(k=>[k,{tested:0,correct:0,incorrect:0,excludedAlreadyReached:0,brierSum:0}]));
 const rows=[];
 for(const [key,r] of Object.entries(records)){
  const base={key,league:r.league,eventId:r.eventId,home:r.home,away:r.away,minute:r.minute,observedClock:r.observedClock,observedStatus:r.observedStatus,elapsed:r.elapsed,firstHalfAdded:r.firstHalfAdded,recordedAt:r.recordedAt,score:r.score,probabilities:r.probabilities};
  const kickoff=Date.parse(r.kickoff),received=Date.parse(r.receivedAt),recorded=Date.parse(r.recordedAt);
  const total=score(r.score)?r.score[0]+r.score[1]:null;
  const expected=MARKETS.filter(k=>k==="atLeastOne"||total<(k==="over15"?2:3));
  if(r.model!=="cumulative-sot-v1"||key!==r.league+":"+r.eventId||!score(r.score)||!Number.isInteger(r.minute)||r.minute<10||r.minute>=90||!MARKETS.every(k=>prob(r.probabilities?.[k]))||JSON.stringify(r.eligibleMarkets)!==JSON.stringify(expected)||![kickoff,received,recorded].every(Number.isFinite)||kickoff>received||received>recorded||recorded-received>120000||recorded>now||day(kickoff)!==r.date||day(recorded)!==r.date){counts.invalid++;rows.push({...base,status:"invalid"});continue;}
  const id=identity(r),found=results.get(id);
  if(blockedKeys.has(id)||found?.size>1){counts.conflict++;rows.push({...base,status:"conflict"});continue;}
  if(!found?.size){counts.pending++;rows.push({...base,status:"pending"});continue;}
  const evidence=[...found.values()][0],final=evidence.result;
  if(final.some((v,i)=>v<r.score[i])){counts.conflict++;rows.push({...base,status:"conflict"});continue;}
  const sum=final[0]+final[1],outcomes={atLeastOne:sum>total,over15:sum>=2,over25:sum>=3};
  const evaluation={};
  for(const k of MARKETS){
   const m=markets[k],p=r.probabilities[k];
   if(!expected.includes(k)){m.excludedAlreadyReached++;evaluation[k]={status:"already_reached"};continue;}
   const correct=(p>=.5)===outcomes[k];
   m.tested++;m[correct?"correct":"incorrect"]++;m.brierSum+=(p-Number(outcomes[k]))**2;
   evaluation[k]={status:correct?"correct":"incorrect",outcome:outcomes[k],probability:p};
  }
  counts.evaluated++;rows.push({...base,status:"evaluated",finalScore:final,sources:evidence.sources,evaluation});
 }
 for(const m of Object.values(markets)){m.accuracy=m.tested?m.correct/m.tested:null;m.brier=m.tested?m.brierSum/m.tested:null;delete m.brierSum;}
 return {version:"1.0",mode:"cumulative_live_research_only",model:"cumulative-sot-v1",modelCalibrated:false,predictionsEnabled:false,sourceTimestampVerified:false,threshold:.5,policy:"first_eligible_observation_per_event",updatedAt:new Date(now).toISOString(),recorded:Object.keys(records).length,counts,markets,rows};
}
function load(p,fallback){return fs.existsSync(p)?JSON.parse(fs.readFileSync(p,"utf8")):fallback;}
function write(p,v){fs.writeFileSync(p+".tmp",JSON.stringify(v,null,2)+"\n");fs.renameSync(p+".tmp",p);}
if(require.main===module){
 const [qualityPath,ledgerPath,verifiedPath,evidencePath,outPath]=process.argv.slice(2);
 if(!outPath)throw Error("missing arguments");
 const now=Date.now(),prior=load(ledgerPath,{}),ledger=capture(load(qualityPath,{}),prior,now),official=load(verifiedPath,{records:[]}),extra=load(evidencePath,{verified:[],blocked:[]});
 const report=evaluate(ledger,[...official.records,...extra.verified],extra.blocked,now);
 write(ledgerPath,ledger);write(outPath,report);
 console.log("CUMULATIVE_LIVE_RESEARCH "+JSON.stringify({...report,rows:undefined}));
}
module.exports={capture,evaluate};
