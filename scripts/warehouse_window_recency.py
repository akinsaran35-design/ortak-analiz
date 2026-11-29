"""Compare fixed logistic training windows and recency weighting on matched fixture cohorts.
Window choice uses validation dates only. Final results never choose the window.
"""
import json,math
from collections import defaultdict
from datetime import date
from pathlib import Path
import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler
from openfootball_warehouse import load
from warehouse_model_research import training_groups
from team_strength_research import replay,probability,event,MARKETS
from ml_historical_research import features
from league_calibration_research import summarize
from warehouse_logistic_inference import FEATURES,predict

OPTIONS={"five_year":(5,None),"ten_year":(10,None),"fifteen_year":(15,None),"fifteen_recency":(15,3)}
MIN_LEAGUE_SELECTION=150
MIN_LEAGUE_TEST=100

def weights(rows,cutoff,half_life):
    if half_life is None:return np.ones(len(rows))
    if half_life<=0 or any(r[0]>=cutoff for r in rows):raise ValueError("training date or half life")
    w=np.asarray([2**(-(cutoff-r[0]).days/(365.25*half_life)) for r in rows])
    return w/w.mean()

def prepare(groups,end,selection):
    parts={}
    for name,(years,half_life) in OPTIONS.items():
        start=date(end.year-years,7,1)
        first=date(start.year+1,7,1)
        parts[name]={}
        for code,rows in groups.items():
            for row in replay({k:v for k,v in rows.items() if k[0]>=start},first,include_identity=True):
                key=(code,row[0],row[4],row[5])
                if key in parts[name]:raise ValueError("duplicate replay identity")
                parts[name][key]=row[:4]
    common=set.intersection(*({k for k in part if k[1]>=selection} for part in parts.values()))
    if not common:raise ValueError("empty common holdout")
    for k in common:
        if len({part[k][2:] for part in parts.values()})!=1:raise ValueError("score mismatch")
    return parts,sorted(common)

def metric(p,y):
    return summarize(list(zip(np.asarray(p).tolist(),np.asarray(y).tolist())))

def choose_window(validation,minimum=MIN_LEAGUE_SELECTION):
    if not validation or min(v["tested"] for v in validation.values())<minimum:return None
    return min(validation,key=lambda name:(validation[name]["brier"],name))

