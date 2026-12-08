"""Frozen Elo V2 prospective comparison, isolated from production."""
import json, math
from collections import defaultdict
from itertools import groupby
from datetime import datetime, timezone, timedelta
from pathlib import Path
from bayes_daily_shadow import generate
from bayes_shadow_archive import merge
from calibration_walkforward_v2 import load, strengths, MARKETS
from team_strength_bayes_research import probabilities

def state(rows,cutoff):
    history=defaultdict(lambda:defaultdict(list))
    ratings=defaultdict(lambda:1500.)
    totals=defaultdict(lambda:[0.,0,0,0])
    for day,batch in groupby(sorted(r for r in rows if r[0]<cutoff),key=lambda r:r[0]):
        batch=list(batch);changes=defaultdict(float)
        for _,l,h,a,hg,ag in batch:
            wins,n,_,_=totals[l]
            advantage=400*math.log10((wins+25)/(n-wins+25))
            expected=1/(1+10**(-(ratings[l,h]-ratings[l,a]+advantage)/400))
            actual=1. if hg>ag else .5 if hg==ag else 0.
            delta=20*(actual-expected)
            changes[l,h]+=delta;changes[l,a]-=delta
        for key,v in changes.items():ratings[key]+=v
        for _,l,h,a,hg,ag in batch:
            history[l][h].append(("h",hg,ag));history[l][a].append(("a",ag,hg))
            t=totals[l];t[0]+=1 if hg>ag else .5 if hg==ag else 0
            t[1]+=1;t[2]+=hg;t[3]+=ag
    return history,ratings,totals

def capture(daily,rows,now,clock):
    from bayes_daily_shadow import team_key
    base=generate(daily,rows,now,clock)
    history,ratings,totals=state(rows,now.date())
    result=[]
    for r in base["forecasts"]:
        l=r["league"];h,a=r["match"].split(" – ")
        hs=[t for t in history[l] if team_key(l,t)==team_key(l,h)]
        aws=[t for t in history[l] if team_key(l,t)==team_key(l,a)]
        if len(hs)!=1 or len(aws)!=1:continue
        h,a=hs[0],aws[0]
        _,n,gh,ga=totals[l]
        if n<100:continue
        x,y=strengths(history[l],h,"h"),strengths(history[l],a,"a")
        if x is None or y is None:continue
        lh,la=(x[0]+y[1])/2,(y[0]+x[1])/2
        bh=(10/15)*lh+(1-10/15)*(gh+30*1.5)/(n+30)
        ba=(10/15)*la+(1-10/15)*(ga+30*1.2)/(n+30)
        factor=math.exp(max(-.5,min(.5,(ratings[l,h]-ratings[l,a])/800)))
        stamp=clock()
        if stamp+timedelta(minutes=5)>=datetime.fromisoformat(r["kickoff"]):continue
        r=dict(r,generatedAt=stamp.isoformat(),modelVersion="elo-v2-frozen-2026-12-08",
               models={"poisson":r["models"]["poisson"],"venue_prior_elo":dict(zip(MARKETS,probabilities(bh*factor,ba/factor)))})
        result.append(r)
    return dict(mode="research_only",productionApproved=False,forecasts=result)

if __name__=="__main__":
    rows,sources=load()
    if len(sources)!=18 or not all(s.get("rows",0)>0 for s in sources):raise SystemExit("Incomplete history")
    clock=lambda:datetime.now(timezone.utc)
    report=capture(json.loads(Path("daily.json").read_text()),rows,clock(),clock)
    p=Path("elo_shadow_archive.json")
    old=json.loads(p.read_text()) if p.exists() else {"mode":"research_only","productionApproved":False,"records":{}}
    stamp=clock()
    report["forecasts"]=[r for r in report["forecasts"] if datetime.fromisoformat(r["kickoff"])>stamp+timedelta(minutes=5)]
    new=merge(old,report)
    p.write_text(json.dumps(new,ensure_ascii=False,indent=2)+"\n")
    print(json.dumps({"archived":len(new["records"]),"added":len(new["records"])-len(old["records"]),"productionApproved":False}))
