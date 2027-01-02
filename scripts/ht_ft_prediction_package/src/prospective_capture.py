"""Generate isolated pre-match HT/FT research records from the existing fixture feed."""
import json
import sys
from pathlib import Path
from datetime import datetime, timezone, timedelta
from collections import Counter, defaultdict
from zoneinfo import ZoneInfo
import pandas as pd
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from bayes_daily_shadow import LEAGUES, team_key
from data_loader import load_matches
from features import get_features_for_match
from models.predictor import predict_all_models
from models.opponent_research import opponent_markets
from prospective_archive import merge, timestamp, MARKETS

TR=ZoneInfo("Europe/Istanbul")

def enriched_half_distribution(preview, history, home, away, *, recent_venue=False, window=20, decay_days=45):
    """Allocate frozen full-match means using prior half-specific scoring shares."""
    import math
    means=preview["expectedGoals"]
    if len(means)!=2 or not all(math.isfinite(v) and 0<=v<=10 for v in means):raise ValueError("means")
    def share(team, scored):
        rows=history.loc[(history.home==team)|(history.away==team)].tail(10)
        if len(rows)<10:raise ValueError("half history")
        first=total=0.
        for x in rows.itertuples():
            own_home=x.home==team
            use_home=own_home if scored else not own_home
            first+=x.ht_hg if use_home else x.ht_ag
            total+=x.ft_hg if use_home else x.ft_ag
        return (first+4.5)/(total+10)
    def weighted_share(team,scored,venue):
        import math
        rows=history.loc[(history.home==team)|(history.away==team)].tail(window)
        latest=history.date.max()
        first=total=0.
        for x in rows.itertuples():
            own_home=x.home==team
            use_home=own_home if scored else not own_home
            weight=math.exp(-math.log(2)*max(0,(latest-x.date).days)/decay_days)
            weight*=1.5 if own_home==venue else .75
            first+=weight*(x.ht_hg if use_home else x.ht_ag)
            total+=weight*(x.ft_hg if use_home else x.ft_ag)
        return (first+4.5)/(total+10)
    if recent_venue:
        fractions=[(weighted_share(home,True,True)+weighted_share(away,False,False))/2,(weighted_share(away,True,False)+weighted_share(home,False,True))/2]
    else:
        fractions=[(share(home,True)+share(away,False))/2,(share(away,True)+share(home,False))/2]
    first=[m*f for m,f in zip(means,fractions)]
    second=[m-v for m,v in zip(means,first)]
    def mass(l):
        p=[math.exp(-l)]
        for i in range(1,31):p.append(p[-1]*l/i)
        return p
    def diff_dist(means):
        a,b=map(mass,means)
        out=defaultdict(float)
        for i,x in enumerate(a):
            for j,y in enumerate(b):out[i-j]+=x*y
        return out
    sign=lambda n:"H" if n>0 else "A" if n<0 else "D"
    htft={a+b:0. for a in "HDA" for b in "HDA"}
    for d,p in diff_dist(first).items():
        for e,q in diff_dist(second).items():htft[sign(d)+sign(d+e)]+=p*q
    z=sum(htft.values())
    htft={k:v/z for k,v in htft.items()}
    goals={}
    for prefix,(h,a) in (("ht",first),("sh",second)):
        goals[prefix+"_btts_yes"]=(1-math.exp(-h))*(1-math.exp(-a))
        l=h+a
        for n,suffix in ((0,"05"),(1,"15"),(2,"25")):
            goals[prefix+"_over_"+suffix]=max(0.,1-sum(math.exp(-l)*l**i/math.factorial(i) for i in range(n+1)))
    x,y=goals["ht_btts_yes"],goals["sh_btts_yes"]
    goals["both_halves_btts_yes"]=x*y
    goals["both_halves_btts_no"]=(1-x)*(1-y)
    return htft,goals

