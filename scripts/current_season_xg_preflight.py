"""Read-only current-season xG preflight. No historical forecast backfill."""
import json,hashlib
from collections import Counter,defaultdict
from datetime import datetime,timedelta
from pathlib import Path
from recent_two_season_xg import BASE,LEAGUES,SOURCES,parse,reconcile,canonical
from extra_league_training_inventory import fetch_season
from main_leagues_ml_preflight import fixture_batch
from results_source_pilot import TR,read

MIN_AGREEMENT=.95
MIN_TEAM=5
MAX_AGE=21

def audit(code,year,now,reader=read):
    day=now.astimezone(TR).date()
    slug,_=LEAGUES[code]
    url=f"{BASE}/{slug}/{year}/fixtures.csv"
    report=dict(league=code,season=year,source=url,historyCutoffExclusive=day.isoformat(),
                status="source_error",eligibleFixtures=0,fixtureErrors=[],exclusions={})
    try:
        raw=reader(url)
        rows,counts=parse(raw,code,year)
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
                      scoreCoverage=n/expected if expected else None,
                      xgCoverage=xg_count/expected if expected else None,unresolvedExamples=missing)
        if not expected or n/expected<MIN_AGREEMENT or xg_count/expected<MIN_AGREEMENT or report["scoreConflicts"]:
            report["status"]="coverage_gate_failed";return report
        teams=defaultdict(list)
        for d,mid,h,a,hg,ag,xg in matched:
            if xg is not None:
                teams[h].append(d);teams[a].append(d)
        fixtures=[]
        for i in (1,2,3):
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
            if any((day-max(teams[t])).days>MAX_AGE for t in (h,a)):
                exclusions["stale_team_xg_history"]+=1;continue
            report["eligibleFixtures"]+=1
        report.update(status="partial_schedule" if report["fixtureErrors"] else "coverage_passed",
                      fixturesChecked=len(fixtures),exclusions=dict(exclusions))
    except (OSError,ValueError,TypeError,KeyError,AttributeError) as exc:
        report.update(status="source_error",error=type(exc).__name__+": "+str(exc)[:160])
    return report

def build(now,reader=read):
    if now.tzinfo is None:raise ValueError("timezone required")
    now=now.astimezone(TR)
    year=now.year-(now.month<7)
    cohorts=[audit(code,year,now,reader) for code in LEAGUES]
    return dict(mode="current_season_xg_input_preflight",season=year,updatedAt=now.isoformat(),
                cohorts=cohorts,coveragePassed=sum(c["status"]=="coverage_passed" for c in cohorts),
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
