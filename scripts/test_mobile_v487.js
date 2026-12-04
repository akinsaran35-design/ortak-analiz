const assert=require("node:assert/strict");
const {topScores,eventFor,rowsFor,filterRows,bound,leagueReport}=require("../mobile-v487.js");
const now=Date.parse("2026-11-26T15:00:00Z"),updatedAt=new Date(now).toISOString();
const row={date:"2026-11-27",league:"İngiltere Premier Lig",match:"A – B"};
const event={id:"1",league:"soccer_epl",kickoff:"2026-11-27T18:00:00Z"};
const d={daily:{updatedAt,upcoming:[row,row],candidates:[{...row,markets:{"1.5 Üst":80}}]},matching:{updatedAt,matched:[{match:row.match,eventId:"1",kickoff:event.kickoff}]},odds:{updatedAt,events:[event]},snapshot_integrity:{updatedAt,status:"PASS",errors:[],reportTimestamps:Object.fromEntries(["daily","matching","odds"].map(k=>[k+".json",updatedAt]))}};
assert.equal(rowsFor(d,now).length,1);
assert.equal(eventFor(row,d,now).id,"1");
assert.equal(eventFor(row,d,now+1800001),null);
assert.equal(eventFor({...row,league:"Almanya Bundesliga"},d,now),null);
assert.equal(eventFor(row,{...d,odds:{...d.odds,updatedAt:"2026-11-26T14:59:00Z"}},now),null);
assert.equal(filterRows(rowsFor(d,now),"a",row.date,row.league,"evening").length,1);
assert.equal(filterRows(rowsFor(d,now),"","",row.league,"day").length,0);
assert.equal(topScores(0,0)[0].score,"0–0");
assert.equal(topScores(1.5,1)[0].score,"1–0");
assert.equal(topScores(null,1).length,0);
const fs=require("node:fs"),html=fs.readFileSync("index.html","utf8");
for(const x of ["matches","live","performance","settings","coupons"]){assert.ok(html.includes('id="view-'+x+'"'));assert.ok(html.includes('data-tab="'+x+'"'));}
assert.ok(html.includes("./legacy.html"));
console.log("Clean mobile tab, fixture identity and score tests passed");
const leagueData={prospective_leagues:{version:"4.88",updatedAt,mode:"research_only",decision:"PAS",realBettingEnabled:false,recorded:1,leagues:{"en.1":{recorded:1}}},prospective_validation:{updatedAt,recorded:1},snapshot_integrity:{updatedAt,status:"PASS",errors:[],reportTimestamps:{"prospective_leagues.json":updatedAt,"prospective_validation.json":updatedAt}}};
assert.equal(leagueReport(leagueData,now)["en.1"].recorded,1);
assert.equal(leagueReport(leagueData,now+1800001),null);
assert.equal(leagueReport({...leagueData,prospective_leagues:{...leagueData.prospective_leagues,recorded:2}},now),null);

const {fixtureCheck}=require("../mobile-v487.js");
const fixtureData={...d,fixture_coverage_audit:{version:"4.92",updatedAt,dailyUpdatedAt:updatedAt,mode:"research_only",decision:"PAS",archivesModified:false,dates:[row.date],rows:[{status:"date_difference",published:[row],espn:[{date:"2026-11-28"}]}]},snapshot_integrity:{...d.snapshot_integrity,reportTimestamps:{...d.snapshot_integrity.reportTimestamps,"fixture_coverage_audit.json":updatedAt}}};
assert.equal(fixtureCheck(row,fixtureData,now).sourceDate,"2026-11-28");
assert.equal(fixtureCheck(row,fixtureData,now+1800001),null);
assert.equal(fixtureCheck(row,{...fixtureData,fixture_coverage_audit:{...fixtureData.fixture_coverage_audit,dailyUpdatedAt:"wrong"}},now),null);

