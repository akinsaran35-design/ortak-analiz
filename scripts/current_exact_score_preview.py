"""Research preview only; uses the frozen Elo+shots Poisson formula, not production."""
import json,math
from datetime import datetime,timedelta
from pathlib import Path
from collections import defaultdict
from results_source_pilot import TR,read
from extra_league_training_inventory import parse_season,deduplicate
from exact_score_distribution_research import prepare,enriched_rates,top_scores
from bayes_daily_shadow import LEAGUES,team_key

def candidate_rates(report,fixture,kick,now):
    """Fail closed on stale, ambiguous or unapproved research candidates."""
    try:
        if report.get("mode")!="research_only" or report.get("productionApproved") is not False or report["decision"].get("status")!="evaluated":return None
        stamp=datetime.fromisoformat(report["generatedAt"])
        if not timedelta(0)<=now-stamp<=timedelta(hours=24) or stamp>=kick-timedelta(minutes=5):return None
        if report["historyCutoffExclusive"]!=stamp.astimezone(TR).date().isoformat() or stamp.astimezone(TR).date()!=now.astimezone(TR).date():return None
        hits=[r for r in report["forecasts"] if r["eventId"]==str(fixture["fixtureEventId"])]
        if len(hits)!=1:return None
        r=hits[0]
        if r["league"]!=fixture["league"] or r["match"]!=fixture["match"] or datetime.fromisoformat(r["kickoff"])!=kick:return None
        v=r["expectedGoals"]
        if not isinstance(v,list) or len(v)!=2 or not all(type(x) in (int,float) and math.isfinite(x) and .15<=x<=4 for x in v):return None
        return v
    except (ValueError,TypeError,KeyError,AttributeError):return None

def poisson_scores(rates):
    h,a=rates
    return sorted(((math.exp(-h-a)*h**i*a**j/(math.factorial(i)*math.factorial(j)),i,j) for i in range(21) for j in range(21)),key=lambda v:(-v[0],v[1],v[2]))[:3]

