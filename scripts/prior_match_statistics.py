"""Historical match statistics research. No target-match statistics in features."""
import csv,io,re
from collections import defaultdict
from datetime import datetime
from expanded_history_research import parse

FIELDS={"shots":("HS","AS"),"shotsOnTarget":("HST","AST"),"corners":("HC","AC"),"yellowCards":("HY","AY"),"redCards":("HR","AR"),"halfTimeGoals":("HTHG","HTAG")}

def parse_metrics(raw,year):
    accepted,_,_=parse(raw,year)
    try: decoded=raw.decode("utf-8-sig")
    except UnicodeDecodeError:decoded=raw.decode("cp1252")
    seen={};blocked=set()
    for row in csv.DictReader(io.StringIO(decoded)):
        try:
            d=None
            for fmt in ("%d/%m/%Y","%d/%m/%y"):
                try:d=datetime.strptime(row["Date"],fmt).date();break
                except (ValueError,TypeError):pass
            key=(d,row["HomeTeam"].strip().casefold(),row["AwayTeam"].strip().casefold())
            if key not in accepted:continue
            score=tuple(int(row[k]) for k in ("FTHG","FTAG"))
            if score!=accepted[key]:continue
            metrics={}
            for m,(h,a) in FIELDS.items():
                if not all(re.fullmatch(r"[0-9]+",row.get(k) or "") for k in (h,a)):continue
                v=(int(row[h]),int(row[a]))
                if m=="halfTimeGoals" and any(x>y for x,y in zip(v,score)):continue
                if m=="shotsOnTarget" and "shots" in metrics and any(x>y for x,y in zip(v,metrics["shots"])):continue
                metrics[m]=v
            if key in seen and seen[key]!=metrics:blocked.add(key)
            seen[key]=metrics
        except (ValueError,TypeError,KeyError,AttributeError):continue
    return accepted,{k:v for k,v in seen.items() if k not in blocked}

def prior_features(scores,metrics,window=10):
    history=defaultdict(list);days=defaultdict(list);out={}
    for key in scores:days[key[0]].append(key)
    def snapshot(team):
        recent=history[team][-window:]
        values=[]
        for name in FIELDS:
            valid=[r[name] for r in recent if name in r]
            values.extend((sum(v[0] for v in valid)/len(valid) if valid else None,
                           sum(v[1] for v in valid)/len(valid) if valid else None,
                           len(valid)/window))
        return values
    for d,batch in sorted(days.items()):
        for key in sorted(batch):
            _,h,a=key
            out[key]=snapshot(h)+snapshot(a)
        for key in sorted(batch):
            _,h,a=key
            m=metrics.get(key,{})
            history[h].append(m)
            history[a].append({k:(v[1],v[0]) for k,v in m.items()})
    return out
