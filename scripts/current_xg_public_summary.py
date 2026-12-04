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

def prospective_summary(report,updated_at):
    """Allowlist aggregate fields; never publish fixture identities or forecasts."""
    stamp=datetime.fromisoformat(updated_at)
    if stamp.tzinfo is None or stamp>datetime.now(timezone.utc):
        raise ValueError("invalid artifact timestamp")
    def counts(row):
        if row.get("mode")!="isolated_xg_prospective_research" or row.get("productionEnabled") is not False or row.get("automaticApproval") is not False or row.get("identicalEvaluationCohort") is not True:
            raise ValueError("unexpected ledger mode")
        out={k:row[k] for k in ("recorded","settled","pending")}
        if any(type(n) is not int or n<0 for n in out.values()) or out["recorded"]!=out["settled"]+out["pending"]:
            raise ValueError("invalid counts")
        return out
    total=counts(report)
    pair=report["archivedBaselineComparison"]
    matched=counts(pair)
    if matched["recorded"]>total["recorded"] or pair.get("sameCaptureDayRequired") is not True or pair.get("sameSourceDataEstablished") is not False:
        raise ValueError("invalid pair coverage")
    metrics={}
    for m in ("archived_daily",*MODELS):
        metrics[m]={}
        for k in MARKETS:
            v=pair["models"][m][k]
            if matched["settled"]==0:
                if v is not None:raise ValueError("metric without results")
            elif type(v) not in (int,float) or not math.isfinite(v) or not 0<=v<=1:
                raise ValueError("invalid Brier")
            metrics[m][k]=v
    return dict(version=1,mode="experimental_xg_prospective_aggregate",updatedAt=stamp.isoformat(),
        productionEnabled=False,automaticApproval=False,upstreamRightsVerified=False,
        overall=total,matched=matched,brier=metrics)

if __name__=="__main__":
    import sys
    report=json.loads(Path(sys.argv[1]).read_text())
    out=prospective_summary(report,sys.argv[3]) if len(sys.argv)==4 else summarize(report)
    Path(sys.argv[2]).write_text(json.dumps(out,allow_nan=False)+"\n")
