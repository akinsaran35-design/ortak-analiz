"""Research only. Same provider, exact score agreement, no production exports."""
import json, math
from collections import defaultdict
from datetime import datetime,date
from pathlib import Path
import numpy as np
from scipy.special import gammaln
from lightgbm import LGBMRegressor
from current_season_xg_preflight import CURRENT_EXPORT_BASE,LEAGUES,SOURCES,parse_sportmonks,reconcile,canonical,fetch_season,TR,read,MIN_AGREEMENT
from recent_two_season_xg import BASE as HISTORICAL_BASE, parse as parse_historical
from current_season_xg_preflight import parse_alternate, ALTERNATE_URL
from xgmind_source_audit import audit as audit_alternate
from exact_score_distribution_research import prepare
from exact_score_ml_research import enrich_history
from extra_league_retraining import vector

def prior_features(matched):
    from recent_xg_strength import strength_rows
    strength=strength_rows(matched)
    history=defaultdict(list)
    venue=defaultdict(list)
    out={}
    days=defaultdict(list)
    for row in matched:days[row[0]].append(row)
    for day,rows in sorted(days.items()):
        for d,mid,h,a,hg,ag,xg in rows:
            f={}
            for side,team in (("home",h),("away",a)):
                for window in (5,10):
                    recent=history[team][-window:]
                    pairs=[v for v in recent if v is not None]
                    for j,label in enumerate(("xg","xga")):
                        f[f"{side}_{label}_{window}"]=sum(v[j] for v in pairs)/len(pairs) if len(pairs)>=5 else None
                    f[f"{side}_xg_sample_{window}"]=len(pairs)
            for side,team,location in (("home",h,"home"),("away",a,"away")):
                for window in (5,10):
                    past=venue[team,location][-window:]
                    pairs=[v for v in past if v is not None]
                    f[f"{side}_venue_xg_sample_{window}"]=len(pairs)
                    for j,label in enumerate(("xg","xga")):
                        f[f"{side}_venue_{label}_{window}"]=sum(v[j] for v in pairs)/len(pairs) if len(pairs)>=3 else None
                    for label in ("xgf","xga"):
                        sf=strength[d,h,a]
                        count=sf[f"{side}_strength{window}_xg_matches"]
                        f[f"{side}_adjusted_{'xg' if label=='xgf' else 'xga'}_{window}"]=sf[f"{side}_strength{window}_adjusted_{label}"] if count>=5 else None
            out[d.isoformat(),h,a]=f
        for d,mid,h,a,hg,ag,xg in rows:
            history[h].append(xg)
            history[a].append(None if xg is None else xg[::-1])
            venue[h,"home"].append(xg)
            venue[a,"away"].append(None if xg is None else xg[::-1])
    return out

