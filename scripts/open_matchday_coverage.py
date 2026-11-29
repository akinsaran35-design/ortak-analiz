"""Read-only Open-Matchday result coverage diagnostics; never settle forecasts."""
import csv
import io
from datetime import date

FOLDERS = {
    "en.1": "ENG_1_premier-league",
    "en.2": "ENG_2_championship",
    "de.1": "GER_1_bundesliga",
    "es.1": "ESP_1_la-liga",
    "it.1": "ITA_1_serie-a",
    "fr.1": "FRA_1_ligue-1",
    "nl.1": "NED_1_eredivisie",
    "pt.1": "POR_1_primeira-liga",
    "tr.1": "TUR_1_super-lig",
}

def url(code, day):
    d = date.fromisoformat(day)
    season = d.year if d.month >= 7 else d.year - 1
    return ("https://raw.githubusercontent.com/oladeeayo/open-matchday/master/data/"
            f"{FOLDERS[code]}/results_{season%100:02d}{(season+1)%100:02d}.csv")

def parse(payload, day, identify):
    """Preserve upstream provider identity; never count ESPN twice."""
    rows = {}
    duplicates = set()
    for r in csv.DictReader(io.StringIO(payload.decode("utf-8-sig"))):
        if r.get("date") != day:
            continue
        key = identify(day, r.get("home", ""), r.get("away", ""))
        if not key[1] or not key[2] or key[1] == key[2]:
            continue
        try:
            score = [int(r["ft_home"]), int(r["ft_away"])]
            if min(score) < 0:
                continue
        except (KeyError, TypeError, ValueError):
            continue
        if key in rows:
            duplicates.add(key)
        else:
            provider = (r.get("source") or "").strip().lower()
            rows[key] = {"score": score, "provider": provider,
                         "independentOfEspn": provider in ("openligadb", "fixturedl", "soccerway")}
    for key in duplicates:
        rows[key] = None
    return rows
