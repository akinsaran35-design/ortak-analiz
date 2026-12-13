"""Research feature snapshots from existing live-data reports; no predictions."""
import json,re
from datetime import datetime,timezone
from pathlib import Path
from collections import Counter
from live_multivariate_features import features

def stamp(s):
    t=datetime.fromisoformat(s.replace("Z","+00:00"))
    if t.tzinfo is None:raise ValueError("timezone")
    return t

def capture(q,w,now):
    if q.get("mode")!="live_analysis_quality_only" or q.get("version")!="5.15" or q.get("predictionsEnabled") is not False:raise ValueError("observation scope")
    if w.get("mode")!="observed_deltas_only" or w.get("version")!="5.29" or w.get("predictionsEnabled") is not False:raise ValueError("window scope")
    captured_at=now
    observed_at=stamp(q["updatedAt"])
    age=(captured_at-observed_at).total_seconds()
    if not 0<=age<=86400:
        return {"mode":"research_only","productionApproved":False,"predictionsEnabled":False,"sourceTimestampVerified":False,"updatedAt":captured_at.isoformat(),"sourceUpdatedAt":q["updatedAt"],"rows":[],"skipped":{"report_outside_capture_window":1}}
    # Retrospective feature extraction, not a new live prediction.
    now=observed_at
    matched=w.get("sourceUpdatedAt")==q["updatedAt"] and 0<=(stamp(w["updatedAt"])-observed_at).total_seconds()<=120 and stamp(w["updatedAt"])<=captured_at
    key=lambda r:(r["league"],r["eventId"],r["kickoff"],r["receivedAt"])
    windows={}
    if matched:
        counts=Counter(key(r) for r in w["rows"])
        windows={key(r):r for r in w["rows"] if counts[key(r)]==1}
    counts=Counter((r.get("league"),r.get("eventId")) for r in q["rows"])
    out=[]; skipped=Counter()
    for r in q["rows"]:
        try:
            if counts[r.get("league"),r.get("eventId")]!=1 or r["quality"]!="observation_ready":raise ValueError("observation")
            t=stamp(r["receivedAt"])
            if not stamp(r["kickoff"])<=t<=stamp(q["updatedAt"]) or not 0<=(now-t).total_seconds()<=120:raise ValueError("time")
            o=r["observation"]
            m=re.fullmatch(r"([0-9]{1,2})['′]",o["clock"])
            added=re.fullmatch(r"45['′]?\+([1-9][0-9]?)['′]",o["clock"])
            status=o["status"]
            if o["state"]!="in" or status not in ("STATUS_FIRST_HALF","STATUS_SECOND_HALF","STATUS_IN_PROGRESS","STATUS_HALFTIME"):raise ValueError("clock")
            if added and status in ("STATUS_FIRST_HALF","STATUS_HALFTIME") and int(added.group(1))<=20:
                minute=45
                first_half_added=int(added.group(1))
            elif m:
                minute=int(m.group(1))
                first_half_added=0
            else:raise ValueError("clock")
            if status=="STATUS_HALFTIME" and minute!=45:raise ValueError("halftime clock")
            if o["status"]=="STATUS_FIRST_HALF" and minute>45 or o["status"]=="STATUS_SECOND_HALF" and minute<45:raise ValueError("period")
            win={}
            wr=windows.get(key(r),{})
            if not first_half_added and status!="STATUS_HALFTIME" and wr.get("minute")==minute and wr.get("home")==r["home"] and wr.get("away")==r["away"]:
                for k,v in wr.get("windows",{}).items():
                    if k not in ("5","10","15"):continue
                    n=int(k)
                    if v["targetMinutes"]==n and v["observedMatchMinutes"]==n and v["toMinute"]==minute and v["fromMinute"]==minute-n and abs(v["receiptGapSeconds"]-n*60)<=90:
                        win[k]={"elapsedMinutes":n,**{x:v["changes"][x] for x in ("shots","shotsOnTarget","corners")}}
            f=features(minute,o["score"],o["metrics"],windows=win)
            f["observedClock"]=o["clock"]
            f["observedStatus"]=status
            f["firstHalfAddedMinutes"]=first_half_added
            out.append({**{k:r[k] for k in ("league","eventId","home","away","kickoff","receivedAt")},"features":f})
        except (ValueError,KeyError,TypeError,AttributeError) as e:skipped[str(e)]+=1
    return {"mode":"research_only","productionApproved":False,"predictionsEnabled":False,"sourceTimestampVerified":False,"updatedAt":captured_at.isoformat(),"retrospectiveCapture":age>120,"sourceAgeSeconds":age,"sourceUpdatedAt":q["updatedAt"],"rows":out,"skipped":dict(skipped)}

if __name__=="__main__":
    import sys
    root=Path(sys.argv[1] if len(sys.argv)>1 else ".")
    q=json.loads((root/"live_analysis_quality.json").read_text())
    w=json.loads((root/"live_observation_windows.json").read_text())
    print(json.dumps(capture(q,w,datetime.now(timezone.utc)),ensure_ascii=False,indent=2))
