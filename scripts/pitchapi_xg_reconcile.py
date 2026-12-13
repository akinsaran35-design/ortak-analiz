"""Bounded, isolated aggregate research; no upstream rows published."""
from collections import Counter, defaultdict
from datetime import date, datetime
import math
from recent_two_season_xg import canonical as primary_canonical
from match_odds import normalize

# Exact league-scoped aliases observed in audit run 49101665982.
# No fuzzy matching or inference from scores.
ALIASES={
    "tr.1":{"amed sportif":"amed"},
    "es.1":{"deportivo a coruna":"deportivo la coruna"},
    "es.2":{"real sociedad b":"sociedad b","ad ceuta":"ceuta","real oviedo":"oviedo","celta fortuna":"celta b","real valladolid":"valladolid","sporting gijon":"sp gijon"},
    "fr.2":{"saint etienne":"st etienne","clermont foot":"clermont"},
    "de.2":{"eintracht braunschweig":"braunschweig","hertha bsc":"hertha","1 nurnberg":"nurnberg","karlsruher":"karlsruhe","dynamo dresden":"dresden","arminia bielefeld":"bielefeld","energie cottbus":"cottbus","hannover 96":"hannover","vfl osnabruck":"osnabruck"},
}
def canonical(code,name):
    try: n=primary_canonical(code,name)
    except KeyError: n=normalize(name)
    return ALIASES.get(code,{}).get(n,n)
from extra_league_training_inventory import fetch_season
from results_source_pilot import read, TR
from pitchapi_probe import get
from urllib.error import HTTPError

TARGETS=(("tr.1","Super Lig","T1"),("tr.2","1. Lig","T2"),("es.1","LaLiga","SP1"),("es.2","LaLiga2","SP2"),("fr.1","Ligue 1","F1"),("fr.2","Ligue 2","F2"),("nl.1","Eredivisie","N1"),("pt.1","Liga Portugal","P1"),("en.2","Championship","E1"),("de.2","2. Bundesliga","D2"),("en.1","Premier League","E0"),("de.1","Bundesliga","D1"),("it.1","Serie A","I1"))

def identity(m,code):
    def name(side):
        v=m.get(side+"_team")
        if isinstance(v,dict):v=v.get("name")
        if not isinstance(v,str):raise ValueError("team name unavailable")
        return canonical(code,v)
    d=date.fromisoformat(m["date"])
    h,a=name("home"),name("away")
    if not h or not a or h==a:raise ValueError("identity")
    return d.isoformat(),h,a

def totals(shots,home,away):
    if not isinstance(home,str) or not isinstance(away,str) or not home or home==away:raise ValueError("team identifiers")
    sums={home:0.,away:0.};counts=Counter()
    periods=shots["periods"]
    if not isinstance(periods,list) or not periods:raise ValueError("periods")
    for p in periods:
        if not isinstance(p["shots"],list):raise ValueError("shots")
        for s in p["shots"]:
            team=s["team_id"];x=s["expected_goals"]
            if team not in sums or type(x) not in (int,float) or not math.isfinite(x) or not 0<=x<=1:raise ValueError("invalid shot")
            sums[team]+=x;counts[team]+=1
    if not all(counts[t] for t in sums):raise ValueError("missing team shots")
    return sums[home],sums[away]

