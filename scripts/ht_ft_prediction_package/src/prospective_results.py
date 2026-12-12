"""Two-source HT/FT research settlement; never modifies forecast archive."""
import json,sys
from pathlib import Path
from datetime import datetime,timezone,timedelta
from collections import Counter
from zoneinfo import ZoneInfo
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from results_source_pilot import read
from nine_league_results_pilot import SOURCES
from bayes_daily_shadow import team_key
from data_loader import load_matches
from prospective_archive import evaluate,timestamp,outcomes,validate,MARKETS
TR=ZoneInfo("Europe/Istanbul")
ESPN={csv:espn for csv,espn in SOURCES.values()}

def integer(v):
    if type(v) is int and v>=0:return v
    if isinstance(v,str) and v.isascii() and v.isdigit():return int(v)
    raise ValueError("score")

def espn_score(payload,row):
    events=[e for e in payload["events"] if str(e["id"])==row["eventId"]]
    if len(events)!=1:return None
    c,=events[0]["competitions"]
    status=c["status"]["type"]
    if status.get("completed") is not True or status.get("name")!="STATUS_FULL_TIME":return None
    if timestamp(c["date"])!=timestamp(row["kickoff"]):return None
    teams={t["homeAway"]:t for t in c["competitors"]}
    if len(c["competitors"])!=2 or set(teams)!={"home","away"}:return None
    ht=[];ft=[]
    for side in ("home","away"):
        t=teams[side]
        if team_key(row["league"],t["team"]["displayName"])!=team_key(row["league"],row[side]):return None
        periods=t.get("linescores",[])
        if len(periods)!=2:return None
        # ESPN soccer linescores represent goals per period.
        first,second=[integer(p.get("displayValue",p.get("value"))) for p in periods]
        total=integer(t["score"])
        if first+second!=total:return None
        ht.append(first);ft.append(total)
    outcomes(ht,ft)
    return ht,ft

def report(archive,matches,now,reader=read):
    if archive.get("mode")!="research_only" or archive.get("productionApproved") is not False:raise ValueError("scope")
    rows=[];counts=Counter();cache={}
    for key,r in archive["records"].items():
        item={"id":key,"status":"pending"}
        try:
            k=timestamp(r["kickoff"]);g=timestamp(r["generatedAt"])
            validate(r,g)
            if k+timedelta(hours=3)>now:
                counts["pending"]+=1;rows.append(item);continue
            day=k.astimezone(TR).date()
            # CSV dates are local to the competition, not Istanbul.
            zones={"E0":"Europe/London","E1":"Europe/London","P1":"Europe/Lisbon","SP1":"Europe/Madrid","D1":"Europe/Berlin","F1":"Europe/Paris","I1":"Europe/Rome","N1":"Europe/Amsterdam","T1":"Europe/Istanbul"}
            csv_day=k.astimezone(ZoneInfo(zones.get(r["league"],"Europe/Istanbul"))).date()
            candidates=matches.loc[(matches.league==r["league"])&(matches.date.dt.date==csv_day)&(matches.home==r["home"])&(matches.away==r["away"])]
            scores=candidates[["ht_hg","ht_ag","ft_hg","ft_ag"]].drop_duplicates()
            if len(scores)!=1:raise ValueError("CSV absent or ambiguous")
            a,b,c,d=map(int,scores.iloc[0]);csv=([a,b],[c,d]);outcomes(*csv)
            url=f"https://site.api.espn.com/apis/site/v2/sports/soccer/{ESPN[r['league']]}/scoreboard?dates={day:%Y%m%d}"
            if url not in cache:cache[url]=json.loads(reader(url))
            espn=espn_score(cache[url],r)
            if espn is None and csv_day!=day:
                url=f"https://site.api.espn.com/apis/site/v2/sports/soccer/{ESPN[r['league']]}/scoreboard?dates={csv_day:%Y%m%d}"
                if url not in cache:cache[url]=json.loads(reader(url))
                espn=espn_score(cache[url],r)
            if espn is None:
                # Summary may retain period scores omitted by the scoreboard feed.
                summary_url=f"https://site.api.espn.com/apis/site/v2/sports/soccer/{ESPN[r['league']]}/summary?event={r['eventId']}"
                if summary_url not in cache:cache[summary_url]=json.loads(reader(summary_url))
                header=cache[summary_url].get("header",{})
                if str(header.get("id"))==r["eventId"]:
                    espn=espn_score({"events":[header]},r)
                    if espn is not None:url=summary_url
            if espn is None:raise ValueError("ESPN final or halftime evidence unavailable")
            if csv!=espn:
                item.update(status="conflict",csv=csv,espn=espn)
            else:
                item.update(status="verified",ht=csv[0],ft=csv[1],metrics=evaluate(r,*csv),sources=[url,"https://www.football-data.co.uk/"])
        except (ValueError,KeyError,TypeError,IndexError,OSError,AttributeError) as exc:
            item.update(status="unverified",reason=str(exc)[:180])
        counts[item["status"]]+=1;rows.append(item)
    settled=[r["metrics"] for r in rows if r["status"]=="verified"]
    n=len(settled)
    summary=None if not n else {**{k:sum(r[k] for r in settled)/n for k in ("top1","secondOnly","top2")},**{m:{k:sum(r[m][k] for r in settled)/n for k in sorted(MARKETS)} for m in ("baselineBrier","challengerBrier")}}
    return {"mode":"research_only","productionApproved":False,"updatedAt":now.isoformat(),"archived":len(rows),"settled":n,"counts":dict(counts),"metrics":summary,"rows":rows}

if __name__=="__main__":
    p=Path("htft_prospective_archive.json")
    archive=json.loads(p.read_text())
    matches=load_matches(leagues=list(ESPN))
    result=report(archive,matches,datetime.now(timezone.utc))
    Path("htft_prospective_performance.json").write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n")
    print(json.dumps({k:v for k,v in result.items() if k!="rows"}))
