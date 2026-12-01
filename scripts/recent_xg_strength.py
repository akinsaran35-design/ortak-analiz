"""Prior-date team strength and recency features; research only."""
from collections import defaultdict
import math
from extra_league_score_audit import ELO_INITIAL,elo_delta,elo_expected

def strength_rows(matches):
    ratings=defaultdict(lambda:ELO_INITIAL)
    history=defaultdict(list)
    days=defaultdict(list)
    for d,mid,h,a,hg,ag,xg in matches:days[d].append((mid,h,a,hg,ag,xg))
    out={}
    for day,batch in sorted(days.items()):
        deltas=defaultdict(float)
        records=[]
        for mid,h,a,hg,ag,xg in sorted(batch):
            rh,ra=ratings[h],ratings[a]
            f={"elo_home":rh,"elo_away":ra,"elo_difference":rh-ra,"elo_home_expected":elo_expected(rh,ra)}
            for side,team in (("home",h),("away",a)):
                for n in (5,10):
                    past=history[team][-n:]
                    weights=[math.exp(-math.log(2)*(day-r[0]).days/30) for r in past]
                    prefix=f"{side}_strength{n}_"
                    f[prefix+"matches"]=len(past)
                    f[prefix+"points"]=sum(w*r[1] for w,r in zip(weights,past))/sum(weights) if weights else None
                    present=[(w,r) for w,r in zip(weights,past) if r[2] is not None]
                    f[prefix+"xg_matches"]=len(present)
                    for i,name in ((2,"adjusted_xgf"),(3,"adjusted_xga")):
                        f[prefix+name]=sum(w*r[i] for w,r in present)/sum(w for w,r in present) if present else None
            out[(day,h,a)]=f
            delta=elo_delta(rh,ra,hg,ag)
            deltas[h]+=delta;deltas[a]-=delta
            for team,opp,gf,ga,x in ((h,ra,hg,ag,xg),(a,rh,ag,hg,xg[::-1] if xg is not None else None)):
                # Fixed heuristic: discount attack against weaker opponents and
                # discount concessions against stronger opponents. Not fitted.
                factor=max(.5,min(2.,math.exp((opp-ELO_INITIAL)/800)))
                records.append((team,(day,3 if gf>ga else 1 if gf==ga else 0,
                    x[0]*factor if x is not None else None,x[1]/factor if x is not None else None)))
        for team,delta in deltas.items():ratings[team]+=delta
        for team,rec in records:history[team].append(rec)
    return out
