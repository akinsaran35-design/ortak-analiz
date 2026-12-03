"""Fixed model replay on freshly corroborated outcomes; sensitivity to administrative fixture."""
import json,math
from collections import Counter
from datetime import datetime
from pathlib import Path
from extra_league_training_inventory import build,END
from extra_league_retraining import TEST_START
from extra_league_score_audit import COMPETITIONS,paired_date_bootstrap
from exact_score_distribution_research import prepare,evaluate,prob,rates,venue_rates
from frozen_exact_score_later_window import STOP,MODELS,MIN_TEST
from frozen_score_outcome_corroboration import audit
from tuning_season_score_corroboration import ADMINISTRATIVE_EVIDENCE
from training_history_score_corroboration import key
from results_source_pilot import read,TR

def remove_administrative(rows):
    retained=[];removed=[]
    for r in rows:
        evidence=ADMINISTRATIVE_EVIDENCE.get(key(r))
        if evidence:
            if r["score"]!=evidence["onFieldScore"]:raise ValueError("reviewed fixture score changed")
            removed.append(r)
        else:retained.append(r)
    return retained,removed

def market_probs(r,model):
    kind,w,_=model
    if kind not in ("poisson","venue"):raise ValueError("unsupported fixed model")
    h,a=venue_rates(r,w) if kind=="venue" else rates(r,w)
    low=sum(prob(r,model,i,j) for i,j in ((0,0),(1,0),(0,1)))
    extra=sum(prob(r,model,i,j) for i,j in ((2,0),(1,1),(0,2)))
    values=(1-low,1-low-extra,1-math.exp(-h)-math.exp(-a)+prob(r,model,0,0))
    if not all(0<=p<=1 for p in values):raise ValueError("invalid probability")
    return values

def binary_diagnostics(p, y):
    """Describe fixed 0.5 classifications and probability reliability, without fitting."""
    if not p or len(p)!=len(y):raise ValueError("empty or unequal diagnostic inputs")
    if any(not math.isfinite(v) or not 0<=v<=1 for v in p):raise ValueError("invalid probability")
    if any(z not in (0,1) for z in y):raise ValueError("invalid binary outcome")
    n=len(y);positive=sum(y);negative=n-positive
    tp=sum(v>=.5 and z==1 for v,z in zip(p,y))
    tn=sum(v<.5 and z==0 for v,z in zip(p,y))
    sensitivity=tp/positive if positive else None
    specificity=tn/negative if negative else None
    bins=[]
    for i in range(10):
        group=[(v,z) for v,z in zip(p,y) if min(int(v*10),9)==i]
        if group:
            bins.append(dict(lower=i/10,upper=(i+1)/10,matches=len(group),
                meanProbability=sum(v for v,_ in group)/len(group),
                observedFrequency=sum(z for _,z in group)/len(group)))
    # Fixed thresholds are descriptive only; never select a threshold on these holdouts.
    confidence=[]
    for threshold in (.5,.6,.7,.8,.9):
        selected=[(v,z) for v,z in zip(p,y) if v>=threshold]
        count=len(selected);hits=sum(z for _,z in selected)
        # Descriptive binomial interval; does not account for correlated fixtures.
        lower=upper=None
        if count:
            rate=hits/count;z=1.959963984540054
            center=(rate+z*z/(2*count))/(1+z*z/count)
            half=z*math.sqrt(rate*(1-rate)/count+z*z/(4*count*count))/(1+z*z/count)
            lower=100*max(0,center-half);upper=100*min(1,center+half)
        confidence.append(dict(threshold=threshold,selected=count,hits=hits,
            coveragePct=100*count/n,hitRatePct=100*hits/count if count else None,
            wilsonLowerPct=lower,wilsonUpperPct=upper,intervalAccountsForFixtureDependence=False,
            meanProbability=sum(v for v,_ in selected)/count if count else None))
    eps=1e-15
    loss=-sum(math.log(max(eps,v if z else 1-v)) for v,z in zip(p,y))/n
    return dict(positiveOutcomes=positive,negativeOutcomes=negative,
        observedPositiveRate=positive/n,predictedPositiveRate=(tp+negative-tn)/n,
        retrospectiveMajorityAccuracyPct=100*max(positive,negative)/n,
        retrospectiveMajorityIsNotForecast=True,
        confusion=dict(tp=tp,tn=tn,fp=negative-tn,fn=positive-tp),
        positivePredictions=tp+negative-tn,negativePredictions=tn+positive-tp,
        positiveHitRatePct=100*tp/(tp+negative-tn) if tp+negative-tn else None,
        negativeHitRatePct=100*tn/(tn+positive-tp) if tn+positive-tp else None,
        sensitivity=sensitivity,specificity=specificity,
        balancedAccuracyPct=100*(sensitivity+specificity)/2 if sensitivity is not None and specificity is not None else None,
        logLoss=loss,calibrationBins=bins,fixedPositiveThresholds=confidence,thresholdsSelectedOnHoldout=False,
        calibrationError=sum(b["matches"]*abs(b["meanProbability"]-b["observedFrequency"]) for b in bins)/n)

