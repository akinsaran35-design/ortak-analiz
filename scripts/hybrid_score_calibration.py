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
    # Primary research candidate: LightGBM only, with shrinkage toward raw rates.
    # Choose calibration on tune dates, never on the holdout.
    from scipy.optimize import minimize
    def objective(log_scale):
        scale=np.exp(log_scale)
        return loss(likelihood(tune_r,yt,scale),(0,0,1))+.05*float(np.sum(log_scale**2))
    opt=minimize(objective,np.zeros(2),method="L-BFGS-B",bounds=[(math.log(.8),math.log(1.25))]*2)
    lg_scale=np.exp(opt.x) if opt.success and np.isfinite(opt.x).all() else np.ones(2)
    def market_metrics(mu,y):
        h,a=mu.T
        total=h+a
        probs=np.column_stack((1-np.exp(-total)*(1+total),1-np.exp(-total)*(1+total+total**2/2),-np.expm1(-h)*-np.expm1(-a)))
        actual=np.column_stack((y.sum(axis=1)>=2,y.sum(axis=1)>=3,(y[:,0]>0)&(y[:,1]>0)))
        return {name:dict(brier=float(np.mean((probs[:,i]-actual[:,i])**2)),accuracy=float(np.mean((probs[:,i]>=.5)==actual[:,i])),meanProbability=float(probs[:,i].mean()),observedRate=float(actual[:,i].mean())) for i,name in enumerate(("over15","over25","btts"))}
    lg_loss=loss(likelihood(test_r,yh,lg_scale),(0,0,1))
    audit["lightgbmPrimary"]=dict(model="lightgbm_rate_calibration_v1",productionApproved=False,scales=lg_scale.tolist(),optimizationSucceeded=bool(opt.success),testMatches=len(test),rawLogLoss=base["lightgbm"],calibratedLogLoss=lg_loss,rawMarkets=market_metrics(test_r[:,2,:],yh),calibratedMarkets=market_metrics(test_r[:,2,:]*lg_scale,yh),beatsRaw=lg_loss<base["lightgbm"],prospectiveValidated=False)
    # Compare all markets on the same untouched dates. No promotion on accuracy alone.
    lg_audit=audit["lightgbmPrimary"]
    lg_audit["marketReview"]={name:{"brierDelta":lg_audit["calibratedMarkets"][name]["brier"]-raw["brier"],"accuracyDelta":lg_audit["calibratedMarkets"][name]["accuracy"]-raw["accuracy"]} for name,raw in lg_audit["rawMarkets"].items()}
    lg_audit["reviewDecision"]="continue_shadow" if lg_audit["beatsRaw"] and all(v["brierDelta"]<=0 for v in lg_audit["marketReview"].values()) else "reject_promotion"
    lg_audit["referenceModel"]="uncalibrated_lightgbm"
    lg_audit["minimumProspectiveReview"]=100
    # Ablation: identical split, LightGBM parameters and labels, only new feature columns removed.
    original_keys=[k for k in keys if not (k.endswith("_trend") or "_conversion_" in k)]
    if original_keys and len(original_keys)<len(keys):
        X0=vector(train,original_keys)
        Y0=np.asarray([r["observedScore"] for r in train])
        T0=vector(test,original_keys)
        pred=[]
        for j in range(2):
            m=factories["lightgbm"]()
            m.fit(X0,Y0[:,j])
            pred.append(np.clip(m.predict(T0),.15,4.))
        old=np.column_stack(pred)
        new=test_r[:,2,:]
        def score_losses(mu):
            return -(yh*np.log(mu)-mu-gammaln(yh+1)).sum(axis=1)
        old_loss,new_loss=score_losses(old),score_losses(new)
        delta=old_loss-new_loss
        groups={}
        for r,v in zip(test,delta):
            groups.setdefault(r["date"],[]).append(float(v))
        daily=np.array([[sum(v),len(v)] for v in groups.values()])
        rng=np.random.default_rng(42)
        samples=daily[rng.integers(0,len(daily),size=(1000,len(daily)))].sum(axis=1)
        bootstrap=samples[:,0]/samples[:,1]
        ci80=np.quantile(bootstrap,[.10,.90]).tolist()
        ci90=np.quantile(bootstrap,[.05,.95]).tolist()
        ci=np.quantile(bootstrap,[.025,.975]).tolist()
        audit["lightgbmFeatureAblation"]=dict(testMatches=len(test),oldFeatureCount=len(original_keys),newFeatureCount=len(keys),oldLogLoss=float(old_loss.mean()),newLogLoss=float(new_loss.mean()),improvement=float(delta.mean()),dateBootstrap80=ci80,dateBootstrap90=ci90,dateBootstrap95=ci,exploratorySignal=bool(ci80[0]>0),candidateSignal=bool(ci90[0]>0),promotionEvidence=bool(ci[0]>0),oldMarkets=market_metrics(old,yh),newMarkets=market_metrics(new,yh),clearImprovement=bool(ci[0]>0),productionApproved=False)
    def pmf(l):
        p=[math.exp(-l)]
        for i in range(1,51):p.append(p[-1]*l/i)
        return np.asarray(p)
    # Compare exact-score confidence on identical untouched matches.
    def exact_score_metrics(rates, weights):
        hits=[]; confidence=[]; losses=[]; bins={}
        for components,y in zip(rates,yh):
            grid=sum(weight*np.outer(pmf(h),pmf(a)) for weight,(h,a) in zip(weights,components))
            grid/=grid.sum()
            ranks=sorted(np.ndindex(grid.shape),key=lambda ij:(-grid[ij],ij))[:3]
            actual=tuple(map(int,y))
            p=float(grid[ranks[0]])
            hit=int(actual==ranks[0])
            hits.append((hit,int(actual in ranks)))
            confidence.append(p)
            bucket=bins.setdefault(str(min(9,int(p*10))),[])
            bucket.append((p,hit))
        n=len(hits)
        return dict(matches=n,top1=sum(x[0] for x in hits)/n,top3=sum(x[1] for x in hits)/n,meanTop1Probability=sum(confidence)/n,ece=sum(abs(sum(p-y for p,y in b)) for b in bins.values())/n,bins={k:dict(matches=len(b),meanProbability=sum(p for p,y in b)/len(b),actualRate=sum(y for p,y in b)/len(b)) for k,b in bins.items()})
    audit["exactScoreCalibration"]={"productionApproved":False,"raw":{name:exact_score_metrics(test_r,[int(i==j) for j in range(3)]) for i,name in enumerate(NAMES)},"mixture":exact_score_metrics(test_r*np.asarray(scales),w),"lightgbmCalibrated":exact_score_metrics(test_r*lg_scale,(0,0,1))}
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
        # Keep this candidate separate from the mixture and the incumbent.
        h,a=components[2]*lg_scale
        lg=np.outer(pmf(h),pmf(a))
        lg/=lg.sum()
        ranks=sorted(np.ndindex(lg.shape),key=lambda ij:(-lg[ij],ij))[:3]
        forecasts[r["league"],r["home"],r["away"]]["lightgbmCalibrated"]=dict(model="lightgbm_rate_calibration_v1",productionApproved=False,expectedGoals=[float(h),float(a)],scales=lg_scale.tolist(),markets={"over15":float(lg[i+j>=2].sum()),"over25":float(lg[i+j>=3].sum()),"btts":float(lg[(i>0)&(j>0)].sum())},result=[float(lg[i>j].sum()),float(lg[i==j].sum()),float(lg[i<j].sum())],topScores=[dict(score=list(ij),probability=float(lg[ij])) for ij in ranks])
    return forecasts,audit
