"""Bounded StatsBomb historical xG pilot. Research only; source attribution retained."""
import json,math
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date,datetime,timezone
from pathlib import Path
from open_data_inventory import get
from team_strength_research import cap,probability
from league_calibration_research import summarize
from score_backtest import score_metrics
from extra_league_score_audit import paired_date_bootstrap
BASE="https://raw.githubusercontent.com/hudl/open-data/master/data/"
MAX_EVENTS=1600
MIN_TEST=250
MIN_LEAGUE_TEST=100
# Predeclared large domestic league cohorts, not chosen by model outcomes.
MALE_LEAGUE_SEASONS={(2,27),(7,27),(11,27),(12,27)}

def match_row(m):
    try:
        d=date.fromisoformat(m["match_date"]);mid=m["match_id"]
        h=m["home_team"]["home_team_id"];a=m["away_team"]["away_team_id"]
        hg,ag=m["home_score"],m["away_score"]
        if any(type(v) is not int or v<0 for v in (mid,h,a,hg,ag)) or h==a:return None
        return d,mid,h,a,hg,ag
    except (KeyError,ValueError,TypeError):return None

def shot_xg(events,h,a):
    sums={h:0.,a:0.};seen=set();n=0
    for e in events:
        if e.get("type",{}).get("name")!="Shot":continue
        if e.get("period") not in (1,2):continue
        team=e.get("team",{}).get("id");v=e.get("shot",{}).get("statsbomb_xg");eid=e.get("id")
        if team not in sums or type(v) not in (int,float) or not math.isfinite(v) or not 0<=v<=1 or not eid or eid in seen:return None
        seen.add(eid);sums[team]+=v;n+=1
    # A missing shot feed is not a zero-xG match.
    return (sums[h],sums[a]) if n else None

def replay(rows,with_identity=False):
    history=defaultdict(list);all_goals=defaultdict(list);days=defaultdict(list);out=[]
    for d,mid,h,a,hg,ag,xg in rows:days[d].append((mid,h,a,hg,ag,xg))
    for d,batch in sorted(days.items()):
        for mid,h,a,hg,ag,xg in sorted(batch):
            hh,aa=history[h][-10:],history[a][-10:]
            if min(len(hh),len(aa))<5:continue
            def rates(seq,i):return sum(v[i] for v in seq)/len(seq)
            goals=(cap((rates(hh,0)+rates(aa,1))/2),cap((rates(aa,0)+rates(hh,1))/2))
            xgs=(cap((rates(hh,2)+rates(aa,3))/2),cap((rates(aa,2)+rates(hh,3))/2))
            gh,ga=all_goals[h][-10:],all_goals[a][-10:]
            full_goals=(cap((rates(gh,0)+rates(ga,1))/2),cap((rates(ga,0)+rates(gh,1))/2))
            row=(d,goals,xgs,tuple((u+v)/2 for u,v in zip(goals,xgs)),hg,ag,full_goals)
            out.append((*row,h,a) if with_identity else row)
        for mid,h,a,hg,ag,xg in sorted(batch):
            all_goals[h].append((hg,ag));all_goals[a].append((ag,hg))
            if xg is None:continue
            history[h].append((hg,ag,*xg));history[a].append((ag,hg,xg[1],xg[0]))
    return out

def evaluate(rows,minimum=MIN_TEST):
    if len(rows)<minimum:return dict(status="insufficient_data",tested=len(rows),minimumTestMatches=minimum)
    # Fixed weights: test whether prior xG adds value without discarding any available goal history.
    rows=[(*r,tuple((u+v)/2 for u,v in zip(r[6],r[2]))) for r in rows]
    report={}
    for name,index in (("goals_only",1),("prior_xg",2),("fixed_blend",3),("all_goals_baseline",6),("all_goals_xg_blend",7)):
        markets={}
        for i,m in enumerate(("over15","over25","btts")):
            markets[m]=summarize([(probability(r[index],i),int((r[4]+r[5]>=2,r[4]+r[5]>=3,r[4]>0 and r[5]>0)[i])) for r in rows])
        report[name]=dict(markets=markets,exactScore=score_metrics([(r[0],*r[index],r[4],r[5]) for r in rows],0.))
    paired={}
    for name,index in (("prior_xg",2),("fixed_blend",3),("all_goals_xg_blend",7)):
        paired[name]={}
        for i,m in enumerate(("over15","over25","btts")):
            by_day=defaultdict(list)
            for r in rows:
                y=int((r[4]+r[5]>=2,r[4]+r[5]>=3,r[4]>0 and r[5]>0)[i])
                by_day[r[0].isoformat()].append((probability(r[6],i)-y)**2-(probability(r[index],i)-y)**2)
            paired[name][m]=paired_date_bootstrap(by_day)
    matched={}
    for name,index in (("prior_xg",2),("fixed_blend",3)):
        matched[name]={}
        for i,m in enumerate(("over15","over25","btts")):
            by_day=defaultdict(list)
            for r in rows:
                y=int((r[4]+r[5]>=2,r[4]+r[5]>=3,r[4]>0 and r[5]>0)[i])
                by_day[r[0].isoformat()].append((probability(r[1],i)-y)**2-(probability(r[index],i)-y)**2)
            matched[name][m]=paired_date_bootstrap(by_day)
    return dict(status="research_only",tested=len(rows),minimumTestMatches=minimum,models=report,pairedAgainstAllGoals=paired,
                pairedAgainstMatchedGoals=matched,fixedAllGoalsXgWeight=.5,
                automaticApproval=False,productionModelValidated=False)

