// LKL public results, private research. Reference: sportsdataverse/hoopR R/lkl_utils.R.
import {writeFile,rename} from 'node:fs/promises';
import {pathToFileURL} from 'node:url';
const months='sausio vasario kovo balandžio gegužės birželio liepos rugpjūčio rugsėjo spalio lapkričio gruodžio'.split(' ');
const plain=s=>s.replace(/<[^>]*>/g,' ').replace(/&nbsp;|&#160;/g,' ').replace(/\s+/g,' ').trim();
export function parse(html,year){
 const marks=[...html.matchAll(/<div class="font-semibold text-2xl[^"]*">([\s\S]*?)<\/div>|<div class="result-item">/g)];
 let date;const rows=[];
 for(let i=0;i<marks.length;i++){
 const m=marks[i];
 if(m[1]!==undefined){const d=plain(m[1]).match(/(\d{4})\s+m\.\s+(\S+)\s+(\d{1,2})\s+d\./);if(!d||!months.includes(d[2]))throw Error('Date header changed');date=d[1]+'-'+String(months.indexOf(d[2])+1).padStart(2,'0')+'-'+d[3].padStart(2,'0');if(!Number.isFinite(Date.parse(date))||new Date(date).toISOString().slice(0,10)!==date||date<(year-1)+'-08-01'||date>year+'-07-31')throw Error('Wrong season');continue}
 const chunk=html.slice(m.index+m[0].length,marks[i+1]?.index??html.length);
 const teams=[...chunk.matchAll(/<a href="https:\/\/lkl\.lt\/komandos\/([^"]+)"[^>]*>([\s\S]*?)<\/a>/g)];
 const score=chunk.match(/<a href="https:\/\/lkl\.lt\/rungtynes\/(\d+)">([\s\S]*?)<\/a>/);
 const pts=score&&plain(score[2]).match(/^(\d+)\s*-\s*(\d+)$/);
 if(!date||teams.length!==2||teams[0][1]===teams[1][1]||!pts||+pts[1]===+pts[2]||+pts[1]>300||+pts[2]>300)throw Error('Result schema changed');
 if(date>=new Date().toLocaleDateString('sv-SE',{timeZone:'Europe/Vilnius'}))continue;
 rows.push({date,league:'LT:LKL',home:teams[0][1],away:teams[1][1],home_score:+pts[1],away_score:+pts[2],source:'LKL',source_id:score[1],season:year});
 }
 const pages=[...html.matchAll(/loadResults\?page=(\d+)/g)].map(m=>+m[1]);
 return {rows,last:Math.max(1,...pages),items:marks.filter(m=>m[1]===undefined).length};
}
async function main(){
 const year=Number(process.argv[2]||2027);if(!Number.isInteger(year)||year<2020||year>2030)throw Error('Invalid season');
 let requests=0;async function get(url){if(++requests>102)throw Error('Request cap');if(requests>1)await new Promise(r=>setTimeout(r,2500));const res=await fetch(url,{redirect:'error',signal:AbortSignal.timeout(25000)});if(!res.ok)throw Error('LKL HTTP '+res.status);return res.text()}
 const index=await get('https://lkl.lt/rezultatai');
 const select=index.match(/<select\b[^>]*id="season-lkl"[^>]*>([\s\S]*?)<\/select>/);
 if(!select)throw Error('Season selector missing');
 const hits=[...select[1].matchAll(/<option\b[^>]*value="(\d+)"[^>]*>([\s\S]*?)<\/option>/g)].filter(m=>plain(m[2])===(year-1)+'-'+year+' m. sezonas');
 if(hits.length!==1)throw Error('Season not unique');
 const page=n=>{const u=new URL('https://lkl.lt/loadResults');for(const [k,v] of Object.entries({team:'-',opponent:'-',month:'-',season:hits[0][1],page:n}))u.searchParams.set(k,v);return get(u)};
 const first=parse(await page(1),year),last=first.last,all=[...first.rows];if(last>100||!first.items||last===1&&first.items>=10)throw Error('Pagination uncertain');
 let tail=first;
 for(let n=2;n<=last;n++){if(tail.items!==10)throw Error('Short intermediate page');tail=parse(await page(n),year);if(tail.last!==last||!tail.items)throw Error('Pagination changed');all.push(...tail.rows)}
 if(tail.items===10&&parse(await page(last+1),year).items)throw Error('Unlisted extra page');
 if(!all.length||new Set(all.map(g=>g.source_id)).size!==all.length)throw Error('Empty or duplicate games');
 const out=new URL('./lkl-'+year+'-private.json',import.meta.url),tmp=new URL('./lkl-'+year+'-private.tmp.json',import.meta.url);
 await writeFile(tmp,JSON.stringify(all.sort((a,b)=>a.date.localeCompare(b.date)),null,2),{mode:0o600});await rename(tmp,out);console.log(JSON.stringify({league:'LT:LKL',year,matches:all.length,pages:last}));
}
if(process.argv[1]&&import.meta.url===pathToFileURL(process.argv[1]).href)main().catch(e=>{console.error(e.message);process.exitCode=1});
