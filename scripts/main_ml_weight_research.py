"""V6.72 historical weight sensitivity in main leagues; reused holdout, no promotion."""
import json,math
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from league_config import LEAGUES
from nine_league_results_pilot import SOURCES
from extra_league_training_inventory import fetch_season,deduplicate,SEASONS,END
from extra_league_features import feature_rows
from extra_league_retraining import partition,baseline,blend,label,MIN_TRAIN,MIN_TUNE,MIN_TEST
from extra_league_model_comparison import alternative_fit
from extra_league_score_audit import MARKETS,paired_date_bootstrap,goal_probabilities
from extra_prospective_reliability import reliability,probabilities
from results_source_pilot import TR,read

WEIGHTS=(0,.25,.5,.75,1)
REFERENCE=.5
MIN_GAIN=.001

def prepare(rows,pred):
    if not rows or len(rows)!=len(pred):raise ValueError("prediction count")
    out=[]
    for r,q in zip(rows,pred):
        p=baseline(r)
        if not all(probabilities(dict(zip(MARKETS,v))) for v in (p,q)):raise ValueError("incoherent probability")
        out.append((r["date"],p,q,label(r)))
    return out

def select(sample):
    if not sample:raise ValueError("empty tuning set")
    losses={w:sum((p-y)**2 for _,a,b,ys in sample for p,y in zip(blend(a,b,w),ys))/(3*len(sample)) for w in WEIGHTS}
    best=min(WEIGHTS,key=lambda w:(losses[w],abs(w-REFERENCE),w))
    selected=best if losses[REFERENCE]-losses[best]>=MIN_GAIN else REFERENCE
    return selected,{str(w):losses[w] for w in WEIGHTS}

def assess(sample,w):
    out={}
    for i,m in enumerate(MARKETS):
        pairs=[(d,blend(a,b,REFERENCE)[i],blend(a,b,w)[i],ys[i]) for d,a,b,ys in sample]
        blocks=defaultdict(list)
        for d,p,q,y in pairs:blocks[d].append((p-y)**2-(q-y)**2)
        def summary(index):
            data=[(x[index],x[3]) for x in pairs]
            r=reliability(data)
            r["accuracyPct"]=100*sum((p>=.5)==bool(y) for p,y in data)/len(data)
            return {k:r[k] for k in ("n","brier","logLoss","ece10","accuracyPct")}
        out[m]=dict(fixedBlend=summary(1),tunedBlend=summary(2),pairedBootstrap=paired_date_bootstrap(blocks))
    return out

def market_blend(a,b,weights):
    """Market-specific research weights, with coherent total/BTTS probabilities."""
    values=[(1-w)*p+w*q for p,q,w in zip(a,b,weights)]
    values[0]=max(values)
    return tuple(values)


def select_market_weights(sample,shared):
    """Choose on tuning data only; retain shared blend if gain is immaterial."""
    from itertools import product
    if not sample:raise ValueError("empty tuning set")
    reference=(shared,)*3
    def loss(weights):
        return sum((p-y)**2 for _,a,b,ys in sample
                   for p,y in zip(market_blend(a,b,weights),ys))/(3*len(sample))
    baseline_loss=loss(reference)
    trials={w:loss(w) for w in product(WEIGHTS,repeat=3)}
    best=min(trials,key=lambda w:(trials[w],sum(abs(x-shared) for x in w),w))
    chosen=best if baseline_loss-trials[best]>=MIN_GAIN else reference
    return chosen,baseline_loss,trials[chosen]


def assess_market_weights(sample,shared,weights):
    """Evaluate frozen tuning choices on the same chronological holdout."""
    if not sample:raise ValueError("empty test set")
    out={}
    for i,m in enumerate(MARKETS):
        pairs=[(d,market_blend(a,b,(shared,)*3)[i],market_blend(a,b,weights)[i],ys[i])
               for d,a,b,ys in sample]
        blocks=defaultdict(list)
        for d,p,q,y in pairs:blocks[d].append((p-y)**2-(q-y)**2)
        def summary(index):
            data=[(x[index],x[3]) for x in pairs]
            r=reliability(data)
            return dict(n=r["n"],brier=r["brier"],logLoss=r["logLoss"],ece10=r["ece10"],
                        accuracyPct=100*sum((p>=.5)==bool(y) for p,y in data)/len(data))
        out[m]=dict(sharedBlend=summary(1),marketSpecificBlend=summary(2),
                    pairedBootstrap=paired_date_bootstrap(blocks))
    return out


def team_prior(row,shrink):
    """Venue attack/defence relative to league rates, using prior matches only."""
    f=row["features"]
    lh=max(.15,f["leagueHomeGoals"])
    la=max(.15,f["leagueAwayGoals"])
    def rate(side,direction,prior):
        n=f[side+"_last10_goals_sample"]
        value=f[side+"_last10_goals_"+direction]
        if not n or value is None:return prior
        return (n*value+shrink*prior)/(n+shrink)
    hf=rate("homeVenue","for",lh)
    ha=rate("homeVenue","against",la)
    af=rate("awayVenue","for",la)
    aa=rate("awayVenue","against",lh)
    cap=lambda x:max(.15,min(4.,x))
    return goal_probabilities(cap(hf*aa/lh),cap(af*ha/la))


