"""Two-provider outcome comparison for frozen later-window score research."""
import json
from collections import Counter,defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from extra_league_training_inventory import build
from extra_league_score_audit import COMPETITIONS,team_key
from exact_score_distribution_research import prepare,evaluate
from frozen_exact_score_later_window import window,STOP,MODELS,MIN_TEST
from results_source_pilot import espn_results,read,TR

CODES={c for c,_ in COMPETITIONS}
MAX_REQUESTS=400

# Explicit competition-scoped name variants from training audit run 46496689057.
# Additional 2024/25 name variants reviewed from roster evidence in run 46502399898.
# Only this research audit uses these; exact date, ordered teams and score must still agree.
HISTORICAL_ALIASES={
    "bel.1":{"rwd molenbeek":"rwdm","beerschot va":"beerschot"},
    "ger.2":{"hamburg":"hamburg sv","elversberg":"sv elversberg",
             "wehen":"sv wehen wiesbaden","paderborn":"paderborn 07",
             "koln":"cologne","regensburg":"ssv jahn regensburg","ulm":"ssv ulm 1846"},
    "esp.2":{"ferrol":"racing ferrol","santander":"racing santander",
             "zaragoza":"real zaragoza","espanol":"espanyol","alcorcon":"ad alcorcon",
             "la coruna":"deportivo"},
    "fra.2":{"ajaccio":"ac ajaccio","quevilly rouen":"us quevilly","auxerre":"aj auxerre"},
}

def research_team_key(code,name):
    k=team_key(code,name)
    return HISTORICAL_ALIASES.get(code,{}).get(k,k)

def identity(code,day,h,a):
    return day,research_team_key(code,h),research_team_key(code,a)

def secondary(payload,code,day):
    if not isinstance(payload,dict) or not isinstance(payload.get("events"),list):
        raise ValueError("ESPN schema")
    grouped=defaultdict(list)
    for event in payload["events"]:
        matches=espn_results({"events":[event]},day,lambda d,h,a:identity(code,d,h,a))
        for k,s in matches.items():grouped[k].append(s)
    return grouped

def audit(test,reader=read,unresolved=None):
    groups=defaultdict(list)
    for r in test:
        code=r["league"]
        if code not in CODES:raise ValueError("unsupported league")
        groups[(code,r["date"])].append(r)
    jobs=sorted(groups)
    def fetch(job):
        code,day=job
        url=f"https://site.api.espn.com/apis/site/v2/sports/soccer/{code}/scoreboard?dates="+day.replace("-","")
        try:return job,secondary(json.loads(reader(url)),code,day),None
        except (OSError,ValueError,TypeError,KeyError,AttributeError):return job,{},True
    counts=Counter();by_league=defaultdict(Counter);agreed=[]
    with ThreadPoolExecutor(max_workers=4) as pool:
        results=dict((job,(data,error)) for job,data,error in pool.map(fetch,jobs[:MAX_REQUESTS]))
    reference_teams=defaultdict(set)
    primary_teams=defaultdict(set)
    empty_days=Counter()
    unknown=defaultdict(Counter)
    unmatched_known=Counter()
    unmatched_examples=defaultdict(list)
    conflict_examples=defaultdict(list)
    for (code,day),(data,error) in results.items():
        if error:continue
        if not data:empty_days[code]+=1
        for _,h,a in data:
            reference_teams[code].update((h,a))
    for job in jobs:
        code,day=job
        primary=defaultdict(list)
        for r in groups[job]:primary[identity(code,day,r["home"],r["away"])].append(r)
        for k,rows in primary.items():
            primary_teams[code].update(k[1:])
            data,error=results.get(job,({},None))
            matches=data.get(k,[])
            if len(rows)!=1 or not k[1] or not k[2] or k[1]==k[2]:status="ambiguous"
            elif job not in results:status="notChecked"
            elif error:status="sourceError"
            elif len(matches)>1:status="ambiguous"
            elif not matches:status="unmatched"
            elif list(rows[0]["observedScore"])!=matches[0]:status="conflict"
            else:
                status="corroborated"
                agreed.append(rows[0])
            if status=="unmatched":
                if unresolved is not None:unresolved.extend(rows)
                missing=sorted(set(k[1:])-reference_teams[code])
                if not missing:unmatched_known[code]+=len(rows)
                for name in missing:unknown[code][name]+=len(rows)
                if len(unmatched_examples[code])<30:
                    unmatched_examples[code].append(dict(date=day,home=k[1],away=k[2],
                        unknownReferenceTeams=missing,referenceDateHasCompletedScores=bool(data)))
            if status=="conflict" and len(conflict_examples[code])<30:
                conflict_examples[code].append(dict(date=day,home=k[1],away=k[2],
                    csvScore=list(rows[0]["observedScore"]),espnScore=matches[0]))
            counts[status]+=len(rows)
            by_league[code][status]+=len(rows)
    diagnostics={code:dict(referenceTeamCount=len(reference_teams[code]),
        primaryTeamCount=len(primary_teams[code]),
        unknownPrimaryTeams=dict(unknown[code].most_common(60)),
        referenceOnlyTeams=sorted(reference_teams[code]-primary_teams[code])[:60],
        unmatchedWithBothTeamsKnown=unmatched_known[code],
        completedScoreEmptyDates=empty_days[code],
        unmatchedExamples=unmatched_examples[code],
        conflictExamples=conflict_examples[code],
        conflictExamplesOmitted=max(0,by_league[code]["conflict"]-len(conflict_examples[code])),
        unmatchedExamplesOmitted=max(0,by_league[code]["unmatched"]-len(unmatched_examples[code])))
        for code in sorted(by_league)}
    return agreed,dict(candidates=len(test),counts=dict(counts),identityDiagnostics=diagnostics,leagues={k:dict(v) for k,v in sorted(by_league.items())},
        requested=len(results),requestErrors=sum(bool(e) for _,e in results.values()),requestLimit=MAX_REQUESTS)

def compare(rows,reader=read):
    test=window(prepare(rows))
    agreed,report=audit(test,reader)
    report.update(mode="frozen_score_outcome_corroboration_research_only",refitted=False,
        trainingHistoryVerification="single_source_only",outcomeVerification="two_provider_score_agreement",
        providersIndependenceEstablished=False,prospectiveValidation=False,productionModelValidated=False,
        existingArchivesModified=False,selectionBiasPossible=True,minimumTest=MIN_TEST,
        status="insufficient_data")
    if len(agreed)>=MIN_TEST:
        report.update(status="evaluated",models={k:evaluate(agreed,m,MODELS["leaguePoisson"]) for k,m in MODELS.items()})
    return report

if __name__=="__main__":
    inventory,rows=build(end=STOP)
    if inventory["successfulSources"]!=inventory["requestedSources"]:raise SystemExit("incomplete CSV sources")
    report=compare(rows)
    report["updatedAt"]=datetime.now(TR).isoformat()
    Path("frozen_score_outcome_corroboration.json").write_text(json.dumps(report,indent=2)+"\n")
    print("FROZEN_SCORE_CORROBORATION",json.dumps(report))
