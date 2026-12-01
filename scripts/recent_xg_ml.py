"""Matched goals-only vs xG tree-model ablation. Reused historical holdout, research only."""
from collections import defaultdict
import math
from extra_league_score_audit import MARKETS,score_class,xgb_market_probabilities,paired_date_bootstrap
from league_calibration_research import summarize
from team_strength_research import probability
from verified_outcome_model_replay import binary_diagnostics

def labels(row):
    h,a=row[4:6]
    return (int(h+a>=2),int(h+a>=3),int(h>0 and a>0))

def features(row,include_xg):
    return tuple(row[6])+tuple(row[2] if include_xg else ())

def fit_predict(train,test,name,include_xg):
    import numpy as np
    x=np.array([features(r,include_xg) for r in train],dtype=float)
    y=np.array([score_class(labels(r)) for r in train])
    z=np.array([features(r,include_xg) for r in test],dtype=float)
    if set(y)!=set(range(5)):raise ValueError("missing training outcome class")
    if name=="catboost":
        from catboost import CatBoostClassifier
        model=CatBoostClassifier(loss_function="MultiClass",iterations=100,depth=3,
            learning_rate=.05,l2_leaf_reg=10,random_seed=653,thread_count=1,
            bootstrap_type="No",random_strength=0,allow_writing_files=False,verbose=False)
    elif name=="xgboost":
        from xgboost import XGBClassifier
        model=XGBClassifier(objective="multi:softprob",num_class=5,n_estimators=100,max_depth=3,
            learning_rate=.05,min_child_weight=10,reg_lambda=10,random_state=653,n_jobs=1,tree_method="hist")
    else:raise ValueError("unknown candidate")
    model.fit(x,y)
    if list(model.classes_)!=list(range(5)):raise ValueError("unexpected class order")
    return [xgb_market_probabilities(p) for p in model.predict_proba(z)]

def compare(train,test,fitter=fit_predict,minimum=250):
    report=dict(status="insufficient_data",trainingSeason=2024,testSeason=2025,
        trainingMatches=len(train),testMatches=len(test),repeatedHistoricalHoldout=True,
        independentValidation=False,productionModelValidated=False,automaticApproval=False,
        fixedHyperparameters=True,researchTrainingOnly=True,jointExactScoreAvailable=False)
    if min(len(train),len(test))<minimum:return report
    if max(r[0] for r in train)>=min(r[0] for r in test):raise ValueError("overlapping dates")
    preds={"goals_poisson":[tuple(probability(r[6],i) for i in range(3)) for r in test],
        "fixed_xg_poisson":[tuple(probability(tuple((g+x)/2 for g,x in zip(r[6],r[2])),i) for i in range(3)) for r in test]}
    for name in ("catboost","xgboost"):
        for use in (False,True):
            preds[name+("_xg" if use else "_goals")]=fitter(train,test,name,use)
    for values in preds.values():
        if len(values)!=len(test) or any(len(p)!=3 or any(not math.isfinite(v) or not 0<=v<=1 for v in p)
            or p[0]+1e-9<max(p[1],p[2]) for p in values):raise ValueError("invalid predictions")
    metrics={};comparisons={}
    for i,market in enumerate(MARKETS):
        y=[labels(r)[i] for r in test]
        metrics[market]={name:dict(**summarize(list(zip([p[i] for p in values],y))),
            diagnostics=binary_diagnostics([p[i] for p in values],y)) for name,values in preds.items()}
        comparisons[market]={}
        for name in ("catboost","xgboost"):
            for ref in (name+"_goals","fixed_xg_poisson"):
                days=defaultdict(list)
                for r,b,p,v in zip(test,preds[ref],preds[name+"_xg"],y):
                    days[r[0].isoformat()].append((b[i]-v)**2-(p[i]-v)**2)
                comparisons[market][name+"_xg_vs_"+ref]=paired_date_bootstrap(days)
    report.update(status="research_only",featureSets={"goals":2,"goalsPlusXg":4},
        marketMetrics=metrics,pairedBrierImprovement=comparisons,usedTestForSelection=False)
    return report