def evaluate(groups,end,frozen=None):
    selection=date(end.year-2,7,1);test=date(end.year-1,7,1)
    parts,common=prepare(groups,end,selection)
    val_keys=[k for k in common if k[1]<test];test_keys=[k for k in common if k[1]>=test]
    if min(len(val_keys),len(test_keys))<100:raise ValueError("insufficient evaluation")
    cohorts=sorted({k[0] for k in common})
    options={};preds={}
    for name,(_,half_life) in OPTIONS.items():
        part=parts[name]
        train=[r for k,r in sorted(part.items()) if k[1]<selection]
        val=[part[k] for k in val_keys];final=[part[k] for k in test_keys]
        if len(train)<100:raise ValueError("insufficient training")
        w=weights(train,selection,half_life)
        X,V,T=map(features,(train,val,final))
        scaler=StandardScaler().fit(X,sample_weight=w)
        X,V,T=map(scaler.transform,(X,V,T))
        options[name]=dict(training=len(train),effectiveTraining=float(w.sum()**2/(w@w)),halfLifeYears=half_life,markets={})
        preds[name]={}
        if frozen is not None:frozen[name]={}
        for i,market in enumerate(MARKETS):
            y=np.asarray([event(r,i) for r in train])
            if len(set(y))<2:raise ValueError("insufficient classes")
            model=LogisticRegression(C=.1,max_iter=500).fit(X,y,sample_weight=w)
            vp=model.predict_proba(V)[:,1];tp=model.predict_proba(T)[:,1]
            preds[name][market]=(vp,tp)
            if frozen is not None:
                params=dict(mean=scaler.mean_.tolist(),scale=scaler.scale_.tolist(),coef=model.coef_[0].tolist(),intercept=float(model.intercept_[0]))
                # Verify every exported probability against the actual fitted estimator.
                error=max(abs(predict(params,r[1])-float(p)) for r,p in zip(val+final,np.concatenate((vp,tp))))
                if error>1e-10:raise ValueError("portable model parity")
                frozen[name][market]=dict(parameters=params,maxParityError=error,trainingRows=len(train))
            options[name]["markets"][market]=dict(selection=metric(vp,[event(r,i) for r in val]),final=metric(tp,[event(r,i) for r in final]))
    base=parts["ten_year"]
    league_reports={};pooled={}
    for code in ["all",*cohorts]:
        vi=np.asarray([i for i,k in enumerate(val_keys) if code=="all" or k[0]==code],dtype=int)
        ti=np.asarray([i for i,k in enumerate(test_keys) if code=="all" or k[0]==code],dtype=int)
        group=dict(selectionMatches=len(vi),testMatches=len(ti),markets={})
        for i,market in enumerate(MARKETS):
            if not len(vi) or not len(ti):continue
            vy=[event(base[val_keys[j]],i) for j in vi];ty=[event(base[test_keys[j]],i) for j in ti]
            selection_metrics={name:metric(preds[name][market][0][vi],vy) for name in OPTIONS}
            chosen=choose_window(selection_metrics)
            final_metrics={name:metric(preds[name][market][1][ti],ty) for name in OPTIONS}
            legacy=metric([probability(base[test_keys[j]][1]["legacy"],i) for j in ti],ty)
            group["markets"][market]=dict(selectedOnValidation=chosen,selection=selection_metrics,final=final_metrics,legacy=legacy,selectedFinal=final_metrics.get(chosen),status="descriptive" if chosen and len(ti)>=MIN_LEAGUE_TEST else "insufficient_sample")
        if code=="all":pooled=group
        else:league_reports[code]=group
    return dict(mode="historical_research_only",liveEnabled=False,modelCalibrated=False,selectionStart=selection.isoformat(),testStart=test.isoformat(),matchedSelection=len(val_keys),matchedTest=len(test_keys),options=options,pooled=pooled,leagues=league_reports,limitation="Retrospective familiar holdout, no independent prospective evidence. Fixed logistic family only. League/window selection uses validation Brier; final metrics never alter choice.")

def main():
    import sys
    path=Path(sys.argv[1]);manifest,groups=load(path);groups,_=training_groups(groups)
    end=date.fromisoformat(manifest["endExclusive"])
    frozen={}
    report=evaluate(groups,end,frozen)
    report.update(sourceRevision=manifest["revision"],warehouseRows=manifest["rows"],trainingSourceRows=sum(map(len,groups.values())))
    (path/"window_recency_research.json").write_text(json.dumps(report,indent=2)+"\n")
    package=dict(version=1,mode="research_only",liveEnabled=False,sourceRevision=manifest["revision"],trainingCutoffExclusive=report["selectionStart"],selectionCutoffExclusive=report["testStart"],featureOrder=list(FEATURES),options=OPTIONS,models=frozen,pooledPolicy={m:v["selectedOnValidation"] for m,v in report["pooled"]["markets"].items()},leaguePolicy={k:{m:v["selectedOnValidation"] for m,v in group["markets"].items()} for k,group in report["leagues"].items()},limitation="Frozen retrospective model. No live deployment or prospective validation.")
    (path/"frozen_logistic_models.json").write_text(json.dumps(package,indent=2)+"\n")
    print("FROZEN MODELS:",json.dumps(dict(count=sum(map(len,frozen.values())),maxParityError=max(v["maxParityError"] for models in frozen.values() for v in models.values()))))
    print("WINDOW RECENCY:",json.dumps(dict(rows=report["warehouseRows"],selection=report["matchedSelection"],test=report["matchedTest"],options=report["options"],pooled=report["pooled"]["markets"])))
if __name__=="__main__":main()
