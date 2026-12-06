"""Persist research features without replacing first observations."""
import json
from pathlib import Path
from datetime import datetime

def equivalent(a,b):
    # Schema v2 added descriptive clock metadata; old records remain immutable.
    # Ignore only metadata absent from the old row, never a changed metric.
    if a==b:return True
    af=a.get("features",{}); bf=b.get("features",{})
    extra={"observedClock","observedStatus","firstHalfAddedMinutes"}
    if not set(bf).difference(af)<=extra:return False
    if bf.get("firstHalfAddedMinutes",0)!=0:return False
    if "observedClock" in bf and "observedClock" not in af and bf["observedClock"] not in (str(af.get("minute"))+"'",str(af.get("minute"))+"′"):return False
    projected={**b,"features":{k:v for k,v in bf.items() if k in af or k not in extra}}
    return a==projected

def merge(old,new):
    for d in (old,new):
        if d.get("mode")!="research_only" or d.get("productionApproved") is not False:raise ValueError("scope")
    records=dict(old["records"])
    conflicts=0
    for row in new["rows"]:
        key="|".join(str(row[k]) for k in ("league","eventId","kickoff","receivedAt"))
        kickoff=datetime.fromisoformat(row["kickoff"])
        received=datetime.fromisoformat(row["receivedAt"])
        source=datetime.fromisoformat(new["sourceUpdatedAt"])
        if not kickoff<=received<=source:raise ValueError("timing")
        if key in records:
            if not equivalent(records[key],row):conflicts+=1
            continue
        records[key]=row
    return {"mode":"research_only","productionApproved":False,"predictionsEnabled":False,"records":records,"lastMergeConflicts":conflicts}

if __name__=="__main__":
    p=Path("live_feature_archive.json")
    old=json.loads(p.read_text()) if p.exists() else {"mode":"research_only","productionApproved":False,"records":{}}
    new=json.loads(Path("live_feature_research.json").read_text())
    result=merge(old,new)
    p.write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n")
    print("Archived observations:",len(result["records"]),"Conflicting duplicates:",result["lastMergeConflicts"])
