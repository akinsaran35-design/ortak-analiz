"""Read-only forward shadow probabilities from the frozen CC0 warehouse model."""
import json,hashlib
from collections import Counter
from datetime import date,datetime,timedelta
from pathlib import Path
from openfootball_warehouse import load
from warehouse_logistic_inference import FEATURES,predict
from team_strength_research import replay,probability,MARKETS
from prospective_schedule import scheduled_fixtures
from archive_fixture_gate import load as load_gate
from prospective_capture_window import identity
from football_history_cache import recover
from league_config import FIXTURE_CODES

def canonical(code,rows,today):
    found={};blocked=set()
    for (d,h,a),score in rows:
        if d>=today:continue
        _,_,hk,ak=identity(code,d.isoformat(),h,a)
        key=(d,hk,ak)
        if key in found and found[key]!=score:blocked.add(key)
        found[key]=score
    if blocked:raise ValueError("conflicting historical scores")
    return found

def validate_current_identities(code,rows,today):
    seen={}
    for (d,h,a),score in rows:
        if d>=today:continue
        key=identity(code,d.isoformat(),h,a)
        raw=(h.strip().casefold(),a.strip().casefold())
        if key in seen and seen[key]!=raw:
            raise ValueError("duplicate current fixture identity")
        seen[key]=raw

def fixture_rates(history,day,h,a,today,years):
    start=date(today.year-(today.month<7)-years,7,1)
    hist={k:v for k,v in history.items() if start<=k[0]<today}
    for team in (h,a):
        recent=[k[0] for k in hist if team in k[1:]]
        if len(recent)<5 or max(recent)<today-timedelta(days=21):raise ValueError("team_history_missing_or_stale")
    forecasts=replay(hist,day,include_identity=True,targets=[(day,h,a)])
    selected=[r for r in forecasts if r[0]==day and r[4:]==(h,a) and r[2:4]==(None,None)]
    if len(selected)!=1:raise ValueError("no matching target")
    return selected[0][1]

def fresh_history_stamp(stamp, daily_stamp, now):
    captured=datetime.fromisoformat(stamp)
    daily=datetime.fromisoformat(daily_stamp)
    if captured.tzinfo is None or daily.tzinfo is None or now.tzinfo is None:
        raise ValueError("history_timestamp_unaware")
    if not daily<=captured<=now or captured.astimezone(now.tzinfo).date()!=now.date():
        raise ValueError("current_history_not_fresh")
    return captured

def validate_model_dates(package,today):
    if package["version"]!=1:
        raise ValueError("unsupported model package version")
    training=date.fromisoformat(package["trainingCutoffExclusive"])
    selection=date.fromisoformat(package["selectionCutoffExclusive"])
    if not training<=selection<today:
        raise ValueError("invalid model chronology")

def history_coverage(rows, stamp, today):
    # Capture time is not evidence that the underlying score coverage is current.
    dates=[date.fromisoformat(row["date"]) for row in rows]
    latest=max(dates,default=None)
    age=(today-latest).days if latest is not None else None
    return dict(completedRows=len(rows),latestCompletedDate=latest.isoformat() if latest else None,
                daysSinceLatestCompleted=age,capturedAt=stamp,
                coverageStatus="unavailable" if age is None else "stale" if age>21 else "recent")

def build(root,now):
    root=Path(root);today=now.date()
    out=dict(version=1,mode="prospective_shadow_only",liveEnabled=False,modelCalibrated=False,updatedAt=now.isoformat(),forecasts=[],excluded={},status="unavailable")
    try:
        path=root/"research-data/openfootball"
        raw=(path/"frozen_logistic_models.json").read_bytes()
        package=json.loads(raw);manifest,groups=load(path)
        validate_model_dates(package,today)
        if package["mode"]!="research_only" or package["liveEnabled"] is not False or package["sourceRevision"]!=manifest["revision"] or package["featureOrder"]!=list(FEATURES):raise ValueError("model package mismatch")
        daily=json.loads((root/"daily.json").read_text());cache=json.loads((root/"football_history_cache.json").read_text())
        index=load_gate(root,now,daily["updatedAt"])
        fixtures=scheduled_fixtures(daily,index,now)
        out.update(modelSha256=hashlib.sha256(raw).hexdigest(),warehouseRows=manifest["rows"],eligibleFixtures=sum(map(len,fixtures.values())),status="observed")
    except (OSError,ValueError,TypeError,KeyError,AttributeError) as exc:
        out["reason"]=type(exc).__name__+": "+str(exc)[:160];return out
    # Include all configured leagues, even when no eligible future fixture exists.
    year=today.year-(today.month<7)
    season=f"{year}-{str(year+1)[-2:]}"
    out["historyCoverage"]={}
    for code in FIXTURE_CODES.values():
        rows,stamp=recover(cache,code,season,now)
        out["historyCoverage"][code]=dict(
            season=season,source="configured_turkey_source" if code=="tr.1" else "OpenFootball",
            warehouseSourceApproved=code!="tr.1" and code in groups,
            **history_coverage(rows,stamp,today))
    excluded=Counter()
    end=date.fromisoformat(manifest["endExclusive"])
    # Only OpenFootball-derived history; Turkey's daily cache has a different provider.
    for code,items in fixtures.items():
        if code=="tr.1" or code not in groups:
            excluded["source_not_approved"]+=len(items);continue
        try:
            year=today.year-(today.month<7)
            season=f"{year}-{str(year+1)[-2:]}"
            current,stamp=recover(cache,code,season,now)
            if not current or end!=date(year,7,1):raise ValueError("current_season_history_unavailable")
            fresh_history_stamp(stamp,daily["updatedAt"],now)
            prior=list(groups[code].items())
            extra=[((date.fromisoformat(x["date"]),x["team1"],x["team2"]),tuple(x["score"]["ft"])) for x in current]
            validate_current_identities(code,extra,today)
            history=canonical(code,prior+extra,today)
        except (ValueError,KeyError,TypeError,AttributeError) as exc:
            excluded[str(exc)[:100]]+=len(items);continue
        for day,h,a,ev in items:
            try:
                _,_,hk,ak=identity(code,day.isoformat(),h,a)
                policy=package["leaguePolicy"].get(code,{})
                rates={};markets={}
                for i,market in enumerate(MARKETS):
                    name=policy.get(market)
                    if not name:continue
                    years=package["options"][name][0]
                    if years not in rates:rates[years]=fixture_rates(history,day,hk,ak,today,years)
                    x=rates[years]
                    markets[market]=dict(model=name,probability=predict(package["models"][name][market]["parameters"],x),baseline=probability(x["legacy"],i))
                if not markets:raise ValueError("insufficient_league_validation")
                out["forecasts"].append(dict(league=code,date=day.isoformat(),home=h,away=a,fixtureEvidence=ev,markets=markets,historyCutoffExclusive=today.isoformat(),historySource="OpenFootball",currentHistoryCapturedAt=stamp))
            except (ValueError,KeyError,TypeError,AttributeError) as exc:excluded[str(exc)[:100]]+=1
    out["excluded"]=dict(excluded)
    out["forecastCount"]=len(out["forecasts"])
    return out

if __name__=="__main__":
    from results_source_pilot import TR
    out=build(Path("."),datetime.now(TR))
    Path("warehouse_shadow_forecasts.json").write_text(json.dumps(out,ensure_ascii=False,indent=2)+"\n")
    print("WAREHOUSE SHADOW:",json.dumps({k:v for k,v in out.items() if k!="forecasts"},ensure_ascii=False))
