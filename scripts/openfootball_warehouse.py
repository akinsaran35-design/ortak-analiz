"""Build a reproducible CC0 historical score warehouse from a pinned OpenFootball checkout."""
import gzip,hashlib,json,re
from collections import defaultdict,Counter
from datetime import date,datetime,timezone
from pathlib import Path

def digest(raw):return hashlib.sha256(raw).hexdigest()

def build(source,destination,revision,current,years=15):
    if type(years) is not int or not 10<=years<=25:raise ValueError('history years')
    if not re.fullmatch(r"[0-9a-f]{40}",revision):raise ValueError("source revision")
    source,destination=Path(source),Path(destination)
    start,end=date(current-years,7,1),date(current,7,1)
    seasons={str(y) for y in range(current-years,current+1)}|{f"{y}-{str(y+1)[-2:]}" for y in range(current-years,current)}
    grouped=defaultdict(dict);blocked=defaultdict(set);sources=[];duplicate=Counter()
    for p in sorted(source.glob("*/*.json")):
        if p.parent.name not in seasons:continue
        raw=p.read_bytes()
        doc=json.loads(raw)
        if not isinstance(doc,dict) or not isinstance(doc.get("matches"),list):continue
        competition=p.stem
        count=0
        for m in doc["matches"]:
            try:
                d=date.fromisoformat(m["date"])
                h,a=(m[k].strip().casefold() for k in ("team1","team2"))
                score=m["score"]["ft"]
                if not start<=d<end or not h or not a or h==a or not isinstance(score,list) or len(score)!=2 or any(type(v) is not int or v<0 for v in score):continue
                key=(d,h,a);score=tuple(score);count+=1
            except (KeyError,TypeError,ValueError,AttributeError):continue
            if key in grouped[competition]:
                duplicate[competition]+=1
                if grouped[competition][key]!=score:blocked[competition].add(key)
            grouped[competition][key]=score
        sources.append(dict(path=p.relative_to(source).as_posix(),sha256=digest(raw),rows=count,competition=competition))
    destination.mkdir(parents=True,exist_ok=True)
    groups=[]
    for competition,rows in sorted(grouped.items()):
        if not re.fullmatch(r"[A-Za-z0-9_.-]+",competition):raise ValueError("competition path")
        clean=[[d.isoformat(),h,a,hg,ag] for (d,h,a),(hg,ag) in sorted(rows.items()) if (d,h,a) not in blocked[competition]]
        if not clean:continue
        # Compressed deterministic bytes; identical inputs yield identical data files.
        data=gzip.compress(json.dumps(clean,ensure_ascii=False,separators=(",",":")).encode(),mtime=0)
        filename=competition+".json.gz"
        (destination/filename).write_bytes(data)
        groups.append(dict(competition=competition,file=filename,sha256=digest(data),rows=len(clean),duplicateRows=duplicate[competition],conflictingIdentities=len(blocked[competition]),firstDate=clean[0][0],lastDate=clean[-1][0]))
    if not groups:raise ValueError("no usable history")
    manifest=dict(version=1,source="https://github.com/openfootball/football.json",license="CC0-1.0",revision=revision,requestedYears=years,startInclusive=start.isoformat(),endExclusive=end.isoformat(),sourceFiles=sources,groups=groups,rows=sum(g["rows"] for g in groups),crossProviderMerged=False,limitations="Exact competition-file/date/source team identities only. Cross-provider and cross-competition aliases are not merged. Scores are single-source.")
    (destination/"manifest.json").write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+"\n")
    return manifest

def load(destination):
    destination=Path(destination)
    manifest=json.loads((destination/"manifest.json").read_text())
    if manifest.get("version")!=1 or manifest.get("license")!="CC0-1.0":raise ValueError("manifest")
    start,end=map(date.fromisoformat,(manifest["startInclusive"],manifest["endExclusive"]))
    result={}
    for group in manifest["groups"]:
        code=group["competition"]
        if code in result or group["file"]!=code+".json.gz" or not re.fullmatch(r"[A-Za-z0-9_.-]+",code):raise ValueError("group identity")
        raw=(destination/group["file"]).read_bytes()
        if digest(raw)!=group["sha256"]:raise ValueError("checksum")
        rows={}
        for day,h,a,hg,ag in json.loads(gzip.decompress(raw)):
            d=date.fromisoformat(day);key=(d,h,a)
            if not start<=d<end or not h or not a or h==a or key in rows or any(type(v) is not int or v<0 for v in (hg,ag)):raise ValueError("invalid warehouse row")
            rows[key]=(hg,ag)
        if len(rows)!=group["rows"]:raise ValueError("row count")
        result[code]=rows
    if sum(map(len,result.values()))!=manifest["rows"]:raise ValueError("warehouse count")
    return manifest,result

def main():
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument("source");parser.add_argument("destination");parser.add_argument("revision")
    parser.add_argument("--current",type=int,default=datetime.now(timezone.utc).year-(datetime.now(timezone.utc).month<7))
    parser.add_argument("--years",type=int,default=15)
    args=parser.parse_args()
    manifest=build(args.source,args.destination,args.revision,args.current,args.years)
    load(args.destination)
    print("WAREHOUSE:",json.dumps(dict(rows=manifest["rows"],competitions=len(manifest["groups"]),sourceFiles=len(manifest["sourceFiles"]),revision=manifest["revision"])))
if __name__=="__main__":main()