def blended_score_evaluation(rows,model,baseline):
    """Fixed mixture of full score distributions, evaluated on identical outcomes."""
    n=len(rows);top1=top3=0;loss=0.;by_day={}
    for r in rows:
        actual=tuple(r["observedScore"])
        def mixture(i,j):
            return (prob(r,model,i,j)+prob(r,baseline,i,j))/2
        rank=sorted(((mixture(i,j),i,j) for i in range(11) for j in range(11)),
                    key=lambda x:(-x[0],x[1],x[2]))[:3]
        top1+=int(actual==rank[0][1:])
        top3+=int(actual in [x[1:] for x in rank])
        l=-math.log(max(1e-15,mixture(*actual)))
        b=-math.log(max(1e-15,prob(r,baseline,*actual)))
        loss+=l
        by_day.setdefault(r["date"],[]).append(b-l)
    return dict(matches=n,top1Rate=100*top1/n,top3Rate=100*top3/n,
        logLoss=loss/n,pairedLogLossImprovement=paired_date_bootstrap(by_day),
        fixedWeight=.5,productionModelValidated=False)

def blended_market_probs(r,model,baseline):
    """Fixed equal-weight probability ensemble; no fitting on replay outcomes."""
    return tuple((p+q)/2 for p,q in zip(market_probs(r,model),market_probs(r,baseline)))

def markets(rows,model,baseline,blend=False):
    out={}
    preds=[blended_market_probs(r,model,baseline) if blend else market_probs(r,model) for r in rows]
    base=[market_probs(r,baseline) for r in rows]
    for i,name in enumerate(("over15","over25","btts")):
        y=[r["labels"][name] for r in rows]
        p=[v[i] for v in preds];b=[v[i] for v in base]
        pairs=list(zip(p,b,y))
        by_day={}
        for r,(v,q,z) in zip(rows,pairs):
            by_day.setdefault(r["date"],[]).append((q-z)**2-(v-z)**2)
        n=len(rows)
        out[name]=dict(matches=n,brier=round(sum((v-z)**2 for v,_,z in pairs)/n,6),
            accuracyPct=round(100*sum((v>=.5)==bool(z) for v,_,z in pairs)/n,3),
            baselineBrier=round(sum((q-z)**2 for _,q,z in pairs)/n,6),
            baselineAccuracyPct=round(100*sum((q>=.5)==bool(z) for _,q,z in pairs)/n,3),
            pairedBrierImprovement=paired_date_bootstrap(by_day),
            diagnostics=binary_diagnostics(p,y))
    return out

