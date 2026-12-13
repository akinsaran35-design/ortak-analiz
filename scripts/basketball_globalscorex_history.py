"""Collect verified regulation history from a bounded GlobalScoreX sample.
Research sidecar only: no changes to frozen production predictions.
"""
import json,re,time,urllib.request
from pathlib import Path
from datetime import datetime,timezone
from urllib.parse import urljoin,urlparse
from bs4 import BeautifulSoup

BASE="https://www.globalscorex.com"
SEED=BASE+"/basketball/game/518239/jl-bourg-vs-dijon-2026-12-05"
OUT=Path("basketball-globalscorex-history.json")
def page(url):
    if urlparse(url).hostname!="www.globalscorex.com": raise ValueError("unexpected host")
    with urllib.request.urlopen(urllib.request.Request(url,headers={"User-Agent":"OrtakAnaliz source validation/1.0"}),timeout=20) as r:
        return BeautifulSoup(r.read(),"html.parser")
def links(root):
    out={}
    for a in root.select("a[href]"):
        u=urljoin(BASE,a["href"])
        if urlparse(u).hostname=="www.globalscorex.com" and re.search(r"/basketball/game/\d+/",u) and re.fullmatch(r"\s*\d+\s*[-–]\s*\d+\s*",a.get_text(" ",strip=True)):
            out[u]=a.get_text(" ",strip=True)
    return out
def event(root):
    for script in root.select('script[type="application/ld+json"]'):
        try: doc=json.loads(script.get_text())
        except ValueError: continue
        for x in doc if isinstance(doc,list) else [doc]:
            if isinstance(x,dict) and x.get("@type")=="SportsEvent" and x.get("sport")=="Basketball": return x
    raise ValueError("no event")
def quarters(root):
    for node in root.find_all(string=re.compile(r"^\s*Q1\s*$")):
        header=node.parent.parent
        labels=[x.get_text(" ",strip=True) for x in header.find_all("span",recursive=False)]
        if not all(k in labels for k in ("Team","Q1","Q2","Q3","Q4","Total")): continue
        rows={}
        for row in header.find_next_siblings("div"):
            cells=[x.get_text(" ",strip=True) for x in row.find_all("span",recursive=False)]
            if len(cells)!=len(labels): continue
            q=[cells[labels.index(k)] for k in ("Q1","Q2","Q3","Q4")]
            total=cells[labels.index("Total")]
            if not all(v.isdigit() for v in q+[total]): continue
            pts=list(map(int,q)); full=int(total)
            if sum(pts)>full or full>300: continue
            rows[cells[labels.index("Team")]]={"quarters":pts,"regulation":sum(pts),"full":full}
        if len(rows)==2:return rows
    raise ValueError("quarter rows absent")
def record(url,score,cutoff):
    root=page(url); e=event(root); q=quarters(root)
    if not e.get("description","").startswith("Full time:"): raise ValueError("not verified final")
    start=datetime.fromisoformat(e["startDate"])
    if start>=cutoff: raise ValueError("not historical")
    h,a=e["homeTeam"],e["awayTeam"]
    hp,ap=q[h["name"]],q[a["name"]]
    expected=list(map(int,re.findall(r"\d+",score)))
    if [hp["full"],ap["full"]]!=expected: raise ValueError("score mismatch")
    if hp["full"]==ap["full"]: raise ValueError("tied final")
    if (hp["full"]!=hp["regulation"] or ap["full"]!=ap["regulation"]) and hp["regulation"]!=ap["regulation"]: raise ValueError("invalid overtime")
    return {"source":"GlobalScoreX","source_url":url,"source_id":re.search(r"/game/(\d+)",url).group(1),"start":start.isoformat(),"league":e["organizer"]["name"],"home":h["name"],"away":a["name"],"home_source":h["url"],"away_source":a["url"],"hs":hp["full"],"as":ap["full"],"regulation_hs":hp["regulation"],"regulation_as":ap["regulation"],"regulation_actual":hp["regulation"]+ap["regulation"],"home_quarters":hp["quarters"],"away_quarters":ap["quarters"]}
