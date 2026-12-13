"""Research-only xG candidate; no raw provider data persisted."""
from collections import defaultdict
from datetime import date,timedelta
import math

def build_rows(history, targets, cutoff):
    from lightgbm_xg_ablation import prior_features
    from pitchapi_xg_reconcile import canonical
    train=[];future=[]
    for league, source in history.items():
        rows=[r for r in source if r[0]<cutoff]
        wanted={(canonical(league,h),canonical(league,a)):ident for code,h,a,ident in targets if code==league}
        synthetic=[(cutoff,None,h,a,0,0,None) for h,a in wanted if h and a and h!=a]
        features=prior_features(rows+synthetic)
        past=defaultdict(list); days=defaultdict(list)
        for r in rows+synthetic:days[r[0]].append(r)
        for day,batch in sorted(days.items()):
            for _,mid,h,a,hg,ag,xg in batch:
                f=dict(features[day.isoformat(),h,a])
                if any(f.get(k) is None for k in ("home_xg_10","away_xg_10","home_xga_10","away_xga_10")):continue
                if any(len(past[t])<5 or past[t][-1][0]<day-timedelta(days=45) for t in (h,a)):continue
                for side,t in (("home",h),("away",a)):
                    recent=past[t][-10:]
                    for j,label in ((1,"gf"),(2,"ga")):
                        f[side+"_"+label]=sum(v[j] for v in recent)/len(recent)
                # Challenger-only recent form, calculated strictly before the fixture day.
                for side,t in (("home",h),("away",a)):
                    recent=past[t][-10:]
                    weights=[math.exp(-math.log(2)*(day-v[0]).days/21) for v in recent]
                    for j,label in ((1,"gf"),(2,"ga"),(3,"xgf"),(4,"xga")):
                        pairs=[(w,v[j]) for w,v in zip(weights,recent) if v[j] is not None]
                        f["recent_"+side+"_"+label]=sum(w*x for w,x in pairs)/sum(w for w,x in pairs) if pairs else None
                    f["recent_"+side+"_rest"]=min(45,(day-recent[-1][0]).days)
                row=dict(date=day.isoformat(),league=league,features=f,observedScore=[hg,ag])
                if day==cutoff:future.append(dict(row,identity=wanted[h,a]))
                else:train.append(row)
            if day<cutoff:
                for _,mid,h,a,hg,ag,xg in batch:
                    past[h].append((day,hg,ag,xg[0] if xg is not None else None,xg[1] if xg is not None else None));past[a].append((day,ag,hg,xg[1] if xg is not None else None,xg[0] if xg is not None else None))
    return train,future

def fit_candidate(rows,future):
    import numpy as np
    from scipy.special import gammaln
    from scipy.optimize import minimize
    from lightgbm import LGBMRegressor
    days=sorted({r["date"] for r in rows})
    if len(days)<30 or not future:return {},{"status":"insufficient_data"}
    a,b=days[int(.70*len(days))],days[int(.85*len(days))]
    train=[r for r in rows if r["date"]<a]
    tune=[r for r in rows if a<=r["date"]<b]
    test=[r for r in rows if r["date"]>=b]
    audit=dict(trainMatches=len(train),calibrationMatches=len(tune),testMatches=len(test),testStart=b,productionApproved=False)
    if len(train)<200 or len(tune)<40 or len(test)<80:return {},dict(audit,status="insufficient_split")
    base=["home_gf","home_ga","away_gf","away_ga"]
    keys=sorted(k for k in train[0]["features"] if not k.startswith("recent_"))
    def vec(rs,cols):
        return np.array([[np.nan if r["features"].get(k) is None else r["features"][k] for k in cols] for r in rs],dtype=float)
    def losses(mu,y):return (mu-y*np.log(mu)+gammaln(y+1)).sum(axis=1)
    y=np.array([r["observedScore"] for r in train]);yt=np.array([r["observedScore"] for r in tune]);yv=np.array([r["observedScore"] for r in test])
    def fit(cols,local=False):
        models=[]
        for j in range(2):
            m=LGBMRegressor(objective="poisson",n_estimators=100,num_leaves=7,min_child_samples=40,learning_rate=.03,n_jobs=1,random_state=42,verbosity=-1)
            m.fit(vec(train,cols),y[:,j]);models.append(m)
        def predict(rs):return np.clip(np.column_stack([m.predict(vec(rs,cols)) for m in models]),.15,4)
        mu=predict(tune)
        opt=minimize(lambda s:float(losses(np.clip(mu*s,.15,4),yt).mean()),[1.,1.],bounds=[(.75,1.3)]*2,method="L-BFGS-B")
        if not opt.success or not np.all(np.isfinite(opt.x)):raise ValueError("calibration failed")
        global_scale=opt.x
        local_scales={}
        if local:
            # Shrink league corrections towards the global calibration.
            # Only calibration dates are used; untouched test is never fitted.
            for league in sorted({r.get("league","") for r in tune}):
                mask=np.array([r.get("league","")==league for r in tune])
                n=int(mask.sum())
                if n<15:continue
                mm=mu[mask];yy=yt[mask]
                def local_objective(s):
                    return float(losses(np.clip(mm*s,.15,4),yy).mean()+20/n*np.sum((s-global_scale)**2))
                candidate=minimize(local_objective,global_scale,bounds=[(.75,1.3)]*2,method="L-BFGS-B")
                if candidate.success and np.all(np.isfinite(candidate.x)):local_scales[league]=candidate.x
        def calibrated(rs):
            scales=np.array([local_scales.get(r.get("league",""),global_scale) for r in rs])
            return np.clip(predict(rs)*scales,.15,4)
        return losses(calibrated(test),yv),calibrated(future),global_scale
    old,_,_=fit(base);new,pred,scale=fit(keys)
    # Evaluate a separate league-calibrated challenger on the same holdout.
    # Do not replace the established shadow candidate based on this test.
    local_loss,_,_=fit(keys,local=True)
    audit["leagueCalibrationChallenger"]={"testMatches":len(test),"globalLogLoss":float(new.mean()),"leagueLogLoss":float(local_loss.mean()),"improvement":float((new-local_loss).mean()),"productionApproved":False,"researchOnly":True}

    recent_keys=sorted(train[0]["features"])
    recent_loss,_,_=fit(recent_keys)
    audit["recencyChallenger"]={"halfLifeDays":21,"testMatches":len(test),"baselineLogLoss":float(new.mean()),"recentLogLoss":float(recent_loss.mean()),"improvement":float((new-recent_loss).mean()),"productionApproved":False}
    groups=defaultdict(list)
    for r,d in zip(test,old-new):groups[r["date"]].append(float(d))
    daily=np.array([[sum(v),len(v)] for v in groups.values()])
    rng=np.random.default_rng(42)
    boot=daily[rng.integers(0,len(daily),(1000,len(daily)))].sum(axis=1)
    ci=np.quantile(boot[:,0]/boot[:,1],[.025,.975])
    approved=bool(ci[0]>0 and (old-new).mean()>.005)
    audit.update(status="evaluated",candidateApproved=approved,baseline="goals_only_lightgbm",baselineLoss=float(old.mean()),xgLoss=float(new.mean()),dateBootstrap95=ci.tolist(),scales=scale.tolist())
    # Keep unapproved forecasts available only for prospective shadow evaluation.
    audit["shadowOnly"]=not approved
    return {r["identity"]:v.tolist() for r,v in zip(future,pred)},audit