def league_market_evidence(rows,model,baseline,minimum=100):
    groups={}
    for r in rows:
        groups.setdefault(r["league"],[]).append(r)
    return {code:dict(matches=len(group),status="evaluated" if len(group)>=minimum else "insufficient_data",
        markets=markets(group,model,baseline,blend=True) if len(group)>=minimum else None)
        for code,group in sorted(groups.items())}

SIMILAR_FEATURES=("home_last10_goals_for","home_last10_goals_against","away_last10_goals_for","away_last10_goals_against")
RICH_SCALES={**dict.fromkeys(SIMILAR_FEATURES,1.0),**{f"{side}_last10_{metric}_{direction}":scale
    for side in ("home","away","homeVenue","awayVenue")
    for metric,scale in (("goals",1.0),("shots",10.0),("shotsOnTarget",4.0))
    for direction in ("for","against")}}
def rich_eligible(r):
    f=r["features"]
    return all(type(f.get(key)) in (int,float) and math.isfinite(f[key]) and f[key]>=0
        and type(f.get(key.rsplit("_",1)[0]+"_sample")) is int
        and f[key.rsplit("_",1)[0]+"_sample"]>=5 for key in RICH_SCALES)

def similar_match_research(rows,k=50,scales=None):
    """Fixed nearest-neighbor replay on earlier corroborated outcomes in the same league."""
    if type(k) is not int or k<1:raise ValueError("invalid neighbor count")
    scales=dict.fromkeys(SIMILAR_FEATURES,1.0) if scales is None else scales
    pools={};evaluated=[];skipped=0
    def vector(r):
        v=tuple(r["features"][x]/scale for x,scale in scales.items())
        if not all(type(x) in (int,float) and math.isfinite(x) and x>=0 for x in v):raise ValueError("invalid form feature")
        return v
    ordered=sorted(rows,key=lambda r:(r["date"],r["league"],r["home"],r["away"]))
    for r in ordered:
        v=vector(r)
        pool=pools.setdefault(r["league"],[])
        earlier=[(sum((a-b)**2 for a,b in zip(v,w)),s) for w,s in pool if s["date"]<r["date"]]
        if len(earlier)>=k:
            nearest=[s for _,s in sorted(earlier,key=lambda pair:pair[0])[:k]]
            names=("over15","over25","btts")
            p=tuple((1+sum(s["labels"][m] for s in nearest))/(k+2) for m in names)
            base=market_probs(r,MODELS["leaguePoisson"])
            evaluated.append((r,p,base))
        else:skipped+=1
        pool.append((v,r))
    out={}
    for i,m in enumerate(("over15","over25","btts")):
        by_day={}
        for r,p,b in evaluated:
            y=r["labels"][m]
            by_day.setdefault(r["date"],[]).append((b[i]-y)**2-(p[i]-y)**2)
        n=len(evaluated)
        out[m]=dict(matches=n,brier=sum((p[i]-r["labels"][m])**2 for r,p,b in evaluated)/n if n else None,
            baselineBrier=sum((b[i]-r["labels"][m])**2 for r,p,b in evaluated)/n if n else None,
            accuracyPct=100*sum((p[i]>=.5)==bool(r["labels"][m]) for r,p,b in evaluated)/n if n else None,
            pairedBrierImprovement=paired_date_bootstrap(by_day) if n else None)
    return dict(mode="retrospective_research_only",neighbors=k,features=list(scales),distanceScales=scales,
        sameLeagueOnly=True,strictEarlierDates=True,availabilityAtForecastTimeEstablished=False,
        parametersTuned=False,productionModelValidated=False,matched=len(evaluated),insufficientHistory=skipped,markets=out)

