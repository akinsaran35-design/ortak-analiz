"""Bounded read-only audit of missing historical final scores; no archive edits."""
import json
from collections import Counter,defaultdict
from datetime import date,datetime,timedelta
from time import sleep
from urllib.request import Request,urlopen
from zoneinfo import ZoneInfo
from fixture_schema import matches_in,final_score
from nine_league_results_pilot import SOURCES,result_key
from league_config import LEAGUES

CUTOFF=date(2026,12,5)
SEASONS=("2025-26","2026-27")
ZONES={"en.1":"Europe/London","en.2":"Europe/London","de.1":"Europe/Berlin","es.1":"Europe/Madrid","it.1":"Europe/Rome","fr.1":"Europe/Paris","nl.1":"Europe/Amsterdam","pt.1":"Europe/Lisbon"}
SPORTS={code:sport for _,code,sport in LEAGUES}
LIMIT=16*1024*1024

def key(code,day,home,away):
    if not isinstance(home,str) or not isinstance(away,str):
        raise ValueError("invalid team names")
    h,a=(result_key(x,code,SPORTS[code]) for x in (home,away))
    if not h or not a or h==a:
        raise ValueError("invalid identity")
    return day,h,a

def reference_index(payload,code,start,stop):
    if not isinstance(payload,dict) or not isinstance(payload.get("events"),list):
        raise ValueError("invalid reference schema")
    out=defaultdict(list)
    for event in payload["events"]:
        comp,=event["competitions"]
        status=comp.get("status",event.get("status",{})).get("type",{})
        if status.get("completed") is not True or status.get("name")!="STATUS_FULL_TIME":
            continue
        stamp=datetime.fromisoformat(comp["date"].replace("Z","+00:00"))
        if stamp.tzinfo is None:
            raise ValueError("missing timezone")
        day=stamp.astimezone(ZoneInfo(ZONES[code])).date()
        if not start<=day<stop:
            continue
        sides={x["homeAway"]:x for x in comp["competitors"]}
        if len(comp["competitors"])!=2 or set(sides)!={"home","away"}:
            raise ValueError("invalid sides")
        h,a=(sides[x] for x in ("home","away"))
        scores=[h["score"],a["score"]]
        if any(not isinstance(v,str) or not v.isascii() or not v.isdecimal() or int(v)>30 for v in scores):
            raise ValueError("invalid reference score")
        out[key(code,day.isoformat(),h["team"]["displayName"],a["team"]["displayName"])].append(tuple(map(int,scores)))
    return out

def compare(rows,ref,code,start,stop):
    groups=defaultdict(list)
    invalid=0
    for row in rows:
        try:
            day=date.fromisoformat(row["date"])
            if not start<=day<stop:continue
            groups[key(code,day.isoformat(),row["team1"],row["team2"])].append(final_score(row))
        except (ValueError,TypeError,KeyError,AttributeError):
            invalid+=1
    counts=Counter()
    for k,values in groups.items():
        if len(values)!=1:
            counts["ambiguousPrimary"]+=len(values)
            continue
        value=values[0]
        candidates=ref.get(k,[])
        if value is None:
            counts["missingPrimary"]+=1
            if len(candidates)!=1:
                counts["missingAmbiguous" if candidates else "missingUnmatched"]+=1
            else:
                counts["missingReferenceFinal"]+=1
                counts["missingReferenceGoalless"]+=candidates[0]==(0,0)
        else:
            counts["validPrimary"]+=1
            counts["primaryGoalless"]+=tuple(value)==(0,0)
            if len(candidates)!=1:
                counts["anchorAmbiguous" if candidates else "anchorUnmatched"]+=1
            else:
                counts["anchorAgreement" if tuple(value)==candidates[0] else "anchorConflict"]+=1
    if counts["missingPrimary"]!=sum(counts[x] for x in ("missingReferenceFinal","missingAmbiguous","missingUnmatched")):
        raise ValueError("missing reconciliation")
    return dict(counts,invalidPrimary=invalid,referenceUniqueFinal=sum(len(v)==1 for v in ref.values()),
                referenceAmbiguous=sum(len(v)>1 for v in ref.values()))

def read(url):
    with urlopen(Request(url,headers={"User-Agent":"OrtakAnaliz historical score research"}),timeout=15) as f:
        raw=f.read(LIMIT+1)
    if len(raw)>LIMIT:raise ValueError("response size limit")
    return json.loads(raw)

def probe(code,season,reader=read):
    start=date(int(season[:4]),7,1)
    stop=min(date(start.year+1,7,1),CUTOFF)
    end=stop-timedelta(days=1)
    p=f"https://raw.githubusercontent.com/openfootball/football.json/master/{season}/{code}.json"
    e=f"https://site.api.espn.com/apis/site/v2/sports/soccer/{SOURCES[code][1]}/scoreboard?dates={start:%Y%m%d}-{end:%Y%m%d}&limit=1000"
    report=dict(league=code,season=season,start=start.isoformat(),endExclusive=stop.isoformat(),primary=p,reference=e)
    try:
        rows=matches_in(reader(p))
        ref=reference_index(reader(e),code,start,stop)
        report.update(status="compared",**compare(rows,ref,code,start,stop))
    except (OSError,ValueError,TypeError,KeyError,AttributeError) as exc:
        report.update(status="unavailable",errorType=type(exc).__name__)
    return report

def main():
    groups=[]
    for code in ZONES:
        for season in SEASONS:
            groups.append(probe(code,season))
            sleep(1)
    numeric=("missingPrimary","missingReferenceFinal","missingReferenceGoalless","missingAmbiguous","missingUnmatched","anchorAgreement","anchorConflict")
    result={"mode":"research_only","cutoff":CUTOFF.isoformat(),"groups":groups,"comparedGroups":sum(g["status"]=="compared" for g in groups),
            "totals":{k:sum(g.get(k,0) for g in groups) for k in numeric},
            "referenceIndependenceEstablished":False,"newScoresPersisted":False,"productionEnabled":False}
    print(json.dumps(result,indent=2))
    if result["comparedGroups"]!=16:raise SystemExit("incomplete group access")

if __name__=="__main__":main()
