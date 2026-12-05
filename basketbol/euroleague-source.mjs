// Node 20+, standard library only. Run manually: node basketbol/euroleague-source.mjs
import {writeFile,rename} from 'node:fs/promises';
function normalize(g,competition,year){
 // The API documents "played" as the completed-game indicator. Do not require an undocumented enum representation.
 if(g.played!==true || g.local?.club?.isVirtual===true || g.road?.club?.isVirtual===true)return null;
 const status=String(g.gameStatus?.code??g.gameStatus?.name??g.gameStatus??'').trim().toLowerCase();
 if(/^(scheduled|live|inprogress|in.progress|cancelled|canceled|postponed|abandoned)$/.test(status))return null;
 // Exclude same-day and future rows until their final status can be verified.
 const day=String(g.utcDate||g.date||g.localDate||'').slice(0,10);
 if(day>=new Date().toISOString().slice(0,10))return null;
 const date=String(g.localDate||g.date||'').slice(0,10), h=g.local?.club?.code, a=g.road?.club?.code, hs=g.local?.score, as=g.road?.score;
 if(!/^\d{4}-\d{2}-\d{2}$/.test(date)||!Number.isFinite(Date.parse(date))||new Date(date).toISOString().slice(0,10)!==date||typeof h!=='string'||typeof a!=='string'||!h.trim()||!a.trim()||h===a||![hs,as].every(v=>Number.isInteger(v)&&v>=0&&v<=300)||hs===as)throw Error('Invalid finished game: '+g.gameCode);
 if(!/^\d{1,4}$/.test(String(g.gameCode)))throw Error('Invalid source game code');
 return {competition,season:competition+year,game_code:String(g.gameCode),date,league:competition==='E'?'EU:EuroLeague':'EU:EuroCup',home:h.trim(),away:a.trim(),home_score:hs,away_score:as,source:'Euroleague v2',source_id:String(g.id||g.gameCode)};
}
function collect(rows,competition,year){const valid=rows.map(g=>normalize(g,competition,year)).filter(Boolean);const map=new Map();for(const x of valid){const key=JSON.stringify([x.league,x.date,x.home,x.away]);if(map.has(key)&&JSON.stringify(map.get(key))!==JSON.stringify(x))throw Error('Conflicting game '+key);map.set(key,x)}return [...map.values()]}

const upcoming=[];
async function fetchSeason(comp,year){
 const rows=[];let expected=null;
 for(let offset=0;offset<2000;){
  const url='https://api-live.euroleague.net/v2/competitions/'+comp+'/seasons/'+comp+year+'/games?limit=100&offset='+offset;
  const res=await fetch(url,{signal:AbortSignal.timeout(20000),headers:{Accept:'application/json'}});
  if(!res.ok)throw Error(comp+year+' HTTP '+res.status);
  const body=await res.json();
  if(!Array.isArray(body.data)||!Number.isInteger(body.total)||body.total<1)throw Error('Unexpected or empty provider response');
  if(expected!==null&&expected!==body.total)throw Error('Provider total changed during pagination');
  expected=body.total;
  if(!body.data.length)throw Error('Incomplete page');
  rows.push(...body.data);offset+=body.data.length;
  if(offset>=expected){if(offset!==expected)throw Error('Unexpected page count');break}
  await new Promise(r=>setTimeout(r,7000));
 }
 if(rows.length!==expected||new Set(rows.map(g=>String(g.id||g.gameCode))).size!==rows.length)throw Error('Incomplete or duplicate source pages');
 const summary={total:rows.length,played:{},status:{},confirmedDate:{}};
 for(const g of rows){for(const key of ['played','status','confirmedDate']){const value=JSON.stringify(key==='status'?g.gameStatus:g[key])??'missing';summary[key][value]=(summary[key][value]||0)+1}}
 const completed=collect(rows,comp,year);
 for(const g of rows){
  const stamp=String(g.utcDate||'');
  const t=Date.parse(stamp);
  const h=g.local?.club?.code,a=g.road?.club?.code;
  const status=String(g.gameStatus?.code??g.gameStatus?.name??g.gameStatus??'').toLowerCase();
  if(g.played!==false||g.local?.club?.isVirtual===true||g.road?.club?.isVirtual===true||!Number.isFinite(t)||t<=Date.now()||!/(Z|[+-]\d\d:\d\d)$/.test(stamp)||typeof h!=='string'||typeof a!=='string'||h===a||/cancel|postpon|abandon|live|progress/.test(status))continue;
  upcoming.push({date:new Date(t).toLocaleDateString('sv-SE',{timeZone:'Europe/Istanbul'}),time:new Date(t).toLocaleTimeString('tr-TR',{timeZone:'Europe/Istanbul',hour:'2-digit',minute:'2-digit'}),league:comp==='E'?'EU:EuroLeague':'EU:EuroCup',home:h.trim(),away:a.trim(),homeName:g.local.club.name||h,awayName:g.road.club.name||a,source:'Euroleague v2',kickoff:stamp});
 }
 console.log(comp+year,JSON.stringify({...summary,accepted:completed.length}));
 return completed;
}
const now=new Date(),year=now.getUTCFullYear()-(now.getUTCMonth()<7?1:0),rows=[];
for(const comp of ['E','U'])for(const y of [year-1,year]){const part=await fetchSeason(comp,y);if(!part.length)throw Error('No completed games in '+comp+y+'; existing dataset retained');rows.push(...part);console.log(comp+y,part.length);await new Promise(r=>setTimeout(r,7000))}
rows.sort((a,b)=>a.date.localeCompare(b.date));const out=new URL('./games.json',import.meta.url),temp=new URL('./games.tmp.json',import.meta.url);
await writeFile(temp,JSON.stringify(rows,null,2)+'\n');await rename(temp,out);console.log('Wrote '+rows.length+' finished games. Team codes are stable IDs.');
const fixtures=upcoming.map(g=>({...g,history:rows.filter(r=>r.league===g.league&&r.date<g.date&&[r.home,r.away].some(x=>x===g.home||x===g.away)).sort((a,b)=>b.date.localeCompare(a.date)).map(r=>({date:r.date,home:r.home,away:r.away,hs:r.home_score,as:r.away_score}))}));
await writeFile(new URL('./simple-data.json',import.meta.url),JSON.stringify({generated_at:new Date().toISOString(),fixtures,errors:[],scope:'EuroLeague and EuroCup; period data unavailable'},null,2));
console.log('Simple fixture count: '+fixtures.length);
