"""Matched league-specific versus pooled calibration; research only."""
from team_strength_research import probability,event,MODELS,MARKETS
from collections import defaultdict

def fit(rows,model,i,prior=None,strength=20):
    if not rows:raise ValueError("empty training")
    base=sum(event(r,i) for r in rows)/len(rows)
    totals=[0]*10; hits=[0]*10
    for r in rows:
        k=min(9,int(probability(r[1][model],i)*10))
        totals[k]+=1;hits[k]+=event(r,i)
    parent=prior if prior is not None else [base]*10
    return [(hits[k]+strength*parent[k])/(totals[k]+strength) for k in range(10)]

def pairs(rows,model,i,bins=None,constant=None):
    out=[]
    for r in rows:
        p=probability(r[1][model],i)
        if bins is not None:p=bins[min(9,int(p*10))]
        if constant is not None:p=constant
        out.append((p,event(r,i)))
    return out

def summarize(ps):
    n=len(ps)
    if not n:return dict(tested=0,brier=None,accuracy=None)
    return dict(tested=n,brier=sum((p-y)**2 for p,y in ps)/n,
        accuracy=sum((p>=.5)==bool(y) for p,y in ps)/n,
        eventRate=sum(y for p,y in ps)/n,averageProbability=sum(p for p,y in ps)/n)

def compare(by_league,selection_start,test_start):
    if selection_start>=test_start:raise ValueError("invalid chronological split")
    split={k:([r for r in v if r[0]<selection_start],[r for r in v if selection_start<=r[0]<test_start],[r for r in v if r[0]>=test_start]) for k,v in by_league.items()}
    eligible={k:v for k,v in split.items() if len(v[0])>=200 and len(v[1])>=100 and len(v[2])>=100}
    if not eligible:return dict(status="insufficient_data",leagues={k:dict(counts=list(map(len,v))) for k,v in split.items()})
    pooled_train=[r for tr,va,te in eligible.values() for r in tr]
    pooled_selection=[r for tr,va,te in eligible.values() for r in va]
    result={}
    for i,m in enumerate(MARKETS):
        global_bins={model:fit(pooled_train,model,i) for model in MODELS}
        global_choice=min(MODELS,key=lambda model:(summarize(pairs(pooled_selection,model,i,global_bins[model]))["brier"],model))
        accum=defaultdict(list); leagues={}
        for code,(train,val,test) in eligible.items():
            prior=sum(event(r,i) for r in train)/len(train)
            options={"league_constant":("legacy",None,prior),
                     "pooled_calibrated":(global_choice,global_bins[global_choice],None)}
            for model in MODELS:
                options[model+"_local"]=(model,fit(train,model,i,global_bins[model],80),None)
            def run(rows,spec):return pairs(rows,spec[0],i,spec[1],spec[2])
            scores={k:summarize(run(val,v)) for k,v in options.items()}
            chosen=min(scores,key=lambda k:(scores[k]["brier"],k))
            # Freeze league decisions before touching final-season results.
            final={}
            for label,spec in {"legacy":("legacy",None,None),"league_constant":options["league_constant"],"pooled_calibrated":options["pooled_calibrated"],"league_selected":options[chosen]}.items():
                ps=run(test,spec);accum[label].extend(ps);final[label]=summarize(ps)
            leagues[code]=dict(selected=chosen,selection=scores,final=final)
        result[m]=dict(globalModel=global_choice,overall={k:summarize(v) for k,v in accum.items()},leagues=leagues)
    return dict(status="research_only",eligibleLeagues=len(eligible),excludedLeagues={k:list(map(len,v)) for k,v in split.items() if k not in eligible},
        counts=dict(training=sum(len(v[0]) for v in eligible.values()),selection=sum(len(v[1]) for v in eligible.values()),test=sum(len(v[2]) for v in eligible.values())),markets=result)