def build(getter=get,male_only=False):
    comps=getter(BASE+"competitions.json")
    groups=[]
    # A predetermined bounded pilot: latest listed domestic league seasons, no event-score selection.
    choices=sorted({(c["competition_id"],c["season_id"]):c for c in comps if not c.get("competition_international") and (not male_only or (c.get("competition_gender")=="male" and (c["competition_id"],c["season_id"]) in MALE_LEAGUE_SEASONS))}.values(),key=lambda c:(str(c.get("season_name","")),c["competition_id"],c["season_id"]),reverse=True)
    remaining=MAX_EVENTS
    seen_ids=set()
    excluded=[]
    for c in choices:
        if remaining<80:break
        cid,sid=c["competition_id"],c["season_id"]
        try: raw=getter(BASE+f"matches/{cid}/{sid}.json")
        except (OSError,ValueError,TypeError):
            excluded.append(dict(competitionId=cid,seasonId=sid,reason='source_error'));continue
        rows=[r for m in raw if (r:=match_row(m)) is not None]
        # Complete group only; exclude duplicates rather than truncating a league season.
        ids={r[1] for r in rows}
        if not 100<=len(rows)<=remaining or len(ids)!=len(rows) or ids&seen_ids:continue
        if male_only:
            teams={t for r in rows for t in r[2:4]}
            ordered={(r[2],r[3]) for r in rows}
            if len(teams)!=20 or len(ordered)!=len(rows) or len(rows)<361:
                excluded.append(dict(competitionId=cid,seasonId=sid,reason='incomplete_round_robin',matches=len(rows)));continue
        seen_ids.update(ids)
        remaining-=len(rows);groups.append((c,rows))
    coverage=[];all_test=[];league_evidence=[]
    for c,rows in groups:
        def load(r):
            try:return (*r,shot_xg(getter(BASE+f"events/{r[1]}.json"),r[2],r[3]))
            except (OSError,ValueError,TypeError,AttributeError):return (*r,None)
        with ThreadPoolExecutor(max_workers=6) as pool:loaded=list(pool.map(load,rows))
        predictions=replay(loaded)
        dates=sorted({r[0] for r in predictions})
        cutoff=dates[int(.7*len(dates))] if dates else None
        test=[r for r in predictions if cutoff and r[0]>=cutoff]
        all_test.extend(test)
        league_evidence.append(dict(competitionId=c["competition_id"],seasonId=c["season_id"],
            competition=c.get("competition_name"),season=c.get("season_name"),gender=c.get("competition_gender"),
            comparison=evaluate(test,minimum=MIN_LEAGUE_TEST)))
        coverage.append(dict(competition=c.get("competition_name"),season=c.get("season_name"),gender=c.get("competition_gender"),competitionId=c["competition_id"],seasonId=c["season_id"],matches=len(rows),xgMatches=sum(r[-1] is not None for r in loaded),forecastRows=len(predictions),testRows=len(test),testStart=cutoff.isoformat() if cutoff else None))
    return dict(cohort='male_domestic_2015_16' if male_only else 'mixed_domestic',
        requestedMaleSeasonIds=sorted(MALE_LEAGUE_SEASONS) if male_only else [],excludedGroups=excluded,
        expectedMaleSeasonCount=len(MALE_LEAGUE_SEASONS) if male_only else None,
        completeMaleCohort=(len(coverage)==len(MALE_LEAGUE_SEASONS)) if male_only else None,
        mode="historical_research_only",liveEnabled=False,modelCalibrated=False,attribution="Hudl StatsBomb Open Data",source="https://github.com/hudl/open-data",eventRequestLimit=MAX_EVENTS,minimumTestMatches=MIN_TEST,coverage=coverage,comparison=evaluate(all_test),leagueSeasonEvidence=league_evidence,
        leagueSeasonMinimumTestMatches=MIN_LEAGUE_TEST,leagueSeasonEvidenceExploratory=True,independentValidation=False,addedToCombinedCohort=0,limitation="Selected domestic seasons; pooled estimates are not evidence for an individual league or gender; prior xG and matched goals use identical available history; additional all-goals baseline includes scores even when xG is missing. Date-block paired comparison, no target-match xG. Fixed candidate rules, no fitted selection, no independent prospective validation. Source terms apply.")
def main():
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument("--male-only",action="store_true")
    args=parser.parse_args()
    report=build(male_only=args.male_only);report["updatedAt"]=datetime.now(timezone.utc).isoformat()
    Path("statsbomb_male_xg_research.json" if args.male_only else "statsbomb_xg_research.json").write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps(report,indent=2))
if __name__=="__main__":main()
