"""Read-only corner/yellow-card count model experiment; no production picks."""
import csv,io,json,math
from collections import defaultdict
from datetime import datetime,date
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from results_source_pilot import read,TR
from nine_league_results_pilot import SOURCES

MARKETS={
    "corners_over95":("HC","AC",10),
    "corners_home_over45":("HC",None,5),
    "corners_away_over45":("AC",None,5),
    "yellow_total_over45":("HY","AY",5),
    "home_yellow_under25":("HY",None,3),
    "away_yellow_under25":("AY",None,3),
}
SEASONS=("2425","2526","2627")
TEST_START=date(2025,7,1)

def number(value,limit):
    s=str(value or "").strip()
    if not s.isascii() or not s.isdigit():return None
    n=int(s)
    return n if 0<=n<=limit else None

def parse(raw,season,market):
    a,b,threshold=MARKETS[market]
    reader=csv.DictReader(io.StringIO(raw.decode("utf-8-sig")))
    required={"Date","HomeTeam","AwayTeam","FTHG","FTAG",a}|({b} if b else set())
    if not required.issubset(reader.fieldnames or []):return [],{"missingColumns":sorted(required-set(reader.fieldnames or []))}
    start=date(2000+int(season[:2]),7,1);end=date(start.year+1,7,1)
    out={};duplicates=set();rejected=0
    for r in reader:
        day=None
        for fmt in ("%d/%m/%Y","%d/%m/%y"):
            try:day=datetime.strptime(r.get("Date",""),fmt).date();break
            except (ValueError,TypeError):pass
        h=(r.get("HomeTeam") or "").strip();v=(r.get("AwayTeam") or "").strip()
        lim=30 if market.startswith("corners") else 15
        x=number(r.get(a),lim);y=number(r.get(b),lim) if b else 0
        if not day or not start<=day<end or not h or not v or h==v or x is None or y is None or any(number(r.get(k),30) is None for k in ("FTHG","FTAG")):
            rejected+=1;continue
        k=(day,h,v)
        if k in out:duplicates.add(k)
        out[k]=(day,h,v,x+y)
    return [v for k,v in out.items() if k not in duplicates],{"invalidRows":rejected,"duplicateFixtures":len(duplicates)}

class Stats:
    def __init__(self):self.n=0;self.total=0;self.squares=0
    def add(self,x):self.n+=1;self.total+=x;self.squares+=x*x
    def mean(self):return self.total/self.n if self.n else 0
    def variance(self):return max(0,self.squares/self.n-self.mean()**2) if self.n else 0

def tail(mean,threshold,dispersion=0):
    if mean<=0:return 0.0
    if dispersion>1e-8:
        shape=1/dispersion;p=shape/(shape+mean);mass=p**shape
        step=lambda k,v:v*(shape+k-1)/k*(1-p)
    else:
        mass=math.exp(-mean);step=lambda k,v:v*mean/k
    cdf=mass
    for k in range(1,threshold):mass=step(k,mass);cdf+=mass
    return min(1,max(0,1-cdf))

def experiment(rows,market,test_start=TEST_START,test_end=date(2026,7,1)):
    # All same-day forecasts precede every same-day update. League and team data isolated by caller.
    threshold=MARKETS[market][2];under=market.endswith("_under25")
    league=Stats();home=defaultdict(Stats);away=defaultdict(Stats);byday=defaultdict(list)
    for day,h,a,x in rows:byday[day].append((h,a,x))
    names=("league_poisson","team_poisson","team_negative_binomial")
    sums={name:{"brier":0.0,"logLoss":0.0,"correct":0} for name in names}
    tested=0;positives=0
    for day,batch in sorted(byday.items()):
        if day>=test_end:break
        if test_start<=day<test_end and league.n>=80:
            mean=league.mean();alpha=max(0,(league.variance()-mean)/(mean*mean)) if mean else 0
            for h,a,x in batch:
                hs,vs=home[h],away[a]
                # Shrink each venue-specific team's target-count history toward league mean (10 fixtures).
                estimate=((hs.total+10*mean)/(hs.n+10)+(vs.total+10*mean)/(vs.n+10))/2
                y=int(x<threshold) if under else int(x>=threshold)
                tested+=1;positives+=y
                ps=(tail(mean,threshold),tail(estimate,threshold),tail(estimate,threshold,alpha))
                for name,p in zip(names,ps):
                    if under:p=1-p
                    m=sums[name];m["brier"]+=(p-y)**2
                    z=min(1-1e-12,max(1e-12,p));m["logLoss"]-=y*math.log(z)+(1-y)*math.log1p(-z)
                    m["correct"]+=int((p>=.5)==bool(y))
        for h,a,x in batch:league.add(x);home[h].add(x);away[a].add(x)
    return {"tested":tested,"positive":positives,"models":{name:{**m,"brier":m["brier"]/tested if tested else None,"logLoss":m["logLoss"]/tested if tested else None,"accuracy":m["correct"]/tested if tested else None} for name,m in sums.items()}}

def run(reader=read):
    tasks=[(code,source[0],s) for code,source in SOURCES.items() for s in SEASONS]
    def fetch(task):
        code,src,s=task;url=f"https://football-data.co.uk/mmz4281/{s}/{src}.csv"
        try:return code,s,url,reader(url),None
        except (OSError,ValueError,TypeError) as exc:return code,s,url,None,type(exc).__name__
    with ThreadPoolExecutor(max_workers=6) as pool:files=list(pool.map(fetch,tasks))
    now=datetime.now(TR)
    report={"updatedAt":now.isoformat(),"version":"1.1","mode":"historical_corner_card_research_only","productionEnabled":False,"independentResultVerification":False,"testStart":str(TEST_START),"seasons":list(SEASONS),"leagues":{},"sources":[]}
    for code,s,url,raw,error in files:report["sources"].append(dict(league=code,season=s,url=url,error=error))
    for code in SOURCES:
        report["leagues"][code]={}
        for market in MARKETS:
            rows=[];quality={}
            for c,s,url,raw,error in files:
                if c!=code:continue
                if error:quality[s]={"error":error};continue
                try:parsed,detail=parse(raw,s,market)
                except (ValueError,TypeError,UnicodeError,csv.Error):parsed,detail=[],{"error":"schema"}
                quality[s]=dict(detail,usable=len(parsed));rows.extend(parsed)
            result=experiment(rows,market)
            current=experiment(rows,market,date(2026,7,1),min(now.date(),date(2027,7,1)))
            report["leagues"][code][market]=dict(result,quality=quality,currentSeason=current)
    return report

if __name__=="__main__":
    report=run()
    Path("corner_card_research.json").write_text(json.dumps(report,indent=2)+"\n",encoding="utf-8")
    for market in MARKETS:
        pairs=[v[market] for v in report["leagues"].values() if v[market]["tested"]]
        n=sum(v["tested"] for v in pairs)
        brier={k:sum(v["tested"]*v["models"][k]["brier"] for v in pairs)/n for k in ("league_poisson","team_poisson","team_negative_binomial")} if n else {}
        print("CORNER_CARD_RESEARCH "+json.dumps(dict(market=market,tested=n,leagues=len(pairs),brier=brier,productionEnabled=False)))
    if not any(v[m]["tested"] for v in report["leagues"].values() for m in MARKETS):raise SystemExit("No usable held-out observations")
