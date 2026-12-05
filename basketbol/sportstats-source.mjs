// Private-use export. Node 22+. Never commit keys or exported provider data.
import {writeFile,rename} from 'node:fs/promises';
import {pathToFileURL} from 'node:url';
export function validDate(s){return typeof s==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(s)&&Number.isFinite(Date.parse(s))&&new Date(s).toISOString().slice(0,10)===s}
export function normalize(g){
 if(g.status_code!=='finished'||g.sport&&g.sport!=='basketball')return null;
 const date=String(g.start_date||g.start_at||'').slice(0,10),h=g.home_team,a=g.away_team,id=g.match_id??g.id;
 const league=String(g.league_name||'').trim();
 if(!validDate(date)||!Number.isInteger(id)||id<=0||!Number.isInteger(g.league_id)||g.league_id<0||!league||!Number.isInteger(h?.id)||!Number.isInteger(a?.id)||h.id<=0||a.id<=0||h.id===a.id||![h.score,a.score].every(s=>Number.isInteger(s)&&s>=0&&s<=300)||h.score===a.score)throw Error('Invalid final match '+id);
 const name=t=>String(t.display_name||t.name||'').trim()||'Team '+t.id;
 return {date,league_id:g.league_id,league_name:league,home_id:h.id,away_id:a.id,home_name:name(h),away_name:name(a),home_score:h.score,away_score:a.score,source:'SportStatsAPI',source_id:String(id)};
}
export function consolidate(input){
 const ids=new Map(),teams=new Map(),leagues=new Map();
 for(const r of input.sort((a,b)=>a.date.localeCompare(b.date))){
  const old=ids.get(r.source_id);
  if(old&&['date','league_id','home_id','away_id','home_score','away_score'].some(k=>old[k]!==r[k]))throw Error('Conflicting duplicate '+r.source_id);
  ids.set(r.source_id,r);teams.set(r.home_id,r.home_name);teams.set(r.away_id,r.away_name);
  const lk=String(r.league_id)+':'+r.league_name;leagues.set(lk,r.league_name);
 }
 return [...ids.values()].map(r=>({date:r.date,league:'SS:'+r.league_id+':'+r.league_name,home:teams.get(r.home_id)+' ['+r.home_id+']',away:teams.get(r.away_id)+' ['+r.away_id+']',home_score:r.home_score,away_score:r.away_score,source:r.source,source_id:r.source_id})).sort((a,b)=>a.date.localeCompare(b.date))
}
async function main(){
 const key=process.env.SPORTSTATS_KEY;
 if(!key)throw Error('SPORTSTATS_KEY is required; no paid/keyless requests are made.');
 const [from,to,out='sportstats-private.json']=process.argv.slice(2);
 const today=new Date().toISOString().slice(0,10);
 if(!validDate(from)||!validDate(to)||from>to||to>=today||(Date.parse(to)-Date.parse(from))/86400000>6)throw Error('Supply a completed UTC date range of up to seven days.');
 if(!out.endsWith('.json')||out==='basketbol/games.json')throw Error('Use a separate private JSON output file.');
 let requests=0,offset=0,expected=null;const rows=[],seen=new Set(),credits=new Set(['Data: SportStatsAPI (https://sportstatsapi.com)']);
 while(true){
  if(++requests>80)throw Error('Private export request cap reached; shorten the date range.');
  if(requests>1)await new Promise(r=>setTimeout(r,13000));
  const url=new URL('https://api.sportstatsapi.com/api/v1/basketball/matches');
  for(const [k,v] of Object.entries({date_from:from,date_to:to,limit:100,offset,order:'asc'}))url.searchParams.set(k,String(v));
  const res=await fetch(url,{headers:{Authorization:'Bearer '+key,Accept:'application/json'},signal:AbortSignal.timeout(25000)});
  if(!res.ok)throw Error('SportStatsAPI HTTP '+res.status+'; no file changed.');
  const b=await res.json();if(b.success!==true||!Array.isArray(b.data)||!Number.isInteger(b.meta?.total)||b.meta.total<0||b.meta?.warnings?.length)throw Error('Invalid or partial provider response.');
  if(expected!==null&&expected!==b.meta.total)throw Error('Total changed while paging; retry later.');
  expected=b.meta.total;
  for(const g of b.data){const id=g.match_id??g.id;if(!Number.isInteger(id)||seen.has(id))throw Error('Repeated or missing provider match id');seen.add(id);const r=normalize(g);if(r){if(r.date<from||r.date>to)throw Error('Date filter not respected');rows.push(r)}}
  for(const a of [b.meta.attribution,...(b.meta.sources||[]).map(x=>x.attribution)])if(a)credits.add(a);
  offset+=b.data.length;if(offset===expected)break;if(offset>expected||!b.data.length)throw Error('Incomplete pagination');
 }
 const output=consolidate(rows);if(!output.length)throw Error('No verified finished results; no file changed.');
 await writeFile(out+'.tmp',JSON.stringify(output,null,2)+'\n',{mode:0o600});await rename(out+'.tmp',out);
 console.log(JSON.stringify({requests,source_matches:expected,finished:output.length,leagues:new Set(output.map(x=>x.league)).size,credits:[...credits]},null,2));
}
if(process.argv[1]&&import.meta.url===pathToFileURL(process.argv[1]).href)main().catch(e=>{console.error(e.message);process.exitCode=1});
