"""Same-league historical score fallback for research only, never live settlement."""
from datetime import date
from league_config import ODDS_CODES
from nine_league_results_pilot import SOURCES, result_key
from results_source_pilot import csv_results, read

def history_fallback(league, code, cutoff, reader=read):
    """Use only completed, pre-cutoff current-season score rows."""
    sport=ODDS_CODES[league]
    year=cutoff.year-(cutoff.month<7)
    csv_code,_=SOURCES[code]
    url=f"https://football-data.co.uk/mmz4281/{year%100:02d}{(year+1)%100:02d}/{csv_code}.csv"
    def identity(d,h,a):
        return d,result_key(h,code,sport),result_key(a,code,sport)
    rows=csv_results(reader(url),identity)
    start=date(year,7,1)
    history=[]
    for (day,home,away), (hg,ag) in rows.items():
        d=date.fromisoformat(day)
        if start<=d<cutoff and home and away and home!=away:
            history.append((d,home,away,hg,ag))
    return history,url

def fixture_keys(home,away,league,code):
    sport=ODDS_CODES[league]
    return result_key(home,code,sport),result_key(away,code,sport)