const {confirmedRows}=require("../mobile-v487.js");
const confirmed={...fixtureData,kickoff_confirmation:{version:"4.94",available:true,mode:"research_only",archivesModified:false,decision:"PAS",updatedAt,dailyUpdatedAt:updatedAt,coverageUpdatedAt:updatedAt,oddsUpdatedAt:updatedAt,rows:[{league:"en.1",match:"A – B",date:row.date,kickoff:event.kickoff,oddsEventId:event.id,status:"agreed",published:[{...row,date:"2026-11-26"}]}]},snapshot_integrity:{...fixtureData.snapshot_integrity,reportTimestamps:{...fixtureData.snapshot_integrity.reportTimestamps,"kickoff_confirmation.json":updatedAt}}};
const cr=confirmedRows(confirmed,now);
assert.equal(cr.length,1);assert.equal(cr[0].originalDate,"2026-11-26");assert.equal(cr[0].candidate,null);
assert.equal(confirmedRows(confirmed,now+1800001).length,0);
assert.equal(confirmedRows({...confirmed,kickoff_confirmation:{...confirmed.kickoff_confirmation,coverageUpdatedAt:"wrong"}},now).length,0);
assert.equal(confirmedRows({...confirmed,kickoff_confirmation:{...confirmed.kickoff_confirmation,rows:[...confirmed.kickoff_confirmation.rows,...confirmed.kickoff_confirmation.rows]}},now).length,0);
assert.ok(html.includes('id="fixture-mode"'));
console.log("Corroborated fixture view and duplicate/stale guards passed");

const {lastKnownSchedule,timeLabel}=require("../mobile-v487.js");
const history={...d,odds:{...d.odds,source:"The Odds API",region:"uk",errors:[]}};
const staleNow=now+3600000;
assert.equal(eventFor(row,history,staleNow),null);
assert.equal(lastKnownSchedule(row,history,staleNow).kickoff,event.kickoff);
assert.equal(timeLabel(rowsFor(history,staleNow)[0]),"21:00 TSİ · Son bilinen");
assert.equal(filterRows(rowsFor(history,staleNow),"","","","evening").length,1);
assert.equal(lastKnownSchedule(row,history,now+86400001),null);
assert.equal(lastKnownSchedule(row,history,Date.parse(event.kickoff)),null);
assert.equal(lastKnownSchedule(row,{...history,odds:{...history.odds,events:[event,event]}},staleNow),null);
assert.equal(lastKnownSchedule(row,{...history,odds:{...history.odds,errors:["source failed"]}},staleNow),null);
assert.equal(lastKnownSchedule(row,{...history,odds:{...history.odds,updatedAt:"2026-11-26T14:59:00Z"}},staleNow),null);
console.log("Last known schedule: stale odds separation, time filters, identity and expiry passed");

const pastConfirmed=confirmedRows(confirmed,staleNow,true);
assert.equal(pastConfirmed.length,1);
assert.equal(pastConfirmed[0].event,null);
assert.equal(pastConfirmed[0].candidate,null);
assert.equal(timeLabel(pastConfirmed[0]),"21:00 TSİ · Son bilinen");
assert.equal(confirmedRows(confirmed,now+86400001,true).length,0);
assert.equal(confirmedRows({...confirmed,kickoff_confirmation:{...confirmed.kickoff_confirmation,coverageUpdatedAt:"wrong"}},staleNow,true).length,0);
assert.ok(html.includes('value="last-confirmed"'));
console.log("Last-known corroborated fixture view passed");

const {researchFor}=require("../mobile-v487.js");
const modelRow={...row,poisson:{over25:.6}};
const modelData={...history,model_research:{version:"4.21",updatedAt,sourceUpdatedAt:updatedAt,mode:"research_only",rhoFitted:false,modelCalibrated:false,realBettingEnabled:false,rows:[modelRow]},snapshot_integrity:{...history.snapshot_integrity,reportTimestamps:{...history.snapshot_integrity.reportTimestamps,"model_research.json":updatedAt}}};
assert.deepEqual(researchFor(row,modelData,now),modelRow);
assert.equal(researchFor(row,modelData,now+86400001),null);
assert.equal(researchFor(row,{...modelData,model_research:{...modelData.model_research,sourceUpdatedAt:"wrong"}},now),null);
assert.equal(researchFor(row,{...modelData,model_research:{...modelData.model_research,rows:[modelRow,modelRow]}},now),null);
console.log("Manifest-bound model research lookup passed");

const {historicalStatsFor}=require("../mobile-v487.js");
const statsRow={...row,home:{sample:0},away:{sample:0}};
const statsData={...history,football_statistics_pilot:{version:"5.09",updatedAt,dailyUpdatedAt:updatedAt,source:"football-data.co.uk",mode:"descriptive_research",predictionsEnabled:false,realBettingEnabled:false,groups:[{leagueName:row.league,error:null,rows:[statsRow]}]},snapshot_integrity:{...history.snapshot_integrity,reportTimestamps:{...history.snapshot_integrity.reportTimestamps,"football_statistics_pilot.json":updatedAt}}};
assert.deepEqual(historicalStatsFor(row,statsData,now),statsRow);
assert.equal(historicalStatsFor(row,statsData,now+86400001),null);
assert.equal(historicalStatsFor(row,{...statsData,football_statistics_pilot:{...statsData.football_statistics_pilot,dailyUpdatedAt:"wrong"}},now),null);