def generate(daily,now,clock,reader=read,xg_report=None):
    cutoff=now.astimezone(TR).date()
    fixtures=[]
    diagnostics=defaultdict(int)
    for f in daily.get("upcoming",[]):
        try:
            k=datetime.fromisoformat(f["fixtureKickoff"].replace("Z","+00:00"))
            if not now+timedelta(minutes=5)<k<=now+timedelta(days=7):
                diagnostics["outside_window"]+=1;continue
            if f.get("fixtureSource")!="ESPN":
                diagnostics["unsupported_source"]+=1;continue
            l=LEAGUES[f["league"]]
            h,a=f["match"].split(" – ")
            if not str(f["fixtureEventId"]).isdigit():continue
            fixtures.append((f,k,l,team_key(l,h),team_key(l,a)))
        except (ValueError,TypeError,KeyError,AttributeError):
            diagnostics["invalid_fixture"]+=1;continue
    diagnostics["eligible_fixtures"]=len(fixtures)
    rows=[];errors=[]
    for l in sorted({x[2] for x in fixtures}):
        league_rows=[]
        for year in range(2023,cutoff.year+1):
            if cutoff.month<7 and year==cutoff.year:continue
            url=f"https://football-data.co.uk/mmz4281/{year%100:02d}{(year+1)%100:02d}/{l}.csv"
            try:
                rs,_=parse_season(reader(url),l,year,url,end=cutoff)
                for r in rs:
                    r["home"]=team_key(l,r["home"]);r["away"]=team_key(l,r["away"])
                league_rows.extend(r for r in rs if r["home"] and r["away"] and r["home"]!=r["away"])
            except (OSError,ValueError,TypeError,KeyError,AttributeError) as e:
                errors.append(l+":"+str(year)+":"+type(e).__name__)
                # Keep successful seasons; per-team freshness and sample gates still apply.
                continue
        rows.extend(league_rows)
    rows,_,_=deduplicate(rows)
    latest={}
    for r in rows:
        for t in (r["home"],r["away"]):latest[r["league"],t]=max(latest.get((r["league"],t),""),r["date"])
    eligible={}
    for f,k,l,h,a in fixtures:
        if not h or not a or h==a or any(latest.get((l,t),"")<(cutoff-timedelta(days=21)).isoformat() for t in (h,a)):
            diagnostics["missing_or_stale_history"]+=1;continue
        eligible.setdefault((l,h,a),[]).append((f,k))
    # Synthetic target rows are all on cutoff day and never enter any target feature.
    targets=[dict(league=l,date=cutoff.isoformat(),home=h,away=a,score=[0,0],stats={},source="fixture_target_only",verification="single_source_only") for l,h,a in eligible]
    prepared=prepare(rows+targets)
    forecast=[]
    ml={}
    ml_error=None
    hybrid={}
    hybrid_audit=None
    try:
        from exact_score_ml_research import enrich_history
        from extra_league_retraining import vector
        from xgboost import XGBRegressor
        from lightgbm import LGBMRegressor
        import numpy as np
        enriched=enrich_history(rows+targets,prepared)
        train=[r for r in enriched if r["date"]<cutoff.isoformat()]
        future=[r for r in enriched if r["date"]==cutoff.isoformat()]
        if len(train)>=1000 and future:
            keys=sorted(train[0]["features"])
            X=vector(train,keys)
            Y=np.array([r["observedScore"] for r in train])
            F=vector(future,keys)
            factories={"xgboost":lambda:XGBRegressor(objective="count:poisson",n_estimators=100,max_depth=3,learning_rate=.03,n_jobs=1,random_state=42,reg_lambda=10),"lightgbm":lambda:LGBMRegressor(objective="poisson",n_estimators=100,num_leaves=7,min_child_samples=40,learning_rate=.03,n_jobs=1,random_state=42,verbosity=-1)}
            # Chronological fitting, calibration and untouched evaluation.
            # Separate from the existing full-history ML candidates.
            from hybrid_score_calibration import fit_candidate
            try:
                hybrid,hybrid_audit=fit_candidate(train,future,keys,vector,factories,enriched_rates)
            except (ValueError,TypeError,KeyError,RuntimeError) as e:
                hybrid_audit={"status":"unavailable","reason":type(e).__name__}
            for name,factory in factories.items():
                # Preserve the established 160-feature LightGBM reference.
                # New trends/conversion columns remain isolated in research ablation.
                model_keys=[k for k in keys if not (k.endswith("_trend") or "_conversion_" in k)] if name=="lightgbm" else keys
                model_X=vector(train,model_keys)
                model_F=vector(future,model_keys)
                rates=[]
                for j in range(2):
                    model=factory()
                    model.fit(model_X,Y[:,j])
                    rates.append(np.clip(model.predict(model_F),.15,4.))
                for i,r in enumerate(future):
                    ml.setdefault((r["league"],r["home"],r["away"]),{})[name]=[float(v[i]) for v in rates]
    except (ImportError,ValueError,TypeError,KeyError,RuntimeError) as e:
        ml={}
        ml_error=type(e).__name__
    for r in prepared:
        if r["date"]!=cutoff.isoformat():continue
        fts=r["features"]
        if any(fts.get(side+"_last10_shotsOnTarget_sample",0)<5 for side in ("home","away")):
            diagnostics["insufficient_shots"]+=1;continue
        if any(fts.get(side+"_last10_goals_sample",0)<10 for side in ("home","away")):
            diagnostics["insufficient_goals"]+=1;continue
        # Retain actual evidence dates and sample sizes for downstream HT/FT checks.
        evidence={side:{"historyThrough":latest[r["league"],r[side]],"goalsSample":int(fts[side+"_last10_goals_sample"]),"shotsOnTargetSample":int(fts[side+"_last10_shotsOnTarget_sample"])} for side in ("home","away")}
        h,a=enriched_rates(r,.5,True)
        scores=top_scores(r,("elo_shots",.5,0.))
        for f,k in eligible[r["league"],r["home"],r["away"]]:
            stamp=clock()
            if stamp+timedelta(minutes=5)>=k:continue
            xg=candidate_rates(xg_report or {},f,k,stamp)
            forecast.append(dict(inputEvidence=evidence,xgResearch={"expectedGoals":xg,"topScores":[dict(score=[i,j],probability=p) for p,i,j in poisson_scores(xg)],"source":"pitchapi_lightgbm_calibrated","candidateApproved":(xg_report or {}).get("decision",{}).get("candidateApproved") is True,"productionApproved":False} if xg else None,date=f["date"],league=f["league"],match=f["match"],eventId=str(f["fixtureEventId"]),kickoff=k.isoformat(),generatedAt=stamp.isoformat(),historyCutoffExclusive=cutoff.isoformat(),expectedGoals=[h,a],researchML=ml.get((r["league"],r["home"],r["away"]),{}),hybridResearch=hybrid.get((r["league"],r["home"],r["away"])),topScores=[dict(score=[i,j],probability=p) for p,i,j in scores]))
    return dict(mode="research_only",productionApproved=False,model="elo_shots_poisson_frozen",updatedAt=clock().isoformat(),sourceUpdatedAt=daily.get("updatedAt"),errors=errors,coverageDiagnostics=dict(diagnostics),mlError=ml_error,hybridAudit=hybrid_audit,forecasts=forecast)

if __name__=="__main__":
    clock=lambda:datetime.now(TR)
    try:xg_report=json.loads(Path("pitchapi_daily_candidates.json").read_text())
    except (OSError,ValueError):xg_report={}
    report=generate(json.loads(Path("daily.json").read_text()),clock(),clock,xg_report=xg_report)
    Path("current_exact_score_preview.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n")
    print(json.dumps(dict(forecasts=len(report["forecasts"]),errors=report["errors"])))
