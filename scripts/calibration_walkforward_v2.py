"""Leakage-controlled two-season Poisson calibration research. No production writes."""
import csv, io, json, math, urllib.request
from collections import defaultdict
from datetime import date, datetime, timezone
from itertools import groupby
from pathlib import Path

LEAGUES=("E0","E1","D1","SP1","I1","F1","N1","P1","T1")
SEASONS=("2526","2627")
MARKETS=("1.5 Üst","2.5 Üst","KG Var")

def load():
    rows={}
    sources=[]
    for league in LEAGUES:
        for season in SEASONS:
            url=f"https://www.football-data.co.uk/mmz4281/{season}/{league}.csv"
            try:
                with urllib.request.urlopen(url,timeout=25) as response:
                    data=response.read().decode("utf-8-sig")
                count=0
                for r in csv.DictReader(io.StringIO(data)):
                    try:
                        d=datetime.strptime(r["Date"],"%d/%m/%Y").date()
                        h,a=r["HomeTeam"].strip(),r["AwayTeam"].strip()
                        hg,ag=int(r["FTHG"]),int(r["FTAG"])
                        if not h or not a or h==a or min(hg,ag)<0 or d>=datetime.now(timezone.utc).date():continue
                        key=(league,d,h,a)
                        score=(hg,ag)
                        if key in rows and rows[key]!=score:raise RuntimeError(f"conflicting score {key}")
                        rows[key]=score
                        count+=1
                    except (ValueError,TypeError,KeyError,AttributeError):continue
                sources.append(dict(league=league,season=season,rows=count,url=url))
            except (OSError,UnicodeError) as exc:
                sources.append(dict(league=league,season=season,error=str(exc),url=url))
    return sorted([(d,l,h,a,*s) for (l,d,h,a),s in rows.items()]),sources

def strengths(history,team,venue):
    games=history.get(team,[])
    chosen=[(gf,ga) for v,gf,ga in games if v==venue][-10:]
    if len(chosen)<10:chosen=[(gf,ga) for v,gf,ga in games][-10:]
    if len(chosen)<10:return None
    return tuple(sum(x[i] for x in chosen)/10 for i in (0,1))

def predict(history,h,a):
    x,y=strengths(history,h,"h"),strengths(history,a,"a")
    if x is None or y is None:return None
    lh,la=(x[0]+y[1])/2,(y[0]+x[1])/2
    lam=lh+la
    return (1-math.exp(-lam)*(1+lam),1-math.exp(-lam)*(1+lam+lam*lam/2),(1-math.exp(-lh))*(1-math.exp(-la)))

def dixon_coles(history, h, a, rho=-0.13):
    x, y = strengths(history, h, "h"), strengths(history, a, "a")
    if x is None or y is None:
        return None
    lh, la = (x[0]+y[1])/2, (y[0]+x[1])/2
    # Exact low-score correction; no truncated score grid.
    if min(1-lh*la*rho,1+lh*rho,1+la*rho,1-rho)<0:
        rho=0.0
    p15,p25,btts=predict(history,h,a)
    delta=-rho*lh*la*math.exp(-lh-la)
    return (p15+delta,p25,btts+delta)

def walk(rows):
    history=defaultdict(lambda:defaultdict(list))
    forecasts=[]
    for d,batch in groupby(sorted(rows),key=lambda r:r[0]):
        batch=list(batch)
        for _,l,h,a,hg,ag in batch:
            p=predict(history[l],h,a)
            dc=dixon_coles(history[l],h,a)
            if p is not None and dc is not None:forecasts.append((d,l,p,dc,(int(hg+ag>=2),int(hg+ag>=3),int(hg>0 and ag>0))))
        for _,l,h,a,hg,ag in batch:
            history[l][h].append(("h",hg,ag))
            history[l][a].append(("a",ag,hg))
    return forecasts

def logit(p):
    p=min(.99999,max(.00001,p))
    return math.log(p/(1-p))

def sigmoid(z):return 1/(1+math.exp(-max(-40,min(40,z))))

