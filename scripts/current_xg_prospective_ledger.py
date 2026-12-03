"""Append-only isolated xG evaluation. Persist derived forecasts, never upstream rows."""
import hashlib,json,math
from collections import Counter
from datetime import datetime,date,timedelta
from pathlib import Path
from urllib.parse import urlparse
from prospective_capture_window import identity
from results_source_pilot import TR
from verified_results import load_verified

MODELS=("goals_only","prior_xg","fixed_blend")
MARKETS=("over15","over25","btts")
PAIRED_MODELS=("archived_daily",*MODELS)
def match_key(league,day,home,away):
    return hashlib.sha256(json.dumps(identity(league,day,home,away),ensure_ascii=False,separators=(",",":")).encode()).hexdigest()

def empty():
    return dict(version=1,mode="isolated_xg_prospective_research",records={},productionEnabled=False)

def validate_ledger(ledger):
    if ledger.get("version")!=1 or ledger.get("mode")!="isolated_xg_prospective_research" or ledger.get("productionEnabled") is not False or not isinstance(ledger.get("records"),dict):
        raise ValueError("ledger schema")
    return ledger["records"]

def capture(ledger,report,now):
    records=validate_ledger(ledger)
    if now.tzinfo is None or report.get("mode")!="isolated_shadow_preview" or report.get("productionEnabled") is not False or report.get("productionModelValidated") is not False:raise ValueError("preview schema")
    now=now.astimezone(TR)
    started=datetime.fromisoformat(report["updatedAt"])
    finished=datetime.fromisoformat(report["completedAt"])
    if started.tzinfo is None or finished.tzinfo is None or not started<=finished<=now or now-started>timedelta(minutes=30):raise ValueError("stale capture")
    candidates=[]
    for p in report["previews"]:
        try:
            kickoff=datetime.fromisoformat(p["kickoff"]);captured=datetime.fromisoformat(p["capturedAt"]);day=date.fromisoformat(p["date"])
            if kickoff.tzinfo is None or captured.tzinfo is None or captured!=started or not now<kickoff or not now.date()<day<=now.date()+timedelta(days=3) or kickoff.astimezone(TR).date()!=day:continue
            k=match_key(p["league"],p["date"],p["home"],p["away"])
            probs={m:{v:p["models"][m]["probabilities"][v] for v in MARKETS} for m in MODELS}
            if any(type(x) not in (int,float) or not math.isfinite(x) or not 0<=x<=1 for model in probs.values() for x in model.values()):continue
            candidates.append((k,dict(date=p["date"],league=p["league"],kickoff=kickoff.isoformat(),recordedAt=now.isoformat(),probabilities=probs,result=None)))
        except (KeyError,TypeError,ValueError,AttributeError):continue
    counts=Counter(k for k,_ in candidates)
    added=0
    for k,v in candidates:
        if counts[k]!=1 or k in records:continue
        records[k]=v;added+=1
    return added

def paired_view(ledger):
    validate_ledger(ledger)
    records=ledger.setdefault("pairedRecords",{})
    if not isinstance(records,dict):raise ValueError("paired ledger schema")
    return dict(version=1,mode=ledger["mode"],records=records,productionEnabled=False)

