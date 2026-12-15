import json
import urllib.request
from datetime import datetime, timedelta, timezone, date
from pathlib import Path

root = Path(__file__).resolve().parent.parent
now = datetime.now(timezone(timedelta(hours=3)))
today = now.date()
daily = json.loads((root/"daily.json").read_text(encoding="utf-8"))
archive = root/"prediction_archive.json"
records = json.loads(archive.read_text(encoding="utf-8")) if archive.exists() else {}
from fixture_schema import matches_in, final_score
from league_config import FIXTURE_CODES as leagues
markets = ["1.5 Üst","2.5 Üst","KG Var"]
def key(d,l,m):
    return json.dumps([d,l,m],ensure_ascii=False)
def forecast_timing(report,candidate,recorded):
    """New captures only; date cutoff is not proof of identical source data."""
    try:
        if report.get("forecastTimingVersion")!="6.82":return None
        start=datetime.fromisoformat(report["updatedAt"])
        end=datetime.fromisoformat(report["generationCompletedAt"])
        cutoff=date.fromisoformat(report["historyCutoffExclusive"])
        latest=date.fromisoformat(candidate["historyThrough"])
        fixture=date.fromisoformat(candidate["date"])
        if start.tzinfo is None or end.tzinfo is None:return None
        if not start<=end<=recorded:return None
        if not latest<cutoff<fixture or cutoff!=start.astimezone(recorded.tzinfo).date() or cutoff!=end.astimezone(recorded.tzinfo).date():return None
        return dict(version="6.82",generationStartedAt=report["updatedAt"],generationCompletedAt=report["generationCompletedAt"],
            historyCutoffExclusive=cutoff.isoformat(),historyThrough=latest.isoformat(),sameSourceDataEstablished=False)
    except (KeyError,TypeError,ValueError,AttributeError):return None
from exact_score_audit import capture as capture_score, summarize as score_summary
from calendar_duplicate_guard import load_guard
blocked=load_guard(root,records,"performance",now)
calendar_duplicate_prevented=0
from performance_capture_guard import index,canonical_blocked,capture_status,record_identity,event_identity,audit
identities,events,_=index(records)
blocked_keys=canonical_blocked(blocked)
canonical_duplicate_prevented=0
from archive_fixture_gate import load as load_fixture_gate,evidence as fixture_evidence
fixture_index=load_fixture_gate(root,now,daily.get('updatedAt'))
fixture_unverified=0
# Future dates must match independently observed scheduled kickoff.
for c in ([] if "--settle-only" in __import__("sys").argv else daily.get("candidates",[])):
    if c["date"] <= today.isoformat() or c["league"] not in leagues:
        continue
    k = key(c["date"],c["league"],c["match"])
    if k in records:continue
    try:ev=fixture_evidence(fixture_index,leagues[c["league"]],*c["match"].split(" – "),c["date"])
    except (ValueError,TypeError,KeyError):ev=None
    status=capture_status(c,ev,identities,events,blocked_keys)
    if status!="eligible":
        if status=="calendar_blocked":calendar_duplicate_prevented+=1
        elif status in ("already_recorded","event_already_recorded"):canonical_duplicate_prevented+=1
        else:fixture_unverified+=1
        continue
    if all(type(c["markets"].get(m)) in (int,float) and 0<=c["markets"][m]<=100 for m in markets):
        records[k] = {"date":c["date"],"league":c["league"],"match":c["match"],
                      "recordedAt":now.isoformat(),"modelVersion":daily.get("version"),
                      "markets":c["markets"],"result":None,"fixtureEvidence":ev}
        identities[record_identity(c)]+=1
        events[event_identity(ev)]+=1
        score=capture_score(c)
        if score is not None:records[k]["scoreForecast"]=score
        timing=forecast_timing(daily,c,now)
        if timing is not None:records[k]["forecastTiming"]=timing
def team(x):
    return str(x.get("name") or x.get("code") or "").strip() if isinstance(x,dict) else str(x or "").strip()
errors = []
# No single-source settlement; use corroborated results only.
from verified_results import load_verified, settle_verified
try:
    verified_count = settle_verified(records, load_verified(root,now,include_today=True), now, leagues,allow_today=True)
except (OSError, ValueError, KeyError, TypeError) as exc:
    verified_count = 0
    errors.append(f"verified_results: {exc}")
def metrics(rows):
    settled = [r for r in rows if r["result"] is not None]
    out = {"recorded":len(rows),"settled":len(settled),"pending":len(rows)-len(settled),"markets":{}}
    for i,m in enumerate(markets):
        pairs = []
        for r in settled:
            h,a = r["result"]
            y = [h+a>=2,h+a>=3,h>0 and a>0][i]
            pairs.append((r["markets"][m]/100,int(y)))
        n=len(pairs)
        correct=sum((p>=0.5)==bool(y) for p,y in pairs)
        out["markets"][m]={"classification":{"threshold":0.5,"model":"archived_daily","descriptiveOnly":True,"tested":n,"correct":correct,"incorrect":n-correct},"tested":n,"brier":round(sum((p-y)**2 for p,y in pairs)/n,6) if n else None,"actualRate":round(100*sum(y for p,y in pairs)/n,2) if n else None}
    return out
