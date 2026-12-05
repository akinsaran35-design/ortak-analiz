"""Fetch public multi-league basketball fixtures from TheSportsDB."""
import json, urllib.request, urllib.parse
from datetime import datetime,timedelta
from zoneinfo import ZoneInfo
from pathlib import Path
now=datetime.now(ZoneInfo("Europe/Istanbul"))
path=Path("basketbol-arsiv.json")
old=json.loads(path.read_text())
rows=old["rows"]
idx={(r["date"],r["home"],r["away"]):r for r in rows}
count=0
for offset in (-1,0,1):
    day=(now.date()+timedelta(days=offset)).isoformat()
    url="https://www.thesportsdb.com/api/v1/json/123/eventsday.php?"+urllib.parse.urlencode({"d":day,"s":"Basketball"})
    with urllib.request.urlopen(urllib.request.Request(url,headers={"User-Agent":"OrtakAnaliz/1.0"}),timeout=30) as response:
        events=json.load(response).get("events") or []
    for e in events:
        if e.get("strSport")!="Basketball": continue
        try:
            ts=datetime.fromisoformat(e["strTimestamp"].replace("Z","+00:00"))
            if ts.tzinfo is None: ts=ts.replace(tzinfo=ZoneInfo("UTC"))
            ts=ts.astimezone(now.tzinfo)
        except (ValueError,TypeError,KeyError): continue
        home,away=e.get("strHomeTeam"),e.get("strAwayTeam")
        if not home or not away: continue
        key=(ts.date().isoformat(),home,away)
        r=idx.get(key,{"date":key[0],"home":home,"away":away,"prediction":None,"arithmetic":None,"home_n":0,"away_n":0})
        r.update(time=ts.strftime("%H:%M"),league=e.get("strLeague") or "Basketball",source="https://www.thesportsdb.com/",provider_id=e.get("idEvent"))
        if e.get("strStatus") in ("Match Finished","FT","Finished","After Over Time"):
            try: r.update(actual=int(e["intHomeScore"])+int(e["intAwayScore"]),hs=int(e["intHomeScore"]),**{"as":int(e["intAwayScore"])})
            except (ValueError,TypeError,KeyError): pass
        idx[key]=r
        count+=1
if not count: raise SystemExit("No public basketball fixtures; existing archive preserved")
old.update(rows=sorted(idx.values(),key=lambda r:(r["date"],r["time"],r["home"])),updated_at=now.isoformat(),note="TheSportsDB fikstür ve sonuçlar; tahmini olmayan maçlarda değer gösterilmez. Eski tahminlerin maç öncesi kayıt zamanı doğrulanmadı.")
path.write_text(json.dumps(old,ensure_ascii=False,indent=2)+"\n")
print("Source fixtures:",count)
