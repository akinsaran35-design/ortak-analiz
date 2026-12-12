"""Research only: chronological boosted goal rates, compared on identical fixtures."""
import json
import numpy as np
from pathlib import Path
from exact_score_distribution_research import prepare, enriched_rates
from extra_league_retraining import partition, vector, MIN_TRAIN, MIN_TUNE, MIN_TEST
from extra_league_training_inventory import build, END
from datetime import date
from score_backtest import score_probability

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
    result=evaluate(prepare(rows))
    Path("exact_score_ml_research.json").write_text(json.dumps(result,indent=2))
    print("EXACT_SCORE_ML",json.dumps(result))
