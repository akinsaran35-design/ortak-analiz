"""Expanded league forecasts - research only."""

from datetime import date
from expanded_competition_history import deduplicate, probabilities


def forecast(history, home_id, away_id, cutoff):
    home_id = str(home_id)
    away_id = str(away_id)

    if home_id == away_id:
        return None

    rows, conflicts = deduplicate(history)

    if conflicts:
        return None

    rows = [
        r for r in rows
        if date.fromisoformat(r[1]) < cutoff
    ]

    home = [r for r in rows if r[2] == home_id]
    away = [r for r in rows if r[3] == away_id]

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

    p15, p25, btts = probabilities(h, a)

    return {
        "expectedGoals": {
            "home": round(h, 2),
            "away": round(a, 2)
        },
        "markets": {
            "1.5 Üst": round(p15 * 100, 1),
            "2.5 Üst": round(p25 * 100, 1),
            "2.5 Alt": round((1-p25) * 100, 1),
            "KG Var": round(btts * 100, 1),
            "KG Yok": round((1-btts) * 100, 1)
        },
        "sample": {
            "home": len(home),
            "away": len(away)
        },
        "modelCalibrated": False,
        "productionEnabled": False,
        "bettingRecommendation": False
    }
