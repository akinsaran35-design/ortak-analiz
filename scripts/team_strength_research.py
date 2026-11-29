"""Retrospective, matched chronological model comparison; not a production predictor."""
import math
from collections import defaultdict
from datetime import date
from score_backtest import score_metrics
from opponent_ratings import OpponentRatings

MODELS=("legacy","league_prior","team_strength","weighted_strength","opponent_adjusted","opponent_blend")
MARKETS=("over15","over25","btts")
def cap(x):return max(.15,min(4.,x))
def replay(rows,first_test_date,include_identity=False,targets=()):
    dates=defaultdict(list)
    for (d,h,a),(hg,ag) in rows.items():dates[d].append((h,a,hg,ag))
    for d,h,a in targets:
        if (d,h,a) in rows:raise ValueError("target already completed")
        dates[d].append((h,a,None,None))
    general=defaultdict(list);venue=defaultdict(list);league=[];out=[]
    ratings=OpponentRatings()
    def mean(seq):
        return tuple(sum(r[i] for r in seq)/len(seq) for i in (0,1))
    def legacy(team,home):
        seq=venue[(team,home)]
        if len(seq)<5:seq=general[team]
        return mean(seq[-10:]) if len(seq)>=5 else None
    def shrink(team,home,prior,weighted):
        seq=venue[(team,home)][-20:]
        weights=[.94**(len(seq)-1-i) if weighted else 1. for i in range(len(seq))]
        n=sum(weights)
        return tuple((sum(w*r[i] for w,r in zip(weights,seq))+8*prior[i])/(n+8) for i in (0,1))
    for d,batch in sorted(dates.items()):
        batch=sorted(batch)
        lh,la=tuple(map(lambda v:max(.15,v),mean(league[-300:]))) if league else (1.4,1.1)
        if d>=first_test_date and len(league)>=50:
            for h,a,hg,ag in batch:
                hs,aws=legacy(h,True),legacy(a,False)
                if hs is None or aws is None:continue
                predictions={"legacy":(cap((hs[0]+aws[1])/2),cap((aws[0]+hs[1])/2)),
                             "league_prior":(cap(lh),cap(la))}
                for name,weighted in (("team_strength",False),("weighted_strength",True)):
                    hf,ha=shrink(h,True,(lh,la),weighted)
                    af,aa=shrink(a,False,(la,lh),weighted)
                    predictions[name]=(cap(hf*aa/lh),cap(af*ha/la))
                adjusted=ratings.predict(h,a,lh,la)
                predictions["opponent_adjusted"]=adjusted
                predictions["opponent_blend"]=tuple(cap((u+v)/2) for u,v in zip(adjusted,predictions["weighted_strength"]))
                out.append((d,predictions,hg,ag,h,a) if include_identity else (d,predictions,hg,ag))
        # Batch update ensures no same-day score leakage.
        completed=[r for r in batch if r[2] is not None]
        if completed:ratings.update_day(completed,lh,la)
        for h,a,hg,ag in completed:
            general[h].append((hg,ag));general[a].append((ag,hg))
            venue[(h,True)].append((hg,ag));venue[(a,False)].append((ag,hg))
            league.append((hg,ag))
    return out

def probability(rates,i):
    x,y=rates;z=x+y;e=math.exp(-z)
    return (1-e*(1+z),1-e*(1+z+z*z/2),(1-math.exp(-x))*(1-math.exp(-y)))[i]
def event(row,i):
    h,a=row[2:];return int((h+a>=2,h+a>=3,h>0 and a>0)[i])
def fit_bins(rows,model,i):
    prior=sum(event(r,i) for r in rows)/len(rows)
    groups=[[] for _ in range(10)]
    for r in rows:groups[min(9,int(probability(r[1][model],i)*10))].append(event(r,i))
    return [(sum(g)+20*prior)/(len(g)+20) for g in groups]
def evaluate(rows,model,i,bins=None,constant=None):
    pairs=[]
    for r in rows:
        p=probability(r[1][model],i)
        if bins is not None:p=bins[min(9,int(p*10))]
        if constant is not None:p=constant
        pairs.append((p,event(r,i)))
    n=len(pairs)
    return dict(tested=n,brier=round(sum((p-y)**2 for p,y in pairs)/n,8),
        accuracy=round(sum((p>=.5)==bool(y) for p,y in pairs)/n,8),
        averageProbability=round(sum(p for p,y in pairs)/n,8),eventRate=round(sum(y for p,y in pairs)/n,8))

def compare(rows,validation_start,test_start):
    train=[r for r in rows if r[0]<validation_start]
    validation=[r for r in rows if validation_start<=r[0]<test_start]
    test=[r for r in rows if r[0]>=test_start]
    counts=dict(training=len(train),selection=len(validation),test=len(test))
    if min(counts.values())<100:return dict(status="insufficient_data",counts=counts)
    markets={}
    for i,m in enumerate(MARKETS):
        prior=sum(event(r,i) for r in train)/len(train)
        options={}
        for model in MODELS:
            options[model]=(model,None,None)
            options[model+"_calibrated"]=(model,fit_bins(train,model,i),None)
        options["constant_training_rate"]=("legacy",None,prior)
        def measure(rows,params):
            model,bins,constant=params
            return evaluate(rows,model,i,bins,constant)
        selection={k:measure(validation,v) for k,v in options.items()}
        chosen=min(selection,key=lambda k:(selection[k]["brier"],k))
        # Choice frozen on selection dates; never switch based on final scores.
        final={k:measure(test,options[k]) for k in ("legacy","league_prior","constant_training_rate",chosen)}
        markets[m]=dict(selected=chosen,selection=selection,final=final)
    def scores(part,model):
        return score_metrics([(d,*pred[model],h,a) for d,pred,h,a in part],0.)
    score_selection={m:scores(validation,m) for m in MODELS}
    selected=min(score_selection,key=lambda m:(score_selection[m]["logLoss"],m))
    score_final={m:scores(test,m) for m in dict.fromkeys(("legacy","league_prior",selected))}
    return dict(status="research_only",counts=counts,markets=markets,exactScore=dict(selected=selected,selection=score_selection,final=score_final))

def build_report(by_league,validation_start,test_start):
    return dict(version="1.0",mode="retrospective_research_only",modelCalibrated=False,liveEnabled=False,
        selectionStart=validation_start.isoformat(),testStart=test_start.isoformat(),
        limitation="Historical seasons already used for earlier research; not a blind prospective validation. Team names and scores use one historical feed.",
        overall=compare([r for rows in by_league.values() for r in rows],validation_start,test_start),
        leagues={k:compare(v,validation_start,test_start) for k,v in by_league.items()})