const {liveRows,acceptRadarReport}=require("../mobile-v487.js");
const liveRow={league:"en.1",eventId:"123",home:"A",away:"B",quality:"observation_ready",receivedAt:updatedAt,observation:{state:"in",score:[1,0],clock:"54'",metrics:{corners:[4,1],shots:[8,3],shotsOnTarget:[3,1],yellowCards:[1,0],redCards:[0,0],possession:[60,40]}}};
const liveReport={version:"5.15",mode:"live_analysis_quality_only",predictionsEnabled:false,sourceTimestampVerified:false,decision:"PAS",updatedAt,rows:[liveRow]};
assert.equal(liveRows(liveReport,now).length,1);
assert.equal(liveRows(liveReport,now+120001).length,0);
assert.equal(liveRows(liveReport,now-1).length,0);
assert.equal(liveRows({...liveReport,rows:[liveRow,liveRow]},now).length,0);
assert.equal(liveRows({...liveReport,predictionsEnabled:true},now).length,0);
assert.equal(liveRows({...liveReport,rows:[{...liveRow,quality:"stale_receipt"}]},now).length,0);
assert.equal(acceptRadarReport(undefined,liveReport,now),liveReport);
const nextRadar={...liveReport,updatedAt:new Date(now+1000).toISOString(),rows:[]};
assert.equal(acceptRadarReport(liveReport,nextRadar,now+1000),nextRadar);
assert.equal(acceptRadarReport(nextRadar,liveReport,now+1000),nextRadar);
assert.equal(acceptRadarReport(liveReport,nextRadar,now),liveReport);
assert.equal(acceptRadarReport(liveReport,{...nextRadar,predictionsEnabled:true},now+1000),liveReport);
console.log("Live observation freshness, monotonic publication and duplicate guards passed");

const {matchOverview,movementFor}=require("../mobile-v487.js");
const overview={...modelRow,expectedGoals:{home:1.5,away:1},scoreProbabilities:{homeWin:.48,draw:.26,awayWin:.26}};
const overviewData={...modelData,model_research:{...modelData.model_research,rows:[overview]}};
assert.deepEqual(matchOverview(row,overviewData,now),{result:[48,26,26],goals:[1.5,1]});
assert.deepEqual(matchOverview(row,overviewData,now+86400001),{result:null,goals:null});
assert.equal(matchOverview(row,{...overviewData,model_research:{...overviewData.model_research,rows:[{...overview,scoreProbabilities:{homeWin:.9,draw:.9,awayWin:.9}}]}},now).result,null);
assert.deepEqual(movementFor(row,d,now),[]);
console.log("Research overview and unavailable market movement guards passed");

const {statisticalExpectation}=require("../mobile-v487.js");
const ex={home:{metrics:{corners:{sample:10,forAverage:4.3,againstAverage:5.4}}},away:{metrics:{corners:{sample:10,forAverage:4.6,againstAverage:5.6}}}};
const e=statisticalExpectation(ex,"corners");
assert.ok(Math.abs(e.home-4.95)<1e-9&&Math.abs(e.away-5)<1e-9&&Math.abs(e.total-9.95)<1e-9);
assert.equal(statisticalExpectation(ex,"yellowCards"),null);
assert.equal(statisticalExpectation({...ex,away:{metrics:{corners:{...ex.away.metrics.corners,sample:4}}}},"corners"),null);
assert.equal(statisticalExpectation({...ex,away:{metrics:{corners:{...ex.away.metrics.corners,forAverage:null}}}},"corners"),null);
console.log("Descriptive match expectation arithmetic and sample safeguards passed");

const {formGoalAverages}=require("../mobile-v487.js");
const formSide={sample:2,goalsFor:3,goalsAgainst:1,rows:[{gf:2,ga:1},{gf:1,ga:0}]};
assert.deepEqual(formGoalAverages(formSide),{scored:1.5,conceded:.5,total:2,sample:2});
assert.equal(formGoalAverages({...formSide,sample:0}),null);
assert.equal(formGoalAverages({...formSide,goalsFor:5}),null);
assert.equal(formGoalAverages({...formSide,rows:[{gf:3,ga:1}]}),null);
console.log("Form goal average arithmetic and sample guards passed");

