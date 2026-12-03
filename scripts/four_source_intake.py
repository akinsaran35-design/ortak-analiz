"""Bounded research intake. Preserve provider-specific xG; never settle archives."""
import csv,io,json,math,os,hashlib
from datetime import date,datetime,timezone
from urllib.request import Request,urlopen
from urllib.error import HTTPError
from pathlib import Path
XGM="https://raw.githubusercontent.com/ddzyx/xgmind-football-xg-dataset/main/data/european_football_xg_matches.csv"
SB="https://raw.githubusercontent.com/hudl/open-data/master/data/"
OP="https://github.com/nlbair/openplay/releases/download/data-v0.1.0/"
PITCH="https://api.pitchapi.dev/v1/date/"
def read(url,limit=32_000_000,headers=None):
    with urlopen(Request(url,headers={"User-Agent":"OrtakAnalizResearch/1",**(headers or {})}),timeout=40) as response:
        raw=response.read(limit+1)
    if len(raw)>limit:raise ValueError("size_limit")
    return raw
def number(x):
    if x is None or x=="":return None
    if isinstance(x,bool):raise ValueError("boolean metric")
    v=float(x)
    if not math.isfinite(v) or v<0:raise ValueError("invalid metric")
    return v
def observation(provider,match_id,day,home,away,hx,ax):
    # Parquet dates may materialize as datetime rather than date objects.
    try:
        if isinstance(day,datetime):day=day.date()
        elif not isinstance(day,date):
            try:day=date.fromisoformat(str(day))
            except ValueError:day=datetime.fromisoformat(str(day)).date()
    except (ValueError,TypeError):raise ValueError("invalid_date") from None
    if match_id is None or not str(match_id) or not home or not away or home==away:raise ValueError("invalid identity")
    return dict(provider=provider,sourceMatchId=str(match_id),date=day.isoformat(),home=str(home),away=str(away),
        xgHome=number(hx),xgAway=number(ax))
def xgmind(reader=read):
    raw=reader(XGM)
    rows=[]
    for x in csv.DictReader(io.StringIO(raw.decode("utf-8-sig"))):
        row=observation("xgmind",x["match_id"],x["match_date"],x["home_team"],x["away_team"],x["xg_home"],x["xg_away"])
        if all(k in x for k in ("league","home_score","away_score")):
            try:
                score=[int(x[k]) for k in ("home_score","away_score")]
                if min(score)>=0 and x["league"].strip():row.update(competition=x["league"].strip(),score=score)
            except (ValueError,TypeError,AttributeError):pass
        rows.append(row)
    return rows
def statsbomb(reader=read):
    catalogue=json.loads(reader(SB+"competitions.json"))
    c=sorted(catalogue,key=lambda x:(x["competition_id"],x["season_id"]))[0]
    matches=json.loads(reader(SB+f'matches/{c["competition_id"]}/{c["season_id"]}.json'))
    rows=[]
    for m in sorted(matches,key=lambda x:x["match_id"])[:3]:
        h,a=m["home_team"]["home_team_name"],m["away_team"]["away_team_name"]
        sums={h:0.,a:0.};counts={h:0,a:0}
        for e in json.loads(reader(SB+f'events/{m["match_id"]}.json')):
            if e.get("type",{}).get("name")!="Shot" or e.get("period") not in (1,2):continue
            team=e["team"]["name"];v=number(e["shot"].get("statsbomb_xg"))
            if team not in sums or v is None or v>1:raise ValueError("invalid shot")
            sums[team]+=v;counts[team]+=1
        rows.append(observation("statsbomb",m["match_id"],m["match_date"],h,a,sums[h] if counts[h] else None,sums[a] if counts[a] else None))
    return rows
SHOT_FIELDS=("npxg","big_chances","big_chances_missed","shots_on_target","shots_off_target","shots_blocked","shots_inside_box","shots_outside_box")
def shot_metrics(t):
    if not t:return None
    try:
        vals={k:number(t.get(k)) for k in SHOT_FIELDS}
        if any(v is None for v in vals.values()):return None
        if any(not vals[k].is_integer() for k in SHOT_FIELDS if k!="npxg"):return None
        if vals["big_chances_missed"]>vals["big_chances"]:return None
        shots=sum(vals[k] for k in ("shots_on_target","shots_off_target","shots_blocked"))
        if vals["big_chances"]>shots:return None
        xg=number(t.get("xg"))
        if xg is None or vals["npxg"]>xg+1e-5:return None
        if shots==0 and xg>1e-5:return None
        return dict(**vals,shots=shots,xgPerShot=xg/shots if shots else None)
    except (ValueError,TypeError,AttributeError):return None

