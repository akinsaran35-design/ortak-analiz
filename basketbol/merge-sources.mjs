// Merge independently acquired, authorized historical JSON exports for local analysis.
import {readFile,writeFile,rename} from 'node:fs/promises';
import {pathToFileURL} from 'node:url';
export function mergeDatasets(inputs){
 const matches=new Map(),coverage=new Map();
 for(const rows of inputs){
  if(!Array.isArray(rows)||!rows.length)throw Error('Empty or invalid input');
  for(const r of rows){
   if(!r||typeof r.date!=='string'||!/^\d{4}-\d{2}-\d{2}$/.test(r.date)||!Number.isFinite(Date.parse(r.date))||new Date(r.date).toISOString().slice(0,10)!==r.date||r.date>=new Date().toISOString().slice(0,10)||!['league','home','away'].every(k=>typeof r[k]==='string'&&r[k].trim())||r.home.trim()===r.away.trim()||![r.home_score,r.away_score].every(x=>Number.isInteger(x)&&x>=0&&x<=300)||r.home_score===r.away_score)throw Error('Invalid historical game');
   const g={...r,league:r.league.trim(),home:r.home.trim(),away:r.away.trim()};
   const key=JSON.stringify([g.league,g.date,g.home,g.away]);
   const old=matches.get(key);
   if(old&&(old.home_score!==g.home_score||old.away_score!==g.away_score))throw Error('Conflicting scores: '+key);
   if(!old){matches.set(key,g);coverage.set(g.league,(coverage.get(g.league)||0)+1)}
  }
 }
 return {games:[...matches.values()].sort((a,b)=>a.date.localeCompare(b.date)),coverage:Object.fromEntries(coverage)};
}
async function main(){
 const [out,...files]=process.argv.slice(2);
 if(!out||!out.endsWith('.json')||files.length<2||files.includes(out))throw Error('Usage: node merge-sources.mjs combined-private.json source1.json source2.json');
 const result=mergeDatasets(await Promise.all(files.map(async f=>JSON.parse(await readFile(f,'utf8')))));
 await writeFile(out+'.tmp',JSON.stringify(result.games,null,2)+'\n',{mode:0o600});await rename(out+'.tmp',out);
 console.log(JSON.stringify({matches:result.games.length,leagues:result.coverage},null,2));
}
if(process.argv[1]&&import.meta.url===pathToFileURL(process.argv[1]).href)main().catch(e=>{console.error(e.message);process.exitCode=1});
