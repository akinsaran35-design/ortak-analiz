"""Research-only current-season bridge; no publication or archive writes."""
from datetime import datetime, timedelta
from expanded_competition_history import load_season, deduplicate
from expanded_forecasts import forecast
from independent_fixtures import EXTRA_COMPETITIONS
from results_source_pilot import TR, read

def preview(report, now, loader=load_season):
    stamp = datetime.fromisoformat(report["updatedAt"])
    if stamp.tzinfo is None or not timedelta(0) <= now-stamp <= timedelta(hours=2):
        raise ValueError("stale fixture report")
    if report.get("source") != "ESPN":
        raise ValueError("unexpected source")
    today = now.astimezone(TR).date()
    year = today.year - (today.month < 7)
    cache = {}
    output = []
    for row in report["rows"]:
        code = row.get("code")
        if code not in EXTRA_COMPETITIONS or not row.get("homeId") or not row.get("awayId"):
            continue
        kickoff = datetime.fromisoformat(row["kickoff"])
        if kickoff.tzinfo is None or kickoff <= now or row.get("state") != "pre" or row.get("status") != "STATUS_SCHEDULED":
            continue
        if code not in cache:
            history, audit = loader(code, year, now)
            history, conflicts = deduplicate(history)
            cache[code] = None if conflicts or audit["errors"] or audit["identityConflicts"] or audit["excluded"].get("invalid", 0) else history
        history = cache[code]
        result = forecast(history, row["homeId"], row["awayId"], today) if history else None
        output.append(dict(eventId=row["eventId"], code=code, forecast=result))
    return dict(mode="isolated_research", productionEnabled=False, upstreamRightsVerified=False, rows=output)