def openplay(reader=read):
    import pyarrow.parquet as pq
    manifest=json.loads(reader(OP+"checksums.json"))
    print("OPENPLAY_STAGE manifest")
    checks={name:entry["sha256"] if isinstance(entry,dict) else entry for name,entry in manifest.items()}
    def table(name,columns):
        raw=reader(OP+name)
        if hashlib.sha256(raw).hexdigest()!=checks.get(name):raise ValueError("checksum_mismatch:"+name)
        print("OPENPLAY_STAGE verified",name)
        rows=pq.read_table(io.BytesIO(raw),columns=columns).to_pylist()
        print("OPENPLAY_STAGE parsed",name,len(rows))
        return rows
    matches=table("matches.parquet",["match_id","date","home_team","away_team","comp","status_code","max_period","in_v1_scope","score_matches_events","home_team_id","away_team_id","home_score_90","away_score_90"])
    teams=table("team_match_stats.parquet",["match_id","side","xg","team_id","opponent_id",*SHOT_FIELDS])
    by={}
    for t in teams:
        k=(t["match_id"],t["side"])
        if k in by:raise ValueError("duplicate_team_match")
        by[k]=t
    from collections import Counter
    rows=[];invalid=0;eligible=0;reasons=Counter()
    for m in matches:
        if not (m["comp"] in ("eng","esp","ita","ger","fra") and m["status_code"]==6 and m["max_period"]==2 and m["in_v1_scope"] and m["score_matches_events"]):continue
        eligible+=1
        try:
            ht,at=by.get((m["match_id"],"home"),{}),by.get((m["match_id"],"away"),{})
            row=observation("openplay",m["match_id"],m["date"],m["home_team"],m["away_team"],ht.get("xg"),at.get("xg"))
            ids=(m["home_team_id"],m["away_team_id"])
            score=[m["home_score_90"],m["away_score_90"]]
            if all(type(x) is int and x>0 for x in ids) and ids[0]!=ids[1] and all(type(x) is int and x>=0 for x in score):
                row.update(competition=m["comp"],homeId=ids[0],awayId=ids[1],score=score)
                if (ht.get("team_id"),ht.get("opponent_id"),at.get("team_id"),at.get("opponent_id"))==(ids[0],ids[1],ids[1],ids[0]):
                    row.update(homeShotMetrics=shot_metrics(ht),awayShotMetrics=shot_metrics(at))
            rows.append(row)
        except (ValueError,TypeError,AttributeError) as exc:
            invalid+=1
            reason=str(exc) if str(exc) in ("invalid_date","invalid identity","invalid metric","boolean metric") else type(exc).__name__
            reasons[reason]+=1
    print("OPENPLAY_ROW_COUNTS",json.dumps(dict(eligible=eligible,invalid=invalid,accepted=len(rows),reasons=dict(reasons))))
    if not rows:raise ValueError("no_valid_openplay_rows")
    return rows

def summarize(rows):
    ids=[r["sourceMatchId"] for r in rows]
    if len(ids)!=len(set(ids)):raise ValueError("duplicate_source_id")
    return dict(rows=len(rows),pairedXg=sum(r["xgHome"] is not None and r["xgAway"] is not None for r in rows),
        earliest=min((r["date"] for r in rows),default=None),latest=max((r["date"] for r in rows),default=None))
