"""Research preview only; uses the frozen Elo+shots Poisson formula, not production."""
import json
from datetime import datetime,timedelta
from pathlib import Path
from collections import defaultdict
from results_source_pilot import TR,read
from extra_league_training_inventory import parse_season,deduplicate
from exact_score_distribution_research import prepare,enriched_rates,top_scores
from bayes_daily_shadow import LEAGUES,team_key

def generate(daily,now,clock,reader=read):
    cutoff=now.date()
    fixtures=[]
    for f in daily.get("upcoming",[]):
        try:
            k=datetime.fromisoformat(f["fixtureKickoff"].replace("Z","+00:00"))
            if not now+timedelta(minutes=5)<k<=now+timedelta(days=3) or f.get("fixtureSource")!="ESPN":continue
            l=LEAGUES[f["league"]]
            h,a=f["match"].split(" – ")
            if not str(f["fixtureEventId"]).isdigit():continue
            fixtures.append((f,k,l,team_key(l,h),team_key(l,a)))
        except (ValueError,TypeError,KeyError,AttributeError):continue
    rows=[];errors=[]
    for l in sorted({x[2] for x in fixtures}):
        league_rows=[]
        for year in range(2023,cutoff.year+1):
            if cutoff.month<7 and year==cutoff.year:continue
            url=f"https://football-data.co.uk/mmz4281/{year%100:02d}{(year+1)%100:02d}/{l}.csv"
            try:
                rs,_=parse_season(reader(url),l,year,url,end=cutoff)
                for r in rs:
                    r["home"]=team_key(l,r["home"]);r["away"]=team_key(l,r["away"])
                league_rows.extend(r for r in rs if r["home"] and r["away"] and r["home"]!=r["away"])
            except (OSError,ValueError,TypeError,KeyError,AttributeError) as e:
                errors.append(l+":"+str(year)+":"+type(e).__name__)
                league_rows=[];break
        rows.extend(league_rows)
    rows,_,_=deduplicate(rows)
    latest={}
    for r in rows:
        for t in (r["home"],r["away"]):latest[r["league"],t]=max(latest.get((r["league"],t),""),r["date"])
    eligible={}
    for f,k,l,h,a in fixtures:
        if not h or not a or h==a or any(latest.get((l,t),"")<(cutoff-timedelta(days=45)).isoformat() for t in (h,a)):continue
        eligible.setdefault((l,h,a),[]).append((f,k))
    # Synthetic target rows are all on cutoff day and never enter any target feature.
    targets=[dict(league=l,date=cutoff.isoformat(),home=h,away=a,score=[0,0],stats={},source="fixture_target_only",verification="single_source_only") for l,h,a in eligible]
    forecast=[]
    for r in prepare(rows+targets):
        if r["date"]!=cutoff.isoformat():continue
        fts=r["features"]
        if any(fts.get(side+"_last10_shotsOnTarget_sample",0)<5 for side in ("home","away")):continue
        if any(fts.get(side+"_last10_goals_sample",0)<10 for side in ("home","away")):continue
        h,a=enriched_rates(r,.5,True)
        scores=top_scores(r,("elo_shots",.5,0.))
        for f,k in eligible[r["league"],r["home"],r["away"]]:
            stamp=clock()
            if stamp+timedelta(minutes=5)>=k:continue
            forecast.append(dict(date=f["date"],league=f["league"],match=f["match"],eventId=str(f["fixtureEventId"]),kickoff=k.isoformat(),generatedAt=stamp.isoformat(),historyCutoffExclusive=cutoff.isoformat(),expectedGoals=[h,a],topScores=[dict(score=[i,j],probability=p) for p,i,j in scores]))
    return dict(mode="research_only",productionApproved=False,model="elo_shots_poisson_frozen",updatedAt=clock().isoformat(),sourceUpdatedAt=daily.get("updatedAt"),errors=errors,forecasts=forecast)

if __name__=="__main__":
    clock=lambda:datetime.now(TR)
    report=generate(json.loads(Path("daily.json").read_text()),clock(),clock)
    Path("current_exact_score_preview.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n")
    print(json.dumps(dict(forecasts=len(report["forecasts"]),errors=report["errors"])))
