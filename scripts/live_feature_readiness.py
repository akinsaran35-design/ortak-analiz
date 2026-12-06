"""Read-only readiness report; no training or production approval."""
import json
from collections import Counter,defaultdict
from datetime import datetime
from zoneinfo import ZoneInfo
from pathlib import Path
from urllib.parse import urlparse
from verified_results import load_verified,canonical_id
from prospective_capture_window import SPORTS
TR=ZoneInfo("Europe/Istanbul")

def report(archive,results,now):
    if archive.get("mode")!="research_only" or archive.get("productionApproved") is not False:raise ValueError("scope")
    scores=defaultdict(set)
    for r in results:
        try:
            if r["date"]>=now.date().isoformat():continue
            s=r["result"]
            if not isinstance(s,list) or len(s)!=2 or not all(type(v) is int and v>=0 for v in s):continue
            hosts={urlparse(u).hostname for u in r["sources"] if isinstance(u,str) and u.startswith("https://")}
            if len(hosts-{None})<2:continue
            scores[canonical_id(r["date"],r["league"],r["home"],r["away"])].add(tuple(s))
        except (ValueError,TypeError,KeyError,AttributeError):continue
    events=defaultdict(list); rejected=Counter(); coverage=Counter(); unsupported=Counter(); unsupported_events=set()
    for r in archive["records"].values():
        try:
            k=datetime.fromisoformat(r["kickoff"]); t=datetime.fromisoformat(r["receivedAt"])
            if k.tzinfo is None or t.tzinfo is None or not k<=t<=now:raise ValueError("time")
            f=r["features"]
            if r["league"] not in SPORTS:
                unsupported[r["league"]]+=1
                unsupported_events.add((r["league"],r["eventId"],r["kickoff"]))
                continue
            ident=canonical_id(k.astimezone(TR).date().isoformat(),r["league"],r["home"],r["away"])
            events[ident].append(r)
            for field in ("xg","prematchExpectedGoals","possession"):
                if f.get(field) is not None:coverage[field]+=1
            for n in ("5","10","15"):
                if f.get("windows",{}).get(n) is not None:coverage["window"+n]+=1
        except (ValueError,TypeError,KeyError,AttributeError):rejected["invalid_or_unsupported_identity"]+=1
    labeled=0; days=set(); pending=0; conflicts=0
    for ident,rs in events.items():
        if len({r["eventId"] for r in rs})!=1 or len(scores[ident])>1:
            conflicts+=1;continue
        if len(scores[ident])!=1:
            pending+=1;continue
        final=next(iter(scores[ident]))
        if any(any(a>b for a,b in zip(r["features"]["score"],final)) for r in rs):
            conflicts+=1;continue
        labeled+=1;days.add(ident[1])
    return {"mode":"research_only","productionApproved":False,"updatedAt":now.isoformat(),"observations":len(archive["records"]),"uniqueEvents":len(events),"labeledEvents":labeled,"pendingEvents":pending,"conflicts":conflicts,"labeledDays":len(days),"minimumReviewEvents":300,"minimumReviewDays":30,"coverage":dict(coverage),"rejected":dict(rejected),"unsupportedLeagueObservations":dict(unsupported),"unsupportedLeagueEvents":len(unsupported_events),"trainingReady":labeled>=300 and len(days)>=30}

if __name__=="__main__":
    now=datetime.now(TR)
    archive=json.loads(Path("live_feature_archive.json").read_text())
    print(json.dumps(report(archive,load_verified(".",now),now),ensure_ascii=False,indent=2))