def identity_history_audit(datasets):
    """Exact normalized-name/date candidates only; no confirmed cross-provider identity."""
    from collections import defaultdict,Counter
    import unicodedata
    def name(s):
        return " ".join(unicodedata.normalize("NFKC",s).casefold().split())
    groups=defaultdict(list)
    coverage={}
    for provider,rows in sorted(datasets.items()):
        teams=defaultdict(list)
        days=defaultdict(list)
        for r in rows:
            h,a=name(r["home"]),name(r["away"])
            if not h or not a or h==a:continue
            groups[(r["date"],h,a)].append(provider)
            days[r["date"]].append((r,h,a))
        eligible=0;venue_eligible=0;ambiguous=0
        for day,items in sorted(days.items()):
            appearances=Counter(t for _,h,a in items for t in (h,a))
            # Same-day ambiguous team names are excluded from history and evaluation.
            for r,h,a in items:
                if appearances[h]!=1 or appearances[a]!=1:
                    ambiguous+=1
                    continue
                if r["xgHome"] is None or r["xgAway"] is None:continue
                if min(len(teams[(h,"all")]),len(teams[(a,"all")]))>=5:eligible+=1
                if min(len(teams[(h,"home")]),len(teams[(a,"away")]))>=5:venue_eligible+=1
            for r,h,a in items:
                if appearances[h]!=1 or appearances[a]!=1 or r["xgHome"] is None or r["xgAway"] is None:continue
                for t,v,x,y in ((h,"home",r["xgHome"],r["xgAway"]),(a,"away",r["xgAway"],r["xgHome"])):
                    teams[(t,"all")].append((x,y))
                    teams[(t,v)].append((x,y))
        coverage[provider]=dict(rows=len(rows),teamLabelsWithXg=sum(v=="all" and bool(x) for (_,v),x in teams.items()),
            priorFiveBothTeams=eligible,priorFiveBothVenues=venue_eligible,ambiguousSameDayExcluded=ambiguous)
    overlaps=Counter();ambiguous=0
    for providers in groups.values():
        if len(providers)!=len(set(providers)):
            ambiguous+=1
            continue
        if len(providers)>1:overlaps[" + ".join(sorted(providers))]+=1
    return dict(mode="research_only",candidateOverlapGroups=dict(overlaps),ambiguousIdentityGroups=ambiguous,
        sourceHistoryCoverage=coverage,minimumPriorMatches=5,strictEarlierDates=True,
        identity="normalized exact team labels and calendar date only; competition and score not corroborated",
        crossProviderIdentityVerified=False,teamIdentityVerified=False,xgAveraged=False,
        trainingRowsPublished=False,productionModelValidated=False)