def richer_similarity_comparison(rows,k=50):
    # Compare only identical complete-feature cohorts; never fill missing statistics.
    eligible=[r for r in rows if rich_eligible(r)]
    simple=similar_match_research(eligible,k)
    rich=similar_match_research(eligible,k,RICH_SCALES)
    if simple["matched"]!=rich["matched"]:raise ValueError("unmatched comparison cohort")
    return dict(mode="retrospective_research_only",inputMatches=len(rows),
        completeFeatureRows=len(eligible),excludedMissingOrSparse=len(rows)-len(eligible),
        minimumMetricSamples=5,xgIncluded=False,missingValuesEstimated=False,
        featureStatisticsIndependentlyVerified=False,productionModelValidated=False,
        matchedGoalOnly=simple,matchedRicher=rich)

def replay(rows,reader=read,auditor=audit,minimum=MIN_TEST):
    clean,removed=remove_administrative(rows)
    if len(removed)!=len(ADMINISTRATIVE_EVIDENCE):raise ValueError("expected reviewed fixture absent or duplicated")
    before={key(r):r for r in prepare(rows)}
    after={key(r):r for r in prepare(clean)}
    reports={}
    for name,start,stop in (("original",TEST_START,END.isoformat()),("later",END.isoformat(),STOP.isoformat())):
        candidates=[r for k,r in before.items() if start<=r["date"]<stop]
        agreed=[];counts=Counter()
        for code,_ in COMPETITIONS:
            verified,report=auditor([r for r in candidates if r["league"]==code],reader)
            agreed.extend(verified);counts.update(report["counts"])
        common=sorted({key(r) for r in agreed}&after.keys())
        original=[before[k] for k in common];filtered=[after[k] for k in common]
        if any(a["observedScore"]!=b["observedScore"] for a,b in zip(original,filtered)):
            raise ValueError("outcomes changed")
        result=dict(candidates=len(candidates),auditCounts=dict(counts),matchedEvaluationRows=len(common),
            agreedButMissingAfterExclusion=len(agreed)-len(common),status="insufficient_data")
        if len(common)>=minimum:
            baseline=MODELS["leaguePoisson"]
            result.update(status="evaluated",similarMatchResearch=similar_match_research(filtered),richerSimilarityResearch=richer_similarity_comparison(filtered),models={name:dict(
                original=evaluate(original,model,baseline),excluded=evaluate(filtered,model,baseline),
                originalMarkets=markets(original,model,baseline),excludedMarkets=markets(filtered,model,baseline),
                fixedBlendOriginalScores=blended_score_evaluation(original,model,baseline),
                fixedBlendExcludedScores=blended_score_evaluation(filtered,model,baseline),
                exploratoryLeagueBlendEvidence=league_market_evidence(filtered,model,baseline),
                fixedBlendOriginalMarkets=markets(original,model,baseline,blend=True),
                fixedBlendExcludedMarkets=markets(filtered,model,baseline,blend=True))
                for name,model in MODELS.items()})
        reports[name]=result
    return dict(mode="fixed_model_corroborated_outcome_sensitivity_research",windows=reports,
        removedReviewedFixtures=[list(key(r)) for r in removed],frozenFromRun=46494600115,
        refitted=False,parametersReselected=False,repeatedHistoricalHoldout=True,prospectiveValidation=False,
        outcomesRecheckedInThisRun=True,historyScoreAuditsPreviouslyRun=True,historyNotReauditedInThisRun=True,
        featureStatisticsIndependentlyVerified=False,providersIndependenceEstablished=False,
        productionModelValidated=False,existingArchivesModified=False)

if __name__=="__main__":
    inventory,rows=build(end=STOP)
    if inventory["successfulSources"]!=inventory["requestedSources"]:raise SystemExit("incomplete primary sources")
    report=replay(rows)
    report["updatedAt"]=datetime.now(TR).isoformat()
    Path("verified_outcome_model_replay.json").write_text(json.dumps(report,indent=2)+"\n")
    print("VERIFIED_OUTCOME_MODEL_REPLAY",json.dumps(report))
    if any(r["status"]!="evaluated" for r in report["windows"].values()):raise SystemExit("insufficient matched outcomes")
