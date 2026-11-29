"""Matched historical feature ablation; identical games, dates and estimator settings."""
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import date,datetime,timezone
from pathlib import Path
import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier
from team_strength_research import replay,MODELS,MARKETS,event
from expanded_history_research import LEAGUES,read
from prior_match_statistics import parse_metrics,prior_features
from league_calibration_research import summarize

def collect(code,years,reader=read):
    scores={};metrics={};sources=[]
    for year in years:
        url=f"https://football-data.co.uk/mmz4281/{year%100:02d}{(year+1)%100:02d}/{code}.csv"
        try:
            s,m=parse_metrics(reader(url),year)
            if not s:raise ValueError("empty season")
            scores.update(s);metrics.update(m)
            sources.append(dict(season=year,status="loaded",matches=len(s),metricMatches=sum(bool(v) for v in m.values())))
        except (OSError,ValueError,TypeError) as exc:sources.append(dict(season=year,status="unavailable",error=type(exc).__name__))
    features=prior_features(scores,metrics)
    rows=[((d,p,hg,ag),features[(d,h,a)]) for d,p,hg,ag,h,a in replay(scores,date(years[1],7,1),include_identity=True)]
    return rows,dict(code=code,forecasts=len(rows),sources=sources)

def compare(rows,selection_start,test_start):
    if selection_start>=test_start:raise ValueError("invalid split")
    train=[r for r in rows if r[0][0]<selection_start]
    selection=[r for r in rows if selection_start<=r[0][0]<test_start]
    test=[r for r in rows if r[0][0]>=test_start]
    counts=dict(training=len(train),selection=len(selection),test=len(test))
    if min(counts.values())<100:return dict(status="insufficient_data",counts=counts)
    def matrix(part,rich):
        return np.asarray([[v for model in MODELS for v in r[0][1][model]]+(r[1] if rich else []) for r in part],dtype=float)
    report={}
    for i,m in enumerate(MARKETS):
        y=np.asarray([event(r[0],i) for r in train])
        if len(set(y))<2:continue
        val=np.asarray([event(r[0],i) for r in selection])
        actual=np.asarray([event(r[0],i) for r in test])
        options={}
        for name,rich in (("rates_only",False),("prior_statistics",True)):
            clf=HistGradientBoostingClassifier(max_iter=100,max_leaf_nodes=15,min_samples_leaf=100,l2_regularization=5,early_stopping=False,random_state=42)
            clf.fit(matrix(train,rich),y)
            options[name]=dict(selection=summarize(list(zip(clf.predict_proba(matrix(selection,rich))[:,1].tolist(),val.tolist()))),final=summarize(list(zip(clf.predict_proba(matrix(test,rich))[:,1].tolist(),actual.tolist()))))
        selected=min(options,key=lambda name:(options[name]["selection"]["brier"],name))
        report[m]=dict(selected=selected,models=options,constantFinal=summarize([(float(y.mean()),int(a)) for a in actual]))
    return dict(status="research_only",counts=counts,markets=report)

def main():
    now=datetime.now(timezone.utc);current=now.year-(now.month<7)
    years=list(range(current-11,current))
    with ThreadPoolExecutor(max_workers=6) as pool:loaded=list(pool.map(lambda c:collect(c,years),LEAGUES))
    rows=[r for part,_ in loaded for r in part]
    report=dict(version="1.0",mode="historical_research_only",modelCalibrated=False,liveEnabled=False,updatedAt=now.isoformat(),historicalForecasts=len(rows),coverage=[m for _,m in loaded],comparison=compare(rows,date(current-2,7,1),date(current-1,7,1)),limitation="Single-source historical feature ablation, not prospective validation. Missing statistics remain missing.")
    from score_statistics_research import compare_scores
    report["exactScore"]=compare_scores(rows,date(current-2,7,1),date(current-1,7,1))
    Path("prior_statistics_research.json").write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps({k:report[k] for k in ("historicalForecasts","comparison","exactScore")},indent=2))
    if not rows:raise SystemExit("No usable historical rows")
if __name__=="__main__":main()
