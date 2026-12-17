// TBF official app backend; route reference: sportsdataverse/hoopR R/tbf_utils.R.
// Private research only; review provider terms before distribution.
import {writeFile,rename} from 'node:fs/promises';
import {pathToFileURL} from 'node:url';
const base='https://miniappapi.tbf.org.tr/webapi-service/api';
const int=x=>typeof x==='number'&&Number.isSafeInteger(x)?x:typeof x==='string'&&/^\d+$/.test(x)?Number(x):NaN;
export function normalize(g,comp,sid,aid,year,today){
 if(int(g.activityId)!==aid||int(g.seasonId)!==sid)throw Error('Wrong league or season');
 if(int(g.matchStatusId)!==1)return null;
 const date=String(g.matchDateOnly||g.matchDate||'').slice(0,10),h=g.homeTeam,a=g.awayTeam,hs=int(h?.score),as=int(a?.score),id=int(g.matchId);
 if(!/^\d{4}-\d{2}-\d{2}$/.test(date)||!Number.isFinite(Date.parse(date))||new Date(date).toISOString().slice(0,10)!==date||!Number.isSafeInteger(id)||id<=0||![h?.id,a?.id].every(x=>Number.isSafeInteger(int(x))&&int(x)>0)||int(h.id)===int(a.id)||![h.name,a.name].every(x=>typeof x==='string'&&x.trim())||![hs,as].every(x=>Number.isInteger(x)&&x>=0&&x<=300)||hs===as)throw Error('Invalid final game '+id);
 if(date>=today)return null;
 // Registration IDs change every season. Keep season-specific identities until a club crosswalk is verified.
 const team=t=>t.name.trim()+' ['+year+':'+int(t.id)+']';
 return {date,league:'TR:'+comp.toUpperCase(),home:team(h),away:team(a),home_score:hs,away_score:as,source:'TBF',source_id:String(id),season:year};
}
async function main(){
 const [comp='bsl',ys='2027',ws='3']=process.argv.slice(2),year=Number(ys),limit=Number(ws);
 if(!['bsl','tbl','kbsl'].includes(comp)||!Number.isInteger(year)||year<2020||year>2030||!Number.isInteger(limit)||limit<1||limit>40)throw Error('Invalid league, season or week limit');
 let requests=0;
 async function get(path,params){
  if(++requests>42)throw Error('Request cap');
  if(requests>1)await new Promise(r=>setTimeout(r,2500));
  const url=new URL(base+path);for(const [k,v] of Object.entries(params))url.searchParams.set(k,String(v));
  let res;
  for(let attempt=0;attempt<3;attempt++){
   try{res=await fetch(url,{redirect:'error',signal:AbortSignal.timeout(30000),headers:{Accept:'application/json'}})}
   catch(e){if(attempt===2||/redirect/i.test(String(e.cause?.message||e.message)))throw e;await new Promise(r=>setTimeout(r,5000*(attempt+1)));continue}
   if(![502,503,504].includes(res.status)||attempt===2)break;
   await res.body?.cancel();await new Promise(r=>setTimeout(r,5000*(attempt+1)));
  }
  if(!res.ok)throw Error('TBF HTTP '+res.status);
  const b=await res.json();if(b.isSuccess!==true||b.problemDetails!=null||!Array.isArray(b.data))throw Error('Invalid TBF response');
  return b;
 }
 const seasons=(await get('/League/get-leagues-and-seasons-by-prefix',{prefix:comp})).data;
 const hits=seasons.filter(r=>String(r.url).startsWith(comp+'-')&&String(r.sezon).trim().endsWith(String(year)));
 if(hits.length!==1)throw Error('Season not unique');
 const sid=int(hits[0].sezon_ID),aid=int(hits[0].faaliyet_ID);
 if(!Number.isSafeInteger(sid)||!Number.isSafeInteger(aid))throw Error('Invalid season IDs');
 const weeks=(await get('/League/get-league-weeks',{seasonId:sid,leagueId:aid})).data;
 const selected=[...new Set(weeks.map(w=>w.sezon_Hafta==null?'None':String(w.sezon_Hafta)))].slice(0,limit);
 if(!selected.length)throw Error('No weeks');
 const today=new Date().toLocaleDateString('sv-SE',{timeZone:'Europe/Istanbul'}),out=new Map();
 for(const week of selected){
  const b=await get('/Match/get-all-matches-for-filter',{ActivityId:aid,WeekFilter:week,Page:1,PageSize:-1});
  if(b.hasNextPage!==false||int(b.count)!==b.data.length||new Set(b.data.map(g=>String(g.week))).size>1)throw Error('Incomplete or mixed week');
  for(const g of b.data){const r=normalize(g,comp,sid,aid,year,today);if(!r)continue;const old=out.get(r.source_id);if(old&&JSON.stringify(old)!==JSON.stringify(r))throw Error('Conflicting match');out.set(r.source_id,r)}
 }
 if(!out.size)throw Error('No finished games');
 const rows=[...out.values()].sort((a,b)=>a.date.localeCompare(b.date)),file=new URL('./tbf-'+comp+'-'+year+'-private.json',import.meta.url),tmp=new URL('./tbf-'+comp+'-'+year+'-private.tmp.json',import.meta.url);
 await writeFile(tmp,JSON.stringify(rows,null,2)+'\n',{mode:0o600});await rename(tmp,file);
 console.log(JSON.stringify({league:comp,year,weeks:selected.length,available_weeks:weeks.length,matches:rows.length,requests},null,2));
}
if(process.argv[1]&&import.meta.url===pathToFileURL(process.argv[1]).href)main().catch(e=>{console.error(e.message);process.exitCode=1});