const {accuracyCounts,classificationFor}=require("../mobile-v487.js");
assert.equal(accuracyCounts({tested:4,correct:3,incorrect:1}).rate,75);
assert.equal(accuracyCounts({tested:0,correct:0,incorrect:0}).rate,null);
assert.equal(accuracyCounts({tested:4,correct:4,incorrect:1}),null);
assert.equal(classificationFor({tested:3,classification:{tested:4,correct:3,incorrect:1,threshold:.5,model:"candidate",descriptiveOnly:true}}),null);
assert.equal(classificationFor({tested:4,classification:{tested:4,correct:3,incorrect:1,threshold:.5,model:"candidate",descriptiveOnly:true}}).rate,75);
console.log("Research classification accuracy and empty/invalid count guards passed");

const {shadowHistory}=require("../mobile-v487.js");
const shEmpty={recorded:0,settled:0,pending:0,won:0,lost:0,winRate:null};
const shDone={recorded:3,settled:2,pending:1,won:1,lost:1,winRate:.5};
const sh={version:"4.8",mode:"shadow",liveEnabled:false,updatedAt,overall:shDone,bySize:{"1":shEmpty,"2":shDone,"3":shEmpty}};
assert.equal(shadowHistory(sh,now).total.rate,50);
assert.equal(shadowHistory({...sh,overall:shEmpty},now),null);
assert.equal(shadowHistory({...sh,liveEnabled:true},now),null);
assert.equal(shadowHistory({...sh,overall:{...shDone,winRate:.9}},now),null);
assert.equal(shadowHistory({...sh,overall:shEmpty,bySize:{"1":shEmpty,"2":shEmpty,"3":shEmpty}},now).total.rate,null);
console.log("Historical shadow summary count and rate guards passed");

const {mlResearchSummary}=require("../mobile-v487.js");
const mlHash="a".repeat(64);
const mlMeta={version:"6.59",model:"catboost",weight:.5,trainingMatches:1791,trainingSourceVerification:"single_source_only",trainingCutoff:"2024-07-01",modelSha256:mlHash,trainingFingerprint:"b".repeat(64),frozenAt:"2026-11-28T07:00:00Z",featureKeys:Array.from({length:119},(_,i)=>"f"+i)};
const mlF={league:"bel.1",date:"2026-11-29",home:"a",away:"b",eventId:"123",kickoff:"2026-11-29T15:00:00Z",recordedAt:"2026-11-28T08:00:00Z",policyVersion:"6.59",modelSha256:mlHash,featureCount:119,featureFingerprint:"c".repeat(64),trainingSourceVerification:"single_source_only",historyThrough:"2026-11-27",poisson:{over15:.8,over25:.5,btts:.4},catboost:{over15:.8,over25:.7,btts:.6},candidate:{over15:.8,over25:.6,btts:.5}};
const mlK=JSON.stringify([mlF.league,mlF.date,mlF.home,mlF.away]),mlNow=Date.parse("2026-12-01T08:00:00Z");
const mlLedger={version:"6.59",modelSha256:mlHash,forecasts:{[mlK]:mlF},settlements:{},quarantine:{}};
assert.equal(mlResearchSummary(mlLedger,mlMeta,mlNow).pending,1);
assert.equal(mlResearchSummary(mlLedger,mlMeta,mlNow).stats.over15.candidate.accuracyPct,null);
assert.equal(mlResearchSummary(mlLedger,{...mlMeta,modelSha256:"d".repeat(64)},mlNow),null);
const mlSettled={...mlLedger,settlements:{[mlK]:{eventId:"123",sources:["espn","football-data"],score:[2,1],settledAt:"2026-11-30T08:00:00Z"}}};
assert.equal(mlResearchSummary(mlSettled,mlMeta,mlNow).settled,1);
assert.equal(mlResearchSummary(mlSettled,mlMeta,mlNow).stats.over25.candidate.accuracyPct,100);
assert.equal(mlResearchSummary({...mlSettled,quarantine:{[mlK]:{}}},mlMeta,mlNow).settled,0);
assert.equal(mlResearchSummary({...mlLedger,forecasts:{[mlK]:{...mlF,candidate:{...mlF.candidate,btts:.9}}}},mlMeta,mlNow),null);
assert.equal(mlResearchSummary({...mlLedger,forecasts:{[mlK]:{...mlF,recordedAt:"2026-11-28T11:00:00+03:00"}}},{...mlMeta,frozenAt:"2026-11-28T10:00:00+03:00"},mlNow).pending,1);
assert.equal(mlResearchSummary({...mlLedger,forecasts:{[mlK]:{...mlF,eventId:"abc"}}},mlMeta,mlNow),null);
console.log("V6.61 separate ML research panel: cohort, chronology, empty metrics and quarantine tests passed");

