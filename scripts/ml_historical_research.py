"""Retrospective ML comparison on prior-only model features, frozen chronological splits."""
import numpy as np
from sklearn.linear_model import LogisticRegression, PoissonRegressor
from sklearn.ensemble import HistGradientBoostingClassifier, HistGradientBoostingRegressor
from sklearn.preprocessing import StandardScaler
from sklearn.pipeline import make_pipeline
from team_strength_research import MODELS,MARKETS,event,probability,fit_bins
from league_calibration_research import summarize
from score_backtest import score_metrics

def features(rows):
    return np.asarray([[v for model in MODELS for v in row[1][model]] for row in rows],dtype=float)

def compare(rows,selection_start,test_start,cohort_by_row=None):
    if selection_start>=test_start:raise ValueError("invalid chronological boundaries")
    train=[r for r in rows if r[0]<selection_start]
    val=[r for r in rows if selection_start<=r[0]<test_start]
    test=[r for r in rows if r[0]>=test_start]
    counts=dict(training=len(train),selection=len(val),test=len(test))
    if min(counts.values())<100:return dict(status="insufficient_data",counts=counts)
    X,V,T=map(features,(train,val,test))
    cohorts={}
    if cohort_by_row is not None:
        for code in sorted(set(cohort_by_row.values())):
            indices=np.asarray([i for i,r in enumerate(test) if cohort_by_row[id(r)]==code],dtype=int)
            cohorts[code]=dict(tested=len(indices),status="descriptive" if len(indices)>=100 else "insufficient_sample",markets={},exactScore={})
        cohort_indices={code:np.asarray([i for i,r in enumerate(test) if cohort_by_row[id(r)]==code],dtype=int) for code in cohorts}
    markets={}
    for i,name in enumerate(MARKETS):
        y=np.asarray([event(r,i) for r in train])
        if len(set(y))<2:
            markets[name]=dict(status="insufficient_classes");continue
        v=np.asarray([event(r,i) for r in val])
        def old(rows,model):
            return np.asarray([probability(r[1][model],i) for r in rows])
        # Fixed hyperparameters; all fitting uses only the training seasons.
        estimators={"logistic":make_pipeline(StandardScaler(),LogisticRegression(C=.1,max_iter=500)),
                    "hist_gradient":HistGradientBoostingClassifier(max_iter=100,max_leaf_nodes=15,min_samples_leaf=100,l2_regularization=5,early_stopping=False,random_state=42)}
        for est in estimators.values():est.fit(X,y)
        calibrations={m:fit_bins(train,m,i) for m in MODELS}
        def probs(rows,xx):
            out={"constant":np.full(len(rows),y.mean())}
            for m in MODELS:
                p=old(rows,m);bins=calibrations[m]
                out[m+"_calibrated"]=np.asarray([bins[min(9,int(q*10))] for q in p])
            for k,est in estimators.items():
                p=est.predict_proba(xx)[:,1]
                out[k]=p
                out[k+"_blend"]=.5*p+.5*out["opponent_adjusted_calibrated"]
            return out
        def metrics(p,actual):return summarize(list(zip(p.tolist(),actual.tolist())))
        vp=probs(val,V)
        selection={k:metrics(p,v) for k,p in vp.items()}
        chosen=min(selection,key=lambda k:(selection[k]["brier"],k))
        classical=min([k for k in selection if k=="constant" or k.endswith("_calibrated")],key=lambda k:(selection[k]["brier"],k))
        tp=probs(test,T)
        actual=np.asarray([event(r,i) for r in test])
        final={k:metrics(tp[k],actual) for k in dict.fromkeys(("constant",classical,chosen))}
        final["legacy"]=metrics(old(test,"legacy"),actual)
        markets[name]=dict(selected=chosen,classicalSelected=classical,selection=selection,final=final)
        for code,group in cohorts.items():
            ix=cohort_indices[code]
            if len(ix):group["markets"][name]=dict(selected=chosen,legacy=metrics(old(test,"legacy")[ix],actual[ix]),candidate=metrics(tp[chosen][ix],actual[ix]),constant=metrics(tp["constant"][ix],actual[ix]))
    models={}
    for idx in (2,3):
        y=np.asarray([r[idx] for r in train])
        if not np.any(y>0):return dict(status="insufficient_goal_variation",counts=counts,markets=markets)
        linear=make_pipeline(StandardScaler(),PoissonRegressor(alpha=.5,max_iter=500))
        tree=HistGradientBoostingRegressor(loss="poisson",max_iter=100,max_leaf_nodes=15,min_samples_leaf=100,l2_regularization=5,early_stopping=False,random_state=42)
        for key,est in (("poisson_regression",linear),("hist_goal_regression",tree)):
            est.fit(X,y);models.setdefault(key,[]).append(est)
    def score_options(rows,xx):
        options={m:np.asarray([r[1][m] for r in rows]) for m in MODELS}
        for k,ests in models.items():
            rates=np.clip(np.column_stack([e.predict(xx) for e in ests]),.15,4.)
            options[k]=rates
            options[k+"_blend"]=.5*rates+.5*options["opponent_blend"]
        return options
    def score_eval(rows,rates):
        return score_metrics([(r[0],float(x),float(y),r[2],r[3]) for r,(x,y) in zip(rows,rates)],0.)
    sv={k:score_eval(val,v) for k,v in score_options(val,V).items()}
    chosen=min(sv,key=lambda k:(sv[k]["logLoss"],k))
    classical=min(MODELS,key=lambda k:(sv[k]["logLoss"],k))
    st=score_options(test,T)
    final={k:score_eval(test,st[k]) for k in dict.fromkeys(("legacy",classical,chosen))}
    for code,group in cohorts.items():
        ix=cohort_indices[code]
        if len(ix):
            part=[test[i] for i in ix]
            group["exactScore"]=dict(selected=chosen,legacy=score_eval(part,st["legacy"][ix]),candidate=score_eval(part,st[chosen][ix]))
    result=dict(status="research_only",counts=counts,markets=markets,exactScore=dict(selected=chosen,classicalSelected=classical,selection=sv,final=final))
    if cohort_by_row is not None:result["cohorts"]=cohorts
    return result
