const {chromium}=require("playwright");
(async()=>{
 const browser=await chromium.launch({headless:true});
 try{
  const page=await browser.newPage();
  const origin="https://akinsaran35-design.github.io";
  await page.route(origin+"/ortak-analiz/__cors_probe__",r=>r.fulfill({status:200,contentType:"text/html",body:"<!doctype html><title>Origin test</title>"}));
  await page.goto(origin+"/ortak-analiz/__cors_probe__");
  const failures=[];
  page.on("requestfailed",req=>{if(req.url().startsWith("https://site.api.espn.com/"))failures.push(req.failure()?.errorText||"unknown");});
  const result=await page.evaluate(async()=>{
   const day=new Intl.DateTimeFormat("sv-SE",{timeZone:"Europe/Istanbul",year:"numeric",month:"2-digit",day:"2-digit"}).format(new Date()).replace(/-/g,"");
   const controller=new AbortController(),timer=setTimeout(()=>controller.abort(),10000);
   try{
    const r=await fetch("https://site.api.espn.com/apis/site/v2/sports/soccer/eng.1/scoreboard?dates="+day,{credentials:"omit",cache:"no-store",signal:controller.signal});
    const j=await r.json();
    return {accessible:r.ok&&Array.isArray(j.events),httpStatus:r.status,eventCount:Array.isArray(j.events)?j.events.length:null};
   }catch(e){return {accessible:false,error:e.name};}finally{clearTimeout(timer);}
  });
  const day=new Intl.DateTimeFormat("sv-SE",{timeZone:"Europe/Istanbul",year:"numeric",month:"2-digit",day:"2-digit"}).format(new Date()).replace(/-/g,"");
  let server;
  try{
   const response=await fetch("https://site.api.espn.com/apis/site/v2/sports/soccer/eng.1/scoreboard?dates="+day,{signal:AbortSignal.timeout(10000)});
   const payload=await response.json();
   server={accessible:response.ok&&Array.isArray(payload.events),httpStatus:response.status,allowOrigin:response.headers.get("access-control-allow-origin")};
  }catch(e){server={accessible:false,error:e.name,code:e.cause?.code||null};}
  console.log("DIRECT_RADAR_CORS",JSON.stringify({...result,requestFailures:failures.slice(0,5),server}));
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