const {observedTotalsFor}=require("../mobile-v487.js");
const ohNow=now,ohOld=new Date(now-3600000).toISOString();
const ohBook=Array.from({length:3},(_,i)=>({key:"b"+i,lines:[{point:2.5,over:1.8,under:2.1,lastUpdate:updatedAt}]}));
const ohData={...d,odds:{...d.odds,source:"The Odds API",region:"uk",market:"totals",errors:[],events:[{...event,bookmakers:ohBook}]}};
assert.equal(observedTotalsFor(row,ohData,ohNow,2.5).current,1.8);
assert.equal(observedTotalsFor(row,ohData,ohNow,2.5).dropPct,null);
ohData.observed_totals_report={version:"6.63",mode:"research_only",realBettingEnabled:false,firstObservedIsOpening:false,status:"observed",updatedAt,oddsUpdatedAt:updatedAt,events:[{eventId:event.id,point:2.5,books:ohBook.map(b=>({bookmaker:b.key,firstObserved:2,current:1.8,firstObservedAt:ohOld,currentLastUpdate:updatedAt,dropPct:10}))}]};
assert.ok(Math.abs(observedTotalsFor(row,ohData,ohNow,2.5).dropPct-10)<1e-9);
assert.equal(observedTotalsFor(row,ohData,ohNow+1800001,2.5),null);
const wrong={...ohData,observed_totals_report:{...ohData.observed_totals_report,oddsUpdatedAt:ohOld}};
assert.equal(observedTotalsFor(row,wrong,ohNow,2.5).dropPct,null);
const wrongBook={...ohData,observed_totals_report:{...ohData.observed_totals_report,events:[{...ohData.observed_totals_report.events[0],books:ohData.observed_totals_report.events[0].books.map(b=>({...b,current:1.9}))}]}};
assert.equal(observedTotalsFor(row,wrongBook,ohNow,2.5).dropPct,null);
console.log("V6.64 observed totals UI: current, matched history, stale and mismatch guards passed");

const mainMeta={...mlMeta,version:"6.67",trainingMatches:2848};
const mainF={...mlF,league:"en.1",policyVersion:"6.67"};
const mainK=JSON.stringify([mainF.league,mainF.date,mainF.home,mainF.away]);
const mainLedger={...mlLedger,version:"6.67",forecasts:{[mainK]:mainF}};
assert.equal(mlResearchSummary(mainLedger,mainMeta,mlNow,"main").pending,1);
assert.equal(mlResearchSummary(mainLedger,mainMeta,mlNow,"main").stats.over15.candidate.brier,null);
assert.equal(mlResearchSummary(mainLedger,mainMeta,mlNow),null);
assert.equal(mlResearchSummary(mlLedger,mlMeta,mlNow,"main"),null);
assert.equal(mlResearchSummary(mainLedger,{...mainMeta,trainingMatches:1791},mlNow,"main"),null);
console.log("V6.73 separate main research cohort validated");

const {matchedMlSummary}=require("../mobile-v487.js");
const pairRow={legacyVersion:"1.6",legacyKey:JSON.stringify([mainF.date,"İngiltere Premier Lig","A – B"]),legacyRecordedAt:"2026-11-27T08:00:00Z",pairedAt:"2026-11-28T09:00:00Z",forecastFingerprint:"a".repeat(64),legacy:{over15:.7,over25:.4,btts:.3},candidate:mainF.candidate};
const pairDoc={version:"6.69",modelSha256:mlHash,pairs:{[mainK]:pairRow}};
assert.equal(matchedMlSummary(pairDoc,mainLedger,mainMeta,mlNow).pending,1);
assert.equal(matchedMlSummary(pairDoc,mainLedger,mainMeta,mlNow).stats.over25.legacy.brier,null);
const mainDone={...mainLedger,settlements:{[mainK]:mlSettled.settlements[mlK]}};
const pairResult=matchedMlSummary(pairDoc,mainDone,mainMeta,mlNow);
assert.equal(pairResult.settled,1);
assert.equal(pairResult.stats.over25.legacy.accuracyPct,0);
assert.equal(pairResult.stats.over25.candidate.accuracyPct,100);
assert.equal(matchedMlSummary(pairDoc,{...mainDone,quarantine:{[mainK]:{}}},mainMeta,mlNow).settled,0);
assert.equal(matchedMlSummary({...pairDoc,pairs:{[mainK]:{...pairRow,pairedAt:"2026-11-30T08:00:00Z"}}},mainLedger,mainMeta,mlNow),null);
assert.equal(matchedMlSummary({...pairDoc,pairs:{[mainK]:{...pairRow,candidate:{...mainF.candidate,over25:.1}}}},mainLedger,mainMeta,mlNow),null);
console.log("V6.74 matched comparison checks passed");

