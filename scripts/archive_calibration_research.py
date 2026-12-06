"""Read-only chronological calibration research; never alters production forecasts."""
import json, math
from collections import Counter
from datetime import datetime, date
from pathlib import Path
from urllib.parse import urlsplit

MARKETS = ("1.5 Üst", "2.5 Üst", "KG Var")
MIN_TRAIN, MIN_TEST = 200, 100

def stamp(value):
    t = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if t.tzinfo is None: raise ValueError("naive timestamp")
    return t

def eligible(records):
    out, rejected, seen = [], Counter(), set()
    for r in records.values():
        try:
            h,a = r["result"]
            if any(type(x) is not int or x < 0 for x in (h,a)): raise ValueError("score")
            f, t = r["fixtureEvidence"], r["forecastTiming"]
            kickoff, recorded = stamp(f["kickoff"]), stamp(r["recordedAt"])
            start, end = stamp(t["generationStartedAt"]), stamp(t["generationCompletedAt"])
            observed, settled = stamp(f["observedAt"]), stamp(r["settledAt"])
            if not start <= end <= recorded < kickoff <= settled or not observed <= recorded: raise ValueError("timing")
            if not date.fromisoformat(t["historyThrough"]) < date.fromisoformat(t["historyCutoffExclusive"]) < date.fromisoformat(r["date"]): raise ValueError("history cutoff")
            hosts = {urlsplit(s).hostname for s in r["resultSources"] if isinstance(s,str) and urlsplit(s).scheme == "https"}
            if len(hosts - {None}) < 2: raise ValueError("sources")
            if r["modelVersion"] != "1.6": raise ValueError("model version")
            p = [r["markets"][m]/100 for m in MARKETS]
            if any(not math.isfinite(x) or not 0 <= x <= 1 for x in p): raise ValueError("probability")
            identity = (r["league"], str(f["eventId"]))
            if not all(identity) or identity in seen: raise ValueError("identity")
            seen.add(identity)
            out.append((kickoff, p, [int(h+a>=2),int(h+a>=3),int(h>0 and a>0)]))
        except (KeyError, TypeError, ValueError, AttributeError, OverflowError):
            rejected["missing_or_invalid_evidence"] += 1
    return sorted(out,key=lambda x:x[0]), dict(rejected)

def logit(p):
    p=max(0.0001,min(0.9999,p))
    return math.log(p/(1-p))

def sigmoid(x):
    return 1/(1+math.exp(-max(-40,min(40,x))))

def fit(pairs):
    # Regularized logistic recalibration, trained exclusively on earlier matches.
    a,b=0.,1.
    for _ in range(1500):
        residual=[(sigmoid(a+b*logit(p))-y,logit(p)) for p,y in pairs]
        a-=0.03*(sum(e for e,x in residual)/len(pairs)+0.01*a)
        b-=0.03*(sum(e*x for e,x in residual)/len(pairs)+0.01*(b-1))
    return a,b

def brier(pairs):
    return sum((p-y)**2 for p,y in pairs)/len(pairs)

def evaluate(records):
    rows,rejected=eligible(records)
    result={"mode":"research_only","eligible":len(rows),"rejected":rejected,"minimumTrain":MIN_TRAIN,"minimumTest":MIN_TEST,"productionApproved":False}
    if len(rows)<MIN_TRAIN+MIN_TEST:
        return dict(result,status="insufficient_sample")
    split=rows[int(len(rows)*2/3)][0]
    train=[r for r in rows if r[0]<split]
    test=[r for r in rows if r[0]>=split]
    if len(train)<MIN_TRAIN or len(test)<MIN_TEST:
        return dict(result,status="insufficient_chronological_split")
    result.update(status="evaluated",train=len(train),test=len(test),markets={})
    for i,m in enumerate(MARKETS):
        t=[(p[i],y[i]) for _,p,y in train]
        v=[(p[i],y[i]) for _,p,y in test]
        if len({y for _,y in t})<2 or len({y for _,y in v})<2:
            result["markets"][m]={"status":"insufficient_outcome_variation"}
            continue
        a,b=fit(t)
        raw=brier(v)
        adjusted=brier([(sigmoid(a+b*logit(p)),y) for p,y in v])
        result["markets"][m]={"intercept":a,"slope":b,"rawBrier":raw,"calibratedBrier":adjusted,"improved":adjusted<raw}
    return result

if __name__=="__main__":
    root=Path(__file__).resolve().parent.parent
    print(json.dumps(evaluate(json.loads((root/"prediction_archive.json").read_text(encoding="utf-8"))),ensure_ascii=False,indent=2))
