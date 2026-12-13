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

def evidence_id(row,now):
    """Validate source identity and the original acceptance time, not feed recency forever."""
    try:
        result,sources=row["result"],row["sources"]
        accepted=datetime.fromisoformat(row["acceptedAt"]) if "acceptedAt" in row else now
        if accepted.tzinfo is None or accepted>now or row["date"]>accepted.astimezone(TR).date().isoformat():return None
        if not isinstance(result,list) or len(result)!=2 or not all(type(v) is int and v>=0 for v in result):return None
        if not isinstance(sources,list) or not all(isinstance(u,str) and u.startswith("https://") and urlparse(u).hostname for u in sources):return None
        if len({urlparse(u).hostname for u in sources})<2:return None
        if row["date"]==accepted.astimezone(TR).date().isoformat() or "sameDayFinalObservedAt" in row:
            from multi_league_results import source_urls
            observed=datetime.fromisoformat(row["sameDayFinalObservedAt"])
            if observed.tzinfo is None or observed.astimezone(TR).date().isoformat()!=row["date"] or not timedelta(0)<=accepted-observed<=timedelta(minutes=30):return None
            if source_urls(row["league"],row["date"])[1] not in sources:return None
        return canonical_id(row["date"],row["league"],row["home"],row["away"])
    except (ValueError,TypeError,KeyError,AttributeError):return None

def retain_evidence(previous,fresh,multi,now):
    """Persist corroborated rows. Quarantine disagreements instead of silently losing or replacing scores."""
    evidence={}
    blocked=set()
    for value in previous.get("quarantinedEvidence",[]):
        if isinstance(value,list) and len(value)==4 and all(isinstance(v,str) for v in value):blocked.add(tuple(value))
    try:
        from multi_league_results import APPROVED,source_urls
        if multi.get("version") in ("4.69","4.70") and timedelta(0)<=now-datetime.fromisoformat(multi["updatedAt"])<=timedelta(minutes=30):
            groups=list(multi["groups"])
            if multi.get("observationDate")==now.astimezone(TR).date().isoformat():groups+=multi.get("todayObservations",[])
            for g in groups:
                code,day=g["league"],g["date"]
                if code not in APPROVED or g["sources"]!=list(source_urls(code,day)):continue
                for row in g["rows"]:
                    if row["date"]==day and row["status"] in ("conflict","archive_conflict","ambiguous"):
                        try:blocked.add(canonical_id(day,code,row["home"],row["away"]))
                        except (ValueError,TypeError,KeyError):continue
    except (ValueError,TypeError,KeyError,AttributeError):pass
    rows=list(previous.get("verifiedEvidence",[]))+[dict(r,acceptedAt=now.isoformat()) for r in fresh if isinstance(r,dict)]
    for row in rows:
        if not isinstance(row,dict) or "acceptedAt" not in row:continue
        ident=evidence_id(row,now)
        if ident is None:continue
        if ident in evidence and evidence[ident]["result"]!=row["result"]:blocked.add(ident)
        else:evidence.setdefault(ident,row)
    return [v for k,v in evidence.items() if k not in blocked],[list(k) for k in sorted(blocked)]

