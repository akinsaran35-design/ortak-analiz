const assert=require("node:assert/strict");
const {parse,collect,visible,CODES,retryDelay,parseStats,collectStats}=require("../direct-radar-v727.js");
const now=Date.parse("2026-11-28T12:00:00Z"),day="2026-11-28";
function event(id="1"){
 return {id,date:"2026-11-28T11:00:00Z",competitions:[{date:"2026-11-28T11:00:00Z",status:{type:{state:"in"},displayClock:"60'"},competitors:[{homeAway:"home",team:{displayName:"A"},score:"1"},{homeAway:"away",team:{displayName:"B"},score:"0"}]}]};
}
(async()=>{
 assert.equal(CODES.length,30);
 assert.equal(new Set(CODES).size,30);
 assert.deepEqual(parse({events:[event()]},day,now),[{id:"1",home:"A",away:"B",score:[1,0],clock:"60'",kickoff:Date.parse("2026-11-28T11:00:00Z")}]);
 assert.deepEqual(parse({events:[event(),event()]},day,now),[]);
 const e=event();e.competitions[0].status.type.state="post";assert.equal(parse({events:[e]},day,now).length,0);
 const bad=event();bad.competitions[0].competitors[0].score="";assert.equal(parse({events:[bad]},day,now).length,0);
 assert.equal(parse({events:[event()]},"2026-11-27",now).length,0);
 assert.throws(()=>parse({},day,now));
 const urls=[];
 const report=await collect(async(url,opts)=>{
   urls.push(url);assert.equal(opts.credentials,"omit");assert.equal(opts.cache,"no-store");
   if(url.includes("/eng.2/"))throw Error("network");
   return {ok:true,json:async()=>({events:[event()]})};
 },()=>now,["eng.1","eng.2"]);
 assert.equal(urls.length,2);assert.equal(report.results[1].ok,false);assert.equal(visible(report,now).length,1);
 assert.equal(visible(report,now+120001).length,0);assert.equal(visible(report,now-1).length,0);
 assert.equal(report.predictionsEnabled,false);
 assert.equal(retryDelay(report),120000);
 assert.equal(retryDelay({results:[{ok:false}]}),900000);
 assert.equal(retryDelay({results:[{ok:false}]},true),60000);
 const midnight=Date.parse("2026-11-29T00:10:00+03:00"),previousEvent=event("9");
 previousEvent.date=previousEvent.competitions[0].date="2026-11-28T20:30:00Z";
 const queries=[];
 const carry=await collect(async url=>{queries.push(url);return {ok:true,json:async()=>({events:[previousEvent]})};},()=>midnight,["eng.1"]);
 assert.equal(queries.length,2);
 assert.ok(queries.some(x=>x.endsWith("20261128")));
 assert.equal(visible(carry,midnight).length,1);
 assert.equal(visible(carry,midnight)[0].id,"9");
 const duplicate={...carry,results:[...carry.results,...carry.results]};
 assert.equal(visible(duplicate,midnight).length,0);
 const observed=visible(report,now)[0];
 const comp=event().competitions[0];comp.id="1";comp.competitors[0].team.id="11";comp.competitors[1].team.id="22";
 const summary={header:{competitions:[comp]},boxscore:{teams:[{team:{id:"22"},statistics:[{name:"totalShots",displayValue:"4"},{name:"wonCorners",displayValue:"1"}]},{team:{id:"11"},statistics:[{name:"totalShots",displayValue:"8"},{name:"wonCorners",displayValue:"3"},{name:"yellowCards",displayValue:"0"}]}]}};
 assert.deepEqual(parseStats(summary,observed).metrics,{wonCorners:[3,1],totalShots:[8,4]});
 assert.throws(()=>parseStats(summary,{...observed,id:"2"}));
 assert.throws(()=>parseStats(summary,{...observed,kickoff:now}));
 const details=await collectStats(report,async url=>{assert.ok(url.endsWith("/summary?event=1"));return {ok:true,json:async()=>summary};},()=>now);
 assert.deepEqual(details["eng.1:1"].metrics.totalShots,[8,4]);
 assert.equal(details["eng.1:1"].metrics.yellowCards,undefined);
 assert.deepEqual(await collectStats(report,async()=>{throw Error("unavailable");},()=>now),{});
 console.log("Direct scoreboard tests passed");
})().catch(e=>{console.error(e);process.exitCode=1;});
