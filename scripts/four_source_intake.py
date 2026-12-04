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
ATTACK_FIELDS=("npxg","shots","shots_on_target","shots_inside_box","big_chances","big_chances_missed","big_chances_created","passes_into_box","key_passes","xa")
def attack_metrics(row):
    if row is None:return None
    try:
        v={k:number(row.get(k)) for k in ATTACK_FIELDS}
        if any(x is None for x in v.values()):return None
        if any(v[k]!=int(v[k]) for k in ATTACK_FIELDS if k not in ("npxg","xa")):return None
        if any(v[k]>v["shots"] for k in ("shots_on_target","shots_inside_box","big_chances")) or v["big_chances_missed"]>v["big_chances"]:return None
        if v["npxg"]>number(row["xg"])+.0001:return None
        return v
    except (ValueError,TypeError,KeyError):return None

SHOT_SPLIT_FIELDS=("shots_off_target","shots_blocked","shots_outside_box")
def shot_split(row):
    try:
        values={k:number(row.get(k)) for k in (*SHOT_SPLIT_FIELDS,"shots","shots_on_target","shots_inside_box")}
        if any(v is None or not v.is_integer() for v in values.values()):return None
        if any(values[k]>values["shots"] for k in values if k!="shots"):return None
        return dict(values,
            outcomeCountsReconcile=values["shots_on_target"]+values["shots_off_target"]+values["shots_blocked"]==values["shots"],
            locationCountsReconcile=values["shots_inside_box"]+values["shots_outside_box"]==values["shots"])
    except (ValueError,TypeError,AttributeError):return None

def shot_split_coverage(rows):
    paired=[(r["homeShotSplit"],r["awayShotSplit"]) for r in rows if r.get("homeShotSplit") is not None and r.get("awayShotSplit") is not None]
    return dict(rows=len(rows),paired=len(paired),missingOrInvalid=len(rows)-len(paired),
        pairedOutcomeCountsReconcile=sum(all(t["outcomeCountsReconcile"] for t in p) for p in paired),
        pairedLocationCountsReconcile=sum(all(t["locationCountsReconcile"] for t in p) for p in paired),
        fields=list(SHOT_SPLIT_FIELDS),predictiveModelTested=False,productionModelValidated=False)

DISCIPLINE_FIELDS=("yellow_cards","second_yellows","red_cards","fouls_committed")
def discipline_metrics(row):
    try:
        v={k:number(row.get(k)) for k in DISCIPLINE_FIELDS}
        if any(x is None or not x.is_integer() for x in v.values()):return None
        return v
    except (ValueError,TypeError,AttributeError):return None

def referee_history_coverage(rows):
    from collections import defaultdict,Counter
    days=defaultdict(list);history=defaultdict(list);refs=set()
    counts=dict.fromkeys(("rows","pairedDiscipline","validRefereeId","completePairs","ambiguous","priorFive","priorTen"),0)
    counts["rows"]=len(rows)
    for r in rows:
        paired=r.get("homeDiscipline") is not None and r.get("awayDiscipline") is not None
        rid=r.get("refereeId")
        valid=type(rid) is int and rid>0
        counts["pairedDiscipline"]+=int(paired)
        counts["validRefereeId"]+=int(valid)
        if paired and valid and r.get("competition") and r["date"]<datetime.now(timezone.utc).date().isoformat():
            counts["completePairs"]+=1;days[r["date"]].append(r);refs.add(rid)
    for day,group in sorted(days.items()):
        appearances=Counter(r["refereeId"] for r in group)
        for r in group:
            rid=r["refereeId"]
            if appearances[rid]!=1:counts["ambiguous"]+=1;continue
            prior=history[r["competition"],rid]
            counts["priorFive"]+=int(len(prior)>=5)
            counts["priorTen"]+=int(len(prior)>=10)
        for r in group:
            rid=r["refereeId"]
            if appearances[rid]!=1:continue
            h,a=r["homeDiscipline"],r["awayDiscipline"]
            history[r["competition"],rid].append(tuple(h[k]+a[k] for k in DISCIPLINE_FIELDS))
    return dict(coverage=counts,uniqueRefereeIds=len(refs),fields=list(DISCIPLINE_FIELDS),
        strictEarlierDates=True,sameCompetitionOnly=True,secondYellowSeparate=True,
        refereeAssignmentAvailableBeforeKickoffVerified=False,predictiveModelTested=False,
        productionModelValidated=False)

