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
    root=page(SEED); cutoff=datetime.fromisoformat(event(root)["startDate"])
    rows=[]; errors=[]
    for url,score in list(links(root).items())[:16]:
        try: rows.append(record(url,score,cutoff))
        except Exception as exc: errors.append({"url":url,"error":str(exc)})
        time.sleep(1)
    assert any(r["source_id"]=="455168" and r["regulation_hs"]==101 and r["regulation_as"]==83 for r in rows)
    OUT.write_text(json.dumps({"updated_at":datetime.now(timezone.utc).isoformat(),"seed":SEED,"rows":rows,"errors":errors},ensure_ascii=False,indent=2)+"\n")
    print("VERIFIED_HISTORY",len(rows),"REJECTED",len(errors))
if __name__=="__main__":main()
