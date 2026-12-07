"""Research-only regularized opponent-adjusted venue strengths."""
import numpy as np
from .conditional_research import conditional_markets

def opponent_features(features, history, home, away, prior=8., iterations=8):
    teams=sorted(set(history.home)|set(history.away))
    ids={t:i for i,t in enumerate(teams)}
    if home not in ids or away not in ids:
        return None
    h=history.home.map(ids).to_numpy(dtype=int)
    a=history.away.map(ids).to_numpy(dtype=int)
    n=len(teams)
    hc=dict(features["home_coeff"])
    ac=dict(features["away_coeff"])
    for half in ("ht","sh"):
        for venue,col,attack_idx,defense_idx in (
            ("home",half+"_hg",h,a),("away",half+"_ag",a,h)):
            goals=history[col].to_numpy(dtype=float)
            mu=goals.mean()
            if not np.isfinite(goals).all() or (goals<0).any() or mu<=0:
                return None
            att=np.ones(n); defense=np.ones(n)
            ga=np.bincount(attack_idx,weights=goals,minlength=n)
            gd=np.bincount(defense_idx,weights=goals,minlength=n)
            for _ in range(iterations):
                att=(ga+prior*mu)/(mu*(np.bincount(attack_idx,weights=defense[defense_idx],minlength=n)+prior))
                defense=(gd+prior*mu)/(mu*(np.bincount(defense_idx,weights=att[attack_idx],minlength=n)+prior))
            if venue=="home":
                hc["home_att_"+half]=float(att[ids[home]])
                ac["away_def_"+half]=float(defense[ids[away]])
            else:
                ac["away_att_"+half]=float(att[ids[away]])
                hc["home_def_"+half]=float(defense[ids[home]])
    return {**features,"home_coeff":hc,"away_coeff":ac}

def opponent_markets(features,history,home,away):
    adjusted=opponent_features(features,history,home,away)
    return conditional_markets(adjusted,history) if adjusted is not None else None
