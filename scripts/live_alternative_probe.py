"""Read-only alternative source probe. Never publish raw scores as verified live data."""
import json, urllib.request, urllib.error
from datetime import datetime, timezone
from urllib.parse import urlencode

URL="https://sportscore.com/api/widget/matches/?"+urlencode({"sport":"football","limit":30})
def probe():
    report={"source":"SportScore","url":URL,"mode":"research_only","predictionsEnabled":False,"updatedAt":datetime.now(timezone.utc).isoformat()}
    try:
        req=urllib.request.Request(URL,headers={"Accept":"application/json","User-Agent":"OrtakAnaliz/1.0 research"})
        with urllib.request.urlopen(req,timeout=15) as r:
            report["httpStatus"]=r.status
            report["cors"]=r.headers.get("Access-Control-Allow-Origin")
            raw=r.read(2000001)
        if len(raw)>2000000:raise ValueError("response_too_large")
        data=json.loads(raw)
        rows=data.get("matches") if isinstance(data,dict) else None
        if not isinstance(rows,list) or not all(isinstance(x,dict) for x in rows):raise ValueError("unexpected_schema")
        report.update(status="schema_received",count=len(rows),fields=sorted(set().union(*(x.keys() for x in rows))) if rows else [],sample=rows[:2],sourceTimestampVerified=False)
    except urllib.error.HTTPError as e:report.update(status="http_error",httpStatus=e.code)
    except (OSError,ValueError,TypeError) as e:report.update(status="error",error=type(e).__name__)
    return report
if __name__=="__main__":print(json.dumps(probe(),ensure_ascii=False,indent=2))
