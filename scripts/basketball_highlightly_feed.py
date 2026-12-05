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
stopped=False
# Conservative shared budget for this workflow; external calls are not counted.
budget_day=datetime.now(ZoneInfo('UTC')).date().isoformat()
quota=old.get('highlightly_quota',{})
used=int(quota.get('used',0)) if quota.get('day')==budget_day else 0
# Existing usage before the ledger was introduced is unknown: start on next UTC day.
if not quota: used=90
# Reconcile the conservative ledger exactly once with the verified provider probe.
verified=old.get("highlightly_dec05_probe",{})
if budget_day=="2026-12-05" and not old.get("highlightly_probe_reconciled") and verified.get("status")==200:
    limit=verified.get("limits",{}).get("x-ratelimit-requests-limit")
    remaining=verified.get("limits",{}).get("x-ratelimit-requests-remaining")
    if str(limit)=="100" and str(remaining).isdigit() and 0<=int(remaining)<=100:
        used=100-int(remaining)
        old["highlightly_probe_reconciled"]=True
budget=min(20,max(0,90-used))
# One-time controlled probe authorized after dashboard inspection, not a daily reset.
probe=(budget_day=="2026-12-05" and budget==0 and not old.get("highlightly_dec05_probe"))
if probe: budget=1

def request(params):
    global calls,stopped,budget
    if stopped or calls>=budget: raise RuntimeError("budget")
    calls+=1
    url="https://sports.highlightly.net/basketball/matches?"+urllib.parse.urlencode(params)
    req=urllib.request.Request(url,headers={"x-rapidapi-key":key})
    try:
        with urllib.request.urlopen(req,timeout=20) as response:
            limits={k:v for k,v in response.headers.items() if "ratelimit" in k.lower() or "rate-limit" in k.lower() or k.lower()=="retry-after"}
            if probe: old["highlightly_dec05_probe"]={"status":response.status,"limits":limits,"at":datetime.now(now.tzinfo).isoformat()}
            remaining=limits.get("x-ratelimit-requests-remaining")
            if str(remaining).isdigit(): budget=min(budget,calls+max(0,int(remaining)-10))
            print("Provider status:",response.status,"rate limits:",json.dumps(limits))
            return json.load(response)
    except urllib.error.HTTPError as exc:
        if exc.code==429: stopped=True
        if probe: old["highlightly_dec05_probe"]={"status":exc.code,"at":datetime.now(now.tzinfo).isoformat()}
        raise
def fetch(day,offset):
    return request({"date":day,"limit":100,"offset":offset})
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
    if g.get("state") in ("Finished","Finished after over time") and type(g.get("actual")) is int:
        g["period_scores"]={k:v for k,v in (state.get("score") or {}).items() if k in ("q1","q2","q3","q4","overTime") and isinstance(v,str)}
        if g["state"]=="Finished":
            g.update(regulation_actual=g["actual"],regulation_hs=g["hs"],regulation_as=g["as"])
        else:
            parts=[re.fullmatch(r"\s*(\d+)\s*-\s*(\d+)\s*",g["period_scores"].get(k,"")) for k in ("q1","q2","q3","q4")]
            if all(parts):
                h=sum(int(p.group(1)) for p in parts)
                a=sum(int(p.group(2)) for p in parts)
                if h==a and h<g["hs"] and a<g["as"]:
                    g.update(regulation_actual=h+a,regulation_hs=h,regulation_as=a)
            if "regulation_actual" not in g:
                ot=re.fullmatch(r"\s*(\d+)\s*-\s*(\d+)\s*",g["period_scores"].get("overTime",""))
                if ot:
                    h=g["hs"]-int(ot.group(1)); a=g["as"]-int(ot.group(2))
                    if h==a and h>0 and (h<g["hs"] or a<g["as"]):
                        g.update(regulation_actual=h+a,regulation_hs=h,regulation_as=a)
    idx[eid]=g
    seen+=1
# Older normal-time finals can be migrated without API calls; overtime requires evidence.
for g in idx.values():
    if g.get("state")=="Finished" and type(g.get("actual")) is int and type(g.get("hs")) is int and type(g.get("as")) is int:
        g.update(regulation_actual=g["actual"],regulation_hs=g["hs"],regulation_as=g["as"])