def state_adjusted_half_distribution(preview, history, home, away):
    """Prematch scenario mixture: learn second-half scoring by halftime state."""
    import math
    means=preview["expectedGoals"]
    if len(means)!=2 or not all(math.isfinite(v) and 0<=v<=10 for v in means):raise ValueError("means")
    def share(team, scored):
        rows=history.loc[(history.home==team)|(history.away==team)].tail(20)
        if len(rows)<10:raise ValueError("half history")
        first=total=0.
        for x in rows.itertuples():
            own=x.home==team
            use=own if scored else not own
            first+=x.ht_hg if use else x.ht_ag
            total+=x.ft_hg if use else x.ft_ag
        return (first+4.5)/(total+10)
    fractions=[(share(home,True)+share(away,False))/2,(share(away,True)+share(home,False))/2]
    first=[m*f for m,f in zip(means,fractions)]
    second=[m-v for m,v in zip(means,first)]
    # League historical state rates, shrunk toward unconditional second-half rates.
    sign=lambda n:"H" if n>0 else "A" if n<0 else "D"
    buckets={k:[] for k in "HDA"}
    for x in history.tail(1000).itertuples():
        buckets[sign(x.ht_hg-x.ht_ag)].append((x.sh_hg,x.sh_ag))
    allrows=[v for rows in buckets.values() for v in rows]
    if len(allrows)<100:raise ValueError("league history")
    avg=[sum(v[i] for v in allrows)/len(allrows) for i in range(2)]
    if min(avg)<=0:raise ValueError("league rates")
    rates={k:[second[i]*max(.65,min(1.5,(sum(v[i] for v in rows)+40*avg[i])/(len(rows)+40)/avg[i])) for i in range(2)] for k,rows in buckets.items()}
    def mass(l):
        p=[math.exp(-l)]
        for i in range(1,31):p.append(p[-1]*l/i)
        z=sum(p)
        return [v/z for v in p]
    htft={a+b:0. for a in "HDA" for b in "HDA"}
    goals={k:0. for k in MARKETS}
    for h,p in enumerate(mass(first[0])):
        for a,q in enumerate(mass(first[1])):
            w=p*q
            if w<1e-14:continue
            state=sign(h-a)
            for sh,u in enumerate(mass(rates[state][0])):
                for sa,v in enumerate(mass(rates[state][1])):
                    weight=w*u*v
                    if weight<1e-16:continue
                    htft[state+sign(h+sh-a-sa)]+=weight
                    b1,b2=h>0 and a>0,sh>0 and sa>0
                    goals["ht_btts_yes"]+=weight*b1
                    goals["sh_btts_yes"]+=weight*b2
                    goals["both_halves_btts_yes"]+=weight*(b1 and b2)
                    goals["both_halves_btts_no"]+=weight*(not b1 and not b2)
                    for prefix,total in (("ht",h+a),("sh",sh+sa)):
                        for n,suffix in ((0,"05"),(1,"15"),(2,"25")):
                            goals[prefix+"_over_"+suffix]+=weight*(total>n)
    z=sum(htft.values())
    return {k:v/z for k,v in htft.items()},{k:min(1.,max(0.,v/z)) for k,v in goals.items()}

