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
    return rates


def compute_all_markets(rates: Dict, max_goals: int = 6) -> Dict:
    """
    From independent Poisson rates for HT and SH, compute all requested markets.
    Returns probabilities for HT/FT 9 combos, BTTS halves, O/U, etc.
    """
    p_ht_h = poisson_probs(rates["ht_home"], max_goals)
    p_ht_a = poisson_probs(rates["ht_away"], max_goals)
    p_sh_h = poisson_probs(rates["sh_home"], max_goals)
    p_sh_a = poisson_probs(rates["sh_away"], max_goals)

    # Joint HT and SH (independent)
    # We'll enumerate possible HT and SH scores
    ht_ft_probs = {combo: 0.0 for combo in [
        "HH", "HD", "HA", "DH", "DD", "DA", "AH", "AD", "AA"
    ]}
    ht_btts_yes = 0.0
    sh_btts_yes = 0.0
    both_halves_btts_yes = 0.0
    both_halves_btts_no = 0.0  # neither half has BTTS

    ht_over = {0.5: 0.0, 1.5: 0.0, 2.5: 0.0}
    sh_over = {0.5: 0.0, 1.5: 0.0, 2.5: 0.0}

    for ht_h in range(max_goals + 1):
        for ht_a in range(max_goals + 1):
            p_ht = p_ht_h[ht_h] * p_ht_a[ht_a]
            if p_ht < 1e-8:
                continue
            ht_total = ht_h + ht_a
            ht_btts = (ht_h > 0 and ht_a > 0)
            if ht_btts:
                ht_btts_yes += p_ht

            for line in [0.5, 1.5, 2.5]:
                if ht_total > line:
                    ht_over[line] += p_ht

            # HT result
            if ht_h > ht_a:
                ht_res = "H"
            elif ht_h == ht_a:
                ht_res = "D"
            else:
                ht_res = "A"

            for sh_h in range(max_goals + 1):
                for sh_a in range(max_goals + 1):
                    p_sh = p_sh_h[sh_h] * p_sh_a[sh_a]
                    p = p_ht * p_sh
                    if p < 1e-10:
                        continue

                    sh_total = sh_h + sh_a
                    sh_btts = (sh_h > 0 and sh_a > 0)
                    if sh_btts:
                        sh_btts_yes += p
                    if ht_btts and sh_btts:
                        both_halves_btts_yes += p
                    if not ht_btts and not sh_btts:
                        both_halves_btts_no += p

                    for line in [0.5, 1.5, 2.5]:
                        if sh_total > line:
                            sh_over[line] += p

                    # FT result
                    ft_h = ht_h + sh_h
                    ft_a = ht_a + sh_a
                    if ft_h > ft_a:
                        ft_res = "H"
                    elif ft_h == ft_a:
                        ft_res = "D"
                    else:
                        ft_res = "A"

                    combo = ht_res + ft_res
                    ht_ft_probs[combo] += p

    # Normalize HT/FT (should already sum ~1)
    total_htft = sum(ht_ft_probs.values())
    if total_htft > 0:
        ht_ft_probs = {k: v / total_htft for k, v in ht_ft_probs.items()}

    return {
        "ht_ft": ht_ft_probs,
        "ht_btts_yes": min(ht_btts_yes, 1.0),
        "ht_btts_no": max(1.0 - ht_btts_yes, 0.0),
        "sh_btts_yes": min(sh_btts_yes, 1.0),
        "sh_btts_no": max(1.0 - sh_btts_yes, 0.0),
        "both_halves_btts_yes": min(both_halves_btts_yes, 1.0),
        "both_halves_btts_no": min(both_halves_btts_no, 1.0),
        "ht_over_05": ht_over[0.5],
        "ht_over_15": ht_over[1.5],
        "ht_over_25": ht_over[2.5],
        "sh_over_05": sh_over[0.5],
        "sh_over_15": sh_over[1.5],
        "sh_over_25": sh_over[2.5],
        "rates": rates,
    }


def predict_poisson(features: Dict, league_avg: Optional[Dict] = None) -> Dict:
    """Full Poisson prediction for a match."""
    if not features.get("sufficient_data", False):
        return {"status": "PAS", "reason": "insufficient_data"}
    rates = expected_rates(features, league_avg)
    markets = compute_all_markets(rates)
    markets["model"] = "poisson"
    markets["status"] = "OK"
    return markets
