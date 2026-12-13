"""Fixed, chronological ML comparison. Research only; no production writes."""
import json, math
from datetime import timedelta
from collections import defaultdict
from itertools import groupby
from calibration_walkforward_v2 import load, strengths, predict, metrics, MARKETS, LEAGUES

def features(rows, opponent_adjusted=False):
    hist=defaultdict(lambda:defaultdict(list))
    dates={}
    adjusted=defaultdict(lambda:defaultdict(list))
    totals=defaultdict(lambda:[0,0,0])
    result=[]
    for day,batch in groupby(sorted(rows),key=lambda r:r[0]):
        batch=list(batch)
        for _,l,h,a,hg,ag in batch:
            x,y=strengths(hist[l],h,"h"),strengths(hist[l],a,"a")
            gh,ga,n=totals[l]
            if x is None or y is None or n<100:continue
            p=predict(hist[l],h,a)
            vector=[*x,*y,*p,gh/n,ga/n]
            for t in (h,a):
                sample=hist[l][t][-5:]
                vector.extend(sum(g[i] for g in sample)/len(sample) for i in (1,2))
                vector.append(sum(g[1]>g[2] for g in sample)/len(sample))
                vector.append(min(45,(day-dates[l,t]).days))
            vector.extend(int(l==code) for code in LEAGUES)
            if opponent_adjusted:
                for team in (h,a):
                    recent=adjusted[l][team]
                    for window in (5,10):
                        sample=recent[-window:]
                        for j in (0,1):
                            vector.append((sum(v[j] for v in sample)+3)/(len(sample)+3))
                        vector.append(len(sample)/window)
            result.append((day,l,vector,p,(int(hg+ag>=2),int(hg+ag>=3),int(hg>0 and ag>0))))
        # Compute opponent-adjusted observations using only earlier match dates.
        # Do not update histories until every match on this date has been processed.
        for _,l,h,a,hg,ag in batch:
            gh,ga,n=totals[l]
            mu=(gh+ga+30*2.7)/(2*n+60)
            for team,opp,venue,gf,gc in ((h,a,"a",hg,ag),(a,h,"h",ag,hg)):
                strength=strengths(hist[l],opp,venue)
                if strength is not None:
                    attack,defence=strength
                    # Shrink opponent rates to league mean; clamp ratios against outliers.
                    attack=(10*attack+5*mu)/15
                    defence=(10*defence+5*mu)/15
                    adjusted[l][team].append((min(5.,gf/max(.35,defence)),min(5.,gc/max(.35,attack))))
        for _,l,h,a,hg,ag in batch:
            hist[l][h].append(("h",hg,ag));hist[l][a].append(("a",ag,hg))
            dates[l,h]=dates[l,a]=day
            t=totals[l];t[0]+=hg;t[1]+=ag;t[2]+=1
    return result

def decay_goal_forecasts(rows):
    """Fixed recency-weighted attack/defence Poisson, with venue shrinkage."""
    from team_strength_bayes_research import probabilities
    history=defaultdict(lambda:defaultdict(list))
    totals=defaultdict(lambda:[0,0,0])
    output=[]
    for day,batch in groupby(sorted(rows),key=lambda r:r[0]):
        batch=list(batch)
        for _,l,h,a,hg,ag in batch:
            gh,ga,n=totals[l]
            if n<100 or min(len(history[l][h]),len(history[l][a]))<10:continue
            mh=(gh+30*1.5)/(n+30)
            ma=(ga+30*1.2)/(n+30)
            def strength(team,venue):
                sa=sd=0.;mass=4.
                sa=sd=4.
                for d,v,gf,gc in history[l][team][-30:]:
                    w=math.exp(-math.log(2)*(day-d).days/90)*(1. if v==venue else .5)
                    sa+=w*gf/(mh if v=="h" else ma)
                    sd+=w*gc/(ma if v=="h" else mh)
                    mass+=w
                return sa/mass,sd/mass
            ha,hd=strength(h,"h")
            aa,ad=strength(a,"a")
            lh=max(.15,min(5.,mh*ha*ad))
            la=max(.15,min(5.,ma*aa*hd))
            output.append((day,l,probabilities(lh,la),(int(hg+ag>=2),int(hg+ag>=3),int(hg>0 and ag>0))))
        for _,l,h,a,hg,ag in batch:
            history[l][h].append((day,"h",hg,ag))
            history[l][a].append((day,"a",ag,hg))
            t=totals[l];t[0]+=hg;t[1]+=ag;t[2]+=1
    return output

