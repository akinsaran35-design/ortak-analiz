"""Research-only replay of additional country CSV feeds, grouped by country and competition."""
import json
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date,datetime,timezone
from pathlib import Path
from scale_history_research import EXTRA,extra_parse,read_extra
from team_strength_research import replay
from ml_historical_research import compare

def collect_extra(code,start,end,first_evaluation,reader=read_extra):
    url=f"https://football-data.co.uk/new/{code}.csv"
    try:
        raw,invalid,conflicts=extra_parse(reader(url),start,end)
    except (OSError,ValueError,TypeError) as exc:
        return {},dict(code=code,url=url,status="unavailable",matches=0,error=type(exc).__name__)
    grouped=defaultdict(dict)
    for (league,d,h,a),score in raw.items():
        grouped[league][(d,h,a)]=score
    result={f"{code}:{league}":replay(rows,first_evaluation) for league,rows in grouped.items()}
    return result,dict(code=code,url=url,status="loaded" if raw else "empty",matches=len(raw),invalid=invalid,conflicts=conflicts,
        competitions=[dict(key=f"{code}:{league}",matches=len(rows),evaluationMatches=sum(k[0]>=first_evaluation for k in rows),forecastRows=len(result[f"{code}:{league}"])) for league,rows in sorted(grouped.items())])

def build(current,reader=read_extra):
    start=date(current-11,7,1);first=date(current-10,7,1);end=date(current,7,1)
    with ThreadPoolExecutor(max_workers=4) as pool:
        loaded=list(pool.map(lambda code:collect_extra(code,start,end,first,reader),EXTRA))
    groups={key:rows for data,_ in loaded for key,rows in data.items()}
    rows=[r for data in groups.values() for r in data]
    selection=date(current-2,7,1);test=date(current-1,7,1)
    comparison=compare(rows,selection,test)
    return dict(version="1.0",mode="historical_research_only",modelCalibrated=False,liveEnabled=False,
        sourceVerification="single_source_historical",firstEvaluationDate=first.isoformat(),endExclusive=end.isoformat(),
        selectionStart=selection.isoformat(),testStart=test.isoformat(),configuredCountries=len(EXTRA),
        respondingCountries=sum(x["status"]=="loaded" for _,x in loaded),competitionsWithForecasts=sum(bool(x) for x in groups.values()),
        historicalForecasts=len(rows),coverage=[x for _,x in loaded],comparison=comparison,
        limitation="Additional country cohort only; July-to-July date windows are not necessarily the local season. Previously available historical results, not prospective validation.")
def main():
    now=datetime.now(timezone.utc);current=now.year-(now.month<7)
    report=build(current)
    report["updatedAt"]=now.isoformat()
    Path("additional_country_research.json").write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps(report,indent=2))
    if not report["historicalForecasts"]:raise SystemExit("No usable additional country forecasts")
if __name__=="__main__":main()
