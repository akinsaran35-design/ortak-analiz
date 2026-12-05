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
import os, time
# Backfill in bounded batches; scheduled refresh remains small.
backfill = min(60, max(2, int(os.getenv("BASKETBALL_HISTORY_DAYS", "2"))))
# Prioritize current fixtures, then progress through historical dates without repeating successful requests.
done=set(old.get("history_dates_checked",[]))
history=[i for i in range(-3,-61,-1) if (now.date()+timedelta(days=i)).isoformat() not in done]
offsets=[0,-1,1,-2]+history[:2]
for offset in offsets:
    day=(now.date()+timedelta(days=offset)).isoformat()
    url="https://www.thesportsdb.com/api/v1/json/123/eventsday.php?"+urllib.parse.urlencode({"d":day,"s":"Basketball"})
    try:
        with urllib.request.urlopen(urllib.request.Request(url,headers={"User-Agent":"OrtakAnaliz/1.0"}),timeout=30) as response:
            payload=json.load(response)
        if "events" not in payload: raise ValueError("unexpected response")
        events=payload["events"] or []
    except urllib.error.HTTPError as exc:
        print("HTTP",exc.code,"date",day)
        if exc.code==429: break
        continue
    except (OSError,ValueError) as exc:
        print(type(exc).__name__,day)
        continue
    if offset < -2: done.add(day)
    time.sleep(3)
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
if not count and done==set(old.get("history_dates_checked",[])): raise SystemExit("No public basketball fixtures; existing archive preserved")
old["history_dates_checked"]=sorted(done)
# Use only final scores observed before prediction time, from the same league.
from statistics import mean
for g in idx.values():
    if not g.get("provider_id") or g.get("prediction") is not None or g.get("actual") is not None:
        continue
    tip=datetime.fromisoformat(g["date"]+"T"+g["time"]).replace(tzinfo=now.tzinfo)
    if tip<=now: continue
    histories=[]
    for team in (g["home"],g["away"]):
        past=[x for x in idx.values() if x.get("provider_id") and x.get("league")==g.get("league") and x["date"]<now.date().isoformat() and team in (x["home"],x["away"]) and type(x.get("actual")) is int and type(x.get("hs")) is int and type(x.get("as")) is int]
        past=sorted(past,key=lambda x:(x["date"],x["time"]),reverse=True)[:10]
        histories.append(past)
    g["home_n"],g["away_n"]=map(len,histories)
    if min(map(len,histories))<10: continue
    def averages(team,past):
        return (mean(x["hs"] if x["home"]==team else x["as"] for x in past),mean(x["as"] if x["home"]==team else x["hs"] for x in past))
    h,ha=averages(g["home"],histories[0])
    a,aa=averages(g["away"],histories[1])
    g.update(arithmetic=round(mean(x["actual"] for x in histories[0]+histories[1]),2),prediction=round((h+aa+a+ha)/2,1),prediction_at=now.isoformat(),model="last10-points-baseline-v1")
old.update(rows=sorted(idx.values(),key=lambda r:(r["date"],r["time"],r["home"])),updated_at=now.isoformat(),note="TheSportsDB fikstür ve sonuçlar; tahmini olmayan maçlarda değer gösterilmez. Eski tahminlerin maç öncesi kayıt zamanı doğrulanmadı.")
path.write_text(json.dumps(old,ensure_ascii=False,indent=2)+"\n")
print("Source fixtures:",count)
