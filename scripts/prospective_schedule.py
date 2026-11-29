"""Use published source-backed fixtures, never nominal historical fixture dates."""
from collections import Counter
from datetime import date,datetime
from prospective_capture_window import identity
from archive_fixture_gate import evidence
from league_config import FIXTURE_CODES

def scheduled_fixtures(daily,index,now):
    rows=[];counts=Counter();ids=Counter()
    if daily.get("fixtureSource")!="ESPN":return {}
    for row in daily.get("upcoming",[]):
        try:
            code=FIXTURE_CODES[row["league"]]
            day=date.fromisoformat(row["date"])
            h,a=row["match"].split(" – ")
            ident=identity(code,day.isoformat(),h,a)
            ev=evidence(index,code,h,a,day.isoformat())
            if not ev or row["fixtureSource"]!="ESPN" or row["fixtureEventId"]!=ev["eventId"]:continue
            kick=datetime.fromisoformat(row["fixtureKickoff"])
            if kick.tzinfo is None or kick<=now or kick!=datetime.fromisoformat(ev["kickoff"]) or day<=now.date():continue
            rows.append((ident,day,h,a,ev))
            counts[ident]+=1
            ids[ev["eventId"]]+=1
        except (KeyError,TypeError,ValueError,AttributeError):continue
    result={}
    for ident,day,h,a,ev in rows:
        if counts[ident]==1 and ids[ev["eventId"]]==1:
            result.setdefault(ident[0],[]).append((day,h,a,ev))
    return {code:sorted(items,key=lambda x:x[:3]) for code,items in result.items()}

def safe_history(league,rows,today):
    """Remove all versions of a conflicting result; deduplicate canonical identities."""
    from prospective_history import canonical_history
    normalized,audit=canonical_history(league,rows,today)
    return normalized,audit