def capture_pairs(ledger,report,now):
    """Freeze only read-only archive pairs validated before kickoff; never backfill."""
    records=paired_view(ledger)["records"]
    if now.tzinfo is None or report.get("mode")!="isolated_shadow_preview" or report.get("productionEnabled") is not False or report.get("productionModelValidated") is not False:raise ValueError("preview schema")
    now=now.astimezone(TR)
    started=datetime.fromisoformat(report["updatedAt"]);finished=datetime.fromisoformat(report["completedAt"])
    if started.tzinfo is None or finished.tzinfo is None or not started<=finished<=now or now-started>timedelta(minutes=30):raise ValueError("stale capture")
    comparison=report.get("archivedBaselineComparison",{})
    if comparison.get("mode")!="read_only_same_fixture_candidates" or comparison.get("productionEnabled") is not False or comparison.get("sameCaptureDayRequired") is not True:return 0
    previews={}
    duplicate=set()
    for p in report["previews"]:
        try:
            k=match_key(p["league"],p["date"],p["home"],p["away"])
            if k in previews:duplicate.add(k)
            previews[k]=p
        except (KeyError,TypeError,ValueError,AttributeError):continue
    candidates=[]
    for p in comparison["pairs"]:
        try:
            k=match_key(p["league"],p["date"],p["home"],p["away"])
            if k in duplicate or k not in previews or p.get("result") is not None:continue
            q=previews[k]
            kickoff,baseline,shadow,paired=(datetime.fromisoformat(p[v]) for v in ("kickoff","baselineRecordedAt","shadowCapturedAt","recordedAt"))
            if any(t.tzinfo is None for t in (kickoff,baseline,shadow,paired)):continue
            day=date.fromisoformat(p["date"])
            if not (started==shadow==datetime.fromisoformat(q["capturedAt"]) and kickoff==datetime.fromisoformat(q["kickoff"]) and str(p["eventId"])==str(q["eventId"]) and str(p["eventId"]).strip() and shadow<=paired<=now<kickoff and baseline<=paired and baseline.astimezone(TR).date()==shadow.astimezone(TR).date()==now.date() and now.date()<day<=now.date()+timedelta(days=3) and kickoff.astimezone(TR).date()==day):continue
            probs={m:{v:p["models"][m][v] for v in MARKETS} for m in PAIRED_MODELS}
            if any(type(x) not in (int,float) or not math.isfinite(x) or not 0<=x<=1 for model in probs.values() for x in model.values()):continue
            if any(v["over25"]>v["over15"] for v in probs.values()):continue
            if any(probs[m][v]!=q["models"][m]["probabilities"][v] for m in MODELS for v in MARKETS):continue
            candidates.append((k,dict(date=p["date"],league=p["league"],kickoff=kickoff.isoformat(),recordedAt=now.isoformat(),baselineRecordedAt=baseline.isoformat(),shadowCapturedAt=shadow.isoformat(),probabilities=probs,result=None)))
        except (KeyError,TypeError,ValueError,AttributeError):continue
    counts=Counter(k for k,_ in candidates)
    added=0
    for k,v in candidates:
        if counts[k]!=1 or k in records:continue
        records[k]=v;added+=1
    return added

def settle(ledger,rows,now):
    records=validate_ledger(ledger)
    now=now.astimezone(TR)
    found={};conflicts=set()
    for r in rows:
        try:
            k=match_key(r["league"],r["date"],r["home"],r["away"])
            score=r["result"];sources=r["sources"]
            if date.fromisoformat(r["date"])>=now.date() or not isinstance(score,list) or len(score)!=2 or any(type(v) is not int or v<0 for v in score):continue
            if not isinstance(sources,list) or any(not isinstance(s,str) or not s.startswith("https://") or not urlparse(s).hostname for s in sources):continue
            if len({urlparse(s).hostname for s in sources})<2:continue
            if k in found and found[k]!=score:conflicts.add(k)
            found[k]=score
        except (KeyError,TypeError,ValueError,AttributeError):continue
    settled=0
    for k,r in records.items():
        if r["result"] is not None or k in conflicts or k not in found:continue
        recorded=datetime.fromisoformat(r["recordedAt"]);kickoff=datetime.fromisoformat(r["kickoff"])
        day=date.fromisoformat(r["date"])
        if recorded.tzinfo is None or kickoff.tzinfo is None or not recorded<kickoff<now or recorded.astimezone(TR).date()>=day or kickoff.astimezone(TR).date()!=day:continue
        r["result"]=found[k];r["settledAt"]=now.isoformat();settled+=1
    return settled

def summary(ledger,models=MODELS):
    records=validate_ledger(ledger)
    done=[r for r in records.values() if r["result"] is not None]
    totals={m:dict.fromkeys(MARKETS,0.) for m in models}
    for r in done:
        h,a=r["result"];actual=dict(over15=h+a>=2,over25=h+a>=3,btts=h>0 and a>0)
        for m in models:
            for k in MARKETS:totals[m][k]+=(r["probabilities"][m][k]-int(actual[k]))**2
    n=len(done)
    return dict(mode=ledger["mode"],recorded=len(records),settled=n,pending=len(records)-n,identicalEvaluationCohort=True,
        models={m:{k:v/n if n else None for k,v in t.items()} for m,t in totals.items()},
        productionEnabled=False,automaticApproval=False,upstreamRightsVerified=False)

