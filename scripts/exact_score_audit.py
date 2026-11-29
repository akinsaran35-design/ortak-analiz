"""Research-only exact score audit, matching the mobile independent Poisson display."""
import math

def capture(candidate):
    g=candidate.get("expectedGoals")
    if not isinstance(g,dict):return None
    h,a=g.get("home"),g.get("away")
    if not all(type(v) in (int,float) and math.isfinite(v) and 0<=v<=10 for v in (h,a)):return None
    def probs(lam):
        p=[math.exp(-lam)]
        for i in range(1,26):p.append(p[-1]*lam/i)
        return p
    ranked=sorted(((x*y,i,j) for i,x in enumerate(probs(h)) for j,y in enumerate(probs(a))),key=lambda x:(-x[0],x[1],x[2]))[:3]
    return {"version":"1.0","model":"independent_poisson","expectedGoals":{"home":h,"away":a},"topScores":[{"score":[i,j],"probability":p} for p,i,j in ranked]}

def summarize(rows):
    captured=[]; settled=[]; invalid=0
    for r in rows:
        f=r.get("scoreForecast")
        if f is None:continue
        if not isinstance(f,dict) or f.get("version")!="1.0" or f.get("model")!="independent_poisson" or capture(f)!=f:
            invalid+=1
            continue
        captured.append(r)
        score=r.get("result")
        if isinstance(score,list) and len(score)==2 and all(type(x) is int and x>=0 for x in score):settled.append(r)
    n=len(settled)
    one=sum(r["result"]==r["scoreForecast"]["topScores"][0]["score"] for r in settled)
    three=sum(r["result"] in [s["score"] for s in r["scoreForecast"]["topScores"]] for r in settled)
    return dict(version="1.0",model="independent_poisson",descriptiveOnly=True,recorded=len(captured),settled=n,pending=len(captured)-n,missing=len(rows)-len(captured)-invalid,invalid=invalid,top1Correct=one,top3Correct=three,top1Rate=round(100*one/n,2) if n else None,top3Rate=round(100*three/n,2) if n else None)