def half_model_challengers(preview,history,home,away):
    """Research alternatives on the same prematch history; never overwrite frozen V2."""
    result={}
    result["halfState"]=state_adjusted_half_distribution(preview,history,home,away)
    result["recentVenue"]=enriched_half_distribution(preview,history,home,away,recent_venue=True)
    xg=preview.get("xgResearch") or {}
    if xg.get("source")=="pitchapi_lightgbm_calibrated" and xg.get("productionApproved") is False:
        rates=xg.get("expectedGoals")
        import math
        if isinstance(rates,list) and len(rates)==2 and all(type(v) in (int,float) and math.isfinite(v) and .15<=v<=4 for v in rates):
            result["xgRecentVenue"]=enriched_half_distribution({"expectedGoals":rates},history,home,away,recent_venue=True)
    # Fixed-weight mixture of coherent distributions on identical prematch inputs.
    base=enriched_half_distribution(preview,history,home,away)
    recent=result["recentVenue"]
    result["sameInputBlend"]=tuple({k:0.5*v+0.5*recent[i][k] for k,v in part.items()} for i,part in enumerate(base))
    # Fixed multiscale challenger: no fitting to the prospective evaluation set.
    scales=[enriched_half_distribution(preview,history,home,away,recent_venue=True,window=w,decay_days=d) for w,d in ((5,20),(10,35),(20,60))]
    result["multiScaleHalfBlend"]=tuple({k:sum(part[i][k] for part in scales)/len(scales) for k in scales[0][i]} for i in range(2))
    if "xgRecentVenue" in result:
        xg_part=result["xgRecentVenue"]
        multi=result["multiScaleHalfBlend"]
        result["multiScaleXgBlend"]=tuple({k:.75*v+.25*xg_part[i][k] for k,v in part.items()} for i,part in enumerate(multi))
    # Independent goal-history proxy, not shot-location xG. Shrink venue rates
    # toward league averages and preserve the existing V2 and xG comparators.
    league=history.tail(1000)
    if len(league)>=100:
        lh,la=float(league.ft_hg.mean()),float(league.ft_ag.mean())
        if min(lh,la)>.15:
            def rate(team,venue,scored,prior):
                rows=history.loc[history.home==team if venue else history.away==team].tail(20)
                if len(rows)<5:return None
                col="ft_hg" if venue==scored else "ft_ag"
                return (float(rows[col].sum())+10*prior)/(len(rows)+10)
            factors=[rate(home,True,True,lh),rate(away,False,False,lh),rate(away,False,True,la),rate(home,True,False,la)]
            if all(v is not None for v in factors):
                rates=[max(.15,min(4.,factors[0]*factors[1]/lh)),max(.15,min(4.,factors[2]*factors[3]/la))]
                proxy=enriched_half_distribution({"expectedGoals":rates},history,home,away,recent_venue=True)
                multi=result["multiScaleHalfBlend"]
                result["goalHistoryProxyBlend"]=tuple({k:.75*v+.25*proxy[i][k] for k,v in part.items()} for i,part in enumerate(multi))
    # Compare a state-aware mixture on exactly the same inputs; keep V1 blend frozen.
    state=result["halfState"]
    result["stateAwareBlend"]=tuple({k:(v+recent[i][k]+state[i][k])/3 for k,v in part.items()} for i,part in enumerate(base))
    # Keep the enriched V2 comparator on exactly the same input snapshot.
    result["sameInputV2"]=base
    # Equal weights across distinct model families, not correlated variants.
    # xG replaces the multiscale family when available, rather than double counting it.
    families=[base,result["stateAwareBlend"],result.get("multiScaleXgBlend",result["multiScaleHalfBlend"])]
    result["familyConsensus"]=tuple({k:sum(part[i][k] for part in families)/len(families) for k in base[i]} for i in range(2))
    return {k:{"htft":v[0],"goals":v[1],"productionApproved":False} for k,v in result.items()}

def adaptive_family_weights(archive, report, now, use_xg, use_proxy=False, league=None):
    """Fit only on already observed, pre-match frozen records; shrink small samples."""
    import math
    keys=["sameInputV2","stateAwareBlend","multiScaleXgBlend" if use_xg else "multiScaleHalfBlend"]
    if use_proxy:keys.append("goalHistoryProxyBlend")
    equal=[1/len(keys)]*len(keys)
    losses=[0.0]*len(keys)
    n=0
    if any(d.get("mode")!="research_only" or d.get("productionApproved") is not False for d in (archive,report)):
        return keys,equal,0
    if not timestamp(report["updatedAt"])<=now:
        return keys,equal,0
    outcomes={r["id"]:r for r in report.get("rows",[])}
    for ident,r in archive.get("records",{}).items():
        if league is not None and r.get("league")!=league:continue
        x=outcomes.get(ident,{})
        try:
            if not timestamp(r["generatedAt"])<timestamp(r["kickoff"])<now-timedelta(hours=3):continue
            if x.get("status") not in ("verified","provisional") or len(x.get("sources",[]))<(2 if x["status"]=="verified" else 1):continue
            ht,ft=x["ht"],x["ft"]
            if any(len(z)!=2 or any(type(v) is not int or v<0 for v in z) for z in (ht,ft)) or any(a>b for a,b in zip(ht,ft)):continue
            sign=lambda z:"H" if z[0]>z[1] else "A" if z[0]<z[1] else "D"
            actual=sign(ht)+sign(ft)
            # Recover the frozen enriched V2 comparator from legacy records.
            research=r["halfResearch"]
            if r.get("modelVersion")!="htft-elo-shots-half-v2":continue
            models=[research[k] if k in research else {"htft":r["htft"],"productionApproved":False} if k=="sameInputV2" else research[k] for k in keys]
            if any(m.get("productionApproved") is not False for m in models):continue
            ps=[m["htft"] for m in models]
            if any(set(p)!={a+b for a in "HDA" for b in "HDA"} or any(not math.isfinite(v) or not 0<=v<=1 for v in p.values()) or abs(sum(p.values())-1)>1e-8 for p in ps):continue
            for i,p in enumerate(ps):losses[i]-=math.log(max(1e-12,p[actual]))
            n+=1
        except (KeyError,ValueError,TypeError,AttributeError):continue
    if n<50:return keys,equal,n
    scores=[math.exp(-2*(v-min(losses))/n) for v in losses]
    shrink=n/(n+100)
    return keys,[(1-shrink)/len(keys)+shrink*v/sum(scores) for v in scores],n