const {marketCoverageSummary}=require("../mobile-v487.js");
const covAt="2026-11-28T12:00:00Z",covNow=Date.parse(covAt)+60000;
const covEvent={id:"cov",kickoff:"2026-11-28T15:00:00Z",bookmakers:["a","b","c"].map(key=>({key,lines:[{point:2.5,over:1.9,under:2,lastUpdate:covAt}]}))};
covEvent.bookmakers[0].lines.push({point:1.5,over:1.3,under:3,lastUpdate:covAt});
const covData={odds:{source:"The Odds API",region:"uk",market:"totals",errors:[],updatedAt:covAt,events:[covEvent]},snapshot_integrity:{status:"PASS",errors:[],updatedAt:covAt,reportTimestamps:{"odds.json":covAt}}};
const cov=marketCoverageSummary(covData,covNow);
assert.equal(cov.markets[1.5].observed,1);
assert.equal(cov.markets[1.5].currentThree,0);
assert.equal(cov.markets[2.5].currentThree,1);
assert.equal(cov.bttsRequested,false);
const staleCov=marketCoverageSummary(covData,covNow+1800000);
assert.equal(staleCov.markets[2.5].observed,1);
assert.equal(staleCov.markets[2.5].currentThree,null);
assert.equal(marketCoverageSummary({...covData,snapshot_integrity:null},covNow).markets[2.5].currentThree,null);
assert.equal(marketCoverageSummary({...covData,odds:{...covData.odds,events:[covEvent,covEvent]}},covNow).markets[2.5].observed,0);
assert.equal(marketCoverageSummary({...covData,odds:{...covData.odds,region:"tr"}},covNow),null);
console.log("V6.77 market coverage visibility checks passed");

const {extraMarketCoverage}=require("../mobile-v487.js");
const xEvent={...covEvent,league:"soccer_epl",home:"A",away:"B",over15:["a","b","c"].map(bookmaker=>({bookmaker,prices:{Over:1.4,Under:3},lastUpdate:covAt})),btts:[]};
const xReport={source:"The Odds API",region:"uk",mode:"research_only",decision:"PAS",quotaPolicyVersion:"6.89",quotaStatus:"reserve_preserved",paidRequestsAttempted:1,updatedAt:covAt,oddsSnapshotAt:covAt,errors:[],eventCount:1,events:[xEvent]};
const xData={...covData,odds:{...covData.odds,events:[xEvent]},extra_markets:xReport,extra_market_archive:{mode:"research_only",integrityVersion:"6.85",updatedAt:covAt,quarantine:{}},snapshot_integrity:{...covData.snapshot_integrity,reportTimestamps:{"odds.json":covAt,"extra_markets.json":covAt,"extra_market_archive.json":covAt}}};
assert.equal(extraMarketCoverage({},covNow).status,"not_published");
assert.equal(extraMarketCoverage(xData,covNow).markets.over15.currentThree,1);
assert.equal(extraMarketCoverage(xData,covNow).markets.btts.currentThree,0);
assert.equal(extraMarketCoverage(xData,covNow+1800000).markets.over15.currentThree,null);
assert.equal(extraMarketCoverage({...xData,extra_markets:{...xReport,oddsSnapshotAt:"2026-11-27T12:00:00Z"}},covNow).markets.over15.currentThree,null);
assert.equal(extraMarketCoverage({...xData,extra_market_archive:{...xData.extra_market_archive,quarantine:{cov:{}}}},covNow).markets.over15.currentThree,0);
assert.equal(extraMarketCoverage({...xData,extra_markets:{...xReport,quotaStatus:"quota_guard",events:[],eventCount:0,paidRequestsAttempted:0}},covNow).status,"quota_guard");
console.log("V6.90 extra market status, freshness and quarantine checks passed");

