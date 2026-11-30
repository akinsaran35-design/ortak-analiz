"""Compare reported match xG with Understat archive on score-matched fixtures.
Aggregate research only: different xG models need not agree; no model approval.
"""
import csv,io,json,math
from collections import defaultdict,Counter
from datetime import datetime,date
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from xgmind_source_audit import URL,LABEL_CODES,SPORTS
from nine_league_results_pilot import result_key
from results_source_pilot import read,TR,score

SLUGS={"en.1":"epl","es.1":"la-liga","it.1":"serie-a","de.1":"bundesliga","fr.1":"ligue-1"}
BASE="https://www.xgtables.io/history/"
SEASON=2025

def key(code,day,h,a):
    d=date.fromisoformat(day)
    h,a=(result_key(v,code,SPORTS[code]) for v in (h,a))
    if not h or not a or h==a:raise ValueError("team identity")
    return code,d.isoformat(),h,a

def xg_pair(h,a):
    vals=tuple(float(v) for v in (h,a))
    if not all(math.isfinite(v) and v>=0 for v in vals):raise ValueError("invalid xg")
    return vals

def index_xgmind(raw):
    result=defaultdict(list)
    rows=list(csv.DictReader(io.StringIO(raw.decode("utf-8-sig"))))
    ids=Counter(r["match_id"] for r in rows)
    for r in rows:
        try:
            code=LABEL_CODES[r["league"]]
            if code not in SLUGS or ids[r["match_id"]]!=1:continue
            k=key(code,r["match_date"],r["home_team"],r["away_team"])
            if not "2025-07-01"<=k[1]<"2026-07-01":continue
            item=(score(r["home_score"],r["away_score"]),xg_pair(r["xg_home"],r["xg_away"]))
            result[k].append(item)
        except (ValueError,KeyError,TypeError,AttributeError):continue
    return result

def index_understat(raw,code):
    reader=csv.DictReader(io.StringIO(raw.decode("utf-8-sig")))
    required={"date","home","away","score","home_published_xg","away_published_xg","totals_unreliable"}
    if not required.issubset(reader.fieldnames or []):raise ValueError("archive schema")
    result=defaultdict(list)
    for r in reader:
        try:
            k=key(code,r["date"][:10],r["home"],r["away"])
            if not "2025-07-01"<=k[1]<"2026-07-01":continue
            if r["totals_unreliable"].strip().lower() not in ("","0","false","no"):continue
            import re
            m=re.fullmatch(r"\s*(\d+)\s*[-:–]\s*(\d+)\s*",r["score"])
            if not m:continue
            item=(score(*m.groups()),xg_pair(r["home_published_xg"],r["away_published_xg"]))
            result[k].append(item)
        except (ValueError,KeyError,TypeError,AttributeError):continue
    return result

def compare(a,b):
    counts=Counter()
    differences=[]
    for k,rows in a.items():
        counts["eligible"]+=len(rows)
        if len(rows)!=1 or len(b.get(k,[]))>1:counts["ambiguous"]+=len(rows);continue
        if not b.get(k):counts["unmatched"]+=1;continue
        s,x=rows[0];t,y=b[k][0]
        if s!=t:counts["scoreConflict"]+=1;continue
        counts["scoreMatched"]+=1
        differences.extend(u-v for u,v in zip(x,y))
    n=len(differences)
    return dict(**dict(counts),comparedTeamValues=n,
        meanAbsoluteDifference=sum(abs(v) for v in differences)/n if n else None,
        meanSignedDifference=sum(differences)/n if n else None,
        withinPointOne=sum(abs(v)<=.1 for v in differences) if n else 0,
        independentlyVerifiedXg=0,modelsMayDiffer=True)

def build(reader=read):
    original=index_xgmind(reader(URL))
    def fetch(item):
        code,slug=item
        url=f"{BASE}{slug}/{SEASON}/fixtures.csv"
        try:
            reference=index_understat(reader(url),code)
            return code,dict(source=url,referenceFixtures=len(reference),
                **compare({k:v for k,v in original.items() if k[0]==code},reference))
        except (OSError,ValueError,KeyError,TypeError,AttributeError) as exc:
            return code,dict(source=url,error=type(exc).__name__)
    with ThreadPoolExecutor(max_workers=3) as pool:
        groups=dict(pool.map(fetch,SLUGS.items()))
    return dict(version="7.45",mode="cross_provider_xg_comparison_only",season=SEASON,
        attribution="XG Mind AI; Understat historical archive via xGTables",
        sourceNotes=["https://xgmind.com/data/","https://xgmind.com/methodology/","https://www.xgtables.io/understat-data/"],
        publisherLicenseClaim="CC-BY-4.0",upstreamRightsVerified=False,xgMethodVerified=False,
        groups=groups,comparedTeamValues=sum(g.get("comparedTeamValues",0) for g in groups.values()),
        independentlyVerifiedXg=0,usedForTraining=False,productionModelValidated=False,automaticApproval=False)

if __name__=="__main__":
    report=build()
    report["updatedAt"]=datetime.now(TR).isoformat()
    Path("xgmind_understat_comparison.json").write_text(json.dumps(report,indent=2)+"\n")
    print("XGMIND_UNDERSTAT",json.dumps(report))