def referee_card_replay(rows):
    """Compare team-only vs referee-adjusted historical yellow-card counts."""
    from collections import defaultdict,Counter
    from statistics import mean
    days=defaultdict(list);teams=defaultdict(list);refs=defaultdict(list)
    counts=dict.fromkeys(("rows","missingOrInvalid","ambiguous","insufficientHistory","matched"),0)
    counts["rows"]=len(rows)
    errors={k:0.0 for k in ("teamOnly","refereeOnly","equalBlend")}
    for r in rows:
        ids=[r.get(k) for k in ("homeId","awayId","refereeId")]
        if not (all(type(v) is int and v>0 for v in ids) and ids[0]!=ids[1] and r.get("competition") and r.get("homeDiscipline") is not None and r.get("awayDiscipline") is not None and r["date"]<datetime.now(timezone.utc).date().isoformat()):
            counts["missingOrInvalid"]+=1;continue
        days[r["date"]].append(r)
    for day,group in sorted(days.items()):
        appearances=Counter((r["competition"],r[k]) for r in group for k in ("homeId","awayId"))
        officials=Counter(r["refereeId"] for r in group)
        clean=[]
        for r in group:
            l,h,a,ref=r["competition"],r["homeId"],r["awayId"],r["refereeId"]
            if appearances[l,h]!=1 or appearances[l,a]!=1 or officials[ref]!=1:
                counts["ambiguous"]+=1;continue
            actual=r["homeDiscipline"]["yellow_cards"]+r["awayDiscipline"]["yellow_cards"]
            clean.append((l,h,a,ref,actual))
            hp,ap,rp=teams[l,h][-10:],teams[l,a][-10:],refs[l,ref][-10:]
            if min(len(hp),len(ap),len(rp))<5:
                counts["insufficientHistory"]+=1;continue
            t=(mean(hp)+mean(ap))/2
            q=mean(rp)
            for k,p in (("teamOnly",t),("refereeOnly",q),("equalBlend",(t+q)/2)):
                errors[k]+=abs(p-actual)
            counts["matched"]+=1
        for l,h,a,ref,actual in clean:
            teams[l,h].append(actual);teams[l,a].append(actual);refs[l,ref].append(actual)
    n=counts["matched"]
    return dict(mode="single_source_retrospective_research",coverage=counts,
        target="source yellow_cards field summed for both teams; no extra red or second-yellow weighting",
        strictEarlierDates=True,sameCompetitionOnly=True,identicalEvaluationCohort=True,
        minimumPriorMatches=5,maximumPriorMatches=10,fixedBlendWeight=.5,
        meanAbsoluteError={k:v/n if n else None for k,v in errors.items()},
        refereeAssignmentAvailableBeforeKickoffVerified=False,scoreIndependentlyVerified=False,
        productionModelValidated=False)

