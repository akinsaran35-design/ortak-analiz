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
    g["fixture_observed_at"]=datetime.now(ZoneInfo("UTC")).isoformat()
    idx[eid]=g
    seen+=1
# Older normal-time finals can be migrated without API calls; overtime requires evidence.
for g in idx.values():
    if g.get("state")=="Finished" and type(g.get("actual")) is int and type(g.get("hs")) is int and type(g.get("as")) is int:
        g.update(regulation_actual=g["actual"],regulation_hs=g["hs"],regulation_as=g["as"])
today=now.date()
# During repeated runs within the same hour, prioritize missing team history.
last_refresh=old.get("highlightly_fixture_refresh_at")
try:
    fresh=bool(last_refresh and 0<=(now-datetime.fromisoformat(last_refresh)).total_seconds()<3600)
except (ValueError,TypeError):
    fresh=False
days=[] if fresh else [(today+timedelta(days=i)).isoformat() for i in (0,1,-1)]
if not fresh:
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
    if complete and day==today.isoformat():
        old["highlightly_fixture_refresh_at"]=now.isoformat()
    if complete and historical:
        done.add(day)
        cursors.pop(day,None)
    if not complete: break
# Target the closest-to-complete upcoming matches rather than random teams.
from collections import Counter
counts=Counter()
for x in idx.values():
    if type(x.get("regulation_actual")) is int and x.get("state") in ("Finished","Finished after over time") and x["date"]<today.isoformat():
        for tid in (x["home_id"],x["away_id"]): counts[(x["league_id"],tid)]+=1
targets=[g for g in idx.values() if g.get("state") in ("Not started","Not Started","Scheduled") and g["date"] in (today.isoformat(),(today+timedelta(days=1)).isoformat()) and g.get("prediction") is None]
targets=[g for g in targets if datetime.fromisoformat(g["date"]+"T"+g["time"]).replace(tzinfo=now.tzinfo)>datetime.now(now.tzinfo)]
targets.sort(key=lambda g:(g["date"]!=today.isoformat(),sum(max(0,5-counts[(g["league_id"],t)]) for t in (g["home_id"],g["away_id"])),g["time"],g["highlightly_id"]))
# Bulk league-season history first; resume pagination across runs.
league_offsets=old.get("highlightly_league_offsets",{})
league_done=set(old.get("highlightly_league_done",[]))
league_rank=Counter(g["league_id"] for g in targets if any(counts[(g["league_id"],t)]<5 for t in (g["home_id"],g["away_id"])))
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
targets.sort(key=lambda g:(g["date"]!=today.isoformat(),sum(max(0,5-counts[(g["league_id"],t)]) for t in (g["home_id"],g["away_id"])),g["time"],g["highlightly_id"]))
attempted=set()
for g in targets:
    if stopped or calls>=budget: break
    for tid in (g["home_id"],g["away_id"]):
        if stopped or calls>=budget: break
        if counts[(g["league_id"],tid)]>=5 or (g["league_id"],tid) in attempted: continue
        attempted.add((g["league_id"],tid))
        for role in ("homeTeamId","awayTeamId"):
            if stopped or calls>=budget: break
            try:
                doc=request({role:tid,"leagueId":g["league_id"],"limit":40})
                data=doc.get("data",[])
                if not isinstance(data,list): continue
                for e in data:
                    if str((e.get("league") or {}).get("id"))!=str(g["league_id"]): continue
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
# Import independently verified GlobalScoreX history only for explicitly matched leagues.
# Exact normalized team names must map to a single ID within that league.
import unicodedata
def norm_name(v):
    return "".join(c for c in unicodedata.normalize("NFKD",v.casefold()) if c.isalnum() and not unicodedata.combining(c))
sidecar=Path("basketball-globalscorex-history.json")
extra_count=0
if sidecar.exists():
    try:
        # Match league names only when both teams resolve uniquely in that league.
        # Explicit aliases are restricted to known equivalent competitions.
        aliases={"LNB Pro A":"FR LNB","Liga ACB":"ES ACB","NBA":"US NBA","NBA G League":"US NBA G League","Turkish Basketball Super League":"TR Super Ligi","Basketbol Super Ligi":"TR Super Ligi","Basketball Bundesliga":"DE BBL","Lega Basket Serie A":"IT Lega A"}
        league_names={}
        names={}
        for g in idx.values():
            league_names.setdefault(norm_name(g["league"]),set()).add(g["league_id"])
            label=re.sub(r"^[A-Z]{2} ","",g["league"])
            league_names.setdefault(norm_name(label),set()).add(g["league_id"])
            for role in ("home","away"):
                names.setdefault((g["league_id"],norm_name(g[role])),set()).add(g[role+"_id"])
        existing={(g["league_id"],frozenset((g["home_id"],g["away_id"])),g["date"]) for g in finals}
        for x in json.loads(sidecar.read_text())["rows"]:
            source_league=x["league"]
            if re.fullmatch(r"NBA 20\d\d-\d\d",source_league):
                source_league="NBA"
            source_league={"BSL":"TR Super Ligi","BBL":"DE BBL","Lega A":"IT Lega A","B.League":"JP B League","CBA":"CN CBA","Greek Basket League":"GR Basket League","NBL":"Australian NBL"}.get(source_league,source_league)
            candidates=league_names.get(norm_name(aliases.get(source_league,source_league)),set())
            matched=[]
            for lid in candidates:
                h=names.get((lid,norm_name(x["home"])),set())
                a=names.get((lid,norm_name(x["away"])),set())
                if len(h)==1 and len(a)==1 and h!=a: matched.append((lid,h,a))
            if len(matched)!=1: continue
            lid,h,a=matched[0]
            hi,ai=next(iter(h)),next(iter(a))
            ts=datetime.fromisoformat(x["start"]).astimezone(now.tzinfo)
            day=ts.date().isoformat()
            if day>=today.isoformat(): continue
            # Reject adjacent-date collisions too, to avoid cross-provider timezone duplicates.
            if any((lid,frozenset((hi,ai)),(ts.date()+timedelta(days=k)).isoformat()) in existing for k in (-1,0,1)): continue
            hs,as_=x["regulation_hs"],x["regulation_as"]
            if type(hs) is not int or type(as_) is not int or not (0<=hs<=300 and 0<=as_<=300): continue
            if sum(x["home_quarters"])!=hs or sum(x["away_quarters"])!=as_ or hs+as_!=x["regulation_actual"]: continue
            finals.append(dict(date=day,time=ts.strftime("%H:%M"),league_id=lid,home_id=hi,away_id=ai,regulation_hs=hs,regulation_as=as_,regulation_actual=hs+as_,source=x["source_url"]))
            existing.add((lid,frozenset((hi,ai)),day))
            extra_count+=1
    except (OSError,ValueError,KeyError,TypeError) as exc:
        print("GlobalScoreX import stopped:",type(exc).__name__)
