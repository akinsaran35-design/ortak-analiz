"""Combined prior-only historical cohort, plus source metric coverage inventory."""
import csv,io,json,re
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import date,datetime,timezone
from pathlib import Path
from expanded_history_research import LEAGUES,collect,parse,read
from scale_history_research import EXTRA
from additional_country_research import collect_extra
from ml_historical_research import compare

# Only additional divisions; do not overlap the existing 22 core competitions.
ADDITIONAL=("SC4","D3","F3","I3","SP3","N2","B2","P2","T2","G2","A1","A2")
METRIC_FIELDS={"shots":("HS","AS"),"shotsOnTarget":("HST","AST"),"corners":("HC","AC"),"yellowCards":("HY","AY"),"redCards":("HR","AR"),"halfTimeGoals":("HTHG","HTAG")}

def metric_coverage(raw,year):
    accepted,_,_=parse(raw,year)
    try: decoded=raw.decode("utf-8-sig")
    except UnicodeDecodeError:decoded=raw.decode("cp1252")
    seen={};blocked=set()
    for row in csv.DictReader(io.StringIO(decoded)):
        try:
            d=None
            for fmt in ("%d/%m/%Y","%d/%m/%y"):
                try:d=datetime.strptime(row["Date"],fmt).date();break
                except (ValueError,TypeError):pass
            h,a=(row[k].strip().casefold() for k in ("HomeTeam","AwayTeam"))
            key=(d,h,a)
            if key not in accepted:continue
            score=tuple(int(row[k]) for k in ("FTHG","FTAG"))
            if score!=accepted[key]:continue
            values={}
            for m,fields in METRIC_FIELDS.items():
                if all(re.fullmatch(r"[0-9]+",row.get(k) or "") for k in fields):
                    pair=tuple(int(row[k]) for k in fields)
                    if m=="halfTimeGoals" and any(x>y for x,y in zip(pair,score)):continue
                    values[m]=pair
            if key in seen and seen[key]!=values:blocked.add(key)
            seen[key]=values
        except (ValueError,TypeError,KeyError,AttributeError):continue
    counts=Counter(m for key,v in seen.items() if key not in blocked for m in v)
    return dict(matches=len(accepted),metricConflicts=len(blocked),metrics={m:counts[m] for m in METRIC_FIELDS})

def combine(core,extra):
    if set(core)&set(extra):raise ValueError("overlapping competition keys")
    groups={**core,**extra}
    return [r for rows in groups.values() for r in rows],sum(bool(rows) for rows in groups.values())

def build(current):
    years=list(range(current-11,current))
    start=date(years[0],7,1);first=date(years[1],7,1);end=date(current,7,1)
    codes=LEAGUES+ADDITIONAL
    def core_source(code):
        coverage=[]
        def reader(url):
            raw=read(url)
            # The season code is the parent URL segment, map it to configured years.
            token=url.rsplit("/",2)[-2]
            year=next(y for y in years if token==f"{y%100:02d}{(y+1)%100:02d}")
            if year>=years[1]:
                coverage.append(dict(season=year,**metric_coverage(raw,year)))
            return raw
        _,sources,rows=collect(code,years,reader=reader,include_strength=True)
        return code,rows,dict(code=code,forecasts=len(rows),sources=sources,metricCoverage=coverage)
    with ThreadPoolExecutor(max_workers=6) as pool:
        core_loaded=list(pool.map(core_source,codes))
        extra_loaded=list(pool.map(lambda code:collect_extra(code,start,end,first),EXTRA))
    core={code:rows for code,rows,_ in core_loaded}
    extra={key:rows for groups,_ in extra_loaded for key,rows in groups.items()}
    rows,competitions=combine(core,extra)
    if not rows:raise ValueError("no research forecasts")
    selection=date(current-2,7,1);test=date(current-1,7,1)
    comparison=compare(rows,selection,test)
    metric_rows=[s for _,_,meta in core_loaded for s in meta["metricCoverage"]]
    return dict(version="1.0",mode="historical_research_only",modelCalibrated=False,liveEnabled=False,
        historicalForecasts=len(rows),competitionsWithForecasts=competitions,
        coreForecasts=sum(len(v) for v in core.values()),extraForecasts=sum(len(v) for v in extra.values()),
        addedDivisionForecasts=sum(len(core[c]) for c in ADDITIONAL),
        evaluationStart=first.isoformat(),endExclusive=end.isoformat(),selectionStart=selection.isoformat(),testStart=test.isoformat(),
        metricCoverage=dict(matches=sum(s["matches"] for s in metric_rows),metrics={m:sum(s["metrics"][m] for s in metric_rows) for m in METRIC_FIELDS},usedInPrediction=False),
        coreCoverage=[m for _,_,m in core_loaded],extraCoverage=[m for _,m in extra_loaded],
        comparison=comparison,sourceVerification="single_source_historical",
        limitation="Distinct configured competition groups; extra division endpoints may be unavailable. Metric coverage is inventory only, not a predictive feature test. Familiar historical period, not prospective validation.")

def main():
    now=datetime.now(timezone.utc);current=now.year-(now.month<7)
    report=build(current);report["updatedAt"]=now.isoformat()
    Path("combined_history_research.json").write_text(json.dumps(report,indent=2)+"\n")
    summary={k:report[k] for k in ("historicalForecasts","competitionsWithForecasts","coreForecasts","extraForecasts","addedDivisionForecasts","metricCoverage")}
    summary["divisionCoverage"]=[dict(code=m["code"],forecasts=m["forecasts"],loaded=sum(s["status"]=="loaded" for s in m["sources"])) for m in report["coreCoverage"]]
    v=report["comparison"]
    summary["comparison"]=dict(counts=v.get("counts"),markets={m:dict(selected=x.get("selected"),final=x.get("final")) for m,x in v.get("markets",{}).items()},exactScore={k:v.get("exactScore",{}).get(k) for k in ("selected","final")})
    print(json.dumps(summary,indent=2))
if __name__=="__main__":main()