def lineup_history_coverage(matches, squad_rows):
    """Historical lineups only; no inference of injury or pre-match availability."""
    from collections import defaultdict,Counter
    eligible={r["sourceMatchId"]:r for r in matches if r.get("homeId") and r.get("awayId") and r["date"]<datetime.now(timezone.utc).date().isoformat()}
    squads=defaultdict(dict);invalid=set();seen_players=defaultdict(set)
    n=0
    for v in squad_rows:
        mid=str(v.get("match_id"));m=eligible.get(mid)
        if m is None:continue
        n+=1
        side=v.get("side")
        pid=v.get("player_id");tid=v.get("team_id");opp=v.get("opponent_id")
        if side not in ("home","away"):
            invalid.add((mid,"home"));invalid.add((mid,"away"));continue
        k=(mid,side)
        if type(pid) is not int or pid<=0 or tid!=m[side+"Id"] or opp!=m[("away" if side=="home" else "home")+"Id"] or type(v.get("is_starter")) is not bool or type(v.get("played")) is not bool or type(v.get("minutes_played")) is not int or v["minutes_played"]<0:
            invalid.add(k);continue
        if pid in squads[k] or pid in seen_players[mid]:
            invalid.add((mid,"home"));invalid.add((mid,"away"));continue
        seen_players[mid].add(pid)
        squads[k][pid]=(v["is_starter"],v["played"],v["minutes_played"])
    days=defaultdict(list)
    counts=dict.fromkeys(("matches","matchedSquadRows","completeStartingElevens","completeFormationPairs","invalidOrIncompleteSquads","ambiguousSameDay","priorStartingEleven","priorFiveAppearancesAllStarters"),0)
    counts.update(matches=len(eligible),matchedSquadRows=n)
    history=defaultdict(set);appearances=Counter();players=set()
    for mid,m in eligible.items():
        starters=[]
        for side in ("home","away"):
            k=(mid,side)
            s={pid for pid,v in squads[k].items() if v[0] and v[1]}
            if k in invalid or len(s)!=11:break
            starters.append(s)
        if len(starters)!=2:
            counts["invalidOrIncompleteSquads"]+=1;continue
        counts["completeStartingElevens"]+=1
        counts["completeFormationPairs"]+=int(bool(m.get("homeFormation")) and bool(m.get("awayFormation")))
        days[m["date"]].append((mid,m,starters))
    overlap_sum=0
    for day,group in sorted(days.items()):
        day_players=Counter(pid for _,_,ss in group for s in ss for pid in s)
        day_teams=Counter((m["competition"],m[k]) for _,m,_ in group for k in ("homeId","awayId"))
        clean=[]
        for mid,m,ss in group:
            keys=[(m["competition"],m[k]) for k in ("homeId","awayId")]
            if any(day_teams[k]!=1 for k in keys) or any(day_players[p]!=1 for s in ss for p in s):
                counts["ambiguousSameDay"]+=1;continue
            if all(k in history for k in keys):
                counts["priorStartingEleven"]+=1
                overlap_sum+=sum(len(s&history[k]) for s,k in zip(ss,keys))
            if all(appearances[p]>=5 for s in ss for p in s):counts["priorFiveAppearancesAllStarters"]+=1
            clean.append((mid,keys,ss))
        for mid,keys,ss in clean:
            for side,k,s in zip(("home","away"),keys,ss):
                history[k]=s
                for pid,v in squads[mid,side].items():
                    if v[1] and v[2]>0:appearances[pid]+=1;players.add(pid)
    return dict(coverage=counts,uniquePlayedPlayerIds=len(players),
        meanReturningStartersPerTeam=overlap_sum/(2*counts["priorStartingEleven"]) if counts["priorStartingEleven"] else None,
        strictEarlierDates=True,startingLineupKnownBeforeKickoffVerified=False,
        injuryOrSuspensionInferred=False,predictiveModelTested=False,productionModelValidated=False)

def openplay_lineups(matches,reader=read):
    import pyarrow.parquet as pq
    manifest=json.loads(reader(OP+"checksums.json"))
    name="lineups.parquet";entry=manifest[name]
    expected=entry["sha256"] if isinstance(entry,dict) else entry
    raw=reader(OP+name,limit=96_000_000)
    if hashlib.sha256(raw).hexdigest()!=expected:raise ValueError("checksum_mismatch:lineups.parquet")
    pf=pq.ParquetFile(io.BytesIO(raw))
    cols=["match_id","side","team_id","opponent_id","player_id","is_starter","played","minutes_played"]
    rows=(r for batch in pf.iter_batches(batch_size=32768,columns=cols) for r in batch.to_pylist())
    return dict(status="observed",fileRows=pf.metadata.num_rows,checksumVerified=True,**lineup_history_coverage(matches,rows))

PLAYER_FIELDS=("xg","npxg","xa","shots","shots_on_target","goals","key_passes","minutes_played")
def player_metrics(row):
    try:
        v={k:number(row.get(k)) for k in PLAYER_FIELDS}
        if any(x is None for x in v.values()):return None
        if any(not v[k].is_integer() for k in PLAYER_FIELDS if k not in ("xg","npxg","xa")):return None
        if v["npxg"]>v["xg"]+.0001 or v["shots_on_target"]>v["shots"] or v["goals"]>v["shots"]:return None
        return v
    except (ValueError,TypeError,AttributeError):return None

