"""Bounded descriptive comparison of cached scores and recent public scoreboard observations."""
import json
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,date,timedelta
from pathlib import Path
from urllib.error import HTTPError
from football_history_cache import rows_only
from league_config import LEAGUES
from nine_league_results_pilot import SOURCES,result_key
from results_source_pilot import read,TR
from scoreboard_snapshot import parse

DAYS=7

def compare(cache,code,sport,today,observations):
    year=today.year-(today.month<7)
    season=f"{year}-{str(year+1)[-2:]}"
    start=max(date(year,7,1),today-timedelta(days=DAYS))
    def identity(day,h,a):
        h,a=result_key(h,code,sport),result_key(a,code,sport)
        if not h or not a or h==a:raise ValueError("invalid identity")
        return day,h,a
    primary={};blocked=set()
    for r in rows_only(cache.get("seasons",{}).get(code+"|"+season,{}).get("rows",[]),season,today):
        d=date.fromisoformat(r["date"])
        if not start<=d<today:continue
        try:k=identity(d,r["team1"],r["team2"])
        except ValueError:continue
        score=tuple(r["score"]["ft"])
        if k in primary and primary[k]!=score:blocked.add(k)
        primary[k]=score
    observed={};event_ids={};ambiguous=set();invalid=0
    for r in observations:
        try:
            if r["state"]!="post" or r["status"]!="STATUS_FULL_TIME":continue
            stamp=datetime.fromisoformat(r["kickoff"])
            if stamp.tzinfo is None:raise ValueError("timezone")
            d=stamp.astimezone(TR).date()
            if not start<=d<today:continue
            k=identity(d,r["home"],r["away"])
            score=r["score"];eid=r["eventId"]
            if not isinstance(eid,str) or not eid.isdigit() or not isinstance(score,list) or len(score)!=2 or any(type(v) is not int or v<0 for v in score):raise ValueError("invalid score")
            value=(eid,tuple(score))
            if k in observed and observed[k]!=value:ambiguous.add(k)
            if eid in event_ids and event_ids[eid]!=k:ambiguous.update((k,event_ids[eid]))
            observed[k]=value;event_ids[eid]=k
        except (KeyError,TypeError,ValueError,AttributeError):invalid+=1
    statuses=Counter()
    for k in set(primary)|set(observed):
        if k in blocked or k in ambiguous:status="ambiguous"
        elif k not in primary:status="scoreboard_only"
        elif k not in observed:status="cache_only"
        elif primary[k]==observed[k][1]:status="agreement"
        else:status="conflict"
        statuses[status]+=1
    return dict(league=code,windowStart=start.isoformat(),windowEndExclusive=today.isoformat(),cacheIdentities=len(primary),scoreboardIdentities=len(observed),counts=dict(statuses),invalidObservations=invalid)

def probe(cache,entry,now,reader=read):
    _,code,sport=entry
    today=now.astimezone(TR).date()
    first=today-timedelta(days=DAYS)
    base=f"https://site.api.espn.com/apis/site/v2/sports/soccer/{SOURCES[code][1]}/scoreboard?dates="
    url=base+f"{first:%Y%m%d}-{today-timedelta(days=1):%Y%m%d}&limit=200"
    sources=[url];observations=[];warnings=0;events=0;sampled=[];errors=[];truncated=False
    try:
        payload=json.loads(reader(url))
        if not isinstance(payload.get("events"),list):raise ValueError("events schema")
        events=len(payload["events"]);truncated=events>=200
        for i in range(DAYS):
            day=(first+timedelta(days=i)).isoformat()
            rows,bad=parse(payload,day)
            observations.extend(rows);warnings+=bad;sampled.append(day)
        method="range"
    except HTTPError as exc:
        errors.append(dict(scope="range",status=exc.code))
        # Only fall back when the query shape is unsupported, not on access/rate restrictions.
        if exc.code not in (400,404,422):
            return dict(league=code,status="unavailable",source=url,httpStatus=exc.code,error="HTTPError",errors=errors)
        method="daily_fallback"
        for i in range(DAYS):
            day=first+timedelta(days=i);source=base+day.strftime("%Y%m%d")
            sources.append(source)
            try:
                payload=json.loads(reader(source))
                if not isinstance(payload.get("events"),list):raise ValueError("events schema")
                rows,bad=parse(payload,day.isoformat())
                observations.extend(rows);warnings+=bad;events+=len(payload["events"]);sampled.append(day.isoformat())
            except HTTPError as day_error:
                errors.append(dict(day=day.isoformat(),status=day_error.code))
                if day_error.code in (401,403,429) or day_error.code>=500:break
            except (OSError,ValueError,TypeError,KeyError,AttributeError) as day_error:
                errors.append(dict(day=day.isoformat(),error=type(day_error).__name__))
    except (OSError,ValueError,TypeError,KeyError,AttributeError) as exc:
        return dict(league=code,status="unavailable",source=url,error=type(exc).__name__)
    if not sampled:return dict(league=code,status="unavailable",source=url,sources=sources,method=method,errors=errors,sampledDays=[])
    report=compare(cache,code,sport,today,observations)
    return dict(report,status="sampled" if len(sampled)==DAYS else "partial",source=url,sources=sources,method=method,sampledDays=sampled,errors=errors,responseEvents=events,parserWarnings=warnings,possiblyTruncated=truncated)

def build(cache,now,reader=read):
    with ThreadPoolExecutor(max_workers=3) as pool:
        groups=list(pool.map(lambda e:probe(cache,e,now,reader),LEAGUES))
    totals=Counter()
    for g in groups:totals.update(g.get("counts",{}))
    return dict(version=1,mode="descriptive_score_coverage_audit",updatedAt=now.isoformat(),groups=groups,totals=dict(totals),respondingLeagues=sum(g["status"] in ("sampled","partial") for g in groups),fullySampledLeagues=sum(g["status"]=="sampled" for g in groups),predictionsModified=False,archivesModified=False,limitation="Bounded scoreboard sample only. Unmatched results are not independently verified; aliases, provider omissions and date conventions may differ. No results are inserted or used for prediction.")

if __name__=="__main__":
    cache=json.loads(Path("football_history_cache.json").read_text())
    report=build(cache,datetime.now(TR))
    Path("recent_score_coverage.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n")
    print("RECENT SCORE COVERAGE:",json.dumps(report,ensure_ascii=False))
