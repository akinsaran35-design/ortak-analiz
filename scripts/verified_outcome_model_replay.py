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

def markets(rows,model,baseline):
    out={}
    preds=[market_probs(r,model) for r in rows]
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
            pairedBrierImprovement=paired_date_bootstrap(by_day))
    return out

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
            result.update(status="evaluated",models={name:dict(
                original=evaluate(original,model,baseline),excluded=evaluate(filtered,model,baseline),
                originalMarkets=markets(original,model,baseline),excludedMarkets=markets(filtered,model,baseline))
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