def platt(pairs):
    a,b=0.,1.
    xy=[(logit(p),y) for p,y in pairs]
    for _ in range(700):
        e=[(sigmoid(a+b*x)-y,x) for x,y in xy]
        a-=.04*(sum(v for v,x in e)/len(e)+.01*a)
        b-=.04*(sum(v*x for v,x in e)/len(e)+.01*(b-1))
    return lambda p:sigmoid(a+b*logit(p)),[a,b]

def isotonic(pairs):
    grouped=[]
    for p,g in groupby(sorted(pairs),key=lambda r:r[0]):
        g=list(g);grouped.append([p,p,sum(y for _,y in g),len(g)])
    blocks=[]
    for item in grouped:
        blocks.append(item)
        while len(blocks)>1 and blocks[-2][2]/blocks[-2][3]>blocks[-1][2]/blocks[-1][3]:
            a,b=blocks[-2:];blocks[-2:]=[[a[0],b[1],a[2]+b[2],a[3]+b[3]]]
    def apply(p):
        for lo,hi,s,n in blocks:
            if p<=hi:return s/n
        return blocks[-1][2]/blocks[-1][3]
    return apply,blocks

def metrics(pairs):
    n=len(pairs)
    if not n:return None
    bins=defaultdict(list)
    for p,y in pairs:bins[min(9,int(p*10))].append((p,y))
    return dict(n=n,brier=sum((p-y)**2 for p,y in pairs)/n,logLoss=-sum(y*math.log(max(1e-6,p))+(1-y)*math.log(max(1e-6,1-p)) for p,y in pairs)/n,ece=sum(abs(sum(p-y for p,y in b)) for b in bins.values())/n,accuracy=sum((p>=.5)==bool(y) for p,y in pairs)/n)

def evaluate(rows):
    f=walk(rows)
    days=sorted({r[0] for r in f})
    result=dict(mode="historical_research_only",productionApproved=False,forecasts=len(f),markets={})
    if len(days)<10:return dict(result,status="insufficient_days")
    cut1,cut2,cut3=[days[int(len(days)*q)] for q in (.5,.65,.8)]
    cal=[r for r in f if cut1<=r[0]<cut2]
    val=[r for r in f if cut2<=r[0]<cut3]
    test=[r for r in f if r[0]>=cut3]
    result.update(calibrationFrom=str(cut1),validationFrom=str(cut2),testFrom=str(cut3),calibrationN=len(cal),validationN=len(val),testN=len(test))
    if len(cal)<200 or len(val)<100 or len(test)<100:return dict(result,status="insufficient_samples")
    for i,m in enumerate(MARKETS):
        c=[(r[2][i],r[4][i]) for r in cal]
        if len({y for _,y in c})<2:continue
        pf,pp=platt(c); inf,ip=isotonic(c)
        def pairs(rows,name):
            return [((r[3][i] if name=="dixon_coles" else pf(r[2][i]) if name=="platt" else inf(r[2][i]) if name=="isotonic" else r[2][i]),r[4][i]) for r in rows]
        names=("poisson","dixon_coles","platt","isotonic")
        vs={n:metrics(pairs(val,n)) for n in names}
        best=min(names,key=lambda n:vs[n]["brier"])
        ts={n:metrics(pairs(test,n)) for n in names}
        result["markets"][m]=dict(selected=best,validation=vs,test=ts,parameters={"platt":pp,"isotonic":ip,"dixon_coles_rho":-0.13},improved=ts[best]["brier"]<ts["poisson"]["brier"])
    return dict(result,status="evaluated")

if __name__=="__main__":
    rows,sources=load()
    report=evaluate(rows)
    report.update(sources=sources,sourceCoverageComplete=all(s.get("rows",0)>0 for s in sources))
    print(json.dumps(report,ensure_ascii=False,indent=2))
    if report["status"]!="evaluated" or not report["sourceCoverageComplete"]:raise SystemExit(1)
    Path("calibration_walkforward_report.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
