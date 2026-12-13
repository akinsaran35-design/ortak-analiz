"""Append-only research forecast archive; production data untouched."""
import json
from pathlib import Path
from datetime import datetime

def merge(old, report):
    if old.get("mode")!="research_only" or report.get("mode")!="research_only" or report.get("productionApproved") is not False:
        raise ValueError("invalid scope")
    records=dict(old["records"])
    for row in report["forecasts"]:
        key=row["league"]+":"+row["eventId"]
        if key in records:continue
        if datetime.fromisoformat(row["generatedAt"])>=datetime.fromisoformat(row["kickoff"]):raise ValueError("late forecast")
        records[key]=row
    return {"mode":"research_only","productionApproved":False,"records":records}

if __name__=="__main__":
    p=Path("bayes_shadow_archive.json")
    old=json.loads(p.read_text()) if p.exists() else {"mode":"research_only","records":{}}
    report=json.loads(Path("bayes_shadow_daily.json").read_text())
    p.write_text(json.dumps(merge(old,report),ensure_ascii=False,indent=2)+"\n")
