"""Read-only public xG candidate audit. No training or production writes."""
import csv, io, json, math, hashlib
from collections import Counter, defaultdict
from datetime import date, datetime
from pathlib import Path
from urllib.request import urlopen, Request

URL="https://raw.githubusercontent.com/ddzyx/xgmind-football-xg-dataset/main/data/european_football_xg_matches.csv"
REQUIRED={"match_id","match_date","league","home_team","away_team","home_score","away_score","xg_home","xg_away"}

def audit(raw,today):
    reader=csv.DictReader(io.StringIO(raw.decode("utf-8-sig")))
    if not REQUIRED.issubset(reader.fieldnames or []):
        raise ValueError("xG source schema mismatch")
    candidates=defaultdict(list)
    seen_ids=Counter()
    counts=Counter()
    for r in reader:
        counts["read"]+=1
        try:
            d=date.fromisoformat(r["match_date"][:10])
            if d>=today:
                counts["not_prior_date"]+=1
                continue
            league,h,a,mid=(r[k].strip() for k in ("league","home_team","away_team","match_id"))
            if not all((league,h,a,mid)) or h.casefold()==a.casefold():
                raise ValueError("identity")
            scores=[int(r[k]) for k in ("home_score","away_score")]
            if min(scores)<0:
                raise ValueError("score")
        except (ValueError,TypeError,AttributeError):
            counts["invalid_identity_or_score"]+=1
            continue
        seen_ids[mid]+=1
        try:
            values=[float(r[k]) for k in ("xg_home","xg_away")]
            if not all(math.isfinite(v) and v>=0 for v in values):
                raise ValueError("invalid xG")
        except (ValueError,TypeError):
            values=None
        candidates[(league,d.isoformat(),h.casefold(),a.casefold())].append((mid,values))
    leagues={}
    for (league,day,_,_),items in candidates.items():
        if len(items)!=1 or seen_ids[items[0][0]]!=1:
            counts["ambiguous_identity"]+=len(items)
            continue
        entry=leagues.setdefault(league,dict(completed=0,withXg=0,firstDate=day,lastDate=day))
        entry["completed"]+=1
        entry["firstDate"]=min(entry["firstDate"],day)
        entry["lastDate"]=max(entry["lastDate"],day)
        if items[0][1] is not None:
            entry["withXg"]+=1
    for entry in leagues.values():
        entry["coveragePct"]=round(100*entry["withXg"]/entry["completed"],2)
    return dict(mode="source_coverage_research_only",source=URL,sourceSha256=hashlib.sha256(raw).hexdigest(),
        checkedBefore=today.isoformat(),counts=dict(counts),leagues=leagues,
        eligibleMatches=sum(e["withXg"] for e in leagues.values()),
        providerValuesIndependentlyVerified=False,matchedToTrainingRows=False,
        usedForTraining=False,productionModelValidated=False,existingArchivesModified=False)

if __name__=="__main__":
    with urlopen(Request(URL,headers={"User-Agent":"OrtakAnaliz-research/1"}),timeout=30) as f:
        raw=f.read(10_000_001)
    if len(raw)>10_000_000:
        raise SystemExit("source exceeds audit size limit")
    now=datetime.now().astimezone()
    report=audit(raw,now.date())
    report["capturedAt"]=now.isoformat()
    Path("xg_source_coverage.json").write_text(json.dumps(report,indent=2)+"\n")
    print("XG_SOURCE_COVERAGE",json.dumps(report))
    if not report["eligibleMatches"]:
        raise SystemExit("no eligible xG observations")
