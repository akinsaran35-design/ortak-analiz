"""Append-only research score forecasts and separate corroborated outcomes."""
import json
from datetime import datetime,timedelta
from pathlib import Path
from collections import defaultdict
from urllib.parse import urlparse
from results_source_pilot import TR
from verified_results import load_verified,canonical_id

CODES=dict(zip(("İngiltere Premier Lig","İngiltere Championship","Almanya Bundesliga","İspanya La Liga","İtalya Serie A","Fransa Ligue 1","Hollanda Eredivisie","Portekiz Primeira Liga","Türkiye Süper Lig"),("en.1","en.2","de.1","es.1","it.1","fr.1","nl.1","pt.1","tr.1")))
MODEL="elo_shots_poisson_frozen"

def valid(r,now):
    try:
        g,k=map(datetime.fromisoformat,(r["generatedAt"],r["kickoff"]))
        scores=r["topScores"]
        return g<=now<k-timedelta(minutes=2) and g<k-timedelta(minutes=5) and r["date"]==k.astimezone(TR).date().isoformat() and r["historyCutoffExclusive"]<=g.astimezone(TR).date().isoformat() and str(r["eventId"]).isdigit() and r["league"] in CODES and len(scores)==3 and len({tuple(s["score"]) for s in scores})==3 and all(len(s["score"])==2 and all(type(n) is int and n>=0 for n in s["score"]) and 0<=s["probability"]<=1 for s in scores) and sum(s["probability"] for s in scores)<=1
    except (ValueError,TypeError,KeyError,AttributeError):return False

def merge(old,preview,now):
    records=dict(old["records"])
    if preview.get("mode")!="research_only" or preview.get("model")!=MODEL or preview.get("productionApproved") is not False:return records
    for r in preview["forecasts"]:
        if valid(r,now):
            k=r["league"]+"|"+str(r["eventId"])
            if k not in records:records[k]=dict(r,archivedAt=now.isoformat(),model=MODEL)
    return records

def performance(records,verified,now):
    found=defaultdict(list)
    for r in verified:
        try:
            s=r["result"];sources=r["sources"]
            if r["date"]>=now.astimezone(TR).date().isoformat() or len(s)!=2 or not all(type(v) is int and v>=0 for v in s):continue
            if len({urlparse(u).hostname for u in sources if u.startswith("https://") and urlparse(u).hostname})<2:continue
            found[canonical_id(r["date"],r["league"],r["home"],r["away"])].append(r)
        except (ValueError,TypeError,KeyError,AttributeError):continue
    ids=defaultdict(list)
    for k,r in records.items():
        try:
            h,a=r["match"].split(" – ")
            ids[canonical_id(r["date"],CODES[r["league"]],h,a)].append(k)
        except (ValueError,TypeError,KeyError):continue
    outcomes={};hits=[0,0,0]
    for ident,keys in ids.items():
        candidates=found.get(ident,[])
        if len(keys)!=1 or not candidates or len({tuple(r["result"]) for r in candidates})!=1:continue
        k=keys[0];r=records[k]
        try:
            g,kick,arch=map(datetime.fromisoformat,(r["generatedAt"],r["kickoff"],r["archivedAt"]))
            if not g<=arch<kick<now:continue
        except (ValueError,TypeError,KeyError):continue
        actual=candidates[0]["result"]
        rank=[x["score"] for x in r["topScores"]]
        flags=[actual in rank[:i] for i in (1,2,3)]
        for i,v in enumerate(flags):hits[i]+=int(v)
        outcomes[k]=dict(result=actual,sources=candidates[0]["sources"],topHits=flags)
    # League-level and probability-quality metrics from the same verified fixtures.
    import math
    by_league={}
    market_errors=defaultdict(list)
    for key,record in records.items():
        bucket=by_league.setdefault(record["league"],{"archived":0,"verified":0,"topHits":[0,0,0]})
        bucket["archived"]+=1
        if key not in outcomes:continue
        outcome=outcomes[key]
        bucket["verified"]+=1
        for i,hit in enumerate(outcome["topHits"]):bucket["topHits"][i]+=int(hit)
        h,a=record["expectedGoals"]
        if not all(math.isfinite(v) and 0<=v<=10 for v in (h,a)):continue
        l=h+a
        probabilities={"over15":1-math.exp(-l)*(1+l),"over25":1-math.exp(-l)*(1+l+l*l/2),"btts":(-math.expm1(-h))*(-math.expm1(-a))}
        x,y=outcome["result"]
        actual={"over15":x+y>=2,"over25":x+y>=3,"btts":x>0 and y>0}
        for m,p in probabilities.items():market_errors[m].append((p,int(actual[m])))
    for bucket in by_league.values():
        bucket["topRates"]=[100*v/bucket["verified"] if bucket["verified"] else None for v in bucket["topHits"]]
    quality={}
    for m,values in market_errors.items():
        quality[m]={"matches":len(values),"brier":sum((p-y)**2 for p,y in values)/len(values),"meanProbability":sum(p for p,y in values)/len(values),"observedRate":sum(y for p,y in values)/len(values)}
    n=len(outcomes)
    return dict(byLeague=by_league,marketQuality=quality,mode="research_only",productionApproved=False,updatedAt=now.isoformat(),model=MODEL,archived=len(records),verified=n,pending=len(records)-n,topHits=hits,topRates=[100*x/n if n else None for x in hits],outcomes=outcomes)

if __name__=="__main__":
    now=datetime.now(TR)
    p=Path("exact_score_preview_archive.json")
    old=json.loads(p.read_text()) if p.exists() else {"records":{}}
    preview=json.loads(Path("current_exact_score_preview.json").read_text())
    records=merge(old,preview,now)
    p.write_text(json.dumps(dict(mode="research_only",productionApproved=False,records=records),ensure_ascii=False,indent=2)+"\n")
    report=performance(records,load_verified(".",now),now)
    Path("exact_score_preview_performance.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n")
    print(json.dumps({k:v for k,v in report.items() if k!="outcomes"}))
