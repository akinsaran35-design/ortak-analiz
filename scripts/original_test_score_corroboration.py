"""Audit the original 2025/26 historical test window separately from later frozen tests."""
import json
from collections import Counter
from datetime import datetime
from pathlib import Path
from extra_league_training_inventory import build,END,START
from extra_league_score_audit import COMPETITIONS
from extra_league_retraining import TEST_START
from exact_score_distribution_research import prepare
from frozen_score_outcome_corroboration import audit
from training_history_score_corroboration import key
from results_source_pilot import read,TR

def compare(rows,reader=read,auditor=audit):
    history=[r for r in rows if START.isoformat()<=r["date"]<END.isoformat()]
    eligible={key(r) for r in prepare(history) if TEST_START<=r["date"]<END.isoformat()}
    targets=[r for r in history if TEST_START<=r["date"]<END.isoformat()]
    counts=Counter();labels=Counter();leagues={};requests=errors=0
    for code,_ in COMPETITIONS:
        candidates=[dict(r,observedScore=r["score"]) for r in targets if r["league"]==code]
        agreed,report=auditor(candidates,reader)
        matched={key(r) for r in agreed}
        cohort={key(r) for r in candidates}&eligible
        counts.update(report["counts"])
        labels.update(candidates=len(cohort),corroborated=len(cohort&matched))
        requests+=report["requested"];errors+=report["requestErrors"]
        leagues[code]=dict(rawCandidates=len(candidates),testLabels=len(cohort),
            corroboratedTestLabels=len(cohort&matched),audit=report)
    return dict(mode="original_historical_test_score_audit_only",start=TEST_START,
        endExclusive=END.isoformat(),warmupRows=len(history)-len(targets),rawCandidates=len(targets),
        counts=dict(counts),testLabels=dict(labels),leagues=leagues,requests=requests,requestErrors=errors,
        sourceAgreementOnly=True,providersIndependenceEstablished=False,featureStatisticsIndependentlyVerified=False,
        refitted=False,parametersReselected=False,repeatedHistoricalHoldout=True,
        prospectiveValidation=False,productionModelValidated=False,existingArchivesModified=False)

if __name__=="__main__":
    inventory,rows=build()
    if inventory["successfulSources"]!=inventory["requestedSources"]:raise SystemExit("incomplete primary sources")
    result=compare(rows)
    result["updatedAt"]=datetime.now(TR).isoformat()
    Path("original_test_score_corroboration.json").write_text(json.dumps(result,indent=2)+"\n")
    print("ORIGINAL_TEST_SCORE_CORROBORATION",json.dumps(result))
