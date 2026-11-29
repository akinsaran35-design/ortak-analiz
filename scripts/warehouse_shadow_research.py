"""Research-only inference for published future fixtures, with no edits to the daily predictions."""
import hashlib,json
from datetime import date,datetime,timedelta
from pathlib import Path
from collections import Counter
from league_config import FIXTURE_CODES
from prospective_capture_window import identity
from prospective_schedule import scheduled_fixtures
from archive_fixture_gate import eligible
from openfootball_warehouse import load
from warehouse_logistic_inference import FEATURES,predict
from team_strength_research import replay
from football_history_cache import rows_only

MARKETS=("over15","over25","btts")
WINDOWS={"five_year":5,"ten_year":10,"fifteen_year":15,"fifteen_recency":15}

def model_package(path,manifest):
    raw=path.read_bytes();p=json.loads(raw)
    if p["version"]!=1 or p["mode"]!="research_only" or p["liveEnabled"] is not False or p["sourceRevision"]!=manifest["revision"] or p["featureOrder"]!=list(FEATURES) or set(p["models"])!=set(WINDOWS):raise ValueError("model package mismatch")
    return p,hashlib.sha256(raw).hexdigest()

def merge_history(code,base,cache,daily_stamp,now,archive_end):
    """Only fresh source scores; reject score conflicts rather than hide them."""
    rows=dict(base);recent_names={};canonical={};recent_keys={}
    for key,score in rows.items():
        d,h,a=key
        k=identity(code,d.isoformat(),h,a)
        if k in canonical and canonical[k]!=score:raise ValueError("archive conflict")
        canonical[k]=score
    y=now.year-(now.month<7)
    for season in (f"{y-1}-{y%100:02d}",f"{y}-{(y+1)%100:02d}"):
        entry=cache["seasons"][code+"|"+season]
        stamp=datetime.fromisoformat(entry["capturedAt"])
        if stamp.tzinfo is None or stamp.date()!=now.date() or not daily_stamp<=stamp<=now:raise ValueError("stale source scores")
        valid=rows_only(entry["rows"],season,now.date())
        if len(valid)!=len(entry["rows"]):raise ValueError("invalid cached rows")
        for m in valid:
            d=date.fromisoformat(m["date"])
            h,a=m["team1"].strip().casefold(),m["team2"].strip().casefold()
            score=tuple(m["score"]["ft"]);k=identity(code,d.isoformat(),h,a)
            if k in canonical and canonical[k]!=score:raise ValueError("recent score conflict")
            canonical[k]=score
            if d<archive_end:continue
            raw_key=(d,h,a)
            if k in recent_keys and recent_keys[k]!=raw_key:raise ValueError('duplicate current identity')
            recent_keys[k]=raw_key
            rows[raw_key]=score
            for name,normalized in ((h,k[2]),(a,k[3])):recent_names.setdefault(normalized,set()).add(name)
    if not recent_names or max(d for d,_,_ in rows)<now.date()-timedelta(days=14):raise ValueError("insufficient recent coverage")
    return rows,recent_names

def feature_rates(rows,home,away,cutoff,window,archive_end):
    start=date(archive_end.year-window,7,1)
    prior={k:v for k,v in rows.items() if start<=k[0]<cutoff}
    # Synthetic target is evaluated before its placeholder score is added. Never persisted.
    target=(cutoff,home,away)
    prior[target]=(0,0)
    predicted=replay(prior,cutoff,include_identity=True)
    found=[r[1] for r in predicted if r[0]==cutoff and r[4:]==(home,away)]
    if len(found)!=1:raise ValueError("insufficient prior features")
    return found[0]

def build(daily,audit,cache,manifest,groups,package,model_hash,now):
    stamp=datetime.fromisoformat(daily["updatedAt"])
    if stamp.tzinfo is None or not timedelta(0)<=now-stamp<=timedelta(minutes=30):raise ValueError("daily snapshot stale")
    index=eligible(audit,now,daily["updatedAt"])
    fixtures=scheduled_fixtures(daily,index,now)
    end=date.fromisoformat(manifest["endExclusive"])
    if date.fromisoformat(package["selectionCutoffExclusive"])>=now.date():raise ValueError("model date")
    out=[];excluded=Counter()
    for code,items in fixtures.items():
        if code=="tr.1" or code not in groups:
            excluded["source_not_eligible"]+=len(items);continue
        try:rows,names=merge_history(code,groups[code],cache,stamp,now,end)
        except (KeyError,ValueError,TypeError,AttributeError):excluded["history_unavailable_or_conflicting"]+=len(items);continue
        for day,h,a,ev in items:
            try:
                _,_,hk,ak=identity(code,day.isoformat(),h,a)
                hn,an=names.get(hk,set()),names.get(ak,set())
                if len(hn)!=1 or len(an)!=1:raise ValueError("ambiguous current alias")
                home,away=next(iter(hn)),next(iter(an))
                policy=package["leaguePolicy"].get(code,{})
                probs={};chosen={};memo={}
                for market in MARKETS:
                    option=policy.get(market)
                    if option not in WINDOWS:continue
                    window=WINDOWS[option]
                    if window not in memo:memo[window]=feature_rates(rows,home,away,now.date(),window,end)
                    probs[market]=predict(package["models"][option][market]["parameters"],memo[window])
                    chosen[market]=option
                if not probs:raise ValueError("no eligible league policy")
                out.append(dict(league=code,date=day.isoformat(),home=h,away=a,eventId=ev["eventId"],kickoff=ev["kickoff"],historyCutoffExclusive=now.date().isoformat(),probabilities=probs,options=chosen))
            except (ValueError,KeyError,TypeError,AttributeError):excluded["insufficient_or_ambiguous_features"]+=1
    return dict(version=1,mode="shadow_research_only",liveEnabled=False,modelCalibrated=False,modelSha256=model_hash,sourceRevision=manifest["revision"],dailyUpdatedAt=daily["updatedAt"],updatedAt=now.isoformat(),eligibleFixtures=sum(map(len,fixtures.values())),forecastCount=len(out),excluded=dict(excluded),forecasts=out,limitation="Historical raw source names retained for training feature parity; aliases not fused. Turkey excluded because recent cache uses a different provider. No archive settlement or production changes.")

def main():
    from datetime import timezone
    root=Path(".");path=root/"research-data/openfootball"
    manifest,groups=load(path);package,sha=model_package(path/"frozen_logistic_models.json",manifest)
    read=lambda p:json.loads((root/p).read_text())
    daily=read("daily.json")
    now=datetime.now(timezone(timedelta(hours=3)))
    r=build(daily,read("fixture_coverage_audit.json"),read("football_history_cache.json"),manifest,groups,package,sha,now)
    (root/"warehouse_shadow_research.json").write_text(json.dumps(r,ensure_ascii=False,indent=2)+"\n")
    print("WAREHOUSE SHADOW:",json.dumps({k:v for k,v in r.items() if k!="forecasts"}))
if __name__=="__main__":main()
