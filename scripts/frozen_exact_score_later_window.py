"""Frozen historical score candidates on a nonoverlapping later date window."""
import json
from collections import Counter
from datetime import date,datetime
from pathlib import Path
from extra_league_training_inventory import build,END
from exact_score_distribution_research import prepare,evaluate
from results_source_pilot import TR

# Frozen from PR477 run 46494600115. Do not refit on later results.
START=END
STOP=date(2026,11,30)
MODELS={"leaguePoisson":("poisson",0.,0.),"teamPoisson":("poisson",.5,0.),
        "dixonColes":("poisson",.5,-.05),"venueDixonColes":("venue",.5,-.05),
        "hybridPoisson":("hybrid",.5,0.),"hybridDixonColes":("hybrid",.5,-.05),
        "eloPoisson":("elo",.5,0.),"eloDixonColes":("elo",.5,-.05),
        "eloShotsPoisson":("elo_shots",.5,0.),"eloShotsDixonColes":("elo_shots",.5,-.05)}
MIN_TEST=300
def window(rows,start=START,stop=STOP):
    return [r for r in rows if start.isoformat()<=r["date"]<stop.isoformat()]

def compare(rows):
    test=window(prepare(rows))
    report=dict(mode="frozen_later_historical_score_research",start=START.isoformat(),
        endExclusive=STOP.isoformat(),frozenFromRun=46494600115,hybridFrozenFromRun=48967902686,eloFrozenFromRun=48968507131,selection="eloShotsDixonColes",
        frozenModels={k:list(v) for k,v in MODELS.items()},refitted=False,
        tested=len(test),minimumTest=MIN_TEST,leagueCounts=dict(Counter(r["league"] for r in test)),
        firstDate=min((r["date"] for r in test),default=None),lastDate=max((r["date"] for r in test),default=None),
        nonoverlappingWithPriorExactScoreHoldout=True,independentValidation=False,
        prospectiveValidation=False,sourceVerification="single_source_only",
        productionModelValidated=False,existingArchivesModified=False,status="insufficient_data")
    if len(test)<MIN_TEST:return report
    base=MODELS["leaguePoisson"]
    report.update(status="evaluated",models={k:evaluate(test,m,base) for k,m in MODELS.items()},
        limitation="Later window was not in the original exact-score cohort; may overlap other project research. Prior-day histories update without parameter refitting. Not prospective or independent source validation.")
    return report

if __name__=="__main__":
    inventory,rows=build(end=STOP)
    if inventory["successfulSources"]!=inventory["requestedSources"]:raise SystemExit("incomplete sources")
    result=compare(rows)
    result["updatedAt"]=datetime.now(TR).isoformat()
    Path("frozen_exact_score_later_window.json").write_text(json.dumps(result,indent=2)+"\n")
    print("FROZEN_SCORE_LATER_WINDOW",json.dumps(result))