def xgmind_replay(rows, use_source_ids=False, similarity_k=50):
    """Fixed chronological comparison; single-provider scores and xG, not independent validation."""
    from collections import defaultdict,Counter
    from statistics import mean
    from heapq import nsmallest
    from collections import deque
    if type(similarity_k) is not int or not 1<=similarity_k<=1000:raise ValueError('invalid similarity_k')
    days=defaultdict(list);history=defaultdict(list);errors=0
    def team(r,s):return r[s+"Id"] if use_source_ids else r[s]
    for r in rows:
        if r.get("competition") and r.get("score") is not None and r["date"]<datetime.now(timezone.utc).date().isoformat() and (not use_source_ids or all(type(r.get(s+"Id")) is int and r[s+"Id"]>0 for s in ("home","away")) and r["homeId"]!=r["awayId"]):
            days[r["date"]].append(r)
        else:errors+=1
    totals={m:{"goal":0.0,"xg":0.0,"blend":0.0} for m in ("over15","over25","btts")}
    n=0;ambiguous=0;insufficient=0
    venue=defaultdict(list);venue_n=0
    venue_totals={m:dict.fromkeys(("goal","xg","blend","venueGoal","venueXg","venueBlend"),0.0) for m in totals}
    venue_excluded=0
    pool=defaultdict(lambda:deque(maxlen=1000))
    similar_n=0;similar_excluded=0
    similar_totals={m:dict.fromkeys(("goal","xg","blend","goalKnn","xgKnn","goalXgKnn"),0.0) for m in totals}
    def features(h,a):
        return tuple(mean(t[i] for t in side) for i in range(4) for side in (h,a))
    def neighbors(f,previous,part):
        nearest=nsmallest(similarity_k,previous,key=lambda item:math.dist(f[part],item[0][part]))
        return tuple((1+sum(item[1][i] for item in nearest))/(similarity_k+2) for i in range(3))
    def probs(h,a):
        h=max(.15,min(4.,h));a=max(.15,min(4.,a))
        z=h+a
        return (1-math.exp(-z)*(1+z),1-math.exp(-z)*(1+z+z*z/2),(1-math.exp(-h))*(1-math.exp(-a)))
    def forecast(h,a,i):
        return probs((mean(t[i] for t in h)+mean(t[i+1] for t in a))/2,
            (mean(t[i] for t in a)+mean(t[i+1] for t in h))/2)
    for day,group in sorted(days.items()):
        ids=Counter((r["competition"],team(r,s)) for r in group for s in ("home","away"))
        clean=[];new_examples=[]
        for r in sorted(group,key=lambda row:row["sourceMatchId"]):
            l,h,a=r["competition"],team(r,"home"),team(r,"away")
            if ids[l,h]!=1 or ids[l,a]!=1:ambiguous+=1;continue
            if r["xgHome"] is None or r["xgAway"] is None:errors+=1;continue
            clean.append(r)
            hs,aws=history[l,h][-10:],history[l,a][-10:]
            if min(len(hs),len(aws))<5:insufficient+=1;continue
            g,x=forecast(hs,aws,0),forecast(hs,aws,2)
            y,z=r["score"];actual=(y+z>=2,y+z>=3,y>0 and z>0)
            for i,m in enumerate(totals):
                for k,p in (("goal",g[i]),("xg",x[i]),("blend",(g[i]+x[i])/2)):totals[m][k]+=(p-int(actual[i]))**2
            n+=1
            feature=features(hs,aws)
            previous=pool[l]
            if len(previous)>=similarity_k:
                kg=neighbors(feature,previous,slice(0,4))
                kx=neighbors(feature,previous,slice(4,8))
                kb=neighbors(feature,previous,slice(None))
                for i,m in enumerate(totals):
                    for k,p in (("goal",g[i]),("xg",x[i]),("blend",(g[i]+x[i])/2),
                        ("goalKnn",kg[i]),("xgKnn",kx[i]),("goalXgKnn",kb[i])):
                        similar_totals[m][k]+=(p-int(actual[i]))**2
                similar_n+=1
            else:similar_excluded+=1
            new_examples.append((l,feature,actual))
            vh,va=venue[l,h,"home"][-10:],venue[l,a,"away"][-10:]
            if min(len(vh),len(va))<5:
                venue_excluded+=1
                continue
            vg,vx=forecast(vh,va,0),forecast(vh,va,2)
            for i,m in enumerate(totals):
                for k,p in (("goal",g[i]),("xg",x[i]),("blend",(g[i]+x[i])/2),
                    ("venueGoal",vg[i]),("venueXg",vx[i]),("venueBlend",(vg[i]+vx[i])/2)):
                    venue_totals[m][k]+=(p-int(actual[i]))**2
            venue_n+=1
        # Never allow another fixture on the same date into a neighbor pool.
        for l,feature,actual in new_examples:pool[l].append((feature,actual))
        for r in clean:
            l,h,a=r["competition"],team(r,"home"),team(r,"away");g1,g2=r["score"];x1,x2=r["xgHome"],r["xgAway"]
            history[l,h].append((g1,g2,x1,x2));history[l,a].append((g2,g1,x2,x1))
            venue[l,h,"home"].append((g1,g2,x1,x2));venue[l,a,"away"].append((g2,g1,x2,x1))
    return dict(mode="single_source_retrospective_research",matched=n,missingOrInvalid=errors,
        ambiguous=ambiguous,insufficientHistory=insufficient,strictEarlierDates=True,
        minimumPriorMatches=5,maximumPriorMatches=10,fixedBlendWeight=.5,
        scoreIndependentlyVerified=False,teamIdentityVerified=False,sourceTeamIdsUsed=use_source_ids,productionModelValidated=False,
        markets={m:{k:v/n if n else None for k,v in t.items()} for m,t in totals.items()},
        similarityComparison=dict(matched=similar_n,excludedInsufficientNeighbors=similar_excluded,
            identicalEvaluationCohort=True,k=similarity_k,maximumPoolPerCompetition=1000,
            sameCompetitionOnly=True,strictEarlierDates=True,features="prior goal and xG for/against both teams",
            featureScaling="fixed equal units",laplaceSmoothing=True,
            markets={m:{k:v/similar_n if similar_n else None for k,v in t.items()} for m,t in similar_totals.items()}),
        venueComparison=dict(matched=venue_n,excludedInsufficientVenueHistory=venue_excluded,
            identicalEvaluationCohort=True,minimumPriorVenueMatches=5,maximumPriorVenueMatches=10,
            markets={m:{k:v/venue_n if venue_n else None for k,v in t.items()} for m,t in venue_totals.items()}))

