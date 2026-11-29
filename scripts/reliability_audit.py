"""Independent, read-only reliability checks; no network, API credits or settlements."""
import argparse
import json
import math
from collections import Counter
from league_config import FIXTURE_CODES
from datetime import datetime, timezone, timedelta
from pathlib import Path

MARKETS=("1.5 Üst","2.5 Üst","KG Var")
FILES=("daily","model_research","prediction_archive","performance","prospective_validation","unified_decision","snapshot_integrity","score_provenance","odds_continuity")
def identity(row):
    return tuple(row[k] for k in ("date","league","match"))
def number(x,lo,hi):
    return type(x) in (int,float) and math.isfinite(x) and lo<=x<=hi
def timestamp(value):
    t=datetime.fromisoformat(value.replace("Z","+00:00"))
    if t.tzinfo is None:raise ValueError("timezone missing")
    return t
def audit(data,now=None,check_age=False):
    now=now or datetime.now(timezone.utc)
    errors=[];warnings=[];metrics={}
    def require(ok,label):
        if not ok:errors.append(label)
    try:
        d,m,a,p,v,u,s,prov,odds=(data[k] for k in FILES)
        upcoming=[identity(x) for x in d["upcoming"]]
        candidates=[identity(x) for x in d["candidates"]]
        models=[identity(x) for x in m["rows"]]
        require(len(set(upcoming))==len(upcoming)==d["upcomingCount"],"duplicate_or_missing_fixtures")
        require(len(set(candidates))==len(candidates)==d["candidateCount"] and set(candidates)<=set(upcoming),"candidate_identity")
        require(len(set(models))==len(models) and set(models)==set(candidates) and m["rejected"]==0,"model_coverage_identity")
        require(m["sourceUpdatedAt"]==d["updatedAt"],"model_snapshot_mismatch")
        for x in d["candidates"]:
            require(all(number(x["markets"].get(k),0,100) for k in MARKETS),"invalid_candidate_probability")
            require(all(number(x["expectedGoals"].get(k),0,10) for k in ("home","away")),"invalid_goal_expectation")
        metrics.update(fixtures=len(upcoming),model_rows=len(models),missing_models=len(set(upcoming)-set(models)))
        if metrics["missing_models"]:warnings.append("incomplete_model_coverage")
        settled=[x for x in a.values() if x["result"] is not None]
        n=len(settled);o=p["overall"]
        require(len(a)==len({identity(x) for x in a.values()}),"duplicate_archive_identity")
        require((o["recorded"],o["settled"],o["pending"])==(len(a),n,len(a)-n),"archive_counts")
        require(not p["errors"],"performance_source_error")
        for row in settled:
            result=row["result"]
            require(isinstance(result,list) and len(result)==2 and all(type(x) is int and x>=0 for x in result),"invalid_settled_score")
            require(timestamp(row["recordedAt"]).astimezone(timezone(timedelta(hours=3))).date().isoformat()<row["date"],"late_archived_forecast")
        for i,k in enumerate(MARKETS):
            pairs=[]
            for row in settled:
                h,away=row["result"];prob=row["markets"][k]
                if not number(prob,0,100):raise ValueError("invalid archived probability")
                pairs.append((prob/100,int((h+away>=2,h+away>=3,h>0 and away>0)[i])))
            hits=sum((prob>=.5)==bool(y) for prob,y in pairs)
            brier=round(sum((prob-y)**2 for prob,y in pairs)/n,6) if n else None
            actual=round(100*sum(y for _,y in pairs)/n,2) if n else None
            x=o["markets"][k];c=x["classification"]
            require((x["tested"],x["brier"],x["actualRate"])==(n,brier,actual),"market_recompute:"+k)
            require(c==dict(threshold=.5,model="archived_daily",descriptiveOnly=True,tested=n,correct=hits,incorrect=n-hits),"classification_recompute:"+k)
        if "exactScoreResearch" in p:
            from exact_score_audit import summarize as summarize_scores
            exact=summarize_scores(list(a.values()))
            require(exact==p["exactScoreResearch"] and exact["invalid"]==0,"exact_score_audit")
        require(not v["errors"],"prospective_validation_error")
        require(u["decision"]=="PAS" and u["realBettingEnabled"] is False and u["selections"]==[] and v["liveEnabled"] is False and m["modelCalibrated"] is False,"research_lock")
        require(u["testedMatches"]==v["tested"],"validation_count")
        require(s["status"]=="PASS" and not s["errors"],"snapshot_integrity")
        for name in ("daily","model_research","performance","prospective_validation","unified_decision","score_provenance"):
            require(s["reportTimestamps"][name+".json"]==data[name]["updatedAt"],"snapshot_timestamp:"+name)
            age=now-timestamp(data[name]["updatedAt"])
            require(age>=timedelta(0),"future_timestamp:"+name)
            if check_age and age>timedelta(hours=18):errors.append("stale_report:"+name)
        require(not prov["crossArchiveConflicts"] and not prov["feedDisagreements"],"score_conflict")
        provenance_rows=prov["rows"]
        for kind in ("prospective","performance"):
            statuses=Counter(x["status"] for x in provenance_rows if x["archive"]==kind)
            require(dict(statuses)==prov["counts"][kind],"provenance_status_counts:"+kind)
        require(all(x["archive"] in ("prospective","performance") for x in provenance_rows),"unknown_provenance_archive")
        expected=Counter((FIXTURE_CODES[x["league"]],x["date"],*x["match"].split(" – "),tuple(x["result"])) for x in settled)
        observed=Counter((x["league"],x["date"],x["home"],x["away"],tuple(x["result"])) for x in provenance_rows if x["archive"]=="performance")
        require(expected==observed,"performance_provenance_identity")
        require(not any(x["status"] in ("source_conflict","feed_disagreement","invalid_score") for x in provenance_rows),"unresolved_provenance_conflict")
        weak=sum(x["status"] in ("single_recorded_domain","provenance_missing") for x in provenance_rows)
        if weak:warnings.append("weak_recorded_score_provenance")
        metrics["weak_provenance_rows"]=weak
        require(odds["archiveUsedForCurrentOdds"] is False,"stale_odds_as_current")
        if odds["mode"]!="normal":warnings.append("odds_fallback")
        if v["tested"]<v["minimumMatches"]:warnings.append("insufficient_prospective_sample")
        metrics.update(archive_records=len(a),archive_settled=n,prospective_tested=v["tested"],prospective_target=v["minimumMatches"])
    except (KeyError,TypeError,ValueError,AttributeError,IndexError,OverflowError) as exc:
        errors.append("invalid_schema:"+type(exc).__name__)
    return dict(version="1.0",updatedAt=now.isoformat(),status="FAIL" if errors else "WARN" if warnings else "PASS",errors=sorted(set(errors)),warnings=sorted(set(warnings)),metrics=metrics,mode="research_only")
def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--check-age",action="store_true")
    parser.add_argument("--output",default="/tmp/reliability-report.json")
    args=parser.parse_args()
    try:
        data={k:json.loads(Path(k+".json").read_text(encoding="utf-8")) for k in FILES}
        report=audit(data,check_age=args.check_age)
    except (OSError,ValueError) as exc:
        report=dict(status="FAIL",errors=["read:"+type(exc).__name__],warnings=[],metrics={})
    Path(args.output).write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(report,ensure_ascii=False,indent=2))
    if report["status"]=="FAIL":raise SystemExit(1)
if __name__=="__main__":main()