def valid_preview_evidence(preview, cutoff):
    """Require actual recent pre-cutoff match evidence for both teams."""
    try:
        for side in ("home","away"):
            e=preview["inputEvidence"][side]
            day=pd.Timestamp(e["historyThrough"])
            if not cutoff-pd.Timedelta(days=21)<=day<cutoff:return False
            if type(e["goalsSample"]) is not int or e["goalsSample"]<10:return False
            if type(e["shotsOnTargetSample"]) is not int or e["shotsOnTargetSample"]<5:return False
        return True
    except (ValueError,TypeError,KeyError,AttributeError):
        return False

def generate(daily, matches, now, clock, preview=None):
    previews=defaultdict(list)
    if preview and preview.get("mode")=="research_only" and preview.get("productionApproved") is False and preview.get("model")=="elo_shots_poisson_frozen":
        for p in preview.get("forecasts",[]):previews[str(p.get("eventId"))].append(p)

    cutoff=pd.Timestamp(now.astimezone(TR).date())
    matches=matches.loc[(matches.date<cutoff)&(matches.sh_hg>=0)&(matches.sh_ag>=0)&(matches.ht_hg>=0)&(matches.ht_ag>=0)].copy()
    matches=matches.drop_duplicates()
    keys=["league","date","home","away"]
    matches=matches.loc[~matches.duplicated(keys,keep=False)].sort_values("date")
    rows=[]; skips=Counter(); seen=set()
    for f in daily.get("upcoming",[]):
        try:
            kickoff=timestamp(f["fixtureKickoff"])
            if not now<kickoff<=now+timedelta(days=7):continue
            if f.get("fixtureSource")!="ESPN" or not str(f["fixtureEventId"]).isdigit():raise ValueError("fixture")
            league=LEAGUES[f["league"]]
            event=str(f["fixtureEventId"])
            key=(league,event)
            if key in seen:continue
            h,a=f["match"].split(" – ")
            history=matches.loc[matches.league==league]
            if len(history)<100:skips["league_history"]+=1;continue
            names=defaultdict(set)
            for t in set(history.home)|set(history.away):
                names[team_key(league,t)].add(t)
            hs,aws=names[team_key(league,h)],names[team_key(league,a)]
            if len(hs)!=1 or len(aws)!=1:skips["unmatched_team"]+=1;continue
            home,away=next(iter(hs)),next(iter(aws))
            if home==away:raise ValueError("team identity")
            # Check actual score content, not the nominal history cutoff.
            if history.date.max()<cutoff-pd.Timedelta(days=21):
                skips["stale_league_history"]+=1;continue
            if any(history.loc[(history.home==t)|(history.away==t),"date"].max()<cutoff-pd.Timedelta(days=21) for t in (home,away)):
                skips["stale_history"]+=1;continue
            features=get_features_for_match(history,home,away)
            if not features["sufficient_data"]:skips["insufficient_history"]+=1;continue
            baseline=predict_all_models(features)
            challenger=opponent_markets(features,history,home,away)
            if baseline["status"]!="OK" or challenger is None:skips["model_unavailable"]+=1;continue
            research={}
            version="htft-baseline-opponent90-v1"
            htft=baseline["ensemble_htft"]
            candidates=[p for p in previews[event] if p.get("league")==f["league"] and p.get("match")==f["match"] and timestamp(p["kickoff"])==kickoff and timestamp(p["generatedAt"])<=now and timestamp(p["generatedAt"])<kickoff and p.get("historyCutoffExclusive")==str(cutoff.date())]
            if len(candidates)==1 and not valid_preview_evidence(candidates[0],cutoff):
                skips["preview_evidence_missing_or_stale"]+=1
                candidates=[]
            if len(candidates)==1:
                try:
                    htft,challenger=enriched_half_distribution(candidates[0],history,home,away)
                    version="htft-elo-shots-half-v2"
                    try:
                        research=half_model_challengers(candidates[0],history,home,away)
                        research["sameInputOriginal"]={"htft":{k:float(v) for k,v in baseline["ensemble_htft"].items()},"goals":{k:float(baseline["poisson"][k]) for k in sorted(MARKETS)},"productionApproved":False}
                    except (ValueError,TypeError,KeyError,AttributeError):skips["half_challenger_unavailable"]+=1
                except (ValueError,TypeError,KeyError):skips["enriched_half_unavailable"]+=1
            stamp=clock()
            if stamp>=kickoff:skips["started"]+=1;continue
            rows.append({"league":league,"eventId":event,"home":home,"away":away,"fixtureHome":h,"fixtureAway":a,
                         "kickoff":kickoff.isoformat(),"generatedAt":stamp.isoformat(),"historyCutoffExclusive":str(cutoff.date()),
                         "historyThrough":str(history.date.max().date()),
                         "teamHistoryThrough":{side:str(history.loc[(history.home==t)|(history.away==t),"date"].max().date()) for side,t in (("home",home),("away",away))},
                         "modelVersion":version,"halfResearch":research,"htft":{k:float(v) for k,v in htft.items()},
                         "baselineGoals":{k:float(baseline["poisson"][k]) for k in sorted(MARKETS)},
                         "challengerGoals":{k:float(challenger[k]) for k in sorted(MARKETS)}})
            seen.add(key)
        except (ValueError,KeyError,TypeError,AttributeError):skips["invalid_fixture"]+=1
    return rows,dict(skips)

