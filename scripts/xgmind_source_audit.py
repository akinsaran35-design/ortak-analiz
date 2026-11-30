"""Read-only audit of XG Mind's published historical CSV; no model or score archive changes."""
import csv,io,json,math,hashlib
from collections import Counter,defaultdict
from datetime import datetime,date,timedelta
from pathlib import Path
from results_source_pilot import read,TR,score,espn_results
from nine_league_results_pilot import SOURCES,result_key as base_result_key
from league_config import LEAGUES
from extra_league_training_inventory import fetch_season
from concurrent.futures import ThreadPoolExecutor

URL="https://raw.githubusercontent.com/ddzyx/xgmind-football-xg-dataset/main/data/european_football_xg_matches.csv"
REQUIRED={"match_id","match_date","league","home_team","away_team","home_score","away_score","xg_home","xg_away","data_provider"}
MAIN={"Premier League","Championship","Bundesliga","La Liga","Serie A","Ligue 1","Eredivisie","Primeira Liga","Süper Lig"}

def audit(raw,cutoff):
    if not isinstance(raw,bytes) or not 0<len(raw)<=5_000_000:raise ValueError("CSV size")
    reader=csv.DictReader(io.StringIO(raw.decode("utf-8-sig")))
    if not REQUIRED.issubset(reader.fieldnames or []) or len(set(reader.fieldnames))!=len(reader.fieldnames):
        raise ValueError("CSV schema")
    rows=list(reader)
    ids=Counter(r["match_id"] for r in rows)
    def identity(r):
        return tuple((r[k] or "").strip().casefold() for k in ("league","match_date","home_team","away_team"))
    keys=Counter(identity(r) for r in rows)
    groups=defaultdict(Counter); rejected=Counter();providers=Counter();dates=[]
    for r in rows:
        try:
            if None in r or any(r[k] is None for k in REQUIRED):raise ValueError("row schema")
            if not r["match_id"].isdigit() or int(r["match_id"])<=0:raise ValueError("id")
            if ids[r["match_id"]]!=1 or keys[identity(r)]!=1:
                rejected["duplicate_identity"]+=1;continue
            league,day,h,a=identity(r)
            d=date.fromisoformat(day)
            if not league or not h or not a or h==a or d>=cutoff:raise ValueError("identity/date")
            if any(not r[k].isdigit() for k in ("home_score","away_score")):raise ValueError("score")
        except (ValueError,TypeError,KeyError,AttributeError):
            rejected["invalid_fixture"]+=1;continue
        g=groups[r["league"].strip()];g["validFixtures"]+=1;dates.append(day)
        providers[r["data_provider"].strip()]+=1
        values=[r["xg_home"].strip(),r["xg_away"].strip()]
        if not all(values):
            g["missingXgPair"]+=1;continue
        try:
            if not all(math.isfinite(float(v)) and float(v)>=0 for v in values):raise ValueError("xg")
        except ValueError:
            g["invalidXgPair"]+=1;continue
        g["reportedXgPairs"]+=1
    return dict(version="7.44",mode="source_availability_research_only",source=URL,sha256=hashlib.sha256(raw).hexdigest(),
        inputRows=len(rows),rejected=dict(rejected),validFixtures=sum(g["validFixtures"] for g in groups.values()),
        reportedXgPairs=sum(g["reportedXgPairs"] for g in groups.values()),firstDate=min(dates,default=None),
        lastDate=max(dates,default=None),leagues={k:dict(v) for k,v in sorted(groups.items())},
        mainLeagueLabelsMissing=sorted(MAIN-set(groups)),providerLabels=dict(providers),
        publishedLicenseClaim="CC-BY-4.0",upstreamRightsVerified=False,xgMethodVerified=False,
        independentlyVerifiedXg=0,usedForTraining=False,productionModelValidated=False,existingArchivesModified=False)

LABEL_CODES={"Premier League":"en.1","Championship":"en.2","Bundesliga":"de.1","La Liga":"es.1","Serie A":"it.1","Ligue 1":"fr.1","Eredivisie":"nl.1","Primeira Liga":"pt.1","Süper Lig":"tr.1"}
SPORTS={code:sport for _,code,sport in LEAGUES}

# Review evidence: XG Mind audit run 46487527508 (source and reference names).
# Club identities: DFB 2025/26 club roster, EFL club profiles and Ligue 1 Troyes profile.
# https://datencenter.dfb.de/competitions/bundesliga/seasons/2025-2026/teams
# https://www.bundesliga.com/en/faq/10-things-on-the-bundesliga/all-clubs-that-have-played-in-germany-s-top-flight-bayern-munich-dortmund-24106
# https://www.efl.com/fantasy-efl/championship-club-profiles/
# https://eflchampionship.co.uk/clubs
# https://ligue1.com/en/articles/l1_article_4950-
# Research scope only. Exact league/date/ordered teams/score still required.
XGMIND_REVIEWED_ALIASES={
    "de.1":{"1 heidenheim":"heidenheim","1899 hoffenheim":"tsg hoffenheim","vfl wolfsburg":"wolfsburg"},
    "en.2":{"hull city":"hull","oxford united":"oxford","sheffield wednesday":"sheffield weds"},
    "fr.1":{"estac troyes":"troyes"},
}

