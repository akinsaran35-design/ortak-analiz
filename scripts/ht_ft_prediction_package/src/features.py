"""
Feature engineering for half-time / full-time models.
- Last N matches form (goals scored/conceded, home/away)
- Home/away attack and defense coefficients
- Empirical effect of HT score on second half
All computed strictly from past matches only (no leakage).
"""
import pandas as pd
import numpy as np
from typing import Dict, Tuple, Optional
from collections import defaultdict


def compute_team_stats(history: pd.DataFrame, team: str, n: int = 10, home_only: Optional[bool] = None) -> Dict:
    """Compute recent form stats for a team from history DataFrame (past matches only)."""
    if home_only is True:
        mask = history["home"] == team
    elif home_only is False:
        mask = history["away"] == team
    else:
        mask = (history["home"] == team) | (history["away"] == team)

    recent = history[mask].sort_values("date", kind="mergesort").tail(n) if "date" in history.columns else history[mask].tail(n)
    if len(recent) == 0:
        return {"matches": 0, "goals_scored": 0.0, "goals_conceded": 0.0,
                "ht_goals_scored": 0.0, "ht_goals_conceded": 0.0,
                "sh_goals_scored": 0.0, "sh_goals_conceded": 0.0}

    scored, conceded = [], []
    ht_s, ht_c, sh_s, sh_c = [], [], [], []
    for _, row in recent.iterrows():
        if row["home"] == team:
            scored.append(row["ft_hg"])
            conceded.append(row["ft_ag"])
            ht_s.append(row["ht_hg"])
            ht_c.append(row["ht_ag"])
            sh_s.append(row["sh_hg"])
            sh_c.append(row["sh_ag"])
        else:
            scored.append(row["ft_ag"])
            conceded.append(row["ft_hg"])
            ht_s.append(row["ht_ag"])
            ht_c.append(row["ht_hg"])
            sh_s.append(row["sh_ag"])
            sh_c.append(row["sh_hg"])

    return {
        "matches": len(recent),
        "goals_scored": np.mean(scored),
        "goals_conceded": np.mean(conceded),
        "ht_goals_scored": np.mean(ht_s),
        "ht_goals_conceded": np.mean(ht_c),
        "sh_goals_scored": np.mean(sh_s),
        "sh_goals_conceded": np.mean(sh_c),
    }


def attack_defense_coefficients(history: pd.DataFrame, league_avg: Optional[Dict] = None) -> Dict[str, Dict]:
    """
    Compute relative attack/defense strengths for all teams in history.
    Returns dict[team] = {home_att, home_def, away_att, away_def, ...}
    """
    if history.empty:
        return {}

    # League averages (per match)
    if league_avg is None:
        league_avg = {
            "ht_hg": history["ht_hg"].mean(),
            "ht_ag": history["ht_ag"].mean(),
            "sh_hg": history["sh_hg"].mean(),
            "sh_ag": history["sh_ag"].mean(),
            "ft_hg": history["ft_hg"].mean(),
            "ft_ag": history["ft_ag"].mean(),
        }

    teams = set(history["home"].unique()) | set(history["away"].unique())
    coeffs = {}
    for team in teams:
        home_matches = history[history["home"] == team]
        away_matches = history[history["away"] == team]
        n_h, n_a = len(home_matches), len(away_matches)

        def safe_mean(series, default=1.0):
            return series.mean() if len(series) > 0 else default

        home_att_ht = safe_mean(home_matches["ht_hg"]) / max(league_avg["ht_hg"], 0.1)
        home_def_ht = safe_mean(home_matches["ht_ag"]) / max(league_avg["ht_ag"], 0.1)
        away_att_ht = safe_mean(away_matches["ht_ag"]) / max(league_avg["ht_ag"], 0.1)
        away_def_ht = safe_mean(away_matches["ht_hg"]) / max(league_avg["ht_hg"], 0.1)

        home_att_sh = safe_mean(home_matches["sh_hg"]) / max(league_avg["sh_hg"], 0.1)
        home_def_sh = safe_mean(home_matches["sh_ag"]) / max(league_avg["sh_ag"], 0.1)
        away_att_sh = safe_mean(away_matches["sh_ag"]) / max(league_avg["sh_ag"], 0.1)
        away_def_sh = safe_mean(away_matches["sh_hg"]) / max(league_avg["sh_hg"], 0.1)

        coeffs[team] = {
            "matches_home": n_h,
            "matches_away": n_a,
            "home_att_ht": home_att_ht,
            "home_def_ht": home_def_ht,
            "away_att_ht": away_att_ht,
            "away_def_ht": away_def_ht,
            "home_att_sh": home_att_sh,
            "home_def_sh": home_def_sh,
            "away_att_sh": away_att_sh,
            "away_def_sh": away_def_sh,
        }
    return coeffs


