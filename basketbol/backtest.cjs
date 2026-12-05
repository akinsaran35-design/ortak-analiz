// Run after importing real games: node basketbol/backtest.cjs
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const read=n=>fs.readFileSync(path.join(__dirname,n),'utf8');
const dataset=JSON.parse(read('games.json'));
const script=read('index.html').match(/<script>([\s\S]*?)<\/script>/)[1];
const nodes=new Map();
const el=()=>({value:"",hidden:false,children:[],replaceChildren(){this.children=[]},append(...v){this.children.push(...v)}});
const document={getElementById(id){if(!nodes.has(id))nodes.set(id,el());return nodes.get(id)},createElement:el,createTextNode:x=>x};
const run=new Function("document","window","navigator","location","matchMedia","dataset",script+`
if(!Array.isArray(dataset)||!dataset.length||!dataset.every(g=>validate(g)&&finished(g)))throw Error("Invalid historical dataset");
const keys=new Set();for(const g of dataset){const k=JSON.stringify([g.date,g.league,g.home,g.away]);if(keys.has(k))throw Error("Duplicate match "+k);keys.add(k)}
games=dataset.slice().sort((a,b)=>a.date.localeCompare(b.date));
// Fixed candidate definitions, compared on exactly the same eligible games.
// No tuning on the evaluation outcomes.
function eloForecast(hist,home,away){
 const ratings=new Map(),get=t=>ratings.get(t)??1500;
 const prob=(h,a)=>1/(1+10**(-(get(h)-get(a)+55)/400));
 let i=0;
 while(i<hist.length){
  const day=hist[i].date,delta=new Map();
  while(i<hist.length&&hist[i].date===day){
   const g=hist[i++],p=prob(g.home,g.away),y=Number(g.home_score>g.away_score),d=24*(y-p);
   delta.set(g.home,(delta.get(g.home)||0)+d);delta.set(g.away,(delta.get(g.away)||0)-d);
  }
  for(const [t,d] of delta)ratings.set(t,get(t)+d);
 }
 return prob(home,away);
}
const report=[];
for(const league of [...new Set(games.map(g=>g.league))]){
 const all=games.filter(g=>g.league===league);let n=0,win=0,brier=0,mae=0,marginMAE=0,baseWin=0,baseBrier=0,baseMAE=0;const candidates={elo:{correct:0,brier:0},ensemble:{correct:0,brier:0}};
 for(const g of all){
  const p=predict(league,g.home,g.away,g.date);if(!p)continue;
  const hist=all.filter(h=>h.date<g.date);const y=Number(g.home_score>g.away_score),actual=g.home_score+g.away_score;
  const elo=eloForecast(hist,g.home,g.away);
  for(const [name,q] of Object.entries({elo,ensemble:(elo+p.p)/2})){candidates[name].correct+=Number((q>=.5)===Boolean(y));candidates[name].brier+=(q-y)**2}
  const base=avg(hist.map(h=>Number(h.home_score>h.away_score))),baseTotal=avg(hist.map(h=>h.home_score+h.away_score));
  n++;win+=Number((p.p>=.5)===Boolean(y));brier+=(p.p-y)**2;mae+=Math.abs(p.total-actual);marginMAE+=Math.abs(p.margin-(g.home_score-g.away_score));baseWin+=Number((base>=.5)===Boolean(y));baseBrier+=(base-y)**2;baseMAE+=Math.abs(baseTotal-actual);
 }
 if(!n)throw Error("No eligible historical tests for "+league);
 report.push({league,available:all.length,tested:n,skipped:all.length-n,first:all[0].date,last:all.at(-1).date,model:{winner_accuracy:win/n,brier:brier/n,total_mae:mae/n,margin_mae:marginMAE/n},baseline:{winner_accuracy:baseWin/n,brier:baseBrier/n,total_mae:baseMAE/n},candidates:Object.fromEntries(Object.entries(candidates).map(([k,v])=>[k,{winner_accuracy:v.correct/n,brier:v.brier/n}]))});
}
return {generated_at:new Date().toISOString(),method:"Walk-forward, strictly earlier match dates, same league only; fixed Elo K=24 and home advantage=55; equal blend; no historical market lines",dataset_count:games.length,leagues:report};
`);
const report=run(document,{addEventListener(){}},{},{protocol:"https:"},()=>({matches:false}),dataset);
assert.equal(report.leagues.reduce((s,l)=>s+l.available,0),dataset.length);
for(const l of report.leagues){assert.ok(l.tested>0&&l.tested+l.skipped===l.available);for(const v of Object.values(l.model))assert.ok(Number.isFinite(v))}
fs.writeFileSync(path.join(__dirname,'backtest-report.json'),JSON.stringify(report,null,2)+'\n');
console.log(JSON.stringify(report,null,2));
