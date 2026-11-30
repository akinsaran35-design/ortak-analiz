"""Alternative source evidence for unresolved 2023/24 training scores only."""
import json,hashlib
from collections import Counter,defaultdict
from datetime import datetime,date
from pathlib import Path
from backtest import team
from fixture_schema import matches_in,final_score
from frozen_score_outcome_corroboration import audit,identity
from openfootball_score_audit import ALIASES,normalize
from training_history_score_corroboration import START,STOP,key
from extra_league_training_inventory import fetch_season,deduplicate
from exact_score_distribution_research import prepare
from results_source_pilot import read,TR

SOURCES={"sco.1":"SC0","ger.2":"D2"}
# Published season JSON links verified against the OpenFootball country indexes.
SEASON_URLS={
    "ger.2":"https://openfootball.github.io/deutschland/2023-24_2-bundesliga2.json",
    "sco.1":"https://openfootball.github.io/europe/scotland_2023-24_sco1.json",
}
# Names observed in country archive and primary roster, run 46500794677.
SEASON_ALIASES={"ger.2":{"hamburger sv":"hamburg","sv 07 elversberg":"elversberg",
    "hertha bsc":"hertha","1 fc kaiserslautern":"kaiserslautern",
    "eintracht braunschweig":"braunschweig"}}
def alternative_key(code,day,h,a):
    aliases={**ALIASES.get(code,{}),**SEASON_ALIASES.get(code,{})}
    return identity(code,day,aliases.get(normalize(h),h),aliases.get(normalize(a),a))

def historical_final_score(row,code):
    """Only the reviewed closed-season league archives encode goalless draws as [0,0].
    Do not generalize to other list scores or live fixtures.
    """
    result=final_score(row)
    if result is not None:return result
    value=row.get("score")
    if (code in SEASON_URLS and isinstance(value,list) and len(value)==2
            and all(type(n) is int and n==0 for n in value)):
        return [0,0]
    return None

def index(raw,code):
    out=defaultdict(list)
    for r in matches_in(json.loads(raw)):
        try:
            day=date.fromisoformat(r["date"]).isoformat()
            if not START.isoformat()<=day<STOP.isoformat():continue
            k=alternative_key(code,day,team(r.get("team1")),team(r.get("team2")))
            if not k[1] or not k[2] or k[1]==k[2]:continue
            out[k].append(historical_final_score(r,code))
        except (ValueError,KeyError,TypeError,AttributeError):continue
    return out

def compare_unresolved(rows,reference,code):
    groups=defaultdict(list)
    for r in rows:groups[identity(code,r["date"],r["home"],r["away"])].append(r)
    counts=Counter();agreed=[];unknown=Counter();residual=[]
    reference_dates={k[0] for k in reference}
    teams={x for k in reference for x in k[1:]}
    for k,items in groups.items():
        scores=reference.get(k,[])
        if len(items)!=1 or len(scores)>1:status="ambiguous"
        elif not scores or scores[0] is None:
            status="unmatched"
            for name in set(k[1:])-teams:unknown[name]+=len(items)
        elif list(items[0]["observedScore"])!=scores[0]:status="conflict"
        else:
            status="corroborated"
            agreed.append(items[0])
        if status!="corroborated" and len(residual)<100:
            residual.append(dict(date=k[0],home=k[1],away=k[2],status=status,
                referenceDatePresent=k[0] in reference_dates,exactIdentityPresent=bool(scores),
                fullTimeScorePresent=len(scores)==1 and scores[0] is not None,
                missingReferenceTeams=sorted(set(k[1:])-teams)))
        counts[status]+=len(items)
    return agreed,dict(counts=dict(counts),unknownPrimaryTeams=dict(unknown),
                        referenceTeamNames=sorted(teams),referenceIdentities=len(reference),
                        residualFixtures=residual,residualFixturesOmitted=max(0,sum(v for k,v in counts.items() if k!="corroborated")-len(residual)))

def build(reader=read):
    leagues={};total=Counter()
    for code,csv_code in SOURCES.items():
        rows,source=fetch_season((code,csv_code,START.year),reader,end=STOP)
        if source["error"]:
            leagues[code]=dict(csvError=source["error"]);continue
        rows,dups,conflicts=deduplicate(rows)
        labels={key(r) for r in prepare(rows)}
        missing=[]
        agreed,report=audit([dict(r,observedScore=r["score"]) for r in rows],reader,unresolved=missing)
        url=SEASON_URLS[code]
        extra=[];alt=dict(counts={},source=url,error=None)
        try:
            raw=reader(url)
            extra,evidence=compare_unresolved(missing,index(raw,code),code)
            alt.update(evidence,sha256=hashlib.sha256(raw).hexdigest())
        except (OSError,ValueError,TypeError,KeyError,AttributeError) as exc:
            alt["error"]=type(exc).__name__
        initial={key(r) for r in agreed}
        additional={key(r) for r in extra}-initial
        result=dict(rawCandidates=len(rows),trainingLabels=len(labels),espnAgreed=len(initial),
            espnUnmatched=len(missing),additionalScoreAgreements=len(additional),
            espnTrainingLabels=len(labels&initial),additionalTrainingLabels=len(labels&additional),
            combinedTrainingLabels=len(labels&(initial|additional)),alternative=alt,
            espnCounts=report["counts"],duplicateIdentitiesExcluded=dups,conflictingIdentitiesExcluded=conflicts)
        leagues[code]=result
        total.update({k:v for k,v in result.items() if type(v) is int})
    return dict(mode="historical_alternative_score_evidence_only",leagues=leagues,totals=dict(total),
        alternativeUpstreamIndependenceEstablished=False,exactIdentityOnly=True,
        noConflictOverride=True,refitted=False,productionModelValidated=False,existingArchivesModified=False)

if __name__=="__main__":
    r=build()
    r["updatedAt"]=datetime.now(TR).isoformat()
    Path("training_score_openfootball_fallback.json").write_text(json.dumps(r,indent=2)+"\n")
    print("TRAINING_SCORE_OPENFOOTBALL",json.dumps(r))
