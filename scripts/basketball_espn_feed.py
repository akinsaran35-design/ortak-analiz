"""Fetch public ESPN NBA fixtures and final scores; do not invent predictions."""
import json, urllib.request
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from pathlib import Path
TZ=ZoneInfo("Europe/Istanbul")
now=datetime.now(TZ)
today=now.date()
path=Path("basketbol-espn.json")
old=json.loads(path.read_text()) if path.exists() else {"rows":[]}
rows={r["id"]:r for r in old["rows"]}
for offset in (-2,-1,0,1):
    day=today+timedelta(days=offset)
    url="https://site.api.espn.com/apis/site/v2/sports/basketball/nba/scoreboard?dates="+day.strftime("%Y%m%d")
    with urllib.request.urlopen(urllib.request.Request(url,headers={"User-Agent":"OrtakAnaliz/1.0"}),timeout=25) as response:
        doc=json.load(response)
    for event in doc["events"]:
        c=event["competitions"][0]
        teams={t["homeAway"]:t for t in c["competitors"]}
        start=datetime.fromisoformat(event["date"].replace("Z","+00:00")).astimezone(TZ)
        state=c["status"]["type"]
        final=state.get("completed") is True and state.get("state")=="post" and state.get("name")=="STATUS_FINAL"
        h,a=teams["home"],teams["away"]
        rows[event["id"]]={"id":event["id"],"date":start.date().isoformat(),"time":start.strftime("%H:%M"),"league":"US:NBA","home":h["team"]["displayName"],"away":a["team"]["displayName"],"home_id":h["id"],"away_id":a["id"],"actual":int(h["score"])+int(a["score"]) if final else None,"hs":int(h["score"]) if final else None,"as":int(a["score"]) if final else None,"state":state.get("state"),"source":url}
cut=(today-timedelta(days=90)).isoformat()
out={"updated_at":now.isoformat(),"rows":sorted((r for r in rows.values() if r["date"]>=cut),key=lambda r:(r["date"],r["time"],r["id"]))}
if not out["rows"]: raise SystemExit("No fixtures returned; keeping previous file")
path.write_text(json.dumps(out,ensure_ascii=False,indent=2)+"\n")
print("ESPN rows:",len(out["rows"]))
