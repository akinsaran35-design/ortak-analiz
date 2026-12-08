"""Generate isolated pre-match HT/FT research records from the existing fixture feed."""
import json
import sys
from pathlib import Path
from datetime import datetime, timezone, timedelta
from collections import Counter, defaultdict
from zoneinfo import ZoneInfo
import pandas as pd
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from bayes_daily_shadow import LEAGUES, team_key
from data_loader import load_matches
from features import get_features_for_match
from models.predictor import predict_all_models
from models.opponent_research import opponent_markets
from prospective_archive import merge, timestamp, MARKETS

TR=ZoneInfo("Europe/Istanbul")

def generate(daily, matches, now, clock):
    cutoff=pd.Timestamp(now.astimezone(TR).date())
    matches=matches.loc[(matches.date<cutoff)&(matches.sh_hg>=0)&(matches.sh_ag>=0)&(matches.ht_hg>=0)&(matches.ht_ag>=0)].copy()
    matches=matches.drop_duplicates()
    keys=["league","date","home","away"]
    matches=matches.loc[~matches.duplicated(keys,keep=False)].sort_values("date")
    rows=[]; skips=Counter(); seen=set()
    for f in daily.get("upcoming",[]):
        try:
            kickoff=timestamp(f["fixtureKickoff"])
            if not now<kickoff<=now+timedelta(hours=48):continue
            if f.get("fixtureSource")!="ESPN" or not str(f["fixtureEventId"]).isdigit():raise ValueError("fixture")
            league=LEAGUES[f["league"]]
            event=str(f["fixtureEventId"])
            key=(league,event)
            if key in seen:continue
            h,a=f["match"].split(" – ")
            history=matches.loc[matches.league==league]
            if len(history)<100:skips["league_history"]+=1;continue
            names=defaultdict(set)
            for t in set(history.home)|set(history.away):
                names[team_key(league,t)].add(t)
            hs,aws=names[team_key(league,h)],names[team_key(league,a)]
            if len(hs)!=1 or len(aws)!=1:skips["unmatched_team"]+=1;continue
            home,away=next(iter(hs)),next(iter(aws))
            if home==away:raise ValueError("team identity")
            if any(history.loc[(history.home==t)|(history.away==t),"date"].max()<cutoff-pd.Timedelta(days=45) for t in (home,away)):
                skips["stale_history"]+=1;continue
            features=get_features_for_match(history,home,away)
            if not features["sufficient_data"]:skips["insufficient_history"]+=1;continue
            baseline=predict_all_models(features)
            challenger=opponent_markets(features,history,home,away)
            if baseline["status"]!="OK" or challenger is None:skips["model_unavailable"]+=1;continue
            stamp=clock()
            if stamp>=kickoff:skips["started"]+=1;continue
            rows.append({"league":league,"eventId":event,"home":home,"away":away,"fixtureHome":h,"fixtureAway":a,
                         "kickoff":kickoff.isoformat(),"generatedAt":stamp.isoformat(),"historyCutoffExclusive":str(cutoff.date()),
                         "modelVersion":"htft-baseline-opponent90-v1","htft":{k:float(v) for k,v in baseline["ensemble_htft"].items()},
                         "baselineGoals":{k:float(baseline["poisson"][k]) for k in sorted(MARKETS)},
                         "challengerGoals":{k:float(challenger[k]) for k in sorted(MARKETS)}})
            seen.add(key)
        except (ValueError,KeyError,TypeError,AttributeError):skips["invalid_fixture"]+=1
    return rows,dict(skips)

if __name__=="__main__":
    now=datetime.now(timezone.utc)
    clock=lambda:datetime.now(timezone.utc)
    daily=json.loads(Path("daily.json").read_text())
    matches=load_matches(leagues=list(LEAGUES.values()))
    rows,skips=generate(daily,matches,now,clock)
    p=Path("htft_prospective_archive.json")
    old=json.loads(p.read_text()) if p.exists() else {"mode":"research_only","productionApproved":False,"records":{}}
    stamp=clock()
    rows=[r for r in rows if timestamp(r["kickoff"])>stamp+timedelta(minutes=5)]
    result=merge(old,rows,stamp)
    p.write_text(json.dumps(result,ensure_ascii=False,indent=2,sort_keys=True)+"\n")
    print(json.dumps({"captured":len(rows),"added":len(result["records"])-len(old["records"]),"archived":len(result["records"]),"skipped":skips}))
