"""Two-source HT/FT research settlement; never modifies forecast archive."""
import json,sys
from pathlib import Path
from datetime import datetime,timezone,timedelta
from collections import Counter
from zoneinfo import ZoneInfo
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from results_source_pilot import read
from nine_league_results_pilot import SOURCES
from bayes_daily_shadow import team_key
from data_loader import load_matches
from prospective_archive import evaluate,timestamp,outcomes,validate,MARKETS
TR=ZoneInfo("Europe/Istanbul")
ESPN={csv:espn for csv,espn in SOURCES.values()}

def integer(v):
    if type(v) is int and v>=0:return v
    if isinstance(v,str) and v.isascii() and v.isdigit():return int(v)
    raise ValueError("score")

def espn_score(payload,row):
    events=[e for e in payload["events"] if str(e["id"])==row["eventId"]]
    if len(events)!=1:return None
    c,=events[0]["competitions"]
    status=c["status"]["type"]
    if status.get("completed") is not True or status.get("name")!="STATUS_FULL_TIME":return None
    if timestamp(c["date"])!=timestamp(row["kickoff"]):return None
    teams={t["homeAway"]:t for t in c["competitors"]}
    if len(c["competitors"])!=2 or set(teams)!={"home","away"}:return None
    ht=[];ft=[]
    for side in ("home","away"):
        t=teams[side]
        if team_key(row["league"],t["team"]["displayName"])!=team_key(row["league"],row[side]):return None
        periods=t.get("linescores",[])
        if len(periods)!=2:return None
        # ESPN soccer linescores represent goals per period.
        first,second=[integer(p.get("displayValue",p.get("value"))) for p in periods]
        total=integer(t["score"])
        if first+second!=total:return None
        ht.append(first);ft.append(total)
    outcomes(ht,ft)
    return ht,ft

