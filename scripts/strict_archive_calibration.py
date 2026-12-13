"""Read-only chronological calibration replay; never changes predictions."""
import json
from datetime import datetime
from pathlib import Path
from collections import Counter

MARKETS=("1.5 Üst","2.5 Üst","KG Var")
def stamp(s):
    t=datetime.fromisoformat(s)
    if t.tzinfo is None: raise ValueError("naive timestamp")
    return t
def outcome(score,i):
    h,a=score
    return int((h+a>=2,h+a>=3,h>0 and a>0)[i])
def replay(records):
    rows=[]
    for r in records.values():
        try:
            s=r["result"]
            if not isinstance(s,list) or len(s)!=2 or any(type(v) is not int or v<0 for v in s):continue
            t,u=stamp(r["recordedAt"]),stamp(r["settledAt"])
            if t>=u or t.date().isoformat()>=r["date"]:continue
            p=[r["markets"][m]/100 for m in MARKETS]
            if not all(0<=v<=1 for v in p):continue
            rows.append((t,u,(r["date"],r["league"],r["match"]),p,s))
        except (KeyError,TypeError,ValueError,AttributeError):continue
    counts=Counter(r[2] for r in rows)
    rows=[r for r in rows if counts[r[2]]==1]
    result={}
    for i,m in enumerate(MARKETS):
        pairs=[]
        for t,u,k,p,s in rows:
            train=[r for r in rows if r[1]<t]
            if len(train)<20:continue
            bias=sum(outcome(r[4],i)-r[3][i] for r in train)/len(train)
            pairs.append((p[i],max(0,min(1,p[i]+bias)),outcome(s,i)))
        n=len(pairs)
        result[m]={"tested":n,"baselineCorrect":sum((p>=.5)==bool(y) for p,q,y in pairs),"candidateCorrect":sum((q>=.5)==bool(y) for p,q,y in pairs),"baselineBrier":sum((p-y)**2 for p,q,y in pairs)/n if n else None,"candidateBrier":sum((q-y)**2 for p,q,y in pairs)/n if n else None}
    return {"mode":"research_only","productionEnabled":False,"archiveRows":len(rows),"minimumTraining":20,"minimumReviewTestMatches":500,"markets":result}
if __name__=="__main__":
    root=Path(__file__).resolve().parent.parent
    print(json.dumps(replay(json.loads((root/"prediction_archive.json").read_text(encoding="utf-8"))),ensure_ascii=False,indent=2))