def audit(key,now,reader=get,reference=read,admitted_history=None):
    day=now.astimezone(TR).date();year=day.year-(day.month<7)
    data=reader("leagues",key);rows=data.get("leagues") if isinstance(data,dict) else data
    from statsbomb_xg_research import replay,evaluate
    out=[]; all_replay=[]; ml_rows=[]
    from lightgbm_xg_ablation import prior_features, evaluate as evaluate_ml
    # Prioritize previously untested top-flight leagues before spending the
    # request budget on already measured cohorts. Do not retain raw provider rows.
    priority={"en.1":0,"de.1":1,"it.1":2}
    for code,name,csv in sorted(TARGETS,key=lambda t:priority.get(t[0],3)):
        item=dict(league=code,status="unavailable",referenceMatches=0,scoreAgreements=0,xgSamples=0)
        out.append(item)
        try:
            ids=[v["id"] for v in rows if v.get("name")==name]
            if not ids or len(ids)>4 or len(set(ids))!=len(ids):
                item["status"]="ambiguous_or_missing_catalogue"
                item["catalogueMatches"]=len(ids)
                continue
            ref,meta=fetch_season((code,csv,year),reference,end=day)
            if meta["error"] or not ref:
                item["status"]="reference_unavailable"
                item["referenceError"]=meta.get("error")
                continue
            idx=defaultdict(list)
            for r in ref:idx[r["date"],canonical(code,r["home"]),canonical(code,r["away"])].append(tuple(r["score"]))
            item["referenceMatches"]=len(ref)
            # Ambiguous catalogue labels: identify the league by independent
            # date/team identities, never by a guessed country or score.
            options=[]
            for ident in ids:
                payload=reader("leagues/"+ident+"/matches",key)
                matches=payload.get("matches") if isinstance(payload,dict) else payload
                if not isinstance(matches,list):continue
                identities=Counter()
                for m in matches:
                    try:
                        k=identity(m,code)
                        if k[0]<day.isoformat():identities[k]+=1
                    except (ValueError,TypeError,KeyError,AttributeError):continue
                overlap=sum(len(rs)==1 and identities[k]==1 for k,rs in idx.items())/len(ref)
                if overlap>=.95:options.append(matches)
            if len(options)!=1:
                item["status"]="catalogue_identity_gate_failed"
                item["catalogueMatches"]=len(ids)
                item["identityEligibleCatalogues"]=len(options)
                continue
            matches=options[0]
            grouped=defaultdict(list)
            for m in matches:
                try:
                    k=identity(m,code)
                    if k[0]<day.isoformat():grouped[k].append(m)
                except (ValueError,TypeError,KeyError,AttributeError):continue
            # Distinguish missing fixture, ambiguity, and score disagreement.
            # Never resolve a team identity using its score.
            gaps=Counter()
            unmatched_reference_names=Counter()
            unmatched_provider_names=Counter()
            for k,rs in idx.items():
                if len(rs)!=1:
                    gaps["ambiguous_reference"]+=1
                elif k not in grouped:
                    gaps["missing_provider_identity"]+=1
                    unmatched_reference_names.update(k[1:])
                elif len(grouped[k])!=1:
                    gaps["ambiguous_provider_identity"]+=1
                else:
                    m=grouped[k][0]
                    s=(m.get("score_home"),m.get("score_away"))
                    if any(type(v) is not int for v in s):
                        gaps["invalid_provider_score"]+=1
                    elif s!=rs[0]:
                        gaps["score_conflict"]+=1
            for k in grouped:
                if k not in idx:
                    unmatched_provider_names.update(k[1:])
            # Distinguish provider date discrepancies from genuinely missing fixtures.
            # Diagnostic only: do not admit scores from a different date automatically.
            by_teams=defaultdict(list)
            for provider_key in grouped:
                by_teams[provider_key[1:]].append(provider_key[0])
            date_gaps=Counter()
            for k,rs in idx.items():
                if len(rs)!=1 or k in grouped:continue
                nearby=[(date.fromisoformat(d)-date.fromisoformat(k[0])).days for d in by_teams[k[1:]] if abs((date.fromisoformat(d)-date.fromisoformat(k[0])).days)<=3]
                if len(nearby)==1:date_gaps[str(nearby[0])]+=1
                elif nearby:date_gaps["ambiguous"]+=1
                else:date_gaps["no_nearby_same_teams"]+=1
            item["missingIdentityDateOffsets"]=dict(date_gaps)
            item["referenceGaps"]=dict(gaps)
            # Aggregate unmatched team labels only, not provider match/shot rows.
            item["referenceUnmatchedTeams"]=dict(unmatched_reference_names.most_common(30))
            item["providerUnmatchedTeams"]=dict(unmatched_provider_names.most_common(30))
            accepted=[]
            for k,ms in grouped.items():
                if len(ms)!=1 or len(idx[k])!=1:continue
                m=ms[0];score=(m.get("score_home"),m.get("score_away"))
                if any(type(v) is not int for v in score) or score!=idx[k][0]:continue
                accepted.append((k,m))
            item["scoreAgreements"]=len(accepted)
            item["scoreCoverage"]=len(accepted)/len(ref)
            if item["scoreCoverage"]<.95:
                item["status"]="coverage_gate_failed";continue
            # Expand only cohorts that pass independent score coverage.
            # Audit the entire admitted season cohort; stop globally on auth or quota errors.
            samples=sorted(accepted,key=lambda x:x[0],reverse=True)
            item["requestedSamples"]=len(samples)
            loaded=[]
            for k,m in samples:
                try:
                    xg=totals(reader("matches/"+m["id"]+"/shots",key),m["home_team"]["id"],m["away_team"]["id"])
                    item["xgSamples"]+=1
                    loaded.append((date.fromisoformat(k[0]),m["id"],k[1],k[2],m["score_home"],m["score_away"],xg))
                except HTTPError as e:
                    item["sampleHttpStatus"]=e.code
                    if e.code in (401,403,429):
                        item["status"]="provider_limit"
                        return dict(mode="research_only",productionApproved=False,xgIndependentlyVerified=False,updatedAt=now.isoformat(),leagues=out,stoppedEarly=True)
                except (ValueError,TypeError,KeyError,AttributeError,OSError) as e:
                    errors=item.setdefault("sampleErrors",{})
                    t=type(e).__name__
                    errors[t]=errors.get(t,0)+1
            item["sampleCoverage"]=item["xgSamples"]/len(samples) if samples else None
            item["endToEndCoverage"]=item["xgSamples"]/len(ref)
            item["missingXgSamples"]=len(samples)-item["xgSamples"]
            item["researchCoveragePassed"]=item["endToEndCoverage"]>=.95 and not gaps.get("score_conflict",0)

            item["status"]="full_cohort_checked" if item["sampleCoverage"]==1 else "partial_cohort_checked" if item["xgSamples"] else "no_valid_xg"
            if item["researchCoveragePassed"]:
                if admitted_history is not None:admitted_history[code]=loaded
                forecasts=replay(loaded)
                item["replayMatches"]=len(forecasts)
                item["historicalComparison"]=evaluate(forecasts,minimum=50)
                all_replay.extend(forecasts)
                features=prior_features(loaded)
                # Use only prior-date features; no current-match xG in predictors.
                histories=defaultdict(list)
                days=defaultdict(list)
                for row in loaded:days[row[0]].append(row)
                for dt,batch in sorted(days.items()):
                    for _,mid,h,a,hg,ag,xg in batch:
                        f=features[dt.isoformat(),h,a]
                        if any(f[k] is None for k in ("home_xg_10","away_xg_10","home_xga_10","away_xga_10")):continue
                        base={}
                        for side,team in (("home",h),("away",a)):
                            past=histories[team][-10:]
                            for j,label in enumerate(("gf","ga")):
                                base[side+"_"+label]=sum(v[j] for v in past)/len(past)
                        ml_rows.append(dict(date=dt.isoformat(),observedScore=[hg,ag],features={**base,**f}))
                    for _,mid,h,a,hg,ag,xg in batch:
                        histories[h].append((hg,ag));histories[a].append((ag,hg))
        except HTTPError as e:
            item["sampleHttpStatus"]=e.code
            if e.code in (401,403,429):
                item["status"]="provider_limit"
                return dict(mode="research_only",productionApproved=False,xgIndependentlyVerified=False,updatedAt=now.isoformat(),leagues=out,stoppedEarly=True)
            item["errorType"]=type(e).__name__
        except (ValueError,TypeError,KeyError,AttributeError,OSError) as e:item["errorType"]=type(e).__name__
    admitted=[v for v in out if v.get("researchCoveragePassed") is True]
    return dict(mode="research_only",productionApproved=False,xgIndependentlyVerified=False,updatedAt=now.isoformat(),leagues=out,
                historicalComparison=evaluate(all_replay,minimum=100),prospectiveValidated=False,
                lightgbmComparison=evaluate_ml(ml_rows),
                coverageSummary=dict(admittedLeagues=len(admitted),admittedXgMatches=sum(v["xgSamples"] for v in admitted),
                totalReferenceMatches=sum(v["referenceMatches"] for v in out),minimumEndToEndCoverage=.95,
                sourceRightsVerified=False,modelTrainingEnabled=False))

