"""Chronological feature-group selection; no production approval."""
from collections import defaultdict
import math
from recent_xg_ml import features,fit_predict,labels
from team_strength_research import probability
from extra_league_score_audit import MARKETS,paired_date_bootstrap
from league_calibration_research import summarize
from verified_outcome_model_replay import binary_diagnostics

MODES=(True,"compact_goals","compact_shots","compact_recent","form_xg","strength_xg","compact_strength_venue")
MIN_GAIN=.001
def baseline(rows):
    return [tuple(probability(tuple((g+x)/2 for g,x in zip(r[6],r[2])),i) for i in range(3)) for r in rows]

def validate(pred,rows):
    if len(pred)!=len(rows) or any(len(p)!=3 or any(not math.isfinite(v) or not 0<=v<=1 for v in p) or p[0]+1e-9<max(p[1:]) for p in pred):
        raise ValueError("invalid model predictions")
    return pred

def loss(rows,pred):
    return sum((v-y)**2 for r,p in zip(rows,validate(pred,rows)) for v,y in zip(p,labels(r)))/(3*len(rows))

def select(train,test,fitter=fit_predict,minimum=250):
    report=dict(status="insufficient_data",repeatedHistoricalHoldout=True,independentValidation=False,
                productionModelValidated=False,automaticApproval=False,minimumTuningGain=MIN_GAIN)
    if min(len(train),len(test))<minimum:return report
    if max(r[0] for r in train)>=min(r[0] for r in test):raise ValueError("overlapping seasons")
    dates=sorted({r[0] for r in train})
    if len(dates)<2:return report
    cutoff=dates[int(.7*len(dates))]
    fit=[r for r in train if r[0]<cutoff];tune=[r for r in train if r[0]>=cutoff]
    report.update(fitMatches=len(fit),tuningMatches=len(tune),testMatches=len(test),tuningStart=cutoff.isoformat())
    if min(len(fit),len(tune))<minimum:return report
    base_loss=loss(tune,baseline(tune))
    candidates=[dict(model="poisson",mode="fixed_xg",columns=4,tuningBrier=base_loss)]
    for model in ("catboost","xgboost"):
        for mode in MODES:
            p=fitter(fit,tune,model,mode)
            candidates.append(dict(model=model,mode=mode,columns=len(features(fit[0],mode)),tuningBrier=loss(tune,p)))
    best=min(candidates,key=lambda c:(c["tuningBrier"],c["columns"],c["model"],str(c["mode"])))
    chosen=best if base_loss-best["tuningBrier"]>=MIN_GAIN else candidates[0]
    reference=baseline(test)
    pred=reference if chosen["model"]=="poisson" else validate(fitter(train,test,chosen["model"],chosen["mode"]),test)
    markets={}
    for i,m in enumerate(MARKETS):
        y=[labels(r)[i] for r in test]
        b=[p[i] for p in reference];p=[q[i] for q in pred]
        days=defaultdict(list)
        for r,u,v,z in zip(test,b,p,y):days[r[0].isoformat()].append((u-z)**2-(v-z)**2)
        markets[m]=dict(baseline=summarize(list(zip(b,y))),selected=summarize(list(zip(p,y))),
            diagnostics=binary_diagnostics(p,y),pairedAgainstBaseline=paired_date_bootstrap(days))
    report.update(status="research_only",candidates=candidates,selected=chosen,markets=markets,
        refitOnFullTrainingSeason=True,usedTestForSelection=False)
    return report
