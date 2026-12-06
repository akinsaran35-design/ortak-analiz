"""Separate prospective research forecasts; never modifies production data."""
import json, unicodedata
from datetime import datetime, timezone, date, timedelta
from collections import defaultdict
from pathlib import Path
from team_strength_bayes_research import load, shadow_fixture, MARKETS
from prospective_capture_window import SPORTS
from nine_league_results_pilot import result_key

def team_key(league, name):
    code=dict(zip(('E0','E1','D1','SP1','I1','F1','N1','P1','T1'),('en.1','en.2','de.1','es.1','it.1','fr.1','nl.1','pt.1','tr.1')))[league]
    return result_key(name,code,SPORTS[code])

LEAGUES=dict(zip(("İngiltere Premier Lig","İngiltere Championship","Almanya Bundesliga","İspanya La Liga","İtalya Serie A","Fransa Ligue 1","Hollanda Eredivisie","Portekiz Primeira Liga","Türkiye Süper Lig"),("E0","E1","D1","SP1","I1","F1","N1","P1","T1")))
def norm(s):
    return " ".join("".join(c for c in unicodedata.normalize("NFKD",s.casefold().replace("ı","i")) if not unicodedata.combining(c)).split())

def generate(daily, rows, now, clock=None):
    clock=clock or (lambda:now)
    hist=defaultdict(lambda:defaultdict(list))
    totals=defaultdict(lambda:[0,0,0])
    names=defaultdict(lambda:defaultdict(set))
    latest={}
    for d,l,h,a,hg,ag in sorted(rows):
        if d>=now.date():continue
        hist[l][h].append(("h",hg,ag))
        hist[l][a].append(("a",ag,hg))
        t=totals[l];t[0]+=hg;t[1]+=ag;t[2]+=1
        for team in (h,a):
            names[l][team_key(l,team)].add(team)
            latest[l,team]=d
    result=[];skipped=defaultdict(int);seen=set()
    for f in daily.get("upcoming",[]):
        try:
            kickoff=datetime.fromisoformat(f["fixtureKickoff"].replace("Z","+00:00"))
            if kickoff<=now or kickoff>now+timedelta(hours=48):continue
            l=LEAGUES[f["league"]]
            if f.get("fixtureSource")!="ESPN" or not str(f["fixtureEventId"]).isdigit():raise ValueError("fixture")
            h,a=f["match"].split(" – ")
            hs,aw=names[l][team_key(l,h)],names[l][team_key(l,a)]
            if not team_key(l,h) or not team_key(l,a) or len(hs)!=1 or len(aw)!=1:skipped["unmatched_team"]+=1;continue
            h,a=next(iter(hs)),next(iter(aw))
            if h==a or min(latest[l,h],latest[l,a])<now.date()-timedelta(days=45):skipped["stale_history"]+=1;continue
            key=(l,str(f["fixtureEventId"]))
            if key in seen:continue
            p=shadow_fixture(hist[l],totals[l],h,a)
            if p is None:skipped["insufficient_history"]+=1;continue
            stamp=clock()
            if stamp>=kickoff:skipped["started"]+=1;continue
            seen.add(key)
            result.append(dict(eventId=key[1],league=l,match=f["match"],kickoff=kickoff.isoformat(),generatedAt=stamp.isoformat(),historyCutoffExclusive=str(now.date()),models={k:dict(zip(MARKETS,v)) for k,v in p.items()}))
        except (ValueError,KeyError,TypeError,AttributeError):skipped["invalid_fixture"]+=1
    return dict(mode="research_only",productionApproved=False,updatedAt=clock().isoformat(),forecasts=result,skipped=dict(skipped))

if __name__=="__main__":
    daily=json.loads(Path("daily.json").read_text())
    rows,sources=load()
    now=datetime.now(timezone.utc)
    report=generate(daily,rows,now,lambda:datetime.now(timezone.utc))
    report["sources"]=sources
    print(json.dumps(report,ensure_ascii=False,indent=2))