if __name__=="__main__":
    now=datetime.now(timezone.utc)
    clock=lambda:datetime.now(timezone.utc)
    daily=json.loads(Path("daily.json").read_text())
    matches=load_matches(leagues=list(LEAGUES.values()))
    preview_path=Path("current_exact_score_preview.json")
    preview=json.loads(preview_path.read_text()) if preview_path.exists() else None
    rows,skips=generate(daily,matches,now,clock,preview)
    p=Path("htft_prospective_archive.json")
    old=json.loads(p.read_text()) if p.exists() else {"mode":"research_only","productionApproved":False,"records":{}}
    stamp=clock()
    rows=[r for r in rows if timestamp(r["kickoff"])>stamp+timedelta(minutes=5)]
    # Keep existing fixture keys immutable. Store second model in its own ledger.
    # Separate append-only capture of experimental forecasts, even if V2
    # already has a frozen prediction for this fixture.
    research_path=Path("htft_half_research_archive.json")
    research_old=json.loads(research_path.read_text()) if research_path.exists() else {"mode":"research_only","productionApproved":False,"records":{}}
    research_rows=[r for r in rows if r["modelVersion"]=="htft-elo-shots-half-v2" and r.get("halfResearch")]
    blend_path=Path("htft_blend_archive.json")
    blend_old=json.loads(blend_path.read_text()) if blend_path.exists() else {"mode":"research_only","productionApproved":False,"records":{}}
    blend=merge(blend_old,[r for r in research_rows if "sameInputBlend" in r["halfResearch"]],stamp)
    blend_path.write_text(json.dumps(blend,ensure_ascii=False,indent=2,sort_keys=True)+"\n")
    triple_path=Path("htft_state_blend_archive.json")
    triple_old=json.loads(triple_path.read_text()) if triple_path.exists() else {"mode":"research_only","productionApproved":False,"records":{}}
    triple=merge(triple_old,[r for r in research_rows if "stateAwareBlend" in r["halfResearch"]],stamp)
    triple_path.write_text(json.dumps(triple,ensure_ascii=False,indent=2,sort_keys=True)+"\n")
    state_path=Path("htft_half_state_archive.json")
    state_old=json.loads(state_path.read_text()) if state_path.exists() else {"mode":"research_only","productionApproved":False,"records":{}}
    state=merge(state_old,[r for r in research_rows if "halfState" in r["halfResearch"]],stamp)
    state_path.write_text(json.dumps(state,ensure_ascii=False,indent=2,sort_keys=True)+"\n")
    print(json.dumps({"halfStateArchived":len(state["records"]),"halfStateAdded":len(state["records"])-len(state_old["records"])}))
    # Append a separately keyed, genuinely new prematch research capture for
    # existing fixtures. Never mutate their original frozen research record.
    supplemental=[]
    for r in research_rows:
        if "multiScaleHalfBlend" not in r["halfResearch"]:continue
        supplemental.append(r)
    research=merge(research_old,research_rows,stamp)
    # Supplemental ledger is separate from immutable original research.
    extra_path=Path("htft_multiscale_archive.json")
    extra_old=json.loads(extra_path.read_text()) if extra_path.exists() else {"mode":"research_only","productionApproved":False,"records":{}}
    report_path=Path("htft_v2_performance.json")
    report=json.loads(report_path.read_text()) if report_path.exists() else {}
    # Freeze both adaptive variants on identical inputs and capture timestamps.
    for use_xg in (False,True):
        for use_proxy in (False,True):
            keys,weights,n=adaptive_family_weights(extra_old,report,stamp,use_xg,use_proxy)
            league_fits={}
            for r in supplemental:
                models=r["halfResearch"]
                if ("multiScaleXgBlend" in models)!=use_xg or not all(k in models for k in keys):continue
                league=r["league"]
                if league not in league_fits:
                    league_fits[league]=adaptive_family_weights(extra_old,report,stamp,use_xg,use_proxy,league=league)
                _,local_weights,local_n=league_fits[league]
                # Pool sparse leagues toward global weights; never fit on future results.
                local_share=local_n/(local_n+100) if local_n>=50 else 0.0
                effective=[(1-local_share)*g+local_share*l for g,l in zip(weights,local_weights)]
                parts=[models[k] for k in keys]
                prediction={field:{k:sum(w*m[field][k] for w,m in zip(effective,parts)) for k in parts[0][field]} for field in ("htft","goals")}
                prediction.update(productionApproved=False,trainingCount=n,leagueTrainingCount=local_n,leagueWeightShare=local_share,weights=dict(zip(keys,effective)))
                models["adaptiveFour" if use_proxy else "adaptiveThree"]=prediction
                models["adaptiveConsensus"]=prediction
    paired_path=Path("htft_adaptive_paired_archive.json")
    paired_old=json.loads(paired_path.read_text()) if paired_path.exists() else {"mode":"research_only","productionApproved":False,"records":{}}
    paired=merge(paired_old,[r for r in supplemental if all(k in r["halfResearch"] for k in ("adaptiveThree","adaptiveFour"))],stamp)
    paired_path.write_text(json.dumps(paired,ensure_ascii=False,indent=2,sort_keys=True)+"\n")
    extra=merge(extra_old,supplemental,stamp)
    extra_path.write_text(json.dumps(extra,ensure_ascii=False,indent=2,sort_keys=True)+"\n")
    # Separate immutable capture for models introduced after the original fixture record.
    proxy_path=Path("htft_goal_proxy_archive.json")
    proxy_old=json.loads(proxy_path.read_text()) if proxy_path.exists() else {"mode":"research_only","productionApproved":False,"records":{}}
    proxy=merge(proxy_old,[r for r in supplemental if "goalHistoryProxyBlend" in r["halfResearch"]],stamp)
    proxy_path.write_text(json.dumps(proxy,ensure_ascii=False,indent=2,sort_keys=True)+"\n")

    research_path.write_text(json.dumps(research,ensure_ascii=False,indent=2,sort_keys=True)+"\n")
    print(json.dumps({"halfResearchArchived":len(research["records"]),"halfResearchAdded":len(research["records"])-len(research_old["records"])}))
    v2path=Path("htft_v2_archive.json")
    v2old=json.loads(v2path.read_text()) if v2path.exists() else {"mode":"research_only","productionApproved":False,"records":{}}
    v2=merge(v2old,[r for r in rows if r["modelVersion"]=="htft-elo-shots-half-v2"],stamp)
    v2path.write_text(json.dumps(v2,ensure_ascii=False,indent=2,sort_keys=True)+"\n")
    print(json.dumps({"v2Archived":len(v2["records"]),"v2Added":len(v2["records"])-len(v2old["records"])}))
    result=merge(old,[r for r in rows if r["modelVersion"]!="htft-elo-shots-half-v2"],stamp)
    p.write_text(json.dumps(result,ensure_ascii=False,indent=2,sort_keys=True)+"\n")
    print(json.dumps({"captured":len(rows),"added":len(result["records"])-len(old["records"]),"archived":len(result["records"]),"skipped":skips}))
