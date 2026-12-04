"""Apply corroborated results only to existing, strictly pre-match records."""
import json
from datetime import date,datetime,timedelta
from urllib.parse import urlparse
from pathlib import Path
from collections import Counter
from prospective_capture_window import identity

def canonical_id(day,league,home,away):
    return identity(league,day,home,away)

def record_id(record,league_codes):
    if league_codes is None:league,h,a=record["league"],record["home"],record["away"]
    else:league=league_codes.get(record["league"]);h,a=record["match"].split(" – ")
    return canonical_id(record["date"],league,h,a)

def load_verified(root,now=None,include_today=False):
    p=Path(root)/"verified_results.json"
    data=json.loads(p.read_text(encoding="utf-8")) if p.exists() else {"records":[]}
    rows=data["records"]
    if not isinstance(rows,list): raise ValueError("verified result records")
    # Same-day authorization is created only by the fresh automated feed, never manual rows.
    rows=[{k:v for k,v in row.items() if k!="sameDayFinalObservedAt"} if isinstance(row,dict) else row for row in rows]
    auto=Path(root)/"results_source_pilot.json"
    if now is not None and auto.exists():
        from automatic_results import verified_rows
        rows=rows+verified_rows(json.loads(auto.read_text(encoding="utf-8")),now)
    multi=Path(root)/"multi_league_results.json"
    if now is not None and multi.exists():
        from multi_league_results import verified_rows as multi_verified_rows
        report=json.loads(multi.read_text(encoding="utf-8"))
        rows=rows+multi_verified_rows(report,now,include_today=include_today)
        from multi_league_results import APPROVED,source_urls
        blocked=set()
        if report.get("version") in ("4.69","4.70") and timedelta(0)<=now-datetime.fromisoformat(report["updatedAt"])<=timedelta(minutes=30):
            groups=list(report["groups"])
            if include_today and report.get("observationDate")==now.date().isoformat():
                groups+=report.get("todayObservations",[])
            for g in groups:
                code,day=g["league"],g["date"]
                if code not in APPROVED or g["sources"]!=list(source_urls(code,day)): continue
                for item in g["rows"]:
                    if item["date"]==day and item["status"] in ("conflict","archive_conflict","ambiguous"):
                        try:blocked.add(canonical_id(day,code,item["home"],item["away"]))
                        except (KeyError,ValueError,TypeError):continue
        allowed=[]
        for row in rows:
            try:
                if canonical_id(row["date"],row["league"],row["home"],row["away"]) not in blocked:allowed.append(row)
            except (KeyError,ValueError,TypeError):continue
        rows=allowed
    return rows

def settle_verified(records,rows,now,league_codes=None,allow_today=False):
    today=now.date()
    found={}
    conflicts=set()
    for row in rows:
        try:
            ident=canonical_id(row["date"],row["league"],row["home"],row["away"])
            day=date.fromisoformat(row["date"])
            if day>today:continue
            if day==today:
                if not allow_today:continue
                observed=datetime.fromisoformat(row["sameDayFinalObservedAt"])
                if observed.tzinfo is None or observed.astimezone(now.tzinfo).date()!=today or not timedelta(0)<=now-observed<=timedelta(minutes=30):continue
                from multi_league_results import source_urls
                if source_urls(row["league"],row["date"])[1] not in row["sources"]:continue
            result=row["result"]
            sources=row["sources"]
            if not isinstance(result,list) or len(result)!=2 or not all(type(x) is int and x>=0 for x in result): continue
            if not isinstance(sources,list) or not all(isinstance(s,str) and s.startswith("https://") and urlparse(s).hostname for s in sources): continue
            if len({urlparse(s).hostname for s in sources})<2: continue
            if ident in found and found[ident]["result"]!=result: conflicts.add(ident)
            found[ident]=row
        except (ValueError,TypeError,KeyError,AttributeError): continue
    counts=Counter()
    for record in records.values():
        try:counts[record_id(record,league_codes)]+=1
        except (ValueError,TypeError,KeyError,AttributeError):continue
    settled=0
    for record in records.values():
        try:
            ident=record_id(record,league_codes)
            if counts[ident]!=1:continue
            if ident in conflicts or ident not in found or record["result"] is not None: continue
            recorded=datetime.fromisoformat(record["recordedAt"])
            if recorded.tzinfo is None or recorded>now or recorded.astimezone(now.tzinfo).date()>=date.fromisoformat(record["date"]): continue
            row=found[ident]
            if date.fromisoformat(record["date"])==today:
                # Legacy records without a pre-match kickoff observation wait for next-day review.
                ev=record["fixtureEvidence"]
                kickoff=datetime.fromisoformat(ev["kickoff"])
                observed=datetime.fromisoformat(ev["observedAt"])
                final_seen=datetime.fromisoformat(row["sameDayFinalObservedAt"])
                if ev["source"]!="ESPN" or not str(ev["eventId"]).isdigit():continue
                if kickoff.tzinfo is None or observed.tzinfo is None or not observed<=recorded<kickoff:continue
                if kickoff.astimezone(now.tzinfo).date()!=today or kickoff+timedelta(minutes=90)>final_seen:continue
            record["result"]=list(row["result"])
            record["settledAt"]=now.isoformat()
            record["resultSources"]=list(row["sources"])
            settled+=1
        except (ValueError,TypeError,KeyError,AttributeError): continue
    return settled
