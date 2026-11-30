"""Audit original score-model training history, including feature warm-up, without refitting."""
import json
from collections import Counter
from datetime import date,datetime
from pathlib import Path
from extra_league_training_inventory import fetch_season,deduplicate,START
from extra_league_score_audit import COMPETITIONS
from exact_score_distribution_research import prepare
from extra_league_retraining import TUNE_START
from frozen_score_outcome_corroboration import audit
from results_source_pilot import read,TR

STOP=date.fromisoformat(TUNE_START)
def key(r):return r["league"],r["date"],r["home"],r["away"]

def compare(rows,reader=read,auditor=audit):
    rows,duplicates,conflicts=deduplicate([r for r in rows if START.isoformat()<=r["date"]<STOP.isoformat()])
    eligible={key(r) for r in prepare(rows)}
    counts=Counter();label_counts=Counter();leagues={};requests=errors=0
    for code,_ in COMPETITIONS:
        candidates=[dict(r,observedScore=r["score"]) for r in rows if r["league"]==code]
        agreed,report=auditor(candidates,reader)
        matched={key(r) for r in agreed}
        labels={key(r) for r in candidates}&eligible
        counts.update(report["counts"])
        label_counts.update(candidates=len(labels),corroborated=len(labels&matched))
        requests+=report["requested"];errors+=report["requestErrors"]
        leagues[code]=dict(rawCandidates=len(candidates),trainingLabels=len(labels),
            corroboratedTrainingLabels=len(labels&matched),audit=report)
    return dict(mode="original_training_history_score_audit_only",start=START.isoformat(),
        endExclusive=STOP.isoformat(),rawCandidates=len(rows),counts=dict(counts),
        trainingLabels=dict(label_counts),leagues=leagues,requests=requests,requestErrors=errors,
        duplicatesExcluded=duplicates,conflictsExcluded=conflicts,
        sourceAgreementOnly=True,providersIndependenceEstablished=False,
        featureStatisticsIndependentlyVerified=False,refitted=False,
        productionModelValidated=False,existingArchivesModified=False)

def build(reader=read):
    rows=[];sources=[]
    for code,csv_code in COMPETITIONS:
        group,report=fetch_season((code,csv_code,START.year),reader,end=STOP)
        rows.extend(group);sources.append(report)
    result=compare(rows,reader)
    result["csvSources"]=sources
    result["completeCsvSources"]=all(s["error"] is None for s in sources)
    return result

if __name__=="__main__":
    result=build()
    result["updatedAt"]=datetime.now(TR).isoformat()
    Path("training_history_score_corroboration.json").write_text(json.dumps(result,indent=2)+"\n")
    print("TRAINING_HISTORY_CORROBORATION",json.dumps(result))
    if not result["completeCsvSources"]:raise SystemExit("incomplete primary sources")
