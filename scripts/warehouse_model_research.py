"""Train and evaluate a separate prior-only model using the durable CC0 warehouse."""
import json
from datetime import date
from pathlib import Path
from openfootball_warehouse import load
from team_strength_research import replay
from ml_historical_research import compare

def build(path):
    manifest,groups=load(path)
    end=date.fromisoformat(manifest["endExclusive"])
    selection=date(end.year-2,7,1);test=date(end.year-1,7,1)
    first=date(end.year-9,7,1)
    by_league={k:replay(rows,first) for k,rows in groups.items()}
    pooled=[r for rows in by_league.values() for r in rows]
    report=compare(pooled,selection,test)
    if report.get("status")!="research_only":raise ValueError("insufficient historical evaluation data")
    return dict(version=1,mode="historical_research_only",source=manifest["source"],license=manifest["license"],sourceRevision=manifest["revision"],warehouseRows=manifest["rows"],historicalForecasts=len(pooled),competitions=sum(bool(v) for v in by_league.values()),selectionStart=selection.isoformat(),testStart=test.isoformat(),comparison=report,liveEnabled=False,modelCalibrated=False,crossProviderMerged=False,limitation="Same-source retrospective research, no independent prospective validation; pooled performance is not evidence of individual competition accuracy.")
if __name__=="__main__":
    import sys
    path=Path(sys.argv[1]);r=build(path)
    (path/"model_research.json").write_text(json.dumps(r,indent=2)+"\n")
    print("WAREHOUSE MODEL:",json.dumps({k:r[k] for k in ("warehouseRows","historicalForecasts","competitions","selectionStart","testStart")}|{"counts":r["comparison"]["counts"]}))