def main():
    from collections import deque
    from datetime import timedelta
    cutoff=datetime.now(timezone.utc)
    old=json.loads(OUT.read_text()) if OUT.exists() else {}
    saved={str(x["source_id"]):x for x in old.get("rows",[])}
    queue=deque(old.get("pending",[]))
    visited=set(old.get("visited",[]))
    errors=[]
    def discover(root):
        for a in root.select("a[href]"):
            u=urljoin(BASE,a["href"])
            if urlparse(u).hostname!="www.globalscorex.com": continue
            if re.fullmatch(r"/basketball/(?:league|team)/[^?#]+",urlparse(u).path):
                queue.append([u,None])
        for u,score in reversed(list(links(root).items())): queue.appendleft([u,score])
    for u in (BASE+"/basketball",SEED):
        try: discover(page(u))
        except Exception as exc: errors.append({"url":u,"error":str(exc)})
    # Keep score-bearing match links ahead of directory discovery.
    # Deduplicate before spending requests, and cap total wall time.
    queue=deque(sorted(dict((x[0],x) for x in queue if x[0] not in visited).values(),key=lambda x: x[1] is None))
    # Prioritize teams of upcoming fixtures without predictions, using exact slug tokens.
    from zoneinfo import ZoneInfo
    import unicodedata
    def slug(v):
        v=unicodedata.normalize("NFKD",v.casefold())
        return "-".join(re.findall(r"[a-z0-9]+","".join(c for c in v if not unicodedata.combining(c))))
    local=cutoff.astimezone(ZoneInfo("Europe/Istanbul"))
    archive=json.loads(Path("basketbol-arsiv.json").read_text())["rows"]
    targets=set()
    for g in archive:
        if g.get("prediction") is not None or g.get("state") not in ("Not started","Not Started","Scheduled"): continue
        if g.get("date") not in (local.date().isoformat(),(local.date()+timedelta(days=1)).isoformat()): continue
        if g["date"]+"T"+g["time"]<=local.strftime("%Y-%m-%dT%H:%M"): continue
        targets.update(slug(g[k]) for k in ("home","away"))
    def priority(item):
        url,score=item
        tail=urlparse(url).path.rsplit("/",1)[-1]
        if score:
            tail=re.sub(r"-\d{4}-\d{2}-\d{2}$","",tail)
            teams=tail.split("-vs-")
            return 0 if any(t in targets for t in teams) else 2
        return 1 if tail in targets else 3
    queue=deque(sorted(queue,key=priority))
    print("UPCOMING_TARGET_TEAMS",len(targets),"TARGET_LINKS",sum(priority(x)<2 for x in queue))
    attempts=0
    deadline=time.monotonic()+480
    while queue and attempts<180 and time.monotonic()<deadline:
        url,score=queue.popleft()
        if url in visited: continue
        if score and re.search(r"/game/(\d+)",url).group(1) in saved: continue
        attempts+=1
        try:
            if score:
                x=record(url,score,cutoff)
                saved[x["source_id"]]=x
            else:
                discover(page(url))
            visited.add(url)
        except Exception as exc:
            errors.append({"url":url,"error":str(exc)})
        time.sleep(1)
    pending=list(dict((x[0],x) for x in queue if x[0] not in visited).values())
    OUT.write_text(json.dumps({"updated_at":cutoff.isoformat(),"rows":list(saved.values()),"errors":errors,"pending":pending,"visited":sorted(visited)},ensure_ascii=False,indent=2)+"\n")
    print("VERIFIED_HISTORY",len(saved),"LEAGUES",sorted({x["league"] for x in saved.values()}),"PENDING",len(pending),"REJECTED",len(errors))
if __name__=="__main__":main()
