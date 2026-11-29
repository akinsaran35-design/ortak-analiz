"""Expanded historical research, isolated from the published match forecast pipeline."""
import csv,io,json,math,re
from collections import defaultdict,Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import date,datetime,timezone
from pathlib import Path
from urllib.request import Request,urlopen
from score_backtest import build

LEAGUES=("E0","E1","E2","E3","EC","D1","D2","I1","I2","SP1","SP2","F1","F2","N1","B1","P1","T1","G1","SC0","SC1","SC2","SC3")
MARKETS=("over15","over25","btts")

def parse(raw,year):
    try: decoded=raw.decode("utf-8-sig")
    except UnicodeDecodeError: decoded=raw.decode("cp1252")
    reader=csv.DictReader(io.StringIO(decoded))
    if not {"Date","HomeTeam","AwayTeam","FTHG","FTAG"}.issubset(reader.fieldnames or []):raise ValueError("invalid schema")
    rows={};conflicts=set();invalid=0
    for row in reader:
        try:
            d=None
            for fmt in ("%d/%m/%Y","%d/%m/%y"):
                try:d=datetime.strptime(row["Date"],fmt).date();break
                except (ValueError,TypeError):pass
            h,a=(row[k].strip().casefold() for k in ("HomeTeam","AwayTeam"))
            if not d or not date(year,7,1)<=d<date(year+1,7,1) or not h or not a or h==a or not all(re.fullmatch(r"[0-9]+",row.get(k) or "") for k in ("FTHG","FTAG")):raise ValueError()
            key=(d,h,a);score=(int(row["FTHG"]),int(row["FTAG"]))
            if key in rows and rows[key]!=score:conflicts.add(key)
            rows[key]=score
        except (ValueError,TypeError,AttributeError,KeyError):invalid+=1
    return {k:v for k,v in rows.items() if k not in conflicts},invalid,len(conflicts)

def read(url):
    with urlopen(Request(url,headers={"User-Agent":"OrtakAnaliz historical research"}),timeout=25) as response:
        raw=response.read(3_000_001)
        if len(raw)>3_000_000:raise ValueError("response too large")
        return raw

def replay(rows,first_test_date):
    """Never consume scores from the target date when constructing a prediction."""
    all_history=defaultdict(list);venue_history=defaultdict(list);out=[]
    grouped=defaultdict(list)
    for (d,h,a),score in rows.items():grouped[d].append((h,a,*score))
    def rates(team,home):
        selected=venue_history[(team,home)]
        if len(selected)<5:selected=all_history[team]
        recent=selected[-10:]
        if len(recent)<5:return None
        return tuple(sum(r[i] for r in recent)/len(recent) for i in (0,1))
    for d in sorted(grouped):
        batch=sorted(grouped[d])
        for h,a,hg,ag in batch:
            hs,aws=rates(h,True),rates(a,False)
            if d>=first_test_date and hs and aws:
                x=max(.15,min(4,(hs[0]+aws[1])/2))
                y=max(.15,min(4,(aws[0]+hs[1])/2))
                out.append((d,x,y,hg,ag))
        for h,a,hg,ag in batch:
            all_history[h].append((hg,ag));all_history[a].append((ag,hg))
            venue_history[(h,True)].append((hg,ag));venue_history[(a,False)].append((ag,hg))
    return out

def market_report(rows,cutoff):
    train=[r for r in rows if r[0]<cutoff];test=[r for r in rows if r[0]>=cutoff]
    if not train or not test:return {}
    out={}
    for i,name in enumerate(MARKETS):
        def actual(r):
            h,a=r[3:];return int((h+a>=2,h+a>=3,h>0 and a>0)[i])
        def prob(r):
            x,y=r[1:3];z=x+y;e=math.exp(-z)
            return (1-e*(1+z),1-e*(1+z+z*z/2),(1-math.exp(-x))*(1-math.exp(-y)))[i]
        baseline=sum(map(actual,train))/len(train)
        pairs=[(prob(r),actual(r)) for r in test]
        out[name]={"tested":len(test),"accuracy":sum((p>=.5)==bool(y) for p,y in pairs)/len(test),"eventRate":sum(y for p,y in pairs)/len(test),"brier":sum((p-y)**2 for p,y in pairs)/len(test),"baselineBrier":sum((baseline-y)**2 for p,y in pairs)/len(test)}
    return out

