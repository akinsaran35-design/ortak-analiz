"""Build an isolated current-season forecast preview for eight extra leagues."""
import argparse
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

from expanded_competition_history import deduplicate, load_season
from expanded_forecasts import forecast
from independent_fixtures import EXPANDED_FORECAST_LEAGUES
from results_source_pilot import TR

VERSION = "1"
FORECAST_LEAGUES = frozenset({
    "jpn.1", "ksa.1", "bel.1", "sco.1", "aus.1", "ger.2", "esp.2", "ita.2",
})


def build(schedule, now, loader=load_season):
    stamp = datetime.fromisoformat(schedule["updatedAt"])
    if stamp.tzinfo is None or not 0 <= (now - stamp).total_seconds() <= 7200:
        raise ValueError("stale fixture report")
    if (schedule.get("source") != "ESPN"
            or schedule.get("predictionsEnabled") is not False
            or schedule.get("usedForSettlement") is not False
            or not isinstance(schedule.get("rows"), list)):
        raise ValueError("invalid fixture report")

    today = now.astimezone(TR).date()
    year = today.year - (today.month < 7)
    fixtures = []
    for row in schedule["rows"]:
        if row.get("code") not in FORECAST_LEAGUES:
            continue
        kickoff = datetime.fromisoformat(row["kickoff"])
        if (kickoff.tzinfo is None or kickoff <= now
                or kickoff.astimezone(TR).date().isoformat() != row.get("date")
                or (kickoff - now).total_seconds() > 7 * 86400
                or row.get("state") != "pre"
                or row.get("status") != "STATUS_SCHEDULED"
                or not all(isinstance(row.get(key), str) and row[key].isascii() and row[key].isdigit()
                           for key in ("eventId", "homeId", "awayId"))
                or row["homeId"] == row["awayId"]):
            continue
        fixtures.append(row)

    codes = sorted(FORECAST_LEAGUES)
    histories = {}

    def load(code):
        rows, audit = loader(code, year, now)
        rows, conflicts = deduplicate(rows)
        if (conflicts or audit.get("errors") or audit.get("identityConflicts")
                or audit.get("excluded", {}).get("invalid", 0)):
            return code, None, audit
        # Supplement short current-season samples with verified-format prior-season rows.
        if any(r["code"] == code and (sum(x[2] == r["homeId"] for x in rows) < 5 or sum(x[3] == r["awayId"] for x in rows) < 5) for r in fixtures):
            prior, prior_audit = loader(code, year - 1, now)
            combined, cross_conflicts = deduplicate(prior + rows)
            if not (cross_conflicts or prior_audit.get("errors") or prior_audit.get("identityConflicts") or prior_audit.get("excluded", {}).get("invalid", 0)):
                rows = combined
                audit = dict(audit, accepted=len(rows), teams=len({t for x in rows for t in x[2:4]}), priorSeasonIncluded=True)
        return code, rows, audit

    with ThreadPoolExecutor(max_workers=4) as pool:
        for code, rows, audit in pool.map(load, codes):
            histories[code] = (rows, audit)

    output = []
    for row in sorted(fixtures, key=lambda x: (x["kickoff"], x["code"], x["eventId"])):
        history, audit = histories[row["code"]]
        result = forecast(history, row["homeId"], row["awayId"], today) if history else None
        if result:
            result["expectedGoals"] = [
                result["expectedGoals"]["home"],
                result["expectedGoals"]["away"],
            ]
        output.append({
            "code": row["code"],
            "league": EXPANDED_FORECAST_LEAGUES.get(row["code"], row["code"]),
            "eventId": row["eventId"],
            "homeId": row["homeId"],
            "awayId": row["awayId"],
            "home": row["home"],
            "away": row["away"],
            "date": row["date"],
            "kickoff": row["kickoff"],
            "status": "forecast" if result else "insufficient_or_unverified_history",
            "forecast": result,
            "historyCutoffExclusive": today.isoformat(),
            "historySeason": year,
            "priorSeasonIncluded": audit.get("priorSeasonIncluded", False),
            "historyAudit": {
                "accepted": audit["accepted"],
                "teams": audit["teams"],
                "coverageVerified": False,
                "scoreCorroborationVerified": False,
            },
        })

    failed = sorted(code for code, (rows, audit) in histories.items() if rows is None)
    return {
        "version": VERSION,
        "mode": "expanded_current_forecast_research",
        "source": "ESPN",
        "updatedAt": now.isoformat(),
        "fixturesUpdatedAt": schedule["updatedAt"],
        "historySource": "ESPN",
        "scoresIndependentlyCorroborated": False,
        "modelCalibrated": False,
        "productionEnabled": False,
        "bettingRecommendation": False,
        "allowedLeagues": sorted(FORECAST_LEAGUES),
        "sourceErrors": failed,
        "recorded": sum(row["forecast"] is not None for row in output),
        "insufficient": sum(row["forecast"] is None for row in output),
        "rows": output,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--schedule", type=Path, default=Path("independent_fixtures.json"))
    parser.add_argument("--output", type=Path, default=Path("expanded_current_preview.json"))
    parser.add_argument("--require-clean-sources", action="store_true")
    args = parser.parse_args()
    schedule = json.loads(args.schedule.read_text(encoding="utf-8"))
    report = build(schedule, datetime.now(TR))
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("EXPANDED_CURRENT_PREVIEW", json.dumps({
        key: report[key] for key in ("recorded", "insufficient", "sourceErrors", "allowedLeagues")
    }, ensure_ascii=False))
    if args.require_clean_sources and report["sourceErrors"]:
        raise SystemExit("One or more free historical league sources failed validation")


if __name__ == "__main__":
    main()