const {continuitySummary}=require("../mobile-v487.js");
const cStatus={version:"6.94",mode:"normal",reason:"collected",updatedAt:covAt,currentOddsAt:covAt,currentOddsUsable:true,archiveUsedForCurrentOdds:false,productionEnabled:false,errors:[],liveRemainingCredits:62,lastGoodAt:covAt,lastGoodEventCount:1};
const cData={...covData,odds_continuity:cStatus,snapshot_integrity:{...covData.snapshot_integrity,reportTimestamps:{"odds.json":covAt,"odds_continuity.json":covAt}}};
assert.equal(continuitySummary(cData,covNow).mode,"normal");
assert.equal(continuitySummary(cData,covNow+1800000).mode,"unknown");
const cFallback={...cData,odds_continuity:{...cStatus,mode:"fallback",reason:"quota_guard",currentOddsUsable:false,liveRemainingCredits:0}};
assert.equal(continuitySummary(cFallback,covNow).mode,"fallback");
assert.equal(continuitySummary(cFallback,covNow).balance,0);
assert.equal(continuitySummary(cFallback,covNow).current,false);
assert.equal(continuitySummary({...cData,odds_continuity:{...cStatus,currentOddsAt:"wrong"}},covNow).mode,"unknown");
assert.equal(continuitySummary({},covNow).mode,"unknown");
console.log("V6.95 continuity display: normal, fallback, stale and missing passed");

const {archivePerformance}=require("../mobile-v487.js");
const archiveMarket={tested:2,actualRate:50,classification:{threshold:.5,model:"archived_daily",descriptiveOnly:true,tested:2,correct:1,incorrect:1}};
const archiveData={performance:{version:"2.4",updatedAt,errors:[],overall:{recorded:3,settled:2,pending:1,markets:Object.fromEntries(["1.5 Üst","2.5 Üst","KG Var"].map(k=>[k,archiveMarket]))}},snapshot_integrity:{updatedAt,status:"PASS",errors:[],reportTimestamps:{"performance.json":updatedAt}}};
assert.equal(archivePerformance(archiveData,now).markets["KG Var"].accuracy.rate,50);
assert.equal(archivePerformance(archiveData,now+86400001),null);
assert.equal(archivePerformance({...archiveData,performance:{...archiveData.performance,overall:{...archiveData.performance.overall,pending:2}}},now),null);

const {groupMatchesByLeague}=require("../mobile-v487.js");
const leagueGroups=groupMatchesByLeague([{league:"Fransa Ligue 1",date:"2026-11-29"},{league:"Türkiye Süper Lig",date:"2026-11-29"},{league:"Fransa Ligue 1",date:"2026-11-30"}]);
assert.equal(leagueGroups.length,2);assert.equal(leagueGroups[0][0],"Türkiye Süper Lig");assert.equal(leagueGroups[1][1].length,2);

const {singleSourceSchedule}=require("../mobile-v487.js");
const turkeyRow={league:"Türkiye Süper Lig",date:"2026-11-27",match:"eyupspor – basaksehir",fixtureSource:"ESPN",fixtureKickoff:"2026-11-27T13:00:00Z"};
const turkeyData={daily:{updatedAt,upcoming:[turkeyRow],candidates:[]},snapshot_integrity:{updatedAt,status:"PASS",errors:[],reportTimestamps:{"daily.json":updatedAt}}};
assert.equal(timeLabel(rowsFor(turkeyData,now)[0]),"16:00 TSİ · ESPN (tek kaynak)");
assert.equal(singleSourceSchedule({...turkeyRow,fixtureKickoff:"2026-11-28T13:00:00Z"},turkeyData,now),null);
assert.equal(singleSourceSchedule({...turkeyRow,fixtureSource:"unknown"},turkeyData,now),null);
assert.equal(singleSourceSchedule(turkeyRow,turkeyData,now+86400001),null);

// Presentation-only logo lookup: same league, unique known identity.
{
 const {teamLogo}=require("../mobile-v487.js");
 const logo=id=>({id,url:"https://a.espncdn.com/i/teamlogos/soccer/500/"+id+".png"});
 const catalog={version:1,source:"ESPN team directory",leagues:{"Portekiz Primeira Liga":{"Maritimo":logo("123")},"Türkiye Süper Lig":{"Galatasaray":logo("456")},"Test":{"Équipe":logo("111"),"EQUIPE":logo("222")}}};
 assert.equal(teamLogo(catalog,"Portekiz Primeira Liga","CS Marítimo"),logo("123").url);
 assert.equal(teamLogo(catalog,"Türkiye Süper Lig","galatasaray"),logo("456").url);
 assert.equal(teamLogo(catalog,"Test","equipe"),null);
 assert.equal(teamLogo(catalog,"Other","CS Marítimo"),null);
}

