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
function totalCandidates(hist,home,away){
 const total=g=>g.home_score+g.away_score;
 const base=avg(hist.map(total));
 function team(t,venue,window,decay){
  const rows=hist.filter(g=>venue==='home'?g.home===t:venue==='away'?g.away===t:g.home===t||g.away===t).slice(-window);
  let sum=0,w=0;for(let i=0;i<rows.length;i++){const weight=decay**(rows.length-i-1);sum+=weight*total(rows[i]);w+=weight}
  return (sum+6*base)/(w+6);
 }
 return {recent5:(team(home,'all',5,1)+team(away,'all',5,1))/2,
 recent10Weighted:(team(home,'all',10,.9)+team(away,'all',10,.9))/2,
 venue15:(team(home,'home',15,1)+team(away,'away',15,1))/2};
}
const report=[];
for(const league of [...new Set(games.map(g=>g.league))]){
 const all=games.filter(g=>g.league===league);let n=0,win=0,brier=0,mae=0,marginMAE=0,baseWin=0,baseBrier=0,baseMAE=0;const totals={recent5:{ae:0,se:0,bias:0},recent10Weighted:{ae:0,se:0,bias:0},venue15:{ae:0,se:0,bias:0}};const candidates={elo:{correct:0,brier:0},ensemble:{correct:0,brier:0}};
 for(const g of all){
  const p=predict(league,g.home,g.away,g.date);if(!p)continue;
  const hist=all.filter(h=>h.date<g.date);const y=Number(g.home_score>g.away_score),actual=g.home_score+g.away_score;
  for(const [name,t] of Object.entries(totalCandidates(hist,g.home,g.away))){const e=t-actual;totals[name].ae+=Math.abs(e);totals[name].se+=e*e;totals[name].bias+=e}
  const elo=eloForecast(hist,g.home,g.away);
  for(const [name,q] of Object.entries({elo,ensemble:(elo+p.p)/2})){candidates[name].correct+=Number((q>=.5)===Boolean(y));candidates[name].brier+=(q-y)**2}
  const base=avg(hist.map(h=>Number(h.home_score>h.away_score))),baseTotal=avg(hist.map(h=>h.home_score+h.away_score));
  n++;win+=Number((p.p>=.5)===Boolean(y));brier+=(p.p-y)**2;mae+=Math.abs(p.total-actual);marginMAE+=Math.abs(p.margin-(g.home_score-g.away_score));baseWin+=Number((base>=.5)===Boolean(y));baseBrier+=(base-y)**2;baseMAE+=Math.abs(baseTotal-actual);
 }
 if(!n)throw Error("No eligible historical tests for "+league);
 report.push({league,available:all.length,tested:n,skipped:all.length-n,first:all[0].date,last:all.at(-1).date,model:{winner_accuracy:win/n,brier:brier/n,total_mae:mae/n,margin_mae:marginMAE/n},baseline:{winner_accuracy:baseWin/n,brier:baseBrier/n,total_mae:baseMAE/n},total_candidates:Object.fromEntries(Object.entries(totals).map(([k,v])=>[k,{total_mae:v.ae/n,total_rmse:Math.sqrt(v.se/n),bias:v.bias/n}])),candidates:Object.fromEntries(Object.entries(candidates).map(([k,v])=>[k,{winner_accuracy:v.correct/n,brier:v.brier/n}]))});
}
return {generated_at:new Date().toISOString(),method:"Walk-forward, strictly earlier match dates, same league only; fixed Elo K=24 and home advantage=55; equal blend; fixed total-score candidates with six league-average pseudo-observations; no historical market lines",dataset_count:games.length,leagues:report};
`);
const report=run(document,{addEventListener(){}},{},{protocol:"https:"},()=>({matches:false}),dataset);
assert.equal(report.leagues.reduce((s,l)=>s+l.available,0),dataset.length);
for(const l of report.leagues){assert.ok(l.tested>0&&l.tested+l.skipped===l.available);for(const v of Object.values(l.model))assert.ok(Number.isFinite(v))}
fs.writeFileSync(path.join(__dirname,'backtest-report.json'),JSON.stringify(report,null,2)+'\n');
console.log(JSON.stringify(report,null,2));