def collect(code,years,reader=read,include_strength=False):
    rows={};sources=[]
    for year in years:
        url=f"https://football-data.co.uk/mmz4281/{year%100:02d}{(year+1)%100:02d}/{code}.csv"
        try:
            parsed,invalid,conflicts=parse(reader(url),year)
            if not parsed:raise ValueError("empty season")
            rows.update(parsed);sources.append(dict(season=year,url=url,rows=len(parsed),invalid=invalid,conflicts=conflicts,status="loaded"))
        except (OSError,ValueError,TypeError) as exc:sources.append(dict(season=year,url=url,status="unavailable",error=type(exc).__name__))
    start=date(years[1],7,1)
    if include_strength:
        from team_strength_research import replay as strength_replay
        return replay(rows,start),sources,strength_replay(rows,start)
    return replay(rows,start),sources

def main():
    now=datetime.now(timezone.utc)
    current=now.year-(now.month<7)
    # Five completed seasons plus a preceding warm-up season, not counted as tests.
    years=list(range(current-6,current))
    with ThreadPoolExecutor(max_workers=4) as pool:
        loaded=list(pool.map(lambda code:collect(code,years,include_strength=True),LEAGUES))
    by_league={code:r for code,(r,s,t) in zip(LEAGUES,loaded)}
    score=build(by_league);overall=score["overall"]
    pooled=[r for rows in by_league.values() for r in rows]
    markets=market_report(pooled,date.fromisoformat(overall["cutoff"])) if overall.get("status")=="research_only" else {}
    report=dict(version="1.0",updatedAt=now.isoformat(),mode="historical_research_only",modelCalibrated=False,liveEnabled=False,sourceVerification="single_source_historical",configuredLeagues=len(LEAGUES),respondingLeagues=sum(bool(r) for r in by_league.values()),evaluationSeasons=years[1:],warmupSeason=years[0],historicalForecasts=len(pooled),markets=markets,scoreComparison=score,coverage=[dict(league=code,forecasts=len(r),sources=s) for code,(r,s,t) in zip(LEAGUES,loaded)])
    from team_strength_research import build_report as strength_report
    strength=strength_report({code:t for code,(r,s,t) in zip(LEAGUES,loaded)},date(years[-2],7,1),date(years[-1],7,1))
    Path("team_strength_research.json").write_text(json.dumps(strength,indent=2)+"\n")
    print(json.dumps({"teamStrengthOverall":strength["overall"]},indent=2))
    from league_calibration_research import compare as league_compare
    local=league_compare({code:t for code,(r,s,t) in zip(LEAGUES,loaded)},date(years[-2],7,1),date(years[-1],7,1))
    local.update(version="1.0",mode="historical_research_only",liveEnabled=False,modelCalibrated=False,sourceVerification="single_source_historical",selectionStart=date(years[-2],7,1).isoformat(),testStart=date(years[-1],7,1).isoformat())
    Path("league_calibration_research.json").write_text(json.dumps(local,indent=2)+"\n")
    print(json.dumps({"leagueCalibrationOverall":{k:v for k,v in local.items() if k!="markets"},"markets":{k:v["overall"] for k,v in local.get("markets",{}).items()}},indent=2))
    from ml_historical_research import compare as ml_compare
    ml=ml_compare([row for _,_,rows in loaded for row in rows],date(years[-2],7,1),date(years[-1],7,1))
    ml.update(version="1.0",mode="historical_research_only",modelCalibrated=False,liveEnabled=False,sourceVerification="single_source_historical",selectionStart=date(years[-2],7,1).isoformat(),testStart=date(years[-1],7,1).isoformat(),limitation="Previously researched historical seasons; not independent prospective validation.")
    Path("ml_historical_research.json").write_text(json.dumps(ml,indent=2)+"\n")
    print(json.dumps({"mlHistoricalResearch":ml},indent=2))
    Path("expanded_history_research.json").write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps({k:report[k] for k in ("configuredLeagues","respondingLeagues","historicalForecasts","evaluationSeasons","markets")},indent=2))
    if not pooled:raise SystemExit("No historical forecasts; no research result")
if __name__=="__main__":main()
