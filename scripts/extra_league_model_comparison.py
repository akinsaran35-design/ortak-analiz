"""V6.54 matched historical model comparison. Reused holdout, research only."""
import json
from datetime import datetime
from pathlib import Path
from extra_league_training_inventory import build
from extra_league_features import feature_rows,SEQUENCE_CHANNELS,SEQUENCE_LENGTH
from extra_league_retraining import (partition,label,vector,fit_predict,baseline,blend,
    metrics,MIN_TRAIN,MIN_TUNE,MIN_TEST,WEIGHTS,TUNE_START,TEST_START)
from extra_league_score_audit import score_class,xgb_market_probabilities
from results_source_pilot import TR
from verified_outcome_model_replay import binary_diagnostics
from extra_league_score_audit import MARKETS

def alternative_fit(train,tune,test,keys,name,diagnostics=None):
    import numpy as np
    y=np.array([score_class(label(r)) for r in train])
    if set(y)!=set(range(5)):
        raise ValueError("missing class")
    if name=="lightgbm":
        from lightgbm import LGBMClassifier
        model=LGBMClassifier(objective="multiclass",num_class=5,n_estimators=100,max_depth=3,
            num_leaves=8,learning_rate=.05,min_child_samples=20,reg_lambda=10,
            random_state=653,n_jobs=1,deterministic=True,force_col_wise=True,verbosity=-1)
    elif name=="catboost":
        from catboost import CatBoostClassifier
        model=CatBoostClassifier(loss_function="MultiClass",iterations=100,depth=3,
            learning_rate=.05,l2_leaf_reg=10,random_seed=653,thread_count=1,
            bootstrap_type="No",random_strength=0,allow_writing_files=False,verbose=False)
    elif name=="neural_mlp":
        from sklearn.impute import SimpleImputer
        from sklearn.preprocessing import StandardScaler
        from sklearn.neural_network import MLPClassifier
        from sklearn.pipeline import make_pipeline
        # All preprocessing is fitted only on the chronological training partition.
        model=make_pipeline(SimpleImputer(strategy="median",keep_empty_features=True),
            StandardScaler(),MLPClassifier(hidden_layer_sizes=(16,),alpha=1.0,
                max_iter=500,random_state=653,early_stopping=True,validation_fraction=.2,
                n_iter_no_change=20,shuffle=True))
    else:
        raise ValueError("unknown model")
    model.fit(vector(train,keys),y)
    if name=="neural_mlp" and diagnostics is not None:
        mlp=model.steps[-1][1]
        diagnostics.update(iterations=int(mlp.n_iter_),maxIterations=int(mlp.max_iter),
            reachedIterationLimit=bool(mlp.n_iter_>=mlp.max_iter),
            internalValidationAccuracy=float(mlp.best_validation_score_))
    if list(model.classes_)!=list(range(5)):
        raise ValueError("unexpected class order")
    return [[xgb_market_probabilities(p) for p in model.predict_proba(vector(group,keys))] for group in (tune,test)]

def equal_ensemble(predictions):
    """Fixed, equal weights; never fit on tuning or test labels."""
    import math
    if not predictions or len({len(p) for p in predictions.values()})!=1:
        raise ValueError("invalid ensemble shape")
    members=list(predictions.values())
    if any(len(q)!=3 or any(not math.isfinite(v) or not 0<=v<=1 for v in q)
           for group in members for q in group):
        raise ValueError("invalid ensemble probability")
    return [tuple(sum(q[i] for q in row)/len(row) for i in range(3)) for row in zip(*members)]

def choose(tune,predictions):
    if not tune or any(len(q)!=len(tune) for q in predictions.values()):
        raise ValueError("invalid tuning predictions")
    def loss(pred,w):
        return sum((p-y)**2 for r,q in zip(tune,pred) for p,y in zip(blend(baseline(r),q,w),label(r)))/(3*len(tune))
    ref=[baseline(r) for r in tune]
    baseline_loss=loss(ref,0)
    best=(baseline_loss,"poisson",0)
    for name,pred in sorted(predictions.items()):
        for w in WEIGHTS[1:]:
            score=loss(pred,w)
            if score<best[0]-1e-12:
                best=(score,name,w)
    return best if baseline_loss-best[0]>=.001 else (baseline_loss,"poisson",0)

def sequence_coverage(rows):
    """Availability only: never trains or approves a sequential model."""
    by_league={}
    eligible=0
    observed=[0]*len(SEQUENCE_CHANNELS)
    for r in rows:
        counts=by_league.setdefault(r["league"],{"rows":0,"eligible":0})
        counts["rows"]+=1
        s=r.get("sequences",{})
        home,away=s.get("home"),s.get("away")
        if home is None or away is None:
            continue
        if any(len(x)!=SEQUENCE_LENGTH or any(len(v)!=len(SEQUENCE_CHANNELS) for v in x) for x in (home,away)):
            raise ValueError("sequence shape")
        counts["eligible"]+=1
        eligible+=1
        for x in home+away:
            for i,v in enumerate(x):
                observed[i]+=v is not None
    denom=eligible*2*SEQUENCE_LENGTH
    return dict(rows=len(rows),eligible=eligible,byLeague=by_league,
        channelCoverage={k:round(100*n/denom,2) if denom else None for k,n in zip(SEQUENCE_CHANNELS,observed)})

