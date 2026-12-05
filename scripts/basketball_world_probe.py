"""Public multi-league basketball source probe; no credentials or raw payloads in logs."""
import json, urllib.request, urllib.error
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from collections import Counter
def main():
    today=datetime.now(ZoneInfo("Europe/Istanbul")).date()
    report=[]
    for offset in (0,1,-1):
        day=(today+timedelta(days=offset)).isoformat()
        url="https://api.sofascore.com/api/v1/sport/basketball/scheduled-events/"+day
        result={"date":day,"source":"Sofascore","status":"unverified"}
        try:
            req=urllib.request.Request(url,headers={"Accept":"application/json","User-Agent":"OrtakAnaliz/1.0"})
            with urllib.request.urlopen(req,timeout=20) as r:
                doc=json.load(r)
            events=doc["events"]
            if not isinstance(events,list): raise ValueError("schema")
            countries=Counter()
            leagues=Counter()
            for e in events:
                t=e.get("tournament",{})
                countries[t.get("category",{}).get("name","Unknown")]+=1
                leagues[t.get("name","Unknown")]+=1
            result.update(status="verified" if events else "empty",events=len(events),countries=dict(countries),leagues=dict(leagues))
        except urllib.error.HTTPError as exc:
            result["status"]="HTTP_"+str(exc.code)
        except Exception as exc:
            result["status"]=type(exc).__name__
        report.append(result)
    print(json.dumps(report,ensure_ascii=False))
    if not any(r["status"]=="verified" for r in report): raise SystemExit(1)
if __name__=="__main__": main()