print("GLOBALSCOREX_HISTORY_IMPORTED",extra_count)
from collections import defaultdict
by_team=defaultdict(list)
by_pair=defaultdict(list)
for x in finals:
    if x["date"]>=today.isoformat(): continue
    for tid in (x["home_id"],x["away_id"]): by_team[(x["league_id"],tid)].append(x)
    by_pair[(x["league_id"],frozenset((x["home_id"],x["away_id"])))].append(x)
for bucket in (by_team,by_pair):
    for v in bucket.values(): v.sort(key=lambda x:(x["date"],x["time"]),reverse=True)
frozen=[]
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
    h2h10=by_pair[(g["league_id"],frozenset((g["home_id"],g["away_id"])))][:10]
    h2h=h2h10[:5]
    if n<5 and not ((n>=3 and len(h2h10)>=3) or (n>=2 and len(h2h10)>=5)): continue
    if tip<=datetime.now(now.tzinfo): continue
    base=mean(mean(x["regulation_actual"] for x in p) for p in histories)
    def blend(pair):
        weight=.2*min(1,len(pair)/5) if len(pair)>=3 else 0
        return (1-weight)*base+weight*mean(x["regulation_actual"] for x in pair) if weight else base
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
        weight=.2*min(1,len(h2h10)/5)
        raw_home=(1-weight)*raw_home+weight*mean(p[0] for p in pp)
        raw_away=(1-weight)*raw_away+weight*mean(p[1] for p in pp)
    if raw_home+raw_away>0:
        home_expected=round(round(expected,1)*raw_home/(raw_home+raw_away),1)
        g.update(expected_home=home_expected,expected_away=round(round(expected,1)-home_expected,1))
    n=min(map(len,histories))
    g["data_sufficiency"]="high" if n==10 and len(h2h)==5 else "medium" if n>=7 else "low"
    g.update(prediction=round(expected,1),arithmetic=round(base,2),h2h_n=len(h2h10),prediction_at=stamped.isoformat(),prediction_scope="regulation",model="highlightly-regulation-same-league-team-h2h-v2")
    # Freeze only newly generated, freshly observed, future fixtures.
    observed=g.get("fixture_observed_at")
    if observed and datetime.fromisoformat(observed)>=now:
        snapshot=dict(g)
        snapshot["prediction_at"]=stamped.astimezone(ZoneInfo("UTC")).isoformat()
        snapshot["kickoff_utc"]=tip.astimezone(ZoneInfo("UTC")).isoformat()
        snapshot["history_inputs"]={"home":histories[0],"away":histories[1],"h2h":h2h10}
        snapshot["fixture_source"]="https://highlightly.net/"
        snapshot["verification"]="single_provider"
        frozen.append(snapshot)
    g["model_comparison"]={"scope":"regulation","at":stamped.isoformat(),"h2h5":round(expected5,1),"h2h10":round(expected10,1),"baseline":round(base,1),"h2h_available":len(h2h10),"home_n":len(histories[0]),"away_n":len(histories[1])}
old.update(rows=sorted(other+list(idx.values()),key=lambda x:(x["date"],x["time"],x["home"])),highlightly_history_dates=sorted(done),highlightly_history_offsets=cursors,highlightly_updated_at=now.isoformat() if seen else old.get('highlightly_updated_at'),note="Highlightly ve önceki kaynak arşivi. Yeterli geçmiş veri yoksa tahmin gösterilmez.")
path.write_text(json.dumps(old,ensure_ascii=False,indent=2)+"\n")
print(json.dumps({"requests":calls,"records":seen,"finals":len(finals),"predictions":sum(bool(g.get("prediction_at")) for g in idx.values()),"states":sorted(set(str(g.get("state")) for g in idx.values()))}))

# Append-only dated batches; never replace an existing prediction file.
if frozen:
    folder=Path("basketball-predictions") / today.isoformat()
    folder.mkdir(parents=True,exist_ok=True)
    stamp=datetime.now(ZoneInfo("UTC"))
    with (folder/(stamp.strftime("%Y%m%dT%H%M%S%fZ")+".json")).open("x",encoding="utf-8") as f:
        json.dump({"recorded_at_utc":stamp.isoformat(),"rows":frozen},f,ensure_ascii=False,indent=2)
        f.write("\n")
