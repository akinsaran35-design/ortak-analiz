"""Exploratory calibration audit on prior-day corner/card count forecasts.

Fit a fixed probability-bin mapping on 2025/26 walk-forward predictions.
Evaluate raw and calibrated candidates on 2026/27, alongside historical
league prevalence. This is retrospective, not a prospective approval gate.
"""
import json,math,csv
from collections import defaultdict
from datetime import date,datetime
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from corner_card_walk_forward import MARKETS,SEASONS,Stats,parse,tail
from nine_league_results_pilot import SOURCES
from results_source_pilot import read,TR

START=date(2025,7,1)
SPLIT=date(2026,7,1)
MODELS=("league_poisson","team_poisson","team_negative_binomial")
def observations(rows,market,league_code,cutoff):
    threshold=MARKETS[market][2];under=market.endswith("_under25")
    league=Stats();homes=defaultdict(Stats);aways=defaultdict(Stats)
    days=defaultdict(list);positive=0
    for day,h,a,x in rows:
        if day<cutoff:days[day].append((h,a,x))
    out=[]
    for day,batch in sorted(days.items()):
        if day>=START and league.n>=80:
            mean=league.mean()
            alpha=max(0,(league.variance()-mean)/(mean*mean)) if mean else 0
            base=(positive+1)/(league.n+2)
            for h,a,x in batch:
                hs,vs=homes[h],aways[a]
                estimate=((hs.total+10*mean)/(hs.n+10)+(vs.total+10*mean)/(vs.n+10))/2
                p=[tail(mean,threshold),tail(estimate,threshold),tail(estimate,threshold,alpha)]
                if under:p=[1-v for v in p]
                y=int(x<threshold) if under else int(x>=threshold)
                out.append({"day":day,"league":league_code,"y":y,"base":base,**dict(zip(MODELS,p))})
        for h,a,x in batch:
            league.add(x);homes[h].add(x);aways[a].add(x)
            positive+=int(x<threshold) if under else int(x>=threshold)
    return out

def bin_index(p):return min(9,max(0,int(10*p)))
def fit(rows,model):
    bins=[{"n":0,"y":0,"p":0.0} for _ in range(10)]
    for r in rows:
        b=bins[bin_index(r[model])]
        b["n"]+=1;b["y"]+=r["y"];b["p"]+=r[model]
    # Fixed prior weight, no current-season optimization. Sparse bins remain unchanged.
    return bins
def calibrated(p,bins):
    b=bins[bin_index(p)]
    if b["n"]<30:return p
    return (b["y"]+100*p)/(b["n"]+100)
def metrics(rows,pred):
    n=len(rows)
    if not n:return {"tested":0,"brier":None,"logLoss":None,"accuracy":None,"ece":None,"bins":[]}
    brier=loss=correct=0
    bins=[{"n":0,"p":0.0,"y":0} for _ in range(10)]
    for r in rows:
        p=pred(r);y=r["y"];z=min(1-1e-12,max(1e-12,p))
        brier+=(p-y)**2;loss-=y*math.log(z)+(1-y)*math.log1p(-z)
        correct+=int((p>=.5)==bool(y))
        b=bins[bin_index(p)];b["n"]+=1;b["p"]+=p;b["y"]+=y
    reliability=[{"bin":i,"n":b["n"],"meanProbability":b["p"]/b["n"],"observedRate":b["y"]/b["n"]} for i,b in enumerate(bins) if b["n"]]
    ece=sum(b["n"]*abs(b["meanProbability"]-b["observedRate"]) for b in reliability)/n
    return {"tested":n,"brier":brier/n,"logLoss":loss/n,"accuracy":correct/n,"correct":correct,"incorrect":n-correct,"ece":ece,"bins":reliability}

def compare(rows):
    train=[r for r in rows if START<=r["day"]<SPLIT]
    test=[r for r in rows if r["day"]>=SPLIT]
    if len(train)<100 or not test:return {"status":"insufficient_data","calibrationRows":len(train),"testRows":len(test)}
    # Selection uses only the previous season, not current-season outcomes.
    chosen=min(MODELS,key=lambda m:metrics(train,lambda r:r[m])["brier"])
    bins=fit(train,chosen)
    scores={"league_prevalence":metrics(test,lambda r:r["base"]),"raw":metrics(test,lambda r:r[chosen]),"calibrated":metrics(test,lambda r:calibrated(r[chosen],bins))}
    return {"status":"research_only","calibrationRows":len(train),"testRows":len(test),"leagues":len({r["league"] for r in test}),"selectedByPreviousSeason":chosen,"models":scores,"productionEnabled":False}

def run(reader=read):
    now=datetime.now(TR);cutoff=min(now.date(),date(2027,7,1))
    tasks=[(code,source[0],season) for code,source in SOURCES.items() for season in SEASONS]
    def fetch(task):
        code,src,s=task;url=f"https://football-data.co.uk/mmz4281/{s}/{src}.csv"
        try:return code,s,reader(url)
        except (OSError,ValueError,TypeError):return code,s,None
    with ThreadPoolExecutor(max_workers=6) as pool:files=list(pool.map(fetch,tasks))
    results={}
    for market in MARKETS:
        obs=[]
        for code in SOURCES:
            rows=[]
            for c,s,raw in files:
                if c!=code or raw is None:continue
                try:parsed,_=parse(raw,s,market);rows.extend(parsed)
                except (ValueError,TypeError,UnicodeError,csv.Error):continue
            obs.extend(observations(rows,market,code,cutoff))
        results[market]=compare(obs)
    return {"version":1,"updatedAt":now.isoformat(),"mode":"retrospective_calibration_audit","productionEnabled":False,"independentResultVerification":False,"prospectiveValidated":False,"markets":results}
if __name__=="__main__":
    report=run()
    Path("corner_card_calibration.json").write_text(json.dumps(report,indent=2)+"\n")
    for market,r in report["markets"].items():
        print("CORNER_CALIBRATION "+json.dumps({"market":market,**{k:v for k,v in r.items() if k!="models"},"metrics":{k:{x:y for x,y in v.items() if x!="bins"} for k,v in r.get("models",{}).items()}}))
    if not any(r["status"]=="research_only" for r in report["markets"].values()):raise SystemExit("No usable calibration cohort")
