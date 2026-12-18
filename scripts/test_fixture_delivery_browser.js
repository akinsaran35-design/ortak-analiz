const assert=require("node:assert/strict");
const {chromium}=require("playwright");
const fs=require("node:fs");
const base=process.argv[2]||"http://127.0.0.1:8765/";
const publicSite=Boolean(process.argv[2]);
const dateTR=t=>new Intl.DateTimeFormat("sv-SE",{timeZone:"Europe/Istanbul",year:"numeric",month:"2-digit",day:"2-digit"}).format(new Date(t));
(async()=>{
 const browser=await chromium.launch();
 try{
  const now=Date.now(),date=dateTR(now+86400000),kickoff=date+"T20:00:00+03:00";
  let report={version:"1",source:"ESPN",predictionsEnabled:false,usedForSettlement:false,updatedAt:new Date(now).toISOString(),rows:[{date,league:"İspanya Kral Kupası",eventId:"123456",home:"Fixture Alpha",away:"Fixture Beta",kickoff,state:"pre",status:"STATUS_SCHEDULED"}]};
  if(publicSite){
   const response=await fetch(base+"independent_fixtures.json?verify="+now,{cache:"no-store"});
   if(!response.ok){
    const headers=Object.fromEntries(["content-type","etag","last-modified","age","x-cache","x-served-by","x-github-request-id"].map(k=>[k,response.headers.get(k)]));
    const bodyPreview=(await response.text()).slice(0,200).replace(/\s+/g," ");
    assert.fail("public fixture JSON HTTP "+response.status+" "+JSON.stringify({requestedUrl:base+"independent_fixtures.json?verify="+now,responseUrl:response.url,headers,bodyPreview}));
   }
   report=await response.json();
   assert.ok(Array.isArray(report.rows),"invalid published report");
   assert.ok(Date.parse(report.updatedAt)<=Date.now()&&Date.now()-Date.parse(report.updatedAt)<7200000,"stale published fixture");
  }
  const extras=new Set(["İspanya Kral Kupası","İngiltere Lig Kupası","İngiltere FA Cup","Portekiz Kupası","UEFA Şampiyonlar Ligi","UEFA Avrupa Ligi","UEFA Konferans Ligi","Suudi Arabistan Pro Ligi","Hindistan Süper Ligi","Avustralya A-League"]);
  const future=report.rows.filter(r=>Date.parse(r.kickoff)>Date.now()+60000);
  const target=future.find(r=>extras.has(r.league))||future[0];
  assert.ok(target,"no future source rows available to verify rendering");
  for(const fallback of [false,true]){
   const context=await browser.newContext({viewport:{width:393,height:852},isMobile:true,hasTouch:true,serviceWorkers:fallback?"block":"allow"});
   try{
    if(!publicSite){
     await context.route(/independent_fixtures\.json(?:\?|$)/,route=>route.fulfill(fallback?{status:404,body:"missing"}:{status:200,json:report}));
     if(fallback)await context.route(/(?:\/|\/index\.html)(?:\?|$)/,async route=>{
      if(!route.request().url().startsWith(base))return route.continue();
      const html=fs.readFileSync("index.html","utf8").replace('<script src="./money-v497.js','<script type="application/json" id="independent-fixtures-fallback">'+JSON.stringify(report)+'</script><script src="./money-v497.js');
      return route.fulfill({status:200,contentType:"text/html",body:html});
     });
    }else if(fallback){
     await context.route(/independent_fixtures\.json(?:\?|$)/,route=>route.fulfill({status:404,body:"missing"}));
    }
    const page=await context.newPage();
    await page.goto(base+"?fixtureTest="+Date.now(),{waitUntil:"domcontentloaded"});
    if(!fallback){
     await page.evaluate(()=>Promise.race([navigator.serviceWorker.ready,new Promise((_,reject)=>setTimeout(()=>reject(Error("service worker not ready")),15000))]));
     await page.reload({waitUntil:"domcontentloaded"});
    }
    await page.waitForFunction(()=>!document.querySelector("#refresh")?.disabled&&Array.from(document.querySelector("#date-filter")?.options||[]).length>=8,{},{timeout:35000});
    const filters=page.locator("#view-matches .filter-panel");
    if(!(await filters.evaluate(el=>el.open)))await filters.locator("summary").click();
    await page.locator("#fixture-mode").selectOption("all");
    await page.locator("#date-filter").selectOption(target.date);
    await page.locator("#league-filter").selectOption(target.league);
    const group=page.locator(".match-league-group:not(.extra-league-group)").filter({has:page.locator(".league-name").getByText(target.league,{exact:true})});
    await group.waitFor({state:"visible",timeout:20000});
    const card=group.locator(".match-card").filter({hasText:target.home}).filter({hasText:target.away});
    await card.waitFor({state:"visible",timeout:20000});
    assert.equal(await card.count(),1,"source match must render exactly once");
    await page.locator("#refresh").click();
    await page.waitForFunction(()=>!document.querySelector("#refresh")?.disabled,{},{timeout:35000});
    await card.waitFor({state:"visible",timeout:20000});
    assert.equal(await card.count(),1,"fixture must remain visible after refresh");
    console.log("PASS",fallback?"JSON 404 / embedded fallback":"normal service-worker reload",target.date,target.league,target.home,target.away);
   }finally{await context.close();}
  }
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1});
