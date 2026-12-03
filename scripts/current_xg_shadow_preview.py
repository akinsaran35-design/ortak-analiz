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

def pair_archived_baseline(previews,records,now):
    """Read-only, same fixture and capture-day comparison; never overwrite production."""
    from league_config import FIXTURE_CODES
    labels={"over15":"1.5 Üst","over25":"2.5 Üst","btts":"KG Var"}
    indexed=defaultdict(list)
    for r in records.values():
        try:
            code=FIXTURE_CODES[r["league"]]
            h,a=r["match"].split(" – ")
            indexed[code,r["date"],canonical(code,h),canonical(code,a)].append(r)
        except (KeyError,ValueError,TypeError,AttributeError):continue
    counts=Counter();pairs=[]
    def dt(v):
        t=datetime.fromisoformat(v.replace("Z","+00:00"))
        if t.tzinfo is None:raise ValueError("naive time")
        return t
    for p in previews:
        try:
            k=(p["league"],p["date"],p["home"],p["away"])
            candidates=indexed[k]
            if len(candidates)!=1:
                counts["missingOrAmbiguousArchive"]+=1;continue
            r=candidates[0];ev=r.get("fixtureEvidence") or {};timing=r.get("forecastTiming") or {}
            kickoff=dt(p["kickoff"]);captured=dt(p["capturedAt"]);baseline=dt(r["recordedAt"])
            if r.get("result") is not None or not captured<=now<kickoff or not baseline<=now or kickoff.astimezone(TR).date().isoformat()!=p["date"] or captured.astimezone(TR).date()>=kickoff.astimezone(TR).date():
                counts["invalidTimeOrSettled"]+=1;continue
            if str(ev.get("eventId"))!=str(p["eventId"]) or ev.get("source")!="ESPN" or dt(ev["kickoff"])!=kickoff or dt(ev["observedAt"])>baseline:
                counts["fixtureEvidenceMismatch"]+=1;continue
            day=captured.astimezone(TR).date().isoformat()
            if baseline.astimezone(TR).date().isoformat()!=day or timing.get("version")!="6.82" or timing.get("historyCutoffExclusive")!=day:
                counts["differentCaptureDayOrCutoff"]+=1;continue
            if not dt(timing["generationStartedAt"])<=dt(timing["generationCompletedAt"])<=baseline or date.fromisoformat(timing["historyThrough"])>=date.fromisoformat(day):
                counts["invalidTimeOrSettled"]+=1;continue
            def prob(v,upper):
                if type(v) not in (int,float) or not math.isfinite(v) or not 0<=v<=upper:raise ValueError("invalid probability")
                return v/upper
            models={"archived_daily":{m:prob(r["markets"][label],100) for m,label in labels.items()}}
            for name in ("goals_only","prior_xg","fixed_blend"):
                models[name]={m:prob(p["models"][name]["probabilities"][m],1) for m in labels}
            if any(v["over25"]>v["over15"] for v in models.values()):raise ValueError("inconsistent totals")
            pairs.append(dict(league=p["league"],date=p["date"],home=p["home"],away=p["away"],eventId=p["eventId"],kickoff=p["kickoff"],recordedAt=now.isoformat(),baselineRecordedAt=r["recordedAt"],shadowCapturedAt=p["capturedAt"],baselineModelVersion=r.get("modelVersion"),models=models,result=None))
        except (KeyError,ValueError,TypeError,AttributeError):
            counts["invalidEvidenceOrProbability"]+=1
    return dict(mode="read_only_same_fixture_candidates",matched=len(pairs),excluded=dict(counts),
        sameCaptureDayRequired=True,sameSourceDataEstablished=False,appendOnlyLedger=False,
        upstreamRightsVerified=False,productionEnabled=False,prospectiveSettled=0,pairs=pairs)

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
    archive=Path(__file__).resolve().parent.parent/"prediction_archive.json"
    try:
        report["archivedBaselineComparison"]=pair_archived_baseline(report["previews"],json.loads(archive.read_text()),datetime.fromisoformat(report["completedAt"]))
    except (OSError,ValueError,TypeError,AttributeError):
        report["archivedBaselineComparison"]=dict(mode="unavailable",matched=0,pairs=[],productionEnabled=False)
    Path("current_xg_shadow_preview.json").write_text(json.dumps(report,indent=2,allow_nan=False)+"\n")
    summary={k:v for k,v in report.items() if k not in ("previews","archivedBaselineComparison")}
    summary["archivedBaselineComparison"]={k:v for k,v in report["archivedBaselineComparison"].items() if k!="pairs"}
    print("CURRENT_XG_SHADOW_SUMMARY",json.dumps(summary,allow_nan=False))