def evaluate(rows):
    days=sorted({r["date"] for r in rows})
    if len(days)<30:return {"status":"insufficient_dates"}
    boundary=days[int(len(days)*.75)]
    train=[r for r in rows if r["date"]<boundary]
    test=[r for r in rows if r["date"]>=boundary]
    if len(train)<250 or len(test)<100:return dict(status="insufficient_matches",trainMatches=len(train),testMatches=len(test))
    keys=sorted(train[0]["features"])
    base=[k for k in keys if "_xg_" not in k and "_xga_" not in k]
    y=np.array([r["observedScore"] for r in train])
    actual=np.array([r["observedScore"] for r in test])
    def fit(cols):
        x,z=vector(train,cols),vector(test,cols)
        p=[]
        for j in range(2):
            m=LGBMRegressor(objective="poisson",n_estimators=100,num_leaves=7,min_child_samples=40,learning_rate=.03,n_jobs=1,random_state=42,verbosity=-1)
            m.fit(x,y[:,j]);p.append(np.clip(m.predict(z),.15,4))
        return np.column_stack(p)
    def metrics(mu):
        h,a=mu.T;l=h+a
        loss=(mu-actual*np.log(mu)+gammaln(actual+1)).sum(axis=1)
        probs=np.column_stack((1-np.exp(-l)*(1+l),1-np.exp(-l)*(1+l+l*l/2),-np.expm1(-h)*-np.expm1(-a)))
        labels=np.column_stack((actual.sum(axis=1)>=2,actual.sum(axis=1)>=3,(actual[:,0]>0)&(actual[:,1]>0)))
        return dict(logLoss=float(loss.mean()),markets={k:dict(brier=float(np.mean((probs[:,i]-labels[:,i])**2)),accuracy=float(np.mean((probs[:,i]>=.5)==labels[:,i]))) for i,k in enumerate(("over15","over25","btts"))}),loss
    basic=[k for k in keys if "_venue_" not in k and "_adjusted_" not in k]
    old,l0=metrics(fit(base));simple,ls=metrics(fit(basic));new,l1=metrics(fit(keys))
    # Fit calibration only on dates strictly before the untouched test boundary.
    train_days=sorted({r["date"] for r in train})
    calibration=None
    if len(train_days)>=20:
        tune_start=train_days[int(.8*len(train_days))]
        core=[r for r in train if r["date"]<tune_start]
        tune=[r for r in train if r["date"]>=tune_start]
        if len(core)>=150 and len(tune)>=40:
            from scipy.optimize import minimize
            y_core=np.array([r["observedScore"] for r in core])
            y_tune=np.array([r["observedScore"] for r in tune])
            variants={}
            for name,cols in (("baseline",base),("basicXg",basic),("advancedXg",keys)):
                x=vector(core,cols);z=vector(tune,cols);f=vector(test,cols)
                tpred=[];fpred=[]
                for j in range(2):
                    model=LGBMRegressor(objective="poisson",n_estimators=100,num_leaves=7,min_child_samples=40,learning_rate=.03,n_jobs=1,random_state=42,verbosity=-1)
                    model.fit(x,y_core[:,j])
                    tpred.append(np.clip(model.predict(z),.15,4))
                    fpred.append(np.clip(model.predict(f),.15,4))
                tm=np.column_stack(tpred);fm=np.column_stack(fpred)
                def objective(s):
                    mu=np.clip(tm*np.asarray(s),.15,4)
                    return float((mu-y_tune*np.log(mu)).sum(axis=1).mean())
                opt=minimize(objective,[1.,1.],bounds=[(.7,1.3),(.7,1.3)],method="L-BFGS-B")
                scale=opt.x if opt.success and np.all(np.isfinite(opt.x)) else np.ones(2)
                raw,_=metrics(fm);cal,_=metrics(np.clip(fm*scale,.15,4))
                variants[name]=dict(scales=scale.tolist(),raw=raw,calibrated=cal,optimizationSucceeded=bool(opt.success))
            calibration=dict(trainMatches=len(core),tuneMatches=len(tune),testMatches=len(test),tuneStart=tune_start,testStart=boundary,variants=variants,productionApproved=False)
    groups=defaultdict(list)
    for r,v in zip(test,l0-l1):groups[r["date"]].append(float(v))
    daily=np.array([[sum(v),len(v)] for v in groups.values()])
    rng=np.random.default_rng(42)
    sample=daily[rng.integers(0,len(daily),(1000,len(daily)))].sum(axis=1)
    ci=np.quantile(sample[:,0]/sample[:,1],[.025,.975]).tolist()
    return dict(status="evaluated",trainMatches=len(train),testMatches=len(test),testStart=boundary,baseFeatures=len(base),xgFeatures=len(keys)-len(base),baseline=old,basicXg=simple,withXg=new,chronologicalCalibration=calibration,incrementalFeatures=len(keys)-len(basic),incrementalLogLossImprovement=float((ls-l1).mean()),dateBootstrap95=ci,clearImprovement=ci[0]>0)

