"""Check basketball access without exposing credentials or consuming paid requests."""
import os, json, urllib.request, urllib.error
from datetime import datetime, timezone
def main():
    key=(os.getenv("API_BASKETBALL_KEY") or os.getenv("API_FOOTBALL_KEY") or "").strip()
    out={"checked_at":datetime.now(timezone.utc).isoformat(),"provider":"API-Sports Basketball","status":"missing_secret"}
    if key:
        try:
            req=urllib.request.Request("https://v1.basketball.api-sports.io/status",headers={"x-apisports-key":key})
            with urllib.request.urlopen(req,timeout=20) as response:
                doc=json.loads(response.read(1000000))
            data=doc.get("response")
            if doc.get("errors") or not isinstance(data,dict):
                out["status"]="access_unverified"
            else:
                sub=data.get("subscription",{})
                quota=data.get("requests",{})
                out["status"]="verified" if sub.get("active") is True else "inactive"
                out["remaining"]=max(0,quota["limit_day"]-quota["current"])
                out["free_plan"]=sub.get("plan","").lower()=="free"
        except urllib.error.HTTPError as exc:
            out["status"]="HTTP_"+str(exc.code)
        except Exception as exc:
            out["status"]=type(exc).__name__
    print(json.dumps(out))
    with open("basketball-access-status.json","w") as f:
        json.dump(out,f,indent=2)
if __name__=="__main__":
    main()
