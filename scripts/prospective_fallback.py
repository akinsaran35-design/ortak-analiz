"""New prospective forecasts may use an independently fetched same-league history.
Never alter archived predictions or use the target date's results.
"""
from backtest import predict,weighted_predict
from forecast_history_fallback import history_fallback,fixture_keys
from league_config import LEAGUES
from historical_source_quality import compare_history
LABELS={code:label for label,code,_ in LEAGUES}

def recover(league,home,away,today,cache,loader=history_fallback,primary_history=None):
    if league not in LABELS:return None
    if league not in cache:
        try:cache[league]=loader(LABELS[league],league,today)
        except (OSError,ValueError,TypeError,KeyError):cache[league]=None
    if cache[league] is None:return None
    rows,url=cache[league]
    h,a=fixture_keys(home,away,LABELS[league],league)
    # Defensive cutoff even if a custom loader supplies later observations.
    rows=sorted(r for r in rows if r[0]<today)
    if not rows or not h or not a or h==a:return None
    if primary_history is not None and not compare_history(primary_history,rows,today)["eligible"]:return None
    old,new=predict(rows,h,a),weighted_predict(rows,h,a)
    if old is None or new is None:return None
    return rows,old,new,url
