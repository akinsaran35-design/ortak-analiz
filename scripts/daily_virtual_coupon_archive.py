"""Immutable daily virtual research cohorts, evaluated only against corroborated scores."""
import json, math
from datetime import datetime,timedelta
from pathlib import Path
from exact_score_preview_archive import valid, MODEL, CODES, TR

MARKETS=("1.5 Üst","2.5 Üst","2.5 Alt","KG Var","KG Yok","1.5 Alt","MS 1","MS X","MS 2")

def probabilities(goals):
    h,a=goals
    if not all(type(v) in (int,float) and math.isfinite(v) and 0<=v<=10 for v in (h,a)):
        raise ValueError("invalid goals")
    def mass(l):
        out=[math.exp(-l)]
        for i in range(1,51):out.append(out[-1]*l/i)
        return out
    p,q=mass(h),mass(a)
    home=draw=away=0.
    for i,x in enumerate(p):
        for j,y in enumerate(q):
            if i>j:home+=x*y
            elif i==j:draw+=x*y
            else:away+=x*y
    total=home+draw+away
    l=h+a
    u=100*(1-math.exp(-l)*(1+l))
    v=100*(1-math.exp(-l)*(1+l+l*l/2))
    b=100*(-math.expm1(-h))*(-math.expm1(-a))
    return dict(zip(MARKETS,(u,v,100-v,b,100-b,100-u,100*home/total,100*draw/total,100*away/total)))

def capture(old,preview,now):
    records=dict(old)
    if preview.get("model")!=MODEL or preview.get("mode")!="research_only" or preview.get("productionApproved") is not False:return records
    day=now.astimezone(TR).date().isoformat()
    rows={}
    for r in preview.get("forecasts",[]):
        if not valid(r,now) or r["date"]!=day:continue
        try:
            p=probabilities(r["expectedGoals"])
        except (ValueError,TypeError,KeyError):continue
        k=r["league"]+"|"+str(r["eventId"])
        if k in rows:continue
        rows[k]=(r,p)
    for market in MARKETS:
        k=day+"|"+market
        if k in records:continue
        ranked=sorted(((r,p[market],ident) for ident,(r,p) in rows.items() if p[market]>=60),key=lambda x:(-x[1],x[0]["date"],x[0]["league"],x[0]["match"]))[:3]
        if ranked:
            records[k]={"date":day,"market":market,"archivedAt":now.isoformat(),"selections":[{**{f:r[f] for f in ("date","league","match","eventId","kickoff","generatedAt")},"expectedGoalsSource":r.get("expectedGoalsSource","elo_shots"),"probability":p,"identity":ident} for r,p,ident in ranked]}
    return records

def hit(m,x,y):
    return dict(zip(MARKETS,(x+y>=2,x+y>=3,x+y<=2,x>0 and y>0,x==0 or y==0,x+y<=1,x>y,x==y,x<y)))[m]

def evaluate(records,score_report,now):
    from exact_score_preview_archive import evidence_id
    from verified_results import canonical_id
    evidence={}
    for row in score_report.get("verifiedEvidence",[]):
        ident=evidence_id(row,now)
        if ident is not None:evidence.setdefault(ident,[]).append(row)
    buckets={m:dict(recorded=0,settled=0,won=0,lost=0,pending=0,legsVerified=0,legsCorrect=0) for m in MARKETS}
    outcomes={}
    for k,r in records.items():
        b=buckets[r["market"]];b["recorded"]+=1
        legs=[]
        for s in r["selections"]:
            result=None
            try:
                g,arch,kick=map(datetime.fromisoformat,(s["generatedAt"],r["archivedAt"],s["kickoff"]))
                h,a=s["match"].split(" – ")
                ident=canonical_id(s["date"],CODES[s["league"]],h,a)
                candidates=evidence.get(ident,[])
                if g<=arch<kick<now and candidates and len({tuple(v["result"]) for v in candidates})==1 and all("sameDayFinalObservedAt" not in v or datetime.fromisoformat(v["sameDayFinalObservedAt"])>=kick+timedelta(minutes=90) for v in candidates):
                    result=candidates[0]["result"]
            except (ValueError,TypeError,KeyError):pass
            correct=hit(r["market"],*result) if result is not None else None
            legs.append(dict(match=s["match"],result=result,correct=correct))
            if correct is not None:b["legsVerified"]+=1;b["legsCorrect"]+=int(correct)
        state="pending" if any(v["correct"] is None for v in legs) else "won" if all(v["correct"] for v in legs) else "lost"
        b[state]+=1
        if state!="pending":b["settled"]+=1
        outcomes[k]=dict(status=state,legs=legs)
    for b in buckets.values():b["rate"]=100*b["won"]/b["settled"] if b["settled"] else None
    return dict(mode="research_only",productionApproved=False,updatedAt=now.isoformat(),byMarket=buckets,outcomes=outcomes)

def main():
    now=datetime.now(TR)
    path=Path("daily_virtual_coupon_archive.json")
    old=json.loads(path.read_text())["records"] if path.exists() else {}
    preview=json.loads(Path("current_exact_score_preview.json").read_text())
    records=capture(old,preview,now)
    path.write_text(json.dumps(dict(mode="research_only",records=records),ensure_ascii=False,indent=2)+"\n")
    report=json.loads(Path("exact_score_preview_performance.json").read_text())
    Path("daily_virtual_coupon_performance.json").write_text(json.dumps(evaluate(records,report,now),ensure_ascii=False,indent=2)+"\n")

if __name__=="__main__":main()