def result_key(name,code,sport):
    n=base_result_key(name,code,sport)
    return XGMIND_REVIEWED_ALIASES.get(code,{}).get(n,n)

def crosscheck(raw,history,cutoff,unmatched=None):
    """Exact canonical league, date, ordered team identity; no fuzzy date adjustment."""
    def key(code,day,h,a):
        return code,day,result_key(h,code,SPORTS[code]),result_key(a,code,SPORTS[code])
    primary=defaultdict(list)
    for r in history:
        if r["league"] in SPORTS and date.fromisoformat(r["date"])<cutoff:
            primary[key(r["league"],r["date"],r["home"],r["away"])].append(r["score"])
    rows=defaultdict(list)
    ids=Counter()
    for r in csv.DictReader(io.StringIO(raw.decode("utf-8-sig"))):
        ids[r["match_id"]]+=1
        try:
            if not r["match_id"].isascii() or not r["match_id"].isdigit() or int(r["match_id"])<=0:continue
            code=LABEL_CODES[r["league"]]
            day=date.fromisoformat(r["match_date"])
            if day>=cutoff:continue
            k=key(code,day.isoformat(),r["home_team"],r["away_team"])
            if not k[2] or not k[3] or k[2]==k[3]:continue
            sc=score(r["home_score"],r["away_score"])
            values=[r["xg_home"],r["xg_away"]]
            try:has_xg=all(v and math.isfinite(float(v)) and float(v)>=0 for v in values)
            except (ValueError,TypeError):has_xg=False
            rows[k].append((r["match_id"],sc,has_xg))
        except (KeyError,ValueError,TypeError,AttributeError):continue
    counts=defaultdict(Counter)
    for k,items in rows.items():
        g=counts[k[0]]
        g["eligibleRows"]+=len(items)
        if len(items)!=1 or ids[items[0][0]]!=1 or len(primary[k])>1:
            g["ambiguous"]+=len(items);continue
        _,sc,has_xg=items[0]
        if not primary[k]:
            g["unmatched"]+=1
            if unmatched is not None:unmatched.append((k,sc,has_xg))
        elif sc!=list(primary[k][0]):g["scoreConflict"]+=1
        else:
            g["scoreAgreed"]+=1
            if has_xg:g["xgRowsWithScoreAgreement"]+=1
    fields=("eligibleRows","ambiguous","unmatched","scoreConflict","scoreAgreed","xgRowsWithScoreAgreement")
    return dict(leagues={k:dict(v) for k,v in sorted(counts.items())},
        **{field:sum(g[field] for g in counts.values()) for field in fields},
        independentlyVerifiedXg=0,scoreAgreementIsNotXgVerification=True,
        usedForTraining=False,automaticApproval=False)

MAX_ESPN_REQUESTS=160

def fallback_scores(unmatched,reader=read,limit=MAX_ESPN_REQUESTS,remaining=None):
    """Use a second score feed only for unresolved exact identities, never override conflicts."""
    grouped=defaultdict(list)
    for key,score_value,has_xg in unmatched:
        grouped[key[:2]].append((key,score_value,has_xg))
    jobs=sorted(grouped,key=lambda k:(k[1],k[0]),reverse=True)
    selected=jobs[:limit]
    def fetch(job):
        code,day=job
        url=f"https://site.api.espn.com/apis/site/v2/sports/soccer/{SOURCES[code][1]}/scoreboard?dates={day.replace('-','')}"
        identity=lambda d,h,a:(d,result_key(h,code,SPORTS[code]),result_key(a,code,SPORTS[code]))
        try:return job,espn_results(json.loads(reader(url)),day,identity),None
        except (OSError,ValueError,TypeError,KeyError,AttributeError) as exc:return job,{},type(exc).__name__
    with ThreadPoolExecutor(max_workers=4) as pool:
        results=list(pool.map(fetch,selected))
    counts=defaultdict(Counter)
    errors=[]
    for job,found,error in results:
        code,day=job
        if error:errors.append(dict(league=code,date=day,error=error))
        for key,sc,has_xg in grouped[job]:
            g=counts[code]
            g["checked"]+=1
            if error:g["sourceError"]+=1
            elif key[1:] not in found:
                g["unmatched"]+=1
                if remaining is not None:remaining.append((key,sc,has_xg))
            elif list(found[key[1:]])!=list(sc):g["scoreConflict"]+=1
            else:
                g["scoreAgreed"]+=1
                if has_xg:g["xgRowsWithScoreAgreement"]+=1
    fields=("checked","sourceError","unmatched","scoreConflict","scoreAgreed","xgRowsWithScoreAgreement")
    return dict(requestedDates=len(selected),eligibleDates=len(jobs),requestLimit=limit,
        notChecked=sum(len(grouped[j]) for j in jobs[limit:]),sourceErrors=errors,
        leagues={k:dict(v) for k,v in sorted(counts.items())},
        **{field:sum(g[field] for g in counts.values()) for field in fields},
        independentlyVerifiedXg=0,usedForTraining=False,automaticApproval=False)

