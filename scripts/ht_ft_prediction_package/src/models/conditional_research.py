"""Research-only conditional half score model. Not a production predictor."""
import numpy as np
from .poisson_model import expected_rates, compute_all_markets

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
    rates["ht_effect"] = factors
    markets = compute_all_markets(rates, max_goals=max_goals)
    return {"ht_ft": markets["ht_ft"], **{k: markets[k] for k in MARKETS}}
