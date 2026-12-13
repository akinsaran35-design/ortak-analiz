"""
Simple Bayesian / empirical frequency model.
Uses historical frequencies of markets with Dirichlet-style smoothing
and team-specific rate adjustments from features.
"""
import numpy as np
from typing import Dict, Optional
from collections import Counter


def bayesian_rate_estimate(observed_mean: float, n: int, prior_mean: float = 0.5, prior_strength: float = 5.0) -> float:
    """Posterior mean for a rate (conjugate normal/gamma approximation or simple shrinkage)."""
    if n <= 0:
        return prior_mean
    weight = n / (n + prior_strength)
    return weight * observed_mean + (1 - weight) * prior_mean


def predict_bayes(features: Dict, history_stats: Optional[Dict] = None) -> Dict:
    """
    Bayesian-style prediction.
    Shrinks team form toward league average, then uses Poisson-like enumeration
    or direct market frequencies if available.
    For simplicity and robustness, we re-use Poisson machinery with shrunk rates.
    """
    if not features.get("sufficient_data", False):
        return {"status": "PAS", "reason": "insufficient_data"}

    # Shrink form toward league defaults
    hf = features.get("home_form7", {})
    af = features.get("away_form7", {})
    reference = history_stats if history_stats is not None else features.get("league_avg", {})
    def prior(key, default):
        value = reference.get(key, default)
        return float(value) if np.isfinite(value) and value > 0 else default
    prior_ht_h, prior_ht_a = prior("ht_hg", 0.55), prior("ht_ag", 0.40)
    prior_sh_h, prior_sh_a = prior("sh_hg", 0.75), prior("sh_ag", 0.55)

    n_h = hf.get("matches", 0)
    n_a = af.get("matches", 0)

    ht_home = bayesian_rate_estimate(hf.get("ht_goals_scored", prior_ht_h), n_h, prior_ht_h, 8.0)
    ht_away = bayesian_rate_estimate(af.get("ht_goals_scored", prior_ht_a), n_a, prior_ht_a, 8.0)
    sh_home = bayesian_rate_estimate(hf.get("sh_goals_scored", prior_sh_h), n_h, prior_sh_h, 8.0)
    sh_away = bayesian_rate_estimate(af.get("sh_goals_scored", prior_sh_a), n_a, prior_sh_a, 8.0)

    # Further adjust with coefficients if available
    hc = features.get("home_coeff", {})
    ac = features.get("away_coeff", {})
    if hc and ac:
        ht_home *= (hc.get("home_att_ht", 1.0) ** 0.5) * (ac.get("away_def_ht", 1.0) ** 0.5)
        ht_away *= (ac.get("away_att_ht", 1.0) ** 0.5) * (hc.get("home_def_ht", 1.0) ** 0.5)
        sh_home *= (hc.get("home_att_sh", 1.0) ** 0.5) * (ac.get("away_def_sh", 1.0) ** 0.5)
        sh_away *= (ac.get("away_att_sh", 1.0) ** 0.5) * (hc.get("home_def_sh", 1.0) ** 0.5)

    rates = {
        "ht_home": np.clip(ht_home, 0.15, 2.5),
        "ht_away": np.clip(ht_away, 0.10, 2.2),
        "sh_home": np.clip(sh_home, 0.20, 3.0),
        "sh_away": np.clip(sh_away, 0.15, 2.8),
    }

    # Reuse Poisson enumeration for market probabilities (Bayesian rates)
    from .poisson_model import compute_all_markets
    markets = compute_all_markets(rates)
    markets["model"] = "bayes"
    markets["status"] = "OK"
    markets["rates"] = rates
    return markets