def team_strength_trial(tune,tp,test,vp):
    """Select a prior on tuning dates and compare on unchanged test dates."""
    if not tune or not test or len(tune)!=len(tp) or len(test)!=len(vp):
        raise ValueError("invalid chronological sample")
    if max(r["date"] for r in tune)>=min(r["date"] for r in test):
        raise ValueError("overlapping tuning and test dates")
    options=[(0,0)]+[(s,w) for s in (4,8,16,32) for w in (.25,.5,.75,1)]
    def predict(row,q,option):
        shrink,share=option
        p=baseline(row)
        if share:p=blend(p,team_prior(row,shrink),share)
        return blend(p,q,REFERENCE)
    def loss(rows,preds,option):
        return sum((p-y)**2 for r,q in zip(rows,preds)
                   for p,y in zip(predict(r,q,option),label(r)))/(3*len(rows))
    losses={o:loss(tune,tp,o) for o in options}
    best=min(options,key=lambda o:(losses[o],o[1],o[0]))
    chosen=best if losses[(0,0)]-losses[best]>=MIN_GAIN else (0,0)
    markets={}
    for i,m in enumerate(MARKETS):
        data=[(r["date"],predict(r,q,(0,0))[i],predict(r,q,chosen)[i],label(r)[i])
              for r,q in zip(test,vp)]
        blocks=defaultdict(list)
        for day,p,q,y in data:blocks[day].append((p-y)**2-(q-y)**2)
        def summary(j):
            pairs=[(x[j],x[3]) for x in data]
            result=reliability(pairs)
            return {**result,"accuracyPct":100*sum((p>=.5)==bool(y) for p,y in pairs)/len(pairs)}
        markets[m]=dict(reference=summary(1),candidate=summary(2),pairedBootstrap=paired_date_bootstrap(blocks))
    return dict(shrinkMatches=chosen[0],teamPriorShare=chosen[1],optionsTested=len(options),
                tuningBrierReference=losses[(0,0)],tuningBrierSelected=losses[chosen],
                markets=markets,tuningOnly=True,repeatedHoldout=True,automaticApproval=False,
                productionModelValidated=False)


def evaluate(rows,fit=alternative_fit):
    train,tune,test=partition(feature_rows(rows))
    if min(len(train)/MIN_TRAIN,len(tune)/MIN_TUNE,len(test)/MIN_TEST)<1:raise ValueError("insufficient sample")
    keys=sorted(train[0]["features"])
    if len(keys)!=119 or any(set(r["features"])!=set(keys) for r in train+tune+test):raise ValueError("feature schema")
    tp,vp=fit(train,tune,test,keys,"catboost")
    tuning_sample=prepare(tune,tp)
    test_sample=prepare(test,vp)
    w,losses=select(tuning_sample)
    weights,shared_loss,market_loss=select_market_weights(tuning_sample,w)
    result=assess(test_sample,w)
    return dict(trainingMatches=len(train),tuningMatches=len(tune),testMatches=len(test),featureCount=len(keys),
        trainingThrough=train[-1]["date"],tuningThrough=tune[-1]["date"],testStart=test[0]["date"],testThrough=test[-1]["date"],
        fixedWeight=REFERENCE,tunedWeight=w,tuningLosses=losses,minimumTuningGain=MIN_GAIN,markets=result,
        teamStrengthResearch=team_strength_trial(tune,tp,test,vp),
        marketSpecificResearch=dict(weights=dict(zip(MARKETS,weights)),sharedTuningBrier=shared_loss,
            selectedTuningBrier=market_loss,markets=assess_market_weights(test_sample,w,weights),
            coherenceRule="over15=max(over15,over25,btts)",tuningOnly=True,repeatedHoldout=True,
            automaticApproval=False,productionModelValidated=False))

def run(reader=read):
    jobs=[(code,SOURCES[code][0],year) for _,code,_ in LEAGUES for year in SEASONS]
    with ThreadPoolExecutor(max_workers=4) as pool:
        groups=list(pool.map(lambda job:fetch_season(job,reader,end=END),jobs))
    if any(s["error"] for _,s in groups):raise ValueError("incomplete source inventory")
    rows,duplicates,conflicts=deduplicate([r for rs,_ in groups for r in rs])
    if {r["league"] for r in rows}!={code for _,code,_ in LEAGUES}:raise ValueError("league coverage")
    report=dict(version="6.72",mode="historical_weight_sensitivity_only",historicalMatches=len(rows),sourceSuccessful=len(groups),
        sourceVerification="single_source_only",duplicateIdentitiesExcluded=duplicates,conflictingIdentitiesExcluded=conflicts,
        repeatedHoldout=True,testPeriodUsedForTuning=False,independentProspectiveValidation=False,
        existingFrozenCohortsModified=False,productionModelValidated=False,automaticApproval=False,
        updatedAt=datetime.now(TR).isoformat(),**evaluate(rows))
    Path("main_ml_weight_research.json").write_text(json.dumps(report,indent=2,allow_nan=False)+"\n")
    print("MAIN_ML_WEIGHT_672",json.dumps(report))
if __name__=="__main__":run()
