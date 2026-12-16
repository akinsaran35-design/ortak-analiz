"""Same-league historical score fallback for research only."""
from datetime import date
from league_config import ODDS_CODES
from nine_league_results_pilot import SOURCES, result_key
from results_source_pilot import csv_results, read


def history_fallback(league, code, cutoff, reader=read):
    sport = ODDS_CODES[league]
    year = cutoff.year - (cutoff.month < 7)
    csv_code, _ = SOURCES[code]

    def identity(d, h, a):
        return d, result_key(h, code, sport), result_key(a, code, sport)

    history = []
    urls = []

    for season in (year - 1, year):
        url = (
            "https://football-data.co.uk/mmz4281/"
            f"{season % 100:02d}{(season + 1) % 100:02d}/"
            f"{csv_code}.csv"
        )

        rows = csv_results(reader(url), identity)
        start = date(season, 7, 1)
        end = min(date(season + 1, 7, 1), cutoff)

        for (day, home, away), (hg, ag) in rows.items():
            d = date.fromisoformat(day)

            if start <= d < end and home and away and home != away:
                history.append((d, home, away, hg, ag))

        urls.append(url)

    history.sort(key=lambda row: row[0])
    return history, " | ".join(urls)


def fixture_keys(home, away, league, code):
    sport = ODDS_CODES[league]
    return result_key(home, code, sport), result_key(away, code, sport)
