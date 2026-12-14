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

def feature_subset_keys(row,mode):
    keys=sorted(row[7])
    if mode=="compact_goals":
        return [k for k in keys if ("_goals_" in k and not k.endswith("_sample")) or k.endswith("_points") or k.endswith("_restDays") or k.startswith("league")]
    if mode=="compact_shots":
        return [k for k in keys if (("_goals_" in k or "_shots_" in k or "_shotsOnTarget_" in k) and not k.endswith("_sample")) or k.endswith("_points") or k.endswith("_restDays") or k.startswith("league")]
    if mode=="compact_recent":
        return [k for k in keys if ("_last5_" in k and not k.endswith("_sample") and not k.endswith("_matches")) or k.endswith("_restDays") or k.startswith("league")]
    raise ValueError("unknown compact feature group")

def features(row,include_xg):
    if include_xg in ("compact_goals","compact_shots","compact_recent"):
        keys=feature_subset_keys(row,include_xg)
        return tuple(row[6])+tuple(row[2])+tuple(float("nan") if row[7][k] is None else float(row[7][k]) for k in keys)
    if include_xg=="compact_strength_venue":
        # Small prior-only group: venue goals, recent rest/points, opponent-adjusted xG.
        venue=[k for k in sorted(row[7]) if
            (k.startswith(("homeVenue_","awayVenue_")) and "_last10_goals_" in k and not k.endswith("_sample"))
            or k.endswith("_restDays")]
        strength=[k for k in sorted(row[8]) if k in ("elo_difference","elo_home_expected")
            or ("_strength5_" in k and k.endswith(("points","adjusted_xgf","adjusted_xga","xg_matches")))]
        values=[row[7][k] for k in venue]+[row[8][k] for k in strength]
        return tuple(row[6])+tuple(row[2])+tuple(float("nan") if v is None else float(v) for v in values)
    if include_xg in ("form","form_xg","strength_xg"):
        values=tuple(float("nan") if v is None else float(v) for _,v in sorted(row[7].items()))
        extra=tuple(float("nan") if v is None else float(v) for _,v in sorted(row[8].items())) if include_xg=="strength_xg" else ()
        return tuple(row[6])+values+tuple(row[2] if include_xg!="form" else ())+extra
    return tuple(row[6])+tuple(row[2] if include_xg else ())

def enrich(matched,reference,code,canonical):
    """Join only exact score-agreed fixtures; target-day stats never enter vectors."""
    from statsbomb_xg_research import replay
    from extra_league_features import feature_rows
    from datetime import date
    ref=defaultdict(list)
    for r in reference:
        ref[(date.fromisoformat(r["date"]),canonical(code,r["home"]),canonical(code,r["away"]))].append(r)
    clean=[]
    for d,mid,h,a,hg,ag,xg in matched:
        candidates=ref[(d,h,a)]
        if len(candidates)!=1 or tuple(candidates[0]["score"])!=(hg,ag):
            raise ValueError("feature join score mismatch")
        clean.append(dict(candidates[0],league=code,date=d.isoformat(),home=h,away=a,
                          verification="single_source_only"))
    table={(r["date"],r["home"],r["away"]):r["features"] for r in feature_rows(clean)}
    from recent_xg_strength import strength_rows
    strength=strength_rows(matched)
    result=[]
    for row in replay(matched,with_identity=True):
        key=(row[0].isoformat(),row[7],row[8])
        if key not in table:raise ValueError("missing prior-only feature row")
        result.append((*row[:7],table[key],strength[(row[0],row[7],row[8])]))
    return result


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

def compare(train,test,fitter=fit_predict,minimum=250,extended=False,strength=False):
    report=dict(status="insufficient_data",trainingSeason=2024,testSeason=2025,
        trainingMatches=len(train),testMatches=len(test),repeatedHistoricalHoldout=True,
        independentValidation=False,productionModelValidated=False,automaticApproval=False,
        fixedHyperparameters=True,researchTrainingOnly=True,jointExactScoreAvailable=False)
    if min(len(train),len(test))<minimum:return report
    if max(r[0] for r in train)>=min(r[0] for r in test):raise ValueError("overlapping dates")
    preds={"goals_poisson":[tuple(probability(r[6],i) for i in range(3)) for r in test],
        "fixed_xg_poisson":[tuple(probability(tuple((g+x)/2 for g,x in zip(r[6],r[2])),i) for i in range(3)) for r in test]}
    modes=[("goals",False),("xg",True)]
    if extended:
        keys=set(train[0][7])
        if not keys or any(set(r[7])!=keys for r in train+test):
            raise ValueError("inconsistent feature schema")
        modes.extend([("form","form"),("form_xg","form_xg")])
    if strength:
        if not extended:raise ValueError("strength comparison requires form features")
        strength_keys=set(train[0][8])
        if not strength_keys or any(set(r[8])!=strength_keys for r in train+test):
            raise ValueError("inconsistent strength schema")
        modes.append(("strength_xg","strength_xg"))
    for name in ("catboost","xgboost"):
        for suffix,use in modes:
            preds[name+"_"+suffix]=fitter(train,test,name,use)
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
            pairs=[(name+"_xg",name+"_goals"),(name+"_xg","fixed_xg_poisson")]
            if extended:
                pairs.extend((name+"_form_xg",ref) for ref in (name+"_form",name+"_xg","fixed_xg_poisson"))
            if strength:
                pairs.extend((name+"_strength_xg",ref) for ref in (name+"_form_xg","fixed_xg_poisson"))
            for candidate,ref in pairs:
                days=defaultdict(list)
                for r,b,p,v in zip(test,preds[ref],preds[candidate],y):
                    days[r[0].isoformat()].append((b[i]-v)**2-(p[i]-v)**2)
                comparisons[market][candidate+"_vs_"+ref]=paired_date_bootstrap(days)
    report.update(status="research_only",featureSets={"goals":2,"goalsPlusXg":4},
        marketMetrics=metrics,pairedBrierImprovement=comparisons,usedTestForSelection=False)
    if extended:
        report["featureSets"].update(form=2+len(keys),formPlusXg=4+len(keys))
        report["formFeatureCount"]=len(keys)
        report["formFeatureCoverage"]={name:{k:sum(r[7][k] is not None for r in group)/len(group)
            for k in sorted(keys)} for name,group in (("train",train),("test",test))}
        report["historicalStatValuesIndependentlyVerified"]=False
    if strength:
        report["featureSets"]["strengthPlusFormXg"]=4+len(keys)+len(strength_keys)
        report["strengthFeatureCount"]=len(strength_keys)
        report["strengthFeatureCoverage"]={name:{k:sum(r[8][k] is not None for r in group)/len(group)
            for k in sorted(strength_keys)} for name,group in (("train",train),("test",test))}
        report["strengthAdjustment"]="fixed opponent Elo factor, 30-day recency half-life"
    return report
