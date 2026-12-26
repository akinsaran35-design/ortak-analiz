"""Exact-identity Poisson/Dixon-Coles forecasts for expanded leagues; research only."""

from datetime import date
from expanded_competition_history import deduplicate, probabilities
from extra_league_score_audit import MIN_TRAIN_MATCHES, dc_probabilities, fit_dc_rho

def forecast(history, home_id, away_id, cutoff):
    home_id = str(home_id)
    away_id = str(away_id)

    if (not home_id.isascii() or not home_id.isdigit()
            or not away_id.isascii() or not away_id.isdigit()
            or home_id == away_id):
        return None

    rows, conflicts = deduplicate(history)

    if conflicts:
        return None

    league_rows = [
        r for r in rows
        if date.fromisoformat(r[1]) < cutoff
    ]
    home = [r for r in league_rows if r[2] == home_id]
    away = [r for r in league_rows if r[3] == away_id]

    # When venue-only samples are sparse, use actual recent matches at
    # either venue, retaining the same minimum sample and recency gates.
    venue_fallback = len(home) < 5 or len(away) < 5
    if venue_fallback:
        home = [r if r[2] == home_id else (r[0], r[1], r[3], r[2], r[5], r[4])
                for r in league_rows if home_id in r[2:4]]
        away = [r if r[3] == away_id else (r[0], r[1], r[3], r[2], r[5], r[4])
                for r in league_rows if away_id in r[2:4]]
    if len(home) < 5 or len(away) < 5:
        return None

    for team in (home, away):
        latest = date.fromisoformat(team[-1][1])
        if (cutoff - latest).days > 21:
            return None

    home = home[-10:]
    away = away[-10:]

    h = (
        sum(r[4] for r in home) / len(home)
        + sum(r[4] for r in away) / len(away)
    ) / 2

    a = (
        sum(r[5] for r in away) / len(away)
        + sum(r[5] for r in home) / len(home)
    ) / 2

    h = max(0.15, min(4.0, h))
    a = max(0.15, min(4.0, a))

    poisson = probabilities(h, a)
    rho_fitted = len(league_rows) >= MIN_TRAIN_MATCHES
    past_scores = [(r[4], r[5]) for r in league_rows]
    league_h = sum(score[0] for score in past_scores) / len(past_scores)
    league_a = sum(score[1] for score in past_scores) / len(past_scores)
    rho = fit_dc_rho(past_scores, league_h, league_a) if rho_fitted else 0
    dixon_coles = dc_probabilities(h, a, rho)

    def markets(values):
        p15, p25, btts = values
        return {
            "1.5 Üst": round(p15 * 100, 1),
            "2.5 Üst": round(p25 * 100, 1),
            "2.5 Alt": round((1-p25) * 100, 1),
            "KG Var": round(btts * 100, 1),
            "KG Yok": round((1-btts) * 100, 1)
        }

    return {
        "expectedGoals": {
            "home": round(h, 2),
            "away": round(a, 2)
        },
        "markets": markets(poisson),
        "poisson": markets(poisson),
        "dixonColes": markets(dixon_coles),
        "dixonColesRho": rho,
        "dixonColesRhoFitted": rho_fitted,
        "sample": {
            "home": len(home),
            "away": len(away)
        },
        "sampleMode": "all_venues_fallback" if venue_fallback else "venue_specific",
        "trainingMatches": len(league_rows),
        "trainingThrough": max(r[1] for r in league_rows),
        "identitySource": "ESPN numeric team IDs",
        "historySource": "ESPN",
        "scoresIndependentlyCorroborated": False,
        "modelCalibrated": False,
        "productionEnabled": False,
        "bettingRecommendation": False
    }