def report(archive,matches,now,reader=read):
    if archive.get("mode")!="research_only" or archive.get("productionApproved") is not False:raise ValueError("scope")
    rows=[];counts=Counter();cache={}
    for key,r in archive["records"].items():
        item={"id":key,"status":"pending"}
        try:
            k=timestamp(r["kickoff"]);g=timestamp(r["generatedAt"])
            validate(r,g)
            if k+timedelta(minutes=90)>now:
                counts["pending"]+=1;rows.append(item);continue
            day=k.astimezone(TR).date()
            # CSV dates are local to the competition, not Istanbul.
            zones={"E0":"Europe/London","E1":"Europe/London","P1":"Europe/Lisbon","SP1":"Europe/Madrid","D1":"Europe/Berlin","F1":"Europe/Paris","I1":"Europe/Rome","N1":"Europe/Amsterdam","T1":"Europe/Istanbul"}
            csv_day=k.astimezone(ZoneInfo(zones.get(r["league"],"Europe/Istanbul"))).date()
            candidates=matches.loc[(matches.league==r["league"])&(matches.date.dt.date==csv_day)&(matches.home==r["home"])&(matches.away==r["away"])]
            scores=candidates[["ht_hg","ht_ag","ft_hg","ft_ag"]].drop_duplicates()
            evidence={}
            errors=[]
            if len(scores)==1:
                a,b,c,d=map(int,scores.iloc[0])
                csv=([a,b],[c,d])
                outcomes(*csv)
                evidence["https://www.football-data.co.uk/"]=csv
            else:
                errors.append("CSV absent or ambiguous")
            urls=[f"https://site.api.espn.com/apis/site/v2/sports/soccer/{ESPN[r['league']]}/scoreboard?dates={d:%Y%m%d}" for d in dict.fromkeys((day,csv_day))]
            urls.append(f"https://site.api.espn.com/apis/site/v2/sports/soccer/{ESPN[r['league']]}/summary?event={r['eventId']}")
            for url in urls:
                try:
                    if url not in cache:cache[url]=json.loads(reader(url))
                    payload=cache[url]
                    if "/summary?" in url:payload={"events":[payload.get("header",{})]}
                    espn=espn_score(payload,r)
                    if espn is not None:
                        evidence[url]=espn
                        break
                except (ValueError,KeyError,TypeError,IndexError,OSError,AttributeError) as exc:
                    errors.append("ESPN: "+str(exc)[:80])
            if not any("espn.com" in u for u in evidence):
                errors.append("ESPN final or halftime evidence unavailable")
            if len(evidence)<2:
                codes={"E0":"en.1","E1":"en.2","D1":"de.1","SP1":"es.1","I1":"it.1","F1":"fr.1","N1":"nl.1","P1":"pt.1","T1":"tr.1"}
                year=csv_day.year if csv_day.month>=7 else csv_day.year-1
                url=f"https://raw.githubusercontent.com/openfootball/football.json/master/{year}-{str(year+1)[-2:]}/{codes[r['league']]}.json"
                try:
                    if url not in cache:cache[url]=json.loads(reader(url))
                    candidates=[m for m in cache[url]["matches"] if m.get("date")==csv_day.isoformat() and team_key(r["league"],m["team1"])==team_key(r["league"],r["home"]) and team_key(r["league"],m["team2"])==team_key(r["league"],r["away"])]
                    if len(candidates)==1:
                        score=candidates[0].get("score",{})
                        ht,ft=score["ht"],score["ft"]
                        outcomes(ht,ft)
                        evidence[url]=(ht,ft)
                    else:errors.append("OpenFootball absent or ambiguous")
                except (ValueError,KeyError,TypeError,IndexError,OSError,AttributeError) as exc:
                    errors.append("OpenFootball: "+str(exc)[:80])
            if len(evidence)<2:
                if len(evidence)==1:
                    source,(ht,ft)=next(iter(evidence.items()))
                    item.update(status="provisional",ht=ht,ft=ft,sources=[source],reason="Second independent source pending",sourceDiagnostics=errors)
                else:
                    item.update(status="unverified",reason="; ".join(errors)[:180])
            elif any(v!=next(iter(evidence.values())) for v in evidence.values()):
                item.update(status="conflict",evidence=evidence)
            else:
                ht,ft=next(iter(evidence.values()))
                item.update(status="verified",ht=ht,ft=ft,metrics=evaluate(r,ht,ft),sources=list(evidence))
        except (ValueError,KeyError,TypeError,IndexError,OSError,AttributeError) as exc:
            item.update(status="unverified",reason=str(exc)[:180])
        counts[item["status"]]+=1;rows.append(item)
    # Report completed single-source matches separately from corroborated results.
    # Never include conflicts, unfinished fixtures or missing halftime scores.
    observed=[]
    market_stats={k:[] for k in sorted(MARKETS)}
    for item in rows:
        if item["status"] not in ("verified","provisional"):continue
        record=archive["records"][item["id"]]
        observed.append(evaluate(record,item["ht"],item["ft"]))
        _,actual=outcomes(item["ht"],item["ft"])
        for k in market_stats:
            p=record["challengerGoals"][k]
            y=int(actual[k])
            market_stats[k].append((p,y))
    observed_n=len(observed)
    observed_summary={"matches":observed_n,"verified":counts["verified"],"singleSource":counts["provisional"],"metrics":{k:sum(r[k] for r in observed)/observed_n for k in ("top1","secondOnly","top2")} if observed_n else None}
    observed_summary["markets"]={k:{"matches":len(v),"accuracy":sum((p>=.5)==bool(y) for p,y in v)/len(v),"eventRate":sum(y for p,y in v)/len(v),"meanProbability":sum(p for p,y in v)/len(v),"brier":sum((p-y)**2 for p,y in v)/len(v)} for k,v in market_stats.items() if v}
    # Diagnose first-half versus full-time errors independently, without changing forecasts.
    diagnostic={k:{"matches":0,"htHits":0,"ftHits":0,"jointHits":0,"htMissFtHit":0,"htHitFtMiss":0,"expectedHtHits":0.0} for k in ("H","D","A")}
    for item in rows:
        if item["status"] not in ("verified","provisional"):continue
        row=archive["records"][item["id"]]
        actual,_=outcomes(item["ht"],item["ft"])
        predicted=max(row["htft"],key=row["htft"].get)
        bucket=diagnostic[predicted[0]]
        h=predicted[0]==actual[0]; f=predicted[1]==actual[1]
        bucket["matches"]+=1
        bucket["htHits"]+=int(h);bucket["ftHits"]+=int(f)
        bucket["jointHits"]+=int(h and f)
        bucket["htMissFtHit"]+=int(not h and f)
        bucket["htHitFtMiss"]+=int(h and not f)
        bucket["expectedHtHits"]+=sum(v for k,v in row["htft"].items() if k[0]==predicted[0])
    for bucket in diagnostic.values():
        n=bucket["matches"]
        bucket["htAccuracy"]=bucket["htHits"]/n if n else None
        bucket["ftAccuracy"]=bucket["ftHits"]/n if n else None
        bucket["meanHtProbability"]=bucket["expectedHtHits"]/n if n else None
    observed_summary["halfErrorDiagnostic"]=diagnostic
    # Reliability by confidence band; keep verified and single-source scopes separate.
    confidence_bands={}
    for scope,statuses in (("verified_only",("verified",)),("observed",("verified","provisional"))):
        bins={str(i):{"matches":0,"hits":0,"probabilitySum":0.0} for i in range(10)}
        for item in rows:
            if item["status"] not in statuses:continue
            record=archive["records"][item["id"]]
            actual,_=outcomes(item["ht"],item["ft"])
            pick=max(record["htft"],key=record["htft"].get)
            p=record["htft"][pick]
            bucket=bins[str(min(9,int(p*10)))]
            bucket["matches"]+=1;bucket["hits"]+=int(pick==actual);bucket["probabilitySum"]+=p
        for bucket in bins.values():
            n=bucket["matches"]
            bucket["accuracy"]=bucket["hits"]/n if n else None
            bucket["meanProbability"]=bucket["probabilitySum"]/n if n else None
        confidence_bands[scope]=bins
    observed_summary["top1ConfidenceBands"]=confidence_bands
    settled=[r["metrics"] for r in rows if r["status"]=="verified"]
    n=len(settled)
    summary=None if not n else {**{k:sum(r[k] for r in settled)/n for k in ("top1","secondOnly","top2")},**{m:{k:sum(r[m][k] for r in settled)/n for k in sorted(MARKETS)} for m in ("baselineBrier","challengerBrier")}}
    by_model={}
    for item in rows:
        record=archive["records"][item["id"]]
        version=record["modelVersion"]
        group=by_model.setdefault(version,{"archived":0,"verified":0,"top1Hits":0,"top2Hits":0,"leagues":{}})
        league=group["leagues"].setdefault(record["league"],{"archived":0,"verified":0,"top1Hits":0,"top2Hits":0})
        for bucket in (group,league):
            bucket["archived"]+=1
            if item["status"]=="verified":
                bucket["verified"]+=1
                bucket["top1Hits"]+=item["metrics"]["top1"]
                bucket["top2Hits"]+=item["metrics"]["top2"]
    for group in by_model.values():
        for bucket in [group,*group["leagues"].values()]:
            for k in ("top1","top2"):
                bucket[k+"Rate"]=bucket[k+"Hits"]/bucket["verified"] if bucket["verified"] else None
    return {"mode":"research_only","productionApproved":False,"updatedAt":now.isoformat(),"archived":len(rows),"settled":n,"counts":dict(counts),"observedCompleted":observed_summary,"metrics":summary,"byModel":by_model,"rows":rows}

