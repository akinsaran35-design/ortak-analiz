"""Append-only HT/FT research archive. No production publication."""
from datetime import datetime, timezone
import math
CODES={"HH","HD","HA","DH","DD","DA","AH","AD","AA"}
MARKETS={"ht_btts_yes","sh_btts_yes","both_halves_btts_yes","both_halves_btts_no",
"ht_over_05","ht_over_15","ht_over_25","sh_over_05","sh_over_15","sh_over_25"}

def timestamp(value):
    t=datetime.fromisoformat(value.replace("Z","+00:00"))
    if t.tzinfo is None: raise ValueError("timezone required")
    return t

def validate(row, now):
    if not timestamp(row["generatedAt"]) <= now < timestamp(row["kickoff"]):
        raise ValueError("not a pre-match capture")
    if row["generatedAt"] is None or not all(isinstance(row[k],str) and row[k].strip() for k in ("league","eventId","home","away","modelVersion")):
        raise ValueError("identity")
    if row["home"]==row["away"]:raise ValueError("team identity")
    for key,expected in (("htft",CODES),("baselineGoals",MARKETS),("challengerGoals",MARKETS)):
        p=row[key]
        if set(p)!=expected or any(type(v) not in (int,float) or not math.isfinite(v) or not 0<=v<=1 for v in p.values()):
            raise ValueError("probability schema")
    if abs(sum(row["htft"].values())-1)>1e-6:raise ValueError("HTFT normalization")

def merge(old, rows, now):
    if old.get("mode")!="research_only" or old.get("productionApproved") is not False:
        raise ValueError("scope")
    records=dict(old["records"])
    for row in rows:
        key=row["league"]+":"+row["eventId"]
        if key in records:continue
        validate(row,now)
        records[key]=row
    return {"mode":"research_only","productionApproved":False,"records":records}

def outcomes(ht,ft):
    if len(ht)!=2 or len(ft)!=2 or any(type(v) is not int or v<0 for v in (*ht,*ft)) or any(h>f for h,f in zip(ht,ft)):
        raise ValueError("invalid scores")
    sh=[f-h for h,f in zip(ht,ft)]
    result=lambda s:"H" if s[0]>s[1] else "A" if s[0]<s[1] else "D"
    b1,b2=all(ht),all(sh)
    y={"ht_btts_yes":int(b1),"sh_btts_yes":int(b2),"both_halves_btts_yes":int(b1 and b2),"both_halves_btts_no":int(not b1 and not b2)}
    for prefix,score in (("ht",ht),("sh",sh)):
        for threshold,suffix in ((0,"05"),(1,"15"),(2,"25")):
            y[prefix+"_over_"+suffix]=int(sum(score)>threshold)
    return result(ht)+result(ft),y

def evaluate(row,ht,ft):
    """Caller must independently verify final and halftime scores and identity."""
    actual,y=outcomes(ht,ft)
    ranked=sorted(row["htft"],key=row["htft"].get,reverse=True)[:2]
    return {"top1":int(actual==ranked[0]),"secondOnly":int(actual==ranked[1]),"top2":int(actual in ranked),
            "baselineBrier":{k:(row["baselineGoals"][k]-v)**2 for k,v in y.items()},
            "challengerBrier":{k:(row["challengerGoals"][k]-v)**2 for k,v in y.items()}}