today=now.date()
days=[(today+timedelta(days=i)).isoformat() for i in (0,1,-1)]
days += [(today-timedelta(days=i)).isoformat() for i in range(2,181) if (today-timedelta(days=i)).isoformat() not in done][:10]
for day in days:
    historical=day<(today-timedelta(days=1)).isoformat()
    offset=max(0,int(cursors.get(day,0))) if historical else 0
    complete=False
    while calls<min(8 if historical else 14,budget) and not stopped:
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
# Target the closest-to-complete upcoming matches rather than random teams.
from collections import Counter
counts=Counter()
for x in idx.values():
    if type(x.get("regulation_actual")) is int and x.get("state") in ("Finished","Finished after over time") and x["date"]<today.isoformat():
        if x["date"] >= (today-timedelta(days=180)).isoformat(): by_league[x["league_id"]].append(x)
    for tid in (x["home_id"],x["away_id"]): counts[(x["league_id"],tid)]+=1
targets=[g for g in idx.values() if g.get("state") in ("Not started","Not Started","Scheduled") and g["date"] in (today.isoformat(),(today+timedelta(days=1)).isoformat()) and g.get("prediction") is None]
targets=[g for g in targets if datetime.fromisoformat(g["date"]+"T"+g["time"]).replace(tzinfo=now.tzinfo)>datetime.now(now.tzinfo)]
targets.sort(key=lambda g:(sum(max(0,10-counts[(g["league_id"],t)]) for t in (g["home_id"],g["away_id"])),g["date"],g["time"],g["highlightly_id"]))
# Bulk league-season history first; resume pagination across runs.
league_offsets=old.get("highlightly_league_offsets",{})
league_done=set(old.get("highlightly_league_done",[]))
league_rank=Counter(g["league_id"] for g in targets if any(counts[(g["league_id"],t)]<10 for t in (g["home_id"],g["away_id"])))
season= today.year
for lid,_ in sorted(league_rank.items(),key=lambda item:(int(league_offsets.get(f'{item[0]}:{season}',0))==0,-item[1],str(item[0]))):
    if stopped or calls>=max(0,budget-6): break
    token=f"{lid}:{season}"
    if token in league_done: continue
    offset=int(league_offsets.get(token,0))
    try:
        doc=request({"leagueId":lid,"season":season,"limit":100,"offset":offset})
        data=doc.get("data")
        if not isinstance(data,list): continue
        # Reject responses that appear to ignore the league filter.
        if any(str((e.get("league") or {}).get("id"))!=str(lid) for e in data): continue
        for e in data:
            if (e.get("state") or {}).get("description") not in ("Finished","Finished after over time"): continue
            try: ingest(e)
            except (KeyError,TypeError,ValueError): continue
        offset+=len(data)
        total=doc.get("pagination",{}).get("totalCount")
        if not data or (isinstance(total,int) and offset>=total):
            league_done.add(token)
            league_offsets.pop(token,None)
        else: league_offsets[token]=offset
    except (OSError,ValueError,RuntimeError) as exc:
        print("League history stopped:",type(exc).__name__)
        if stopped: break
old["highlightly_league_offsets"]=league_offsets
old["highlightly_league_done"]=sorted(league_done)
# Recount distinct provider records after bulk import.
counts.clear()
for x in idx.values():
    if type(x.get("regulation_actual")) is int and x.get("state") in ("Finished","Finished after over time") and x["date"]<today.isoformat():
        for tid in (x["home_id"],x["away_id"]): counts[(x["league_id"],tid)]+=1
targets.sort(key=lambda g:(sum(max(0,10-counts[(g["league_id"],t)]) for t in (g["home_id"],g["away_id"])),g["date"],g["time"],g["highlightly_id"]))
attempted=set()
for g in targets:
    if stopped or calls>=budget: break
    for tid in (g["home_id"],g["away_id"]):
        if stopped or calls>=budget: break
        if counts[(g["league_id"],tid)]>=10 or tid in attempted: continue
        attempted.add(tid)
        for role in ("homeTeamId","awayTeamId"):
            if stopped or calls>=budget: break
            try:
                doc=request({role:tid,"limit":40})
                data=doc.get("data",[])
                if not isinstance(data,list): continue
                for e in data:
                    if str((e.get("homeTeam") or {}).get("id"))!=str(tid) and str((e.get("awayTeam") or {}).get("id"))!=str(tid): continue
                    if (e.get("state") or {}).get("description") not in ("Finished","Finished after over time"): continue
                    try: ingest(e)
                    except (KeyError,TypeError,ValueError): continue
            except (OSError,ValueError,RuntimeError) as exc:
                print("Team history stopped:",type(exc).__name__)
                break
