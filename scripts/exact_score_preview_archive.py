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
            today=now.astimezone(TR).date().isoformat()
            if r["date"]>today or len(s)!=2 or not all(type(v) is int and v>=0 for v in s):continue
            if r["date"]==today:
                from multi_league_results import source_urls
                observed=datetime.fromisoformat(r["sameDayFinalObservedAt"])
                if observed.tzinfo is None or observed.astimezone(TR).date().isoformat()!=today or not timedelta(0)<=now-observed<=timedelta(minutes=30):continue
                if source_urls(r["league"],r["date"])[1] not in sources:continue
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
            if r["date"]==now.astimezone(TR).date().isoformat():
                if not all(kick+timedelta(minutes=90)<=datetime.fromisoformat(v["sameDayFinalObservedAt"]) for v in candidates):continue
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
    # Paired comparison: identical verified matches, frozen pre-match inputs.
    paired=defaultdict(list)
    for key,outcome in outcomes.items():
        record=records[key]
        ml=record.get("researchML",{})
        rates={"elo":record.get("expectedGoals"),"xgboost":ml.get("xgboost"),"lightgbm":ml.get("lightgbm")}
        if not all(isinstance(v,list) and len(v)==2 and all(type(n) in (int,float) and math.isfinite(n) and 0<=n<=10 for n in v) for v in rates.values()):continue
        x,y=outcome["result"]
        def prob(h,a,i,j):
            return math.exp(-h-a)*h**i*a**j/(math.factorial(i)*math.factorial(j))
        for name,(h,a) in rates.items():
            rank=sorted(((i,j) for i in range(26) for j in range(26)),key=lambda ij:(-prob(h,a,*ij),ij))
            l=h+a
            ps=[1-math.exp(-l)*(1+l),1-math.exp(-l)*(1+l+l*l/2),(-math.expm1(-h))*(-math.expm1(-a))]
            ys=[x+y>=2,x+y>=3,x>0 and y>0]
            value={"hits":[int((x,y) in rank[:i]) for i in (1,2,3)],"logLoss":-math.log(max(1e-15,prob(h,a,x,y))),"brier":[(p-y)**2 for p,y in zip(ps,ys)]}
            for group in ("all",record["league"]):paired[group,name].append(value)
    comparison={}
    for (group,name),values in paired.items():
        count=len(values)
        comparison.setdefault(group,{})[name]={"matches":count,"topRates":[100*sum(v["hits"][i] for v in values)/count for i in range(3)],"logLoss":sum(v["logLoss"] for v in values)/count,"brier":{m:sum(v["brier"][i] for v in values)/count for i,m in enumerate(("over15","over25","btts"))}}
    n=len(outcomes)
    return dict(pairedModels=comparison,byLeague=by_league,marketQuality=quality,mode="research_only",productionApproved=False,updatedAt=now.isoformat(),model=MODEL,archived=len(records),verified=n,pending=len(records)-n,topHits=hits,topRates=[100*x/n if n else None for x in hits],outcomes=outcomes)

if __name__=="__main__":
    now=datetime.now(TR)
    p=Path("exact_score_preview_archive.json")
    old=json.loads(p.read_text()) if p.exists() else {"records":{}}
    preview=json.loads(Path("current_exact_score_preview.json").read_text())
    records=merge(old,preview,now)
    p.write_text(json.dumps(dict(mode="research_only",productionApproved=False,records=records),ensure_ascii=False,indent=2)+"\n")
    verified=load_verified(".",now,include_today=True)
    # Independent paired ledger: old Elo-only captures cannot block newer ML captures.
    pairpath=Path("exact_score_paired_archive.json")
    previous=json.loads(pairpath.read_text()) if pairpath.exists() else {"records":{}}
    import math
    def has_ml(r):
        ml=r.get("researchML",{})
        return all(isinstance(ml.get(k),list) and len(ml[k])==2 and all(type(v) in (int,float) and math.isfinite(v) and 0<=v<=10 for v in ml[k]) for k in ("xgboost","lightgbm"))
    paired=merge(previous,dict(preview,forecasts=[r for r in preview["forecasts"] if has_ml(r)]),now)
    pairpath.write_text(json.dumps(dict(mode="research_only",productionApproved=False,records=paired),ensure_ascii=False,indent=2)+"\n")
    report=performance(records,verified,now)
    paired_report=performance(paired,verified,now)
    report["pairedModels"]=paired_report["pairedModels"]
    report["pairedArchived"]=len(paired)
    report["pairedVerified"]=paired_report["verified"]
    # Freeze calibrated mixture separately; never replace the original or paired captures.
    hybridpath=Path("exact_score_hybrid_archive.json")
    previous_hybrid=json.loads(hybridpath.read_text()) if hybridpath.exists() else {"records":{}}
    hybrid_rows=[]
    for row in preview["forecasts"]:
        hy=row.get("hybridResearch")
        if not isinstance(hy,dict) or hy.get("model")!="three_model_calibrated_mixture_v1" or hy.get("productionApproved") is not False:continue
        try:
            if abs(sum(hy["weights"].values())-1)>1e-8 or abs(sum(hy["result"])-1)>1e-8:continue
            hybrid_rows.append(dict(row,expectedGoals=hy["expectedGoals"],topScores=hy["topScores"],researchML={},hybridAudit=preview.get("hybridAudit")))
        except (KeyError,TypeError,ValueError):continue
    hybrid=merge(previous_hybrid,dict(preview,forecasts=hybrid_rows),now)
    hybridpath.write_text(json.dumps(dict(mode="research_only",productionApproved=False,records=hybrid),ensure_ascii=False,indent=2)+"\n")
    # Score hit rates use the actual frozen mixture ranks, not a Poisson at its mean.
    hy_report=performance(hybrid,verified,now)
    report["hybridResearch"]={k:hy_report[k] for k in ("archived","verified","topHits","topRates","byLeague")}
    report["hybridResearch"]["historicalAudit"]=preview.get("hybridAudit")

    Path("exact_score_preview_performance.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n")
    print(json.dumps({k:v for k,v in report.items() if k!="outcomes"}))
