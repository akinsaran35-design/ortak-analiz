"""
Poisson-based model for half-time and second-half goals.
Independent Poisson for HT home/away and SH home/away.
Rates adjusted by team form, home/away coefficients, and optional HT score effect.
"""
import numpy as np
from scipy.stats import poisson
from typing import Dict, Tuple, Optional
import itertools


def poisson_probs(lam: float, max_goals: int = 8) -> np.ndarray:
    """Probability mass for 0..max_goals under Poisson(lam)."""
    if lam <= 0 or not np.isfinite(lam):
        lam = 0.1
    k = np.arange(0, max_goals + 1)
    p = poisson.pmf(k, lam)
    p = p / p.sum()  # renormalize in case of truncation
    return p


def expected_rates(features: Dict, league_avg: Optional[Dict] = None, ht_effect: Optional[Dict] = None) -> Dict:
    """
    Compute expected HT and SH goal rates for home and away.
    Uses form + coefficients. Optionally modulates SH by typical HT effect.
    """
    defaults = {"ht_hg": 0.55, "ht_ag": 0.40, "sh_hg": 0.75, "sh_ag": 0.55}
    reference = league_avg if league_avg is not None else features.get("league_avg", {})
    league_avg = {k: float(reference[k]) if k in reference and np.isfinite(reference[k]) and reference[k] > 0 else v for k,v in defaults.items()}

    hc = features.get("home_coeff", {})
    ac = features.get("away_coeff", {})
    hf7 = features.get("home_form7", {})
    af7 = features.get("away_form7", {})

    # Base rates from coefficients * league avg
    ht_home = league_avg["ht_hg"] * hc.get("home_att_ht", 1.0) * ac.get("away_def_ht", 1.0)
    ht_away = league_avg["ht_ag"] * ac.get("away_att_ht", 1.0) * hc.get("home_def_ht", 1.0)
    sh_home = league_avg["sh_hg"] * hc.get("home_att_sh", 1.0) * ac.get("away_def_sh", 1.0)
    sh_away = league_avg["sh_ag"] * ac.get("away_att_sh", 1.0) * hc.get("home_def_sh", 1.0)

    # Blend with recent form (simple weighted)
    if hf7.get("matches", 0) >= 5:
        ht_home = 0.6 * ht_home + 0.4 * hf7.get("ht_goals_scored", ht_home)
        sh_home = 0.6 * sh_home + 0.4 * hf7.get("sh_goals_scored", sh_home)
    if af7.get("matches", 0) >= 5:
        ht_away = 0.6 * ht_away + 0.4 * af7.get("ht_goals_scored", ht_away)
        sh_away = 0.6 * sh_away + 0.4 * af7.get("sh_goals_scored", sh_away)

    # Cap extremes
    for key in ["ht_home", "ht_away", "sh_home", "sh_away"]:
        pass  # will assign below
    rates = {
        "ht_home": np.clip(ht_home, 0.15, 2.5),
        "ht_away": np.clip(ht_away, 0.10, 2.2),
        "sh_home": np.clip(sh_home, 0.20, 3.0),
        "sh_away": np.clip(sh_away, 0.15, 2.8),
    }
    if ht_effect is not None:
        rates["ht_effect"] = ht_effect
    return rates


def compute_all_markets(rates: Dict, max_goals: int = 6) -> Dict:
    """Evaluate all markets on the same normalized joint score distribution.
    Extend score support until omitted Poisson mass is negligible.
    Optional halftime state effects are evaluated only when explicitly supplied.
    """
    effects = rates.get("ht_effect") or {}
    def distribution(lam):
        lam = float(lam)
        if not np.isfinite(lam) or lam < 0:
            raise ValueError("Invalid goal rate")
        limit = max(max_goals, int(poisson.ppf(1-1e-12, lam)))
        p = poisson.pmf(np.arange(limit+1), lam)
        return p / p.sum()
    half = np.outer(distribution(rates["ht_home"]), distribution(rates["ht_away"]))
    combos = {k:0.0 for k in ("HH","HD","HA","DH","DD","DA","AH","AD","AA")}
    keys = ("ht_btts_yes","sh_btts_yes","both_halves_btts_yes","both_halves_btts_no",
            "ht_over_05","ht_over_15","ht_over_25","sh_over_05","sh_over_15","sh_over_25")
    result = dict.fromkeys(keys, 0.0)
    cache = {}
    for i,j in np.ndindex(half.shape):
        weight = float(half[i,j])
        state = (i>j)-(i<j)
        effect = effects.get((i,j),effects.get(state,(1.,1.)))
        if isinstance(effect, dict):
            effect = (effect.get("sh_hg_mult",1.),effect.get("sh_ag_mult",1.))
        mh,ma = map(float,effect)
        if not all(np.isfinite(v) and 0 < v <= 5 for v in (mh,ma)):
            raise ValueError("Invalid halftime effect")
        pair = (mh,ma)
        if pair not in cache:
            p = np.outer(distribution(rates["sh_home"]*mh),distribution(rates["sh_away"]*ma))
            h,a = np.indices(p.shape)
            cache[pair] = (p,h-a,float(p[(h>0)&(a>0)].sum()),
                           [float(p[h+a>n].sum()) for n in (0,1,2)])
        p,diff,b2,over = cache[pair]
        ht = "H" if state>0 else "A" if state<0 else "D"
        final = diff+i-j
        for label,mask in (("H",final>0),("D",final==0),("A",final<0)):
            combos[ht+label] += weight*float(p[mask].sum())
        b1 = i>0 and j>0
        result["ht_btts_yes"] += weight*b1
        result["sh_btts_yes"] += weight*b2
        result["both_halves_btts_yes"] += weight*b1*b2
        result["both_halves_btts_no"] += weight*(not b1)*(1-b2)
        for n,suffix in enumerate(("05","15","25")):
            result["ht_over_"+suffix] += weight*(i+j>n)
            result["sh_over_"+suffix] += weight*over[n]
    total = sum(combos.values())
    if not np.isfinite(total) or abs(total-1)>1e-9:
        raise ValueError("Invalid joint probability mass")
    combos = {k:v/total for k,v in combos.items()}
    result = {k:float(np.clip(v/total,0,1)) for k,v in result.items()}
    return {"ht_ft":combos,**result,"ht_btts_no":1-result["ht_btts_yes"],
            "sh_btts_no":1-result["sh_btts_yes"],"rates":rates}


def predict_poisson(features: Dict, league_avg: Optional[Dict] = None) -> Dict:
    """Full Poisson prediction for a match."""
    if not features.get("sufficient_data", False):
        return {"status": "PAS", "reason": "insufficient_data"}
    rates = expected_rates(features, league_avg)
    markets = compute_all_markets(rates)
    markets["model"] = "poisson"
    markets["status"] = "OK"
    return markets
