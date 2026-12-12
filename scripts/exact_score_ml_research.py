"""Research only: chronological boosted goal rates, compared on identical fixtures."""
import json
import numpy as np
from pathlib import Path
from exact_score_distribution_research import prepare, enriched_rates
from extra_league_retraining import partition, vector, MIN_TRAIN, MIN_TUNE, MIN_TEST
from extra_league_training_inventory import build, END
from datetime import date
from score_backtest import score_probability

def enrich_history(raw,rows):
    """Prior-day half scores and opponent-adjusted goal residuals, no target leakage."""
    from collections import defaultdict,deque
    from extra_league_training_inventory import deduplicate
    unique,_,_=deduplicate(raw)
    days=defaultdict(list)
    targets=defaultdict(list)
    for r in unique:
        if r.get("verification")=="single_source_only":days[r["date"]].append(r)
    for r in rows:targets[r["date"]].append(r)
    history=defaultdict(lambda:deque(maxlen=10))
    venue=defaultdict(lambda:deque(maxlen=10))
    for day,group in sorted(days.items()):
        for r in targets[day]:
            l=r["league"]
            for side in ("home","away"):
                past=list(history[l,r[side]])
                for name in ("firstFor","firstAgainst","secondFor","secondAgainst","adjustedFor","adjustedAgainst"):
                    vals=[p[name] for p in past if name in p]
                    r["features"][side+"_"+name]=sum(vals)/len(vals) if len(vals)>=5 else None
                    r["features"][side+"_"+name+"_sample"]=len(vals)
                # Explicit prior-match sample sizes and recency trends.
                # Missing shot data stays missing; never represent it as zero.
                for metric in ("goals","shotsOnTarget","shots"):
                    for direction in ("for","against"):
                        f=r["features"]
                        v5=f.get(side+"_last5_"+metric+"_"+direction)
                        v10=f.get(side+"_last10_"+metric+"_"+direction)
                        n5=f.get(side+"_last5_"+metric+"_sample",0)
                        n10=f.get(side+"_last10_"+metric+"_sample",0)
                        f[side+"_"+metric+"_"+direction+"_trend"]=v5-v10 if v5 is not None and v10 is not None and n5>=3 and n10>=5 else None
                for direction in ("for","against"):
                    f=r["features"]
                    g=f.get(side+"_last10_goals_"+direction)
                    sh=f.get(side+"_last10_shotsOnTarget_"+direction)
                    n=f.get(side+"_last10_shotsOnTarget_sample",0)
                    # Smoothed observed conversion, not xG.
                    f[side+"_conversion_"+direction]=(g+1.4)/(sh+5) if g is not None and sh is not None and sh>=0 and n>=5 and n==f.get(side+"_last10_goals_sample") else None
                # Opponent-adjusted venue form, strictly from earlier match dates.
                seq=list(venue[l,r[side],side])
                for name in ("adjustedFor","adjustedAgainst"):
                    vals=[p[name] for p in seq if name in p]
                    r["features"][side+"_venue_"+name]=sum(vals)/(len(vals)+5) if vals else None
                    r["features"][side+"_venue_"+name+"_sample"]=len(vals)
                # Recent versus longer-term form, with explicit sample coverage.
                for name in ("gf","ga"):
                    vals=[p[name] for p in past]
                    r["features"][side+"_trend_"+name]=(sum(vals[-5:])/5-sum(vals)/len(vals)) if len(vals)>=10 else None
                    r["features"][side+"_trend_"+name+"_sample"]=len(vals)
        pending=[]
        for r in group:
            l,h,a=r["league"],r["home"],r["away"]
            for j,(team,opp) in enumerate(((h,a),(a,h))):
                p={}
                for name,metric in (("first","firstHalfGoals"),("second","secondHalfGoals")):
                    v=r.get("stats",{}).get(metric)
                    if v is not None:p[name+"For"],p[name+"Against"]=v[j],v[1-j]
                past=list(history[l,opp])
                gf=[q["gf"] for q in past]
                ga=[q["ga"] for q in past]
                p["gf"],p["ga"]=r["score"][j],r["score"][1-j]
                if len(past)>=5:
                    p["adjustedFor"]=p["gf"]-sum(ga)/len(ga)
                    p["adjustedAgainst"]=p["ga"]-sum(gf)/len(gf)
                pending.append((l,team,"home" if j==0 else "away",p))
        for l,team,side,p in pending:
            history[l,team].append(p)
            venue[l,team,side].append(p)
    return rows

