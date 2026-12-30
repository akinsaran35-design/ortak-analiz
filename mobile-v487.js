(function(){
"use strict";
const FILES=["independent_fixtures","expanded_current_preview","exact_score_preview_performance","daily_virtual_coupon_archive","daily_virtual_coupon_performance","current_exact_score_preview","prediction_archive","extra_historical_metric_coverage","extra_fixture_context","football_coverage_pilot","odds_continuity","extra_markets","extra_market_archive","main_ml_matched_pairs","main_ml_prospective_ledger","main_ml_frozen_manifest","observed_totals_report","extra_ml_prospective_ledger","extra_ml_frozen_manifest","shadow_performance","nov27_match_review","fixture_evidence_summary","market_movement","team_logos","daily","matching","odds","performance","archive_calendar_outcome_status","archive_calendar_result_replay","calendar_manual_score_evidence","prospective_validation","data_quality","unified_decision","snapshot_integrity","prospective_leagues","scoreboard_snapshot","fixture_coverage_audit","kickoff_confirmation","model_research","football_statistics_pilot"];
const MARKETS=["1.5 Üst","2.5 Üst","KG Var"];
const LEAGUES={"İngiltere Premier Lig":"soccer_epl","İngiltere Championship":"soccer_efl_champ","Almanya Bundesliga":"soccer_germany_bundesliga","İspanya La Liga":"soccer_spain_la_liga","İtalya Serie A":"soccer_italy_serie_a","Fransa Ligue 1":"soccer_france_ligue_one","Hollanda Eredivisie":"soccer_netherlands_eredivisie","Portekiz Primeira Liga":"soccer_portugal_primeira_liga","Türkiye Süper Lig":"soccer_turkey_super_league"};
const arr=x=>Array.isArray(x)?x:[],num=x=>Number.isInteger(x)&&x>=0?String(x):"—";
const pct=x=>typeof x==="number"&&Number.isFinite(x)&&x>=0&&x<=100?"%"+x.toLocaleString("tr-TR",{maximumFractionDigits:1}):"—";
const key=x=>JSON.stringify([x.date,x.league,x.match]);
const dateTR=t=>new Intl.DateTimeFormat("sv-SE",{timeZone:"Europe/Istanbul",year:"numeric",month:"2-digit",day:"2-digit"}).format(new Date(t));
const hourTR=t=>new Intl.DateTimeFormat("en-GB",{timeZone:"Europe/Istanbul",hour:"2-digit",minute:"2-digit",hourCycle:"h23"}).format(new Date(t));
const fresh=(t,now)=>Number.isFinite(Date.parse(t))&&now>=Date.parse(t)&&now-Date.parse(t)<=1800000;
function bound(data,k,now){const m=data.snapshot_integrity;return m?.status==="PASS"&&Array.isArray(m.errors)&&m.errors.length===0&&fresh(m.updatedAt,now)&&fresh(data[k]?.updatedAt,now)&&m.reportTimestamps?.[k+".json"]===data[k].updatedAt;}
function enrichedScorePreview(row,data,now){
 const d=data.current_exact_score_preview;if(d?.mode!=="research_only"||d.productionApproved!==false||d.model!=="elo_shots_poisson_frozen"||!Number.isFinite(Date.parse(d.updatedAt))||Date.parse(d.updatedAt)>now)return null;
 const ids=new Set([row.fixtureEventId,row.archivedPrediction?.fixtureEvidence?.eventId,...arr(data.daily?.upcoming).filter(f=>key(f)===key(row)&&f.fixtureSource==="ESPN"&&Date.parse(f.fixtureKickoff)===Date.parse(scheduleFor(row))).map(f=>f.fixtureEventId)].filter(v=>/^\d+$/.test(String(v||""))).map(String));
 if(ids.size!==1)return null;
 const matches=arr(d.forecasts).filter(x=>key(x)===key(row)&&ids.has(String(x.eventId))&&(!scheduleFor(row)||Date.parse(x.kickoff)===Date.parse(scheduleFor(row)))&&Number.isFinite(Date.parse(x.generatedAt))&&Date.parse(x.generatedAt)<=now&&Date.parse(x.generatedAt)<Date.parse(x.kickoff)&&dateTR(x.kickoff)===row.date&&x.historyCutoffExclusive<=dateTR(x.generatedAt));
 if(matches.length!==1)return null;const x=matches[0];
 if(!Array.isArray(x.expectedGoals)||x.expectedGoals.length!==2||!x.expectedGoals.every(v=>Number.isFinite(v)&&v>=0&&v<=10)||!Array.isArray(x.topScores)||x.topScores.length!==3||!x.topScores.every(y=>Array.isArray(y.score)&&y.score.length===2&&y.score.every(n=>Number.isSafeInteger(n)&&n>=0)&&Number.isFinite(y.probability)&&y.probability>=0&&y.probability<=1)||new Set(x.topScores.map(y=>y.score.join("-"))).size!==3||x.topScores.reduce((a,b)=>a+b.probability,0)>1)return null;
 return x;
}
function topScores(x,y){if(![x,y].every(v=>typeof v==="number"&&Number.isFinite(v)&&v>=0&&v<=10))return [];const p=l=>{const a=[Math.exp(-l)];for(let i=1;i<=25;i++)a.push(a[i-1]*l/i);return a;};const a=p(x),b=p(y),out=[];for(let i=0;i<a.length;i++)for(let j=0;j<b.length;j++)out.push({score:i+"–"+j,p:a[i]*b[j]*100});return out.sort((u,v)=>v.p-u.p).slice(0,3);}
function leagueReport(data,now){
 const r=data.prospective_leagues,v=data.prospective_validation;
 if(!bound(data,"prospective_leagues",now)||!bound(data,"prospective_validation",now)||r.version!=="4.88"||r.mode!=="research_only"||r.realBettingEnabled!==false||r.decision!=="PAS"||r.updatedAt!==v.updatedAt||r.recorded!==v.recorded||!r.leagues||typeof r.leagues!=="object")return null;
 return r.leagues;
}
function fixtureCheck(row,data,now){
 const a=data.fixture_coverage_audit;
 if(!bound(data,"fixture_coverage_audit",now)||!bound(data,"daily",now)||a.version!=="4.92"||a.dailyUpdatedAt!==data.daily.updatedAt||a.archivesModified!==false||a.mode!=="research_only"||a.decision!=="PAS"||!arr(a.dates).includes(row.date))return null;
 const matches=arr(a.rows).filter(x=>arr(x.published).some(p=>key(p)===key(row)));
 if(matches.length!==1)return null;
 const x=matches[0];return {status:x.status,sourceDate:arr(x.espn).length===1?x.espn[0].date:null};
}
function scheduleBound(data,k,now){
 const m=data.snapshot_integrity,t=data[k]?.updatedAt;
 const age=s=>Number.isFinite(Date.parse(s))&&Date.parse(s)<=now&&now-Date.parse(s)<=86400000;
 return m?.status==="PASS"&&Array.isArray(m.errors)&&m.errors.length===0&&age(m.updatedAt)&&age(t)&&m.reportTimestamps?.[k+".json"]===t;
}
function lastKnownSchedule(row,data,now){
 if(!["daily","matching","odds"].every(k=>scheduleBound(data,k,now)))return null;
 if(data.odds.source!=="The Odds API"||data.odds.region!=="uk"||!Array.isArray(data.odds.errors)||data.odds.errors.length)return null;
 const matches=arr(data.matching.matched).filter(x=>x.match===row.match&&Number.isFinite(Date.parse(x.kickoff))&&dateTR(x.kickoff)===row.date);
 if(matches.length!==1)return null;
 const m=matches[0],events=arr(data.odds.events).filter(x=>x.id===m.eventId);
 if(events.length!==1||events[0].league!==LEAGUES[row.league]||events[0].kickoff!==m.kickoff||Date.parse(m.kickoff)<=now)return null;
 return {kickoff:m.kickoff,observedAt:data.odds.updatedAt};
}
function historicalStatsFor(row,data,now){
 const r=data.football_statistics_pilot;
 if(!scheduleBound(data,"daily",now)||!scheduleBound(data,"football_statistics_pilot",now)||r?.version!=="5.09"||r.source!=="football-data.co.uk"||r.mode!=="descriptive_research"||r.predictionsEnabled!==false||r.realBettingEnabled!==false||r.dailyUpdatedAt!==data.daily.updatedAt)return null;
 const matches=arr(r.groups).filter(g=>g.leagueName===row.league&&g.error===null).flatMap(g=>arr(g.rows).filter(x=>key(x)===key(row)));
 return matches.length===1?matches[0]:null;
}
function renderHistoricalStats(out,row){
 const r=historicalStatsFor(row,data,Date.now());
 out.append(node("h3","Son 10 lig maçı · tarihsel istatistik"));
 if(!r){out.append(node("p","Güncel istatistik kaynağı yok.","subtle"));return;}
 const fmt=x=>typeof x==="number"&&Number.isFinite(x)&&x>=0?x.toLocaleString("tr-TR",{maximumFractionDigits:2}):"—";
 for(const [label,k] of [["Korner","corners"],["Sarı kart","yellowCards"],["Kırmızı kart","redCards"],["Şut","shots"],["İsabetli şut","shotsOnTarget"],["İlk yarı gol","halfTimeGoals"]]){
   out.append(node("h3",label));
   for(const [side,title] of [["home","Ev sahibi"],["away","Deplasman"]]){
     const x=r[side]?.metrics?.[k];
     out.append(node("p",title+" · "+num(x?.sample)+" maç"),metrics([["Takım ort.",fmt(x?.forAverage)],["Rakip ort.",fmt(x?.againstAverage)]]));
   }
 }
 out.append(node("p","Kaynak: football-data.co.uk. Geçmiş gözlemler, tahmin değildir; eksik değerler sıfır sayılmaz.","subtle"));
}
function researchFor(row,data,now){
 const report=data.model_research;
 if(!scheduleBound(data,"daily",now)||!scheduleBound(data,"model_research",now)||report?.version!=="4.21"||report.mode!=="research_only"||report.rhoFitted!==false||report.modelCalibrated!==false||report.realBettingEnabled!==false||report.sourceUpdatedAt!==data.daily.updatedAt)return null;
 const matches=arr(report.rows).filter(x=>key(x)===key(row));
 return matches.length===1?matches[0]:null;
}
function scoreboardTeamKey(name){
 return typeof name==="string"?name.normalize("NFKD").replace(/[\u0300-\u036f]/g,"").toLowerCase().replace(/[^a-z0-9]+/g," ").trim().split(" ").filter(t=>!["fc","afc","acf","ac","calcio","cf","sc","fk","sk","jk"].includes(t)).join(" "):"";
}
function prematchState(row,data,now){
 const board=data.scoreboard_snapshot,teams=String(row.match||"").split(" – ").map(scoreboardTeamKey);
 if(teams.length===2&&teams[0]&&teams[1]&&teams[0]!==teams[1]&&board?.version==="4.90"&&board.mode==="scoreboard_snapshot"&&board.realTime===false&&board.date===row.date&&scheduleBound(data,"scoreboard_snapshot",now)){
   const matches=arr(board.groups).filter(g=>g.leagueName===row.league&&!g.error).flatMap(g=>arr(g.rows)).filter(x=>scoreboardTeamKey(x.home)===teams[0]&&scoreboardTeamKey(x.away)===teams[1]&&Number.isFinite(Date.parse(x.kickoff))&&dateTR(x.kickoff)===row.date);
   if(matches.length===1){
     const x=matches[0];
     if(x.state==="in"||x.state==="post"||Date.parse(x.kickoff)<=now)return {label:x.state==="post"?"Son görüntü: maç sona ermiş / durmuş":x.state==="in"?"Son görüntü: maç başlamış":"Planlanan başlama saati geçti",score:Array.isArray(x.score)&&x.score.length===2&&x.score.every(n=>Number.isInteger(n)&&n>=0)?x.score.join(" – "):null,clock:typeof x.clock==="string"?x.clock:null,observedAt:board.updatedAt};
   }
 }
 const times=[row.event?.kickoff,row.lastKnown?.kickoff,row.singleSourceSchedule?.kickoff,row.fixtureKickoff].filter(t=>typeof t==="string"&&Number.isFinite(Date.parse(t))&&dateTR(t)===row.date);
 if(times.some(t=>Date.parse(t)<=now)||row.date<dateTR(now))return {label:"Maç öncesi süre geçti",score:null,clock:null,observedAt:null};
 return null;
}
function scheduleFor(r){return r.event?.kickoff||r.lastKnown?.kickoff||r.singleSourceSchedule?.kickoff||r.archivedPrediction?.fixtureEvidence?.kickoff||r.fixtureKickoff||null;}
function timeLabel(r){const t=scheduleFor(r);return t?hourTR(t)+" TSİ"+(r.fixtureStale?" · Son bilinen fikstür (güncel değil)":r.event?"":r.lastKnown?" · Son bilinen":" · ESPN (tek kaynak)"):"Saat belirsiz";}
function singleSourceSchedule(row,data,now){
 if(row.league!=="Türkiye Süper Lig"||!scheduleBound(data,"daily",now)||row.fixtureSource!=="ESPN"||typeof row.fixtureKickoff!=="string"||!/(Z|[+-]\d{2}:\d{2})$/.test(row.fixtureKickoff)||!Number.isFinite(Date.parse(row.fixtureKickoff))||Date.parse(row.fixtureKickoff)<=now||dateTR(row.fixtureKickoff)!==row.date)return null;
 return {kickoff:row.fixtureKickoff,source:"ESPN"};
}
function eventFor(row,data,now){if(!["daily","matching","odds"].every(k=>bound(data,k,now)))return null;const m=arr(data.matching.matched).filter(x=>x.match===row.match&&Number.isFinite(Date.parse(x.kickoff))&&dateTR(x.kickoff)===row.date);if(m.length!==1)return null;const e=arr(data.odds.events).filter(x=>x.id===m[0].eventId&&x.kickoff===m[0].kickoff&&x.league===LEAGUES[row.league]);return e.length===1?e[0]:null;}
function rowsFor(data,now){const candidates=new Map(arr(data.daily?.candidates).map(c=>[key(c),c])),unique=new Map();for(const r of arr(data.daily?.upcoming)){if(r&&typeof r.match==="string"&&typeof r.league==="string"&&/^\d{4}-\d{2}-\d{2}$/.test(r.date)&&!unique.has(key(r)))unique.set(key(r),{...r,candidate:candidates.get(key(r))||null,event:eventFor(r,data,now),lastKnown:lastKnownSchedule(r,data,now),singleSourceSchedule:singleSourceSchedule(r,data,now),fixtureCheck:fixtureCheck(r,data,now)});}return [...unique.values()].sort((a,b)=>a.date.localeCompare(b.date)||String(scheduleFor(a)||"z").localeCompare(String(scheduleFor(b)||"z"))||a.league.localeCompare(b.league,"tr"));}

// Only positively observed future kickoff times enter the ordinary match list.
// Keep original archive identities unchanged; never transplant predictions onto a corrected date.
function validIndependentReport(r,now,maxAge=7200000){
 return r?.version==="1"&&r.source==="ESPN"&&r.predictionsEnabled===false&&r.usedForSettlement===false&&Array.isArray(r.rows)&&Number.isFinite(Date.parse(r.updatedAt))&&Date.parse(r.updatedAt)<=now&&now-Date.parse(r.updatedAt)<maxAge;
}
function selectIndependentReport(primary,fallback,now){
 const reports=[primary,fallback].filter(r=>validIndependentReport(r,now,86400000));
 return reports.sort((a,b)=>Date.parse(b.updatedAt)-Date.parse(a.updatedAt))[0]||null;
}
async function readIndependentFallback(now){
 function read(doc){try{return JSON.parse(doc.getElementById("independent-fixtures-fallback")?.textContent||"null");}catch(_){return null;}}
 const embedded=read(document);
 try{
  const response=await fetch("./index.html?fixtureFallback="+now,{cache:"no-store",signal:AbortSignal.timeout(10000)});
  if(response.ok){const current=read(new DOMParser().parseFromString(await response.text(),"text/html"));return selectIndependentReport(current,embedded,Date.now());}
 }catch(_){}
 return selectIndependentReport(null,embedded,Date.now());
}
function verifiedFixtureRows(data,now){
 const originals=rowsFor(data,now),out=[],seen=new Set(),covered=new Set();
 const today=dateTR(now);
 const valid=(date,kickoff)=>typeof kickoff==="string"&&/(Z|[+-]\d{2}:\d{2})$/.test(kickoff)&&Number.isFinite(Date.parse(kickoff))&&Date.parse(kickoff)>now&&dateTR(kickoff)===date&&date>=today;
 const names={"en.1":"İngiltere Premier Lig","en.2":"İngiltere Championship","de.1":"Almanya Bundesliga","es.1":"İspanya La Liga","it.1":"İtalya Serie A","fr.1":"Fransa Ligue 1","nl.1":"Hollanda Eredivisie","pt.1":"Portekiz Primeira Liga","tr.1":"Türkiye Süper Lig"};
 const norm=m=>String(m||"").split(" – ").map(scoreboardTeamKey).join("|");
 function add(league,date,match,kickoff,observedAt,original){
   if(!valid(date,kickoff)||!league||!match||!norm(match).includes("|"))return;
   const k=JSON.stringify([date,league,norm(match)]);
   if(seen.has(k)){
     const prior=out.findIndex(x=>JSON.stringify([x.date,x.league,norm(x.match)])===k);
     if(prior<0||!out[prior].fixtureStale)return;
     out.splice(prior,1);
   }
   seen.add(k);
   const same=original&&original.date===date&&original.league===league;
   const r=same?original:{date,league,match,candidate:null};
   const event=r.event&&Date.parse(r.event.kickoff)===Date.parse(kickoff)?r.event:null;
   out.push({...r,event,lastKnown:null,singleSourceSchedule:{kickoff,source:"ESPN",observedAt},candidate:same?r.candidate:null,verifiedFixture:true});
 }
 const independent=data.independent_fixtures;
 if(validIndependentReport(independent,now,86400000)){
 const stale=!validIndependentReport(independent,now);
 for(const g of arr(independent.rows)){
 if(typeof g.home!=="string"||typeof g.away!=="string"||!g.home.trim()||!g.away.trim()||g.home===g.away||typeof g.league!=="string"||!g.league.trim()||!/^\d+$/.test(g.eventId)||g.state!=="pre"||g.status!=="STATUS_SCHEDULED"||!valid(g.date,g.kickoff))continue;
 // Preserve existing model rows only for an exact, current ESPN fixture identity.
 const match=g.home+" – "+g.away;
 const aliasNorm=m=>String(m||"").split(" – ").map(t=>{const k=scoreboardTeamKey(t);return g.league==="Hollanda Eredivisie"?({"nec":"nec nijmegen","fc twente 65":"twente","twente 65":"twente","fc twente":"twente","twente":"twente"}[k]||k):k;}).join("|");
 const matches=scheduleBound(data,"daily",now)?originals.filter(r=>r.league===g.league&&r.date===g.date&&r.fixtureSource==="ESPN"&&String(r.fixtureEventId)===String(g.eventId)&&Date.parse(r.fixtureKickoff)===Date.parse(g.kickoff)&&aliasNorm(r.match)===aliasNorm(match)):[];
 const original=matches.length===1&&arr(data.daily.upcoming).filter(r=>key(r)===key(matches[0])).length===1&&arr(data.daily.candidates).filter(r=>key(r)===key(matches[0])).length<=1?matches[0]:null;
 const before=out.length;
 add(g.league,g.date,match,g.kickoff,independent.updatedAt,original);
 if(stale&&out.length>before){out[out.length-1].fixtureStale=true;out[out.length-1].verifiedFixture=false;}
 }
 }
 const board=data.scoreboard_snapshot;
 if(scheduleBound(data,"scoreboard_snapshot",now)&&board?.version==="4.90"&&board.mode==="scoreboard_snapshot"&&board.realTime===false&&board.date===today){
   for(const g of arr(board.groups)){
     if(g.error!==null||g.invalid!==0||names[g.league]!==g.leagueName)continue;
     covered.add(JSON.stringify([g.leagueName,today]));
     const groups=new Map();
     for(const x of arr(g.rows)){const m=x.home+" – "+x.away,k=norm(m);if(!groups.has(k))groups.set(k,[]);groups.get(k).push(x);}
     for(const group of groups.values()){
       if(group.length!==1)continue;
       const x=group[0],match=x.home+" – "+x.away;
       if(x.state!=="pre"||x.status!=="STATUS_SCHEDULED"||!/^\d+$/.test(x.eventId))continue;
       const same=originals.filter(r=>r.league===g.leagueName&&r.date===today&&(r.fixtureEventId===x.eventId||norm(r.match)===norm(match)));
       add(g.leagueName,today,match,x.kickoff,board.updatedAt,same.length===1?same[0]:null);
     }
   }
 }
 const audit=data.fixture_coverage_audit;
 if(scheduleBound(data,"fixture_coverage_audit",now)&&scheduleBound(data,"daily",now)&&audit?.version==="4.92"&&audit.mode==="research_only"&&audit.archivesModified===false&&audit.dailyUpdatedAt===data.daily.updatedAt&&audit.source==="ESPN"){
   // Never use an older audit to substitute today's scoreboard.
   for(const date of arr(audit.dates))if(date>today)for(const league of Object.values(names))covered.add(JSON.stringify([league,date]));
   for(const x of arr(audit.rows)){
     if(!["same_date","date_difference","espn_only"].includes(x.status)||arr(x.espn).length!==1)continue;
     const e=x.espn[0],league=names[x.league];
     if(!league||e.date<=today||!arr(audit.dates).includes(e.date)||!/^\d+$/.test(e.eventId))continue;
     const p=arr(x.published),same=x.status==="same_date"&&p.length===1?originals.filter(r=>key(r)===key(p[0])):x.status==="espn_only"?originals.filter(r=>r.league===league&&r.date===e.date&&r.fixtureEventId===e.eventId&&r.fixtureSource==="ESPN"):[];
     add(league,e.date,e.match,e.kickoff,audit.updatedAt,same.length===1?same[0]:null);
   }
 }
 // Beyond the ESPN comparison window, use only a current matching odds event; no date-only rows.
 for(const r of originals){
   if(r.date<=today||covered.has(JSON.stringify([r.league,r.date]))||!r.event||!valid(r.date,r.event.kickoff))continue;
   const k=JSON.stringify([r.date,r.league,norm(r.match)]);
   if(seen.has(k))continue;
   seen.add(k);out.push({...r,verifiedFixture:true});
 }
 return out.sort((a,b)=>a.date.localeCompare(b.date)||Date.parse(scheduleFor(a))-Date.parse(scheduleFor(b))||a.league.localeCompare(b.league,"tr"));
}

function confirmedRows(data,now,allowLastKnown=false){
 const verify=allowLastKnown?scheduleBound:bound;
 const k=data.kickoff_confirmation;
 if(!["daily","odds","fixture_coverage_audit","kickoff_confirmation"].every(x=>verify(data,x,now))||k.version!=="4.94"||k.available!==true||k.mode!=="research_only"||k.archivesModified!==false||k.decision!=="PAS"||k.dailyUpdatedAt!==data.daily.updatedAt||k.oddsUpdatedAt!==data.odds.updatedAt||k.coverageUpdatedAt!==data.fixture_coverage_audit.updatedAt)return [];
 const names={"en.1":"İngiltere Premier Lig","en.2":"İngiltere Championship","de.1":"Almanya Bundesliga","es.1":"İspanya La Liga","it.1":"İtalya Serie A","fr.1":"Fransa Ligue 1","nl.1":"Hollanda Eredivisie","pt.1":"Portekiz Primeira Liga","tr.1":"Türkiye Süper Lig"};
 const current=["daily","odds","fixture_coverage_audit","kickoff_confirmation"].every(x=>bound(data,x,now));
 const eligible=arr(k.rows).filter(x=>x.status==="agreed");
 const count=new Map();for(const x of eligible)count.set(x.oddsEventId,(count.get(x.oddsEventId)||0)+1);
 const out=[];
 for(const x of eligible){
   const league=names[x.league];
   if(!league||!x.oddsEventId||count.get(x.oddsEventId)!==1||!Number.isFinite(Date.parse(x.kickoff))||Date.parse(x.kickoff)<=now||dateTR(x.kickoff)!==x.date)continue;
   const events=arr(data.odds.events).filter(e=>e.id===x.oddsEventId&&e.league===LEAGUES[league]&&Date.parse(e.kickoff)===Date.parse(x.kickoff));
   if(events.length!==1)continue;
   const original=arr(x.published);
   out.push({date:x.date,league,match:x.match,event:current?{kickoff:x.kickoff}:null,lastKnown:current?null:{kickoff:x.kickoff,observedAt:k.updatedAt},candidate:null,confirmed:true,originalDate:original.length===1?original[0].date:null});
 }
 return out.sort((a,b)=>Date.parse(scheduleFor(a))-Date.parse(scheduleFor(b))||a.league.localeCompare(b.league,"tr"));
}
function filterRows(rows,q,d,l,t){const normalize=s=>String(s||"").toLocaleLowerCase("tr").normalize("NFKD").replace(/[\u0300-\u036f]/g,"").replace(/ı/g,"i");const s=normalize(q).trim();return rows.filter(r=>(!s||normalize(r.match).includes(s))&&(!d||r.date===d)&&(!l||r.league===l)&&(!t||(scheduleFor(r)&&((hourTR(scheduleFor(r))<"17:00")===(t==="day")))));}
function groupMatchesByLeague(rows){
 const groups=new Map();for(const row of rows){if(!groups.has(row.league))groups.set(row.league,[]);groups.get(row.league).push(row);}
 return [...groups].sort(([a],[b])=>Number(b==="Türkiye Süper Lig")-Number(a==="Türkiye Süper Lig")||a.localeCompare(b,"tr"));
}
const LIVE_URL="https://raw.githubusercontent.com/akinsaran35-design/ortak-analiz/live-data/live_analysis_quality.json";
function liveRows(report,now,maxAge=120000){
 const age=t=>Number.isFinite(Date.parse(t))&&Date.parse(t)<=now&&now-Date.parse(t)<=maxAge;
 if(report?.version!=="5.15"||report.mode!=="live_analysis_quality_only"||report.predictionsEnabled!==false||report.sourceTimestampVerified!==false||report.decision!=="PAS"||!age(report.updatedAt)||!Array.isArray(report.rows)||report.rows.length>48)return [];
 const seen=new Map();
 for(const r of report.rows){const k=JSON.stringify([r?.league,r?.eventId]);seen.set(k,(seen.get(k)||0)+1);}
 const pair=x=>Array.isArray(x)&&x.length===2&&x.every(v=>Number.isFinite(v)&&v>=0);
 return report.rows.filter(r=>r&&seen.get(JSON.stringify([r.league,r.eventId]))===1&&r.quality==="observation_ready"&&typeof r.eventId==="string"&&/^[0-9]+$/.test(r.eventId)&&typeof r.home==="string"&&typeof r.away==="string"&&r.home!==r.away&&age(r.receivedAt)&&r.observation?.state==="in"&&pair(r.observation.score)&&typeof r.observation.clock==="string"&&["corners","shots","shotsOnTarget","yellowCards","redCards","possession"].every(k=>pair(r.observation.metrics?.[k])));
}
function acceptRadarReport(prior,next,now){
 const stamp=Date.parse(next?.updatedAt);
 if(next?.version!=="5.15"||next.mode!=="live_analysis_quality_only"||next.predictionsEnabled!==false||next.sourceTimestampVerified!==false||next.decision!=="PAS"||!Array.isArray(next.rows)||next.rows.length>48||!Number.isFinite(stamp)||stamp>now)return prior;
 const old=Date.parse(prior?.updatedAt);
 return Number.isFinite(old)&&old>=stamp?prior:next;
}
function lastLiveRows(report,now){return liveRows(report,now,20*60*1000).filter(r=>!liveRows(report,now).includes(r));}
const TURKISH_NAMES={besiktas:"Beşiktaş",galatasaray:"Galatasaray",fenerbahce:"Fenerbahçe",goztepe:"Göztepe",trabzonspor:"Trabzonspor",samsunspor:"Samsunspor",corum:"Çorum FK",amed:"Amed SFK",erzurumspor:"Erzurumspor",gaziantep:"Gaziantep FK",gaziantepfk:"Gaziantep FK",eyupspor:"Eyüpspor",kasimpasa:"Kasımpaşa",konyaspor:"Konyaspor",rizespor:"Çaykur Rizespor",basaksehir:"Başakşehir",alanyaspor:"Alanyaspor",kocaelispor:"Kocaelispor",genclerbirligi:"Gençlerbirliği"};
function turkishDisplayKey(name){return typeof name==="string"?name.toLocaleLowerCase("tr-TR").normalize("NFKD").replace(/[\u0300-\u036f]/g,"").replace(/ı/g,"i").replace(/[^a-z0-9]/g,""):"";}
function displayTeamName(league,name){return league==="Türkiye Süper Lig"?TURKISH_NAMES[turkishDisplayKey(name)]||name:name;}
function teamLogo(catalog,league,name){
 if(catalog?.version!==1||catalog.source!=="ESPN team directory"||typeof name!=="string")return null;
 const entries=catalog.leagues?.[league]||{};
 let entry=Object.hasOwn(entries,name)?entries[name]:null;
 if(!entry&&league==="Portekiz Primeira Liga"&&turkishDisplayKey(name)==="csmaritimo"&&Object.hasOwn(entries,"Maritimo"))entry=entries["Maritimo"];
 if(!entry){
   const key=turkishDisplayKey(name);
   const matches=key?Object.entries(entries).filter(([n])=>turkishDisplayKey(n)===key).map(([,v])=>v):[];
   if(matches.length&&matches.every(v=>v?.id===matches[0]?.id&&v?.url===matches[0]?.url))entry=matches[0];
 }
 if(!entry&&league==="Türkiye Süper Lig"){
   const normalized=turkishDisplayKey(name),shown=turkishDisplayKey(displayTeamName(league,name));
   const matches=Object.entries(entries).filter(([n])=>[normalized,shown].includes(turkishDisplayKey(n))||turkishDisplayKey(displayTeamName(league,n))===shown).map(([,v])=>v);
   if(matches.length&&matches.every(v=>v.id===matches[0].id&&v.url===matches[0].url))entry=matches[0];
 }
 if(typeof entry?.id!=="string"||!/^\d+$/.test(entry.id)||typeof entry.url!=="string")return null;
 return entry.url==="https://a.espncdn.com/i/teamlogos/soccer/500/"+entry.id+".png"||entry.url==="https://a.espncdn.com/i/teamlogos/soccer/500-dark/"+entry.id+".png"?entry.url:null;
}
function matchOverview(row,data,now){
 const model=researchFor(row,data,now),p=model?.scoreProbabilities,g=model?.expectedGoals;
 const valid=v=>typeof v==="number"&&Number.isFinite(v)&&v>=0&&v<=1;
 const outcomes=[p?.homeWin,p?.draw,p?.awayWin];
 const result=outcomes.every(valid)&&Math.abs(outcomes.reduce((a,b)=>a+b,0)-1)<1e-6?outcomes.map(v=>100*v):null;
 const goals=[g?.home,g?.away];
 return {result,goals:goals.every(v=>typeof v==="number"&&Number.isFinite(v)&&v>=0&&v<=10)?goals:null};
}
function movementFor(row,data,now){
 const event=eventFor(row,data,now),report=data.market_movement;
 if(!event||!bound(data,"market_movement",now)||report?.version!=="4.11"||report.mode!=="research_only"||report.decision!=="PAS"||!Array.isArray(report.errors)||report.errors.length)return [];
 return arr(report.markets).filter(x=>x.eventId===event.id&&x.kickoff===event.kickoff&&x.home===event.home&&x.away===event.away&&typeof x.market==="string"&&Number.isInteger(x.movementBookmakers)&&x.movementBookmakers>=3&&Number.isFinite(x.medianChangePP));
}
function statisticalExpectation(stats,k){
 const h=stats?.home?.metrics?.[k],a=stats?.away?.metrics?.[k];
 if(![h,a].every(x=>x&&Number.isInteger(x.sample)&&x.sample>=5&&x.sample<=10&&[x.forAverage,x.againstAverage].every(v=>typeof v==="number"&&Number.isFinite(v)&&v>=0)))return null;
 const home=(h.forAverage+a.againstAverage)/2,away=(a.forAverage+h.againstAverage)/2;
 return {home,away,total:home+away,homeSample:h.sample,awaySample:a.sample};
}
function formGoalAverages(side){
 const n=side?.sample,rows=side?.rows;
 if(!Number.isInteger(n)||n<1||n>5||!Array.isArray(rows)||rows.length!==n||!rows.every(x=>x&&Number.isInteger(x.gf)&&x.gf>=0&&Number.isInteger(x.ga)&&x.ga>=0))return null;
 const gf=rows.reduce((a,x)=>a+x.gf,0),ga=rows.reduce((a,x)=>a+x.ga,0);
 if(gf!==side.goalsFor||ga!==side.goalsAgainst)return null;
 return {scored:gf/n,conceded:ga/n,total:(gf+ga)/n,sample:n};
}
function accuracyCounts(x){
 if(!x||![x.tested,x.correct,x.incorrect].every(n=>Number.isSafeInteger(n)&&n>=0)||x.correct+x.incorrect!==x.tested)return null;
 return {...x,rate:x.tested?100*x.correct/x.tested:null};
}
function archivePerformance(data,now){
 const p=data.performance,o=p?.overall;
 if(!scheduleBound(data,"performance",now)||p.version!=="2.4"||!Array.isArray(p.errors)||p.errors.length||!o||![o.recorded,o.settled,o.pending].every(n=>Number.isSafeInteger(n)&&n>=0)||o.recorded!==o.settled+o.pending)return null;
 const markets={};
 for(const m of MARKETS){const x=o.markets?.[m];if(x?.tested!==o.settled||!Number.isFinite(x.actualRate)&&o.settled>0)return null;const a=x.classification;markets[m]={...x,accuracy:a?.threshold===.5&&a.model==="archived_daily"&&a.descriptiveOnly===true&&a.tested===x.tested?accuracyCounts(a):null};}
 const counts=p.pendingDateStatus,asOf=p.pendingDateStatusAsOf;
 const pendingDates=counts&&typeof asOf==="string"&&/^\d{4}-\d{2}-\d{2}$/.test(asOf)&&asOf===dateTR(Date.parse(p.updatedAt))&&["past","today","future","invalidDate"].every(k=>Number.isSafeInteger(counts[k])&&counts[k]>=0)&&counts.past+counts.today+counts.future+counts.invalidDate===o.pending?{...counts,asOf}:null;
 const periods={};
 for(const days of ["30","90","365"]){const q=p.periods?.[days];if(!q||!["recorded","settled","pending"].every(k=>Number.isSafeInteger(q[k])&&q[k]>=0&&q[k]<=o[k])||q.recorded!==q.settled+q.pending)continue;const rows={};for(const m of MARKETS){const x=q.markets?.[m],a=x?.classification;if(x?.tested===q.settled&&a?.threshold===.5&&a.model==="archived_daily"&&a.descriptiveOnly===true&&a.tested===q.settled){const z=accuracyCounts(a),all=markets[m].accuracy;if(z&&all&&z.correct<=all.correct&&z.incorrect<=all.incorrect)rows[m]=z;}}if(Object.keys(rows).length===MARKETS.length)periods[days]={settled:q.settled,rows};}
 return {...o,markets,updatedAt:p.updatedAt,pendingDates,periods};
}
function calendarOutcomeResearch(data,now){
 const r=data.archive_calendar_outcome_status;
 if(!scheduleBound(data,"archive_calendar_outcome_status",now)||r?.version!=="4.83"||r.mode!=="research_only"||r.includedInMainValidation!==false||r.decision!=="PAS")return null;
 const n=r.uniqueEligibleEvents;
 if(!Number.isSafeInteger(n)||n<0||!Number.isSafeInteger(r.quarantinedIdentities)||r.quarantinedIdentities<0||!Number.isSafeInteger(r.conflictObservations)||r.conflictObservations<0||!Number.isSafeInteger(r.counts?.eligible_research)||r.counts.eligible_research<n)return null;
 const markets={};
 for(const m of MARKETS){const x=r.metrics?.performance?.[m],a=x?.classification;if(a?.threshold!==.5||a.descriptiveOnly!==true||a.tested!==x.tested||a.tested>n)continue;const c=accuracyCounts(a);if(c)markets[m]=c;}
 return {eligible:n,quarantined:r.quarantinedIdentities,conflicts:r.conflictObservations,updatedAt:r.updatedAt,markets};
}
// Corrected-date scores are research evidence, not main model settlement.
function calendarPendingScores(data,now){
 const r=data.archive_calendar_result_replay,p=data.performance;
 if(!scheduleBound(data,"archive_calendar_result_replay",now)||!scheduleBound(data,"performance",now)||r?.version!=="4.72"||r.mode!=="research_only"||r.decision!=="PAS"||!Array.isArray(r.rows)||!Array.isArray(p?.pendingEvidence?.details))return null;
 const codes={"İngiltere Premier Lig":"en.1","İngiltere Championship":"en.2","Almanya Bundesliga":"de.1","İspanya La Liga":"es.1","İtalya Serie A":"it.1","Fransa Ligue 1":"fr.1","Hollanda Eredivisie":"nl.1","Portekiz Primeira Liga":"pt.1","Türkiye Süper Lig":"tr.1"};
 const manual=data.calendar_manual_score_evidence;
 const score=x=>Array.isArray(x)&&x.length===2&&x.every(n=>Number.isSafeInteger(n)&&n>=0);
 const domains=urls=>{try{return new Set(urls.map(u=>{const x=new URL(u);return x.protocol==="https:"?x.hostname:null;}).filter(Boolean)).size;}catch{return 0;}};
 const pending=p.pendingEvidence.details,result=[],ids=new Set();
 for(const x of pending){
  const matches=r.rows.filter(z=>z.archive==="performance"&&z.archivedDate===x.date&&z.home+" – "+z.away===x.match&&z.league===codes[x.league]);
  if(matches.length!==1)continue;
  const z=matches[0],k=Date.parse(z.kickoff),recorded=Date.parse(z.recordedAt),d=z.corroboratedDate;
  if(typeof z.eventId!=="string"||!z.eventId||ids.has(z.eventId)||!/^\d{4}-\d{2}-\d{2}$/.test(d)||d===x.date||Math.abs(Date.parse(d)-Date.parse(x.date))>172800000||!Number.isFinite(k)||!Number.isFinite(recorded)||recorded>=k||k>=now||dateTR(z.kickoff)!==d)continue;
  let verified=null,source=null;
  if(z.status==="research_score_verified"&&score(z.verifiedScore)&&Array.isArray(z.sources)&&domains(z.sources)>=2){verified=z.verifiedScore;source="Otomatik kaynak karşılaştırması";}
  else if(z.status==="incomplete"&&score(z.espn)&&manual?.version==="1"&&manual.mode==="research_only"&&manual.includedInMainValidation===false&&Array.isArray(manual.rows)){
   const m=manual.rows.filter(a=>a.eventId===z.eventId&&a.league===z.league&&a.date===d&&a.home===z.home&&a.away===z.away&&score(a.score)&&a.score.every((n,i)=>n===z.espn[i])&&Array.isArray(a.sources)&&domains(a.sources)>=2&&Number.isFinite(Date.parse(a.observedAt))&&Date.parse(a.observedAt)>=k&&Date.parse(a.observedAt)<=now);
   if(m.length===1){verified=m[0].score;source="ESPN + elle doğrulanan maç raporları";}
  }
  if(verified){ids.add(z.eventId);result.push({match:x.match,oldDate:x.date,date:d,score:verified,source});}
 }
 return {rows:result,pending:pending.length,unresolved:pending.length-result.length};
}
function classificationFor(x){const a=x?.classification;if(a?.threshold!==.5||a.model!=="candidate"||a.descriptiveOnly!==true||a.tested!==x.tested)return null;return accuracyCounts(a);}
function shadowHistory(report,now){
 if(report?.version!=="4.8"||report.mode!=="shadow"||report.liveEnabled!==false||!Number.isFinite(Date.parse(report.updatedAt))||Date.parse(report.updatedAt)>now)return null;
 const keys=["recorded","settled","pending","won","lost"];
 function counts(x){
   if(!x||!keys.every(k=>Number.isSafeInteger(x[k])&&x[k]>=0)||x.settled+x.pending!==x.recorded||x.won+x.lost!==x.settled)return null;
   if(x.settled?(!Number.isFinite(x.winRate)||Math.abs(x.winRate-x.won/x.settled)>1e-10):x.winRate!==null)return null;
   return Object.fromEntries(keys.map(k=>[k,x[k]]).concat([["rate",x.settled?100*x.won/x.settled:null]]));
 }
 const total=counts(report.overall),sizes=[1,2,3].map(n=>counts(report.bySize?.[String(n)]));
 if(!total||sizes.some(x=>!x)||!keys.every(k=>sizes.reduce((sum,x)=>sum+x[k],0)===total[k]))return null;
 return {total,sizes,updatedAt:report.updatedAt};
}
// V6.61: read-only, separate prospective ML evidence. Never used for match-card predictions.
function mlResearchSummary(ledger,manifest,now,cohort="extra"){
 const config=cohort==="extra"?{version:"6.59",training:1791,leagues:["sco.1","bel.1","ger.2","esp.2","ita.2","fra.2"]}:cohort==="main"?{version:"6.67",training:2848,leagues:["en.1","en.2","de.1","es.1","it.1","fr.1","nl.1","pt.1","tr.1"]}:null;
 if(!config)return null;
 const obj=x=>x&&typeof x==="object"&&!Array.isArray(x);
 const hash=x=>typeof x==="string"&&/^[0-9a-f]{64}$/.test(x);
 const timestamp=x=>typeof x==="string"&&/(Z|[+-]\d{2}:\d{2})$/.test(x)&&Number.isFinite(Date.parse(x));
 const markets=["over15","over25","btts"],models=["poisson","catboost","candidate"];
 const prob=p=>obj(p)&&Object.keys(p).length===3&&markets.every(k=>typeof p[k]==="number"&&Number.isFinite(p[k])&&p[k]>=0&&p[k]<=1)&&p.over15+1e-10>=Math.max(p.over25,p.btts);
 if(!obj(ledger)||!obj(manifest)||ledger.version!==config.version||manifest.version!==config.version||manifest.model!=="catboost"||manifest.weight!==.5||manifest.trainingMatches!==config.training||manifest.trainingSourceVerification!=="single_source_only"||manifest.trainingCutoff!=="2024-07-01"||!hash(manifest.modelSha256)||ledger.modelSha256!==manifest.modelSha256||!hash(manifest.trainingFingerprint)||!timestamp(manifest.frozenAt)||Date.parse(manifest.frozenAt)>now||!Array.isArray(manifest.featureKeys)||manifest.featureKeys.length!==119||new Set(manifest.featureKeys).size!==119||!["forecasts","settlements","quarantine"].every(k=>obj(ledger[k])))return null;
 const f=ledger.forecasts,s=ledger.settlements,q=ledger.quarantine;
 if([...Object.keys(s),...Object.keys(q)].some(k=>!Object.prototype.hasOwnProperty.call(f,k)))return null;
 const ids=new Set(),dates=new Set(),valid=[];let pending=0,last=Date.parse(manifest.frozenAt);
 for(const [k,r] of Object.entries(f)){
  if(!obj(r)||r.policyVersion!==config.version||r.modelSha256!==manifest.modelSha256||r.featureCount!==119||!hash(r.featureFingerprint)||r.trainingSourceVerification!=="single_source_only"||!config.leagues.includes(r.league)||typeof r.eventId!=="string"||!/^\d+$/.test(r.eventId)||typeof r.home!=="string"||typeof r.away!=="string"||!r.home||!r.away||r.home===r.away||k!==JSON.stringify([r.league,r.date,r.home,r.away])||!timestamp(r.recordedAt)||!timestamp(r.kickoff)||Date.parse(r.recordedAt)<Date.parse(manifest.frozenAt)||Date.parse(r.recordedAt)>now||Date.parse(r.recordedAt)>=Date.parse(r.kickoff)||dateTR(r.kickoff)!==r.date||dateTR(r.recordedAt)>=r.date||typeof r.historyThrough!=="string"||!/^\d{4}-\d{2}-\d{2}$/.test(r.historyThrough)||r.historyThrough>=dateTR(r.recordedAt)||!models.every(m=>prob(r[m]))||markets.some(m=>Math.abs(r.candidate[m]-(r.poisson[m]+r.catboost[m])/2)>1e-10))return null;
  const id=r.league+":"+r.eventId;if(ids.has(id))return null;ids.add(id);last=Math.max(last,Date.parse(r.recordedAt));
  if(Object.prototype.hasOwnProperty.call(s,k)){
   const v=s[k];if(!obj(v)||v.eventId!==r.eventId||!Array.isArray(v.sources)||v.sources.length!==2||!v.sources.includes("espn")||!v.sources.includes("football-data")||!Array.isArray(v.score)||v.score.length!==2||!v.score.every(x=>Number.isInteger(x)&&x>=0)||!timestamp(v.settledAt)||Date.parse(v.settledAt)>now||Date.parse(v.settledAt)<=Date.parse(r.kickoff)||dateTR(v.settledAt)<=r.date)return null;
   last=Math.max(last,Date.parse(v.settledAt));
   if(!Object.prototype.hasOwnProperty.call(q,k)){valid.push([r,v.score]);dates.add(r.date);}
  }else if(!Object.prototype.hasOwnProperty.call(q,k))pending++;
 }
 const n=valid.length,stats={};
 for(const [i,m] of markets.entries()){
  stats[m]={};for(const name of models){
   let correct=0,brier=0;for(const [r,[h,a]] of valid){const y=[h+a>=2,h+a>=3,h>0&&a>0][i],p=r[name][m];correct+=Number((p>=.5)===y);brier+=(p-Number(y))**2;}
   stats[m][name]={accuracyPct:n?100*correct/n:null,brier:n?brier/n:null};
  }
 }
 return {recorded:Object.keys(f).length,settled:n,pending,quarantined:Object.keys(q).length,days:dates.size,stats,lastEvidenceAt:new Date(last).toISOString()};
}
// V6.74: compare only locked pairs and independently settled scores, not all model forecasts.
function matchedMlSummary(pairs,ledger,manifest,now){
 const summary=mlResearchSummary(ledger,manifest,now,"main");
 const obj=x=>x&&typeof x==="object"&&!Array.isArray(x);
 const stamp=x=>typeof x==="string"&&/(Z|[+-]\d{2}:\d{2})$/.test(x)&&Number.isFinite(Date.parse(x));
 const markets=["over15","over25","btts"],has=(o,k)=>Object.prototype.hasOwnProperty.call(o,k);
 const prob=p=>obj(p)&&Object.keys(p).length===3&&markets.every(k=>typeof p[k]==="number"&&Number.isFinite(p[k])&&p[k]>=0&&p[k]<=1)&&p.over15+1e-10>=Math.max(p.over25,p.btts);
 if(!summary||!obj(pairs)||pairs.version!=="6.69"||pairs.modelSha256!==manifest.modelSha256||!obj(pairs.pairs))return null;
 const valid=[],dates=new Set(),oldIds=new Set();let pending=0,quarantined=0,closeTiming=0;
 for(const [k,p] of Object.entries(pairs.pairs)){
  if(!has(ledger.forecasts,k)||!obj(p))return null;
  const f=ledger.forecasts[k];
  if(p.legacyVersion!=="1.6"||typeof p.legacyKey!=="string"||oldIds.has(p.legacyKey)||!prob(p.legacy)||!prob(p.candidate)||markets.some(m=>p.candidate[m]!==f.candidate[m])||typeof p.forecastFingerprint!=="string"||! /^[0-9a-f]{64}$/.test(p.forecastFingerprint)||!stamp(p.legacyRecordedAt)||!stamp(p.pairedAt)||dateTR(p.legacyRecordedAt)>=f.date||Date.parse(p.pairedAt)<Math.max(Date.parse(p.legacyRecordedAt),Date.parse(f.recordedAt))||Date.parse(p.pairedAt)>now||Date.parse(p.pairedAt)>=Date.parse(f.kickoff))return null;
  try{const a=JSON.parse(p.legacyKey);if(!Array.isArray(a)||a.length!==3||a[0]!==f.date||typeof a[1]!=="string"||typeof a[2]!=="string"||a[2].split(" – ").length!==2)return null;}catch(_){return null;}
  oldIds.add(p.legacyKey);
  if(Math.abs(Date.parse(p.legacyRecordedAt)-Date.parse(f.recordedAt))<=86400000)closeTiming++;
  if(has(ledger.quarantine,k)){quarantined++;continue;}
  if(!has(ledger.settlements,k)){pending++;continue;}
  valid.push([p,ledger.settlements[k].score]);dates.add(f.date);
 }
 const n=valid.length,stats={};
 for(const [i,m] of markets.entries()){
  stats[m]={};
  for(const name of ["legacy","candidate"]){
   let correct=0,brier=0;
   for(const [p,[h,a]] of valid){const y=[h+a>=2,h+a>=3,h>0&&a>0][i],v=p[name][m];correct+=Number((v>=.5)===y);brier+=(v-Number(y))**2;}
   stats[m][name]={accuracyPct:n?100*correct/n:null,brier:n?brier/n:null};
  }
 }
 return {paired:Object.keys(pairs.pairs).length,settled:n,pending,quarantined,days:dates.size,closeTiming,stats};
}
// V6.77: archive coverage is not current evidence; compute again at view time.
function fixtureMlComparison(row,data,now){
 const l=data.main_ml_prospective_ledger,p=data.main_ml_matched_pairs,m=data.main_ml_frozen_manifest;
 if(!row.candidate||prematchState(row,data,now)||!matchedMlSummary(p,l,m,now)||!scheduleBound(data,"fixture_coverage_audit",now)||!scheduleBound(data,"daily",now))return null;
 const audit=data.fixture_coverage_audit;
 if(audit?.version!=="4.92"||audit.source!=="ESPN"||audit.archivesModified!==false||audit.mode!=="research_only"||audit.dailyUpdatedAt!==data.daily.updatedAt)return null;
 const events=arr(audit.rows).filter(x=>x.status==="same_date"&&arr(x.published).length===1&&key(x.published[0])===key(row)&&arr(x.espn).length===1);
 if(events.length!==1)return null;
 const a=events[0],e=a.espn[0],kickoff=Date.parse(e.kickoff);
 if(e.date!==row.date||dateTR(e.kickoff)!==row.date||!Number.isFinite(kickoff)||kickoff<=now||kickoff!==Date.parse(scheduleFor(row))||typeof e.eventId!=="string"||!/^\d+$/.test(e.eventId))return null;
 const matches=Object.entries(p.pairs).filter(([k,v])=>{
  const f=l.forecasts[k];let legacy;
  try{legacy=JSON.parse(v.legacyKey);}catch(_){return false;}
  return JSON.stringify(legacy)===key(row)&&f.league===a.league&&f.eventId===e.eventId&&f.date===row.date&&Date.parse(f.kickoff)===kickoff&&!Object.hasOwn(l.quarantine,k)&&!Object.hasOwn(l.settlements,k);
 });
 if(matches.length!==1)return null;
 const [k,v]=matches[0],forecast=l.forecasts[k];
 return {legacy:v.legacy,poisson:forecast.poisson,catboost:forecast.catboost,candidate:forecast.candidate,legacyRecordedAt:v.legacyRecordedAt,recordedAt:forecast.recordedAt,historyThrough:forecast.historyThrough,featureCount:forecast.featureCount};
}
function extraMarketCoverage(data,now){
 const s=data?.extra_markets,a=data?.extra_market_archive;
 const stamp=x=>typeof x==="string"&&/(Z|[+-]\d{2}:\d{2})$/.test(x)&&Number.isFinite(Date.parse(x));
 const price=x=>typeof x==="number"&&Number.isFinite(x)&&x>1;
 if(!s)return {status:"not_published",current:false,markets:null};
 if(s.source!=="The Odds API"||s.region!=="uk"||s.mode!=="research_only"||s.decision!=="PAS"||s.quotaPolicyVersion!=="6.89"||!stamp(s.updatedAt)||Date.parse(s.updatedAt)>now||!Array.isArray(s.errors)||!Array.isArray(s.events)||s.eventCount!==s.events.length)return {status:"invalid",current:false,markets:null};
 const archiveOK=a?.mode==="research_only"&&a?.integrityVersion==="6.85"&&a.quarantine&&typeof a.quarantine==="object"&&!Array.isArray(a.quarantine)&&bound(data,"extra_market_archive",now);
 const current=bound(data,"extra_markets",now)&&bound(data,"odds",now)&&s.oddsSnapshotAt===data.odds.updatedAt&&archiveOK&&s.errors.length===0;
 const status=s.errors.length?"source_error":s.quotaStatus==="quota_guard"?"quota_guard":s.quotaStatus==="no_eligible_events"?"no_eligible_events":s.quotaStatus==="reserve_preserved"?"observed":"not_checked";
 const ids=new Map(),base=new Map();
 for(const e of s.events)if(typeof e?.id==="string"&&e.id)ids.set(e.id,(ids.get(e.id)||0)+1);
 for(const e of arr(data.odds?.events))if(typeof e?.id==="string"&&e.id){if(base.has(e.id))base.set(e.id,null);else base.set(e.id,e);}
 const markets={};
 for(const [m,names] of [["over15",["Over","Under"]],["btts",["Yes","No"]]]){
  let observed=0,threeBooks=0,currentThree=0;
  for(const e of s.events){
   if(typeof e?.id!=="string"||!e.id||ids.get(e.id)!==1||Object.prototype.hasOwnProperty.call(a?.quarantine||{},e.id)||!stamp(e.kickoff)||Date.parse(e.kickoff)<=Date.parse(s.updatedAt))continue;
   const books=arr(e[m]),keys=new Map();
   for(const b of books)if(typeof b?.bookmaker==="string"&&b.bookmaker)keys.set(b.bookmaker,(keys.get(b.bookmaker)||0)+1);
   let n=0,f=0;
   for(const b of books){
    if(typeof b?.bookmaker!=="string"||!b.bookmaker||keys.get(b.bookmaker)!==1||!b.prices||!names.every(k=>price(b.prices[k]))||!stamp(b.lastUpdate)||Date.parse(b.lastUpdate)>Date.parse(s.updatedAt)||Date.parse(s.updatedAt)-Date.parse(b.lastUpdate)>1800000)continue;
    n++;if(fresh(b.lastUpdate,now))f++;
   }
   observed+=Number(n>=1);threeBooks+=Number(n>=3);
   const original=base.get(e.id);
   if(current&&original&&original.league===e.league&&original.home===e.home&&original.away===e.away&&stamp(original.kickoff)&&Date.parse(original.kickoff)===Date.parse(e.kickoff)&&Date.parse(e.kickoff)>now&&f>=3)currentThree++;
  }
  markets[m]={observed,threeBooks,currentThree:current?currentThree:null};
 }
 return {status,current,updatedAt:s.updatedAt,markets,attempts:Number.isInteger(s.paidRequestsAttempted)&&s.paidRequestsAttempted>=0&&s.paidRequestsAttempted<=3?s.paidRequestsAttempted:null};
}
function continuitySummary(data,now){
 const s=data?.odds_continuity,o=data?.odds;
 const stamp=x=>typeof x==="string"&&/(Z|[+-]\d{2}:\d{2})$/.test(x)&&Number.isFinite(Date.parse(x))&&Date.parse(x)<=now;
 if(!s||s.version!=="6.94"||!stamp(s.updatedAt)||s.archiveUsedForCurrentOdds!==false||s.productionEnabled!==false||!["normal","fallback"].includes(s.mode)||!Array.isArray(s.errors))return {mode:"unknown",reason:"no_verified_status",current:false,lastGoodAt:null,lastGoodCount:null,balance:null};
 const linked=bound(data,"odds_continuity",now)&&s.currentOddsAt===o?.updatedAt;
 const current=linked&&s.mode==="normal"&&s.currentOddsUsable===true&&s.errors.length===0&&bound(data,"odds",now)&&o?.source==="The Odds API"&&o?.region==="uk"&&o?.market==="totals"&&Array.isArray(o.errors)&&o.errors.length===0&&arr(o.events).length>0;
 const lastGood=stamp(s.lastGoodAt)&&Date.parse(s.lastGoodAt)<=Date.parse(s.updatedAt)&&Number.isInteger(s.lastGoodEventCount)&&s.lastGoodEventCount>0;
 return {mode:current?"normal":linked&&s.mode==="fallback"?"fallback":"unknown",reason:linked?s.reason:"stale_or_unbound",current,lastGoodAt:lastGood?s.lastGoodAt:null,lastGoodCount:lastGood?s.lastGoodEventCount:null,balance:linked&&Number.isInteger(s.liveRemainingCredits)&&s.liveRemainingCredits>=0?s.liveRemainingCredits:null,updatedAt:s.updatedAt};
}
function marketCoverageSummary(data,now){
 const s=data?.odds;
 const stamp=x=>typeof x==="string"&&/(Z|[+-]\d{2}:\d{2})$/.test(x)&&Number.isFinite(Date.parse(x));
 const price=x=>typeof x==="number"&&Number.isFinite(x)&&x>1;
 if(!s||s.source!=="The Odds API"||s.region!=="uk"||s.market!=="totals"||!Array.isArray(s.errors)||s.errors.length||!stamp(s.updatedAt)||Date.parse(s.updatedAt)>now||!Array.isArray(s.events))return null;
 const counts=new Map();
 for(const e of s.events){if(typeof e?.id==="string"&&e.id)counts.set(e.id,(counts.get(e.id)||0)+1);}
 const current=bound(data,"odds",now),markets={};
 for(const point of [1.5,2.5]){
  let observed=0,threeBooks=0,currentThree=0;
  for(const e of s.events){
   if(typeof e?.id!=="string"||!e.id||counts.get(e.id)!==1||!stamp(e.kickoff)||Date.parse(e.kickoff)<=Date.parse(s.updatedAt))continue;
   const books=arr(e.bookmakers),keys=new Map();
   for(const b of books){if(typeof b?.key==="string"&&b.key)keys.set(b.key,(keys.get(b.key)||0)+1);}
   let n=0,f=0;
   for(const b of books){
    if(typeof b?.key!=="string"||!b.key||keys.get(b.key)!==1)continue;
    const lines=arr(b.lines).filter(l=>l?.point===point);
    if(lines.length!==1)continue;
    const l=lines[0];
    if(!price(l.over)||!price(l.under)||!stamp(l.lastUpdate)||Date.parse(l.lastUpdate)>Date.parse(s.updatedAt))continue;
    n++;if(fresh(l.lastUpdate,now))f++;
   }
   observed+=Number(n>=1);threeBooks+=Number(n>=3);
   currentThree+=Number(current&&Date.parse(e.kickoff)>now&&f>=3);
  }
  markets[point]={observed,threeBooks,currentThree:current?currentThree:null};
 }
 return {snapshotAt:s.updatedAt,archivedEvents:s.events.length,current,markets,bttsRequested:false};
}
// V6.64: same-event, same-book observations; no opening-price claim.
function observedTotalsFor(row,data,now,point){
 const event=eventFor(row,data,now),report=data.observed_totals_report;
 const validPrice=x=>typeof x==="number"&&Number.isFinite(x)&&x>1;
 const median=v=>{const a=[...v].sort((x,y)=>x-y),i=Math.floor(a.length/2);return a.length?(a.length%2?a[i]:(a[i-1]+a[i])/2):null;};
 if(!event||!Number.isFinite(Date.parse(event.kickoff))||Date.parse(event.kickoff)<=now||![1.5,2.5].includes(point))return null;
 const books=arr(event.bookmakers),counts=new Map();for(const b of books)counts.set(b.key,(counts.get(b.key)||0)+1);
 const current=new Map();
 for(const b of books){
   if(typeof b.key!=="string"||!b.key||counts.get(b.key)!==1)continue;
   const lines=arr(b.lines).filter(l=>l.point===point);
   if(lines.length!==1)continue;
   const l=lines[0];if(validPrice(l.over)&&validPrice(l.under)&&fresh(l.lastUpdate,now)&&Date.parse(l.lastUpdate)<=Date.parse(data.odds.updatedAt))current.set(b.key,l);
 }
 const result={current:median([...current.values()].map(l=>l.over)),currentCount:current.size,first:null,dropPct:null,comparableCount:0};
 if(data.odds.source!=="The Odds API"||data.odds.region!=="uk"||data.odds.market!=="totals"||!Array.isArray(data.odds.errors)||data.odds.errors.length||report?.version!=="6.63"||report.mode!=="research_only"||report.realBettingEnabled!==false||report.firstObservedIsOpening!==false||report.status!=="observed"||report.oddsUpdatedAt!==data.odds.updatedAt||!fresh(report.updatedAt,now)||Date.parse(report.updatedAt)<Date.parse(report.oddsUpdatedAt))return result;
 const rows=arr(report.events).filter(x=>x.eventId===event.id&&x.point===point);if(rows.length!==1)return result;
 const r=rows[0],seen=new Set(),pairs=[];
 for(const b of arr(r.books)){
   if(seen.has(b.bookmaker))return result;seen.add(b.bookmaker);
   const l=current.get(b.bookmaker);
   if(!l||!validPrice(b.firstObserved)||b.current!==l.over||b.currentLastUpdate!==l.lastUpdate||!Number.isFinite(Date.parse(b.firstObservedAt))||Date.parse(b.firstObservedAt)>=Date.parse(data.odds.updatedAt)||b.dropPct===null||typeof b.dropPct!=="number"||!Number.isFinite(b.dropPct)||Math.abs(b.dropPct-100*(b.firstObserved-b.current)/b.firstObserved)>1e-8)continue;
   pairs.push(b);
 }
 if(pairs.length>=3){result.comparableCount=pairs.length;result.first=median(pairs.map(b=>b.firstObserved));result.current=median(pairs.map(b=>b.current));result.dropPct=median(pairs.map(b=>b.dropPct));}
 return result;
}
function expandedForecastForFixture(report,fixture,schedule,now){
 const codes=new Set(["jpn.1","ksa.1","bel.1","sco.1","aus.1","ger.2","esp.2","ita.2"]);
 if(report?.fixturesUpdatedAt!==schedule?.updatedAt&&schedule?.expandedCurrentForecastPreview?.fixturesUpdatedAt===schedule?.updatedAt)report=schedule.expandedCurrentForecastPreview;
 if(report?.version!=="1"||report.mode!=="expanded_current_forecast_research"||report.source!=="ESPN"||report.historySource!=="ESPN"||report.scoresIndependentlyCorroborated!==false||report.modelCalibrated!==false||report.productionEnabled!==false||report.bettingRecommendation!==false||report.fixturesUpdatedAt!==schedule.updatedAt||!codes.has(fixture.code)||!Number.isFinite(Date.parse(report.updatedAt))||Date.parse(report.updatedAt)>now||now-Date.parse(report.updatedAt)>7200000)return null;
 const matches=arr(report.rows).filter(x=>x.code===fixture.code&&String(x.eventId)===String(fixture.eventId)&&x.homeId===fixture.homeId&&x.awayId===fixture.awayId&&x.home===fixture.home&&x.away===fixture.away&&Date.parse(x.kickoff)===Date.parse(fixture.kickoff)&&x.status==="forecast"&&x.historyCutoffExclusive<=x.date&&x.forecast);
 if(matches.length!==1)return null;
 const f=matches[0].forecast,validMarkets=m=>m&&["1.5 Üst","2.5 Üst","2.5 Alt","KG Var","KG Yok"].every(k=>Number.isFinite(m[k])&&m[k]>=0&&m[k]<=100);
 if(f.historySource!=="ESPN"||f.identitySource!=="ESPN numeric team IDs"||f.scoresIndependentlyCorroborated!==false||f.modelCalibrated!==false||f.productionEnabled!==false||f.bettingRecommendation!==false||!validMarkets(f.poisson)||!validMarkets(f.dixonColes)||!Array.isArray(f.expectedGoals)||f.expectedGoals.length!==2||!f.expectedGoals.every(v=>Number.isFinite(v)&&v>=0&&v<=4)||!f.sample||![f.sample.home,f.sample.away].every(n=>Number.isInteger(n)&&n>=5))return null;
 return {poisson:f.poisson,dixonColes:f.dixonColes,sample:f.sample,trainingMatches:f.trainingMatches,trainingThrough:f.trainingThrough,rhoFitted:f.dixonColesRhoFitted===true};
}
if(typeof module!=="undefined"&&module.exports)module.exports={validIndependentReport,selectIndependentReport,fixtureMlComparison,displayTeamName,verifiedFixtureRows,prematchState,continuitySummary,extraMarketCoverage,marketCoverageSummary,observedTotalsFor,mlResearchSummary,matchedMlSummary,shadowHistory,accuracyCounts,archivePerformance,calendarOutcomeResearch,calendarPendingScores,classificationFor,formGoalAverages,statisticalExpectation,matchOverview,movementFor,teamLogo,liveRows,lastLiveRows,acceptRadarReport,topScores,eventFor,rowsFor,filterRows,groupMatchesByLeague,bound,leagueReport,fixtureCheck,confirmedRows,lastKnownSchedule,singleSourceSchedule,timeLabel,researchFor,historicalStatsFor,expandedForecastForFixture};
if(typeof document==="undefined")return;
const by=id=>document.getElementById(id),node=(tag,text,cls)=>{const e=document.createElement(tag);if(text!==undefined)e.textContent=text;if(cls)e.className=cls;return e;};
let data={},rows=[],loadedAt=0,refreshing=false,opened=null,listScroll=0;
function expirySignature(data,now){return (extraFixtureRows(data,now)?.length??-1)+":"+liveRows(data.live_analysis_quality,now).length+':'+lastLiveRows(data.live_analysis_quality,now).length+':'+FILES.map(k=>fresh(data[k]?.updatedAt,now)?1:0).join('')+dateTR(now)+':'+confirmedRows(data,now).length+":"+confirmedRows(data,now,true).length+':'+FILES.map(k=>scheduleBound(data,k,now)?1:0).join('')+':'+verifiedFixtureRows(data,now).map(r=>key(r)+scheduleFor(r)).join("|")+':'+rowsFor(data,now).filter(r=>prematchState(r,data,now)).map(key).join('|');}
function expireView(){if(!refreshing&&loadedAt&&expirySignature(data,loadedAt)!==expirySignature(data,Date.now()))render();}
function metrics(values){const box=node("div",undefined,"metrics");for(const [label,value] of values){const c=node("div",undefined,"metric");c.append(node("b",value),node("small",label));box.append(c);}return box;}
function displayNumber(v){return typeof v==="number"&&Number.isFinite(v)?v.toLocaleString("tr-TR",{maximumFractionDigits:2}):"—";}
function unifiedResearchDistribution(goals){
 if(!Array.isArray(goals)||goals.length!==2||!goals.every(v=>Number.isFinite(v)&&v>=0&&v<=10))return null;
 const mass=l=>{const a=[Math.exp(-l)];for(let i=1;i<=50;i++)a.push(a[i-1]*l/i);return a;};
 const h=mass(goals[0]),a=mass(goals[1]);let home=0,draw=0,away=0,total=0;
 for(let i=0;i<h.length;i++)for(let j=0;j<a.length;j++){const p=h[i]*a[j];total+=p;if(i>j)home+=p;else if(i===j)draw+=p;else away+=p;}
 const l=goals[0]+goals[1],z=Math.exp(-l);
 return {goals,result:[home,draw,away].map(v=>100*v/total),markets:{"1.5 Üst":100*(1-z*(1+l)),"2.5 Üst":100*(1-z*(1+l+l*l/2)),"KG Var":100*(-Math.expm1(-goals[0]))*(-Math.expm1(-goals[1]))}};
}
function overviewPanel(r,preview=null){
 const unified=preview?unifiedResearchDistribution(preview.expectedGoals):null;
 const v=unified||(prematchState(r,data,Date.now())?{}:matchOverview(r,data,Date.now())),box=node("article",undefined,"panel overview-panel");
 box.append(node("h3","Maç sonucu · MS 1 / X / 2"),metrics([["MS 1",pct(v.result?.[0])],["Beraberlik",pct(v.result?.[1])],["MS 2",pct(v.result?.[2])]]),node("h3","Maç öncesi gol beklentisi"),metrics([["Ev sahibi",displayNumber(v.goals?.[0])],["Toplam",displayNumber(v.goals?v.goals[0]+v.goals[1]:null)],["Deplasman",displayNumber(v.goals?.[1])]]),node("p","Model güvenilirliği: kalibrasyon tamamlanmadı. Gol beklentisi istatistiksel maç öncesi modeldir; canlı xG veya tempo değildir.","subtle"));
 if(unified){box.append(node("h3","Gol kategorileri · aynı araştırma modeli"),...Object.entries(unified.markets).map(([k,p])=>metrics([[k,pct(p)],[k==="KG Var"?"KG Yok":k.replace("Üst","Alt"),pct(100-p)]])),node("p","Elo + İsabetli Şut Poisson · skorlarla aynı dağılım; üretim onayı yok.","subtle"));}
 return box;
}
function unavailablePanel(title,labels,note){
 const b=node("article",undefined,"panel");b.append(node("h3",title),metrics(labels.map(k=>[k,"—"])),node("p",note,"subtle"));return b;
}
function signalPanel(r){
 const b=node("article",undefined,"panel radar-signals");
 b.append(node("h3","Maç sinyalleri"),node("p",r?"Son gözlem: "+hourTR(r.receivedAt)+" TSİ · ESPN":"Canlı veri bekleniyor","subtle"));
 for(const [label,cls] of [["Yüksek tempo","hot"],["Gol beklentisi","goal"],["Düşük tempo","cold"],["Kalan sürede gol olmayabilir","cold"]]){
   const line=node("div",undefined,"signal-line "+cls);line.append(node("span",label),node("strong","Veri bekleniyor"));b.append(line);
 }
 b.append(metrics([["Son 5 dk","—"],["Son 10 dk","—"],["Son 15 dk","—"]]),node("p","Son dakika olay geçmişi, canlı xG ve doğrulanmış sinyal modeli henüz bağlı değil. Bildirimler etkin değil.","subtle"));return b;
}
function returnCalculator(){
 const b=node("article",undefined,"panel return-calc"),amount=node("input"),odds=node("input"),total=node("strong","— TL"),net=node("strong","— TL");
 amount.type=odds.type="number";amount.min="0";amount.step="0.01";odds.min="1";odds.step="0.01";
 amount.placeholder="0,00";odds.placeholder="Örn. 1,80";amount.setAttribute("aria-label","Kendi tutarın");odds.setAttribute("aria-label","Ondalık oran");
 const fields=node("div",undefined,"return-fields"),a=node("label","Kendi tutarın (TL)"),o=node("label","Ondalık oran");a.append(amount);o.append(odds);fields.append(a,o);
 const values=node("div",undefined,"metrics");for(const [label,value] of [["Olası brüt dönüş",total],["Olası net sonuç",net]]){const m=node("div",undefined,"metric");m.append(value,node("small",label));values.append(m);}
 const recalc=()=>{const x=amount.valueAsNumber,y=odds.valueAsNumber,ok=Number.isFinite(x)&&Number.isFinite(y)&&x>=0&&x<=1e8&&y>=1&&y<=1e5;const fmt=v=>v.toLocaleString("tr-TR",{style:"currency",currency:"TRY"});total.textContent=ok?fmt(x*y):"— TL";net.textContent=ok?fmt(x*(y-1)):"— TL";};amount.oninput=odds.oninput=recalc;
 b.append(node("h3","Elle geri dönüş hesabı"),fields,values,node("p","Yalnızca kendi girdiğin tutar ve oranla aritmetik hesap. Bahis tutarı önerisi veya garanti değildir.","subtle"));return b;
}
function teamTitle(match,league){const parts=match.split(" – "),title=node("span",undefined,"match-title");if(parts.length!==2){title.textContent=match;return title;}for(const [i,name] of parts.entries()){if(i)title.append(node("span","VS","versus"));const team=node("span",undefined,"team-name"),crest=node("span",name.split(/\s+/).slice(0,2).map(w=>w[0]).join("").toUpperCase(),"team-crest"+(i?" away":""));crest.setAttribute("aria-hidden","true");const url=teamLogo(data.team_logos,league,name);if(url){const img=node("img");img.alt="";img.loading="lazy";img.decoding="async";img.referrerPolicy="no-referrer";img.addEventListener("load",()=>crest.classList.add("has-logo"),{once:true});img.addEventListener("error",()=>{img.remove();crest.classList.remove("has-logo");},{once:true});img.src=url;crest.append(img);}team.append(crest,node("span",displayTeamName(league,name),"team-label"));title.append(team);}return title;}
function probabilityBars(markets){const root=node("div");for(const m of MARKETS){const value=markets?.[m],row=node("div",undefined,"prob-row"),track=node("div",undefined,"prob-track"),fill=node("div",undefined,"prob-fill");fill.style.width=(typeof value==="number"&&Number.isFinite(value)&&value>=0&&value<=100?value:0)+"%";track.append(fill);row.append(node("span",m),track,node("b",pct(value)));root.append(row);}return root;}
function oddsRange(event,point,now){const v=arr(event?.bookmakers).flatMap(b=>arr(b.lines).filter(l=>l.point===point&&fresh(l.lastUpdate,now)&&typeof l.over==="number"&&Number.isFinite(l.over)&&l.over>1).map(l=>l.over));return v.length?Math.min(...v).toFixed(2)+(Math.max(...v)!==Math.min(...v)?"–"+Math.max(...v).toFixed(2):""):"—";}
function personalPanel(r){const box=node("article",undefined,"panel personal-detail");box.append(node("h3","Kişisel para kaydı"));for(const [label,value] of [["Yatırılan tutar","— TL"],["2.5 Üst oran aralığı",oddsRange(r.event,2.5,Date.now())],["Gerçek geri dönüş","— TL"],["Net sonuç","— TL"]]){const line=node("div",undefined,"personal-line");line.append(node("span",label),node("strong",value));box.append(line);}box.append(node("p","Bu maçla eşleştirilmiş kişisel kayıt yok. Önerilen bahis tutarı üretilmiyor.","subtle"));const b=node("button","Kişisel kayıt defterini aç","action");b.type="button";b.onclick=()=>{closeDetail();by("tab-coupons").click();document.querySelector('[data-coupon-view="records"]')?.click();};box.append(b);return box;}
function showDetail(r,remember=true){
 if(remember)listScroll=window.scrollY;
 opened=key(r);
 by("view-matches").hidden=true;
 by("match-detail-screen").hidden=false;
 document.body.classList.add("detail-active");
 const hero=by("detail-hero");hero.replaceChildren(node("p",r.league,"detail-league"),matchTitleWithForm(r),node("p",r.date+" · "+timeLabel(r),"detail-time"));
 const priorTab=remember?null:by("detail-content").querySelector("[data-detail-tab][aria-pressed=true]")?.dataset.detailTab;by("detail-content").replaceChildren(detail(r));if(priorTab)for(const tab of by("detail-content").querySelectorAll("[data-detail-tab]"))if(tab.dataset.detailTab===priorTab)tab.click();
 if(remember){window.scrollTo(0,0);by("detail-back").focus({preventScroll:true});}
}
function closeDetail(){
 if(opened===null)return;
 opened=null;by("match-detail-screen").hidden=true;document.body.classList.remove("detail-active");by("view-matches").hidden=false;window.scrollTo(0,listScroll);
}
function historyForm(r){return scheduleBound(data,"daily",Date.now())&&r.formResearch?.version==="5.06"?r.formResearch:null;}
function resultChip(v){const chip=node("span",({W:"G",D:"B",L:"M"})[v]||"—","history-result "+(({W:"win",D:"draw",L:"loss"})[v]||""));chip.title=({W:"Galibiyet",D:"Beraberlik",L:"Mağlubiyet"})[v]||"Sonuç yok";return chip;}
function historyPanel(title){const b=node("article",undefined,"panel history-panel");b.append(node("h3",title));return b;}
function historyNote(b,message){b.append(node("p",message,"subtle"));}
function h2hPanel(r){
 const b=historyPanel("Karşılıklı maçlar · H2H"),f=historyForm(r),names=r.match.split(" – "),seen=new Set(),matches=arr(f?.h2h).filter(y=>{
 if(!y||typeof y.date!=="string"||y.date>=r.date||!names.includes(y.home)||!names.includes(y.away)||y.home===y.away||!Array.isArray(y.score)||y.score.length!==2||!y.score.every(v=>Number.isInteger(v)&&v>=0))return false;
 const k=JSON.stringify([y.date,y.home,y.away]);if(seen.has(k))return false;seen.add(k);return true;
 }).sort((a,b)=>b.date.localeCompare(a.date));
 if(!matches.length){historyNote(b,"Doğrulanmış tarihli geçmiş kayıt yok.");return b;}
 let w=0,d=0,l=0,gf=0,ga=0,over=0,btts=0;
 for(const y of matches){const [h,a]=y.home===names[0]?y.score:[y.score[1],y.score[0]];gf+=h;ga+=a;if(h>a)w++;else if(h<a)l++;else d++;if(h+a>=3)over++;if(h&&a)btts++;}
 b.append(node("p",matches.length+" kayıtlı lig karşılaşması","history-count"),metrics([[names[0]+" galibiyet",String(w)],["Beraberlik",String(d)],[names[1]+" galibiyet",String(l)]]),metrics([["Gol · "+names[0],String(gf)],["2.5 Üst",over+"/"+matches.length],["Gol · "+names[1],String(ga)]]),node("p","KG Var: "+btts+"/"+matches.length+" maç","history-count"));
 for(const y of matches){const card=node("div",undefined,"history-match");card.append(node("span",y.date,"history-date"),teamTitle(y.home+" – "+y.away,r.league),node("strong",y.score.join(" – "),"history-score"));b.append(card);}
 historyNote(b,"Sadece erişilebilen lig geçmişi; kupa ve diğer organizasyonlar dahil değil. Sayılar tarihsel örneklemdir, gelecek maç olasılığı değildir.");return b;
}
function formGoalComparison(f,names){
 const b=node("section",undefined,"form-team form-goal-comparison"),h=formGoalAverages(f.home),a=formGoalAverages(f.away);
 b.append(node("h3","Maç başına gol ortalamaları"));
 const head=node("div",undefined,"history-compare-head");head.append(node("strong",names[0]),node("span","ORTALAMA"),node("strong",names[1]));b.append(head);
 for(const [label,k] of [["Atılan gol","scored"],["Yenilen gol","conceded"],["Toplam gol","total"]]){
 const row=node("div",undefined,"history-compare-row");row.append(node("strong",displayNumber(h?.[k])),node("div",label,"history-compare-label"),node("strong",displayNumber(a?.[k])));b.append(row);
 }
 const samples=node("div",undefined,"history-samples");samples.append(node("span",h?h.sample+" maç":"Veri yok"),node("span",a?a.sample+" maç":"Veri yok"));b.append(samples);historyNote(b,"Son en fazla 5 kayıtlı lig maçı. Geçmiş gol ortalaması, maç tahmini değildir.");return b;
}
function formPanels(r){
 const b=historyPanel("Son 5 kayıtlı lig maçı"),f=historyForm(r),names=r.match.split(" – ");
 if(!f){historyNote(b,"Güncel form raporu yok.");return b;}
 b.append(formGoalComparison(f,names));
 for(const [i,side] of [f.home,f.away].entries()){
 if(!side)continue;
 const card=node("section",undefined,"form-team"),header=node("div",undefined,"form-team-head");
 header.append(node("strong",names[i]||"Takım"),node("span",String(side.sample)+" maç","history-count"));card.append(header);
 const strip=node("div",undefined,"form-strip");for(const y of arr(side.rows))strip.append(resultChip(y.result));card.append(strip,metrics([["Galibiyet",num(side.wins)],["Beraberlik",num(side.draws)],["Mağlubiyet",num(side.losses)]]),metrics([["Attığı gol",num(side.goalsFor)],["Yediği gol",num(side.goalsAgainst)],["Puan",Number.isInteger(side.wins)&&Number.isInteger(side.draws)?String(side.wins*3+side.draws):"—"]]));
 for(const y of arr(side.rows)){const line=node("div",undefined,"form-match"),left=node("div",undefined,"form-opponent");left.append(node("strong",y.opponent),node("small",y.date+" · "+(y.venue==="home"?"İç saha":"Dış saha")));line.append(resultChip(y.result),left,node("strong",num(y.gf)+" – "+num(y.ga),"form-score"));card.append(line);}
 const latest=arr(side.rows)[0]?.date;if(latest)historyNote(card,"Son kayıt: "+latest+" · Daha yeni maçlar kaynakta eksik olabilir.");b.append(card);
 }
 historyNote(b,"G = galibiyet, B = beraberlik, M = mağlubiyet. Mevcut lig geçmişi; kadro ve sakatlık verileri dahil değil.");return b;
}
function historicalComparison(r,title,fields){
 const b=historyPanel(title),stats=historicalStatsFor(r,data,Date.now()),names=r.match.split(" – ");
 if(!stats){historyNote(b,"Güncel ve bütünlüğü doğrulanmış istatistik kaynağı yok.");return b;}
 const head=node("div",undefined,"history-compare-head");head.append(node("strong",names[0]||"Ev sahibi"),node("span","ORTALAMA"),node("strong",names[1]||"Deplasman"));b.append(head);
 for(const [label,k,which] of fields){
 const h=stats.home?.metrics?.[k],a=stats.away?.metrics?.[k],line=node("div",undefined,"history-compare-row");
 line.append(node("strong",h?.sample>0?displayNumber(h[which]):"—"),node("div",label,"history-compare-label"),node("strong",a?.sample>0?displayNumber(a[which]):"—"));b.append(line);
 const samples=node("div",undefined,"history-samples");samples.append(node("span",num(h?.sample)+" maç"),node("span",num(a?.sample)+" maç"));b.append(samples);
 }
 historyNote(b,"Kaynak: football-data.co.uk · Son en fazla 10 lig maçı. Gözlem ortalamaları, tahmin değildir.");return b;
}
function expectationPanel(r,title,fields){
 const b=historyPanel(title),stats=historicalStatsFor(r,data,Date.now()),names=r.match.split(" – "),grid=node("div",undefined,"expectation-grid");
 for(const [label,k,cls] of fields){
 const v=statisticalExpectation(stats,k),card=node("section",undefined,"expectation-card "+cls);
 card.append(node("span",label,"expectation-label"),node("strong",displayNumber(v?.total),"expectation-total"));
 if(v){const details=node("div",undefined,"expectation-split");details.append(node("span",names[0]+" · "+displayNumber(v.home)),node("span",names[1]+" · "+displayNumber(v.away)));card.append(details,node("small",v.homeSample+" / "+v.awaySample+" geçmiş maç","subtle"));}
 else card.append(node("small","Yeterli veri yok · en az 5 maç/takım","subtle"));
 grid.append(card);
 }
 b.append(grid,node("p","Basit istatistiksel beklenti: takım ortalaması ile rakip ortalamasının aritmetik ortalaması. Kesin sonuç, bahis olasılığı veya kalibre edilmiş tahmin değildir.","subtle"));return b;
}
function modelPending(title,description){const b=historyPanel(title);historyNote(b,description);return b;}
function detail(r){if(r.confirmed){
 const box=node("div",undefined,"detail");
 box.append(node("p","ESPN ve uluslararası oran kaynağında aynı başlama saati.","subtle"));
 if(r.originalDate&&r.originalDate!==r.date)box.append(node("p","Eski fikstür tarihi: "+r.originalDate+". Arşivdeki tahmin değiştirilmedi.","subtle"));
 box.append(node("p","Bu görünüm yalnızca fikstür doğrulamasıdır. Model tahmini veya bahis seçimi aktarılmaz.","subtle"));return box;
 }r={...r,event:eventFor(r,data,Date.now())};const x=node("div",undefined,"detail"),tabs=node("div",undefined,"detail-tabs"),out=node("div"),state=prematchState(r,data,Date.now()),c=state?null:r.candidate;
 if(state){const notice=node("article",undefined,"panel");notice.append(node("h3",state.label),node("p",state.score!==null?"Son skor görüntüsü: "+state.score+(state.clock?" · "+state.clock:""):"Güncel skor doğrulanmadı."),node("p",(state.observedAt?"Görüntü: "+hourTR(state.observedAt)+" TSİ · ESPN. ":"")+"Maç öncesi model artık güncel tahmin değildir. Canlı model doğrulanmadı.","subtle"));x.append(notice);const saved=r.archivedPrediction,stamp=Date.parse(saved?.recordedAt),kick=Date.parse(scheduleFor(r));if(saved&&Number.isFinite(stamp)&&Number.isFinite(kick)&&stamp<kick&&stamp<=Date.now()){const historical=node("article",undefined,"panel");historical.append(node("h3","Arşivlenmiş maç öncesi tahmin"),node("p","Kayıt: "+dateTR(stamp)+" "+hourTR(stamp)+" TSİ · Canlı tahmin değildir.","subtle"));const markets=Object.fromEntries(MARKETS.filter(m=>Number.isFinite(saved.markets?.[m])&&saved.markets[m]>=0&&saved.markets[m]<=100).map(m=>[m,saved.markets[m]]));if(Object.keys(markets).length)historical.append(metrics(Object.entries(markets).map(([m,v])=>[m,pct(v)])));const h=saved.expectedGoals?.home,a=saved.expectedGoals?.away;if([h,a].every(v=>Number.isFinite(v)&&v>=0&&v<=10)){historical.append(metrics([["Ev sahibi gol beklentisi",displayNumber(h)],["Deplasman gol beklentisi",displayNumber(a)]]),node("p","Arşiv gol beklentisinden skor senaryoları: "+topScores(h,a).map(s=>s.score).join(", "),"subtle"));}x.append(historical);}}
const views={
"Analiz":()=>{const preview=enrichedScorePreview(r,data,Date.now()),unified=preview?unifiedResearchDistribution(preview.expectedGoals):null;const probabilities=node("article",undefined,"panel analysis-panel");probabilities.append(node("h3",unified?"◉ Elo + İsabetli Şut Poisson":"◉ Model olasılıkları"));
 if(unified)probabilities.append(probabilityBars(unified.markets),node("p","Maç öncesi araştırma tahmini · kalibrasyon tamamlanmadı.","subtle"));
 const legacy=unified?node("details",undefined,"panel"):probabilities;
 if(unified){legacy.append(node("summary","Eski model · karşılaştırma"));probabilities.append(legacy);}
 if(c){legacy.append(probabilityBars(c.markets),node("p","Kalibre edilmemiş model; kazanma garantisi değildir.","subtle"));
 const meta=node("div",undefined,"panel");
 meta.append(node("h3","Tahmin altyapısı"),node("p","Mevcut model: "+(data.daily?.method||"Yöntem bilgisi yok."),"subtle"));
 if(Number.isSafeInteger(c.sample?.home)&&Number.isSafeInteger(c.sample?.away)&&c.sample.home>=0&&c.sample.away>=0)meta.append(metrics([["Ev sahibi örneklem",num(c.sample.home)],["Deplasman örneklem",num(c.sample.away)]]));
 if(typeof c.historyThrough==="string"&&/^\d{4}-\d{2}-\d{2}$/.test(c.historyThrough))meta.append(node("p","Son geçmiş maç tarihi: "+c.historyThrough,"subtle"));
 meta.append(node("p","Yeni xG, oyuncu ve gelişmiş hücum modelleri mevcut olasılıklara dahil değil.","subtle"));
 const ml=fixtureMlComparison(r,data,Date.now()),cmp=node("div",undefined,"panel");
 cmp.append(node("h3","Model karşılaştırması · Araştırma"));
 if(ml){
  cmp.append(node("p","Maç öncesinde arşivlenmiş karşılaştırma; güncel tahmin veya üretim onayı değildir. Hibrit ML = %50 Poisson + %50 CatBoost. Eğitim verisi tek kaynaklıdır; xG modeli değildir.","subtle"));
  for(const [k,label] of [["over15","1.5 Üst"],["over25","2.5 Üst"],["btts","KG Var"]]){
   cmp.append(node("h4",label),metrics([["Ana model",pct(100*ml.legacy[k])],["CatBoost",pct(100*ml.catboost[k])],["Hibrit ML",pct(100*ml.candidate[k])]]));
  }
  cmp.append(node("p","Ana kayıt: "+dateTR(ml.legacyRecordedAt)+" "+hourTR(ml.legacyRecordedAt)+" TSİ · ML kaydı: "+dateTR(ml.recordedAt)+" "+hourTR(ml.recordedAt)+" TSİ. Farklı kayıt saatleri; aynı veri girdileri kanıtlanmadı. "+num(ml.featureCount)+" değişken.","subtle"));
 }else cmp.append(node("p","Bu maç için güvenli şekilde eşleşen arşivlenmiş ML karşılaştırması bulunamadı.","subtle"));
 meta.append(cmp);
 legacy.append(meta);
 }
 else legacy.append(node("p",state?"Maç öncesi olasılıklar gizlendi.":"Model tahmini yok.","subtle"));
 const scores=preview?preview.topScores.map(y=>({score:y.score.join("–"),p:y.probability*100})):topScores(c?.expectedGoals?.home,c?.expectedGoals?.away),score=node("article",undefined,"panel score-panel");score.append(node("h3","▥ En olası skorlar"),node("strong",scores.length?scores.map(s=>s.score).join(", "):"—","score-line"),node("p",preview?"Elo + İsabetli Şut Poisson · araştırma":"Poisson model senaryoları","subtle"));
 const xr=preview?.xgResearch;
 const xv=xr?.source==="pitchapi_lightgbm_calibrated"&&xr.productionApproved===false?unifiedResearchDistribution(xr.expectedGoals):null;
 const hy=preview?.hybridResearch;
 const models=[];
 const add=(name,v,rank)=>{if(v)models.push({name,...v,scores:rank||topScores(...v.goals).map(s=>s.score+" ("+pct(s.p)+")").join(" · ")});};
 add("xG + LightGBM",xv);
 if(hy?.model==="three_model_calibrated_mixture_v1"&&hy.productionApproved===false&&Array.isArray(hy.expectedGoals)&&hy.expectedGoals.length===2&&hy.expectedGoals.every(v=>Number.isFinite(v)&&v>=0&&v<=12)&&Array.isArray(hy.result)&&hy.result.length===3&&hy.result.every(v=>Number.isFinite(v)&&v>=0&&v<=1)&&Math.abs(hy.result.reduce((a,b)=>a+b,0)-1)<1e-6&&["over15","over25","btts"].every(k=>Number.isFinite(hy.markets?.[k])&&hy.markets[k]>=0&&hy.markets[k]<=1)&&hy.markets.over25<=hy.markets.over15&&["elo","xgboost","lightgbm"].every(k=>Number.isFinite(hy.weights?.[k])&&hy.weights[k]>=0&&hy.weights[k]<=1)&&Math.abs(Object.values(hy.weights).reduce((a,b)=>a+b,0)-1)<1e-6)add("Kalibre hibrit",{goals:hy.expectedGoals,result:hy.result.map(v=>100*v),markets:{"1.5 Üst":hy.markets.over15*100,"2.5 Üst":hy.markets.over25*100,"KG Var":hy.markets.btts*100}},arr(hy.topScores).filter(s=>Array.isArray(s.score)&&s.score.length===2&&s.score.every(n=>Number.isSafeInteger(n)&&n>=0)).map(s=>s.score.join("–")+" ("+pct(s.probability*100)+")").join(" · ")||"—");
 add("Elo + Şut",unifiedResearchDistribution(preview?.expectedGoals));
 add("XGBoost",unifiedResearchDistribution(preview?.researchML?.xgboost));
 add("LightGBM",unifiedResearchDistribution(preview?.researchML?.lightgbm));
 const compare=node("article",undefined,"panel");
 compare.append(node("h3","Model karşılaştırması"),node("p",preview&&Date.now()>=Date.parse(preview.kickoff)?"Arşivlenmiş maç öncesi tahminler; canlı tahmin değildir.":"Maç öncesi araştırma tahminleri · üretim onayı yok.","subtle"));
 if(!xv)compare.append(node("p","Bu maç için xG tahmini yok.","subtle"));
 if(models.length){
 const wrap=node("div");wrap.style.cssText="display:grid;grid-template-columns:minmax(0,1.55fr) repeat(3,minmax(0,1fr));gap:0;width:100%;margin:10px 0 18px;font-size:clamp(16px,4vw,19px);line-height:1.4";
 const cell=(value,header,first)=>{const el=node(header?"span":"div",value);el.style.cssText="min-width:0;padding:12px 3px;border-bottom:1px solid rgba(128,128,128,.28);line-height:1.4;overflow-wrap:anywhere;text-align:"+(first?"left":"center")+";font-weight:"+(header||!first?"700":"600");el.style.setProperty("font-size",header?"14px":"16px","important");el.style.setProperty("font-weight",header?"700":"700","important");if(header)el.style.opacity=".9";if(!first&&!header)el.style.color="#76dcb4";return el;};
 ["Model","1.5 Üst","2.5 Üst","KG Var"].forEach((v,i)=>wrap.append(cell(v,true,i===0)));
 for(const m of models){[m.name,pct(m.markets["1.5 Üst"]),pct(m.markets["2.5 Üst"]),pct(m.markets["KG Var"])].forEach((v,i)=>wrap.append(cell(v,false,i===0)));}
 compare.append(wrap);
 for(const m of models){const detail=node("details");detail.append(node("summary",m.name+" · detay"),metrics([["Ev sahibi",displayNumber(m.goals[0])],["Deplasman",displayNumber(m.goals[1])]]),metrics([["MS 1",pct(m.result[0])],["MS X",pct(m.result[1])],["MS 2",pct(m.result[2])]]),node("p","En olası skorlar: "+m.scores,"subtle"));if(m===models[0]&&xv)detail.open=true;compare.append(detail);}
 }else compare.append(node("p","Eşleşen araştırma tahmini yok.","subtle"));
 out.append(compare);
 const more=node("details",undefined,"panel");more.open=true;more.append(node("summary","Mevcut model · ayrıntılı analiz"),probabilities,overviewPanel(r,preview),score);out.append(more);},
"Skor":()=>{
 const preview=enrichedScorePreview(r,data,Date.now()),xr=preview?.xgResearch;
 const xv=xr?.source==="pitchapi_lightgbm_calibrated"&&xr.productionApproved===false?unifiedResearchDistribution(xr.expectedGoals):null;
 const baseline=unifiedResearchDistribution(preview?.expectedGoals);
 const options=[];
 if(xv)options.push(["xG + LightGBM",xv,topScores(...xv.goals)]);
 if(baseline)options.push(["Elo + Şut",baseline,topScores(...baseline.goals)]);
 if(!baseline&&c){const h=c.expectedGoals?.home,a=c.expectedGoals?.away;if([h,a].every(v=>Number.isFinite(v)&&v>=0&&v<=10))options.push(["Bağımsız Poisson",null,topScores(h,a)]);}
 const hy=preview?.hybridResearch;
 if(hy?.model==="three_model_calibrated_mixture_v1"&&hy.productionApproved===false&&Array.isArray(hy.topScores)&&hy.topScores.length===3&&hy.topScores.every(s=>Array.isArray(s.score)&&s.score.length===2&&s.score.every(n=>Number.isSafeInteger(n)&&n>=0)&&Number.isFinite(s.probability)&&s.probability>=0&&s.probability<=1))options.push(["Kalibre hibrit",null,hy.topScores.map(s=>({score:s.score.join("–"),p:s.probability*100}))]);
 for(const [k,n] of [["xgboost","XGBoost"],["lightgbm","LightGBM"]]){const v=unifiedResearchDistribution(preview?.researchML?.[k]);if(v)options.push([n,v,topScores(...v.goals)]);}
 const box=node("article",undefined,"panel score-scenarios");
 box.append(node("h3","En olası skor senaryoları"),node("p","Araştırma modeli · üretim onayı yok.","subtle"));
 if(!xv)box.append(node("p","Bu maç için xG tahmini yok; mevcut model gösteriliyor.","subtle"));
 const content=node("div"),picker=node("div");
 picker.style.cssText="display:flex;flex-wrap:wrap;gap:8px;margin:12px 0 16px";
 let selected=0;const buttons=[];
 const render=()=>{content.replaceChildren();buttons.forEach((btn,i)=>{btn.setAttribute("aria-pressed",String(i===selected));btn.style.background=i===selected?"#76dcb4":"#17363a";btn.style.color=i===selected?"#092923":"#e8f4f2";});const choice=options[selected];if(!choice){content.append(node("p","Eşleşen araştırma tahmini yok.","subtle"));return;}
 const [name,v,s]=choice;
 const board=node("div");board.style.cssText="background:linear-gradient(145deg,#183b3e,#10262e);border:1px solid #355b59;border-radius:16px;padding:16px;margin:8px 0 14px;text-align:center";
 if(name==="Bağımsız Poisson")content.append(node("p","Bağımsız Poisson modelinin en olası 3 skor senaryosu.","subtle"));board.classList.add("score-scenario");board.append(node("p","EN OLASI SKOR","subtle"));
 if(s.length){const hero=node("strong",s[0].score,"score-value");hero.style.setProperty("font-size","max(2.8rem,6.5vw)","important");hero.style.display="block";hero.style.lineHeight="1.2";const pp=node("strong",pct(s[0].p)+" model olasılığı");pp.style.setProperty("font-size","1.15rem","important");pp.style.color="#76dcb4";board.append(hero,pp);}
 if(v)board.append(metrics([["Ev sahibi",displayNumber(v.goals[0])],["Deplasman",displayNumber(v.goals[1])]]));
 content.append(board);
 const alternatives=node("div");alternatives.style.cssText="display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px;margin-bottom:16px";
 for(const [i,y] of s.slice(1).entries()){const tile=node("div");tile.style.cssText="background:#17363a;border:1px solid #294b4b;border-radius:12px;padding:12px;text-align:center";tile.classList.add("score-scenario");const score=node("strong",y.score,"score-value"),prob=node("strong",pct(y.p));score.style.setProperty("font-size","1.8rem","important");prob.style.setProperty("font-size","1.1rem","important");prob.style.display="block";prob.style.color="#76dcb4";tile.append(node("p","Senaryo "+(i+2),"subtle"),score,prob);alternatives.append(tile);}
 content.append(alternatives);
 if(v)content.append(node("h3","Maç sonucu"),metrics([["MS 1",pct(v.result[0])],["MS X",pct(v.result[1])],["MS 2",pct(v.result[2])]]),node("h3","Gol olasılıkları"),metrics(Object.entries(v.markets).map(([k,p])=>[k,pct(p)])));
 content.append(node("p",name+" · İlk üç skor toplamı: "+pct(s.reduce((sum,y)=>sum+y.p,0))+". Diğer skorlar da mümkündür.","subtle"));};
 options.forEach(([name],i)=>{const btn=node("button",name);btn.type="button";btn.style.cssText="border:1px solid #42625e;border-radius:10px;padding:10px 12px;min-height:42px";btn.style.setProperty("font-size","1rem","important");btn.addEventListener("click",()=>{selected=i;render();});buttons.push(btn);picker.append(btn);});
 if(options.length)box.append(picker);box.append(content);render();out.append(box);
 const more=node("details",undefined,"panel");more.append(node("summary","Mevcut model · ayrıntılı analiz"),overviewPanel(r,preview));out.append(more);
},
"Oranlar":()=>{const now=Date.now(),event=eventFor(r,data,now);for(const point of [2.5,1.5]){const h=observedTotalsFor(r,data,now,point);const p=node("article",undefined,"panel");p.append(node("h3",point+" Üst · Oran geçmişi"),metrics([["İlk gözlenen",h?.first!=null?h.first.toFixed(2):"—"],["Güncel",h?.current!=null?h.current.toFixed(2):"—"],["Düşüş %",h?.dropPct!=null?displayNumber(h.dropPct)+"%":"—"]]),node("p",h?.comparableCount>=3?h.comparableCount+" aynı kaynak · medyan değişim; ilk gözlenen gerçek açılış değildir.":(h?.currentCount||0)+" güncel kaynak · değişim için en az üç aynı kaynağın iki ayrı kaydı gerekir. İlk gözlenen gerçek açılış değildir.","subtle"));out.append(p);}if(!event){out.append(node("p","Kesin eşleşen güncel oran kaydı yok.","subtle"));return;}for(const p of [1.5,2.5]){const v=arr(event.bookmakers).flatMap(b=>arr(b.lines).filter(l=>l.point===p&&fresh(l.lastUpdate,now)&&typeof l.over==="number"&&Number.isFinite(l.over)&&l.over>1).map(l=>l.over));out.append(node("p",p+" Üst: "+(v.length?v.length+" kaynak · "+Math.min(...v).toFixed(2)+"–"+Math.max(...v).toFixed(2):"Veri yok")));}const movement=movementFor(r,data,now);for(const m of movement)out.append(node("p",m.market+" · "+m.movementBookmakers+" kaynak · "+displayNumber(m.medianChangePP)+" yüzde puan"));if(!movement.length)out.append(node("p","Doğrulanmış oran hareketi yok.","subtle"));},
"İstatistik":()=>{renderHistoricalStats(out,r);const model=state?null:researchFor(r,data,Date.now());out.append(node("h3","Gol modeli karşılaştırması"));if(!model){out.append(node("p","Bütünlüğü kontrol edilmiş model raporu yok.","subtle"));return;}out.append(node("p","Aynı gol beklentisinden üretilen deneysel dağılımlar. Bağımsız tahminler veya doğrulanmış kazanma olasılıkları değildir.","subtle"));for(const [name,k] of [["1.5 Üst","over15"],["2.5 Üst","over25"],["KG Var","btts"]]){out.append(node("h3",name),metrics([["Poisson",pct(100*model.poisson?.[k])],["Dixon-Coles",pct(100*model.experimentalDixonColes?.[k])],["Monte Carlo",pct(100*model.simulation?.markets?.[k]?.probability)]]));}out.append(node("p","Dixon-Coles katsayısı sabit deneysel değerdir; Monte Carlo aynı dağılımın 20.000 örnekli sayısal kontrolüdür. Kadro ve sakatlık verileri henüz bağlı değil.","subtle"));},
"H2H":()=>out.append(h2hPanel(r)),
"Form":()=>out.append(formPanels(r)),
"İlk yarı":()=>out.append(expectationPanel(r,"İlk yarı gol beklentisi",[["Toplam ilk yarı golü","halfTimeGoals","corners"]]),historicalComparison(r,"İlk yarı · tarihsel gol ortalamaları",[["Atılan gol","halfTimeGoals","forAverage"],["Yenilen gol","halfTimeGoals","againstAverage"]]),modelPending("İlk yarı tahminleri","İY 0.5 Üst, İY 1.5 Üst, İY KG Var, İY/MS ve iki yarı KG Var modelleri doğrulanmadı.")),
"Korner / kart":()=>out.append(expectationPanel(r,"Maç geneli beklentisi",[["Korner","corners","corners"],["Sarı kart","yellowCards","yellow"],["Kırmızı kart","redCards","red"]]),historicalComparison(r,"Korner ve kart · tarihsel ortalamalar",[["Kullanılan korner","corners","forAverage"],["Verilen korner","corners","againstAverage"],["Sarı kart","yellowCards","forAverage"],["Rakip sarı kart","yellowCards","againstAverage"],["Kırmızı kart","redCards","forAverage"],["Rakip kırmızı kart","redCards","againstAverage"]]),modelPending("Korner ve kart tahmini","Bu pazarlar için doğrulanmış tahmin modeli henüz yok.")),
"Sinyaller":()=>out.append(signalPanel(null)),
"Diğer":()=>out.append(personalPanel(r),returnCalculator(),unavailablePanel("Model güvenilirliği",["Kalibrasyon","Canlı doğrulama","Örneklem"],"Doğrulanmış canlı model henüz yok."))};
const primary=["Analiz","Skor","İstatistik","Form"],more=node("details",undefined,"detail-more"),moreLabel=node("summary","Diğer analizler"),moreItems=node("div",undefined,"detail-more-items");
 more.append(moreLabel,moreItems);tabs.setAttribute("role","group");tabs.setAttribute("aria-label","Maç analiz bölümleri");
 const allButtons=[];for(const name of Object.keys(views)){const b=node("button",name);b.type="button";b.setAttribute("aria-pressed","false");b.dataset.detailTab=name;
 b.onclick=()=>{for(const t of allButtons)t.setAttribute("aria-pressed",String(t===b));moreLabel.textContent=primary.includes(name)?"Diğer analizler":name+" · Diğer analizler";more.classList.toggle("selected",!primary.includes(name));more.open=false;out.replaceChildren();views[name]();};
 allButtons.push(b);(primary.includes(name)?tabs:moreItems).append(b);}
 for(const name of primary){const b=allButtons.find(t=>t.dataset.detailTab===name);if(b)tabs.append(b);}const check=fixtureCheck(r,data,Date.now());if(check?.status==="date_difference")x.append(node("p","Tarih uyuşmazlığı: mevcut liste "+r.date+" / ESPN "+check.sourceDate+". Orijinal kayıt değiştirilmedi.","subtle"));else if(check?.status==="same_date")x.append(node("p","Fikstür tarihi ESPN ile eşleşiyor.","subtle"));else if(check)x.append(node("p","İkinci kaynakta kesin fikstür eşleşmesi yok.","subtle"));x.append(tabs,more,out);allButtons[0].click();return x;}
function archivedMatchRows(data,now){const out=new Map();for(const a of Object.values(data.prediction_archive||{})){if(!a||typeof a.match!=="string"||typeof a.league!=="string"||!/^\d{4}-\d{2}-\d{2}$/.test(a.date)||a.date>dateTR(now)||!Number.isFinite(Date.parse(a.recordedAt)))continue;out.set(key(a),{date:a.date,league:a.league,match:a.match,archivedPrediction:a,fixtureKickoff:a.fixtureEvidence?.kickoff||a.kickoff||a.fixtureKickoff||null});}return [...out.values()];}
function retainMatchRows(current,data,now){const out=new Map(current.map(r=>[key(r),r]));for(const r of rowsFor(data,now)){if(!out.has(key(r))&&prematchState(r,data,now))out.set(key(r),r);}for(const a of archivedMatchRows(data,now)){const old=out.get(key(a));out.set(key(a),old?{...old,archivedPrediction:a.archivedPrediction}:a);}return [...out.values()].sort((a,b)=>a.date.localeCompare(b.date)||String(scheduleFor(a)||a.fixtureKickoff||"").localeCompare(String(scheduleFor(b)||b.fixtureKickoff||"")));}
function archivedResult(r){const a=r.archivedPrediction;return Array.isArray(a?.result)&&a.result.length===2&&a.result.every(n=>Number.isSafeInteger(n)&&n>=0)&&Array.isArray(a.resultSources)&&a.resultSources.length>=2?a.result:null;}
function mainFixtureResearch(r,data,now){
 if(r.archivedPrediction||r.fixtureStale||!r.verifiedFixture||prematchState(r,data,now))return null;
 const schedule=data.independent_fixtures;
 if(!validIndependentReport(schedule,now))return null;
 const matches=arr(schedule.rows).filter(f=>f.league===r.league&&f.date===r.date&&f.home+" – "+f.away===r.match&&Date.parse(f.kickoff)===Date.parse(r.singleSourceSchedule?.kickoff)&&Date.parse(f.kickoff)>now&&f.state==="pre"&&f.status==="STATUS_SCHEDULED");
 return matches.length===1?expandedForecastForFixture(data.expanded_current_preview,matches[0],schedule,now):null;
}
function quickMarkets(r){const el=node("span",undefined,"quick-markets");const preview=!prematchState(r,data,Date.now())?enrichedScorePreview(r,data,Date.now()):null;const unified=preview?unifiedResearchDistribution(preview.expectedGoals):null;if(unified){const eloLabel=node("small","Elo + Şut · araştırma");eloLabel.style.gridColumn="1 / -1";el.append(eloLabel);for(const m of MARKETS){const tile=node("span");tile.append(node("small",m),node("strong",pct(unified.markets[m])));el.append(tile);}const f=mainFixtureResearch(r,data,Date.now());const base=r.candidate&&!r.confirmed?r.candidate.markets:null;for(const [label,values] of [["Mevcut model",base],["Dixon–Coles · araştırma",f?.dixonColes]]){if(!values||!MARKETS.every(m=>Number.isFinite(values[m])&&values[m]>=0&&values[m]<=100))continue;const modelLabel=node("small",label);modelLabel.style.gridColumn="1 / -1";el.append(modelLabel);for(const m of MARKETS){const tile=node("span");tile.append(node("small",m),node("strong",pct(values[m])));el.append(tile);}}}else if(mainFixtureResearch(r,data,Date.now())){const f=mainFixtureResearch(r,data,Date.now());for(const m of MARKETS){const tile=node("span");tile.append(node("small",m),node("strong",pct(f.dixonColes[m])));el.append(tile);}el.append(node("small","Dixon–Coles · araştırma"));}else if(r.archivedPrediction){const a=r.archivedPrediction,score=archivedResult(r);for(const m of MARKETS){const v=a.markets?.[m];if(!Number.isFinite(v))continue;const tile=node("span");tile.append(node("small",m),node("strong",pct(v)));if(score){const hit=m==="KG Var"?score.every(n=>n>0):score[0]+score[1]>(m==="1.5 Üst"?1.5:2.5);tile.append(node("small",hit?"✓ Gerçekleşti":"✗ Gerçekleşmedi"));tile.style.color=hit?"#58d68d":"#f28b91";}el.append(tile);}if(!el.children.length)el.append(node("span","Arşiv tahmini yok"));}else if(prematchState(r,data,Date.now())){el.append(node("span","Maç öncesi olasılıklar arşivde bulunamadı"));}else if(r.candidate&&!r.confirmed){for(const m of MARKETS){const p=pct(r.candidate.markets?.[m]);const tile=node("span");const track=node("span",undefined,"quick-track"),fill=node("span",undefined,"quick-fill");const v=r.candidate.markets?.[m];fill.style.width=(Number.isFinite(v)&&v>=0&&v<=100?v:0)+"%";track.append(fill);tile.append(node("small",m),node("strong",p),track);el.append(tile);}}else el.append(node("span","Model yüzdesi yok"));return el;}
function filterableMatchRows(){return by("fixture-mode").value==="all"?[...rows,...(extraFixtureRows(data,Date.now())||[])]:rows;}
function calendarDates(rows,now){return [...new Set([...rows.map(r=>r.date),...Array.from({length:7},(_,i)=>dateTR(now+i*86400000))])].sort();}
function renderDateRail(){const rail=by("date-rail"),selected=by("date-filter").value;rail.replaceChildren();const dates=calendarDates(filterableMatchRows(),Date.now());for(const d of ["",...dates]){const b=node("button",undefined,"date-chip");b.type="button";b.setAttribute("aria-pressed",String(d===selected));if(d){const t=new Date(d+"T12:00:00+03:00");b.append(node("small",d===dateTR(Date.now())?"BUGÜN":d===dateTR(Date.now()+86400000)?"YARIN":new Intl.DateTimeFormat("tr-TR",{weekday:"short",timeZone:"Europe/Istanbul"}).format(t)),node("strong",new Intl.DateTimeFormat("tr-TR",{day:"numeric",month:"short",timeZone:"Europe/Istanbul"}).format(t)));}else b.append(node("small","FİKSTÜR"),node("strong","Tümü"));b.onclick=()=>{by("date-filter").value=d;renderList();};rail.append(b);}}
function validatedExtraFixtureContext(data,now){
 const h=data.extra_historical_metric_coverage,r=data.extra_fixture_context;
 const valid=t=>Number.isFinite(Date.parse(t))&&Date.parse(t)<=now&&now-Date.parse(t)<=86400000;
 if(h?.version!=="7.09"||r?.version!=="7.11"||h.source!=="football-data.co.uk"||h.mode!=="historical_metric_coverage_only"||r.mode!=="descriptive_fixture_context"||JSON.stringify(r.sources)!==JSON.stringify(["ESPN","football-data.co.uk"])||h.predictionsEnabled!==false||r.predictionsEnabled!==false||h.decision!=="PAS"||r.decision!=="PAS"||!valid(h.updatedAt)||!valid(r.updatedAt)||Date.parse(r.updatedAt)<Date.parse(h.updatedAt)||r.historyUpdatedAt!==h.updatedAt||h.cutoffExclusive!==dateTR(now)||r.cutoffExclusive!==h.cutoffExclusive)return null;
 const allowed={"sco.1":"İskoçya Premiership","bel.1":"Belçika Pro League","ger.2":"Almanya 2. Bundesliga","esp.2":"İspanya Segunda División","ita.2":"İtalya Serie B","fra.2":"Fransa Ligue 2"};
 if(!Array.isArray(r.groups)||!Array.isArray(h.groups)||r.groups.length!==6||h.groups.length!==6||new Set(r.groups.map(g=>g?.league)).size!==6||new Set(h.groups.map(g=>g?.league)).size!==6)return null;
 let total=0,matched=0;const out=[];
 for(const g of r.groups){
   const hg=h.groups.find(x=>x.league===g.league),ts=hg?.teamStatistics;
   if(!Object.hasOwn(allowed,g.league)||g.leagueName!==allowed[g.league]||hg?.leagueName!==g.leagueName||ts?.cutoffExclusive!==h.cutoffExclusive||!Array.isArray(ts.teams)||!Array.isArray(g.rows)||!Array.isArray(g.errors))return null;
   const ids=new Set();
   for(const x of g.rows){
     if(typeof x.eventId!=="string"||!/^\d+$/.test(x.eventId)||ids.has(x.eventId)||typeof x.home!=="string"||typeof x.away!=="string"||!x.home.trim()||!x.away.trim()||x.home===x.away||!Number.isFinite(Date.parse(x.kickoff))||Date.parse(x.kickoff)<=Date.parse(r.updatedAt))return null;
     ids.add(x.eventId);total++;
     if(x.status==="matched"){
       const teams=[x.homeStatistics,x.awayStatistics];
       if(teams.some(t=>!t||typeof t.team!=="string"||!Number.isInteger(t.recent?.sample)||t.recent.sample<1||t.recent.sample>10||ts.teams.filter(z=>z.team===t.team&&JSON.stringify(z)===JSON.stringify(t)).length!==1)||teams[0].team===teams[1].team)return null;
       matched++;
     }else if(x.status!=="unresolved_team_identity_or_history"||x.homeStatistics!==null||x.awayStatistics!==null)return null;
     out.push({...x,league:g.leagueName,date:dateTR(x.kickoff),match:x.home+" – "+x.away,lastKnown:{kickoff:x.kickoff}});
   }
 }
 if(r.fixtureCount!==total||r.matchedCount!==matched||r.unmatchedCount!==total-matched)return null;
 return out.sort((a,b)=>Date.parse(a.kickoff)-Date.parse(b.kickoff));
}
function extraFixtureRows(data,now){
 const context=extraContextRows(data,now);
 const report=data.football_coverage_pilot;
 const allowed={"uefa.champions":"UEFA Şampiyonlar Ligi","uefa.europa":"UEFA Avrupa Ligi","uefa.europa.conf":"UEFA Konferans Ligi","sco.1":"İskoçya Premiership","bel.1":"Belçika Pro League","aut.1":"Avusturya Bundesliga","sui.1":"İsviçre Süper Lig","den.1":"Danimarka Superliga","nor.1":"Norveç Eliteserien","swe.1":"İsveç Allsvenskan","bra.1":"Brezilya Serie A","arg.1":"Arjantin Primera División","usa.1":"ABD MLS","mex.1":"Meksika Liga MX","ksa.1":"Suudi Arabistan Pro League","jpn.1":"Japonya J1 League","kor.1":"Güney Kore K League 1","aus.1":"Avustralya A-League"};
 if(report?.version!=="5.08"||report.source!=="ESPN"||report.mode!=="fixture_discovery_only"||report.predictionsEnabled!==false||!Number.isFinite(Date.parse(report.updatedAt))||Date.parse(report.updatedAt)>now||now-Date.parse(report.updatedAt)>86400000||!Array.isArray(report.groups))return context;
 const out=new Map((context||[]).map(r=>[r.eventId,r]));
 for(const g of report.groups){
 if(!Object.hasOwn(allowed,g.league)||allowed[g.league]!==g.leagueName||!Array.isArray(g.rows))continue;
 for(const x of g.rows){
 if(typeof x.eventId!=="string"||!/^\d+$/.test(x.eventId)||out.has(x.eventId)||x.state!=="pre"||x.status!=="STATUS_SCHEDULED"||typeof x.home!=="string"||typeof x.away!=="string"||!x.home.trim()||!x.away.trim()||x.home===x.away||!Number.isFinite(Date.parse(x.kickoff))||dateTR(x.kickoff)!==x.date||x.date<dateTR(now))continue;
 if(x.retainedOnSourceError===true&&(!Number.isFinite(Date.parse(x.lastVerifiedAt))||Date.parse(x.lastVerifiedAt)>now||now-Date.parse(x.lastVerifiedAt)>172800000))continue;
 out.set(x.eventId,{eventId:x.eventId,home:x.home,away:x.away,kickoff:x.kickoff,league:g.leagueName,date:x.date,match:x.home+" – "+x.away,lastKnown:{kickoff:x.kickoff},retainedOnSourceError:x.retainedOnSourceError===true,lastVerifiedAt:x.lastVerifiedAt||report.updatedAt,status:"schedule_only",homeStatistics:null,awayStatistics:null});
 }
 }
 return [...out.values()].sort((a,b)=>Date.parse(a.kickoff)-Date.parse(b.kickoff));
}
function extraContextRows(data,now){
 const validated=validatedExtraFixtureContext(data,now);
 if(validated!==null)return validated;
 const r=data.extra_fixture_context;
 if(r?.version!=="7.11"||r.mode!=="descriptive_fixture_context"||r.predictionsEnabled!==false||r.decision!=="PAS"||JSON.stringify(r.sources)!==JSON.stringify(["ESPN","football-data.co.uk"])||!Number.isFinite(Date.parse(r.updatedAt))||Date.parse(r.updatedAt)>now||now-Date.parse(r.updatedAt)>86400000||!Array.isArray(r.groups))return null;
 const allowed={"sco.1":"İskoçya Premiership","bel.1":"Belçika Pro League","ger.2":"Almanya 2. Bundesliga","esp.2":"İspanya Segunda División","ita.2":"İtalya Serie B","fra.2":"Fransa Ligue 2"};
 const out=[],seen=new Set();
 for(const g of r.groups){
 if(!Object.hasOwn(allowed,g.league)||g.leagueName!==allowed[g.league]||!Array.isArray(g.rows))continue;
 for(const x of g.rows){
 if(typeof x.eventId!=="string"||!/^\d+$/.test(x.eventId)||seen.has(x.eventId)||typeof x.home!=="string"||typeof x.away!=="string"||!x.home.trim()||!x.away.trim()||x.home===x.away||!Number.isFinite(Date.parse(x.kickoff))||Date.parse(x.kickoff)<=Date.parse(r.updatedAt)||dateTR(x.kickoff)<dateTR(now))continue;
 seen.add(x.eventId);
 out.push({eventId:x.eventId,home:x.home,away:x.away,kickoff:x.kickoff,league:g.leagueName,date:dateTR(x.kickoff),match:x.home+" – "+x.away,lastKnown:{kickoff:x.kickoff},status:"schedule_only",homeStatistics:null,awayStatistics:null});
 }
 }
 return out.sort((a,b)=>Date.parse(a.kickoff)-Date.parse(b.kickoff));
}
function renderExtraFixturePanel(box){
 const panel=node("details",undefined,"panel extra-fixture-panel");
 const outerHead=node("summary","Diğer Ligler","extra-leagues-title");panel.append(outerHead);panel.open=extraLeaguesOpen||Boolean(by("search").value.trim())||Boolean(by("league-filter").value);outerHead.onclick=()=>{extraLeaguesOpen=!panel.open;};
 const all=extraFixtureRows(data,Date.now());
 if(all===null){panel.append(node("p","Eşleşen güncel ek lig raporları henüz yayımlanmadı veya doğrulanamadı.","subtle"));box.append(panel);return;}
 const filtered=filterRows(all,by("search").value,by("date-filter").value,by("league-filter").value,by("time-filter").value);
 outerHead.textContent="Diğer Ligler · "+groupMatchesByLeague(filtered).length+" lig · "+filtered.length+" maç";
 panel.append(node("p","Geçmiş maç istatistikleri · Tahmin ve canlı oran değildir.","subtle"));
 for(const [league,matches] of groupMatchesByLeague(filtered)){
   const group=node("details",undefined,"match-league-group extra-league-group"),head=node("summary",undefined,"match-league-header"),body=node("div",undefined,"match-league-body stack");
   head.append(node("span",LEAGUE_FLAGS[league]||"⚽","league-flag"),node("strong",league,"league-name"),node("span",matches.length+" maç","league-match-count"),node("span","⌄","league-chevron"));group.append(head,body);group.open=Boolean(by("search").value.trim())||by("league-filter").value===league||leagueOpenState.get(league)===true;head.onclick=()=>leagueOpenState.set(league,!group.open);
 for(const r of matches){
   const wrapper=node("article",undefined,"match-card");
   const summary=node("div",undefined,"match-open");
   const scheduleMatches=arr(data.independent_fixtures?.rows).filter(f=>f.eventId===r.eventId&&f.home===r.home&&f.away===r.away&&Date.parse(f.kickoff)===Date.parse(r.kickoff));
   const experimental=scheduleMatches.length===1?expandedForecastForFixture(data.expanded_current_preview,scheduleMatches[0],data.independent_fixtures,Date.now()):null;
   summary.append(node("span","⚽ "+r.league,"match-meta"),teamTitle(r.match,r.league),node("span",r.date+" · "+hourTR(r.kickoff)+" TSİ · ESPN","match-time"),node("span",experimental?"Deneysel tahmin · doğrulanmamış":"Tahmin verisi yok","match-summary-label"));
   if(experimental){
     const markets=node("span",undefined,"quick-markets");
     for(const [market,label] of [["1.5 Üst","Poisson"],["2.5 Üst","Dixon–Coles"]]){
       const value=node("span");value.append(node("small",market+" "+label),node("strong",pct(experimental.poisson[market])+" / "+pct(experimental.dixonColes[market])));markets.append(value);
     }
     summary.append(markets);
   }else summary.append(node("span","Model yüzdesi yok","quick-markets"));
   summary.append(node("span","2.5 Üst oran aralığı: —","odds-summary"));
   if(r.retainedOnSourceError)summary.append(node("span","Kaynak kesintisi · Son doğrulanan fikstür","subtle"));
   wrapper.append(summary);
   const card=node("details",undefined,"panel extra-fixture-card");
   card.append(node("summary","Maç istatistikleri"),node("p",r.league+" · "+r.date+" · "+hourTR(r.kickoff)+" TSİ","subtle"));
   if(experimental){
     card.append(node("h3","Deneysel Poisson / Dixon–Coles"));
     card.append(node("p","Tek ESPN geçmiş kaynağı; sonuçlar bağımsız doğrulanmadı. Kalibre edilmemiştir, bahis/kupon önerisi değildir.","subtle"));
     for(const market of ["1.5 Üst","2.5 Üst","KG Var"]){
       card.append(node("p",market+" · Poisson "+pct(experimental.poisson[market])+" · Dixon–Coles "+pct(experimental.dixonColes[market]),"subtle"));
     }
     card.append(node("p","Örneklem: ev sahibi "+experimental.sample.home+" · deplasman "+experimental.sample.away+" · lig geçmişi "+experimental.trainingMatches+" maç"+(experimental.rhoFitted?" · Dixon–Coles parametresi tahmin edildi":" · Dixon–Coles düzeltmesi için örneklem yetersiz"),"subtle"));
   }
   if(r.status!=="matched"&&!experimental){card.append(node("p","Takım eşleşmesi veya geçmiş verisi eksik.","subtle"));}
   else for(const [team,stat,venue] of [[r.home,r.homeStatistics,"home"],[r.away,r.awayStatistics,"away"]]){
     card.append(node("h3",team));
     for(const [scope,label] of [["recent","Son lig maçları"],[venue,venue==="home"?"İç saha":"Deplasman"]]){
       const s=stat?.[scope];if(!Number.isInteger(s?.sample)||s.sample<0||s.sample>10)continue;
       card.append(node("p",label+" · "+s.sample+" maç","subtle"));
       for(const [k,title] of [["goals","Gol"],["corners","Korner"],["yellowCards","Sarı kart"],["redCards","Kırmızı kart"],["shots","Şut"],["shotsOnTarget","İsabetli şut"],["halfTimeGoals","İlk yarı gol"],["secondHalfGoals","İkinci yarı gol"]]){
         const m=s.metrics?.[k];const ok=Number.isInteger(m?.sample)&&m.sample>0&&m.sample<=s.sample;
         const fmt=v=>ok&&typeof v==="number"&&Number.isFinite(v)&&v>=0?displayNumber(v):"—";
         card.append(node("p",title+" · "+(ok?m.sample:0)+" kayıt · Takım / rakip: "+fmt(m?.forAverage)+" / "+fmt(m?.againstAverage),"subtle"));
       }
     }
   }
   wrapper.append(card);body.append(wrapper);
 }group.append(body);panel.append(group);
 }
 if(!filtered.length)panel.append(node("p","Bu filtreye uygun ek lig maçı yok.","subtle"));
 box.append(panel);
}
let extraLeaguesOpen=false;
const leagueOpenState=new Map();
const LEAGUE_FLAGS={"Türkiye Süper Lig":"🇹🇷","İngiltere Premier Lig":"🏴","İngiltere Championship":"🏴","Almanya Bundesliga":"🇩🇪","İspanya La Liga":"🇪🇸","İtalya Serie A":"🇮🇹","Fransa Ligue 1":"🇫🇷","Hollanda Eredivisie":"🇳🇱","Portekiz Primeira Liga":"🇵🇹","Belçika Pro League":"🇧🇪","İskoçya Premiership":"🏴","Almanya 2. Bundesliga":"🇩🇪","İspanya Segunda División":"🇪🇸","İtalya Serie B":"🇮🇹","Fransa Ligue 2":"🇫🇷"};
function renderLeagueRail(){
 const rail=by("league-rail");if(!rail)return;rail.replaceChildren();
 const filter=by("league-filter"),selected=filter.value;
 for(const option of Array.from(filter.options)){
  const value=option.value,b=node("button",value?(LEAGUE_FLAGS[value]||"⚽")+" "+value.replace(/^Türkiye |^İngiltere |^İspanya |^Almanya |^İtalya |^Fransa |^Hollanda |^Portekiz /,""):"Tümü");
  b.type="button";b.setAttribute("aria-pressed",String(value===selected));b.onclick=()=>{filter.value=value;renderList();};rail.append(b);
 }
}
function matchTitleWithForm(r){
 const title=teamTitle(r.match,r.league),f=historyForm(r);if(!f)return title;
 for(const [i,team] of Array.from(title.querySelectorAll(".team-name")).entries()){
  const side=i?f.away:f.home,records=arr(side?.rows).filter(x=>x&&typeof x.date==="string"&&x.date<r.date&&["W","D","L"].includes(x.result)).slice(0,5);
  if(!records.length)continue;
  const strip=node("span",undefined,"match-form-preview");strip.setAttribute("aria-label","Kayıtlı son lig maçları");for(const x of records)strip.append(resultChip(x.result));team.append(strip);
 }
 return title;
}
function renderList(){
 renderDateRail();renderLeagueRail();const result=filterRows(rows,by("search").value,by("date-filter").value,by("league-filter").value,by("time-filter").value),box=by("match-list");
 const groups=groupMatchesByLeague(result);const total=filterRows(filterableMatchRows(),by("search").value,by("date-filter").value,by("league-filter").value,by("time-filter").value).length;by("match-count").textContent=total+" maç";box.replaceChildren();
 if(groups.length){box.append(node("h3",(by("date-filter").value===dateTR(Date.now())?"Bugünkü maçlar":by("date-filter").value?"Seçilen gün":"Fikstür")+" ("+total+")","league-list-count"));}
 for(const [league,matches] of groups){
 const group=node("details",undefined,"match-league-group"),head=node("summary",undefined,"match-league-header"),body=node("div",undefined,"match-league-body stack");
 group.dataset.league=league;head.append(node("span",LEAGUE_FLAGS[league]||"⚽","league-flag"),node("strong",league,"league-name"),node("span",matches.length+" maç","league-match-count"),node("span","⌄","league-chevron"));group.append(head,body);
 const forced=groups.length===1||Boolean(by("search").value.trim())||Boolean(by("league-filter").value);
 group.open=forced||(leagueOpenState.has(league)?leagueOpenState.get(league)===true:groups[0]?.[0]===league);
 head.addEventListener("click",()=>leagueOpenState.set(league,!group.open));
 for(const r of matches){const card=node("article",undefined,"match-card"),s=node("button",undefined,"match-open");s.type="button";s.append(node("span","⚽ "+r.league+(r.confirmed?(r.event?" · İki kaynak":" · Son eşleşme"):r.fixtureCheck?.status==="date_difference"?" · Tarih farkı":""),"match-meta"),matchTitleWithForm(r),node("span",r.date+" · "+timeLabel(r),"match-time"),node("span",archivedResult(r)?"Bitti · "+archivedResult(r).join(" – "):r.archivedPrediction?"Arşiv · "+(prematchState(r,data,Date.now())?"Skor bekleniyor":"Maç öncesi kayıt"):r.confirmed?"Fikstür doğrulaması":prematchState(r,data,Date.now())?"Başlangıç geçti · skor bekleniyor":enrichedScorePreview(r,data,Date.now())||mainFixtureResearch(r,data,Date.now())?"Deneysel tahmin · kalibre edilmedi":r.candidate?"Maç öncesi model • Kalibre edilmedi":"Tahmin verisi yok","match-summary-label"),quickMarkets(r),node("span","2.5 Üst oran aralığı: "+oddsRange(r.event,2.5,Date.now()),"odds-summary"));card.append(s);s.onclick=()=>showDetail(r);body.append(card);}
 box.append(group);}
 if(!total)box.append(node("p",by("date-filter").value>=dateTR(Date.now())&&!filterableMatchRows().some(r=>r.date===by("date-filter").value)?"Bu tarih için doğrulanmış fikstür henüz yayımlanmadı; maç olmadığı anlamına gelmez.":rows.length?"Filtreye uygun maç bulunamadı.":by("fixture-mode").value==="confirmed"?"Güncel çift kaynaklı saat kaydı yok. Genel listeyi seçebilirsin.":by("fixture-mode").value==="last-confirmed"?"Son 24 saatte eşleşen ileri tarihli fikstür yok.":"Doğrulanmış ileri saatli maç yok. Tarihi belirsiz kayıtlar gizlendi.","subtle"));if(by("fixture-mode").value==="all")renderExtraFixturePanel(box);}
function options(id,values,label){const e=by(id),old=e.value;e.replaceChildren(node("option",label));e.firstChild.value="";for(const v of values){const o=node("option",v);o.value=v;e.append(o);}if(values.includes(old))e.value=old;}
function panel(root,title,body){const p=node("article",undefined,"panel");p.append(node("h3",title));for(const el of body)p.append(el);root.append(p);}
function renderRadar(now=Date.now()){
 const radar=by("scoreboard-summary");radar.replaceChildren();
 const live=data.live_analysis_quality, recent=liveRows(live,now), previousLive=lastLiveRows(live,now);
 panel(radar,"ESPN · periyodik maç istatistikleri",[node("p",Number.isFinite(Date.parse(live?.updatedAt))?"Son sorgu: "+dateTR(live.updatedAt)+" "+hourTR(live.updatedAt)+" TSİ":"Henüz yayımlanmış sorgu yok.","subtle"),node("p","GitHub yenileme hedefi 5 dakika; gerçek aralık değişebilir. Yeni gözlemler 120 saniye ile sınırlıdır. Kaynağın gerçek zamanlı güncelliği doğrulanmadı.","subtle")]);
 if(!recent.length)radar.append(signalPanel(null),node("p","Gösterilebilir yeni maç gözlemi yok. Bu, devam eden maç olmadığı anlamına gelmez.","subtle"));
 for(const r of recent){const o=r.observation;panel(radar,r.home+" – "+r.away,[node("p",o.score.join(" – ")+" · "+o.clock),metrics([["Korner",o.metrics.corners.join(" – ")],["Şut",o.metrics.shots.join(" – ")],["İsabetli şut",o.metrics.shotsOnTarget.join(" – ")],["Sarı kart",o.metrics.yellowCards.join(" – ")],["Kırmızı kart",o.metrics.redCards.join(" – ")],["Topa sahip olma",o.metrics.possession.join(" – ")+" %"]]),node("p","Alım: "+hourTR(r.receivedAt)+" TSİ · Gözlem, tahmin değil.","subtle"),signalPanel(r)]);}
 if(previousLive.length){
   panel(radar,"Son bilinen maç gözlemleri — canlı değil",[node("p","Önceki sorguda alınmış eski gözlemler. Maçın şu anki durumu doğrulanmadı; sinyal üretilmez.","subtle")]);
   for(const r of previousLive){const o=r.observation;panel(radar,r.home+" – "+r.away,[node("p","Eski skor: "+o.score.join(" – ")+" · "+o.clock),node("p","Alım: "+hourTR(r.receivedAt)+" TSİ · Güncel değil","subtle"),metrics([["Korner",o.metrics.corners.join(" – ")],["Şut",o.metrics.shots.join(" – ")],["İsabetli şut",o.metrics.shotsOnTarget.join(" – ")]])]);}
 }
 const board=data.scoreboard_snapshot;
 if(board?.version==="4.90"&&board.mode==="scoreboard_snapshot"&&board.realTime===false&&Array.isArray(board.groups)){
   const isCurrent=bound(data,"scoreboard_snapshot",now)&&board.date===dateTR(now);
   panel(radar,isCurrent?"Son skor görüntüsü":"Eski skor görüntüsü — canlı değil",[node("p",board.date+" · "+(Number.isFinite(Date.parse(board.updatedAt))?hourTR(board.updatedAt):"—")+" TSİ · ESPN"),node("p",num(board.loadedLeagues)+" / 9 lig yanıt verdi. "+num(board.eventCount)+" maç kaydı.","subtle")]);
   if(isCurrent){for(const group of board.groups){if(group.error||!Array.isArray(group.rows))continue;for(const r of group.rows){if(r.state!=="in"&&r.state!=="post")continue;const score=Array.isArray(r.score)&&r.score.length===2?r.score.join(" – "):"Skor yok";panel(radar,r.home+" – "+r.away,[node("p",score),node("p",group.leagueName+" · "+(r.state==="in"?"Görüntü alındığında sürüyordu":"Kaynakta sona ermiş / durmuş")+(r.clock?" · "+r.clock:""),"subtle")]);}}if(board.inProgress===0)radar.append(node("p","Son görüntüde devam eden maç yok. Bu, şu anda maç olmadığı anlamına gelmez.","subtle"));}
 }else radar.append(node("p","Skor görüntüsü henüz yayımlanmadı.","subtle"));

}
function render(){loadedAt=Date.now();rows=by("fixture-mode").value==="confirmed"?confirmedRows(data,loadedAt):by("fixture-mode").value==="last-confirmed"?confirmedRows(data,loadedAt,true):verifiedFixtureRows(data,loadedAt);rows=retainMatchRows(rows,data,loadedAt).filter(r=>r.date>=dateTR(loadedAt));const continuity=continuitySummary(data,loadedAt);const current=["daily","matching","odds","prospective_validation","data_quality","unified_decision"].every(k=>bound(data,k,loadedAt))&&data.data_quality?.qualityGate==="PASS"&&Array.isArray(data.odds?.errors)&&data.odds.errors.length===0&&(!data.odds_continuity||continuity.current);if(opened!==null){const found=rows.find(r=>key(r)===opened);if(found)showDetail(found,false);else closeDetail();}const conn=by("connection");conn.className="status "+(current?"fresh":"stale");conn.textContent=continuity.mode==="fallback"?"Yedek mod · Oran kaynağı kısıtlı":current?"Güncel rapor · Araştırma modu":"Son yayımlanan veri · Güncellik doğrulanmadı";const labels={daily:"Maç listesi",matching:"Maç eşleştirme",odds:"Oranlar",prospective_validation:"Model doğrulaması",data_quality:"Veri kalitesi",unified_decision:"Karar raporu",snapshot_integrity:"Veri bütünlüğü"};const problems=[];for(const k of Object.keys(labels)){const report=data[k];if(!report){problems.push(labels[k]+": rapor yok");continue;}const ts=Date.parse(report.updatedAt);if(!Number.isFinite(ts)||ts>loadedAt){problems.push(labels[k]+": geçersiz zaman");continue;}if(!fresh(report.updatedAt,loadedAt)){problems.push(labels[k]+": "+Math.floor((loadedAt-ts)/60000)+" dk önce");continue;}if(k!=="snapshot_integrity"&&!bound(data,k,loadedAt))problems.push(labels[k]+": bütünlük doğrulanmadı");}if(data.data_quality?.qualityGate!=="PASS")problems.push("Veri kalite kontrolü geçilmedi");if(data.snapshot_integrity?.status!=="PASS"||!Array.isArray(data.snapshot_integrity?.errors)||data.snapshot_integrity.errors.length)problems.push("Bütünlük raporu onaylı değil");const diagnostic=node("details",undefined,"panel");diagnostic.append(node("summary","Veri durumu ve PAS açıklaması"));diagnostic.append(node("p","Veri güncelliği ile modelin araştırma kararı ayrı kontrollerdir.","subtle"));const published=data.daily?.updatedAt;if(Number.isFinite(Date.parse(published))&&Date.parse(published)<=loadedAt)diagnostic.append(node("p","Son maç listesi yayını: "+dateTR(published)+" "+hourTR(published)+" TSİ · Güncel rapor sınırı 30 dakika.","subtle"));diagnostic.append(node("p","Ana raporlar planlı toplu çalıştırmalarla yayımlanır; ekrandan yenileme yalnızca yayımlanmış raporları okur.","subtle"));for(const problem of problems)diagnostic.append(node("p",problem,"subtle"));if(!problems.length)diagnostic.append(node("p","Güncellik ve bütünlük kontrolleri geçti.","subtle"));const validation=data.prospective_validation;diagnostic.append(node("p","Model sonucu: "+num(validation?.tested)+" / "+num(validation?.minimumMatches)+" · araştırma verisi","subtle"));diagnostic.append(node("p","PAS: Onaylı model ve yeterli kanıt bulunmadan otomatik seçim yayımlanmaz.","subtle"));const previous=by("data-status-details");if(previous)previous.remove();diagnostic.id="data-status-details";by("data-status-slot").append(diagnostic);options("date-filter",calendarDates(filterableMatchRows(),loadedAt),"Tüm tarihler");options("league-filter",[...new Set(filterableMatchRows().map(x=>x.league))].sort((a,b)=>a.localeCompare(b,"tr")),"Tüm ligler");renderList();
 const failed=[];
 const section=(name,id,fn)=>{try{fn();}catch(error){failed.push(name);console.error("Report section failed:",name,error);by(id).replaceChildren(node("p",name+" · Rapor görüntülenemedi; diğer bölümler bağımsız çalışır.","subtle"));}};
 section("Kuponlar","coupon-summary",renderCoupons);
 section("Performans","performance-summary",renderPerformance);
 try{renderRadar(loadedAt);}catch(error){failed.push("Canlı radar");console.error("Radar render failed",error);}
 if(failed.length){conn.className="status stale";conn.textContent="Rapor hatası: "+failed.join(", ");}
 const s=by("settings-summary");s.replaceChildren(node("p","Son bildirilen API kredisi: "+num(data.odds?.remainingCredits)),node("p","Bütünlük: "+(current?"PASS":"Güncel doğrulama yok")),node("p","Ücretsiz araştırma • Türkiye dışı oran kaynakları","subtle"));
}
function renderPerformance(){
 const root=by("performance-summary");const technicalWasOpen=root.querySelector("#performance-technical")?.open===true;root.replaceChildren();const cont=continuitySummary(data,loadedAt);const contBody=[node("p",cont.mode==="normal"?"Normal mod · Güncel oran kaynağı doğrulandı.":cont.mode==="fallback"?"Yedek mod · Güncel oran kaynağı kısıtlı.":"Çalışma modu doğrulanmadı; güncel durum gösterilmiyor.","subtle"),metrics([["Canlı kredi",num(cont.balance)],["Son geçerli arşiv maçı",num(cont.lastGoodCount)]]),node("p",cont.lastGoodAt?"Son geçerli oran arşivi: "+dateTR(cont.lastGoodAt)+" "+hourTR(cont.lastGoodAt)+" TSİ · Arşiv güncel fiyat değildir.":"Son geçerli arşiv kaydı doğrulanmadı.","subtle"),node("p","Bağımsız fikstür, sonuç ve model süreçleri kendi kaynakları erişilebilir olduğu sürece devam edebilir. Model onayı ayrı bir koşuldur.","subtle")];panel(root,"API sürekliliği · çalışma modu",contBody);const coverage=marketCoverageSummary(data,loadedAt);if(coverage){const body=[node("p","Oran kaydı: "+dateTR(coverage.snapshotAt)+" "+hourTR(coverage.snapshotAt)+" TSİ · "+num(coverage.archivedEvents)+" arşiv maçı. "+(coverage.current?"Güncel kaynak bağı doğrulandı.":"Güncellik veya kaynak bağı doğrulanmadı; mevcut oran kapsamı gösterilmiyor."),"subtle")];for(const point of [1.5,2.5]){const m=coverage.markets[point];body.push(node("h3",point+" gol çizgisi"),metrics([["Arşivde en az 1 kaynak",num(m.observed)],["Arşivde en az 3 kaynak",num(m.threeBooks)],["Güncel ≥3 kaynak",num(m.currentThree)]]));}body.push(node("p","KG Var/Yok: mevcut totals sorgusunun kapsamında değil. Arşivdeki sayılar tahmin doğruluğu veya bahis miktarı değildir.","subtle"));panel(root,"Oran kaynağı · kapsam ve güncellik",body);}else panel(root,"Oran kaynağı · kapsam ve güncellik",[node("p","Geçerli oran arşivi bulunamadı; kapsam gösterilmiyor.","subtle")]);const extraCov=extraMarketCoverage(data,loadedAt);const extraBody=[node("p",({not_published:"Henüz ek oran raporu yayımlanmadı.",invalid:"Ek oran raporu doğrulanamadı.",source_error:"Son denemede kaynak hatası.",quota_guard:"Son denemede kota koruması nedeniyle ek sorgu ertelendi.",no_eligible_events:"Son denemede uygun maç bulunmadı.",observed:"Son ek oran araştırması kaydedildi.",not_checked:"Ek sorgu durumu doğrulanmadı."})[extraCov.status]+(extraCov.updatedAt?" · "+dateTR(extraCov.updatedAt)+" "+hourTR(extraCov.updatedAt)+" TSİ.":""),"subtle")];if(extraCov.markets){extraBody.push(metrics([["Son ücretli sorgu",num(extraCov.attempts)]]));for(const [k,label] of [["over15","1.5 Üst/Alt"],["btts","KG Var/Yok"]]){const m=extraCov.markets[k];extraBody.push(node("h3",label),metrics([["Son raporda ≥1 kaynak",num(m.observed)],["Son raporda ≥3 kaynak",num(m.threeBooks)],["Güncel ≥3 kaynak",num(m.currentThree)]]));}if(!extraCov.current)extraBody.push(node("p","Güncel kaynak bağı yok; sayılar yalnızca son rapora aittir.","subtle"));}extraBody.push(node("p","Araştırma verisi; tahmin onayı veya bahis miktarı değildir.","subtle"));panel(root,"Ek oran araştırması · 1.5 ve KG",extraBody);const mainMl=mlResearchSummary(data.main_ml_prospective_ledger,data.main_ml_frozen_manifest,loadedAt,"main");if(mainMl){const body=[metrics([["Kayıt",num(mainMl.recorded)],["Sonuç",num(mainMl.settled)],["Bekleyen",num(mainMl.pending)]]),metrics([["Karantina",num(mainMl.quarantined)],["Maç günü",num(mainMl.days)],["Hedef","500 / 30 gün"]]),node("p","Ana 9 lig · 119 değişken · 2.848 eğitim maçı · %50 Poisson / %50 CatBoost. Model onaylı değil; maç kartları değişmedi. Son kanıt: "+dateTR(mainMl.lastEvidenceAt)+" "+hourTR(mainMl.lastEvidenceAt)+" TSİ.","subtle")];for(const [k,label] of [["over15","1.5 Üst/Alt"],["over25","2.5 Üst/Alt"],["btts","KG Var/Yok"]]){body.push(node("h3",label),metrics([["Poisson",pct(mainMl.stats[k].poisson.accuracyPct)],["CatBoost",pct(mainMl.stats[k].catboost.accuracyPct)],["Birleşik",pct(mainMl.stats[k].candidate.accuracyPct)]]),metrics([["Poisson Brier",displayNumber(mainMl.stats[k].poisson.brier)],["CatBoost Brier",displayNumber(mainMl.stats[k].catboost.brier)],["Birleşik Brier",displayNumber(mainMl.stats[k].candidate.brier)]]));}if(!mainMl.settled)body.push(node("p","İki kaynakla doğrulanmış maç sonucu bekleniyor; başarı oranı henüz yok.","subtle"));panel(root,"Ana 9 lig · yeni model araştırması",body);}else panel(root,"Ana 9 lig · yeni model araştırması",[node("p","Ana lig model arşivi yayımlanmamış veya tutarlılık kontrolünü geçmedi. Başarı oranı gösterilmiyor.","subtle")]);const sr=data.exact_score_preview_performance;
if(sr?.mode==="research_only"&&sr.productionApproved===false&&Number.isFinite(Date.parse(sr.updatedAt))&&Date.parse(sr.updatedAt)<=loadedAt){
 const body=[node("p","Yalnızca maç öncesinde kaydedilmiş ve sonucu doğrulanmış tahminler. Skor başarısı ilk üç tahmin üzerinden ölçülür.","subtle")];
 const addModel=(name,n,rates,loss)=>{if(!Number.isSafeInteger(n)||n<0)return;body.push(node("h3",name),metrics([["Doğrulanan",num(n)],["İlk skor",n?pct(rates?.[0]):"—"],["İlk 3 skor",n?pct(rates?.[2]):"—"]]),node("p","Log Loss: "+(n&&Number.isFinite(loss)?loss.toFixed(4):"—")+" · Düşük değer daha iyi.","subtle"));};
 const pair=sr.pairedModels?.all;
 for(const [k,name] of [["elo","Elo + Şut"],["xgboost","XGBoost"],["lightgbm","LightGBM"]]){const m=pair?.[k];addModel(name,m?.matches??0,m?.topRates,m?.logLoss);}
 const hy=sr.hybridResearch;
 addModel("Kalibre hibrit",hy?.verified??0,hy?.topRates,null);
 const x=sr.xgResearch;
 if(x?.productionApproved===false&&x.candidate?.verified===x.baseline?.verified){
 body.push(node("h3","xG + LightGBM · eşleşen maçlar"),metrics([["Arşiv",num(x.candidate.archived)],["Doğrulanan",num(x.candidate.verified)],["Bekleyen",num(x.candidate.archived-x.candidate.verified)]]));
 addModel("xG + LightGBM",x.candidate.verified,x.candidate.topRates,x.candidateLogLoss);
 addModel("Elo + Şut · aynı xG maçları",x.baseline.verified,x.baseline.topRates,x.baselineLogLoss);
 const ev=x.prospectiveEvidence;
 if(ev)body.push(metrics([["Test maçı",num(ev.matches)+" / "+num(ev.minimumMatches)],["Maç günü",num(ev.days)+" / "+num(ev.minimumDays)]]),node("p",ev.ready===true?"İleriye dönük başarı eşiği geçildi; üretim onayı ayrıca gerekir.":"İleriye dönük üstünlük henüz kanıtlanmadı.","subtle"));
 }
 body.push(node("p","Farklı örneklemli modeller doğrudan sıralanmaz. Veri yokken başarı yüzdesi gösterilmez.","subtle"));
 panel(root,"Skor modelleri · doğrulanmış performans",body);
}
const pairedMl=matchedMlSummary(data.main_ml_matched_pairs,data.main_ml_prospective_ledger,data.main_ml_frozen_manifest,loadedAt);if(pairedMl){const body=[metrics([["Eşleşen",num(pairedMl.paired)],["Sonuç",num(pairedMl.settled)],["Bekleyen",num(pairedMl.pending)]]),metrics([["Karantina",num(pairedMl.quarantined)],["Maç günü",num(pairedMl.days)],["Zaman farkı ≤24 saat",num(pairedMl.closeTiming)]]),node("p","Aynı maçlar · eski V1.6 ve yeni birleşik V6.67. Tahmin zamanları farklı olabilir; aynı bilgi kesimi doğrulanmadı. Araştırma; model onaylı değil.","subtle")];for(const [k,label] of [["over15","1.5 Üst/Alt"],["over25","2.5 Üst/Alt"],["btts","KG Var/Yok"]]){body.push(node("h3",label),metrics([["Eski doğruluk",pct(pairedMl.stats[k].legacy.accuracyPct)],["Yeni doğruluk",pct(pairedMl.stats[k].candidate.accuracyPct)]]),metrics([["Eski Brier",displayNumber(pairedMl.stats[k].legacy.brier)],["Yeni Brier",displayNumber(pairedMl.stats[k].candidate.brier)]]));}if(!pairedMl.settled)body.push(node("p","Eşleşen maçların doğrulanmış sonuçları bekleniyor.","subtle"));panel(root,"Eski / yeni · ortak maç karşılaştırması",body);}else panel(root,"Eski / yeni · ortak maç karşılaştırması",[node("p","Eşleşme arşivi eksik veya tutarsız; karşılaştırma gösterilmiyor.","subtle")]);const ml=mlResearchSummary(data.extra_ml_prospective_ledger,data.extra_ml_frozen_manifest,loadedAt);if(ml){const body=[metrics([["Kayıt",num(ml.recorded)],["Sonuç",num(ml.settled)],["Bekleyen",num(ml.pending)]]),metrics([["Karantina",num(ml.quarantined)],["Maç günü",num(ml.days)],["Hedef", "500 / 30 gün"]]),node("p","119 değişken · %50 Poisson / %50 CatBoost · son kanıt: "+dateTR(ml.lastEvidenceAt)+" "+hourTR(ml.lastEvidenceAt)+" TSİ. Araştırma; model onaylı değil. Arşiv biçimi ve tutarlılığı denetlendi, canlı veri değil.","subtle")];for(const [k,label] of [["over15","1.5 Üst/Alt"],["over25","2.5 Üst/Alt"],["btts","KG Var/Yok"]]){body.push(node("h3",label),metrics([["Poisson",pct(ml.stats[k].poisson.accuracyPct)],["CatBoost",pct(ml.stats[k].catboost.accuracyPct)],["Birleşik",pct(ml.stats[k].candidate.accuracyPct)]]));}if(!ml.settled)body.push(node("p","İki kaynakla doğrulanmış maç sonucu bekleniyor; başarı oranı henüz yok.","subtle"));panel(root,"Yeni model · ileriye dönük araştırma",body);}else panel(root,"Yeni model · ileriye dönük araştırma",[node("p","Yeni model arşivi henüz yayımlanmamış veya tutarlılık kontrolünü geçmedi. Başarı oranı gösterilmiyor.","subtle")]);const archive=data.fixture_evidence_summary;if(archive?.mode==="research_only"&&archive.productionEnabled===false&&Number.isInteger(archive.uniqueVerifiedCount)&&archive.uniqueVerifiedCount>=0&&Number.isInteger(archive.passingWindowUniqueCount)&&archive.passingWindowUniqueCount>=0&&Number.isInteger(archive.otherWindowUniqueCount)&&archive.otherWindowUniqueCount>=0&&archive.passingWindowUniqueCount+archive.otherWindowUniqueCount===archive.uniqueVerifiedCount&&archive.conflictCount===0){panel(root,"Geçmiş futbol veri arşivi",[metrics([["Benzersiz",num(archive.uniqueVerifiedCount)],["Kalite testi geçen dönem",num(archive.passingWindowUniqueCount)],["Diğer dönem",num(archive.otherWindowUniqueCount)]]),node("p","Arşiv verisi; canlı skor veya tahmin başarısı değildir.","subtle")]);}else panel(root,"Geçmiş futbol veri arşivi",[node("p","Doğrulanmış arşiv özeti yayımlanmamış.","subtle")]);const v=data.prospective_validation;const verified=bound(data,"prospective_validation",loadedAt);panel(root,"İleriye dönük doğrulama",[metrics([["Sonuç",num(v?.tested)],["Bekleyen",num(v?.pending)],["Hedef",num(v?.minimumMatches)]]),node("p",verified?"Araştırma sürüyor; model henüz onaylı değil.":"Rapor eski veya eksik; değerler arşiv niteliğinde.","subtle")]);if(v?.marketResearch)for(const m of MARKETS){const x=v.marketResearch[m];if(x)panel(root,m,[node("p",num(x.tested)+" sonuç · "+num(x.pending)+" bekleyen"),node("p",x.tested&&typeof x.scores?.candidate==="number"?"Brier: "+x.scores.candidate.toFixed(4)+" (düşük daha iyi)":"Henüz karşılaştırılabilir sonuç yok.","subtle")]);}
 const dailyArchiveStats=archivePerformance(data,loadedAt);
 if(dailyArchiveStats){const rateCards=[];const body=[metrics([["Kayıtlı maç",num(dailyArchiveStats.recorded)],["Sonuçlanan",num(dailyArchiveStats.settled)],["Bekleyen",num(dailyArchiveStats.pending)]])];
 const dates=dailyArchiveStats.pendingDates;
 if(dates){body.push(metrics([["Geçmiş tarih",num(dates.past)],["Rapor günü",num(dates.today)],["İleri tarih",num(dates.future)]]),node("p","Bekleyen kayıtların "+dates.asOf+" tarihindeki dağılımı. Geçmiş tarih, maçın bittiğini tek başına kanıtlamaz. Doğrulanmayan sonuçlar başarıya eklenmez."+(dates.invalidDate?" Geçersiz tarih: "+num(dates.invalidDate):""),"subtle"));}else body.push(node("p","Bekleyen kayıtların tarih dağılımı yeni raporla yayımlanacak.","subtle"));
 for(const m of MARKETS){const x=dailyArchiveStats.markets[m],a=x.accuracy,card=node("div",undefined,"simple-performance-market"),top=node("div",undefined,"simple-performance-top");
 top.append(node("h3",m+" · "+num(x.tested)+" sonuç"),node("strong",a?.tested?pct(a.rate):"—","simple-performance-rate"));
 card.append(top);if(a?.tested&&Number.isFinite(a.rate)&&a.rate>=0&&a.rate<=100){const track=node("div",undefined,"simple-rate-track"),fill=node("div",undefined,"simple-rate-fill");fill.style.width=a.rate+"%";track.setAttribute("aria-hidden","true");track.append(fill);card.append(track);}card.append(node("p",a?num(a.correct)+" doğru · "+num(a.incorrect)+" yanlış":"Doğruluk verisi bekleniyor","subtle"));rateCards.push(card);}
 const pe=data.performance?.pendingEvidence;
 if(dates&&pe?.version==="1"&&pe.descriptiveOnly===true&&pe.settlementRulesChanged===false&&pe.counts&&typeof pe.counts==="object"){
 const labels={singleSource:"Tek kaynaklı sonuç",noObservedScore:"Skor bulunamadı",conflictOrAmbiguous:"Çelişkili veya belirsiz sonuç",missingOrAmbiguousEvidence:"Eksik veya belirsiz kanıt",multipleSourcesPendingGuard:"Çok kaynaklı, ek kontrol gerekli"};
 const entries=Object.entries(pe.counts);
 if(entries.every(([k,n])=>Object.hasOwn(labels,k)&&Number.isSafeInteger(n)&&n>=0)&&entries.reduce((s,[,n])=>s+n,0)===dates.past){
 const detail=node("details",undefined,"panel");detail.append(node("summary","Geçmiş bekleyen maçlar · "+num(dates.past)),node("p","Sonuç doğrulama nedenleri; başarı oranına dahil edilmez.","subtle"),metrics(Object.entries(labels).map(([k,label])=>[label,num(pe.counts[k]??0)])));
 const list=pe.details;
 if(Array.isArray(list)&&list.length===dates.past&&list.every(x=>x&&typeof x.match==="string"&&typeof x.league==="string"&&/^\d{4}-\d{2}-\d{2}$/.test(x.date)&&x.date<dates.asOf&&Object.hasOwn(labels,x.reason)&&typeof x.fixtureEvidencePresent==="boolean")&&entries.every(([k,n])=>list.filter(x=>x.reason===k).length===n)){
 for(const x of list){detail.append(node("p",x.date+" · "+x.league+" · "+x.match+" — "+labels[x.reason]+(x.fixtureEvidencePresent?"":" · Eski kayıt: maç öncesi fikstür kanıtı yok"),"subtle"));}
 }
 body.push(detail);
 }}
 const dup=data.performance?.pendingCalendarDuplicates;
 if(dates&&dup?.descriptiveOnly===true&&dup.settlementRulesChanged===false&&Array.isArray(dup.rows)&&dup.rows.length===dup.possibleDuplicateCount&&dup.rows.length<=dates.past&&dup.rows.every(x=>x&&typeof x.match==="string"&&typeof x.league==="string"&&typeof x.eventId==="string"&&/^\d{4}-\d{2}-\d{2}$/.test(x.archivedDate)&&/^\d{4}-\d{2}-\d{2}$/.test(x.settledDate)&&Array.isArray(x.score)&&x.score.length===2&&x.score.every(n=>Number.isSafeInteger(n)&&n>=0))){
 const detail=node("details",undefined,"panel");
 detail.append(node("summary","Olası mükerrer kayıtlar · "+num(dup.rows.length)),node("p","Farklı tarihte sonuçlanmış eşleşmeler. Kesin mükerrer kararı değildir; başarıya tekrar eklenmez ve arşivden silinmez.","subtle"));
 for(const x of dup.rows)detail.append(node("p",x.league+" · "+x.match+" · "+x.score.join(" – ")+" · "+x.archivedDate+" → "+x.settledDate,"subtle"));
 body.push(detail);
 }
 const calendarResearch=calendarOutcomeResearch(data,loadedAt);
 if(calendarResearch){const detail=node("details",undefined,"panel");detail.append(node("summary","Tarih uyuşmazlığı · ayrı sonuç araştırması"),metrics([["Benzersiz maç",num(calendarResearch.eligible)],["Karantina kaydı",num(calendarResearch.quarantined)],["Çakışan gözlem",num(calendarResearch.conflicts)]]),node("p","Skor kanıtı bulunan düzeltilmiş fikstürler, ayrı araştırma arşividir. Bu sayılar ana performansa eklenmez ve bekleyen kayıtlardan otomatik düşülmez. Son rapor: "+dateTR(calendarResearch.updatedAt)+" "+hourTR(calendarResearch.updatedAt)+" TSİ.","subtle"));for(const m of MARKETS){const a=calendarResearch.markets[m];if(a?.tested)detail.append(node("p",m+" · "+pct(a.rate)+" · "+num(a.correct)+"/"+num(a.tested)+" · ayrı araştırma","subtle"));}
 if(Object.keys(calendarResearch.markets).length)detail.append(node("p","%50 karar eşiği; otomatik çift kaynaklı araştırma. Elle doğrulanan skorlar bu yüzdelere dahil değildir.","subtle"));body.push(detail);}
 for(const [days,q] of Object.entries(dailyArchiveStats.periods)){const detail=node("details",undefined,"panel");detail.append(node("summary","Son "+days+" gün · "+num(q.settled)+" doğrulanmış maç"));for(const m of MARKETS){const a=q.rows[m];detail.append(node("p",m+": "+(a.tested?pct(a.rate)+" · "+a.correct+"/"+a.tested:"Veri bekleniyor"),"subtle"));}detail.append(node("p","Mevcut arşiv kapsamı; tam "+days+" günlük veri garantisi değildir.","subtle"));body.push(detail);} const tr=data.performance?.teamVenueResearch;
 if(tr?.version==="1"&&tr.descriptiveOnly===true&&Array.isArray(tr.teams)&&tr.teams.length<=5000){
 const valid=tr.teams.filter(t=>typeof t.team==="string"&&typeof t.league==="string"&&["home","away"].every(v=>{const q=t[v];return q&&["recorded","settled","pending"].every(k=>Number.isSafeInteger(q[k])&&q[k]>=0&&q[k]<=dailyArchiveStats[k])&&q.recorded===q.settled+q.pending&&MARKETS.every(m=>{const x=q.markets?.[m],a=x?.classification;return x?.tested===q.settled&&a?.tested===q.settled&&a.threshold===.5&&a.model==="archived_daily"&&a.descriptiveOnly===true&&accuracyCounts(a);});}));
 if(valid.length===tr.teams.length){const detail=node("details",undefined,"panel"),select=node("select"),out=node("div");select.setAttribute("aria-label","Takım seç");select.append(node("option","Takım seçiniz"));valid.forEach((t,i)=>{const opt=node("option",t.league+" · "+t.team);opt.value=String(i);select.append(opt);});select.addEventListener("change",()=>{out.replaceChildren();if(!/^\d+$/.test(select.value))return;const t=valid[Number(select.value)];if(!t)return;for(const [v,label] of [["home","İç saha"],["away","Deplasman"]]){const q=t[v];out.append(node("h3",label),metrics([["Kayıt",num(q.recorded)],["Sonuç",num(q.settled)],["Bekleyen",num(q.pending)]]));for(const m of MARKETS){const a=accuracyCounts(q.markets[m].classification);out.append(node("p",m+": "+(a.tested?pct(a.rate)+" · "+a.correct+"/"+a.tested:"Veri bekleniyor"),"subtle"));}if(q.settled<20)out.append(node("p","Örneklem yetersiz (20 maç altı).","subtle"));}});detail.append(node("summary","Takım performansı · "+num(valid.length)+" takım"),node("p","Arşivdeki takım adlarına göre; model onayı değildir.","subtle"),select,out);body.push(detail);}
 }
 const last=data.performance?.lastVerifiedSettlementAt;
 const added=data.performance?.verifiedFallbackSettled;
 if(Number.isSafeInteger(added)&&added>=0&&added<=dailyArchiveStats.settled){body.unshift(node("p","Son sonuç taraması: "+dateTR(dailyArchiveStats.updatedAt)+" "+hourTR(dailyArchiveStats.updatedAt)+" TSİ · Yeni doğrulanan: "+added+" maç. "+(added===0?"Yeni doğrulama yok; başarı oranı bu taramada değişmedi.":""),"subtle"));}
 if(typeof last==="string"&&Number.isFinite(Date.parse(last))&&Date.parse(last)<=Date.parse(dailyArchiveStats.updatedAt)){body.unshift(node("p","Son yeni doğrulama kaydı: "+dateTR(last)+" "+hourTR(last)+" TSİ","subtle"));}
 const corrected=calendarPendingScores(data,loadedAt);
 if(corrected){const detail=node("details",undefined,"panel");detail.append(node("summary","Tarihi düzeltilen skorlar · "+num(corrected.rows.length)+" / "+num(corrected.pending)),node("p","Skor kanıtı bulunan geçmiş kayıtlar; ana başarı oranı değişmez. Fikstür kimliği ayrı incelenir.","subtle"));for(const x of corrected.rows)detail.append(node("p",x.match+" · "+x.score.join(" – ")+" · "+x.oldDate+" → "+x.date+" · "+x.source,"subtle"));body.unshift(metrics([["Tarihi düzeltilen skor",num(corrected.rows.length)],["Skor kanıtı bekleyen",num(corrected.unresolved)]]),detail);}
 body.unshift(...rateCards);body.push(node("p","Maç öncesi tahminler · %50 karar eşiği · Model henüz onaylı değil. "+dateTR(dailyArchiveStats.updatedAt),"subtle"));panel(root,"Genel tahmin performansı · günlük arşiv",body);
 }else panel(root,"Genel tahmin performansı · günlük arşiv",[node("p","Bütünlüğü doğrulanmış performans raporu bekleniyor.","subtle")]);
 const primaryPerformancePanel=root.lastElementChild;
// Reviewed legacy cohort remains descriptive and separate from official validation.
const cr=calendarOutcomeResearch(data,loadedAt);
const reviewed=cr&&cr.eligible>0&&cr.conflicts===0&&cr.quarantined===0&&MARKETS.every(m=>cr.markets[m]?.tested===cr.eligible)?{
 status:"research_only",
 includedInMainValidation:false,
 eligible:cr.eligible,
 metrics:{
  settled:cr.eligible,
  markets:Object.fromEntries(MARKETS.map(m=>[m,{
   classification:{
    ...cr.markets[m],
    threshold:0.5,
    model:"archived_daily",
    descriptiveOnly:true
   }
  }]))
 }
}:data.performance?.reviewedCalendarCohort;
 if(dailyArchiveStats&&reviewed?.status==="research_only"&&reviewed.includedInMainValidation===false&&Number.isSafeInteger(reviewed.eligible)&&reviewed.eligible>0&&reviewed.metrics?.settled===reviewed.eligible){
 const n=dailyArchiveStats.settled,m=reviewed.eligible;
 const pairs=MARKETS.map(k=>{const x=dailyArchiveStats.markets[k]?.accuracy,y=reviewed.metrics.markets?.[k]?.classification;return x&&y?.threshold===.5&&y.model==="archived_daily"&&y.descriptiveOnly===true&&x.tested===n&&y.tested===m&&Number.isSafeInteger(x.correct)&&Number.isSafeInteger(y.correct)&&x.correct>=0&&x.correct<=n&&y.correct>=0&&y.correct<=m?{k,correct:x.correct+y.correct}:null;});
 if(pairs.every(Boolean)){const body=[metrics([["Birleşik maç",num(n+m)],["Resmî",num(n)],["Tarih düzeltmeli",num(m)]])];for(const p of pairs){const card=node("div",undefined,"simple-performance-market"),top=node("div",undefined,"simple-performance-top"),rate=100*p.correct/(n+m);top.append(node("h3",p.k+" / karşıtı"),node("strong",pct(rate),"simple-performance-rate"));card.append(top,node("p",num(p.correct)+" / "+num(n+m)+" doğru","subtle"));body.push(card);}body.push(node("p","Birleşik betimleyici doğruluk; model onayı değildir.","subtle"));panel(root,"Birleşik başarı · "+num(n+m)+" maç",body);root.prepend(root.lastElementChild);}
 }

 const classificationAvailable=scheduleBound(data,"prospective_validation",loadedAt)&&v?.classificationVersion==="6.19"&&Array.isArray(v.errors)&&!v.errors.length;
 const cards=[];
 if(classificationAvailable){
   let total={tested:0,correct:0,incorrect:0},valid=true;
   for(const m of MARKETS){
     const x=classificationFor(v.marketResearch?.[m]);if(!x){valid=false;continue;}
     for(const k of ["tested","correct","incorrect"])total[k]+=x[k];
     const part=node("details",undefined,"panel");part.append(node("summary",m+" · "+(x.tested?pct(x.rate):"Veri bekleniyor")));
     part.append(metrics([["Doğru",num(x.correct)],["Yanlış",num(x.incorrect)],["Test",num(x.tested)]]));
     part.append(node("p",x.tested>=500?"Örneklem eşiği sağlandı; model onayı ayrı.":"Örneklem yetersiz; kesin performans sonucu çıkarılamaz.","subtle"));
     for(const [days,label] of [["1","Son 1 gün"],["7","Son 7 gün"],["30","Son 30 gün"]]){
       const p=accuracyCounts(x.periods?.[days]);
       if(p&&p.tested<=x.tested&&p.correct<=x.correct&&p.incorrect<=x.incorrect)part.append(node("p",label+": "+(p.tested?pct(p.rate)+" · "+p.correct+"/"+p.tested:"Veri bekleniyor"),"subtle"));
     }cards.push(part);
   }
   if(valid){const a=accuracyCounts(total);panel(root,"Tahmin doğruluğu · araştırma",[metrics([["Genel",a.tested?pct(a.rate):"Veri bekleniyor"],["Doğru",num(a.correct)],["Yanlış",num(a.incorrect)],["Test",num(a.tested)]]),node("p","Sabit %50 sınıflandırma eşiği: gerçekleşti / gerçekleşmedi. Toplam, maç değil tahmin türü sayısıdır. Kazanç veya seçim başarısı değildir. "+(verified?"":"Rapor güncel olmayabilir. ")+ "Veri tarihi: "+dateTR(v.updatedAt)+".","subtle"),...cards]);}
   else panel(root,"Tahmin doğruluğu · araştırma",[node("p","Doğruluk raporu eksik veya tutarsız.","subtle")]);
 }else panel(root,"Tahmin doğruluğu · araştırma",[node("p","Doğrulanmış doğruluk raporu bekleniyor.","subtle")]);
 const review=data.nov27_match_review;
 if(review?.version==="6.19"&&review.mode==="research_only"&&review.sourceRun===46058594856&&Array.isArray(review.rows)&&review.rows.length===2&&Number.isFinite(Date.parse(review.observedAt))&&Date.parse(review.observedAt)<=loadedAt){
   const items=[node("p","27 Kasım tarihli kaynak incelemesi. Tek kaynaklı skorlar başarı hesabına dahil değildir. Bu sabit rapor canlı skor değildir.","subtle")];
   for(const m of review.rows){
     if(m.date!=="2026-11-27"||m.league!=="tr.1"||!["alanyaspor – konyaspor","rizespor – kasimpasa"].includes(m.home+" – "+m.away)||m.resultStatus!=="incomplete"||m.result!==null||!Array.isArray(m.espnScore)||m.espnScore.length!==2||!m.espnScore.every(x=>Number.isInteger(x)&&x>=0))continue;
     const detail=node("div",undefined,"panel");detail.append(node("h3",m.home+" – "+m.away),node("p","ESPN: "+m.espnScore.join("–")+" · İkinci kaynak bekleniyor"),node("p",m.archiveStatus==="pre_date_archive_pending"?"Önceden kayıtlı tahmin var.":"Tahmin zamanı kesinleşmedi; başarı hesabı dışında.","subtle"));
     for(const market of MARKETS){const p=m.markets?.[market];if(Number.isFinite(p)&&p>=0&&p<=100)detail.append(node("p",market+" · "+pct(p),"subtle"));}
     items.push(detail);
   }
   if(items.length===3)panel(root,"27 Kasım maç incelemesi",items);
 }
 const pending=v?.pendingDateStatus;if(v?.pendingDateStatusAsOf===dateTR(loadedAt)&&pending&&["future","today","past","invalidDate"].every(k=>Number.isInteger(pending[k])&&pending[k]>=0)&&pending.future+pending.today+pending.past+pending.invalidDate===v.pending){panel(root,"Bekleyen sonuçların tarih dağılımı",[metrics([["İleri tarih",num(pending.future)],["Bugün",num(pending.today)],["Geçmiş tarih",num(pending.past)],["Skoru incelenen",num(Number.isSafeInteger(v.reviewedPastPending)&&v.reviewedPastPending>=0&&v.reviewedPastPending<=pending.past?v.reviewedPastPending:undefined)],["İnceleme bekleyen",num(Number.isSafeInteger(v.reviewedPastPending)&&v.reviewedPastPending>=0&&v.reviewedPastPending<=pending.past?pending.past-v.reviewedPastPending:undefined)]]),node("p","Skoru incelenen kayıtlar tarih uyuşmazlığı nedeniyle resmî doğrulamadan ayrı tutulur. "+(verified?"":"Rapor eski olabilir. ")+(pending.invalidDate?"Geçersiz tarih: "+num(pending.invalidDate):""),"subtle")]);}
 const leagueRows=leagueReport(data,loadedAt);
 const diag=data.prospective_leagues;
 if(scheduleBound(data,"prospective_leagues",loadedAt)&&scheduleBound(data,"prospective_validation",loadedAt)&&diag?.calibrationVersion==="5.03"&&diag.mode==="research_only"&&diag.realBettingEnabled===false&&diag.decision==="PAS"&&diag.updatedAt===v?.updatedAt&&diag.recorded===v?.recorded){
   const block=node("details",undefined,"panel");block.append(node("summary","Olasılık kalibrasyonu · araştırma"));
   block.append(node("p","Gerçekleşen oran ile ortalama model tahmini. Bu karşılaştırma model onayı değildir.","subtle"));
   for(const m of MARKETS){
     const x=diag.overallCalibration?.[m];if(!x||x.descriptiveOnly!==true||!Number.isInteger(x.sample)||x.sample!==v?.marketResearch?.[m]?.tested)continue;
     const items=[node("p",m+" · "+x.sample+" sonuç")];
     if(x.sample>0&&Number.isFinite(x.observedRate)&&Number.isFinite(x.meanPrediction?.candidate)&&Number.isFinite(x.gapPP?.candidate))items.push(metrics([["Gerçekleşen",pct(100*x.observedRate)],["Ortalama tahmin",pct(100*x.meanPrediction.candidate)],["Fark",x.gapPP.candidate.toFixed(1)+" yp"]]));
     items.push(node("p",x.sampleAdequate?"Örneklem eşiği sağlandı; ek doğrulama gerekli.":"Örneklem yetersiz; güvenilir kalibrasyon sonucu çıkarılamaz.","subtle"));
     block.append(...items);
   }root.append(block);
 }
 const leagueDetails=node("details",undefined,"panel");leagueDetails.append(node("summary","Lig bazında model karşılaştırması"));
 if(leagueRows){
   const names={"en.1":"İngiltere Premier Lig","en.2":"İngiltere Championship","de.1":"Almanya Bundesliga","es.1":"İspanya La Liga","it.1":"İtalya Serie A","fr.1":"Fransa Ligue 1","nl.1":"Hollanda Eredivisie","pt.1":"Portekiz Primeira Liga","tr.1":"Türkiye Süper Lig"};
   for(const [code,entry] of Object.entries(leagueRows)){
     const card=node("details",undefined,"panel");card.append(node("summary",(names[code]||code)+" · "+num(entry.recorded)+" kayıt"));
     for(const m of MARKETS){const x=entry.markets?.[m];if(!x)continue;card.append(node("p",m+" · "+num(x.tested)+" sonuç · "+num(x.pending)+" bekleyen","subtle"));const accuracy=classificationAvailable?classificationFor(x):null;if(accuracy)card.append(node("p","Doğruluk: "+(accuracy.tested?pct(accuracy.rate)+" · "+accuracy.correct+"/"+accuracy.tested:"Veri bekleniyor"),"subtle"));if(x.tested>0&&["old","candidate","baseline"].every(k=>Number.isFinite(x.scores?.[k])))card.append(node("p","Brier: klasik "+x.scores.old.toFixed(4)+" / ağırlıklı "+x.scores.candidate.toFixed(4)+" / lig "+x.scores.baseline.toFixed(4),"subtle"));}
     leagueDetails.append(card);
   }
 }else leagueDetails.append(node("p","Güncel, doğrulanmış lig raporu bekleniyor.","subtle"));
 root.append(leagueDetails);
 const technical=node("details",undefined,"panel performance-technical");technical.id="performance-technical";technical.open=technicalWasOpen;
 technical.append(node("summary","Teknik detaylar ve model araştırması"));
 for(const child of Array.from(root.children))if(child!==primaryPerformancePanel)technical.append(child);
 root.replaceChildren(primaryPerformancePanel,technical);
}
function renderCoupons(){
 const c=by("coupon-summary");c.replaceChildren();
 const status=node("article",undefined,"coupon-status-card"),title=node("div",undefined,"coupon-status-title");
 title.append(node("span","Günün kuponu"));
 status.append(title);
 const eligible=verifiedFixtureRows(data,loadedAt).filter(r=>!r.fixtureStale&&r.date===dateTR(loadedAt)&&!prematchState(r,data,loadedAt)&&Date.parse(scheduleFor(r))>loadedAt);
 const previews=[];
 for(const r of eligible){
   const forecast=enrichedScorePreview(r,data,loadedAt);
   const dist=forecast&&unifiedResearchDistribution(forecast.expectedGoals);
   if(!dist||!fresh(forecast.generatedAt,loadedAt)&&loadedAt-Date.parse(forecast.generatedAt)>86400000)continue;
   const markets={...dist.markets,"1.5 Alt":100-dist.markets["1.5 Üst"],"2.5 Alt":100-dist.markets["2.5 Üst"],"KG Yok":100-dist.markets["KG Var"],"MS 1":dist.result[0],"MS X":dist.result[1],"MS 2":dist.result[2],"1X":dist.result[0]+dist.result[1],"12":dist.result[0]+dist.result[2],"X2":dist.result[1]+dist.result[2]};
   const best=Object.entries(dist.markets).filter(([m,p])=>MARKETS.includes(m)&&Number.isFinite(p)&&p>=0&&p<=100).sort((a,b)=>b[1]-a[1])[0];
   if(best)previews.push({r,market:best[0],probability:best[1],markets});
 }


 // Compact, independent virtual research tickets: no nested tabs or expandable cards.
 const groups=["1.5 Üst","2.5 Üst","2.5 Alt","KG Var","KG Yok","1.5 Alt","MS 1","MS X","MS 2"];
 status.append(node("p","Sanal kupon · Yalnızca doğrulanmış güncel kaynak oranları gösterilir.","subtle"));
 let shown=0;
 for(const market of groups){
   const selections=previews.map(x=>({...x,probability:x.markets[market]})).filter(x=>Number.isFinite(x.probability)&&x.probability>=60&&x.probability<=100).sort((a,b)=>b.probability-a.probability||key(a.r).localeCompare(key(b.r))).slice(0,3);
   if(!selections.length)continue;
   shown++;
   const block=node("article",undefined,"panel simple-research-ticket");
   const heading=node("div",undefined,"simple-ticket-heading");
   heading.append(node("strong",market),node("small",selections.length+" maç"));
   block.append(heading);
   for(const x of selections){
     const line=node("div",undefined,"simple-ticket-line");
     const info=node("div",undefined,"simple-ticket-info");
     info.append(node("strong",x.r.match),node("small",hourTR(scheduleFor(x.r))+" TSİ"));
     const ev=eventFor(x.r,data,loadedAt);
     const point=market.startsWith("1.5")?1.5:market.startsWith("2.5")?2.5:null;
     const side=market.endsWith("Üst")?"over":"under";
     let quotes=point&&ev&&data.odds?.source==="The Odds API"&&data.odds?.region==="uk"&&Array.isArray(data.odds.errors)&&!data.odds.errors.length?arr(ev.bookmakers).flatMap(book=>arr(book.lines).filter(l=>l.point===point&&fresh(l.lastUpdate,loadedAt)&&Date.parse(l.lastUpdate)<=Date.parse(data.odds.updatedAt)&&Number.isFinite(l[side])&&l[side]>1).map(l=>({price:l[side],book:book.name}))):[];
     const extra=data.extra_markets;
     if(ev&&(point===1.5||market==="KG Var"||market==="KG Yok")&&bound(data,"extra_markets",loadedAt)&&extra?.source==="The Odds API"&&extra.region==="uk"&&extra.mode==="research_only"&&extra.oddsSnapshotAt===data.odds.updatedAt&&Array.isArray(extra.errors)&&!extra.errors.length){
       const matches=arr(extra.events).filter(e=>e.id===ev.id&&e.league===ev.league&&e.home===ev.home&&e.away===ev.away&&Date.parse(e.kickoff)===Date.parse(ev.kickoff));
       if(matches.length===1){
         const rows=arr(matches[0][point===1.5?"over15":"btts"]);
         const outcome=point===1.5?(side==="over"?"Over":"Under"):(market==="KG Var"?"Yes":"No");
         const counts=new Map();for(const q of rows)counts.set(q.bookmaker,(counts.get(q.bookmaker)||0)+1);
         const extraQuotes=rows.filter(q=>typeof q.bookmaker==="string"&&q.bookmaker&&counts.get(q.bookmaker)===1&&fresh(q.lastUpdate,loadedAt)&&Date.parse(q.lastUpdate)<=Date.parse(extra.updatedAt)&&Number.isFinite(q.prices?.[outcome])&&q.prices[outcome]>1).map(q=>({price:q.prices[outcome],book:q.bookmaker}));
         if(extraQuotes.length)quotes=extraQuotes;
       }
     }
     const quote=quotes.sort((a,b)=>a.price-b.price)[Math.floor(quotes.length/2)];
     info.append(node("small",market+" · Model "+pct(x.probability)+(quote?" · "+quote.book:"")));
     line.append(info,node("strong",quote?quote.price.toFixed(2):"—","simple-ticket-probability"));
     block.append(line);
   }
   block.append(node("p","Toplam oran: — · Tek kaynaklı kombine oran doğrulanmadı.","subtle"));
   status.append(block);
 }
 if(!shown)status.append(node("p","Güncel araştırma kaydı yok.","subtle"));

 c.append(status);
 const couponHistory=by("coupon-history");couponHistory.replaceChildren();
 const virtual=data.daily_virtual_coupon_performance;
 if(virtual?.mode==="research_only"&&virtual.productionApproved===false&&virtual.byMarket){
   const report=node("article",undefined,"panel");
   report.append(node("h3","Günlük sanal kupon başarısı"));
   for(const m of ["1.5 Üst","2.5 Üst","2.5 Alt","KG Var","KG Yok","1.5 Alt","MS 1","MS X","MS 2"]){
     const v=virtual.byMarket[m];
     if(!v||!["recorded","settled","won","lost","pending"].every(k=>Number.isSafeInteger(v[k])&&v[k]>=0)||v.won+v.lost!==v.settled||v.settled+v.pending!==v.recorded||!v.recorded)continue;
     report.append(node("h3",m),metrics([["Kupon",num(v.recorded)],["Tutan",num(v.won)],["Yatan",num(v.lost)],["Bekleyen",num(v.pending)],["Başarı",v.settled?pct(100*v.won/v.settled):"—"]]));
   }
   couponHistory.append(report);
 }else couponHistory.append(node("p","Günlük sanal kupon performans raporu bekleniyor.","subtle"));
 const history=shadowHistory(data.shadow_performance,loadedAt);
 if(history){
   const x=history.total,body=[node("p","Yayımlanmış geçmiş sanal test kayıtları; gerçek para veya yeni maç seçimi yok. Veri tarihi: "+dateTR(history.updatedAt)+".","subtle"),metrics([["Kayıt",num(x.recorded)],["Sonuçlanan",num(x.settled)],["Bekleyen",num(x.pending)]]),metrics([["Doğru",num(x.won)],["Yanlış",num(x.lost)],["Geçmiş doğruluk",x.settled?pct(x.rate):"Veri yok"]])];
   for(let i=0;i<history.sizes.length;i++){const y=history.sizes[i];body.push(node("p",(i+1)+" maçlı test: "+(y.settled?pct(y.rate)+" · "+y.won+"/"+y.settled:"Veri yok")+" · "+num(y.pending)+" bekleyen","subtle"));}
   body.push(node("p",x.settled?"Geçmiş sanal sonuçlar gelecekteki başarıyı garanti etmez; model onayı değildir.":"Henüz sonuçlanmış sanal test kaydı bulunmuyor.","subtle"));
   panel(couponHistory,"Sanal test geçmişi",body);
 }else panel(couponHistory,"Sanal test geçmişi",[node("p","Doğrulanabilir biçimde yayımlanmış sanal test özeti yok.","subtle")]);
}
let radarBusy=false,radarAttempt=0;
function radarVisible(){return !document.hidden&&!by("view-live").hidden&&sport==="football";}
async function refreshRadar(manual=false){
 const now=Date.now();
 if(!radarVisible()||radarBusy||now-radarAttempt<(manual?15000:60000))return;
 radarAttempt=now;radarBusy=true;
 const controller=new AbortController(),timer=setTimeout(()=>controller.abort(),8000);
 try{
  const r=await fetch(LIVE_URL+"?ts="+now,{cache:"no-store",signal:controller.signal});
  if(r.ok)data.live_analysis_quality=acceptRadarReport(data.live_analysis_quality,await r.json(),Date.now());
 }catch(_){}finally{
  clearTimeout(timer);radarBusy=false;
  if(radarVisible())renderRadar();
 }
}
async function refresh(){if(refreshing)return;refreshing=true;by("refresh").disabled=true;by("connection").textContent="Raporlar okunuyor…";const next={};await Promise.all(FILES.map(async k=>{try{const r=await fetch("./"+k+".json?ts="+Date.now(),{cache:"no-store",signal:AbortSignal.timeout(15000)});if(r.ok)next[k]=await r.json();}catch(_){}}));if(!validIndependentReport(next.independent_fixtures,Date.now())){try{const r=await fetch("./independent_fixtures.json",{cache:"no-store",signal:AbortSignal.timeout(5000)});if(r.ok){const plain=await r.json();if(validIndependentReport(plain,Date.now()))next.independent_fixtures=plain;}}catch(_){}if(!validIndependentReport(next.independent_fixtures,Date.now())){const fallback=await readIndependentFallback(Date.now());next.independent_fixtures=selectIndependentReport(next.independent_fixtures,fallback,Date.now());}}next.independent_fixtures=selectIndependentReport(next.independent_fixtures,data.independent_fixtures,Date.now());if(data.live_analysis_quality)next.live_analysis_quality=data.live_analysis_quality;data=next;try{render();}catch(_){by("connection").textContent="Rapor biçimi doğrulanamadı · PAS";}finally{refreshing=false;by("refresh").disabled=false;}}
let sport="football";
function setSport(value){
 sport=value==="basketball"?"basketball":"football";
 const basketball=sport==="basketball";
 for(const b of document.querySelectorAll("[data-sport]"))b.setAttribute("aria-pressed",String(b.dataset.sport===sport));
 for(const id of ["date-shortcut","league-rail","match-list","scoreboard-summary","radar-source-details"])by(id).hidden=basketball;
 for(const el of document.querySelectorAll("#view-matches .match-tools,#view-matches .filter-panel"))el.hidden=basketball;
 by("basketball-matches").hidden=!basketball;by("basketball-live").hidden=!basketball;
}
for(const b of document.querySelectorAll("[data-sport]"))b.onclick=()=>setSport(b.dataset.sport);
by("detail-back").onclick=closeDetail;
by("date-shortcut").onclick=()=>{by("date-rail").scrollIntoView({block:"nearest"});by("date-rail").querySelector("button")?.focus();};
by("fixture-mode").onchange=()=>{by("date-filter").value="";by("league-filter").value="";render();};
for(const id of ["search","date-filter","league-filter","time-filter"])by(id).addEventListener(id==="search"?"input":"change",renderList);
const buttons=[...document.querySelectorAll("[data-tab]")];for(const b of buttons)b.onclick=()=>{for(const t of buttons){const active=t===b;by("view-"+t.dataset.tab).hidden=!active;if(active)t.setAttribute("aria-current","page");else t.removeAttribute("aria-current");}window.scrollTo(0,0);};
function theme(value){const resolved=value==="system"?(matchMedia("(prefers-color-scheme:light)").matches?"light":"dark"):value;document.documentElement.dataset.theme=resolved;try{localStorage.setItem("oa_theme",value);}catch(_){}}
let pref="dark";try{pref=localStorage.getItem("oa_theme")||"dark";}catch(_){}if(!["dark","light","system"].includes(pref))pref="dark";by("theme").value=pref;theme(pref);by("theme").onchange=e=>theme(e.target.value);
setInterval(expireView,15000);setInterval(()=>{if(radarVisible()){renderRadar();void refreshRadar();}},15000);document.addEventListener("click",e=>{if(e.target.closest?.("[data-tab],[data-sport]")&&radarVisible()){renderRadar();void refreshRadar(true);}});setInterval(()=>{if(!document.hidden)refresh();},120000);document.addEventListener("visibilitychange",()=>{if(!document.hidden){expireView();refresh();void refreshRadar(true);}});
by("refresh").onclick=()=>{if("serviceWorker"in navigator)navigator.serviceWorker.getRegistration().then(reg=>reg?.update()).catch(()=>{});void refreshRadar(true);refresh();};if("serviceWorker"in navigator){
 let reloaded=false,hadController=Boolean(navigator.serviceWorker.controller);
 navigator.serviceWorker.addEventListener("controllerchange",()=>{if(hadController&&!reloaded){reloaded=true;location.reload();}});
 navigator.serviceWorker.register("./sw.js",{updateViaCache:"none"}).then(reg=>reg.update()).catch(()=>{});
}refresh();
})();
/* Independent presentation navigation: no data/model mutations. */
if(typeof document!=="undefined"){
 const buttons=[...document.querySelectorAll("[data-performance-view]")];
 const panels=[...document.querySelectorAll("[data-performance-panel]")];
 for(const button of buttons)button.addEventListener("click",()=>{
  const target=button.dataset.performanceView;
  for(const b of buttons)b.setAttribute("aria-pressed",String(b===button));
  for(const p of panels)p.hidden=p.dataset.performancePanel!==target;
 });
}

