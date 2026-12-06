"""Frozen V4 calibration challenger; read-only prospective comparison."""
import json, math
from datetime import datetime
from pathlib import Path

# Fixed parameters from V4 research artifact, frozen after its training run.
FROZEN_AT = datetime.fromisoformat("2026-12-06T13:28:22+00:00")
INTERCEPT = 0.2702480112710372
SLOPE = 0.9468778723739282

def stamp(s):
    d=datetime.fromisoformat(s.replace("Z","+00:00"))
    if d.tzinfo is None: raise ValueError("timezone required")
    return d

def adjust(p):
    p=max(0.00001,min(0.99999,p))
    return 1/(1+math.exp(-(INTERCEPT+SLOPE*math.log(p/(1-p)))))

def compare(records):
    pairs=[];seen=set()
    for r in records.values():
        try:
            f,t=r["fixtureEvidence"],r["forecastTiming"]
            start,end=stamp(t["generationStartedAt"]),stamp(t["generationCompletedAt"])
            recorded,kickoff,settled=map(stamp,(r["recordedAt"],f["kickoff"],r["settledAt"]))
            if not FROZEN_AT<start<=end<=recorded<kickoff<=settled:continue
            if stamp(f["observedAt"])>recorded:continue
            if not t["historyThrough"]<t["historyCutoffExclusive"]<r["date"]:continue
            if r["modelVersion"]!="1.6":continue
            hosts={s.split("/")[2] for s in r["resultSources"] if isinstance(s,str) and s.startswith("https://") and len(s.split("/"))>2}
            if len(hosts)<2:continue
            h,a=r["result"]
            if any(type(x) is not int or x<0 for x in (h,a)):continue
            p=r["markets"]["1.5 Üst"]/100
            if not math.isfinite(p) or not 0<=p<=1:continue
            k=(r["league"],str(f["eventId"]))
            if not all(k) or k in seen:continue
            seen.add(k)
            pairs.append((p,adjust(p),int(h+a>=2)))
        except (KeyError,TypeError,ValueError,AttributeError,OverflowError):continue
    def metrics(i):
        if not pairs:return None
        return dict(brier=sum((x[i]-x[2])**2 for x in pairs)/len(pairs),
            logLoss=-sum(x[2]*math.log(max(1e-6,x[i]))+(1-x[2])*math.log(max(1e-6,1-x[i])) for x in pairs)/len(pairs))
    return dict(mode="research_only",productionApproved=False,frozenAt=FROZEN_AT.isoformat(),market="1.5 Üst",eligible=len(pairs),minimumReview=100,raw=metrics(0),challenger=metrics(1))

if __name__=="__main__":
    root=Path(__file__).resolve().parent.parent
    print(json.dumps(compare(json.loads((root/"prediction_archive.json").read_text(encoding="utf-8"))),ensure_ascii=False,indent=2))
