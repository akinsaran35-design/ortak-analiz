"""Replay explicitly non-overlapping OpenFootball competition groups (research only)."""
import json
from collections import defaultdict
from datetime import date,datetime,timezone
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from open_data_inventory import get,football_rows
from team_strength_research import replay
from ml_historical_research import compare

# Explicit allowlist from the real inventory; no existing Football-data divisions.
# Swiss second tier excluded because already present in the supplementary source.
ALLOW={"at.2.json","at.cup.json","au.1.json","br.2.json","co.1.json","copa.l.json","cz.1.json","de.3.json","de.cup.json","dz.1.json","eg.1.json","hu.1.json","ma.1.json","ru.2.json","tr.2.json","uefa.cl.json"}
def select_paths(tree,current):
    if tree.get("truncated"):raise ValueError("incomplete source tree")
    periods={str(y) for y in range(current-11,current+1)}|{f"{y}-{str(y+1)[-2:]}" for y in range(current-11,current)}
    return sorted({p for x in tree.get("tree",[]) if x.get("type")=="blob" for p in [x.get("path","")] if len(p.split("/"))==2 and p.split("/")[0] in periods and p.split("/")[1] in ALLOW})
def merge_results(items):
    groups=defaultdict(dict);blocked=defaultdict(set)
    for comp,rows in items:
        for key,value in rows.items():
            if key in groups[comp] and groups[comp][key]!=value:blocked[comp].add(key)
            groups[comp][key]=value
    return {c:{k:v for k,v in rows.items() if k not in blocked[c]} for c,rows in groups.items()},sum(map(len,blocked.values()))
def build(current,getter=get):
    start=date(current-11,7,1);first=date(current-10,7,1);end=date(current,7,1)
    tree=getter("https://api.github.com/repos/openfootball/football.json/git/trees/master?recursive=1")
    paths=select_paths(tree,current)
    def load(p):
        c=p.split("/")[-1]
        try:
            doc=getter("https://raw.githubusercontent.com/openfootball/football.json/master/"+p)
            rows=football_rows(doc,start,end)
            return c,rows,dict(path=p,name=doc.get("name"),status="loaded" if rows else "empty",matches=len(rows))
        except (OSError,ValueError,TypeError,AttributeError) as exc:return c,{},dict(path=p,status="unavailable",matches=0,error=type(exc).__name__)
    with ThreadPoolExecutor(max_workers=5) as pool:loaded=list(pool.map(load,paths))
    groups,conflicts=merge_results((c,rows) for c,rows,_ in loaded)
    # Reset histories after gaps exceeding a year to avoid stale form across missing seasons.
    forecasts={}
    for c,rows in groups.items():
        chunks=[];chunk={};previous=None
        for k in sorted(rows):
            if previous and (k[0]-previous).days>365:
                chunks.append(chunk);chunk={}
            chunk[k]=rows[k];previous=k[0]
        if chunk:chunks.append(chunk)
        forecasts[c]=[r for chunk in chunks for r in replay(chunk,first)]
    pooled=[r for part in forecasts.values() for r in part]
    selection=date(current-2,7,1);test=date(current-1,7,1)
    return dict(version="1.0",mode="historical_research_only",liveEnabled=False,modelCalibrated=False,sourceVerification="single_source_historical",historicalForecasts=len(pooled),competitionsWithForecasts=sum(bool(v) for v in forecasts.values()),crossFileConflicts=conflicts,coverage=[dict(competition=c,matches=len(groups.get(c,{})),forecastRows=len(forecasts.get(c,[])),testRows=sum(r[0]>=test for r in forecasts.get(c,[]))) for c in sorted(ALLOW)],sources=[m for _,_,m in loaded],comparison=compare(pooled,selection,test),limitation="Competition allowlist excludes known existing groups; individual match identity across sources not independently reconciled. Historical gaps and sparse competitions limit inference. Not prospective validation.")
def main():
    now=datetime.now(timezone.utc);current=now.year-(now.month<7)
    report=build(current);report["updatedAt"]=now.isoformat()
    Path("openfootball_research.json").write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps({k:report[k] for k in ("historicalForecasts","competitionsWithForecasts","crossFileConflicts","coverage","comparison")},indent=2))
    if not report["historicalForecasts"]:raise SystemExit("No usable forecasts")
if __name__=="__main__":main()
