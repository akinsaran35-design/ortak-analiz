"""Feature preparation only; no invented coefficients or predictions."""
import math

def pair(value, integer=False):
    if not isinstance(value,(list,tuple)) or len(value)!=2:raise ValueError("pair")
    if any(type(x) not in (int,float) or not math.isfinite(x) or x<0 or (integer and type(x) is not int) for x in value):raise ValueError("metric")
    return list(value)

def features(minute, score, metrics, prematch=None, windows=None):
    if type(minute) is not int or not 10<=minute<90:raise ValueError("minute")
    score=pair(score,True)
    shots=pair(metrics["shots"],True)
    on=pair(metrics["shotsOnTarget"],True)
    corners=pair(metrics["corners"],True)
    reds=pair(metrics["redCards"],True)
    if any(a>b for a,b in zip(on,shots)):raise ValueError("shots")
    result={"minute":minute,"remainingMinutes":90-minute,"score":score,"shots":shots,"shotsOnTarget":on,"offTargetShots":[a-b for a,b in zip(shots,on)],"corners":corners,"redCards":reds}
    for key in ("possession","xg"):
        result[key]=pair(metrics[key]) if metrics.get(key) is not None else None
    if result["possession"] is not None and (max(result["possession"])>100 or abs(sum(result["possession"])-100)>2):raise ValueError("possession")
    result["prematchExpectedGoals"]=pair(prematch) if prematch is not None else None
    result["windows"]={}
    for length in (5,10,15):
        w=(windows or {}).get(str(length))
        if w is None:result["windows"][str(length)]=None;continue
        if w.get("elapsedMinutes")!=length:raise ValueError("window")
        s=pair(w["shots"],True);o=pair(w["shotsOnTarget"],True);c=pair(w["corners"],True)
        if any(o[i]>s[i] or s[i]>shots[i] or o[i]>on[i] or c[i]>corners[i] for i in range(2)):raise ValueError("window counts")
        result["windows"][str(length)]={"shots":s,"shotsOnTarget":o,"corners":c}
    return result

if __name__=="__main__":
    f=features(30,[0,0],{"shots":[8,1],"shotsOnTarget":[1,1],"corners":[2,0],"redCards":[0,0],"possession":[72.5,27.5]})
    assert f["offTargetShots"]==[7,0] and f["xg"] is None and f["windows"]["5"] is None
    print("Feature schema smoke test passed; no model trained.")