if __name__=="__main__":
    p=Path("htft_prospective_archive.json")
    archive=json.loads(p.read_text())
    matches=load_matches(leagues=list(ESPN))
    result=report(archive,matches,datetime.now(timezone.utc))
    Path("htft_prospective_performance.json").write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n")
    print(json.dumps({k:v for k,v in result.items() if k!="rows"}))
    v2path=Path("htft_v2_archive.json")
    if not v2path.exists():
        v2path.write_text(json.dumps({"mode":"research_only","productionApproved":False,"records":{}})+"\n")
    v2=report(json.loads(v2path.read_text()),matches,datetime.now(timezone.utc))
    # Compare identical completed fixtures, excluding ambiguous or conflicting scores.
    first={r["id"]:r for r in result["rows"] if r["status"] in ("verified","provisional")}
    second={r["id"]:r for r in v2["rows"] if r["status"] in ("verified","provisional")}
    v2archive=json.loads(v2path.read_text())["records"]
    common=[]
    paired_time_gaps=[]
    same_capture=[]
    for ident in sorted(first.keys() & second.keys()):
        x,y=first[ident],second[ident]
        old,new=archive["records"][ident],v2archive[ident]
        if any(old.get(k)!=new.get(k) for k in ("league","eventId","home","away","kickoff")):continue
        if x["ht"]!=y["ht"] or x["ft"]!=y["ft"]:continue
        pair=(evaluate(old,x["ht"],x["ft"]),evaluate(new,y["ht"],y["ft"]))
        common.append(pair)
        gap=abs((timestamp(old["generatedAt"])-timestamp(new["generatedAt"])).total_seconds())
        paired_time_gaps.append(gap)
        if gap==0:same_capture.append(pair)
    n=len(common)
    comparison={"matches":n,"productionApproved":False,"models":{}}
    for i,name in enumerate(("original","eloV2")):
        comparison["models"][name]={"top1":sum(v[i]["top1"] for v in common)/n if n else None,"top2":sum(v[i]["top2"] for v in common)/n if n else None,"marketBrier":{k:sum(v[i]["challengerBrier"][k] for v in common)/n for k in sorted(MARKETS)} if n else {}}
    comparison["captureTiming"]={"sameTimestamp":len(same_capture),"differentTimestamp":n-len(same_capture),"maxGapHours":max(paired_time_gaps)/3600 if n else None,"sameTimestampModels":{name:{"top1":sum(v[i]["top1"] for v in same_capture)/len(same_capture),"top2":sum(v[i]["top2"] for v in same_capture)/len(same_capture)} for i,name in enumerate(("original","eloV2"))} if same_capture else {},"sameTimestampDoesNotProveSameInputs":True}
    # Evaluate frozen half-model challengers against V2 on exactly the same matches.
    # No retroactive forecasts: older records without halfResearch are excluded.
    import math
    research_path=Path("htft_half_research_archive.json")
    if not research_path.exists():
        research_path.write_text(json.dumps({"mode":"research_only","productionApproved":False,"records":{}})+"\n")
    research_archive=json.loads(research_path.read_text())
    research_report=report(research_archive,matches,datetime.now(timezone.utc))
    research_completed={r["id"]:r for r in research_report["rows"] if r["status"] in ("verified","provisional")}
    half_comparison={}
    state_path=Path("htft_half_state_archive.json")
    state_archive=json.loads(state_path.read_text()) if state_path.exists() else {"mode":"research_only","productionApproved":False,"records":{}}
    state_report=report(state_archive,matches,datetime.now(timezone.utc))
    blend_path=Path("htft_blend_archive.json")
    blend_archive=json.loads(blend_path.read_text()) if blend_path.exists() else {"mode":"research_only","productionApproved":False,"records":{}}
    blend_report=report(blend_archive,matches,datetime.now(timezone.utc))
    triple_path=Path("htft_state_blend_archive.json")
    triple_archive=json.loads(triple_path.read_text()) if triple_path.exists() else {"mode":"research_only","productionApproved":False,"records":{}}
    triple_report=report(triple_archive,matches,datetime.now(timezone.utc))
    multiscale_path=Path("htft_multiscale_archive.json")
    multiscale_archive=json.loads(multiscale_path.read_text()) if multiscale_path.exists() else {"mode":"research_only","productionApproved":False,"records":{}}
    multiscale_report=report(multiscale_archive,matches,datetime.now(timezone.utc))
    observed_half_comparison={}
    for name in ("recentVenue","xgRecentVenue","halfState","sameInputBlend","stateAwareBlend","multiScaleHalfBlend","multiScaleXgBlend","goalHistoryProxyBlend","adaptiveConsensus"):
        selected=triple_archive if name=="stateAwareBlend" else blend_archive if name=="sameInputBlend" else state_archive if name=="halfState" else research_archive
        selected_report=triple_report if name=="stateAwareBlend" else blend_report if name=="sameInputBlend" else state_report if name=="halfState" else research_report
        if name in ("multiScaleHalfBlend","multiScaleXgBlend","adaptiveConsensus"):
            selected,selected_report=multiscale_archive,multiscale_report
        for statuses,scope,destination in ((("verified",),"verified_only",half_comparison),(("verified","provisional"),"verified_and_single_source",observed_half_comparison)):
            completed={r["id"]:r for r in selected_report["rows"] if r["status"] in statuses}
            pairs=[]
            for ident,item in completed.items():
                row=selected["records"][ident]
                candidate=row.get("halfResearch",{}).get(name)
                if not isinstance(candidate,dict) or candidate.get("productionApproved") is not False:continue
                probs=candidate.get("htft",{});goals=candidate.get("goals",{})
                if set(probs)!=set(row["htft"]) or set(goals)!=set(MARKETS):continue
                if not all(type(v) in (int,float) and math.isfinite(v) and 0<=v<=1 for v in [*probs.values(),*goals.values()]):continue
                if abs(sum(probs.values())-1)>1e-8:continue
                actual,_=outcomes(item["ht"],item["ft"])
                def measure(r):
                    m=evaluate(r,item["ht"],item["ft"])
                    m["logLoss"]=-math.log(max(1e-15,r["htft"][actual]))
                    m["multiclassBrier"]=sum((v-int(k==actual))**2 for k,v in r["htft"].items())
                    m["top1Confidence"]=max(r["htft"].values())
                    m["top2Confidence"]=sum(sorted(r["htft"].values(),reverse=True)[:2])
                    return m
                pairs.append((measure(row),measure(dict(row,htft=probs,challengerGoals=goals))))
            n=len(pairs)
            metrics={}
            for i,label in enumerate(("eloV2","challenger")):
                metrics[label]={"top1":sum(v[i]["top1"] for v in pairs)/n if n else None,"top2":sum(v[i]["top2"] for v in pairs)/n if n else None,"logLoss":sum(v[i]["logLoss"] for v in pairs)/n if n else None,"marketBrier":{k:sum(v[i]["challengerBrier"][k] for v in pairs)/n for k in sorted(MARKETS)} if n else {}}
            for i,label in enumerate(("eloV2","challenger")):
                metrics[label]["multiclassBrier"]=sum(v[i]["multiclassBrier"] for v in pairs)/n if n else None
                metrics[label]["meanTop1Confidence"]=sum(v[i]["top1Confidence"] for v in pairs)/n if n else None
                metrics[label]["meanTop2Confidence"]=sum(v[i]["top2Confidence"] for v in pairs)/n if n else None
                metrics[label]["top1CalibrationGap"]=metrics[label]["meanTop1Confidence"]-metrics[label]["top1"] if n else None
                metrics[label]["top2CalibrationGap"]=metrics[label]["meanTop2Confidence"]-metrics[label]["top2"] if n else None
            settlement_counts=Counter(item["status"] for item in selected_report["rows"] if name in selected["records"][item["id"]].get("halfResearch",{}))
            settlement_counts["eligibleExcludedFromComparison"]=sum(settlement_counts[k] for k in statuses)-n
            destination[name]={"archived":sum(name in r.get("halfResearch",{}) for r in selected["records"].values()),"matches":n,"settlementScope":scope,"settlementCounts":dict(settlement_counts),"models":metrics,"productionApproved":False}
    # Measure first-half draw calibration without changing frozen predictions.
    draw_diagnostics={}
    frozen_v2=json.loads(v2path.read_text())["records"]
    for scope,statuses in (("verified_only",("verified",)),("observed",("verified","provisional"))):
        samples=[]
        for item in v2["rows"]:
            if item["status"] not in statuses:continue
            row=frozen_v2.get(item["id"])
            if not row:continue
            probs=row["htft"]
            if set(probs)!={a+b for a in "HDA" for b in "HDA"}:continue
            if any(not math.isfinite(v) or not 0<=v<=1 for v in probs.values()) or abs(sum(probs.values())-1)>1e-8:continue
            p=sum(v for k,v in probs.items() if k[0]=="D")
            y=int(item["ht"][0]==item["ht"][1])
            samples.append((p,y))
        n=len(samples)
        draw_diagnostics[scope]={"matches":n,"predictedDrawRate":sum(p for p,y in samples)/n if n else None,"actualDrawRate":sum(y for p,y in samples)/n if n else None,"brier":sum((p-y)**2 for p,y in samples)/n if n else None}
    v2["halfTimeDrawDiagnostics"]=draw_diagnostics
    # Ranking diagnostics on frozen predictions; never rewrite historical picks.
    ranking={}
    frozen=json.loads(v2path.read_text())["records"]
    for scope,statuses in (("verified_only",("verified",)),("observed",("verified","provisional"))):
        bands={label:{"matches":0,"first":0,"secondOnly":0} for label in ("0-5pp","5-10pp","over10pp")}
        for item in v2["rows"]:
            if item["status"] not in statuses or item["id"] not in frozen:continue
            probs=frozen[item["id"]]["htft"]
            if set(probs)!={a+b for a in "HDA" for b in "HDA"} or any(not math.isfinite(v) or not 0<=v<=1 for v in probs.values()) or abs(sum(probs.values())-1)>1e-8:continue
            ranked=sorted(probs,key=probs.get,reverse=True)
            gap=probs[ranked[0]]-probs[ranked[1]]
            band=bands["0-5pp" if gap<=.05 else "5-10pp" if gap<=.10 else "over10pp"]
            actual,_=outcomes(item["ht"],item["ft"])
            band["matches"]+=1
            band["first"]+=int(ranked[0]==actual)
            band["secondOnly"]+=int(ranked[1]==actual)
        ranking[scope]=bands
    v2["rankingGapDiagnostics"]=ranking
    v2["halfResearchObservedComparison"]=observed_half_comparison
    v2["halfResearchComparison"]=half_comparison
    v2["halfResearchArchived"]=len(research_archive["records"])
    result["pairedComparison"]=comparison
    v2["pairedComparison"]=comparison
    Path("htft_prospective_performance.json").write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n")
    Path("htft_v2_performance.json").write_text(json.dumps(v2,ensure_ascii=False,indent=2)+"\n")
    print("HTFT_V2",json.dumps({k:v for k,v in v2.items() if k!="rows"}))

