"""Fetch Highlightly basketball fixtures and final scores with bounded pagination."""
import json, os, re, urllib.request, urllib.parse
from datetime import datetime,timedelta
from zoneinfo import ZoneInfo
from pathlib import Path
from statistics import mean
now=datetime.now(ZoneInfo("Europe/Istanbul"))
key=os.environ["HIGHLIGHTLY_API_KEY"]
path=Path("basketbol-arsiv.json")
old=json.loads(path.read_text())
rows=old["rows"]
idx={str(r["highlightly_id"]):r for r in rows if r.get("highlightly_id")}
other=[r for r in rows if not r.get("highlightly_id")]
done=set(old.get("highlightly_history_dates",[]))
cursors=old.get("highlightly_history_offsets",{})
if not isinstance(cursors,dict): cursors={}
calls=0
seen=0
def fetch(day,offset):
    global calls
    calls+=1
    url="https://sports.highlightly.net/basketball/matches?"+urllib.parse.urlencode({"date":day,"limit":100,"offset":offset})
    req=urllib.request.Request(url,headers={"x-rapidapi-key":key})
    with urllib.request.urlopen(req,timeout=20) as response: return json.load(response)
def ingest(e):
    global seen
    ts=datetime.fromisoformat(e["date"].replace("Z","+00:00"))
    if ts.tzinfo is None: return
    ts=ts.astimezone(now.tzinfo)
    h,a,l=e["homeTeam"],e["awayTeam"],e["league"]
    eid=str(e["id"])
    if not h.get("id") or not a.get("id") or not l.get("id"): return
    g=idx.get(eid,{"prediction":None,"arithmetic":None,"home_n":0,"away_n":0})
    g.update(date=ts.date().isoformat(),time=ts.strftime("%H:%M"),home=h["name"],away=a["name"],league=(e.get("country") or {}).get("code","")+" "+l["name"],league_id=l["id"],home_id=h["id"],away_id=a["id"],highlightly_id=eid,provider_id="highlightly:"+eid,source="https://highlightly.net/",state=(e.get("state") or {}).get("description"))
    state=e.get("state") or {}
    score=(state.get("score") or {}).get("current")
    if state.get("description") in ("Finished","Finished after over time") and isinstance(score,str):
        m=re.fullmatch(r"\s*(\d+)\s*-\s*(\d+)\s*",score)
        if m:
            hs,away=map(int,m.groups())
            if 0<=hs<=300 and 0<=away<=300: g.update(actual=hs+away,hs=hs,**{"as":away})
    idx[eid]=g
    seen+=1
today=now.date()
days=[(today+timedelta(days=i)).isoformat() for i in (0,1,-1)]
days += [(today-timedelta(days=i)).isoformat() for i in range(2,61) if (today-timedelta(days=i)).isoformat() not in done][:10]
for day in days:
    historical=day<(today-timedelta(days=1)).isoformat()
    offset=max(0,int(cursors.get(day,0))) if historical else 0
    complete=False
    while calls<20:
        try: doc=fetch(day,offset)
        except (OSError,ValueError) as exc:
            print("Provider stopped:",type(exc).__name__)
            break
        data=doc.get("data")
        if not isinstance(data,list): break
        for e in data:
            try: ingest(e)
            except (KeyError,TypeError,ValueError): continue
        total=doc.get("pagination",{}).get("totalCount")
        offset+=len(data)
        if historical: cursors[day]=offset
        if not data or (isinstance(total,int) and offset>=total): complete=True; break
    if complete and historical:
        done.add(day)
        cursors.pop(day,None)
    if not complete: break
if not seen: raise SystemExit("No Highlightly records; archive preserved")
finals=[g for g in idx.values() if type(g.get("actual")) is int and g.get("state") in ("Finished","Finished after over time")]
from collections import defaultdict
by_team=defaultdict(list)
by_pair=defaultdict(list)
for x in finals:
    if x["date"]>=today.isoformat(): continue
    for tid in (x["home_id"],x["away_id"]): by_team[(x["league_id"],tid)].append(x)
    by_pair[(x["league_id"],frozenset((x["home_id"],x["away_id"])))].append(x)
for bucket in (by_team,by_pair):
    for v in bucket.values(): v.sort(key=lambda x:(x["date"],x["time"]),reverse=True)
for g in idx.values():
    if g.get("prediction") is not None or g.get("actual") is not None or g.get("state") not in ("Not started","Not Started","Scheduled"): continue
    tip=datetime.fromisoformat(g["date"]+"T"+g["time"]).replace(tzinfo=now.tzinfo)
    if tip<=now: continue
    histories=[]
    for tid in (g["home_id"],g["away_id"]):
        past=by_team[(g["league_id"],tid)][:10]
        histories.append(past)
    g["home_n"],g["away_n"]=map(len,histories)
    if min(map(len,histories))<10: continue
    if tip<=datetime.now(now.tzinfo): continue
    h2h=by_pair[(g["league_id"],frozenset((g["home_id"],g["away_id"])))][:10]
    base=mean(x["actual"] for p in histories for x in p)
    # Only use full H2H history; otherwise label the two-team baseline separately.
    expected=.4*mean(x["actual"] for x in histories[0])+.4*mean(x["actual"] for x in histories[1])+.2*mean(x["actual"] for x in h2h) if len(h2h)==10 else base
    g.update(prediction=round(expected,1),arithmetic=round(base,2),h2h_n=len(h2h),prediction_at=datetime.now(now.tzinfo).isoformat(),model="highlightly-last10-h2h-v2" if len(h2h)==10 else "highlightly-last10-total-v1")
old.update(rows=sorted(other+list(idx.values()),key=lambda x:(x["date"],x["time"],x["home"])),highlightly_history_dates=sorted(done),highlightly_history_offsets=cursors,highlightly_updated_at=now.isoformat(),note="Highlightly ve önceki kaynak arşivi. Yeterli geçmiş veri yoksa tahmin gösterilmez.")
path.write_text(json.dumps(old,ensure_ascii=False,indent=2)+"\n")
print(json.dumps({"requests":calls,"records":seen,"finals":len(finals),"predictions":sum(bool(g.get("prediction_at")) for g in idx.values()),"states":sorted(set(str(g.get("state")) for g in idx.values()))}))
