"""Current-season same-provider model replay and prospective shadow preview; never production."""
import hashlib,json,math
from collections import Counter,defaultdict
from datetime import datetime,date,timedelta
from pathlib import Path
from current_season_xg_preflight import (CURRENT_EXPORT_BASE, LEAGUES, SOURCES, parse_sportmonks,
    reconcile, canonical, fetch_season, fixture_batch, TR, read, MIN_AGREEMENT, MIN_TEAM, MAX_AGE)
from statsbomb_xg_research import replay,evaluate
from team_strength_research import cap,probability,MARKETS
from score_backtest import score_probability

def rates(history,h,a,cutoff):
    teams=defaultdict(list)
    for d,mid,home,away,hg,ag,xg in sorted(history):
        if d>=cutoff or xg is None:continue
        teams[home].append((hg,ag,*xg,d))
        teams[away].append((ag,hg,xg[1],xg[0],d))
    hh,aa=teams[h][-10:],teams[a][-10:]
    if min(len(hh),len(aa))<MIN_TEAM:return None
    if any((cutoff-max(v[4] for v in seq)).days>MAX_AGE for seq in (hh,aa)):return None
    def mean(seq,i):return sum(v[i] for v in seq)/len(seq)
    goals=(cap((mean(hh,0)+mean(aa,1))/2),cap((mean(aa,0)+mean(hh,1))/2))
    xg=(cap((mean(hh,2)+mean(aa,3))/2),cap((mean(aa,2)+mean(hh,3))/2))
    return {"goals_only":goals,"prior_xg":xg,"fixed_blend":tuple((u+v)/2 for u,v in zip(goals,xg))}

def forecast(history,fixture,code,now):
    kickoff=datetime.fromisoformat(fixture["kickoff"].replace("Z","+00:00"))
    day=date.fromisoformat(fixture["date"])
    if kickoff.tzinfo is None or kickoff<=now or day<=now.astimezone(TR).date() or kickoff.astimezone(TR).date()!=day:return None
    h,a=canonical(code,fixture["home"]),canonical(code,fixture["away"])
    if not h or not a or h==a:return None
    # No inputs from the current or future local date even if source returns them.
    prior=[r for r in history if r[0]<now.astimezone(TR).date()]
    model_rates=rates(prior,h,a,day)
    if model_rates is None:return None
    models={}
    for name,(x,y) in model_rates.items():
        ranks=sorted(((score_probability(x,y,i,j,0.),i,j) for i in range(11) for j in range(11)),key=lambda z:(-z[0],z[1],z[2]))[:3]
        models[name]=dict(rates=[x,y],probabilities={m:probability((x,y),i) for i,m in enumerate(MARKETS)},
                          topScores=[dict(score=[i,j],probability=p) for p,i,j in ranks])
    return dict(league=code,eventId=fixture["eventId"],kickoff=kickoff.isoformat(),
                capturedAt=now.isoformat(),date=day.isoformat(),home=h,away=a,models=models)

def collect(code,year,now,reader):
    day=now.astimezone(TR).date()
    url=f"{CURRENT_EXPORT_BASE}/{LEAGUES[code][0]}/{year}/fixtures.csv"
    raw=reader(url);parsed,_=parse_sportmonks(raw,code,year)
    ref,status=fetch_season((code,SOURCES[code][0],year),reader,end=day)
    if status["error"]:raise ValueError("reference unavailable")
    matched,agreement,_=reconcile({k:v for k,v in parsed.items() if k[0]<day},ref,code)
    if not ref or len(matched)/len(ref)<MIN_AGREEMENT or agreement.get("reportedXgPairs",0)/len(ref)<MIN_AGREEMENT or agreement.get("scoreConflict",0):
        raise ValueError("coverage gate failed")
    fixtures=[]
    for offset in (1,2,3):
        batch,error=fixture_batch(code,day+timedelta(days=offset),now,reader)
        if error:raise ValueError("schedule incomplete")
        fixtures.extend(batch)
    ids=Counter(f["eventId"] for f in fixtures)
    keys=Counter((f["date"],canonical(code,f["home"]),canonical(code,f["away"])) for f in fixtures)
    previews=[]
    for f in fixtures:
        if ids[f["eventId"]]!=1 or keys[(f["date"],canonical(code,f["home"]),canonical(code,f["away"]))]!=1:continue
        entry=forecast(matched,f,code,now)
        if entry is not None:previews.append(entry)
    # Retrospective comparison only; this is not independent prospective evidence.
    return dict(league=code,status="research_only",matched=len(matched),sourceSha256=hashlib.sha256(raw).hexdigest(),
                source=url),replay(matched),previews

def build(now,reader=read):
    if now.tzinfo is None:raise ValueError("timezone required")
    now=now.astimezone(TR);year=now.year-(now.month<7)
    cohorts=[];replayed=[];previews=[]
    for code in LEAGUES:
        try:
            cohort,rows,entries=collect(code,year,now,reader)
            cohort.update(replayMatches=len(rows),previewMatches=len(entries))
            cohorts.append(cohort);replayed.extend(rows);previews.extend(entries)
        except (OSError,ValueError,TypeError,KeyError,AttributeError) as exc:
            cohorts.append(dict(league=code,status="unavailable",reason=type(exc).__name__+": "+str(exc)[:120]))
    # A preview that finishes after kickoff cannot be represented as a pre-match capture.
    finished=datetime.now(TR)
    previews=[p for p in previews if datetime.fromisoformat(p["kickoff"])>finished]
    return dict(mode="isolated_shadow_preview",updatedAt=now.isoformat(),completedAt=finished.isoformat(),
                cohorts=cohorts,replayComparison=evaluate(replayed),replayMatches=len(replayed),
                previewMatches=len(previews),previews=previews,prospectiveSettled=0,
                appendOnlyLedger=False,productionModelValidated=False,productionEnabled=False,
                upstreamRightsVerified=False,xgValuesIndependentlyVerified=False,
                existingArchivesModified=False,automaticApproval=False)

if __name__=="__main__":
    report=build(datetime.now(TR))
    Path("current_xg_shadow_preview.json").write_text(json.dumps(report,indent=2,allow_nan=False)+"\n")
    print("CURRENT_XG_SHADOW_SUMMARY",json.dumps({k:v for k,v in report.items() if k!="previews"},allow_nan=False))