rows=list(records.values())
def pending_date_status(rows,as_of):
    counts={"past":0,"today":0,"future":0,"invalidDate":0}
    for row in rows:
        if row["result"] is not None:continue
        try:
            d=date.fromisoformat(row["date"])
            counts["past" if d<as_of else "today" if d==as_of else "future"]+=1
        except (ValueError,TypeError,KeyError):counts["invalidDate"]+=1
    return counts

report={"version":"2.4","updatedAt":now.isoformat(),"method":"First recorded future-date candidates; new captures require observed scheduled kickoff; legacy records retain original evidence; scores require corroborated sources; no profit measurement.","errors":errors,"verifiedFallbackSettled":verified_count,"calendarDuplicatePrevented":calendar_duplicate_prevented,"fixtureUnverifiedExcluded":fixture_unverified,"canonicalDuplicatePrevented":canonical_duplicate_prevented,"archiveIdentityAudit":audit(records),"overall":metrics(rows),"exactScoreResearch":score_summary(rows),"leagues":{l:metrics([r for r in rows if r["league"]==l]) for l in leagues},"periods":{str(n):metrics([r for r in rows if r["date"] >= (today-timedelta(days=n)).isoformat() and r["date"]<=today.isoformat()]) for n in (30,90,365)}}
# Descriptive archive cohorts, not new predictions or independent samples.
team_groups={}
for row in rows:
    names=row["match"].split(" – ")
    if len(names)!=2 or not all(names) or names[0]==names[1]:continue
    for venue,name in zip(("home","away"),names):
        group=team_groups.setdefault((row["league"],name),{"home":[],"away":[]})
        group[venue].append(row)
report["teamVenueResearch"]={"version":"1","descriptiveOnly":True,"identity":"exact archived league and team label","minimumSettledForInterpretation":20,"teams":[{"league":league,"team":name,"home":metrics(group["home"]),"away":metrics(group["away"])} for (league,name),group in sorted(team_groups.items())]}
report["pendingDateStatus"]=pending_date_status(rows,today)
report["pendingDateStatusAsOf"]=today.isoformat()
def pending_evidence(rows,root,now):
    from collections import Counter, defaultdict
    from multi_league_results import archive_identity, observed_sources, APPROVED
    counts=Counter()
    details=[]
    lookup=defaultdict(list)
    try:
        source=json.loads((root/"multi_league_results.json").read_text())
        stamp=datetime.fromisoformat(source["updatedAt"])
        if source["version"]!="4.70" or not timedelta(0)<=now-stamp<=timedelta(minutes=30):
            raise ValueError("stale source")
        for g in source["groups"]:
            if g["league"] not in APPROVED:continue
            for x in g["rows"]:
                if x["date"]==g["date"]:
                    lookup[archive_identity(g["league"],x["date"],x["home"],x["away"])].append((g,x))
    except (OSError,ValueError,KeyError,TypeError,AttributeError):
        lookup.clear()
    for row in rows:
        if row["result"] is not None or row["date"]>=now.date().isoformat():continue
        try:
            code=leagues[row["league"]]
            h,a=row["match"].split(" – ")
            matches=lookup[archive_identity(code,row["date"],h,a)]
            if len(matches)!=1:
                reason="missingOrAmbiguousEvidence"
            else:
                g,x=matches[0]
                pairs=observed_sources(g,x)
                if x["status"] in ("conflict","archive_conflict","ambiguous") or len({tuple(s) for _,s in pairs})>1:reason="conflictOrAmbiguous"
                elif not pairs:reason="noObservedScore"
                elif len(pairs)==1:reason="singleSource"
                else:reason="multipleSourcesPendingGuard"
        except (KeyError,TypeError,ValueError,AttributeError):
            reason="missingOrAmbiguousEvidence"
        counts[reason]+=1
        details.append(dict(date=row["date"],league=row["league"],match=row["match"],reason=reason,
            fixtureEvidencePresent=isinstance(row.get("fixtureEvidence"),dict) and bool(row["fixtureEvidence"].get("eventId"))))
    return {"version":"1","descriptiveOnly":True,"counts":dict(counts),"settlementRulesChanged":False,
        "details":sorted(details,key=lambda x:(x["date"],x["league"],x["match"]))}
report["pendingEvidence"]=pending_evidence(rows,root,now)

