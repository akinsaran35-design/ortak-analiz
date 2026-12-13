"""Chronological Elo + Poisson comparison; research only."""
import math,json
from collections import defaultdict
from itertools import groupby
from calibration_walkforward_v2 import load,predict,strengths,metrics,MARKETS
from team_strength_bayes_research import probabilities

def walk(rows):
    history=defaultdict(lambda:defaultdict(list))
    ratings=defaultdict(lambda:1500.)
    totals=defaultdict(lambda:[0.,0])
    goal_totals=defaultdict(lambda:[0,0,0])
    output=[]
    for day,batch in groupby(sorted(rows),key=lambda r:r[0]):
        batch=list(batch)
        changes=defaultdict(float)
        for _,league,h,a,hg,ag in batch:
            hist=history[league]
            x,y=strengths(hist,h,"h"),strengths(hist,a,"a")
            rh,ra=ratings[league,h],ratings[league,a]
            n=totals[league][1]
            # Regularized home advantage estimated only from earlier dates.
            advantage=400*math.log10((totals[league][0]+25)/(n-totals[league][0]+25))
            diff=rh-ra
            expected=1/(1+10**(-(diff+advantage)/400))
            actual=1. if hg>ag else 0. if hg<ag else .5
            delta=20*(actual-expected)
            changes[league,h]+=delta
            changes[league,a]-=delta
            if x is None or y is None or n<100:continue
            lh,la=(x[0]+y[1])/2,(y[0]+x[1])/2
            base=predict(hist,h,a)
            # Fixed modest strength correction; preserve total expected goals.
            factor=math.exp(max(-.5,min(.5,diff/800)))
            sh,sa=lh*factor,la/factor
            scale=(lh+la)/(sh+sa) if sh+sa else 1.
            challenger=probabilities(sh*scale,sa*scale)
            # Additional fixed challenger: regularized venue-specific league scoring
            # priors and Elo adjustment without forcing total goals to remain constant.
            gh,ga,gn=goal_totals[league]
            mu_h,mu_a=(gh+30*1.5)/(gn+30),(ga+30*1.2)/(gn+30)
            shrink=10/15
            bh=shrink*lh+(1-shrink)*mu_h
            ba=shrink*la+(1-shrink)*mu_a
            adjusted=probabilities(bh*factor,ba/factor)
            prior_only=probabilities(bh,ba)
            output.append((day,league,base,challenger,(int(hg+ag>=2),int(hg+ag>=3),int(hg>0 and ag>0)),prior_only,adjusted))
        for key,delta in changes.items():ratings[key]+=delta
        for _,league,h,a,hg,ag in batch:
            history[league][h].append(("h",hg,ag))
            history[league][a].append(("a",ag,hg))
            totals[league][0]+=1 if hg>ag else .5 if hg==ag else 0
            totals[league][1]+=1
            goal_totals[league][0]+=hg
            goal_totals[league][1]+=ag
            goal_totals[league][2]+=1
    return output

def evaluate(rows):
    forecasts=walk(rows)
    days=sorted({r[0] for r in forecasts})
    result={"mode":"historical_research_only","productionApproved":False,"period":"exploratory_previously_reviewed_period","forecasts":len(forecasts)}
    if len(days)<10:return dict(result,status="insufficient_days")
    cutoff=days[int(len(days)*.8)]
    test=[r for r in forecasts if r[0]>=cutoff]
    if len(test)<100:return dict(result,status="insufficient_test",testN=len(test))
    def summarize(sample):
        return {m:{name:metrics([(r[col][i],r[4][i]) for r in sample]) for name,col in (("poisson",2),("elo_poisson",3),("venue_prior",5),("venue_prior_elo",6))} for i,m in enumerate(MARKETS)}
    return dict(result,status="evaluated",testFrom=str(cutoff),testN=len(test),markets=summarize(test),leagues={l:{"n":len(s),"markets":summarize(s)} for l in sorted({r[1] for r in test}) if (s:=[r for r in test if r[1]==l])})

if __name__=="__main__":
    rows,sources=load()
    report=evaluate(rows)
    report["sources"]=sources
    print(json.dumps(report,ensure_ascii=False,indent=2))
    if report["status"]!="evaluated" or not sources or not all(s.get("rows",0)>0 for s in sources):raise SystemExit(1)
