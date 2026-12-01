"""Read-only current-season xG preflight. No historical forecast backfill."""
import json,hashlib,csv,io,math
from collections import Counter,defaultdict
from datetime import datetime,timedelta,date
from pathlib import Path
from recent_two_season_xg import BASE,LEAGUES,SOURCES,parse,reconcile,canonical
from extra_league_training_inventory import fetch_season
from main_leagues_ml_preflight import fixture_batch
from results_source_pilot import TR,read

from xgmind_source_audit import URL as ALTERNATE_URL, REQUIRED as ALT_REQUIRED, LABEL_CODES
MIN_AGREEMENT=.95
MIN_TEAM=5
MAX_AGE=21
NEAR_DAYS=3
POOL_DAYS=14
EXTRA_LEAGUES=("tr.1","en.2","nl.1","pt.1")

def reference_gaps(rows,reference,code):
    """Identify absent inputs without fuzzy matches or inventing xG."""
    refs=Counter((date.fromisoformat(r['date']),canonical(code,r['home']),canonical(code,r['away'])) for r in reference)
    gaps=[];counts=Counter()
    for (d,h,a),n in sorted(refs.items()):
        key=(d,h,a)
        reason='ambiguous_reference' if n!=1 else 'missing_source_fixture' if key not in rows else 'missing_xg_pair' if rows[key][3] is None else None
        if reason:
            counts[reason]+=n
            if len(gaps)<40:gaps.append(dict(date=d.isoformat(),home=h,away=a,reason=reason))
    return dict(counts= dict(counts),examples=gaps,examplesOmitted=max(0,len([k for k,n in refs.items() if n!=1 or k not in rows or rows[k][3] is None])-len(gaps)))

# Current-season exports use Sportmonks, not the historical Understat archive.
CURRENT_EXPORT_BASE="https://www.xgtables.io/data/v1"

def probe_current_export(code,year,reader=read):
    url=f"{CURRENT_EXPORT_BASE}/{LEAGUES[code][0]}/{year}/fixtures.csv"
    report=dict(league=code,source=url,provider="Sportmonks",status="source_error",
                admittedToModel=False,scoreAgreementVerified=False)
    try:
        raw=reader(url)
        if not isinstance(raw,bytes) or not 0<len(raw)<=5_000_000:
            raise ValueError("CSV size")
        records=csv.reader(io.StringIO(raw.decode("utf-8-sig")),strict=True)
        fields=next(records,[])
        if len(fields)<5 or len(set(fields))!=len(fields) or any(not x.strip() for x in fields):
            raise ValueError("CSV header")
        valid=invalid=0
        for row in records:
            if len(row)==len(fields):valid+=1
            else:invalid+=1
        report.update(status="schema_observed" if valid and not invalid else "invalid_csv",
                      columns=fields,structuralRows=valid,malformedRows=invalid,
                      sourceSha256=hashlib.sha256(raw).hexdigest())
    except (OSError,ValueError,TypeError,KeyError,AttributeError,csv.Error) as exc:
        report.update(error=type(exc).__name__+": "+str(exc)[:160])
    return report

SPORTMONKS_REQUIRED={"fixture_id","date","phase","state_id","home_id","away_id","home","away",
                     "home_goals","away_goals","home_goals_90","away_goals_90","home_xg","away_xg",
                     "awarded_winner","result_note","team_xg_source"}

# Source-specific club name variants observed in PR508 run 46637988400.
# No fuzzy matching or score-derived identity; exact date and ordered clubs still required.
SPORTMONKS_ALIASES={
    "es.1":{"deportivo a coruna":"deportivo la coruna","atletico de madrid":"atletico madrid",
            "celta de vigo":"celta vigo"},
    "fr.1":{"olympique marseille":"marseille","losc lille":"lille"},
}

def sportmonks_identity(code,name):
    n=canonical(code,name)
    return SPORTMONKS_ALIASES.get(code,{}).get(n,n)

