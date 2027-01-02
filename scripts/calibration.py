import json
import math
from datetime import datetime, timezone
from pathlib import Path

def report(records):
    bins = [{"count":0,"sumP":0.0,"sumY":0} for _ in range(10)]
    losses = []
    seen = set()
    for r in records.values():
        p, ft = r.get("candidate"), r.get("result")
        if r.get("modelVersion") != "4.4" or type(p) not in (int,float) or not math.isfinite(p) or not 0 <= p <= 1:
            continue
        if not isinstance(ft,list) or len(ft)!=2 or any(type(x) is not int or x<0 for x in ft):
            continue
        try:
            if datetime.fromisoformat(r["recordedAt"]).date().isoformat() >= r["date"]:
                continue
            key = tuple(r[k] for k in ("date","league","home","away"))
        except (KeyError,ValueError,TypeError):
            continue
        if key in seen:
            continue
        seen.add(key)
        y = int(sum(ft)>=3)
        b = bins[min(9,int(p*10))]
        b["count"] += 1
        b["sumP"] += p
        b["sumY"] += y
        losses.append((p-y)**2)
    n = len(losses)
    rows = [{"lower":i/10,"upper":(i+1)/10,"count":b["count"],"meanProbability":b["sumP"]/b["count"] if b["count"] else None,"actualRate":b["sumY"]/b["count"] if b["count"] else None} for i,b in enumerate(bins)]
    return {"version":"4.17","market":"2.5 Over","modelVersion":"4.4","tested":n,"minimumMatches":500,"brier":sum(losses)/n if n else None,"ece":sum(abs(b["sumP"]-b["sumY"]) for b in bins)/n if n else None,"bins":rows,"status":"review_required" if n>=500 else "collecting_data","modelCalibrated":False,"realBettingEnabled":False}


def market_calibration(records):
    """Chronological research-only calibration, with untouched final date blocks."""
    from collections import defaultdict
    markets={"1.5 Üst":lambda h,a:h+a>=2,"2.5 Üst":lambda h,a:h+a>=3,"KG Var":lambda h,a:h>0 and a>0}
    output={}
    for market,outcome in markets.items():
        unique={}
        for r in records.values():
            try:
                if r["modelVersion"]!="4.4" or len(set(r["resultSources"]))<2:continue
                day=r["date"]
                if datetime.fromisoformat(r["recordedAt"]).date().isoformat()>=day:continue
                settled=datetime.fromisoformat(r["settledAt"])
                if settled.date().isoformat()<day:continue
                h,a=r["result"]
                if any(type(v) is not int or v<0 for v in (h,a)):continue
                p=r.get("prospectiveMarkets",{}).get(market,{}).get("candidate",r.get("candidate") if market=="2.5 Üst" else None)
                if type(p) not in (int,float) or not math.isfinite(p) or not 0<=p<=1:continue
                key=(day,r["league"],r["home"],r["away"])
                row=(day,p,int(outcome(h,a)),settled,r["league"],r["recordedAt"])
                if key not in unique or row[-1]<unique[key][-1]:unique[key]=row
            except (KeyError,ValueError,TypeError):continue
        rows=sorted(unique.values())
        days=sorted({r[0] for r in rows})
        if len(days)<2:
            output[market]={"status":"collecting_data","tested":len(rows)}
            continue
        cutoff=days[max(1,int(len(days)*.7))]
        train=[r for r in rows if r[0]<cutoff and r[3].date().isoformat()<cutoff]
        test=[r for r in rows if r[0]>=cutoff]
        def fit(data):
            bins=defaultdict(list)
            for _,p,y,*_ in data:bins[min(9,int(p*10))].append(y-p)
            return {k:sum(v)/(len(v)+50) for k,v in bins.items()}
        offsets=fit(train)
        def adjusted(p,delta):return min(.999,max(.001,p+delta.get(min(9,int(p*10)),0)))
        def metrics(pairs):
            if not pairs:return None
            return {"brier":sum((p-y)**2 for p,y in pairs)/len(pairs),"logLoss":-sum(y*math.log(max(p,1e-12))+(1-y)*math.log(max(1-p,1e-12)) for p,y in pairs)/len(pairs)}
        raw=metrics([(p,y) for _,p,y,*_ in test])
        calibrated=metrics([(adjusted(p,offsets),y) for _,p,y,*_ in test])
        leagues={}
        for league in sorted({r[4] for r in rows}):
            local=[r for r in train if r[4]==league]
            hold=[r for r in test if r[4]==league]
            if len(local)<50 or not hold:continue
            local_offsets=fit(local)
            share=len(local)/(len(local)+100)
            blended={k:(1-share)*offsets.get(k,0)+share*local_offsets.get(k,0) for k in range(10)}
            leagues[league]={"train":len(local),"holdout":len(hold),"global":metrics([(adjusted(r[1],offsets),r[2]) for r in hold]),"local":metrics([(adjusted(r[1],blended),r[2]) for r in hold])}
        output[market]={"tested":len(rows),"train":len(train),"holdout":len(test),"cutoff":cutoff,"raw":raw,"calibrated":calibrated,"offsets":offsets,"leagues":leagues,"status":"review_required" if len(train)>=200 and len(test)>=100 and raw and calibrated and calibrated["brier"]<raw["brier"] and calibrated["logLoss"]<raw["logLoss"] else "collecting_or_no_improvement","productionApproved":False}
    return output

if __name__ == "__main__":
    root = Path(__file__).resolve().parent.parent
    result = report(json.loads((root/"prospective_archive.json").read_text(encoding="utf-8")))
    result["marketResearch"] = market_calibration(json.loads((root/"prospective_archive.json").read_text(encoding="utf-8")))
    result["updatedAt"] = datetime.now(timezone.utc).isoformat()
    (root/"calibration.json").write_text(json.dumps(result,indent=2),encoding="utf-8")