def player_performance_coverage(matches,player_rows):
    """Historical provider-specific player metrics, with no future lineup assumptions."""
    from collections import defaultdict,Counter
    eligible={r["sourceMatchId"]:r for r in matches if r.get("competition") and r.get("homeId") and r.get("awayId") and r["date"]<datetime.now(timezone.utc).date().isoformat()}
    by=defaultdict(dict);bad=set()
    counts=dict.fromkeys(("matches","matchedPlayerRows","invalidPlayerRows","duplicatePlayerRows","completeStarterPairs","incompleteOrInvalidMatches","priorFiveAllStarters","priorFiveStarterXgXa","ambiguousSameDay"),0)
    counts["matches"]=len(eligible)
    for p in player_rows:
        mid=str(p.get("match_id"));m=eligible.get(mid)
        if m is None:continue
        counts["matchedPlayerRows"]+=1
        side=p.get("side");pid=p.get("player_id")
        metrics=player_metrics(p)
        if side not in ("home","away") or type(pid) is not int or pid<=0 or p.get("team_id")!=m[side+"Id"] or p.get("opponent_id")!=m[("away" if side=="home" else "home")+"Id"] or type(p.get("is_starter")) is not bool or metrics is None:
            bad.add(mid);counts["invalidPlayerRows"]+=1;continue
        if pid in by[mid]:
            bad.add(mid);counts["duplicatePlayerRows"]+=1;continue
        by[mid][pid]=(side,p["is_starter"],metrics)
    days=defaultdict(list)
    for mid,m in eligible.items():
        data=by[mid]
        starters={p for p,(side,s,v) in data.items() if s}
        if mid in bad or any(sum(s and side==t for side,s,v in data.values())!=11 for t in ("home","away")):
            counts["incompleteOrInvalidMatches"]+=1;continue
        counts["completeStarterPairs"]+=1
        days[m["date"]].append((mid,m,starters))
    past=defaultdict(list)
    for day,group in sorted(days.items()):
        seen=Counter(p for mid,_,_ in group for p in by[mid])
        team_seen=Counter((m["competition"],m[k]) for _,m,_ in group for k in ("homeId","awayId"))
        clean=[]
        for mid,m,starters in group:
            if any(seen[p]!=1 for p in by[mid]) or any(team_seen[m["competition"],m[k]]!=1 for k in ("homeId","awayId")):
                counts["ambiguousSameDay"]+=1;continue
            if all(len(past[p])>=5 for p in starters):
                counts["priorFiveAllStarters"]+=1
                if all(sum(v["minutes_played"] for v in past[p][-5:])>0 for p in starters):
                    counts["priorFiveStarterXgXa"]+=1
            clean.append(mid)
        for mid in clean:
            for pid,(_,_,v) in by[mid].items():
                if v["minutes_played"]>0:past[pid].append(v)
    return dict(coverage=counts,uniquePlayerIdsWithHistory=len(past),fields=list(PLAYER_FIELDS),
        strictEarlierDates=True,minimumPriorAppearances=5,playerIdentityCrossProviderVerified=False,
        starterAvailabilityBeforeKickoffVerified=False,injuryOrSuspensionInferred=False,
        predictiveModelTested=False,productionModelValidated=False)

