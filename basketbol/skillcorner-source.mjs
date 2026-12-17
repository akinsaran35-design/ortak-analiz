// SkillCorner open data: https://github.com/SkillCorner/opendata-basketball
// Import only for authorized research; do not automatically publish provider records.
import {writeFile,rename} from 'node:fs/promises';
import {pathToFileURL} from 'node:url';
export function normalize(rows){
 if(!Array.isArray(rows)||!rows.length)throw Error('Empty ACB dataset');
 const ids=new Set(),out=[];
 for(const g of rows){
  if(g.status!=='closed'||g.competition_id!==8)continue;
  const date=String(g.date_time).slice(0,10),h=g.home_team,a=g.away_team;
  if(!/^\d{4}-\d{2}-\d{2}$/.test(date)||!Number.isFinite(Date.parse(date))||new Date(date).toISOString().slice(0,10)!==date||date>=new Date().toISOString().slice(0,10)||!Number.isInteger(g.id)||ids.has(g.id)||!Number.isInteger(h?.id)||!Number.isInteger(a?.id)||h.id===a.id||![h.name,a.name].every(n=>typeof n==='string'&&n.trim())||![g.home_score,g.away_score].every(n=>Number.isInteger(n)&&n>=0&&n<=300)||g.home_score===g.away_score)throw Error('Invalid ACB match '+g.id);
  ids.add(g.id);out.push({date,league:'ES:ACB',home:h.name+' ['+h.id+']',away:a.name+' ['+a.id+']',home_score:g.home_score,away_score:g.away_score,source:'SkillCorner',source_id:String(g.id),season:g.season});
 }
 if(!out.length)throw Error('No closed ACB games');
 return out.sort((a,b)=>a.date.localeCompare(b.date));
}
async function main(){
 const response=await fetch('https://raw.githubusercontent.com/SkillCorner/opendata-basketball/main/data/matches.json',{signal:AbortSignal.timeout(25000)});
 if(!response.ok)throw Error('SkillCorner HTTP '+response.status);
 const rows=normalize(await response.json());
 const out=new URL('./acb-private.json',import.meta.url),tmp=new URL('./acb-private.tmp.json',import.meta.url);
 await writeFile(tmp,JSON.stringify(rows,null,2)+'\n',{mode:0o600});await rename(tmp,out);
 console.log(JSON.stringify({league:'ES:ACB',matches:rows.length,teams:new Set(rows.flatMap(g=>[g.home,g.away])).size,source:'SkillCorner',eligible_for_model:rows.length>=20},null,2));
}
if(process.argv[1]&&import.meta.url===pathToFileURL(process.argv[1]).href)main().catch(e=>{console.error(e.message);process.exitCode=1});