def performance(records,verified,now):
    found=defaultdict(list)
    for r in verified:
        ident=evidence_id(r,now)
        if ident is not None:found[ident].append(r)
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
            if not all("sameDayFinalObservedAt" not in v or kick+timedelta(minutes=90)<=datetime.fromisoformat(v["sameDayFinalObservedAt"]) for v in candidates):continue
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
    reportpath=Path("exact_score_preview_performance.json")
    old_report=json.loads(reportpath.read_text()) if reportpath.exists() else {}
    multi_path=Path("multi_league_results.json")
    multi=json.loads(multi_path.read_text()) if multi_path.exists() else {}
    verified,quarantined=retain_evidence(old_report,load_verified(".",now,include_today=True),multi,now)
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

    # Keep the PitchAPI candidate and its original baseline together on identical fixtures.
    xgpath=Path("exact_score_xg_archive.json")
    previous_xg=json.loads(xgpath.read_text()) if xgpath.exists() else {"records":{}}
    xg_rows=[]
    for row in preview["forecasts"]:
        xg=row.get("xgResearch")
        if not isinstance(xg,dict) or xg.get("productionApproved") is not False or xg.get("source")!="pitchapi_lightgbm_calibrated":continue
        rates=xg.get("expectedGoals")
        if not isinstance(rates,list) or len(rates)!=2 or not all(type(v) in (int,float) and math.isfinite(v) and .15<=v<=4 for v in rates):continue
        xg_rows.append(row)
    xg_records=merge(previous_xg,dict(preview,forecasts=xg_rows),now)
    xgpath.write_text(json.dumps(dict(mode="research_only",productionApproved=False,records=xg_records),ensure_ascii=False,indent=2)+"\n")
    base_report=performance(xg_records,verified,now)
    candidate_records={k:dict(r,expectedGoals=r["xgResearch"]["expectedGoals"],topScores=r["xgResearch"]["topScores"],researchML={}) for k,r in xg_records.items()}
    candidate_report=performance(candidate_records,verified,now)
    def score_loss(records,outcomes):
        losses=[]
        for k,v in outcomes.items():
            h,a=records[k]["expectedGoals"]
            x,y=v["result"]
            if h>0 and a>0:losses.append(h+a-x*math.log(h)-y*math.log(a)+math.lgamma(x+1)+math.lgamma(y+1))
        return sum(losses)/len(losses) if losses else None
    fields=("archived","verified","topHits","topRates","marketQuality")
    report["xgResearch"]={"productionApproved":False,"baseline":{k:base_report[k] for k in fields},"candidate":{k:candidate_report[k] for k in fields},"baselineLogLoss":score_loss(xg_records,base_report["outcomes"]),"candidateLogLoss":score_loss(candidate_records,candidate_report["outcomes"])}
    # Prospective promotion evidence: compare both models only on identical settled fixtures.
    paired_losses=[]
    for k in sorted(set(base_report["outcomes"]) & set(candidate_report["outcomes"])):
        x,y=base_report["outcomes"][k]["result"]
        def loss(r):
            h,a=r["expectedGoals"]
            return h+a-x*math.log(max(h,1e-12))-y*math.log(max(a,1e-12))
        paired_losses.append((xg_records[k]["date"],loss(xg_records[k])-loss(candidate_records[k])))
    from collections import defaultdict
    by_day=defaultdict(list)
    for day,delta in paired_losses:by_day[day].append(delta)
    evidence={"matches":len(paired_losses),"days":len(by_day),"minimumMatches":100,"minimumDays":14,"ready":False,"meanImprovement":None,"dateBootstrap95":None}
    if paired_losses:
        evidence["meanImprovement"]=sum(v for _,v in paired_losses)/len(paired_losses)
    if len(paired_losses)>=100 and len(by_day)>=14:
        import random
        groups=list(by_day.values())
        rng=random.Random(42)
        samples=[]
        for _ in range(2000):
            draw=[rng.choice(groups) for _ in groups]
            samples.append(sum(map(sum,draw))/sum(map(len,draw)))
        samples.sort()
        evidence["dateBootstrap95"]=[samples[50],samples[1949]]
        evidence["ready"]=samples[50]>0 and evidence["meanImprovement"]>.005
    report["xgResearch"]["prospectiveEvidence"]=evidence
    # Five-model comparison uses only the same frozen xG capture and verified result.
    # Mixture market probabilities and ranks must be used directly, not Poisson at its mean.
    common=defaultdict(list)
    for k,outcome in base_report["outcomes"].items():
        row=xg_records[k];x,y=outcome["result"]
        hy=row.get("hybridResearch") or {};ml=row.get("researchML") or {}
        rates={"elo":row["expectedGoals"],"xgboost":ml.get("xgboost"),"lightgbm":ml.get("lightgbm"),"xg":row["xgResearch"]["expectedGoals"]}
        if not all(isinstance(v,list) and len(v)==2 and all(type(n) in (int,float) and math.isfinite(n) and 0<n<=10 for n in v) for v in rates.values()):continue
        if hy.get("model")!="three_model_calibrated_mixture_v1" or hy.get("productionApproved") is not False:continue
        try:
            hp=[hy["markets"][m] for m in ("over15","over25","btts")]
            hr=[tuple(s["score"]) for s in hy["topScores"]]
            if len(hr)!=3 or len(set(hr))!=3 or not all(math.isfinite(v) and 0<=v<=1 for v in hp):continue
        except (KeyError,TypeError,ValueError):continue
        labels=[x+y>=2,x+y>=3,x>0 and y>0]
        def sample(rank,ps):
            return {"hits":[int((x,y) in rank[:i]) for i in (1,2,3)],"brier":[(p-y)**2 for p,y in zip(ps,labels)],"probabilities":ps,"labels":labels}
        values={"hybrid":sample(hr,hp)}
        for name,(h,a) in rates.items():
            rank=sorted(((i,j) for i in range(26) for j in range(26)),key=lambda ij:(-math.exp(-h-a)*h**ij[0]*a**ij[1]/(math.factorial(ij[0])*math.factorial(ij[1])),ij))
            l=h+a;ps=[1-math.exp(-l)*(1+l),1-math.exp(-l)*(1+l+l*l/2),(-math.expm1(-h))*(-math.expm1(-a))]
            values[name]=sample(rank,ps)
        for name,v in values.items():common[name].append(v)
    summary={}
    for name,values in common.items():
        n=len(values)
        summary[name]={"matches":n,"topRates":[100*sum(v["hits"][i] for v in values)/n for i in range(3)],"markets":{m:{"brier":sum(v["brier"][i] for v in values)/n,"meanProbability":sum(v["probabilities"][i] for v in values)/n,"observedRate":sum(v["labels"][i] for v in values)/n} for i,m in enumerate(("over15","over25","btts"))}}
    report["fiveModelCommonCohort"]={"matches":len(common["elo"]),"models":summary,"productionApproved":False,"minimumMatches":100}

    report["verifiedEvidence"]=verified
    report["quarantinedEvidence"]=quarantined
    reportpath.write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n")
    print(json.dumps({k:v for k,v in report.items() if k not in ("outcomes","verifiedEvidence","quarantinedEvidence")}))