if __name__=="__main__":
    import os,json
    from pathlib import Path
    key=os.environ.get("PITCHAPI_API_KEY","").strip()
    if not key:raise SystemExit("Missing credential")
    now=datetime.now(TR)
    history={}
    report=audit(key,now,admitted_history=history)
    # Produce only derived, fixture-specific forecasts; never export provider rows.
    from xg_integrated_engine import build_rows,fit_candidate
    from datetime import timedelta
    candidates=[]; targets=[]
    daily=json.loads(Path("daily.json").read_text())
    from exact_score_preview_archive import CODES
    for f in daily.get("upcoming",[]):
        try:
            kick=datetime.fromisoformat(f["fixtureKickoff"].replace("Z","+00:00"))
            code=CODES[f["league"]]
            h,a=f["match"].split(" – ")
            ident=str(f["fixtureEventId"])
            if f.get("fixtureSource")!="ESPN" or not ident.isdigit() or not now+timedelta(minutes=5)<kick<=now+timedelta(days=3):continue
            targets.append((code,h,a,ident))
            candidates.append(dict(eventId=ident,league=f["league"],match=f["match"],kickoff=kick.isoformat()))
        except (ValueError,TypeError,KeyError):continue
    result={};decision={"status":"unavailable"}
    if not report.get("stoppedEarly") and history and targets:
        try:
            train,future=build_rows(history,targets,now.date())
            result,decision=fit_candidate(train,future)
        except (ValueError,TypeError,KeyError,RuntimeError,ImportError) as e:
            decision={"status":"error","reason":type(e).__name__}
    generated=datetime.now(TR)
    forecasts=[dict(v,expectedGoals=result[v["eventId"]]) for v in candidates if v["eventId"] in result and datetime.fromisoformat(v["kickoff"])>generated+timedelta(minutes=5)]
    print(json.dumps({"xgCandidateDecision":decision,"eligibleFixtures":len(targets),"candidateForecasts":len(forecasts),"admittedLeagues":len(history)},allow_nan=False))
    # Emit aggregate diagnostics in the workflow log; raw provider data remains private.
    print("PITCHAPI_COVERAGE_DIAGNOSTICS",json.dumps({"coverage":report.get("coverageSummary"),"leagues":[{k:v for k,v in item.items() if k in ("league","status","referenceMatches","scoreAgreements","scoreCoverage","xgSamples","endToEndCoverage","referenceGaps","missingIdentityDateOffsets","referenceUnmatchedTeams","providerUnmatchedTeams","sampleErrors","sampleHttpStatus","errorType")} for item in report.get("leagues",[])]},ensure_ascii=False,allow_nan=False))
    Path("pitchapi_daily_candidates.json").write_text(json.dumps(dict(mode="research_only",productionApproved=False,generatedAt=generated.isoformat(),historyCutoffExclusive=now.date().isoformat(),decision=decision,forecasts=forecasts),allow_nan=False))
    Path("pitchapi_xg_reconcile.json").write_text(json.dumps(report,allow_nan=False))