def parse_sportmonks(raw,code,year):
    """Only ordinary finished domestic league fixtures. Preserve missing xG."""
    if not isinstance(raw,bytes) or not 0<len(raw)<=5_000_000:raise ValueError("Sportmonks CSV size")
    source=csv.DictReader(io.StringIO(raw.decode("utf-8-sig")),strict=True)
    if not SPORTMONKS_REQUIRED.issubset(source.fieldnames or []) or len(set(source.fieldnames))!=len(source.fieldnames):
        raise ValueError("Sportmonks CSV schema")
    data=list(source);ids=Counter(r["fixture_id"] for r in data)
    groups=defaultdict(list);counts=Counter()
    def uint(v):
        if not v.isascii() or not v.isdigit():raise ValueError("integer")
        return int(v)
    for r in data:
        counts["raw"]+=1
        try:
            if None in r or any(r[k] is None for k in SPORTMONKS_REQUIRED):raise ValueError("row schema")
            d=date.fromisoformat(r["date"])
            if not date(year,7,1)<=d<date(year+1,7,1):raise ValueError("season")
            if r["state_id"]!="5" or r["phase"].strip().casefold()!="league":
                counts["not_regular_finished"]+=1;continue
            if r["awarded_winner"].strip() not in ("","-") or r["result_note"].strip() not in ("","-"):
                counts["flagged_result"]+=1;continue
            mid=r["fixture_id"];hi,ai=uint(r["home_id"]),uint(r["away_id"])
            h,a=sportmonks_identity(code,r["home"]),sportmonks_identity(code,r["away"])
            if uint(mid)<=0 or min(hi,ai)<=0 or hi==ai or not h or not a or h==a:raise ValueError("identity")
            hg,ag=uint(r["home_goals_90"]),uint(r["away_goals_90"])
            if (hg,ag)!=(uint(r["home_goals"]),uint(r["away_goals"])):raise ValueError("score conflict")
            xg=None
            if r["team_xg_source"].strip().casefold()=="sportmonks":
                try:
                    p=tuple(float(r[k]) for k in ("home_xg","away_xg"))
                    if all(math.isfinite(v) and v>=0 for v in p):xg=p
                except (ValueError,TypeError):pass
            groups[(d,h,a)].append((mid,hg,ag,xg))
        except (ValueError,TypeError,KeyError,AttributeError):counts["invalid"]+=1
    rows={}
    for k,items in groups.items():
        if len(items)!=1 or ids[items[0][0]]!=1:
            counts["ambiguous"]+=len(items);continue
        mid,hg,ag,xg=items[0];rows[k]=(int(mid),hg,ag,xg)
    return rows,dict(counts)

def parse_alternate(raw,code,year):
    if not isinstance(raw,bytes) or not 0<len(raw)<=5_000_000:raise ValueError("alternate CSV size")
    source=csv.DictReader(io.StringIO(raw.decode("utf-8-sig")))
    if not ALT_REQUIRED.issubset(source.fieldnames or []) or len(set(source.fieldnames))!=len(source.fieldnames):
        raise ValueError("alternate CSV schema")
    data=list(source);ids=Counter(r["match_id"] for r in data)
    grouped=defaultdict(list);counts=Counter()
    for r in data:
        if LABEL_CODES.get(r["league"])!=code:continue
        try:
            d=date.fromisoformat(r["match_date"])
            if not date(year,7,1)<=d<date(year+1,7,1):continue
            counts["raw"]+=1
            mid=r["match_id"];h,a=(canonical(code,r[k]) for k in ("home_team","away_team"))
            if None in r or not mid.isascii() or not mid.isdigit() or int(mid)<=0 or not h or not a or h==a:raise ValueError("identity")
            if any(not r[k].isascii() or not r[k].isdigit() for k in ("home_score","away_score")):raise ValueError("score")
            hg,ag=int(r["home_score"]),int(r["away_score"])
            xg=None
            try:
                p=tuple(float(r[k]) for k in ("xg_home","xg_away"))
                if all(math.isfinite(v) and v>=0 for v in p):xg=p
            except (ValueError,TypeError):pass
            grouped[(d,h,a)].append((mid,hg,ag,xg))
        except (ValueError,TypeError,KeyError,AttributeError):counts["invalid"]+=1
    rows={}
    for key,items in grouped.items():
        if len(items)!=1 or ids[items[0][0]]!=1:
            counts["ambiguous"]+=len(items);continue
        mid,hg,ag,xg=items[0];rows[key]=(int(mid),hg,ag,xg)
    return rows,dict(counts)

