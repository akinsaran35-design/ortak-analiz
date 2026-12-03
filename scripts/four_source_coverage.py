"""Read-only four-provider coverage pilot. No forecast or archive writes."""
import csv,io,json,math,os
from datetime import date,datetime,timezone
from pathlib import Path
from urllib.request import Request,urlopen
from urllib.error import HTTPError
from urllib.parse import urlsplit

XGM="https://raw.githubusercontent.com/ddzyx/xgmind-football-xg-dataset/main/data/european_football_xg_matches.csv"
OP="https://github.com/nlbair/openplay/releases/download/data-v0.1.0/checksums.json"
SB="https://raw.githubusercontent.com/hudl/open-data/master/data/competitions.json"
PITCH="https://api.pitchapi.dev/v1/date/"

def read(url,headers=None):
    with urlopen(Request(url,headers={"User-Agent":"OrtakAnaliz-research/1",**(headers or {})}),timeout=30) as response:
        payload=response.read(20_000_001)
        if len(payload)>20_000_000:raise ValueError("response_limit")
        return payload

def xg_value(x):
    if x is None or str(x).strip()=="":return None
    try:v=float(x)
    except (ValueError,TypeError):return None
    return v if math.isfinite(v) and v>=0 else None

def xgmind(payload):
    reader=csv.DictReader(io.StringIO(payload.decode("utf-8-sig")))
    required={"match_id","match_date","league","home_team","away_team","home_score","away_score","xg_home","xg_away"}
    if not required.issubset(reader.fieldnames or []):raise ValueError("schema")
    unique={};duplicates=set();invalid=0
    for r in reader:
        try:
            ident=r["match_id"].strip()
            day=date.fromisoformat(r["match_date"][:10])
            scores=[int(r[k]) for k in ("home_score","away_score")]
            if not ident or day>=datetime.now(timezone.utc).date() or min(scores)<0 or not all(r[k].strip() for k in ("league","home_team","away_team")) or r["home_team"]==r["away_team"]:raise ValueError()
        except (ValueError,TypeError,AttributeError):invalid+=1;continue
        if ident in unique:duplicates.add(ident)
        unique[ident]=(r["league"],xg_value(r["xg_home"]),xg_value(r["xg_away"]))
    rows=[v for k,v in unique.items() if k not in duplicates]
    return dict(matches=len(rows),pairedXg=sum(h is not None and a is not None for _,h,a in rows),leagues=len({l for l,_,_ in rows}),duplicateIds=len(duplicates),invalidRows=invalid)

def openplay(payload):
    obj=json.loads(payload)
    if not isinstance(obj,dict) or not obj:raise ValueError("schema")
    # Inventory only; checksum verification of individual data files is a later gate.
    return dict(manifestEntries=len(obj),filesDownloaded=0,checksumsVerified=False)

def statsbomb(payload):
    rows=json.loads(payload)
    if not isinstance(rows,list) or not rows:raise ValueError("schema")
    ids={(r["competition_id"],r["season_id"]) for r in rows}
    return dict(competitionSeasons=len(ids),competitions=len({x[0] for x in ids}),matchesDownloaded=0,publicationRequiresAttributionAndLogo=True)

def pitch(payload):
    obj=json.loads(payload)
    if not isinstance(obj,dict) or "data" not in obj or "error" in obj:raise ValueError("schema")
    data=obj["data"]
    return dict(responseType=type(data).__name__,authenticatedResponse=True,matchStatisticsDownloaded=0)

def probe(reader=read,key=None):
    results={}
    def run(name,url,parser,headers=None):
        try:results[name]=dict(status="accessible",**parser(reader(url,headers)))
        except HTTPError as e:results[name]=dict(status="http_error",httpStatus=e.code)
        except (OSError,ValueError,KeyError,TypeError,AttributeError):results[name]=dict(status="unavailable_or_invalid")
    run("XG Mind",XGM,xgmind)
    run("OpenPlay",OP,openplay)
    run("StatsBomb",SB,statsbomb)
    if key:
        run("PitchAPI",PITCH+datetime.now(timezone.utc).date().isoformat(),pitch,{"X-API-KEY":key})
    else:results["PitchAPI"]=dict(status="key_required")
    return dict(mode="research_only",updatedAt=datetime.now(timezone.utc).isoformat(),sources=results,
        crossProviderMatchIdentityVerified=False,providerIndependenceEstablished=False,
        xgModelsComparable=False,productionModelValidated=False,archivesModified=False)

if __name__=="__main__":
    report=probe(key=os.environ.get("PITCHAPI_KEY"))
    Path("four_source_coverage.json").write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps(report))