if probe and calls and not old.get("highlightly_dec05_probe"): old["highlightly_dec05_probe"]={"status":"network_error","at":datetime.now(now.tzinfo).isoformat()}
old["highlightly_quota"]={"day":budget_day,"used":90 if stopped else min(90,used+calls)}

finals=[g for g in idx.values() if type(g.get("regulation_actual")) is int and g.get("state") in ("Finished","Finished after over time")]
from collections import defaultdict
by_team=defaultdict(list)
by_pair=defaultdict(list)
by_league=defaultdict(list)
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
    n=min(map(len,histories))
    league=by_league[g["league_id"]]
    h2h10=by_pair[(g["league_id"],frozenset((g["home_id"],g["away_id"])))][:10]
    h2h=h2h10[:5]
    if n<5 and not (n>=2 and len(league)>=20 and (n>=3 or len(h2h10)>=5)): continue
    if tip<=datetime.now(now.tzinfo): continue
    base=mean(mean(x["regulation_actual"] for x in p) for p in histories)
    league_avg=mean(x["regulation_actual"] for x in league) if len(league)>=20 else None
    def blend(pair):
        components=[(base,.5 if n>=5 else .35)]
        if len(pair)>=3: components.append((mean(x["regulation_actual"] for x in pair),.3*min(1,len(pair)/5)))
        if league_avg is not None: components.append((league_avg,.2 if n>=5 else .35))
        return sum(v*w for v,w in components)/sum(w for v,w in components)
    expected5=blend(h2h)
    expected10=blend(h2h10)
    expected=expected10
    stamped=datetime.now(now.tzinfo)
    if stamped>=tip: continue
    # Estimate scoring shares from each team's scoring and opponent's conceded points.
    def points_for_against(matches, tid):
        return [(x["regulation_hs"],x["regulation_as"]) if x["home_id"]==tid else (x["regulation_as"],x["regulation_hs"]) for x in matches]
    hp=points_for_against(histories[0],g["home_id"])
    ap=points_for_against(histories[1],g["away_id"])
    raw_home=(mean(p[0] for p in hp)+mean(p[1] for p in ap))/2
    raw_away=(mean(p[0] for p in ap)+mean(p[1] for p in hp))/2
    if len(h2h10)>=3:
        pp=points_for_against(h2h10,g["home_id"])
        raw_home=.8*raw_home+.2*mean(p[0] for p in pp)
        raw_away=.8*raw_away+.2*mean(p[1] for p in pp)
    if raw_home+raw_away>0:
        home_expected=round(round(expected,1)*raw_home/(raw_home+raw_away),1)
        g.update(expected_home=home_expected,expected_away=round(round(expected,1)-home_expected,1))
    n=min(map(len,histories))
    g["data_sufficiency"]="high" if n==10 and len(h2h)==5 else "medium" if n>=7 else "low"
    g.update(prediction=round(expected,1),arithmetic=round(base,2),h2h_n=len(h2h10),league_n=len(league),league_average=round(league_avg,1) if league_avg is not None else None,prediction_at=stamped.isoformat(),prediction_scope="regulation",model="highlightly-regulation-league-h2h-v1")
    g["model_comparison"]={"scope":"regulation","at":stamped.isoformat(),"h2h5":round(expected5,1),"h2h10":round(expected10,1),"baseline":round(base,1),"h2h_available":len(h2h10),"home_n":len(histories[0]),"away_n":len(histories[1])}
old.update(rows=sorted(other+list(idx.values()),key=lambda x:(x["date"],x["time"],x["home"])),highlightly_history_dates=sorted(done),highlightly_history_offsets=cursors,highlightly_updated_at=now.isoformat() if seen else old.get('highlightly_updated_at'),note="Highlightly ve önceki kaynak arşivi. Yeterli geçmiş veri yoksa tahmin gösterilmez.")
path.write_text(json.dumps(old,ensure_ascii=False,indent=2)+"\n")
print(json.dumps({"requests":calls,"records":seen,"finals":len(finals),"predictions":sum(bool(g.get("prediction_at")) for g in idx.values()),"states":sorted(set(str(g.get("state")) for g in idx.values()))}))