def ht_score_effect_table(history: pd.DataFrame) -> Dict[Tuple[int, int], Dict]:
    """
    Empirical conditional distribution of second half goals given HT score.
    Returns dict[(ht_hg, ht_ag)] -> {"sh_hg_mean", "sh_ag_mean", "count", "btts_rate", ...}
    """
    if history.empty:
        return {}
    grouped = history.groupby(["ht_hg", "ht_ag"])
    effect = {}
    for (hth, hta), group in grouped:
        if len(group) < 5:  # too sparse
            continue
        effect[(int(hth), int(hta))] = {
            "count": len(group),
            "sh_hg_mean": group["sh_hg"].mean(),
            "sh_ag_mean": group["sh_ag"].mean(),
            "sh_btts_rate": ((group["sh_hg"] > 0) & (group["sh_ag"] > 0)).mean(),
            "ft_hg_mean": group["ft_hg"].mean(),
            "ft_ag_mean": group["ft_ag"].mean(),
        }
    return effect


def get_features_for_match(history: pd.DataFrame, home: str, away: str, n_form: int = 7) -> Dict:
    """
    Build feature dict for a single upcoming match using only prior history.
    Includes form for last 5/7/10, coefficients, and HT effect lookup key.
    """
    home_form5 = compute_team_stats(history, home, n=5)
    home_form7 = compute_team_stats(history, home, n=7)
    home_form10 = compute_team_stats(history, home, n=10)
    away_form5 = compute_team_stats(history, away, n=5)
    away_form7 = compute_team_stats(history, away, n=7)
    away_form10 = compute_team_stats(history, away, n=10)

    # Use the same historical league reference for coefficients and rate models.
    # The caller supplies strictly pre-match, same-league history.
    league_avg = {k: float(history[k].mean()) for k in ("ht_hg","ht_ag","sh_hg","sh_ag","ft_hg","ft_ag")} if not history.empty else {}
    # Home/away specific
    home_home_form = compute_team_stats(history, home, n=7, home_only=True)
    away_away_form = compute_team_stats(history, away, n=7, home_only=False)

    coeffs = attack_defense_coefficients(history, league_avg)
    home_coeff = coeffs.get(home, {})
    away_coeff = coeffs.get(away, {})

    # Data sufficiency
    sufficient = (
        home_form7["matches"] >= 5 and
        away_form7["matches"] >= 5 and
        home_coeff.get("matches_home", 0) >= 3 and
        away_coeff.get("matches_away", 0) >= 3
    )

    return {
        "league_avg": league_avg,
        "home_form5": home_form5,
        "home_form7": home_form7,
        "home_form10": home_form10,
        "away_form5": away_form5,
        "away_form7": away_form7,
        "away_form10": away_form10,
        "home_home_form": home_home_form,
        "away_away_form": away_away_form,
        "home_coeff": home_coeff,
        "away_coeff": away_coeff,
        "sufficient_data": sufficient,
        "ht_effect_available": True,  # table computed separately
    }
