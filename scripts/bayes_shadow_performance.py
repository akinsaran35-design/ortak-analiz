"""Research-only matched prospective evaluation, with two-source final score gate."""
import json, math
from collections import defaultdict, Counter
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from pathlib import Path
from urllib.parse import urlparse
from verified_results import load_verified, canonical_id
from calibration_walkforward_v2 import metrics, MARKETS

CODES=dict(zip(("E0","E1","D1","SP1","I1","F1","N1","P1","T1"),("en.1","en.2","de.1","es.1","it.1","fr.1","nl.1","pt.1","tr.1")))
MODELS=("poisson","gamma_poisson")
TR=ZoneInfo("Europe/Istanbul")

def compare(archive, rows, now, models=MODELS):
    if archive.get("mode")!="research_only" or archive.get("productionApproved") is not False:raise ValueError("scope")
    verified=defaultdict(set)
    for r in rows:
        try:
            day=r["date"]
            if day>=now.date().isoformat():continue
            s=r["result"]
            if len(s)!=2 or not all(type(x) is int and x>=0 for x in s):continue
            hosts={urlparse(u).hostname for u in r["sources"] if isinstance(u,str) and u.startswith("https://")}
            if len(hosts-{None})<2:continue
            verified[canonical_id(day,r["league"],r["home"],r["away"])].add(tuple(s))
        except (ValueError,TypeError,KeyError,AttributeError):continue
    candidates=defaultdict(list)
    for r in archive["records"].values():
        try:
            k=datetime.fromisoformat(r["kickoff"])
            g=datetime.fromisoformat(r["generatedAt"])
            if not g<k<=now or g.tzinfo is None or k.tzinfo is None:continue
            if r["historyCutoffExclusive"]!=g.date().isoformat() and r["historyCutoffExclusive"]!=g.astimezone(ZoneInfo("UTC")).date().isoformat():continue
            h,a=r["match"].split(" – ")
            ident=canonical_id(k.astimezone(TR).date().isoformat(),CODES[r["league"]],h,a)
            if not all(type(r["models"][m][market]) in (int,float) and math.isfinite(r["models"][m][market]) and 0<=r["models"][m][market]<=1 for m in models for market in MARKETS):continue
            candidates[ident].append(r)
        except (ValueError,TypeError,KeyError,AttributeError):continue
    pairs=defaultdict(list)
    settled=0
    for ident,rs in candidates.items():
        if len(rs)!=1 or len(verified[ident])!=1:continue
        h,a=next(iter(verified[ident]))
        outcomes=(int(h+a>=2),int(h+a>=3),int(h>0 and a>0))
        for market,y in zip(MARKETS,outcomes):
            for model in models:pairs[market,model].append((rs[0]["models"][model][market],y))
        settled+=1
    return {"mode":"research_only","productionApproved":False,"updatedAt":now.isoformat(),"archived":len(archive["records"]),"settled":settled,"minimumReview":100,"markets":{m:{model:metrics(pairs[m,model]) for model in models} for m in MARKETS}}

def result_targets(archive,now):
    """Collect unique historical fixtures from the Bayes ledger itself."""
    from multi_league_results import within_window
    targets={}
    for r in archive["records"].values():
        try:
            k=datetime.fromisoformat(r["kickoff"]);g=datetime.fromisoformat(r["generatedAt"])
            if k.tzinfo is None or g.tzinfo is None or not g<k<=now:continue
            day=k.astimezone(TR).date().isoformat()
            if not within_window(day,now):continue
            h,a=r["match"].split(" – ");code=CODES[r["league"]]
            ident=canonical_id(day,code,h,a)
            targets[ident]=dict(date=day,league=code,home=h,away=a,result=None)
        except (ValueError,TypeError,KeyError,AttributeError):continue
    return targets

def fresh_bayes_results(archive,now):
    from multi_league_results import build_report,verified_rows
    report=build_report(result_targets(archive,now),now)
    return verified_rows(report,datetime.now(TR))


if __name__=="__main__":
    now=datetime.now(TR)
    p=Path("bayes_shadow_archive.json")
    archive=json.loads(p.read_text()) if p.exists() else {"mode":"research_only","productionApproved":False,"records":{}}
    rows=fresh_bayes_results(archive,now)
    print(json.dumps(compare(archive,rows,datetime.now(TR)),ensure_ascii=False,indent=2))
