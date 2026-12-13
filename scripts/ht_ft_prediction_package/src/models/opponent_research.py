"""Research-only opponent strengths with time decay."""
import numpy as np
from .conditional_research import conditional_markets


def opponent_features(features, history, home, away,
                      prior=8., iterations=8, half_life=90):
    teams = sorted(set(history.home) | set(history.away))
    ids = {t: i for i, t in enumerate(teams)}

    if home not in ids or away not in ids:
        return None

    h = history.home.map(ids).to_numpy(dtype=int)
    a = history.away.map(ids).to_numpy(dtype=int)
    n = len(teams)

    age = (history.date.max() - history.date).dt.days
    weights = np.exp(-np.log(2) * age.to_numpy() / half_life)

    hc = dict(features["home_coeff"])
    ac = dict(features["away_coeff"])

    for half in ("ht", "sh"):
        for venue, col, attack_idx, defense_idx in (
            ("home", half+"_hg", h, a),
            ("away", half+"_ag", a, h)
        ):
            goals = history[col].to_numpy(dtype=float)

            if not np.isfinite(goals).all() or (goals < 0).any():
                return None

            mu = np.average(goals, weights=weights)

            if mu <= 0:
                return None

            att = np.ones(n)
            defense = np.ones(n)

            ga = np.bincount(
                attack_idx, weights=goals*weights,
                minlength=n
            )
            gd = np.bincount(
                defense_idx, weights=goals*weights,
                minlength=n
            )

            for _ in range(iterations):
                att = (ga+prior*mu)/(mu*(
                    np.bincount(
                        attack_idx,
                        weights=defense[defense_idx]*weights,
                        minlength=n
                    )+prior
                ))

                defense = (gd+prior*mu)/(mu*(
                    np.bincount(
                        defense_idx,
                        weights=att[attack_idx]*weights,
                        minlength=n
                    )+prior
                ))

            if venue == "home":
                hc["home_att_"+half] = float(att[ids[home]])
                ac["away_def_"+half] = float(defense[ids[away]])
            else:
                ac["away_att_"+half] = float(att[ids[away]])
                hc["home_def_"+half] = float(defense[ids[home]])

    return {
        **features,
        "home_coeff": hc,
        "away_coeff": ac
    }


def opponent_markets(features, history, home, away):
    adjusted = opponent_features(
        features, history, home, away
    )
    return conditional_markets(
        adjusted, history
    ) if adjusted is not None else None