def diagnose_unmatched(unmatched,history):
    """Explain unresolved identities without using score agreement to infer aliases."""
    by_key=defaultdict(list)
    teams=defaultdict(set)
    dates=defaultdict(set)
    for r in history:
        code=r["league"]
        if code not in SPORTS:continue
        h,a=(result_key(r[s],code,SPORTS[code]) for s in ("home","away"))
        day=r["date"]
        by_key[(code,day,h,a)].append(r["score"])
        teams[code].update((h,a))
        dates[code].add(day)
    groups=defaultdict(Counter)
    unknown_names=defaultdict(Counter)
    fixtures=[]
    for (code,day,h,a),sc,has_xg in unmatched:
        missing=[team for team in (h,a) if team not in teams[code]]
        fixture=dict(league=code,date=day,home=h,away=a,missingReferenceTeams=missing,
                     referenceDatePresent=day in dates[code],hasReportedXg=bool(has_xg))
        fixtures.append(fixture)
        g=groups[code]
        g["unresolved"]+=1
        if h not in teams[code] or a not in teams[code]:
            g["teamNameNotInReference"]+=1
            for team in (h,a):
                if team not in teams[code]:unknown_names[code][team]+=1
            continue
        d=date.fromisoformat(day)
        nearby=[(offset,by_key.get((code,(d+timedelta(days=offset)).isoformat(),h,a),[]))
                for offset in (-2,-1,1,2)]
        hits=[(offset,values) for offset,values in nearby if values]
        if hits:
            g["nearbyOrderedFixture"]+=1
            if len(hits)==1 and len(hits[0][1])==1:
                g["uniqueNearbyFixture"]+=1
                if list(sc)==list(hits[0][1][0]):g["nearbyScoreAgreesDiagnosticOnly"]+=1
        elif day not in dates[code]:g["dateNotInReference"]+=1
        elif (code,day,a,h) in by_key:g["reversedFixtureDiagnosticOnly"]+=1
        else:g["noExactOrNearbyFixture"]+=1
    return dict(leagues={k:dict(v) for k,v in sorted(groups.items())},
        unresolved=len(unmatched),automaticMatchesAdded=0,usedForTraining=False,
        unknownTeamNames={code:dict(sorted(names.items())) for code,names in sorted(unknown_names.items())},
        referenceTeamNames={code:sorted(teams[code]) for code in sorted(unknown_names)},
        identityEvidenceOnly=True,
        residualFixtures=sorted(fixtures,key=lambda r:(r["league"],r["date"],r["home"],r["away"]))[:100],
        residualFixturesOmitted=max(0,len(fixtures)-100),
        scope="ESPN exact-identity misses only; source errors and unchecked rows excluded")

def compare_source(raw,cutoff,reader=read):
    jobs=[(code,SOURCES[code][0],year) for code in LABEL_CODES.values()
          if code!="tr.1" for year in (2025,2026)]
    with ThreadPoolExecutor(max_workers=4) as pool:
        results=list(pool.map(lambda j:fetch_season(j,reader,end=cutoff),jobs))
    errors=[s for _,s in results if s["error"]]
    blocked={s["league"] for s in errors}
    history=[r for rs,s in results if s["league"] not in blocked for r in rs]
    unmatched=[]
    result=crosscheck(raw,history,cutoff,unmatched)
    remaining=[]
    fallback=fallback_scores(unmatched,reader,remaining=remaining)
    result["unmatchedDiagnostics"]=diagnose_unmatched(remaining,history)
    result['espnFallback']=fallback
    result['totalScoreAgreed']=result['scoreAgreed']+fallback['scoreAgreed']
    result['totalXgRowsWithScoreAgreement']=result['xgRowsWithScoreAgreement']+fallback['xgRowsWithScoreAgreement']
    result['remainingWithoutScoreAgreement']=result['eligibleRows']-result['totalScoreAgreed']
    result.update(requestedSources=len(jobs),successfulSources=len(jobs)-len(errors),
                  sourceErrors=errors,excludedHistoricalLeagues=sorted(blocked))
    return result

def main():
    now=datetime.now(TR)
    raw=read(URL)
    report=audit(raw,now.date())
    report["independentScoreComparison"]=compare_source(raw,now.date())
    report["updatedAt"]=now.isoformat()
    Path("xgmind_source_audit.json").write_text(json.dumps(report,indent=2,ensure_ascii=False)+"\n")
    print("XGMIND_AUDIT",json.dumps(report,ensure_ascii=False))
if __name__=="__main__":main()