def paired_evidence(ledger):
    """Date-block paired Brier improvement vs the actual archived model.
    Descriptive research, not an automatic release gate or proof of calibration.
    """
    from collections import defaultdict
    import random
    done=[r for r in validate_ledger(ledger).values() if r["result"] is not None]
    n=len(done);min_matches=100;min_days=20;draws=2048
    output=dict(settled=n,minimumSettledForReview=min_matches,minimumDateBlocksForReview=min_days,
        bootstrapDraws=draws,baseline="archived_daily",productionEnabled=False,automaticApproval=False,
        independentFutureValidationRequired=True,markets={})
    for k in MARKETS:
        buckets={m:defaultdict(lambda:[0.,0]) for m in MODELS}
        scores={m:dict(correct=0,positive=0,positiveCorrect=0) for m in PAIRED_MODELS}
        for r in done:
            h,a=r["result"]
            actual=int({"over15":h+a>=2,"over25":h+a>=3,"btts":h>0 and a>0}[k])
            base=r["probabilities"]["archived_daily"][k]
            for m in PAIRED_MODELS:
                p=r["probabilities"][m][k]
                predicted=p>=.5
                s=scores[m];s["correct"]+=int(predicted==actual);s["positive"]+=int(predicted);s["positiveCorrect"]+=int(predicted and actual)
                if m in MODELS:
                    block=buckets[m][r["date"]];block[0]+=(base-actual)**2-(p-actual)**2;block[1]+=1
        blocks=len({r["date"] for r in done})
        result=dict(settled=n,dateBlocks=blocks,reviewSampleSufficient=n>=min_matches and blocks>=min_days,
            models={m:dict(classificationAccuracy=s["correct"]/n if n else None,positiveCount=s["positive"],
                positiveHitRate=s["positiveCorrect"]/s["positive"] if s["positive"] else None) for m,s in scores.items()},
            comparisons={})
        for m in MODELS:
            seq=[v for _,v in sorted(buckets[m].items())]
            improvement=sum(v[0] for v in seq)/n if n else None
            interval=None
            if result["reviewSampleSufficient"]:
                rng=random.Random(583)
                boot=[]
                for _ in range(draws):
                    sample=rng.choices(seq,k=len(seq))
                    boot.append(sum(x[0] for x in sample)/sum(x[1] for x in sample))
                boot.sort();interval=[boot[int(.025*(draws-1))],boot[int(.975*(draws-1))]]
            status="insufficient_sample" if interval is None else ("positive_interval_research" if interval[0]>0 else "negative_interval_research" if interval[1]<0 else "inconclusive")
            result["comparisons"][m]=dict(meanBrierImprovement=improvement,interval95=interval,status=status)
        output["markets"][k]=result
    return output

if __name__=="__main__":
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument("--preview",required=True);parser.add_argument("--ledger",required=True)
    parser.add_argument("--root",default=".");parser.add_argument("--summary",required=True)
    parser.add_argument("--bootstrap",action="store_true")
    args=parser.parse_args()
    p=Path(args.ledger)
    if p.exists():ledger=json.loads(p.read_text())
    elif args.bootstrap:ledger=empty()
    else:raise ValueError("previous ledger missing")
    now=datetime.now(TR)
    report=json.loads(Path(args.preview).read_text())
    added=capture(ledger,report,now)
    paired_added=capture_pairs(ledger,report,now)
    verified=list(load_verified(args.root,now))
    settled=settle(ledger,verified,now)
    paired_settled=settle(paired_view(ledger),verified,now)
    out=summary(ledger)
    out["archivedBaselineComparison"]=dict(summary(paired_view(ledger),PAIRED_MODELS),added=paired_added,newlySettled=paired_settled,sameCaptureDayRequired=True,sameSourceDataEstablished=False)
    out["pairedEvidence"]=paired_evidence(paired_view(ledger))
    p.write_text(json.dumps(ledger,allow_nan=False,separators=(",",":"))+"\n")
    Path(args.summary).write_text(json.dumps(out,allow_nan=False)+"\n")
    print("XG_PROSPECTIVE_SUMMARY",json.dumps(dict(out,added=added,newlySettled=settled)))
