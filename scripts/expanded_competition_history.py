"""Isolated two-season coverage and chronological goals-only research.

ESPN observations are not independently corroborated or licensed for resale.
Do not publish raw data, settle archives or enable production predictions.
"""
import json
import math
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from pathlib import Path
from urllib.error import HTTPError
from independent_fixtures import EXTRA_COMPETITIONS
from results_source_pilot import read, TR

LIMIT = 1000
MIN_TEAM = 5
MIN_TEST = 100

def season_windows(year):
    start = date(year, 7, 1)
    end = date(year+1, 7, 1)
    while start < end:
        month = start.month + 1
        stop = date(start.year+(month-1)//12, (month-1)%12+1, 1)
        stop = min(stop,end)
        yield start, stop
        start = stop

def parse(payload, start, stop, cutoff, season_bounds=None):
    events = payload.get("events")
    if not isinstance(events,list) or len(events)>=LIMIT:
        raise ValueError("missing or potentially truncated events")
    out=[]
    excluded=Counter()
    for e in events:
        try:
            c,=e["competitions"]
            status=c.get("status",e.get("status",{}))["type"]
            if status.get("completed") is not True or status.get("name")!="STATUS_FULL_TIME":
                excluded["not_regulation_final"]+=1
                continue
            t=datetime.fromisoformat(c.get("date",e["date"]).replace("Z","+00:00"))
            if t.tzinfo is None:
                raise ValueError("timezone")
            d=t.astimezone(TR).date()
            if t>=cutoff:
                excluded["outside_window"]+=1
                continue
            if not start<=d<stop:
                # Provider month may be based on a different timezone.
                if season_bounds and start-timedelta(days=1)<=d<stop+timedelta(days=1):
                    if not season_bounds[0]<=d<season_bounds[1]:
                        excluded["outside_season_boundary"]+=1
                        continue
                    excluded["accepted_month_boundary"]+=1
                else:
                    excluded["outside_window"]+=1
                    continue
            teams={x["homeAway"]:x for x in c["competitors"]}
            if len(c["competitors"])!=2 or set(teams)!={"home","away"}:
                raise ValueError("teams")
            h,a=teams["home"],teams["away"]
            ids=[str(e["id"]),str(h["team"]["id"]),str(a["team"]["id"])]
            scores=[str(x["score"]) for x in (h,a)]
            if not all(x.isascii() and x.isdigit() for x in ids+scores) or ids[1]==ids[2]:
                raise ValueError("identity or score")
            if any(int(x)>30 for x in scores):
                raise ValueError("implausible score")
            out.append((ids[0],d.isoformat(),ids[1],ids[2],int(scores[0]),int(scores[1])))
        except (KeyError,ValueError,TypeError,AttributeError):
            excluded["invalid"]+=1
    return out,excluded

def deduplicate(rows):
    groups=defaultdict(set)
    for row in rows:
        groups[row[0]].add(row)
    conflicts=sum(len(v)>1 for v in groups.values())
    return sorted((next(iter(v)) for v in groups.values() if len(v)==1),key=lambda r:(r[1],r[0])),conflicts

def load_season(code,year,now,reader=read):
    rows=[]; errors=[]; exclusions=Counter(); windows=[]
    failed_streak=0
    for start,stop in season_windows(year):
        # Future months cannot contain eligible historical results.
        if start > now.astimezone(TR).date():
            break
        if failed_streak>=3:
            errors.append(dict(start=str(start),error="not_attempted_after_consecutive_failures"))
            continue
        # Monthly scoreboard query; dash date ranges can be rejected by ESPN.
        url=f"https://site.api.espn.com/apis/site/v2/sports/soccer/{code}/scoreboard?dates={start:%Y%m}"
        attempts=[]
        try:
            try:
                data=json.loads(reader(url+f"&limit={LIMIT}"))
                query="month_with_limit"
            except HTTPError as exc:
                attempts.append(dict(query="month_with_limit",httpStatus=exc.code))
                if exc.code not in (400,404): raise
                data=json.loads(reader(url))
                query="month_without_limit"
                # The unbounded/default response may be truncated. Never silently accept it.
                if not isinstance(data.get("events"),list) or len(data["events"])>=25:
                    raise ValueError("potential default-limit truncation")
            chunk,excluded=parse(data,start,stop,now,season_bounds=(date(year,7,1),date(year+1,7,1)))
            if excluded.get("outside_window",0):
                raise ValueError("source returned dates outside requested month")
            rows.extend(chunk);exclusions.update(excluded)
            windows.append(dict(start=str(start),endExclusive=str(stop),returned=len(data["events"]),accepted=len(chunk),query=query,attempts=attempts))
            failed_streak=0
        except (OSError,ValueError,TypeError,KeyError,AttributeError) as exc:
            errors.append(dict(start=str(start),error=type(exc).__name__,detail=str(exc)[:240],httpStatus=getattr(exc,"code",None),attempts=attempts))
            failed_streak+=1
    rows,conflicts=deduplicate(rows)
    report=dict(season=year,accepted=len(rows),teams=len({t for r in rows for t in r[2:4]}),windows=windows,errors=errors,excluded=dict(exclusions),identityConflicts=conflicts,
                coverageVerified=False,scoreCorroborationVerified=False)
    return rows,report

def probabilities(h,a):
    total=h+a
    return (1-math.exp(-total)*(1+total),1-math.exp(-total)*(1+total+total*total/2),(1-math.exp(-h))*(1-math.exp(-a)))

def replay(train,test):
    # No cross-competition transfer. Same-day outcomes are never visible to a forecast.
    histories=defaultdict(list); league=[]
    losses=[0.,0.,0.]; baseline=[0.,0.,0.]; n=0
    def record(r):
        _,_,h,a,hg,ag=r
        histories[(h,"home")].append((hg,ag))
        histories[(a,"away")].append((ag,hg))
        league.append((hg,ag))
    if train and test and max(r[1] for r in train)>=min(r[1] for r in test):
        raise ValueError("overlapping seasons")
    for r in train: record(r)
    days=defaultdict(list)
    for r in test: days[r[1]].append(r)
    for day,rows in sorted(days.items()):
        for _,_,h,a,hg,ag in rows:
            hs,aws=histories[(h,"home")],histories[(a,"away")]
            if len(hs)<MIN_TEAM or len(aws)<MIN_TEAM or len(league)<30: continue
            mh=sum(x[0] for x in league)/len(league)
            ma=sum(x[1] for x in league)/len(league)
            # Fixed shrinkage to competition venue means, not fitted on test.
            def avg(values,idx,prior):
                values=values[-10:]
                return (sum(x[idx] for x in values)+5*prior)/(len(values)+5)
            lh=(avg(hs,0,mh)+avg(aws,1,mh))/2
            la=(avg(aws,0,ma)+avg(hs,1,ma))/2
            actual=(hg+ag>=2,hg+ag>=3,hg>0 and ag>0)
            for i,(p,q,y) in enumerate(zip(probabilities(lh,la),probabilities(mh,ma),actual)):
                losses[i]+=(p-y)**2;baseline[i]+=(q-y)**2
            n+=1
        for r in rows: record(r)
    return dict(tested=n,eligible=n>=MIN_TEST,markets={k:dict(modelBrier=round(losses[i]/n,6) if n else None,baselineBrier=round(baseline[i]/n,6) if n else None) for i,k in enumerate(("over15","over25","btts"))},productionEnabled=False)

def build(now,reader=read):
    # Last two completed July-June windows, not a claim about provider season labels.
    end=now.astimezone(TR).year-(now.astimezone(TR).month<7)
    years=[end-2,end-1]
    def group(code):
        a,ar=load_season(code,years[0],now,reader)
        b,br=load_season(code,years[1],now,reader)
        errors=any(r["errors"] or r["identityConflicts"] or r["excluded"].get("invalid",0) for r in (ar,br))
        shared={r[0] for r in a}&{r[0] for r in b}
        evaluation=None if errors or shared else replay(a,b)
        return dict(code=code,league=EXTRA_COMPETITIONS[code],seasons=[ar,br],crossSeasonConflicts=len(shared),evaluation=evaluation)
    with ThreadPoolExecutor(max_workers=4) as pool:
        groups=list(pool.map(group,EXTRA_COMPETITIONS))
    return dict(version="1",updatedAt=now.isoformat(),source="ESPN",mode="isolated_historical_research",seasonStartYears=years,groups=groups,productionEnabled=False,archivesModified=False,upstreamRightsVerified=False)

if __name__=="__main__":
    report=build(datetime.now(TR))
    Path("expanded_history_preview.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print("EXPANDED_HISTORY",json.dumps(report,ensure_ascii=False),flush=True)
    if not any(g["evaluation"] and g["evaluation"]["eligible"] for g in report["groups"]):
        raise SystemExit("No competition has a usable chronological test sample; source intake not verified")
