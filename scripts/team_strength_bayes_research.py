"""Matched chronological research: recent form, Gamma-Poisson and opponent strength.
No production forecasts or archives are modified.
"""
import json, math
from collections import defaultdict
from itertools import groupby
from calibration_walkforward_v2 import load, predict, metrics, MARKETS

def posterior(games, prior, exposure=5.0):
    # Gamma prior on the scoring rate; posterior mean under Poisson likelihood.
    return (sum(games)+exposure*prior)/(len(games)+exposure)

def rates(history, team, venue, attack_prior, defence_prior):
    games=history.get(team,[])
    sample=[g for g in games if g[0]==venue][-10:]
    if len(sample)<10:sample=games[-10:]
    if len(sample)<10:return None
    weights=[1.0]*5+[2.0]*5
    total=sum(weights)
    recent=[sum(w*g[i] for w,g in zip(weights,sample))/total for i in (1,2)]
    bayes=[posterior([g[i] for g in sample],p) for i,p in ((1,attack_prior),(2,defence_prior))]
    return recent,bayes

def probabilities(h,a):
    s=h+a
    return (1-math.exp(-s)*(1+s),1-math.exp(-s)*(1+s+s*s/2),(1-math.exp(-h))*(1-math.exp(-a)))

def shadow_fixture(history, totals, home, away):
    """Research-only forecast from strictly pre-fixture history."""
    sh,sa,n=totals
    if n<30:return None
    mu_h,mu_a=max(.1,sh/n),max(.1,sa/n)
    base=predict(history,home,away)
    x=rates(history,home,"h",mu_h,mu_a)
    y=rates(history,away,"a",mu_a,mu_h)
    if base is None or x is None or y is None:return None
    bh,ba=x[1],y[1]
    return {"poisson":base,"gamma_poisson":probabilities((bh[0]+ba[1])/2,(ba[0]+bh[1])/2)}

def walk(rows):
    history=defaultdict(lambda:defaultdict(list))
    totals=defaultdict(lambda:[0,0,0])
    predictions=[]
    for day,batch in groupby(sorted(rows),key=lambda r:r[0]):
        batch=list(batch)
        for _,league,h,a,hg,ag in batch:
            hist=history[league]
            base=predict(hist,h,a)
            sh,sa,n=totals[league]
            if base is None or n<30:continue
            mu_h,mu_a=max(.1,sh/n),max(.1,sa/n)
            x=rates(hist,h,"h",mu_h,mu_a)
            y=rates(hist,a,"a",mu_a,mu_h)
            if x is None or y is None:continue
            rh,ra=x[0],y[0]
            bh,ba=x[1],y[1]
            forecasts={"poisson":base,
                "recent_5_10":probabilities((rh[0]+ra[1])/2,(ra[0]+rh[1])/2),
                "gamma_poisson":probabilities((bh[0]+ba[1])/2,(ba[0]+bh[1])/2),
                "relative_team_strength":probabilities(min(8,bh[0]*ba[1]/mu_h),min(8,ba[0]*bh[1]/mu_a))}
            predictions.append((day,league,forecasts,(int(hg+ag>=2),int(hg+ag>=3),int(hg>0 and ag>0))))
        for _,league,h,a,hg,ag in batch:
            history[league][h].append(("h",hg,ag))
            history[league][a].append(("a",ag,hg))
            t=totals[league];t[0]+=hg;t[1]+=ag;t[2]+=1
    return predictions

def evaluate(rows):
    pred=walk(rows)
    days=sorted({r[0] for r in pred})
    out={"mode":"research_only","productionApproved":False,"forecasts":len(pred)}
    if len(days)<10:return dict(out,status="insufficient_days")
    cut=days[int(len(days)*.8)]
    test=[r for r in pred if r[0]>=cut]
    if len(test)<100:return dict(out,status="insufficient_test",testN=len(test))
    names=tuple(test[0][2])
    result={}
    for i,m in enumerate(MARKETS):
        result[m]={name:metrics([(r[2][name][i],r[3][i]) for r in test]) for name in names}
    return dict(out,status="evaluated",testFrom=str(cut),testN=len(test),markets=result)

if __name__=="__main__":
    rows,sources=load()
    report=evaluate(rows)
    report["sources"]=sources
    report["sourceCoverageComplete"]=bool(sources) and all(s.get("rows",0)>0 for s in sources)
    print(json.dumps(report,ensure_ascii=False,indent=2))
    if report["status"]!="evaluated" or not report["sourceCoverageComplete"]:raise SystemExit(1)
