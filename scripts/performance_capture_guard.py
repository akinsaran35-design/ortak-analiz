"""Canonical archive duplicate guard; preserves original forecast records."""
from collections import Counter
from prospective_capture_window import identity
from league_config import FIXTURE_CODES

def record_identity(row):
    h,a=row["match"].split(" – ")
    return identity(FIXTURE_CODES[row["league"]],row["date"],h,a)

def event_identity(ev):
    if isinstance(ev,dict) and ev.get("source")=="ESPN" and isinstance(ev.get("eventId"),str) and ev["eventId"].isascii() and ev["eventId"].isdigit():
        return ev["eventId"]
    return None

def index(records):
    identities=Counter();events=Counter();invalid=0
    for row in records.values():
        try:identities[record_identity(row)]+=1
        except (KeyError,ValueError,TypeError,AttributeError):invalid+=1
        eid=event_identity(row.get("fixtureEvidence"))
        if eid:events[eid]+=1
    return identities,events,invalid

def canonical_blocked(blocked):
    out=set()
    for code,h,a,day in blocked:
        try:out.add(identity(code,day,h,a))
        except (KeyError,ValueError,TypeError,AttributeError):continue
    return out

def audit(records):
    identities,events,invalid=index(records)
    return dict(records=len(records),canonicalDuplicateGroups=sum(n>1 for n in identities.values()),canonicalDuplicateExcess=sum(n-1 for n in identities.values() if n>1),eventDuplicateGroups=sum(n>1 for n in events.values()),invalidIdentities=invalid)

def capture_status(row,ev,identities,events,blocked):
    try:k=record_identity(row)
    except (KeyError,ValueError,TypeError,AttributeError):return "invalid_identity"
    if k in identities:return "already_recorded"
    if k in blocked:return "calendar_blocked"
    eid=event_identity(ev)
    if not eid:return "unverified"
    if eid in events:return "event_already_recorded"
    return "eligible"
