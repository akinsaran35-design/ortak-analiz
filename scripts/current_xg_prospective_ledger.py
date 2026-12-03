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

def summary(ledger):
    records=validate_ledger(ledger)
    done=[r for r in records.values() if r["result"] is not None]
    totals={m:dict.fromkeys(MARKETS,0.) for m in MODELS}
    for r in done:
        h,a=r["result"];actual=dict(over15=h+a>=2,over25=h+a>=3,btts=h>0 and a>0)
        for m in MODELS:
            for k in MARKETS:totals[m][k]+=(r["probabilities"][m][k]-int(actual[k]))**2
    n=len(done)
    return dict(mode=ledger["mode"],recorded=len(records),settled=n,pending=len(records)-n,identicalEvaluationCohort=True,
        models={m:{k:v/n if n else None for k,v in t.items()} for m,t in totals.items()},
        productionEnabled=False,automaticApproval=False,upstreamRightsVerified=False)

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
    settled=settle(ledger,load_verified(args.root,now),now)
    out=summary(ledger)
    p.write_text(json.dumps(ledger,allow_nan=False,separators=(",",":"))+"\n")
    Path(args.summary).write_text(json.dumps(out,allow_nan=False)+"\n")
    print("XG_PROSPECTIVE_SUMMARY",json.dumps(dict(out,added=added,newlySettled=settled)))