/* Coupon views are presentation-only; no approval or prediction logic changes. */
if(typeof document!=="undefined"){
 const buttons=[...document.querySelectorAll("[data-coupon-view]")],panels=[...document.querySelectorAll("[data-coupon-panel]")];
 for(const b of buttons)b.addEventListener("click",()=>{for(const x of buttons)x.setAttribute("aria-pressed",String(x===b));for(const p of panels)p.hidden=p.dataset.couponPanel!==b.dataset.couponView;});
}

/* ===== BetMines UI entegrasyonu — kişisel tahminler ===== */
if (typeof document !== "undefined") {
(function(){
"use strict";
const STORAGE_KEY = "ortak-personal-picks-v1";
function loadPicks(){
  try{
    const raw = localStorage.getItem(STORAGE_KEY);
    if(!raw) return new Map();
    const parsed = JSON.parse(raw);
    if(!Array.isArray(parsed)) return new Map();
    const m = new Map();
    for(const entry of parsed){
      if(Array.isArray(entry) && entry.length === 2 && typeof entry[0] === "string" && entry[1] && typeof entry[1] === "object") m.set(entry[0], entry[1]);
    }
    return m;
  }catch(e){
    try{ localStorage.removeItem(STORAGE_KEY); }catch(_){}
    return new Map();
  }
}
let picks = loadPicks();
function savePicks(){
  try{ localStorage.setItem(STORAGE_KEY, JSON.stringify([...picks.entries()])); }catch(e){}
  updateBadge();
  renderPersonalCoupon();
}
function matchKeyFromCard(card){
  const timeEl = card.querySelector(".match-time");
  const metaEl = card.querySelector(".match-meta");
  const titleEl = card.querySelector(".match-title");
  const date = (timeEl?.textContent || "").match(/\d{4}-\d{2}-\d{2}/)?.[0] || "";
  const league = (metaEl?.textContent || "").replace(/^⚽\s*/, "").split(" · ")[0].trim();
  const labels = titleEl ? [...titleEl.querySelectorAll(".team-label")].map(el => el.textContent.trim()).filter(Boolean) : [];
  const teams = labels.length ? labels.join(" – ") : (titleEl?.textContent || "").replace(/\s+/g, " ").trim();
  return JSON.stringify([date, league, teams]);
}
function isPicked(card, market){ return picks.has(matchKeyFromCard(card) + "|" + market); }
function togglePick(card, market){
  const key = matchKeyFromCard(card);
  const id = key + "|" + market;
  if(picks.has(id)) picks.delete(id);
  else {
    const time = card.querySelector(".match-time")?.textContent || "";
    const league = (card.querySelector(".match-meta")?.textContent || "").replace(/^⚽\s*/, "").split(" · ")[0] || "";
    const labels = [...(card.querySelector(".match-title")?.querySelectorAll(".team-label") || [])].map(el => el.textContent.trim()).filter(Boolean);
    const teams = labels.length ? labels.join(" – ") : (card.querySelector(".match-title")?.textContent || "").replace(/\s+/g, " ").trim() || "";
    picks.set(id, {date: time.match(/\d{4}-\d{2}-\d{2}/)?.[0] || "", league, teams, market, added: Date.now()});
  }
  savePicks();
  applyPickState(card);
}
function applyPickState(card){
  card.querySelectorAll(".quick-markets > span").forEach(tile => {
    const small = tile.querySelector("small");
    if(!small) return;
    tile.classList.toggle("picked", isPicked(card, small.textContent.trim()));
  });
}
function updateBadge(){
  const btn = document.getElementById("tab-coupons");
  if(!btn) return;
  let badge = document.getElementById("pick-badge");
  if(!badge){ badge = document.createElement("span"); badge.id = "pick-badge"; badge.className = "pick-badge"; btn.appendChild(badge); }
  const n = picks.size;
  badge.textContent = n > 0 ? String(n) : "";
  badge.style.display = n > 0 ? "flex" : "none";
}
function enhanceCard(card){
  if(card.dataset.bmEnhanced) return;
  card.dataset.bmEnhanced = "1";
  const markets = card.querySelector(".quick-markets");
  if(markets){
    markets.addEventListener("click", e => {
      const tile = e.target.closest(".quick-markets > span");
      if(!tile) return;
      e.stopPropagation(); e.preventDefault();
      const small = tile.querySelector("small");
      if(!small) return;
      const market = small.textContent.trim();
      if(!market || market.includes("gizlendi") || market.includes("yok")) return;
      togglePick(card, market);
    });
  }
  applyPickState(card);
}
function repairLegacyPicks(cards){
  let changed = false;
  for(const card of cards){
    const title = card.querySelector(".match-title");
    if(!title || title.querySelectorAll(".team-label").length !== 2) continue;
    const [date, league, teams] = JSON.parse(matchKeyFromCard(card));
    const oldTeams = title.textContent.replace(/\s+/g, " ").trim();
    if(!date || !league || !oldTeams || oldTeams === teams) continue;
    for(const [id, info] of [...picks]){
      if(info.date !== date || info.league !== league || info.teams !== oldTeams || !info.market) continue;
      const next = JSON.stringify([date, league, teams]) + "|" + info.market;
      if(picks.has(next) && next !== id) continue;
      picks.delete(id);
      picks.set(next, {...info, teams});
      changed = true;
    }
  }
  if(changed) savePicks();
}
function observeCards(){
  const list = document.getElementById("match-list");
  if(!list) return;
  const refresh = () => {
    const cards = [...list.querySelectorAll(".match-card")];
    repairLegacyPicks(cards);
    cards.forEach(card => { enhanceCard(card); applyPickState(card); });
  };
  const obs = new MutationObserver(refresh);
  obs.observe(list, {childList: true, subtree: true});
  refresh();
}
function renderPersonalCoupon(){
  const panel = document.querySelector('[data-coupon-panel="records"]') || document.getElementById("money-coupons")?.parentElement;
  if(!panel) return;
  let box = document.getElementById("personal-picks-list");
  if(!box){
    box = document.createElement("article");
    box.id = "personal-picks-list";
    box.className = "panel";
    const target = document.getElementById("money-coupons");
    if(target) target.before(box); else panel.prepend(box);
  }
  while(box.firstChild) box.removeChild(box.firstChild);
  const h = document.createElement("h3"); h.textContent = "Kişisel tahminlerim"; box.appendChild(h);
  if(picks.size === 0){
    const p = document.createElement("p"); p.className = "subtle"; p.textContent = "Henüz seçilmiş tahmin yok. Maç kartındaki yüzdelere dokunarak ekleyebilirsin."; box.appendChild(p); return;
  }
  for(const [id, info] of picks){
    const line = document.createElement("div");
    line.className = "personal-line";
    line.style.cssText = "display:flex;justify-content:space-between;align-items:center;padding:8px 0;border-bottom:1px solid var(--bm-line);font-size:15px;gap:12px;";
    const left = document.createElement("div"); left.style.cssText = "flex:1;min-width:0;overflow-wrap:anywhere;";
    const strong = document.createElement("strong"); strong.textContent = info.teams || "Maç"; strong.style.cssText = "font-size:15px;line-height:1.4;";
    const br = document.createElement("br");
    const small = document.createElement("small"); small.style.color = "var(--bm-muted)"; small.textContent = (info.league || "") + " · " + (info.date || "");
    left.append(strong, br, small);
    const right = document.createElement("div"); right.style.cssText = "text-align:right;flex-shrink:0;";
    const marketStrong = document.createElement("strong"); marketStrong.style.cssText = "color:var(--bm-picked);font-size:14px;"; marketStrong.textContent = info.market || "";
    const br2 = document.createElement("br");
    const btn = document.createElement("button"); btn.type = "button"; btn.textContent = "kaldır";
    btn.style.cssText = "font-size:13px;color:var(--bm-muted);background:none;border:none;padding:8px;cursor:pointer;";
    btn.addEventListener("click", () => { picks.delete(id); savePicks(); document.querySelectorAll(".match-card").forEach(applyPickState); });
    right.append(marketStrong, br2, btn);
    line.append(left, right); box.appendChild(line);
  }
}
function init(){
  updateBadge(); observeCards(); renderPersonalCoupon();
  document.getElementById("tab-coupons")?.addEventListener("click", () => setTimeout(renderPersonalCoupon, 100));
  document.querySelectorAll("[data-coupon-view]").forEach(b => b.addEventListener("click", () => setTimeout(renderPersonalCoupon, 50)));
}
if(document.readyState === "loading") document.addEventListener("DOMContentLoaded", init); else init();
})();

}