def metrics(rows, rates):
    hits=[0,0,0]
    loss=0.
    for r,(h,a) in zip(rows,rates):
        actual=tuple(r["observedScore"])
        ranked=sorted(((i,j) for i in range(11) for j in range(11)),key=lambda ij:(-score_probability(h,a,*ij,0),ij))
        for k in range(3):hits[k]+=actual in ranked[:k+1]
        loss-=np.log(max(1e-15,score_probability(h,a,*actual,0)))
    return dict(matches=len(rows),top1Rate=100*hits[0]/len(rows),top2Rate=100*hits[1]/len(rows),top3Rate=100*hits[2]/len(rows),logLoss=float(loss/len(rows)))

def evaluate(rows):
    from xgboost import XGBRegressor
    from lightgbm import LGBMRegressor
    original=[r for r in rows if r['date']<END.isoformat()]
    later=[r for r in rows if END.isoformat()<=r['date']<'2026-11-30']
    train,tune,test=partition(original)
    if len(train)<MIN_TRAIN or len(tune)<MIN_TUNE or len(test)<MIN_TEST:raise ValueError("insufficient data")
    keys=sorted(train[0]["features"])
    X=vector(train,keys)
    y=np.array([r["observedScore"] for r in train])
    constructors={
        "xgboost":lambda:XGBRegressor(objective="count:poisson",n_estimators=100,max_depth=3,learning_rate=.03,n_jobs=1,random_state=42,reg_lambda=10),
        "lightgbm":lambda:LGBMRegressor(objective="poisson",n_estimators=100,num_leaves=7,min_child_samples=40,learning_rate=.03,n_jobs=1,random_state=42,verbosity=-1)}
    predictions={}
    for name,factory in constructors.items():
        fitted=[]
        for j in range(2):
            model=factory()
            model.fit(X,y[:,j])
            fitted.append(model)
        predictions[name]=[np.clip(np.column_stack([m.predict(vector(g,keys)) for m in fitted]),.15,4.) for g in (tune,test,later)]
    base=[np.array([enriched_rates(r,.5,True) for r in g]) for g in (tune,test,later)]
    predictions["eloShotsPoisson"]=base
    candidates=[]
    for name in constructors:
        for w in (0.,.25,.5,.75,1.):
            p=[(1-w)*b+w*q for b,q in zip(base,predictions[name])]
            candidates.append((name,w,p))
    name,w,p=min(candidates,key=lambda v:metrics(tune,v[2][0])["logLoss"])
    results={k:metrics(test,v[1]) for k,v in predictions.items()}
    results["selectedBlend"]=metrics(test,p[1])
    later_results={k:metrics(later,v[2]) for k,v in predictions.items()} if len(later)>=MIN_TEST else {}
    if later_results:later_results["selectedBlend"]=metrics(later,p[2])
    return dict(mode="historical_research_only",independentValidation=False,productionModelValidated=False,xgIncluded=False,trainMatches=len(train),tuneMatches=len(tune),testMatches=len(test),selectedBlend=dict(model=name,weight=w),models=results,laterMatches=len(later),laterModels=later_results,laterStart=END.isoformat(),laterEndExclusive="2026-11-30",laterRefitted=False)

if __name__=="__main__":
    inventory,rows=build(end=date(2026,11,30))
    if inventory["successfulSources"]!=inventory["requestedSources"]:raise SystemExit("incomplete sources")
    result=evaluate(enrich_history(rows,prepare(rows)))
    Path("exact_score_ml_research.json").write_text(json.dumps(result,indent=2))
    print("EXACT_SCORE_ML",json.dumps(result))