def audit(code,year,now,reader=read,alternate=False,sportmonks=False):
    day=now.astimezone(TR).date()
    if alternate and sportmonks:raise ValueError("source mixing")
    url=ALTERNATE_URL if alternate else f"{CURRENT_EXPORT_BASE if sportmonks else BASE}/{LEAGUES[code][0]}/{year}/fixtures.csv"
    report=dict(league=code,season=year,source=url,historyCutoffExclusive=day.isoformat(),
                status="source_error",eligibleFixtures=0,planningEligibleFixtures=0,fixtureErrors=[],exclusions={})
    try:
        raw=reader(url)
        rows,counts=(parse_sportmonks if sportmonks else parse_alternate if alternate else parse)(raw,code,year)
        rows={k:v for k,v in rows.items() if k[0]<day}
        ref,status=fetch_season((code,SOURCES[code][0],year),reader,end=day)
        if status["error"]:raise ValueError("reference source unavailable")
        matched,agreement,missing=reconcile(rows,ref,code)
        expected=len(ref)
        xg_count=agreement.get("reportedXgPairs",0)
        n=len(matched)
        report.update(sourceSha256=hashlib.sha256(raw).hexdigest(),parseCounts=counts,
                      priorReferenceRows=expected,priorXgSourceRows=len(rows),scoreAgreement=n,
                      reportedXgPairs=xg_count,scoreConflicts=agreement.get("scoreConflict",0),
                      referenceGaps=reference_gaps(rows,ref,code),
                      scoreCoverage=n/expected if expected else None,
                      xgCoverage=xg_count/expected if expected else None,unresolvedExamples=missing)
        if not expected or n/expected<MIN_AGREEMENT or xg_count/expected<MIN_AGREEMENT or report["scoreConflicts"]:
            report["status"]="coverage_gate_failed";return report
        teams=defaultdict(list)
        for d,mid,h,a,hg,ag,xg in matched:
            if xg is not None:
                teams[h].append(d);teams[a].append(d)
        fixtures=[]
        for i in range(1,POOL_DAYS+1):
            batch,error=fixture_batch(code,day+timedelta(days=i),now,reader)
            if error:report["fixtureErrors"].append(error)
            fixtures.extend(batch)
        ids=Counter(f["eventId"] for f in fixtures)
        identities=Counter((f["date"],canonical(code,f["home"]),canonical(code,f["away"])) for f in fixtures)
        exclusions=Counter()
        for f in fixtures:
            h,a=canonical(code,f["home"]),canonical(code,f["away"])
            if ids[f["eventId"]]!=1 or identities[(f["date"],h,a)]!=1:
                exclusions["duplicate_fixture"]+=1;continue
            if h==a or not h or not a:
                exclusions["invalid_identity"]+=1;continue
            if min(len(teams[h]),len(teams[a]))<MIN_TEAM:
                exclusions["insufficient_team_xg_history"]+=1;continue
            fixture_day=date.fromisoformat(f["date"])
            if any((fixture_day-max(teams[t])).days>MAX_AGE for t in (h,a)):
                exclusions["stale_team_xg_history"]+=1;continue
            report["planningEligibleFixtures"]+=1
            if (fixture_day-day).days<=NEAR_DAYS:report["eligibleFixtures"]+=1
        report.update(status="partial_schedule" if report["fixtureErrors"] else "coverage_passed",
                      fixturesChecked=len(fixtures),exclusions=dict(exclusions),
                      nearHorizonDays=NEAR_DAYS,planningHorizonDays=POOL_DAYS,
                      planningRequiresKickoffRecheck=True)
    except (OSError,ValueError,TypeError,KeyError,AttributeError,csv.Error) as exc:
        report.update(status="source_error",error=type(exc).__name__+": "+str(exc)[:160])
    return report

