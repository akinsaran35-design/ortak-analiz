// Controlled private research import; no public data publication.
import {readFile,writeFile,rename} from 'node:fs/promises';
import {providerPair} from './boxscore-probe.mjs';
const games=JSON.parse(await readFile(new URL('./games.json',import.meta.url),'utf8'));
const limit=Number(process.env.BOXSCORE_LIMIT||8);
if(!Number.isInteger(limit)||limit<2||limit>40)throw Error('Batch limit must be 2–40');
const ids=new Set();
for(const g of games){
 if(!['E','U'].includes(g.competition)||!new RegExp('^'+g.competition+'[0-9]{4}$').test(g.season)||!/^\d{1,4}$/.test(g.game_code))throw Error('Invalid game identity');
 const k=g.season+':'+g.game_code;if(ids.has(k))throw Error('Duplicate game identity');ids.add(k);
}
const path=new URL('./boxscores-private.json',import.meta.url),tmp=new URL('./boxscores-private.tmp.json',import.meta.url);
let prior=[];try{prior=JSON.parse(await readFile(path,'utf8'))}catch(e){if(e.code!=='ENOENT')throw e}
const byId=new Map(games.map(g=>[g.season+':'+g.game_code,g]));
const saved=new Map();
for(const x of prior){const g=byId.get(x.key);if(g&&x.home_score===g.home_score&&x.away_score===g.away_score&&x.date===g.date&&x.home===g.home&&x.away===g.away&&Number.isFinite(x.metrics?.estimated_game_possessions))saved.set(x.key,x)}
const queues=['E','U'].map(c=>games.filter(g=>g.competition===c&&!saved.has(g.season+':'+g.game_code)).sort((a,b)=>b.date.localeCompare(a.date)));
const batch=[];while(batch.length<limit&&queues.some(q=>q.length)){for(const q of queues)if(q.length&&batch.length<limit)batch.push(q.shift())}
let accepted=0;const rejected=[];
for(const g of batch){
 const key=g.season+':'+g.game_code;
 try{
  const url='https://api-live.euroleague.net/v2/competitions/'+g.competition+'/seasons/'+g.season+'/games/'+g.game_code+'/stats';
  const res=await fetch(url,{headers:{Accept:'application/json'},signal:AbortSignal.timeout(25000)});
  if(res.status===429||res.status===403){console.log('Provider limit/access restriction; stopping batch');break}
  if(!res.ok)throw Error('HTTP '+res.status);
  const m=providerPair(await res.json());
  if(m.home_points!==g.home_score||m.away_points!==g.away_score)throw Error('Final score mismatch');
  saved.set(key,{key,date:g.date,league:g.league,home:g.home,away:g.away,home_score:g.home_score,away_score:g.away_score,metrics:m});accepted++;
 }catch(e){rejected.push({key,reason:e.message})}
 await new Promise(r=>setTimeout(r,7500));
}
const output=[...saved.values()].sort((a,b)=>a.date.localeCompare(b.date)||a.key.localeCompare(b.key));
if(!output.length)throw Error('No validated boxscores; file unchanged');
await writeFile(tmp,JSON.stringify(output,null,2)+'\n',{mode:0o600});await rename(tmp,path);
console.log(JSON.stringify({eligible:games.length,requested:batch.length,newly_validated:accepted,cumulative:output.length,coverage:output.length/games.length,rejected,leagues:Object.fromEntries(['EU:EuroLeague','EU:EuroCup'].map(l=>[l,output.filter(x=>x.league===l).length]))},null,2));
if(rejected.length||accepted<batch.length)process.exitCode=1;
