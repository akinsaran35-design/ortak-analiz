"""Publish aggregate experimental metrics only, not provider rows or predictions."""
import json, math
from pathlib import Path
from datetime import datetime, timezone

MODELS=("goals_only","prior_xg","fixed_blend")
MARKETS=("over15","over25","btts")

def summarize(report):
    if report.get("mode")!="isolated_shadow_preview" or report.get("productionEnabled") is not False or report.get("productionModelValidated") is not False:
        raise ValueError("unexpected report mode")
    comparison=report["replayComparison"]
    n=report["replayMatches"]
    if type(n) is not int or n<0 or comparison.get("tested")!=n:
        raise ValueError("sample mismatch")
    updated=datetime.fromisoformat(report["completedAt"])
    if updated.tzinfo is None:raise ValueError("timestamp")
    out=dict(version=1,mode="experimental_xg_summary",updatedAt=updated.isoformat(),
        productionEnabled=False,prospectiveValidated=False,replayMatches=n,
        prospectiveSettled=0,models={})
    if comparison.get("status")!="research_only":return out
    def bounded(x,upper):
        if type(x) not in (int,float) or not math.isfinite(x) or not 0<=x<=upper:
            raise ValueError("invalid metric")
        return x
    for name in MODELS:
        src=comparison["models"][name]; metrics={}
        for market in MARKETS:
            row=src["markets"][market]
            if row["tested"]!=n:raise ValueError("market sample")
            metrics[market]=dict(accuracy=bounded(row["accuracy"],1),brier=bounded(row["brier"],1))
        score=src["exactScore"]
        if score["tested"]!=n:raise ValueError("score sample")
        metrics["top3"]=dict(accuracy=bounded(score["top3Rate"],100)/100)
        out["models"][name]=metrics
    return out

if __name__=="__main__":
    import sys
    report=json.loads(Path(sys.argv[1]).read_text())
    Path(sys.argv[2]).write_text(json.dumps(summarize(report),allow_nan=False)+"\n")
