"""Generate forecasts from observed scheduled fixtures rather than nominal calendar dates."""
from collections import defaultdict
from datetime import datetime,timedelta
from concurrent.futures import ThreadPoolExecutor
from scoreboard_snapshot import build,TR
from nine_league_results_pilot import result_key
from league_config import LEAGUES

FIXTURE_WINDOW_DAYS = 5

def boards(now,reader=build):
    days=[(now.astimezone(TR).date()+timedelta(days=i)).isoformat() for i in range(FIXTURE_WINDOW_DAYS)]
    with ThreadPoolExecutor(max_workers=2) as pool:
        return list(pool.map(lambda d:reader(now,query_date=d),days))

def select(code,sport,history,snapshots,now):
    names=defaultdict(set)
    for d,h,a,hg,ag in history:
        for n in (h,a):names[result_key(n,code,sport)].add(n)
    def name(n):
        k=result_key(n,code,sport)
        values=names[k]
        return next(iter(values)) if len(values)==1 else n
    events=defaultdict(list);healthy=0
    for board in snapshots:
        for g in board["groups"]:
            if g["league"]!=code or g["error"] is not None or g["invalid"]!=0:continue
            healthy+=1
            for x in g["rows"]:
                try:
                    k=datetime.fromisoformat(x["kickoff"]);d=k.astimezone(TR).date()
                    if k.tzinfo is None or k<=now or d.isoformat()!=board["date"] or x["state"]!="pre" or x["status"]!="STATUS_SCHEDULED" or not str(x["eventId"]).isdigit():continue
                    h,a=name(x["home"]),name(x["away"])
                    hk,ak=result_key(h,code,sport),result_key(a,code,sport)
                    if not hk or not ak or hk==ak:continue
                    events[(d,hk,ak)].append((d,h,a,x))
                except (KeyError,TypeError,ValueError,AttributeError):continue
    fixtures=[];metadata={}
    ids=defaultdict(int)
    for rows in events.values():
        for _,_,_,x in rows:ids[x["eventId"]]+=1
    for rows in events.values():
        if len(rows)!=1:continue
        d,h,a,x=rows[0]
        if ids[x["eventId"]]!=1:continue
        fixtures.append((d,h,a,None))
        metadata[(d,h,a)]={"fixtureSource":"ESPN","fixtureKickoff":x["kickoff"],"fixtureEventId":x["eventId"]}
    return sorted(fixtures),metadata,healthy