def openplay_player_performance(matches,reader=read):
    import pyarrow.parquet as pq
    manifest=json.loads(reader(OP+"checksums.json"))
    name="player_match_stats.parquet";entry=manifest[name]
    expected=entry["sha256"] if isinstance(entry,dict) else entry
    raw=reader(OP+name,limit=128_000_000)
    if hashlib.sha256(raw).hexdigest()!=expected:raise ValueError("checksum_mismatch:player_match_stats.parquet")
    pf=pq.ParquetFile(io.BytesIO(raw))
    cols=["match_id","side","team_id","opponent_id","player_id","is_starter",*PLAYER_FIELDS]
    rows=(r for batch in pf.iter_batches(batch_size=32768,columns=cols) for r in batch.to_pylist())
    return dict(status="observed",fileRows=pf.metadata.num_rows,checksumVerified=True,**player_performance_coverage(matches,rows))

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
    matches=table("matches.parquet",["match_id","date","home_team","away_team","comp","status_code","max_period","in_v1_scope","score_matches_events","home_team_id","away_team_id","home_score_90","away_score_90","referee_id","home_formation","away_formation"])
    teams=table("team_match_stats.parquet",["match_id","side","xg","team_id","opponent_id",*ATTACK_FIELDS,*SHOT_SPLIT_FIELDS,*DISCIPLINE_FIELDS])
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
                row.update(competition=m["comp"],homeId=ids[0],awayId=ids[1],score=score,refereeId=m["referee_id"],homeFormation=m["home_formation"],awayFormation=m["away_formation"])
                if (ht.get("team_id"),ht.get("opponent_id"),at.get("team_id"),at.get("opponent_id"))==(ids[0],ids[1],ids[1],ids[0]):
                    row.update(homeAttack=attack_metrics(ht),awayAttack=attack_metrics(at),homeShotSplit=shot_split(ht),awayShotSplit=shot_split(at),homeDiscipline=discipline_metrics(ht),awayDiscipline=discipline_metrics(at))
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

def attack_history(rows):
    """Complete cases, same competition and native IDs, strictly earlier match dates."""
    from collections import defaultdict,Counter
    from statistics import mean
    days=defaultdict(list);past=defaultdict(list);examples=[]
    invalid=0;ambiguous=0;insufficient=0;complete=0
    for r in rows:
        if not (r.get("competition") and r.get("homeId") and r.get("awayId") and r.get("score") is not None and r["date"]<datetime.now(timezone.utc).date().isoformat()):
            invalid+=1;continue
        days[r["date"]].append(r)
    for day,group in sorted(days.items()):
        counts=Counter((r["competition"],r[k]) for r in group for k in ("homeId","awayId"))
        clean=[]
        for r in group:
            l,h,a=r["competition"],r["homeId"],r["awayId"]
            if counts[l,h]!=1 or counts[l,a]!=1:ambiguous+=1;continue
            if r.get("homeAttack") is None or r.get("awayAttack") is None or r["xgHome"] is None or r["xgAway"] is None:invalid+=1;continue
            complete+=1
            y,z=r["score"]
            hm,am=r["homeAttack"],r["awayAttack"]
            # Features from previous completed matches, never target-match statistics.
            def vector(for_,against,gf,ga,xf,xa):
                return (gf,ga,xf,xa,*[for_[k] for k in ATTACK_FIELDS],*[against[k] for k in ATTACK_FIELDS])
            clean.append((l,h,a,vector(hm,am,y,z,r["xgHome"],r["xgAway"]),vector(am,hm,z,y,r["xgAway"],r["xgHome"])))
            hs,aws=past[l,h][-10:],past[l,a][-10:]
            if min(len(hs),len(aws))<5:insufficient+=1;continue
            def features(history):
                means=tuple(mean(v[i] for v in history) for i in range(len(history[0])))
                # Aggregate npxG/shot is a proxy, not post-shot xG or xGOT.
                q=means[4]/means[5] if means[5]>0 else 0.0
                return means+(q,)
            hf,af=features(hs),features(aws)
            examples.append((day,hf[:4]+af[:4],hf+af,(y+z>=2,y+z>=3,y>0 and z>0)))
        for l,h,a,hv,av in clean:
            past[l,h].append(hv);past[l,a].append(av)
    return examples,dict(rows=len(rows),completeAttackPairs=complete,missingOrInvalid=invalid,ambiguous=ambiguous,
        insufficientPriorHistory=insufficient,eligible=len(examples),fields=list(ATTACK_FIELDS),
        strictEarlierDates=True,minimumPriorMatches=5,maximumPriorMatches=10,xgotIncluded=False)

