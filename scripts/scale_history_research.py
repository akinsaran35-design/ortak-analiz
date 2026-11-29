"""Scale historical data research without touching daily forecasts or approval."""
import csv,io,json,re
from concurrent.futures import ThreadPoolExecutor
from datetime import date,datetime,timezone
from pathlib import Path
from urllib.request import Request,urlopen
from expanded_history_research import LEAGUES,collect
from ml_historical_research import compare

EXTRA=("ARG","AUT","BRA","CHN","DNK","FIN","IRL","JPN","MEX","NOR","POL","ROU","RUS","SWE","SWZ","USA")
def read_extra(url):
    with urlopen(Request(url,headers={"User-Agent":"OrtakAnaliz historical research"}),timeout=30) as response:
        raw=response.read(12_000_001)
        if len(raw)>12_000_000:raise ValueError("source too large")
        return raw
def extra_parse(raw,start,end):
    try: decoded=raw.decode("utf-8-sig")
    except UnicodeDecodeError:decoded=raw.decode("cp1252")
    reader=csv.DictReader(io.StringIO(decoded))
    if not {"Date","Home","Away","HG","AG","League"}.issubset(reader.fieldnames or []):raise ValueError("unknown extra schema")
    rows={};blocked=set();invalid=0
    for row in reader:
        try:
            d=None
            for fmt in ("%d/%m/%Y","%d/%m/%y","%Y-%m-%d"):
                try:d=datetime.strptime(row["Date"],fmt).date();break
                except (ValueError,TypeError):pass
            if not d:raise ValueError()
            if not start<=d<end:continue
            h,a,league=(row[k].strip().casefold() for k in ("Home","Away","League"))
            if not h or not a or h==a or not league or not all(re.fullmatch(r"[0-9]+",row.get(k) or "") for k in ("HG","AG")):raise ValueError()
            key=(league,d,h,a);score=(int(row["HG"]),int(row["AG"]))
            if key in rows and rows[key]!=score:blocked.add(key)
            rows[key]=score
        except (ValueError,TypeError,AttributeError,KeyError):invalid+=1
    return {k:v for k,v in rows.items() if k not in blocked},invalid,len(blocked)
def extra_source(code,start,end,reader=read_extra):
    url=f"https://football-data.co.uk/new/{code}.csv"
    try:
        rows,invalid,conflicts=extra_parse(reader(url),start,end)
        return dict(code=code,url=url,status="loaded" if rows else "empty",matches=len(rows),leagueLabels=sorted({k[0] for k in rows}),invalid=invalid,conflicts=conflicts,firstDate=min((k[1] for k in rows),default=start).isoformat() if rows else None,lastDate=max((k[1] for k in rows),default=start).isoformat() if rows else None)
    except (OSError,ValueError,TypeError) as exc:return dict(code=code,url=url,status="unavailable",matches=0,error=type(exc).__name__)
def training_windows(rows,current):
    # The same replay features and selection/test rows are used in both experiments.
    selection=date(current-2,7,1);test=date(current-1,7,1)
    long=[r for r in rows if date(current-10,7,1)<=r[0]<date(current,7,1)]
    short=[r for r in long if r[0]>=date(current-5,7,1)]
    return dict(tenSeason=compare(long,selection,test),fiveSeason=compare(short,selection,test))

def main():
    now=datetime.now(timezone.utc);current=now.year-(now.month<7)
    years=list(range(current-11,current))
    with ThreadPoolExecutor(max_workers=6) as pool:
        loaded=list(pool.map(lambda c:collect(c,years,include_strength=True),LEAGUES))
        extras=list(pool.map(lambda c:extra_source(c,date(current-10,7,1),date(current,7,1)),EXTRA))
    pooled=[r for _,_,t in loaded for r in t]
    if not pooled:raise SystemExit("No historical predictions")
    windows=training_windows(pooled,current)
    coverage=[dict(code=c,forecasts=len(t),sources=s) for c,(_,s,t) in zip(LEAGUES,loaded)]
    report=dict(version="1.0",mode="historical_research_only",updatedAt=now.isoformat(),modelCalibrated=False,liveEnabled=False,sourceVerification="single_source_historical",evaluationSeasons=years[1:],warmupSeason=years[0],configuredCoreLeagues=len(LEAGUES),respondingCoreLeagues=sum(bool(t) for _,_,t in loaded),historicalForecasts=len(pooled),extraSourceInventory=extras,extraMatchesNotYetModeled=sum(x["matches"] for x in extras),coverage=coverage,trainingWindowComparison=windows,targetMatches=150000,targetLeagues=50,limitation="Extra feeds are inventory only and are not counted as tested predictions. Same familiar historical final season; not prospective validation.")
    Path("scale_history_research.json").write_text(json.dumps(report,indent=2)+"\n")
    concise={k:report[k] for k in ("historicalForecasts","respondingCoreLeagues","evaluationSeasons","extraMatchesNotYetModeled","extraSourceInventory")}
    concise["trainingWindowComparison"]={k:dict(counts=v.get("counts"),markets={m:dict(selected=x.get("selected"),final=x.get("final")) for m,x in v.get("markets",{}).items()},exactScore={f:v.get("exactScore",{}).get(f) for f in ("selected","final")}) for k,v in windows.items()}
    print(json.dumps(concise,indent=2))
if __name__=="__main__":main()