// Calendar outcomes are separate research, never main performance settlement.
{
 const {calendarOutcomeResearch}=require("../mobile-v487.js");
 const t=Date.parse("2026-12-02T06:44:10Z"), updatedAt="2026-12-02T09:44:03+03:00";
 const report={version:"4.83",updatedAt,mode:"research_only",decision:"PAS",includedInMainValidation:false,uniqueEligibleEvents:18,quarantinedIdentities:0,conflictObservations:0,counts:{eligible_research:36}};
 const d={archive_calendar_outcome_status:report,snapshot_integrity:{status:"PASS",errors:[],updatedAt,reportTimestamps:{"archive_calendar_outcome_status.json":updatedAt}}};
 assert.equal(calendarOutcomeResearch(d,t).eligible,18);
 assert.equal(calendarOutcomeResearch(d,t+86400001),null);
 for(const patch of [{includedInMainValidation:true},{uniqueEligibleEvents:37},{conflictObservations:-1},{updatedAt:"2026-12-02T06:44:09Z"}])assert.equal(calendarOutcomeResearch({...d,archive_calendar_outcome_status:{...report,...patch}},t),null);
}

{
 const {calendarPendingScores}=require("../mobile-v487.js");
 const now=Date.parse("2026-12-04T06:24:00Z"),updatedAt="2026-12-04T06:16:30Z";
 const row={archive:"performance",league:"en.1",home:"Tottenham Hotspur FC",away:"Fulham FC",archivedDate:"2026-12-02",corroboratedDate:"2026-12-03",kickoff:"2026-12-03T20:00:00Z",recordedAt:"2026-11-26T13:53:31Z",eventId:"test",status:"incomplete",espn:[1,1]};
 const manual={eventId:"test",league:"en.1",date:"2026-12-03",home:row.home,away:row.away,score:[1,1],sources:["https://example.org/match","https://example.net/match"],observedAt:"2026-12-04T06:22:00Z"};
 const d={performance:{updatedAt,pendingEvidence:{details:[{date:row.archivedDate,league:"İngiltere Premier Lig",match:row.home+" – "+row.away}]}},archive_calendar_result_replay:{version:"4.72",mode:"research_only",decision:"PAS",updatedAt,rows:[row]},calendar_manual_score_evidence:{version:"1",mode:"research_only",includedInMainValidation:false,rows:[manual]},snapshot_integrity:{status:"PASS",errors:[],updatedAt,reportTimestamps:{"performance.json":updatedAt,"archive_calendar_result_replay.json":updatedAt}}};
 assert.equal(calendarPendingScores(d,now).rows.length,1);
 assert.equal(calendarPendingScores(d,now).unresolved,0);
 assert.equal(calendarPendingScores({...d,calendar_manual_score_evidence:{...d.calendar_manual_score_evidence,rows:[{...manual,score:[2,1]}]}},now).unresolved,1);
 assert.equal(calendarPendingScores({...d,archive_calendar_result_replay:{...d.archive_calendar_result_replay,rows:[{...row,status:"conflict"}]}},now).unresolved,1);
 assert.equal(calendarPendingScores({...d,archive_calendar_result_replay:{...d.archive_calendar_result_replay,rows:[row,row]}},now).unresolved,1);
 assert.equal(calendarPendingScores(d,now+86400001),null);
 assert.equal(calendarPendingScores({...d,archive_calendar_result_replay:{...d.archive_calendar_result_replay,rows:[{...row,status:"research_score_verified",verifiedScore:[1,1],sources:manual.sources}]}},now).rows.length,1);
}

{
 const {calendarOutcomeResearch}=require("../mobile-v487.js");
 const t=Date.parse("2026-12-04T06:22:00Z"),updatedAt="2026-12-04T06:16:30Z";
 const report={version:"4.83",updatedAt,mode:"research_only",decision:"PAS",includedInMainValidation:false,uniqueEligibleEvents:19,quarantinedIdentities:0,conflictObservations:0,counts:{eligible_research:38},metrics:{performance:{"1.5 Üst":{tested:19,classification:{threshold:.5,descriptiveOnly:true,tested:19,correct:14,incorrect:5}}}}};
 const d={archive_calendar_outcome_status:report,snapshot_integrity:{status:"PASS",errors:[],updatedAt,reportTimestamps:{"archive_calendar_outcome_status.json":updatedAt}}};
 assert.equal(calendarOutcomeResearch(d,t).markets["1.5 Üst"].correct,14);
 report.metrics.performance["1.5 Üst"].classification.correct=20;
 assert.equal(calendarOutcomeResearch(d,t).markets["1.5 Üst"],undefined);
}