def build(now,reader=read):
    if now.tzinfo is None:raise ValueError("timezone required")
    now=now.astimezone(TR)
    year=now.year-(now.month<7)
    primary=[audit(code,year,now,reader) for code in LEAGUES]
    current_exports=[probe_current_export(code,year,reader) for code in LEAGUES]
    # Independently assess each source against the complete reference cohort.
    # Do not mix xG values from differently defined providers.
    cache={}
    def cached(url):
        if url not in cache:cache[url]=reader(url)
        return cache[url]
    alternatives=[audit(c["league"],year,now,cached,alternate=True) for c in primary if c["status"]!="coverage_passed"]
    extra=[audit(code,year,now,cached,alternate=True) for code in EXTRA_LEAGUES]
    sportmonks_cohorts=[audit(code,year,now,cached,sportmonks=True) for code in LEAGUES]
    alt_by={c["league"]:c for c in alternatives}
    cohorts=[alt_by[c["league"]] if alt_by.get(c["league"],{}).get("status")=="coverage_passed" else c for c in primary]
    # One cohort per league; never add overlapping provider counts.
    sport_by={c["league"]:c for c in sportmonks_cohorts if c["status"]=="coverage_passed"}
    selected=[sport_by.get(c["league"],c) for c in cohorts]+extra
    eligible=[c for c in selected if c["status"]=="coverage_passed"]
    return dict(planningHorizonDays=POOL_DAYS,nearHorizonDays=NEAR_DAYS,
                uniqueLeaguePlanningCohorts=selected,
                planningEligibleFixtures=sum(c.get("planningEligibleFixtures",0) for c in eligible),
                nearEligibleFixtures=sum(c.get("eligibleFixtures",0) for c in eligible),
                planningRequiresKickoffRecheck=True,
                mode="current_season_xg_input_preflight",season=year,updatedAt=now.isoformat(),
                cohorts=cohorts,primaryCohorts=primary,alternativeCohorts=alternatives,
                currentSportmonksExportProbes=current_exports,
                currentSportmonksCohorts=sportmonks_cohorts,
                sportmonksCoveragePassed=sum(c['status']=='coverage_passed' for c in sportmonks_cohorts),
                sportmonksEligibleFixtures=sum(c['eligibleFixtures'] for c in sportmonks_cohorts if c['status']=='coverage_passed'),
                sportmonksScoreAgreement=sum(c.get('scoreAgreement',0) for c in sportmonks_cohorts),
                sportmonksReportedXgPairs=sum(c.get('reportedXgPairs',0) for c in sportmonks_cohorts),
                additionalLeagueCohorts=extra,additionalCoveragePassed=sum(c['status']=='coverage_passed' for c in extra),
                additionalEligibleFixtures=sum(c['eligibleFixtures'] for c in extra if c['status']=='coverage_passed'),
                sourceMixing=False,coveragePassed=sum(c["status"]=="coverage_passed" for c in cohorts),
                eligibleFutureFixtures=sum(c["eligibleFixtures"] for c in cohorts if c["status"]=="coverage_passed"),
                priorScoreAgreement=sum(c.get("scoreAgreement",0) for c in cohorts),
                reportedXgPairs=sum(c.get("reportedXgPairs",0) for c in cohorts),
                forecastsRecorded=0,prospectiveSettled=0,productionModelValidated=False,
                upstreamRightsVerified=False,xgValuesIndependentlyVerified=False,
                existingArchivesModified=False,automaticApproval=False)

if __name__=="__main__":
    report=build(datetime.now(TR))
    Path("current_season_xg_preflight.json").write_text(json.dumps(report,indent=2)+"\n")
    print("CURRENT_XG_PREFLIGHT",json.dumps(report))
