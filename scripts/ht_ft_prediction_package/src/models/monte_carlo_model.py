"""
Monte Carlo simulation model.
Simulates many matches using Poisson rates (or more complex processes)
and estimates market probabilities from the empirical distribution of simulations.
Useful for joint events like both-halves BTTS.
"""
import numpy as np
from typing import Dict, Optional
from .poisson_model import expected_rates


def simulate_match(rates: Dict, n_sims: int = 20000, seed: Optional[int] = None) -> Dict:
    """Run Monte Carlo simulations and compute market frequencies."""
    rng = np.random.default_rng(seed)
    ht_h = rng.poisson(rates["ht_home"], n_sims)
    ht_a = rng.poisson(rates["ht_away"], n_sims)
    sh_h = rng.poisson(rates["sh_home"], n_sims)
    sh_a = rng.poisson(rates["sh_away"], n_sims)

    ft_h = ht_h + sh_h
    ft_a = ht_a + sh_a

    # HT result
    ht_res = np.where(ht_h > ht_a, "H", np.where(ht_h == ht_a, "D", "A"))
    # FT result
    ft_res = np.where(ft_h > ft_a, "H", np.where(ft_h == ft_a, "D", "A"))
    combos = np.char.add(ht_res.astype(str), ft_res.astype(str))

    ht_ft_counts = {c: 0 for c in ["HH", "HD", "HA", "DH", "DD", "DA", "AH", "AD", "AA"]}
    for c in combos:
        if c in ht_ft_counts:
            ht_ft_counts[c] += 1

    ht_ft_probs = {k: v / n_sims for k, v in ht_ft_counts.items()}

    ht_btts = (ht_h > 0) & (ht_a > 0)
    sh_btts = (sh_h > 0) & (sh_a > 0)
    both_btts = ht_btts & sh_btts
    neither_btts = ~ht_btts & ~sh_btts

    ht_total = ht_h + ht_a
    sh_total = sh_h + sh_a

    return {
        "ht_ft": ht_ft_probs,
        "ht_btts_yes": float(ht_btts.mean()),
        "ht_btts_no": float(1.0 - ht_btts.mean()),
        "sh_btts_yes": float(sh_btts.mean()),
        "sh_btts_no": float(1.0 - sh_btts.mean()),
        "both_halves_btts_yes": float(both_btts.mean()),
        "both_halves_btts_no": float(neither_btts.mean()),
        "ht_over_05": float((ht_total > 0.5).mean()),
        "ht_over_15": float((ht_total > 1.5).mean()),
        "ht_over_25": float((ht_total > 2.5).mean()),
        "sh_over_05": float((sh_total > 0.5).mean()),
        "sh_over_15": float((sh_total > 1.5).mean()),
        "sh_over_25": float((sh_total > 2.5).mean()),
        "n_sims": n_sims,
        "rates": rates,
    }


def predict_monte_carlo(features: Dict, n_sims: int = 15000, seed: int = 42) -> Dict:
    if not features.get("sufficient_data", False):
        return {"status": "PAS", "reason": "insufficient_data"}
    rates = expected_rates(features)
    markets = simulate_match(rates, n_sims=n_sims, seed=seed)
    markets["model"] = "monte_carlo"
    markets["status"] = "OK"
    return markets
