"""Audit the original chronological parameter-selection cohort, no model fitting."""
import json
from collections import Counter
from datetime import date,datetime
from pathlib import Path
from extra_league_training_inventory import fetch_season,deduplicate,START
from extra_league_score_audit import COMPETITIONS
from extra_league_retraining import TUNE_START,TEST_START
from exact_score_distribution_research import prepare
from frozen_score_outcome_corroboration import audit
from training_history_score_corroboration import key
from results_source_pilot import read,TR

STOP=date.fromisoformat(TEST_START)

def compare(rows,reader=read,auditor=audit):
    history,duplicates,conflicts=deduplicate([r for r in rows if START.isoformat()<=r["date"]<TEST_START])
    # Keep the prior season as warm-up, but audit only the frozen tuning window.
    eligible={key(r) for r in prepare(history) if TUNE_START<=r["date"]<TEST_START}
    tuning=[r for r in history if TUNE_START<=r["date"]<TEST_START]
    counts=Counter();labels=Counter();leagues={};requests=errors=0
    for code,_ in COMPETITIONS:
        candidates=[dict(r,observedScore=r["score"]) for r in tuning if r["league"]==code]
        agreed,report=auditor(candidates,reader)
        matched={key(r) for r in agreed}
        cohort={key(r) for r in candidates}&eligible
        counts.update(report["counts"])
        labels.update(candidates=len(cohort),corroborated=len(cohort&matched))
        requests+=report["requested"];errors+=report["requestErrors"]
        leagues[code]=dict(rawCandidates=len(candidates),tuningLabels=len(cohort),
            corroboratedTuningLabels=len(cohort&matched),audit=report)
    return dict(mode="original_tuning_score_corroboration_only",start=TUNE_START,
        endExclusive=TEST_START,warmupRows=len(history)-len(tuning),rawCandidates=len(tuning),
        counts=dict(counts),tuningLabels=dict(labels),leagues=leagues,requests=requests,
        requestErrors=errors,duplicatesExcluded=duplicates,conflictsExcluded=conflicts,
        sourceAgreementOnly=True,providersIndependenceEstablished=False,
        featureStatisticsIndependentlyVerified=False,refitted=False,parametersReselected=False,
        productionModelValidated=False,existingArchivesModified=False)

def build(reader=read):
    rows=[];sources=[]
    for code,csv_code in COMPETITIONS:
        for year in (2023,2024):
            group,report=fetch_season((code,csv_code,year),reader,end=STOP)
            rows.extend(group);sources.append(report)
    result=compare(rows,reader)
    result["csvSources"]=sources
    result["completeCsvSources"]=all(s["error"] is None for s in sources)
    return result

if __name__=="__main__":
    result=build()
    result["updatedAt"]=datetime.now(TR).isoformat()
    Path("tuning_season_score_corroboration.json").write_text(json.dumps(result,indent=2)+"\n")
    print("TUNING_SEASON_CORROBORATION",json.dumps(result))
    if not result["completeCsvSources"]:raise SystemExit("incomplete primary sources")