def recent_attack_ablation(examples,as_of=None):
    """Compare fixed feature groups on the last two completed July-June seasons."""
    from datetime import date
    as_of=as_of or datetime.now(timezone.utc).date()
    end=date(as_of.year-(as_of.month<7),7,1)
    split=date(end.year-1,7,1)
    start=date(end.year-2,7,1)
    train=[r for r in examples if start.isoformat()<=r[0]<split.isoformat()]
    test=[r for r in examples if split.isoformat()<=r[0]<end.isoformat()]
    width=4+2*len(ATTACK_FIELDS)+1
    def indices(fields,quality=False):
        local=list(range(4))
        local += [4+ATTACK_FIELDS.index(k)+off for k in fields for off in (0,len(ATTACK_FIELDS))]
        if quality:local.append(width-1)
        return tuple(i+off for off in (0,width) for i in local)
    groups={
        "goalsXg":indices(()),
        "shotVolume":indices(("shots","shots_on_target","shots_inside_box")),
        "shotQuality":indices(("npxg","shots"),True),
        "chanceCreation":indices(("big_chances","big_chances_missed","big_chances_created","passes_into_box","key_passes","xa")),
        "allAttack":tuple(range(width*2)),
    }
    report=dict(mode="recent_two_completed_season_research",trainingStart=start.isoformat(),
        testStart=split.isoformat(),endExclusive=end.isoformat(),train=len(train),test=len(test),
        featureCounts={k:len(v) for k,v in groups.items()},identicalEvaluationCohort=True,
        strictEarlierDates=True,sourceScoresIndependentlyVerified=False,productionModelValidated=False,
        status="insufficient_sample",markets={})
    if min(len(train),len(test))<100:return report
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler
    from sklearn.linear_model import LogisticRegression
    from math import log
    def data(rows,cols):
        return [[r[2][j] for j in cols] for r in rows]
    for i,m in enumerate(("over15","over25","btts")):
        labels=[int(r[3][i]) for r in train];actual=[int(r[3][i]) for r in test]
        if len(set(labels))!=2:continue
        metrics={}
        for name,cols in groups.items():
            model=make_pipeline(StandardScaler(),LogisticRegression(C=1.0,max_iter=1000,solver="lbfgs"))
            model.fit(data(train,cols),labels)
            p=[float(v) for v in model.predict_proba(data(test,cols))[:,1]]
            q=[max(1e-9,min(1-1e-9,v)) for v in p]
            metrics[name]=dict(n=len(test),brier=sum((v-y)**2 for v,y in zip(p,actual))/len(test),
                logLoss=-sum(y*log(v)+(1-y)*log(1-v) for v,y in zip(q,actual))/len(test),
                accuracy=sum((v>=.5)==bool(y) for v,y in zip(p,actual))/len(test))
        report["markets"][m]=metrics
    report["status"]="evaluated" if len(report["markets"])==3 else "partial_labels"
    return report


def attack_replay(rows):
    examples,coverage=attack_history(rows)
    # Fixed date cut; never tune on evaluation data.
    cutoff="2023-07-01"
    train=[r for r in examples if r[0]<cutoff];test=[r for r in examples if r[0]>=cutoff]
    result=dict(mode="single_source_retrospective_research",coverage=coverage,cutoff=cutoff,train=len(train),test=len(test),
        scoreIndependentlyVerified=False,productionModelValidated=False,markets={},
        recentFeatureAblation=recent_attack_ablation(examples))
    if len(train)<100 or len(test)<100:return result
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler
    from sklearn.linear_model import LogisticRegression
    for i,m in enumerate(("over15","over25","btts")):
        labels=[r[3][i] for r in train];actual=[r[3][i] for r in test]
        if len(set(labels))!=2:continue
        metrics={}
        for k,j in (("goalXgLogistic",1),("richAttackLogistic",2)):
            model=make_pipeline(StandardScaler(),LogisticRegression(C=1.0,max_iter=1000,solver="lbfgs"))
            model.fit([r[j] for r in train],labels)
            p=model.predict_proba([r[j] for r in test])[:,1]
            metrics[k]=float(sum((v-int(y))**2 for v,y in zip(p,actual))/len(test))
        result["markets"][m]=metrics
    return result