def comparison_diagnostics(rows,predictions):
    """Same held-out rows and threshold for every candidate; descriptive only."""
    if not rows or len(predictions)!=len(rows) or any(len(p)!=3 for p in predictions):
        raise ValueError("invalid comparison predictions")
    return {name:binary_diagnostics([p[i] for p in predictions],[label(r)[i] for r in rows])
            for i,name in enumerate(MARKETS)}

def compare(rows,fitters=None):
    train,tune,test=partition(rows)
    report=dict(version="6.54",mode="historical_research_only",trainingMatches=len(train),
        tuningMatches=len(tune),testMatches=len(test),tuneStart=TUNE_START,testStart=TEST_START,
        repeatedHoldout=True,independentValidation=False,productionModelValidated=False,
        candidateRevision="neural-ensemble-2",xgIncluded=False,
        existingArchivesModified=False,trainingSourceVerification="single_source_only",
        status="insufficient_data")
    report["sequenceResearch"]=dict(mode="availability_only",length=SEQUENCE_LENGTH,
        trained=False,channels=list(SEQUENCE_CHANNELS),
        partitions={name:sequence_coverage(group) for name,group in (("train",train),("tune",tune),("test",test))})
    if len(train)<MIN_TRAIN or len(tune)<MIN_TUNE or len(test)<MIN_TEST:
        return report
    keys=sorted(train[0]["features"])
    if not all(set(r["features"])==set(keys) for r in train+tune+test):
        raise ValueError("feature schema mismatch")
    neural_diagnostics={}
    if fitters is None:
        fitters={"xgboost":fit_predict,
            "lightgbm":lambda *a:alternative_fit(*a,"lightgbm"),
            "catboost":lambda *a:alternative_fit(*a,"catboost"),
            "neural_mlp":lambda *a:alternative_fit(*a,"neural_mlp",diagnostics=neural_diagnostics)}
    results={name:fit(train,tune,test,keys) for name,fit in fitters.items()}
    if any(len(t)!=len(tune) or len(v)!=len(test) for t,v in results.values()):
        raise ValueError("prediction length")
    if len(results)>1:
        results["equal_ensemble"]=tuple(equal_ensemble({name:pair[i] for name,pair in results.items()}) for i in (0,1))
    tree_names=("xgboost","lightgbm","catboost")
    if all(name in results for name in tree_names):
        results["tree_ensemble"]=tuple(equal_ensemble({name:results[name][i] for name in tree_names}) for i in (0,1))
    # Keep the neural candidate visible in research metrics, but do not select
    # it or an ensemble containing it when the optimizer exhausted its budget.
    eligible={name:t for name,(t,v) in results.items()}
    if neural_diagnostics.get("reachedIterationLimit"):
        eligible.pop("neural_mlp",None)
        eligible.pop("equal_ensemble",None)
    loss,selected,w=choose(tune,eligible)
    report["neuralDiagnostics"]=neural_diagnostics
    report["eligibleCandidates"]=sorted(eligible)
    # The test data cannot change selection. All comparisons are descriptive.
    comparisons={}
    for name,(_,pred) in results.items():
        comparisons[name]={k:m["xgboost"] for k,m in metrics(test,pred,1).items()}
    selected_pred=results[selected][1] if selected!="poisson" else [baseline(r) for r in test]
    final=metrics(test,selected_pred,w)
    base_pred=[baseline(r) for r in test]
    report["classificationDiagnostics"]=dict(
        poisson=comparison_diagnostics(test,base_pred),
        selected=comparison_diagnostics(test,[blend(p,q,w) for p,q in zip(base_pred,selected_pred)]),
        candidates={name:comparison_diagnostics(test,pred) for name,(_,pred) in results.items()},
        threshold=.5,retrospectiveOnly=True)
    report.update(status="evaluated",featureCount=len(keys),selectedModel=selected,selectedWeight=w,
        tuningMeanBrier=round(loss,6),minimumTuneImprovement=.001,candidateMetrics=comparisons,
        markets={k:dict(n=m["n"],poisson=m["poisson"],selected=m["blended"],
        descriptiveBootstrap=m["descriptiveBootstrap"]) for k,m in final.items()})
    return report

if __name__=="__main__":
    inventory,rows=build()
    if inventory["successfulSources"]!=inventory["requestedSources"]:
        raise SystemExit("incomplete historical source inventory")
    report=compare(feature_rows(rows,include_sequences=True))
    report["updatedAt"]=datetime.now(TR).isoformat()
    Path("extra_model_comparison.json").write_text(json.dumps(report,indent=2)+"\n")
    print("HISTORICAL_COMPARISON_654",json.dumps(report))
    if report["status"]!="evaluated":
        raise SystemExit("insufficient historical sample")
