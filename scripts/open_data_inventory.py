"""Inventory public historical source coverage. No production forecasts, no double counting."""
import json
from datetime import date,datetime,timezone
from urllib.request import Request,urlopen
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor

def get(url):
    with urlopen(Request(url,headers={"User-Agent":"OrtakAnaliz research coverage"}),timeout=30) as r:
        raw=r.read(12_000_001)
        if len(raw)>12_000_000:raise ValueError("response too large")
        return json.loads(raw)
def football_rows(doc,start,end):
    rows={};conflicts=set()
    for m in doc.get("matches",[]):
        try:
            d=date.fromisoformat(m["date"])
            if not start<=d<end:continue
            h,a=(m[k].strip().casefold() for k in ("team1","team2"))
            score=m["score"]["ft"]
            if not h or not a or h==a or not isinstance(score,list) or len(score)!=2 or any(type(v) is not int or v<0 for v in score):continue
            key=(d,h,a);value=tuple(score)
            if key in rows and rows[key]!=value:conflicts.add(key)
            rows[key]=value
        except (TypeError,ValueError,KeyError,AttributeError):continue
    return {k:v for k,v in rows.items() if k not in conflicts}
def football_inventory(current,getter=get):
    tree=getter("https://api.github.com/repos/openfootball/football.json/git/trees/master?recursive=1")
    if tree.get("truncated"):raise ValueError("incomplete tree")
    paths=[]
    for item in tree.get("tree",[]):
        p=item.get("path","");parts=p.split("/")
        if item.get("type")!="blob" or len(parts)!=2 or not p.endswith(".json"):continue
        if parts[0] in {str(y) for y in range(current-10,current+1)}|{f"{y}-{str(y+1)[-2:]}" for y in range(current-10,current)}:paths.append(p)
    def load(p):
        try:
            d=getter("https://raw.githubusercontent.com/openfootball/football.json/master/"+p)
            rows=football_rows(d,date(current-10,7,1),date(current,7,1))
            return dict(path=p,name=d.get("name"),matches=len(rows),status="loaded" if rows else "empty")
        except (OSError,ValueError,TypeError,AttributeError) as exc:return dict(path=p,status="unavailable",matches=0,error=type(exc).__name__)
    with ThreadPoolExecutor(max_workers=5) as pool:return list(pool.map(load,sorted(set(paths))))
def statsbomb_inventory(getter=get):
    base="https://raw.githubusercontent.com/hudl/open-data/master/data/"
    competitions=getter(base+"competitions.json")
    unique={(c["competition_id"],c["season_id"]):c for c in competitions}
    def load(item):
        (cid,sid),c=item
        try:
            matches=getter(base+f"matches/{cid}/{sid}.json")
            ids={m["match_id"] for m in matches if type(m.get("match_id")) is int}
            return dict(competitionId=cid,seasonId=sid,competition=c.get("competition_name"),season=c.get("season_name"),matches=len(ids),status="loaded",sampleMatchId=min(ids) if ids else None)
        except (OSError,ValueError,TypeError,KeyError) as exc:return dict(competitionId=cid,seasonId=sid,status="unavailable",matches=0,error=type(exc).__name__)
    with ThreadPoolExecutor(max_workers=4) as pool:coverage=list(pool.map(load,sorted(unique.items())))
    samples=[]
    for c in [x for x in coverage if x.get("sampleMatchId") is not None][:5]:
        mid=c["sampleMatchId"]
        try:
            events=getter(base+f"events/{mid}.json")
            shots=[e for e in events if e.get("type",{}).get("name")=="Shot"]
            xg=[e.get("shot",{}).get("statsbomb_xg") for e in shots]
            valid=[v for v in xg if type(v) in (int,float) and 0<=v<=1]
            samples.append(dict(matchId=mid,shots=len(shots),shotsWithXg=len(valid)))
        except (OSError,ValueError,TypeError,AttributeError) as exc:samples.append(dict(matchId=mid,error=type(exc).__name__))
    return dict(seasons=coverage,samples=samples,attribution="Hudl StatsBomb Open Data",license="https://github.com/hudl/open-data/blob/master/LICENSE.pdf")
def main():
    now=datetime.now(timezone.utc);current=now.year-(now.month<7)
    football=football_inventory(current);stats=statsbomb_inventory()
    report=dict(version="1.0",mode="source_inventory_only",updatedAt=now.isoformat(),modelCalibrated=False,liveEnabled=False,openFootball=football,statsBomb=stats,addedToResearchCohort=0,limitation="Raw per-source coverage is not deduplicated across providers or matched to existing competitions. StatsBomb usage subject to its public data agreement; sample xG coverage does not establish coverage of all matches.")
    Path("open_data_inventory.json").write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps(dict(footballFiles=len(football),footballLoaded=sum(x["status"]=="loaded" for x in football),footballRawMatches=sum(x["matches"] for x in football),statsBombLoadedSeasons=sum(x["status"]=="loaded" for x in stats["seasons"]),statsBombRawMatches=sum(x["matches"] for x in stats["seasons"]),xgSamples=stats["samples"],addedToResearchCohort=0),indent=2))
if __name__=="__main__":main()