# Diagnostic only: never settle or delete a legacy row using a nearby date.
def pending_calendar_duplicates(rows, today):
    from collections import defaultdict
    index=defaultdict(list)
    for row in rows:
        index[(row["league"],row["match"])].append(row)
    matches=[]
    for row in rows:
        if row["result"] is not None or row["date"]>=today.isoformat():continue
        try:
            old=date.fromisoformat(row["date"])
            nearby=[r for r in index[(row["league"],row["match"])]
                if r["date"]!=row["date"] and abs((date.fromisoformat(r["date"])-old).days)<=2]
            if len(nearby)!=1:continue
            other=nearby[0]
            ev=other.get("fixtureEvidence")
            if other["result"] is None or not isinstance(ev,dict) or not ev.get("eventId"):continue
            kickoff=datetime.fromisoformat(ev["kickoff"])
            observed=datetime.fromisoformat(ev["observedAt"])
            recorded=datetime.fromisoformat(other["recordedAt"])
            if not all(t.tzinfo is not None for t in (kickoff,observed,recorded)):continue
            if not observed<=recorded<kickoff or kickoff.astimezone(now.tzinfo).date().isoformat()!=other["date"]:continue
            matches.append(dict(match=row["match"],league=row["league"],archivedDate=row["date"],
                settledDate=other["date"],eventId=ev["eventId"],score=other["result"]))
        except (KeyError,ValueError,TypeError,AttributeError):continue
    return dict(descriptiveOnly=True,settlementRulesChanged=False,possibleDuplicateCount=len(matches),rows=matches)
report["pendingCalendarDuplicates"]=pending_calendar_duplicates(rows,today)


# Keep date-corrected legacy observations separate from official settlement.
# Match exact original archive identity and timestamp; never rewrite a forecast.
def reviewed_calendar_cohort(records, root, now):
    from verified_results import record_id, canonical_id
    from collections import Counter
    try:
        review=json.loads((root/"calendar_mackolik_review.json").read_text(encoding="utf-8"))
        if review.get("mode")!="research_only" or review.get("includedInMainValidation") is not False:
            raise ValueError("review scope")
        evidence=review["rows"]
        by_id={}
        counts=Counter()
        for row in records.values():
            try:
                ident=record_id(row,leagues)
                counts[ident]+=1
                by_id[ident]=row
            except (KeyError,ValueError,TypeError,AttributeError):continue
        old_ids=Counter(canonical_id(e["archivedDate"],e["league"],e["home"],e["away"]) for e in evidence)
        new_ids=Counter(canonical_id(e["confirmedDate"],e["league"],e["home"],e["away"]) for e in evidence)
        cohort=[]
        for e in evidence:
            old=canonical_id(e["archivedDate"],e["league"],e["home"],e["away"])
            new=canonical_id(e["confirmedDate"],e["league"],e["home"],e["away"])
            if old==new or old_ids[old]!=1 or new_ids[new]!=1 or counts[old]!=1 or counts[new]:continue
            row=by_id[old]
            if row["result"] is not None or row["recordedAt"]!=e["recordedAt"]:continue
            recorded=datetime.fromisoformat(row["recordedAt"])
            kickoff=datetime.fromisoformat(e["kickoff"])
            if recorded.tzinfo is None or kickoff.tzinfo is None or not recorded<kickoff<now:continue
            if kickoff.astimezone(now.tzinfo).date().isoformat()!=e["confirmedDate"]:continue
            if not all(type(row["markets"].get(m)) in (int,float) and 0<=row["markets"][m]<=100 for m in markets):continue
            score=e["score"]
            if not isinstance(score,list) or len(score)!=2 or not all(type(n) is int and n>=0 for n in score):continue
            cohort.append(dict(row,result=score))
        return dict(status="research_only",includedInMainValidation=False,reviewed=len(evidence),eligible=len(cohort),metrics=metrics(cohort))
    except (OSError,ValueError,KeyError,TypeError,AttributeError):
        return dict(status="unavailable",includedInMainValidation=False,eligible=0)
report["reviewedCalendarCohort"]=reviewed_calendar_cohort(records,root,now)

stamps=[]
for row in rows:
    if row["result"] is None:continue
    try:
        stamp=datetime.fromisoformat(row["settledAt"])
        if stamp.tzinfo is not None and stamp<=now:stamps.append(stamp)
    except (KeyError,ValueError,TypeError):continue
report["lastVerifiedSettlementAt"]=max(stamps).isoformat() if stamps else None
try:
    calendar = json.loads(
        (root / "archive_calendar_outcome_status.json")
        .read_text(encoding="utf-8")
    )
    if (
        calendar.get("mode") == "research_only"
        and calendar.get("includedInMainValidation") is False
    ):
        report["verifiedCalendarResearch"] = calendar
except (OSError, ValueError, TypeError):
    pass

archive.write_text(json.dumps(records,ensure_ascii=False,indent=2),encoding="utf-8")
(root/"performance.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
print(json.dumps(report,ensure_ascii=False))
