"""Research-only conditional half score model. Not a production predictor."""
import numpy as np
from .poisson_model import expected_rates, poisson_probs

CODES = ("HH","HD","HA","DH","DD","DA","AH","AD","AA")
MARKETS = ("ht_btts_yes","sh_btts_yes","both_halves_btts_yes","both_halves_btts_no",
           "ht_over_05","ht_over_15","ht_over_25","sh_over_05","sh_over_15","sh_over_25")

def conditional_markets(features, history, max_goals=10):
    cols = ["ht_hg","ht_ag","sh_hg","sh_ag"]
    avg = history[cols].mean().to_dict()
    if not all(np.isfinite(v) and v > 0 for v in avg.values()):
        return None
    rates = expected_rates(features, league_avg=avg)
    # Estimate second-half score-state effects exclusively from past league matches.
    # Shrink small groups toward the league mean (30 pseudo-observations).
    states = np.sign(history["ht_hg"] - history["ht_ag"])
    factors = {}
    for state in (-1,0,1):
        group = history.loc[states == state]
        factors[state] = tuple((group[c].sum()+30*avg[c]) /
                               ((len(group)+30)*avg[c]) for c in ("sh_hg","sh_ag"))
    axis = np.arange(max_goals+1)
    h,a = np.meshgrid(axis,axis,indexing="ij")
    diff = h-a
    sh_btts = (h>0)&(a>0)
    total = h+a
    half = np.outer(poisson_probs(rates["ht_home"],max_goals),
                    poisson_probs(rates["ht_away"],max_goals))
    second = {s:np.outer(poisson_probs(rates["sh_home"]*f[0],max_goals),
                         poisson_probs(rates["sh_away"]*f[1],max_goals))
              for s,f in factors.items()}
    result = dict.fromkeys(MARKETS,0.0)
    combos = dict.fromkeys(CODES,0.0)
    for i,j in np.ndindex(half.shape):
        weight = float(half[i,j])
        state = int(np.sign(i-j))
        p = second[state]
        ht = "H" if state>0 else "A" if state<0 else "D"
        final = diff+i-j
        for label,mask in (("H",final>0),("D",final==0),("A",final<0)):
            combos[ht+label] += weight*float(p[mask].sum())
        b1 = i>0 and j>0
        b2 = float(p[sh_btts].sum())
        result["ht_btts_yes"] += weight*b1
        result["sh_btts_yes"] += weight*b2
        result["both_halves_btts_yes"] += weight*b1*b2
        result["both_halves_btts_no"] += weight*(not b1)*(1-b2)
        for threshold,suffix in ((0,"05"),(1,"15"),(2,"25")):
            result["ht_over_"+suffix] += weight*(i+j>threshold)
            result["sh_over_"+suffix] += weight*float(p[total>threshold].sum())
    assert abs(sum(combos.values())-1)<1e-8
    return {"ht_ft":combos,**{k:min(1.,max(0.,v)) for k,v in result.items()}}
