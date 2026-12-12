"""Research only: fit weights and rate scales on earlier validation dates."""
import math
import numpy as np
from scipy.special import gammaln, logsumexp

NAMES=("elo","xgboost","lightgbm")

def fit_candidate(history,future,keys,vector,factories,elo_rates):
    days=sorted({r["date"] for r in history})
    if len(days)<60:raise ValueError("insufficient dates")
    t1,t2=days[int(len(days)*.70)],days[int(len(days)*.85)]
    train=[r for r in history if r["date"]<t1]
    tune=[r for r in history if t1<=r["date"]<t2]
    test=[r for r in history if r["date"]>=t2]
    if min(len(train),len(tune),len(test))<100 or not future:raise ValueError("insufficient sample")
    def rates(groups):
        X=vector(train,keys)
        y=np.asarray([r["observedScore"] for r in train])
        out=[ [np.asarray([elo_rates(r,.5,True) for r in g],dtype=float)] for g in groups]
        for name in NAMES[1:]:
            fitted=[]
            for j in range(2):
                m=factories[name]()
                m.fit(X,y[:,j])
                fitted.append(m)
            for idx,g in enumerate(groups):
                out[idx].append(np.clip(np.column_stack([m.predict(vector(g,keys)) for m in fitted]),.15,4.))
        result=[np.clip(np.stack(v,axis=1),.01,10.) for v in out]
        if not all(np.isfinite(v).all() for v in result):raise ValueError("invalid rates")
        return result
    tune_r,test_r,future_r=rates([tune,test,future])
    def likelihood(r,y,scales):
        mu=r*np.asarray(scales)[None,None,:]
        return (y[:,None,:]*np.log(mu)-mu-gammaln(y[:,None,:]+1)).sum(axis=2)
    def loss(lp,w):
        w=np.asarray(w)
        keep=w>0
        return float(-logsumexp(lp[:,keep]+np.log(w[keep]),axis=1).mean())
    yt=np.asarray([r["observedScore"] for r in tune])
    yh=np.asarray([r["observedScore"] for r in test])
    weights=[(i/10,j/10,(10-i-j)/10) for i in range(11) for j in range(11-i)]
    best=None
    for sh in (.85,.925,1.,1.075,1.15):
        for sa in (.85,.925,1.,1.075,1.15):
            lp=likelihood(tune_r,yt,(sh,sa))
            for w in weights:
                value=loss(lp,w)
                if best is None or value<best[0]:best=(value,w,(sh,sa))
    tune_loss,w,scales=best
    held=likelihood(test_r,yh,scales)
    raw=likelihood(test_r,yh,(1.,1.))
    base={name:loss(raw,[int(i==j) for j in range(3)]) for i,name in enumerate(NAMES)}
    hybrid_loss=loss(held,w)
    audit=dict(status="historical_holdout_only",productionApproved=False,trainMatches=len(train),tuneMatches=len(tune),testMatches=len(test),tuneStart=t1,testStart=t2,weights=dict(zip(NAMES,w)),goalScales=list(scales),tuneLogLoss=tune_loss,testLogLoss=hybrid_loss,baselineTestLogLoss=base,beatsBestBaseline=hybrid_loss<min(base.values()),prospectiveValidated=False)
    # Report the holdout decision without selecting a new model on the test set.
    audit["reviewDecision"]="continue_shadow" if audit["beatsBestBaseline"] else "reject_promotion"
    audit["minimumProspectiveReview"]=100
    audit["calibrationScope"]="global_goal_rate_scaling"
    def pmf(l):
        p=[math.exp(-l)]
        for i in range(1,51):p.append(p[-1]*l/i)
        return np.asarray(p)
    forecasts={}
    for r,components in zip(future,future_r):
        mu=components*np.asarray(scales)
        grid=sum(weight*np.outer(pmf(h),pmf(a)) for weight,(h,a) in zip(w,mu))
        grid/=grid.sum()
        i,j=np.indices(grid.shape)
        markets={"over15":float(grid[i+j>=2].sum()),"over25":float(grid[i+j>=3].sum()),"btts":float(grid[(i>0)&(j>0)].sum())}
        result=[float(grid[i>j].sum()),float(grid[i==j].sum()),float(grid[i<j].sum())]
        ranks=sorted(np.ndindex(grid.shape),key=lambda ij:(-grid[ij],ij))[:3]
        forecasts[r["league"],r["home"],r["away"]]=dict(model="three_model_calibrated_mixture_v1",productionApproved=False,weights=dict(zip(NAMES,w)),goalScales=list(scales),componentRates=mu.tolist(),expectedGoals=(np.asarray(w)@mu).tolist(),markets=markets,result=result,topScores=[dict(score=list(ij),probability=float(grid[ij])) for ij in ranks],historicalHoldoutPassed=audit["beatsBestBaseline"])
    return forecasts,audit