def build(now,reader=read,historical=False,alternate=False):
    if historical and alternate:raise ValueError("provider mixing")
    # xGTables explicitly discontinued current-season CSV distribution.
    # Do not retry the withdrawn export or scrape its match pages.
    if not historical and not alternate:
        return dict(mode="research_only",productionApproved=False,upstreamRightsVerified=False,
                    xgIndependentlyVerified=False,provider="Sportmonks via xGTables",
                    updatedAt=now.isoformat(),coverage=[],
                    comparison=dict(status="source_distribution_withdrawn"),
                    sourceNotice="https://www.xgtables.io/data/")
    year=now.year-(now.month<7);cutoff=now.date()
    rows=[];coverage=[]
    alt_raw=None
    alt_error=None
    alt_meta=None
    if alternate:
        try:
            alt_raw=reader(ALTERNATE_URL)
            alt_meta=audit_alternate(alt_raw,cutoff)
        except (OSError,ValueError,TypeError,KeyError,AttributeError) as e:alt_error=str(e)[:160]
    for code,(slug,_) in LEAGUES.items():
        item=dict(league=code)
        try:
            season=year-1 if historical else year
            root=HISTORICAL_BASE if historical else CURRENT_EXPORT_BASE
            if alternate:
                if alt_error:raise ValueError(alt_error)
                raw=alt_raw
                source,_=parse_alternate(raw,code,season)
            else:
                raw=reader(f"{root}/{slug}/{season}/fixtures.csv")
                source,_=(parse_historical if historical else parse_sportmonks)(raw,code,season)
            ref,status=fetch_season((code,SOURCES[code][0],season),reader,end=cutoff)
            if status["error"]:raise ValueError("reference unavailable")
            matched,agreement,_=reconcile({k:v for k,v in source.items() if k[0]<cutoff},ref,code)
            item.update(reference=len(ref),matched=len(matched),xgPairs=agreement.get("reportedXgPairs",0))
            if not ref or min(item["matched"],item["xgPairs"])/len(ref)<MIN_AGREEMENT or agreement.get("scoreConflict",0):raise ValueError("coverage gate")
            table=prior_features(matched)
            index={(r["date"],canonical(code,r["home"]),canonical(code,r["away"])):r for r in ref}
            clean=[dict(index[d.isoformat(),h,a],league=code,home=h,away=a,verification="single_source_only") for d,mid,h,a,hg,ag,xg in matched]
            prepared=enrich_history(clean,prepare(clean))
            for r in prepared:
                x=table[r["date"],r["home"],r["away"]]
                if any(x[k] is None for k in ("home_xg_10","away_xg_10","home_xga_10","away_xga_10")):continue
                r["features"]={k:v for k,v in r["features"].items() if not(k.endswith("_trend") or "_conversion_" in k)}
                r["features"].update(x);rows.append(r)
            item["status"]="coverage_passed"
        except (OSError,ValueError,KeyError,TypeError,AttributeError) as e:item.update(status="unavailable",reason=str(e)[:120])
        coverage.append(item)
    return dict(mode="research_only",productionApproved=False,upstreamRightsVerified=False,xgIndependentlyVerified=False,provider="XG Mind (provider claims unverified)" if alternate else "Understat via xGTables historical archive" if historical else "Sportmonks via xGTables",scoreReference="Football-Data",updatedAt=now.isoformat(),coverage=coverage,sourceMetadata=({k:alt_meta[k] for k in ("firstDate","lastDate","providerLabels","publishedLicenseClaim")} if alt_meta else None),comparison=evaluate(rows))
if __name__=="__main__":
    now=datetime.now(TR)
    report=build(now)
    if report["comparison"]["status"]!="evaluated":
        report["currentAlternative"]=build(now,alternate=True)
        report["historicalFallback"]=build(now,historical=True)
    report["currentSeasonAvailable"]=any(r.get("comparison",{}).get("status")=="evaluated" for r in (report,report.get("currentAlternative",{})))
    Path("lightgbm_xg_ablation.json").write_text(json.dumps(report,indent=2,allow_nan=False)+"\n")
    print(json.dumps(report,allow_nan=False))
