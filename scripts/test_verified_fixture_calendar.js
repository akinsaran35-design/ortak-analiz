const assert=require("node:assert/strict");
const {verifiedFixtureRows}=require("../mobile-v487.js");
const now=Date.parse("2026-11-29T18:55:00+03:00");
const stamp="2026-11-29T18:54:05+03:00";
const league="İspanya La Liga";
const bad={date:"2026-11-29",league,match:"Elche CF – Club Atlético de Madrid"};
const good={date:"2026-11-29",league,match:"Celta Vigo – Villarreal"};
const old={date:"2026-11-29",league,match:"Valencia – Osasuna"};
const wrong={date:"2026-11-30",league,match:"A – B"};
const candidate=r=>({...r,markets:{"1.5 Üst":80}});
const daily={updatedAt:stamp,upcoming:[bad,good,old,wrong],candidates:[bad,good,old,wrong].map(candidate)};
const board={updatedAt:stamp,date:"2026-11-29",version:"4.90",mode:"scoreboard_snapshot",realTime:false,groups:[{league:"es.1",leagueName:league,error:null,invalid:0,rows:[
 {eventId:"1",home:"Celta Vigo",away:"Villarreal",kickoff:"2026-11-29T17:30:00Z",state:"pre",status:"STATUS_SCHEDULED"},
 {eventId:"2",home:"Valencia",away:"Osasuna",kickoff:"2026-11-29T13:00:00Z",state:"post",status:"STATUS_FULL_TIME"},
 {eventId:"3",home:"Real Sociedad",away:"Sevilla",kickoff:"2026-11-29T20:00:00Z",state:"pre",status:"STATUS_SCHEDULED"}
]}]};
const audit={updatedAt:stamp,dailyUpdatedAt:stamp,version:"4.92",mode:"research_only",archivesModified:false,source:"ESPN",dates:["2026-11-30","2026-12-01"],rows:[{league:"es.1",status:"date_difference",published:[wrong],espn:[{date:"2026-12-01",match:"A – B",kickoff:"2026-12-01T18:00:00Z",eventId:"4"}]}]};
const data={daily,scoreboard_snapshot:board,fixture_coverage_audit:audit,snapshot_integrity:{updatedAt:stamp,status:"PASS",errors:[],reportTimestamps:{"daily.json":stamp,"scoreboard_snapshot.json":stamp,"fixture_coverage_audit.json":stamp}}};
let rows=verifiedFixtureRows(data,now);
assert.deepEqual(rows.map(r=>r.match),["Celta Vigo – Villarreal","Real Sociedad – Sevilla","A – B"]);
assert.equal(rows[0].candidate.markets["1.5 Üst"],80);
assert.equal(rows[1].candidate,null);
assert.equal(rows[2].date,"2026-12-01");
assert.equal(rows[2].candidate,null);
assert.equal(verifiedFixtureRows(data,Date.parse("2026-11-29T20:31:00+03:00")).some(r=>r.match===good.match),false);
assert.equal(verifiedFixtureRows({...data,scoreboard_snapshot:null},now).some(r=>r.date==="2026-11-29"),false);
const invalid={...board,groups:[{...board.groups[0],invalid:1}]};
assert.equal(verifiedFixtureRows({...data,scoreboard_snapshot:invalid},now).some(r=>r.date==="2026-11-29"),false);
console.log("Verified fixture calendar tests passed");

const {displayTeamName,teamLogo}=require("../mobile-v487.js");
const catalog=require("../team_logos.json");
const tr="Türkiye Süper Lig";
for(const [key,label,id] of [["besiktas","Beşiktaş","1895"],["galatasaray","Galatasaray","432"],["goztepe","Göztepe","789"],["trabzonspor","Trabzonspor","997"],["fenerbahce","Fenerbahçe","436"]]){
 assert.equal(displayTeamName(tr,key),label);
 assert.equal(teamLogo(catalog,tr,key),"https://a.espncdn.com/i/teamlogos/soccer/500/"+id+".png");
}
assert.equal(displayTeamName(league,"besiktas"),"besiktas");
assert.equal(teamLogo(catalog,league,"besiktas"),null);
assert.equal(teamLogo({...catalog,leagues:{[tr]:{Besiktas:{id:"1",url:"https://a.espncdn.com/i/teamlogos/soccer/500/1.png"},"Beşiktaş":{id:"2",url:"https://a.espncdn.com/i/teamlogos/soccer/500/2.png"}}}},tr,"besiktas"),null);

const {validIndependentReport,selectIndependentReport,timeLabel}=require("../mobile-v487.js");
const report={version:"1",source:"ESPN",predictionsEnabled:false,usedForSettlement:false,updatedAt:new Date(now-3*3600000).toISOString(),rows:[{eventId:"999",league:"Cup",date:"2026-11-29",home:"X",away:"Y",kickoff:"2026-11-29T22:00:00+03:00",state:"pre",status:"STATUS_SCHEDULED"}]};
assert.equal(validIndependentReport(report,now),false);
assert.equal(selectIndependentReport(null,report,now),report);
const retained=verifiedFixtureRows({independent_fixtures:report},now);
assert.equal(retained.length,1);assert.equal(retained[0].fixtureStale,true);assert.equal(retained[0].candidate,null);assert.equal(retained[0].verifiedFixture,false);assert.match(timeLabel(retained[0]),/güncel değil/);
assert.equal(verifiedFixtureRows({independent_fixtures:{...report,updatedAt:new Date(now-25*3600000).toISOString()}},now).length,0);
assert.equal(selectIndependentReport(null,{...report,usedForSettlement:true},now),null);
