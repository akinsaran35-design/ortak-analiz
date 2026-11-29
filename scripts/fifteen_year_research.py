"""Compare ten and fifteen completed seasons on identical validation/test fixtures."""
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import date,datetime,timezone
from pathlib import Path
from expanded_history_research import LEAGUES,collect
from additional_country_research import collect_extra
from scale_history_research import EXTRA
from ml_historical_research import compare

def windows(rows,current,compare_fn=compare):
    first=date(current-15,7,1);recent=date(current-10,7,1);end=date(current,7,1)
    selection=date(current-2,7,1);test=date(current-1,7,1)
    long=[r for r in rows if first<=r[0]<end]
    short=[r for r in long if r[0]>=recent]
    return dict(fifteenSeason=compare_fn(long,selection,test),tenSeason=compare_fn(short,selection,test),longRows=len(long),shortRows=len(short),addedOlderRows=len(long)-len(short))

def build(current):
    years=list(range(current-16,current));codes=LEAGUES+("P2",)
    with ThreadPoolExecutor(max_workers=6) as pool:
        core=list(pool.map(lambda c:collect(c,years,include_strength=True),codes))
        extra=list(pool.map(lambda c:collect_extra(c,date(years[0],7,1),date(current,7,1),date(years[1],7,1)),EXTRA))
    groups={c:t for c,(_,_,t) in zip(codes,core)}
    for part,_ in extra:
        if set(part)&set(groups):raise ValueError("duplicate competition")
        groups.update(part)
    rows=[r for v in groups.values() for r in v]
    if not rows:raise ValueError("no historical forecasts")
    result=windows(rows,current)
    return dict(version="1.0",mode="historical_research_only",modelCalibrated=False,liveEnabled=False,sourceVerification="single_source_historical",historicalForecasts=result["longRows"],competitionsWithForecasts=sum(bool(v) for v in groups.values()),comparison=result,coreCoverage=[dict(code=c,forecasts=len(t),sources=s) for c,(_,s,t) in zip(codes,core)],extraCoverage=[m for _,m in extra],evaluationStart=date(years[1],7,1).isoformat(),endExclusive=date(current,7,1).isoformat(),limitation="OpenFootball not included: cross-provider fixture identity remains unresolved. Same familiar historical final period. Both training windows share replay features and identical validation/test cohorts. Longer history may not improve accuracy.")
def main():
    now=datetime.now(timezone.utc);current=now.year-(now.month<7)
    report=build(current);report["updatedAt"]=now.isoformat()
    Path("fifteen_year_research.json").write_text(json.dumps(report,indent=2)+"\n")
    summary={k:report[k] for k in ("historicalForecasts","competitionsWithForecasts")}
    summary["comparison"]={}
    for k,v in report["comparison"].items():
        if not isinstance(v,dict):summary["comparison"][k]=v;continue
        summary["comparison"][k]=dict(counts=v.get("counts"),markets={m:dict(selected=x.get("selected"),final=x.get("final")) for m,x in v.get("markets",{}).items()},exactScore={f:v.get("exactScore",{}).get(f) for f in ("selected","final")})
    print(json.dumps(summary,indent=2))
if __name__=="__main__":main()
