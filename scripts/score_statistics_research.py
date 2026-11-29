"""Matched goal-regression feature research, with valid Dixon-Coles dependence."""
import numpy as np
from sklearn.ensemble import HistGradientBoostingRegressor
from score_backtest import score_metrics,log_loss,RHOS
from team_strength_research import MODELS

def compare_scores(rows,selection_start,test_start):
    if selection_start>=test_start:raise ValueError("invalid split")
    train=[r for r in rows if r[0][0]<selection_start]
    val=[r for r in rows if selection_start<=r[0][0]<test_start]
    test=[r for r in rows if r[0][0]>=test_start]
    counts=dict(training=len(train),selection=len(val),test=len(test))
    if min(counts.values())<100:return dict(status="insufficient_data",counts=counts)
    def matrix(part,rich):
        return np.asarray([[v for model in MODELS for v in r[0][1][model]]+(r[1] if rich else []) for r in part],dtype=float)
    def scored(part,rates):
        return [(r[0][0],float(x),float(y),r[0][2],r[0][3]) for r,(x,y) in zip(part,rates)]
    options={}
    for name,rich in (("rates_only",False),("prior_statistics",True)):
        X=matrix(train,rich)
        estimators=[]
        for i in (2,3):
            y=[r[0][i] for r in train]
            if not any(y):return dict(status="insufficient_goal_variation",counts=counts)
            est=HistGradientBoostingRegressor(loss="poisson",max_iter=100,max_leaf_nodes=15,min_samples_leaf=100,l2_regularization=5,early_stopping=False,random_state=42)
            est.fit(X,y);estimators.append(est)
        def predict(part):
            xx=matrix(part,rich)
            return np.clip(np.column_stack([e.predict(xx) for e in estimators]),.15,4.)
        for blend in (False,True):
            def rates(part):
                p=predict(part)
                if blend:p=.5*p+.5*np.asarray([r[0][1]["opponent_blend"] for r in part])
                return scored(part,p)
            validation=rates(val)
            final=rates(test)
            label=name+("_blend" if blend else "")
            for rho in RHOS:
                key=f"{label}:rho={rho}"
                options[key]=(validation,final,rho)
    # Dependence correction and model are both chosen before viewing final metrics.
    selection={k:log_loss(v,rho) for k,(v,t,rho) in options.items()}
    chosen=min(selection,key=lambda k:(selection[k],k))
    baseline=min((k for k in selection if k.startswith("rates_only")),key=lambda k:(selection[k],k))
    enriched=min((k for k in selection if k.startswith("prior_statistics")),key=lambda k:(selection[k],k))
    final={k:score_metrics(options[k][1],options[k][2]) for k in dict.fromkeys((baseline,enriched,chosen))}
    final["legacy"]=score_metrics(scored(test,[r[0][1]["legacy"] for r in test]),0.)
    return dict(status="research_only",counts=counts,selected=chosen,baselineSelected=baseline,enrichedSelected=enriched,selectionLogLoss=selection,final=final)
