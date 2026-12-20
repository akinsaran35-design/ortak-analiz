const assert=require("node:assert/strict");
const {validIndependentReport,selectIndependentReport,verifiedFixtureRows}=require("../mobile-v487.js");
const now=Date.parse("2026-12-15T10:05:00Z");
const report={version:"1",source:"ESPN",predictionsEnabled:false,usedForSettlement:false,updatedAt:new Date(now-1000).toISOString(),rows:[{date:"2026-12-15",league:"İspanya Kral Kupası",eventId:"101",home:"Alpha",away:"Beta",kickoff:"2026-12-15T18:00:00Z",state:"pre",status:"STATUS_SCHEDULED"}]};
assert.equal(selectIndependentReport(null,report,now),report);
assert.equal(validIndependentReport({...report,predictionsEnabled:true},now),false);
const stale={...report,updatedAt:new Date(now-7200000).toISOString()};
assert.equal(validIndependentReport(stale,now),false);
assert.equal(selectIndependentReport(null,stale,now),stale);
assert.equal(verifiedFixtureRows({independent_fixtures:stale},now)[0].fixtureStale,true);
assert.equal(selectIndependentReport(null,{...report,updatedAt:new Date(now-86400000).toISOString()},now),null);
assert.equal(selectIndependentReport(report,stale,now),report);
const rows=verifiedFixtureRows({independent_fixtures:report},now);
assert.equal(rows.length,1);
assert.equal(rows[0].league,"İspanya Kral Kupası");
assert.equal(rows[0].candidate,null);
console.log("Independent fixture fallback and schedule-only rows passed");

const main={...report.rows[0],league:"İngiltere Premier Lig",home:"Alpha FC",away:"Beta"};
const upcoming={date:main.date,league:main.league,match:"Alpha FC – Beta",fixtureSource:"ESPN",fixtureEventId:main.eventId,fixtureKickoff:main.kickoff};
const candidate={date:upcoming.date,league:upcoming.league,match:upcoming.match,markets:{"1.5 Üst":70,"2.5 Üst":50,"KG Var":45}};
const snapshot={status:"PASS",errors:[],updatedAt:report.updatedAt,reportTimestamps:{"daily.json":report.updatedAt}};
const data={daily:{updatedAt:report.updatedAt,upcoming:[upcoming],candidates:[candidate]},snapshot_integrity:snapshot,independent_fixtures:{...report,rows:[main]}};
assert.equal(verifiedFixtureRows(data,now)[0].candidate,candidate);
for(const change of [{eventId:"999"},{kickoff:"2026-12-15T19:00:00Z"},{home:"Different FC"},{league:"İngiltere Lig Kupası"}]){
 const mismatched={...data,independent_fixtures:{...report,rows:[{...main,...change}]}};
 assert.equal(verifiedFixtureRows(mismatched,now)[0].candidate,null);
}
assert.equal(verifiedFixtureRows({...data,snapshot_integrity:{...snapshot,status:"FAIL"}},now)[0].candidate,null);
const duplicate={...data,daily:{...data.daily,candidates:[candidate,candidate]}};
assert.equal(verifiedFixtureRows(duplicate,now)[0].candidate,null);
console.log("Existing model restored only for exact audited fixture identity");

const dutch={...main,league:"Hollanda Eredivisie",home:"Feyenoord Rotterdam",away:"FC Twente '65"};
const dutchUpcoming={...upcoming,league:dutch.league,match:dutch.home+" – "+dutch.away};
const dutchCandidate={...candidate,league:dutch.league,match:dutchUpcoming.match};
const dutchData={...data,daily:{...data.daily,upcoming:[dutchUpcoming],candidates:[dutchCandidate]},independent_fixtures:{...report,rows:[{...dutch,away:"FC Twente"}]}};
assert.equal(verifiedFixtureRows(dutchData,now)[0].candidate,dutchCandidate);
assert.equal(verifiedFixtureRows({...dutchData,independent_fixtures:{...report,rows:[{...dutch,away:"Ajax"}]}},now)[0].candidate,null);
console.log("Dutch aliases preserve forecasts without accepting unrelated teams");
