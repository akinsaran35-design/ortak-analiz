"""Read-only alternative source probe. Never publish raw scores as verified live data."""
import json, urllib.request, urllib.error
from collections import Counter
import re
from datetime import datetime, timezone
from urllib.parse import urlencode

URL="https://sportscore.com/api/widget/matches/?"+urlencode({"sport":"football","limit":50})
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
    if report.get("status")=="schema_received":
        report["statusCounts"]=dict(Counter(str(x.get("status")) for x in rows))
        live=[x for x in rows if x.get("live_minute") is not None and x.get("status")!="finished"]
        report["liveSamples"]=live[:3]
        report["detailProbes"]=[]
        for row in (live[:2] or rows[:2]):
            match=re.search(r"/([a-zA-Z0-9]+)/$",str(row.get("url","")))
            if not match:continue
            url="https://sportscore.com/api/widget/match/?"+urlencode({"sport":"football","id":match.group(1)})
            try:
                req=urllib.request.Request(url,headers={"Accept":"application/json","User-Agent":"OrtakAnaliz/1.0 research"})
                with urllib.request.urlopen(req,timeout=10) as r:
                    payload=r.read(2000001)
                    if len(payload)>2000000:raise ValueError("response_too_large")
                    detail=json.loads(payload)
                    report["detailProbes"].append({"httpStatus":r.status,"id":match.group(1),"detailKeys":sorted(detail.keys()) if isinstance(detail,dict) else [],"detail":detail})
            except (OSError,ValueError,TypeError) as e:
                report["detailProbes"].append({"id":match.group(1),"error":type(e).__name__})
    if report.get("status")=="schema_received":
        report["listUpdated"]=data.get("updated")
        report["paginationFields"]=sorted(k for k in data if k!="matches")
        report["dateCoverage"]={}
        for row in rows:
            day=str(row.get("time",""))[:10]
            report["dateCoverage"][day]=report["dateCoverage"].get(day,0)+1
        for item in report.get("detailProbes",[]):
            doc=item.pop("detail",None)
            if not isinstance(doc,dict):continue
            m=doc.get("match",{})
            item["sourceUpdated"]=doc.get("updated")
            item["matchStatus"]=m.get("status")
            item["statsCount"]=len(m["stats"]) if isinstance(m.get("stats"),list) else None
            item["statsSample"]=m.get("stats",[])[:5] if isinstance(m.get("stats"),list) else None
            item["incidentCount"]=len(m.get("incidents",[])) if isinstance(m.get("incidents"),list) else None
    return report
if __name__=="__main__":print(json.dumps(probe(),ensure_ascii=False,indent=2))
