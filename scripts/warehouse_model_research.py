"""Train and evaluate a separate prior-only model using the durable CC0 warehouse."""
import json
from datetime import date
from pathlib import Path
from openfootball_warehouse import load
from team_strength_research import replay
from ml_historical_research import compare

def training_groups(groups):
    """Keep raw alternative files in storage; exclude -full variants from pooled training."""
    included={k:v for k,v in groups.items() if not k.endswith("-full")}
    audit=[]
    for k,rows in sorted(groups.items()):
        if not k.endswith("-full"):continue
        base=k[:-5]
        primary=included.get(base,{})
        shared=rows.keys()&primary.keys()
        audit.append(dict(competition=k,base=base,rows=len(rows),exactOverlap=len(shared),agree=sum(rows[x]==primary[x] for x in shared),conflicts=sum(rows[x]!=primary[x] for x in shared),uniqueRows=len(rows)-len(shared),decision="excluded_alternative_from_training"))
    return included,audit

def build(path):
    manifest,groups=load(path)
    end=date.fromisoformat(manifest["endExclusive"])
    selection=date(end.year-2,7,1);test=date(end.year-1,7,1)
    first=date(end.year-9,7,1)
    groups,alternative_audit=training_groups(groups)
    by_league={k:replay(rows,first) for k,rows in groups.items()}
    pooled=[r for rows in by_league.values() for r in rows]
    cohort_by_row={id(r):k for k,rows in by_league.items() for r in rows}
    report=compare(pooled,selection,test,cohort_by_row=cohort_by_row)
    if report.get("status")!="research_only":raise ValueError("insufficient historical evaluation data")
    return dict(version=2,mode="historical_research_only",source=manifest["source"],license=manifest["license"],sourceRevision=manifest["revision"],warehouseRows=manifest["rows"],trainingSourceRows=sum(map(len,groups.values())),alternativeFileAudit=alternative_audit,historicalForecasts=len(pooled),competitions=sum(bool(v) for v in by_league.values()),selectionStart=selection.isoformat(),testStart=test.isoformat(),comparison=report,liveEnabled=False,modelCalibrated=False,crossProviderMerged=False,limitation="Same-source retrospective research, no independent prospective validation; pooled performance is not evidence of individual competition accuracy.")
if __name__=="__main__":
    import sys
    path=Path(sys.argv[1]);r=build(path)
    (path/"model_research.json").write_text(json.dumps(r,indent=2)+"\n")
    print("ALTERNATIVE FILE AUDIT:",json.dumps(r["alternativeFileAudit"]))
    print("WAREHOUSE LEAGUE TEST:",json.dumps({k:dict(tested=v["tested"],status=v["status"],markets={m:dict(legacy=x["legacy"]["brier"],candidate=x["candidate"]["brier"]) for m,x in v["markets"].items()}) for k,v in r["comparison"]["cohorts"].items()}))
    print("WAREHOUSE MODEL:",json.dumps({k:r[k] for k in ("warehouseRows","historicalForecasts","competitions","selectionStart","testStart")}|{"counts":r["comparison"]["counts"]}))