def shot_quality_replay(rows):
    """Compare npxG with xG on matched earlier-date attack histories."""
    from collections import defaultdict,Counter
    from statistics import mean
    coverage=dict.fromkeys(("rows","pairedAttackMetrics","pairedXgPerShot","missingOrInvalid","ambiguous","insufficientHistory","matched","completePriorShotQuality"),0)
    coverage["rows"]=len(rows)
    days=defaultdict(list);history=defaultdict(list)
    totals={m:dict.fromkeys(("xg","npxg"),0.) for m in ("over15","over25","btts")}
    for r in rows:
        if not (r.get("competition") and type(r.get("homeId")) is int and type(r.get("awayId")) is int and r["homeId"]>0 and r["awayId"]>0 and r["homeId"]!=r["awayId"] and r.get("score") is not None and r["date"]<datetime.now(timezone.utc).date().isoformat()):
            coverage["missingOrInvalid"]+=1;continue
        days[r["date"]].append(r)
    def probs(h,a):
        h=max(.15,min(4.,h));a=max(.15,min(4.,a));z=h+a
        return (1-math.exp(-z)*(1+z),1-math.exp(-z)*(1+z+z*z/2),(1-math.exp(-h))*(1-math.exp(-a)))
    for day,group in sorted(days.items()):
        counts=Counter((r["competition"],r[k]) for r in group for k in ("homeId","awayId"))
        clean=[]
        for r in group:
            l,h,a=r["competition"],r["homeId"],r["awayId"]
            if counts[l,h]!=1 or counts[l,a]!=1:
                coverage["ambiguous"]+=1;continue
            hm,am=r.get("homeAttack"),r.get("awayAttack")
            x,y=r["xgHome"],r["xgAway"]
            if hm is None or am is None or x is None or y is None:
                coverage["missingOrInvalid"]+=1;continue
            coverage["pairedAttackMetrics"]+=1
            hq=x/hm["shots"] if hm["shots"]>0 else None
            aq=y/am["shots"] if am["shots"]>0 else None
            if hq is not None and aq is not None:coverage["pairedXgPerShot"]+=1
            clean.append((l,h,a,(x,y,hm["npxg"],am["npxg"],hq,aq),(y,x,am["npxg"],hm["npxg"],aq,hq)))
            hs,aws=history[l,h][-10:],history[l,a][-10:]
            if min(len(hs),len(aws))<5:
                coverage["insufficientHistory"]+=1;continue
            coverage["matched"]+=1
            if all(v[4] is not None and v[5] is not None for v in hs+aws):coverage["completePriorShotQuality"]+=1
            g1,g2=r["score"];actual=(g1+g2>=2,g1+g2>=3,g1>0 and g2>0)
            for k,i in (("xg",0),("npxg",2)):
                p=probs((mean(v[i] for v in hs)+mean(v[i+1] for v in aws))/2,(mean(v[i] for v in aws)+mean(v[i+1] for v in hs))/2)
                for j,m in enumerate(totals):totals[m][k]+=(p[j]-int(actual[j]))**2
        for l,h,a,hv,av in clean:
            history[l,h].append(hv);history[l,a].append(av)
    n=coverage["matched"]
    return dict(mode="single_source_retrospective_research",coverage=coverage,
        strictEarlierDates=True,minimumPriorMatches=5,maximumPriorMatches=10,identicalEvaluationCohort=True,
        xgPerShotDefinition="xG divided by all shots; undefined for zero shots",
        xgotIncluded=False,scoreIndependentlyVerified=False,productionModelValidated=False,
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
    report["openplayAttackReplay"]=attack_replay(datasets.get("openplay",[]))
    report["openplayShotQualityReplay"]=shot_quality_replay(datasets.get("openplay",[]))
    report["openplayShotSplitCoverage"]=shot_split_coverage(datasets.get("openplay",[]))
    report["openplayRefereeCoverage"]=referee_history_coverage(datasets.get("openplay",[]))
    report["openplayRefereeCardReplay"]=referee_card_replay(datasets.get("openplay",[]))
    if datasets.get("openplay"):
        try:report["openplayLineupCoverage"]=openplay_lineups(datasets["openplay"])
        except Exception as exc:report["openplayLineupCoverage"]=dict(status="unavailable",errorType=type(exc).__name__)
    else:report["openplayLineupCoverage"]=dict(status="missing_match_inventory")
    if datasets.get("openplay"):
        try:report["openplayPlayerPerformanceCoverage"]=openplay_player_performance(datasets["openplay"])
        except Exception as exc:report["openplayPlayerPerformanceCoverage"]=dict(status="unavailable",errorType=type(exc).__name__)
    else:report["openplayPlayerPerformanceCoverage"]=dict(status="missing_match_inventory")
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
