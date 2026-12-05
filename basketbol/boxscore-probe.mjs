// Private research probe; no keys, no public data export. Node 22.
import {writeFile} from 'node:fs/promises';
import {pathToFileURL} from 'node:url';
export function metrics(s){
 const fields=['points','twoMade','twoAttempted','threeMade','threeAttempted','freeMade','freeAttempted','offensiveRebounds','turnovers'];
 if(!s||!fields.every(k=>Number.isInteger(s[k])&&s[k]>=0))throw Error('Missing or invalid boxscore counts');
 if(s.twoMade>s.twoAttempted||s.threeMade>s.threeAttempted||s.freeMade>s.freeAttempted||2*s.twoMade+3*s.threeMade+s.freeMade!==s.points)throw Error('Inconsistent shooting totals');
 const fga=s.twoAttempted+s.threeAttempted,poss=fga+.44*s.freeAttempted-s.offensiveRebounds+s.turnovers;
 if(fga<=0||poss<=0)throw Error('Invalid possessions');
 return {estimated_possessions:poss,offensive_rating:100*s.points/poss,effective_fg_pct:(s.twoMade+1.5*s.threeMade)/fga,turnover_rate:s.turnovers/poss};
}
export function pair(h,a){const x=metrics(h),y=metrics(a),poss=(x.estimated_possessions+y.estimated_possessions)/2;if(Math.abs(x.estimated_possessions-y.estimated_possessions)>15)throw Error('Inconsistent possession estimates');return {estimated_game_possessions:poss,home:{...x,offensive_rating:100*h.points/poss,defensive_rating:100*a.points/poss},away:{...y,offensive_rating:100*a.points/poss,defensive_rating:100*h.points/poss},pace_per_40:null,note:'Game possessions include overtime; regulation pace requires verified duration.'}}
export function mapProvider(t){
 if(!t||typeof t!=='object')throw Error('Missing team totals');
 const s={points:t.points,twoMade:t.fieldGoalsMade2,twoAttempted:t.fieldGoalsAttempted2,threeMade:t.fieldGoalsMade3,threeAttempted:t.fieldGoalsAttempted3,freeMade:t.freeThrowsMade,freeAttempted:t.freeThrowsAttempted,offensiveRebounds:t.offensiveRebounds,turnovers:t.turnovers};
 metrics(s);
 return s;
}
export function providerPair(body){
 const h=mapProvider(body?.local?.total),a=mapProvider(body?.road?.total);
 const result=pair(h,a);
 return {...result,home_points:h.points,away_points:a.points,home_time_raw:body.local.total.timePlayed??null,away_time_raw:body.road.total.timePlayed??null};
}
async function main(){
 const [comp='E',season='E2025',game='1']=process.argv.slice(2);
 if(!['E','U'].includes(comp)||!new RegExp('^'+comp+'[0-9]{4}$').test(season)||!/^\d{1,4}$/.test(game))throw Error('Invalid competition/season/game');
 const url='https://api-live.euroleague.net/v2/competitions/'+comp+'/seasons/'+season+'/games/'+game+'/stats';
 const res=await fetch(url,{headers:{Accept:'application/json'},signal:AbortSignal.timeout(25000)});
 if(!res.ok)throw Error('Boxscore HTTP '+res.status);
 const body=await res.json();
 if(!body.local||!body.road)throw Error('Unexpected boxscore response');
 // Log schema only until count fields are verified against real provider data.
 const shape=(o,d=0)=>o===null?'null':Array.isArray(o)?(o.length&&d<4?[shape(o[0],d+1)]:[]):typeof o==='object'&&d<4?Object.fromEntries(Object.entries(o).map(([k,v])=>[k,shape(v,d+1)])):typeof o;
 console.log(JSON.stringify({competition:comp,season,game,schema:shape(body)},null,2));
 const result=providerPair(body);console.log(JSON.stringify({validated_metrics:result},null,2));
}
if(process.argv[1]&&import.meta.url===pathToFileURL(process.argv[1]).href)main().catch(e=>{console.error(e.message);process.exitCode=1});