def paired_brier_interval(sample, candidate, reference, market_index, repeats=1000):
    """Exploratory paired date-block bootstrap; negative delta favors candidate."""
    import random
    from collections import defaultdict
    if not (len(sample)==len(candidate)==len(reference)) or not sample:
        raise ValueError("unmatched comparison")
    blocks=defaultdict(list)
    for r,p,q in zip(sample,candidate,reference):
        y=r[4][market_index]
        blocks[r[0]].append((float(p)-y)**2-(float(q)-y)**2)
    days=sorted(blocks)
    values=[(sum(blocks[d]),len(blocks[d])) for d in days]
    rng=random.Random(42)
    estimates=[]
    for _ in range(repeats):
        chosen=[rng.choice(values) for _ in values]
        estimates.append(sum(v for v,n in chosen)/sum(n for v,n in chosen))
    estimates.sort()
    return {"delta":sum(v for v,n in values)/sum(n for v,n in values),
            "lower95":estimates[int(.025*(repeats-1))],
            "upper95":estimates[int(.975*(repeats-1))],
            "dateBlocks":len(days),"resamples":repeats,
            "interpretation":"exploratory_not_independent_confirmation"}

def evaluate(rows):
    import numpy as np
    from lightgbm import LGBMClassifier
    from xgboost import XGBClassifier
    f=features(rows)
    adjusted=features(rows,opponent_adjusted=True)
    if len(f)!=len(adjusted) or any(a[:2]!=b[:2] or a[3:]!=b[3:] or a[2]!=b[2][:26] for a,b in zip(f,adjusted)):
        raise ValueError('Opponent feature cohort mismatch')
    adjusted_vectors=[b[2] for b in adjusted]
    from elo_research import walk as elo_walk
    elo=elo_walk(rows)
    # Both feature pipelines must have exactly the same chronological cohort.
    if len(f)!=len(elo) or any((a[0],a[1],a[3],a[4])!=(b[0],b[1],b[2],b[4]) for a,b in zip(f,elo)):
        raise ValueError("Elo/ML cohort mismatch")
    f=[(*a,b[6],v) for a,b,v in zip(f,elo,adjusted_vectors)]
    decay=decay_goal_forecasts(rows)
    if len(decay)!=len(f) or any((a[0],a[1],a[4])!=(b[0],b[1],b[3]) for a,b in zip(f,decay)):
        raise ValueError('Recency goal cohort mismatch')
    f=[(*a,b[2]) for a,b in zip(f,decay)]
    days=sorted({r[0] for r in f})
    report=dict(mode="historical_research_only",productionApproved=False,period="exploratory_previously_reviewed_period",forecasts=len(f))
    if len(days)<20:return dict(report,status="insufficient_days")
    cut1,cut2=[days[int(len(days)*q)] for q in (.65,.8)]
    train=[r for r in f if r[0]<cut1]
    val=[r for r in f if cut1<=r[0]<cut2]
    test=[r for r in f if r[0]>=cut2]
    report.update(trainN=len(train),validationN=len(val),testN=len(test),validationFrom=str(cut1),testFrom=str(cut2))
    if len(train)<500 or min(len(val),len(test))<100:return dict(report,status="insufficient_samples")
    X=lambda sample:np.asarray([r[2] for r in sample],dtype=float)
    xt,xv,xs=map(X,(train,val,test))
    xa=lambda sample:np.asarray([r[6] for r in sample],dtype=float)
    at,av,az=map(xa,(train,val,test))
    markets={}
    for i,m in enumerate(MARKETS):
        yt=[r[4][i] for r in train]
        if len(set(yt))<2:return dict(report,status="insufficient_classes")
        models={"lightgbm":LGBMClassifier(n_estimators=100,learning_rate=.03,num_leaves=7,max_depth=3,min_child_samples=40,reg_lambda=5,verbosity=-1,n_jobs=1,random_state=42),
                "xgboost":XGBClassifier(n_estimators=100,learning_rate=.03,max_depth=3,min_child_weight=10,reg_lambda=5,n_jobs=1,random_state=42,eval_metric="logloss")}
        predictions={}
        for name,model in models.items():
            model.fit(xt,yt)
            predictions[name]=(model.predict_proba(xv)[:,1],model.predict_proba(xs)[:,1])
        from sklearn.base import clone
        for name,model in models.items():
            candidate=clone(model)
            candidate.fit(at,yt)
            predictions[name+"_opponent"]=(candidate.predict_proba(av)[:,1],candidate.predict_proba(az)[:,1])
        predictions["poisson"]=([r[3][i] for r in val],[r[3][i] for r in test])
        predictions["elo_v2"]=([r[5][i] for r in val],[r[5][i] for r in test])
        predictions["decay_goals"]=([r[7][i] for r in val],[r[7][i] for r in test])
        # Choose convex ensemble weights exclusively on validation dates.
        # Fixed grid and regularization favor equal weights unless evidence supports a change.
        names=("poisson","elo_v2","lightgbm","xgboost")
        from itertools import product
        grid=[w for w in product(range(5),repeat=4) if sum(w)==4]
        vy=np.asarray([r[4][i] for r in val],dtype=float)
        vm=np.asarray([predictions[k][0] for k in names],dtype=float)
        tm=np.asarray([predictions[k][1] for k in names],dtype=float)
        def objective(w):
            a=np.asarray(w,dtype=float)/4
            return float(np.mean((a@vm-vy)**2)+.002*np.sum((a-.25)**2))
        weights=np.asarray(min(grid,key=objective),dtype=float)/4
        predictions["equal_ensemble"]=(vm.mean(axis=0),tm.mean(axis=0))
        predictions["weighted_ensemble"]=(weights@vm,weights@tm)
        # Fixed unconditional reference from training data only.
        prevalence=sum(yt)/len(yt)
        naive_val=[prevalence]*len(val)
        naive_test=[prevalence]*len(test)
        def score(sample,probs):
            if len(sample)!=len(probs) or not all(np.isfinite(p) and 0<=p<=1 for p in probs):raise ValueError("invalid probability")
            return metrics([(float(p),r[4][i]) for r,p in zip(sample,probs)])
        vs={name:score(val,p[0]) for name,p in predictions.items()}
        ts={name:score(test,p[1]) for name,p in predictions.items()}
        selected=min(vs,key=lambda n:vs[n]["brier"])
        uncertainty={name:paired_brier_interval(test,p[1],predictions["poisson"][1],i)
                     for name,p in predictions.items() if name!="poisson"}
        naive={"trainingPrevalence":prevalence,"validation":score(val,naive_val),"test":score(test,naive_test)}
        markets[m]=dict(opponentFeatureCount=at.shape[1]-xt.shape[1],pairedOpponentVsOriginal={name:paired_brier_interval(test,predictions[name+"_opponent"][1],predictions[name][1],i) for name in models},ensembleWeights=dict(zip(names,map(float,weights))),selectedOnValidation=selected,validation=vs,test=ts,naiveBenchmark=naive,pairedBrierVsPoisson=uncertainty,pairedBrierVsElo={name:paired_brier_interval(test,p[1],predictions["elo_v2"][1],i) for name,p in predictions.items() if name in models or name=="decay_goals" or name.endswith(("_ensemble","_opponent"))},pairedBrierVsNaive={name:paired_brier_interval(test,p[1],naive_test,i) for name,p in predictions.items()},leagues={l:{name:score([r for r in test if r[1]==l],[p for r,p in zip(test,values[1]) if r[1]==l]) for name,values in predictions.items()} for l in sorted({r[1] for r in test})})
    return dict(report,status="evaluated",markets=markets)

if __name__=="__main__":
    rows,sources=load()
    if len(sources)!=18 or not all(s.get("rows",0)>0 for s in sources):raise SystemExit("Incomplete source coverage")
    report=evaluate(rows)
    report["sources"]=sources
    print(json.dumps(report,ensure_ascii=False,indent=2))
    if report["status"]!="evaluated":raise SystemExit(1)
