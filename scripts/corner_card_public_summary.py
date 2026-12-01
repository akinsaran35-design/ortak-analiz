"""Publish aggregate research metrics only; no fixture-level forecasts or records."""
import json,sys
from pathlib import Path
from corner_card_walk_forward import MARKETS
MODELS=("league_poisson","team_poisson","team_negative_binomial")
def summarize(r):
    assert r["version"]=="1.1" and r["productionEnabled"] is False and r["independentResultVerification"] is False
    out={"version":1,"mode":"corner_card_research_summary","updatedAt":r["updatedAt"],"productionEnabled":False,"independentResultVerification":False,"cohorts":{}}
    for key,label in (("historical","2025/26"),("current","2026/27")):
        markets={}
        for market in MARKETS:
            rows=[v[market] if key=="historical" else v[market]["currentSeason"] for v in r["leagues"].values()]
            rows=[v for v in rows if v["tested"]>0]
            n=sum(v["tested"] for v in rows)
            models={}
            if n:
                for m in MODELS:
                    correct=sum(v["models"][m]["correct"] for v in rows)
                    models[m]={"correct":correct,"incorrect":n-correct,"accuracy":correct/n,"brier":sum(v["models"][m]["brier"]*v["tested"] for v in rows)/n,"logLoss":sum(v["models"][m]["logLoss"]*v["tested"] for v in rows)/n}
            markets[market]={"tested":n,"leagues":len(rows),"models":models}
        out["cohorts"][key]={"season":label,"markets":markets}
    return out
if __name__=="__main__":
    r=summarize(json.loads(Path(sys.argv[1]).read_text()))
    Path(sys.argv[2]).write_text(json.dumps(r,ensure_ascii=False,indent=2)+"\n")
    for k,v in r["cohorts"].items():
        for m,s in v["markets"].items():print("CORNER_CARD_PUBLIC "+json.dumps(dict(cohort=k,market=m,**s)))