def shot_history_research(rows):
    """Fixed npxG alternative; shot/chance coverage without inventing coefficients."""
    from collections import defaultdict,Counter
    from statistics import mean
    days=defaultdict(list);history=defaultdict(list)
    coverage=Counter();totals={m:dict.fromkeys(("xg","npxg"),0.) for m in ("over15","over25","btts")}
    for r in rows:
        if r.get("homeShotMetrics") is None or r.get("awayShotMetrics") is None:
            coverage["missingOrInvalidMetrics"]+=1;continue
        if r["date"]>=datetime.now(timezone.utc).date().isoformat() or not r.get("competition") or not r.get("score") or not r.get("homeId") or not r.get("awayId"):
            coverage["invalidIdentityOrDate"]+=1;continue
        coverage["pairedShotMetrics"]+=1
        if all(r[k]["xgPerShot"] is not None for k in ("homeShotMetrics","awayShotMetrics")):coverage["pairedXgPerShot"]+=1
        days[r["date"]].append(r)
    def probs(h,a):
        h=max(.15,min(4.,h));a=max(.15,min(4.,a));z=h+a
        return (1-math.exp(-z)*(1+z),1-math.exp(-z)*(1+z+z*z/2),(1-math.exp(-h))*(1-math.exp(-a)))
    for day,group in sorted(days.items()):
        ids=Counter((r["competition"],r[s]) for r in group for s in ("homeId","awayId"))
        clean=[]
        for r in group:
            l,h,a=r["competition"],r["homeId"],r["awayId"]
            if ids[l,h]!=1 or ids[l,a]!=1:coverage["ambiguous"]+=1;continue
            clean.append(r)
            hs,aws=history[l,h][-10:],history[l,a][-10:]
            if min(len(hs),len(aws))<5:coverage["insufficientHistory"]+=1;continue
            coverage["matched"]+=1
            if all(v[4] is not None and v[5] is not None for v in hs+aws):coverage["completePriorShotQuality"]+=1
            y,z=r["score"];actual=(y+z>=2,y+z>=3,y>0 and z>0)
            for name,i in (("xg",0),("npxg",2)):
                p=probs((mean(v[i] for v in hs)+mean(v[i+1] for v in aws))/2,(mean(v[i] for v in aws)+mean(v[i+1] for v in hs))/2)
                for j,m in enumerate(totals):totals[m][name]+=(p[j]-int(actual[j]))**2
        for r in clean:
            l,h,a=r["competition"],r["homeId"],r["awayId"];hm,am=r["homeShotMetrics"],r["awayShotMetrics"]
            history[l,h].append((r["xgHome"],r["xgAway"],hm["npxg"],am["npxg"],hm["xgPerShot"],am["xgPerShot"]))
            history[l,a].append((r["xgAway"],r["xgHome"],am["npxg"],hm["npxg"],am["xgPerShot"],hm["xgPerShot"]))
    n=coverage["matched"]
    return dict(mode="single_source_retrospective_research",coverage=dict(coverage),strictEarlierDates=True,
        minimumPriorMatches=5,maximumPriorMatches=10,identicalEvaluationCohort=True,
        bigChancesModelTested=False,xgotAvailable=False,scoreIndependentlyVerified=False,productionModelValidated=False,
        markets={m:{k:v/n if n else None for k,v in t.items()} for m,t in totals.items()})

def run():
    report=dict(mode="research_only",updatedAt=datetime.now(timezone.utc).isoformat(),productionModelValidated=False,
        rawDataPublished=False,crossProviderXgAveraged=False,uniqueCrossProviderMatches=None,sources={})
    datasets={}
    for name,loader in (("xgmind",xgmind),("openplay",openplay),("statsbomb",statsbomb)):
        try:
            rows=loader()
            report["sources"][name]=dict(status="observed" if rows else "empty",**summarize(rows))
            datasets[name]=rows
        except Exception as exc:
            report["sources"][name]=dict(status="unavailable",errorType=type(exc).__name__)
            if isinstance(exc,ValueError) and str(exc) in ("size_limit","invalid_metric","invalid metric","invalid identity","duplicate_team_match","duplicate_source_id","no_valid_openplay_rows","checksum_mismatch:matches.parquet","checksum_mismatch:team_match_stats.parquet"):
                report["sources"][name]["reason"]=str(exc)
    report["identityHistoryAudit"]=identity_history_audit(datasets)
    report["xgmindReplay"]=xgmind_replay(datasets.get("xgmind",[]))
    report["openplayReplay"]=xgmind_replay(datasets.get("openplay",[]),use_source_ids=True)
    report["openplayShotResearch"]=shot_history_research(datasets.get("openplay",[]))
    key=os.getenv("PITCH_API_KEY")
    if not key:report["sources"]["pitchapi"]=dict(status="missing_key")
    else:
        try:
            payload=json.loads(read(PITCH+date.today().isoformat(),headers={"X-API-KEY":key}))
            if "data" not in payload or "error" in payload:raise ValueError("invalid_envelope")
            report["sources"]["pitchapi"]=dict(status="authenticated_response",fixturePayloadType=type(payload["data"]).__name__,xgVerified=False)
        except HTTPError as exc:report["sources"]["pitchapi"]=dict(status="unavailable",httpStatus=exc.code)
        except Exception as exc:report["sources"]["pitchapi"]=dict(status="unavailable",errorType=type(exc).__name__)
    return report
if __name__=="__main__":
    report=run()
    Path("four_source_intake.json").write_text(json.dumps(report,indent=2)+"\n")
    print("FOUR_SOURCE_INTAKE",json.dumps(report))
