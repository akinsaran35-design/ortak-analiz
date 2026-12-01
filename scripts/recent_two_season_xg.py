"""Understat archive: bounded two completed seasons, research only."""
import csv,io,json,math,re,hashlib
from collections import Counter,defaultdict
from datetime import date,datetime
from pathlib import Path
from results_source_pilot import read,TR
from nine_league_results_pilot import SOURCES
from xgmind_source_audit import result_key,SPORTS
from extra_league_training_inventory import fetch_season
from statsbomb_xg_research import replay,evaluate,MIN_TEST,MIN_LEAGUE_TEST
from team_strength_research import probability
from league_calibration_research import summarize
from extra_league_score_audit import paired_date_bootstrap
from verified_outcome_model_replay import binary_diagnostics
BASE="https://www.xgtables.io/history"
LEAGUES={"en.1":("epl",380),"es.1":("la-liga",380),"it.1":("serie-a",380),
         "de.1":("bundesliga",306),"fr.1":("ligue-1",306)}
YEARS=(2024,2025)
REQUIRED={"fixture_id","understat_id","date","home","away","score","home_published_xg","away_published_xg","totals_unreliable","result_note"}
# Scope these known club name variants to this research source only.
# PR496 run 46613796603 identified affected identities; require exact score/date after normalization.
ALIASES={
    "en.1":{"wolves":"wolverhampton wanderers","wolverhampton":"wolverhampton wanderers"},
    "es.1":{"valladolid":"real valladolid","oviedo":"real oviedo"},
    "de.1":{"borussia m gladbach":"borussia monchengladbach","m gladbach":"borussia monchengladbach",
            "monchengladbach":"borussia monchengladbach","mainz 05":"mainz","fsv mainz 05":"mainz",
            "1 fsv mainz 05":"mainz","rasenballsport leipzig":"rb leipzig","leipzig":"rb leipzig",
            "cologne":"koln","1 fc koln":"koln","fc koln":"koln"},
    "fr.1":{"st etienne":"saint etienne","as saint etienne":"saint etienne"},
}
def canonical(code,name):
    n=result_key(name,code,SPORTS[code])
    return ALIASES.get(code,{}).get(n,n)
def parse(raw,code,year):
    if not isinstance(raw,bytes) or not 0<len(raw)<=2_000_000:raise ValueError("CSV size")
    reader=csv.DictReader(io.StringIO(raw.decode("utf-8-sig")))
    if not REQUIRED.issubset(reader.fieldnames or []) or len(set(reader.fieldnames))!=len(reader.fieldnames):raise ValueError("CSV schema")
    ids=Counter();grouped=defaultdict(list);counts=Counter()
    for r in reader:
        counts["raw"]+=1
        mid=r.get("understat_id")
        ids[mid]+=1
        try:
            if None in r or not mid or not mid.isascii() or not mid.isdigit() or int(mid)<=0:raise ValueError("id")
            d=date.fromisoformat(r["date"])
            h,a=canonical(code,r["home"]),canonical(code,r["away"])
            m=re.fullmatch(r"\s*(\d+)\s*[-–—:]\s*(\d+)\s*",r["score"])
            if not m or not date(year,7,1)<=d<date(year+1,7,1) or not h or not a or h==a:raise ValueError("identity")
            hg,ag=map(int,m.groups())
            vals=None
            if r["totals_unreliable"].strip().lower() in ("","0","false","no"):
                try:
                    p=tuple(float(r[k]) for k in ("home_published_xg","away_published_xg"))
                    if all(math.isfinite(v) and v>=0 for v in p):vals=p
                except (ValueError,TypeError):pass
            if r["result_note"].strip():counts["flaggedResult"]+=1
            grouped[(d,h,a)].append((mid,hg,ag,vals,bool(r["result_note"].strip())))
        except (ValueError,TypeError,KeyError,AttributeError):counts["invalid"]+=1
    rows={}
    for key,items in grouped.items():
        if len(items)!=1 or ids[items[0][0]]!=1:
            counts["ambiguous"]+=len(items);continue
        mid,hg,ag,xg,flag=items[0]
        if flag:continue
        rows[key]=(int(mid),hg,ag,xg)
    return rows,dict(counts)
def reconcile(rows,reference,code):
    ref=defaultdict(list)
    for r in reference:
        ref[(date.fromisoformat(r["date"]),canonical(code,r["home"]),canonical(code,r["away"]))].append(tuple(r["score"]))
    matched=[];counts=Counter();missing=[]
    for (d,h,a),(mid,hg,ag,xg) in sorted(rows.items()):
        k=(d,h,a)
        if len(ref[k])!=1:
            reason="ambiguousReference" if ref[k] else "unmatched"
            counts[reason]+=1
            if len(missing)<30:missing.append(dict(date=d.isoformat(),home=h,away=a,reason=reason))
        elif ref[k][0]!=(hg,ag):counts["scoreConflict"]+=1
        else:
            matched.append((d,mid,h,a,hg,ag,xg));counts["scoreAgreed"]+=1
            if xg is not None:counts["reportedXgPairs"]+=1
    return matched,dict(counts),missing
# Predetermined grid and minimum Brier improvement, no evaluation-season tuning.
WEIGHTS=(0.,.25,.5,.75,1.)
MARKETS=("over15","over25","btts")
MIN_GAIN=.001
def candidate_probability(row,i,w):
    return probability(tuple((1-w)*g+w*x for g,x in zip(row[6],row[2])),i)
def outcome(row,i):
    h,a=row[4:6]
    return int((h+a>=2,h+a>=3,h>0 and a>0)[i])
def season_weight_selection(tune,test,minimum=MIN_TEST):
    report=dict(status="insufficient_data",tuningMatches=len(tune),testMatches=len(test),
        tuningSeason=2024,testSeason=2025,weightGrid=list(WEIGHTS),minimumTuneBrierGain=MIN_GAIN,
        repeatedHistoricalHoldout=True,independentValidation=False,automaticApproval=False,
        productionModelValidated=False)
    if min(len(tune),len(test))<minimum:return report
    if max(r[0] for r in tune)>=min(r[0] for r in test):
        raise ValueError("overlapping tuning and evaluation dates")
    selected={};markets={}
    for i,name in enumerate(MARKETS):
        def loss(w):
            return sum((candidate_probability(r,i,w)-outcome(r,i))**2 for r in tune)/len(tune)
        losses={w:loss(w) for w in WEIGHTS}
        best=min(WEIGHTS,key=lambda w:(losses[w],w))
        w=best if losses[0.]-losses[best]>=MIN_GAIN else 0.
        selected[name]=w
        y=[outcome(r,i) for r in test]
        base=[candidate_probability(r,i,0.) for r in test]
        fixed=[candidate_probability(r,i,.5) for r in test]
        pred=[candidate_probability(r,i,w) for r in test]
        def paired(reference):
            days=defaultdict(list)
            for r,b,p,z in zip(test,reference,pred,y):
                days[r[0].isoformat()].append((b-z)**2-(p-z)**2)
            return paired_date_bootstrap(days)
        markets[name]=dict(selectedWeight=w,tuningBrierByWeight={str(k):v for k,v in losses.items()},
            baseline=summarize(list(zip(base,y))),fixedBlend=summarize(list(zip(fixed,y))),
            selected=summarize(list(zip(pred,y))),selectedDiagnostics=binary_diagnostics(pred,y),
            pairedAgainstBaseline=paired(base),pairedAgainstFixed=paired(fixed))
    # Separate market weights are diagnostic, not a coherent joint score distribution.
    incoherent=0
    for row in test:
        p=[candidate_probability(row,i,selected[m]) for i,m in enumerate(MARKETS)]
        incoherent+=p[0]+1e-12<max(p[1],p[2])
    report.update(status="research_only",selectedWeights=selected,markets=markets,
        probabilityOrderViolations=incoherent,jointScoreDistributionAvailable=False)
    return report

def build(reader=read,include_ml=False):
    coverage=[];pools=defaultdict(list);rich=defaultdict(list);bayes=defaultdict(list);leagues=[]
    for code,(slug,expected) in LEAGUES.items():
        for year in YEARS:
            url=f"{BASE}/{slug}/{year}/fixtures.csv"
            item=dict(league=code,season=year,source=url,expectedMatches=expected)
            try:
                raw=reader(url);rows,counts=parse(raw,code,year)
                ref,status=fetch_season((code,SOURCES[code][0],year),reader)
                if status["error"]:raise ValueError("reference source error: "+status["error"])
                matched,agreement,missing=reconcile(rows,ref,code)
                item.update(sha256=hashlib.sha256(raw).hexdigest(),parsed=len(rows),referenceRows=len(ref),
                    unknownSourceTeams=sorted({t for k in rows for t in k[1:]}-{canonical(code,r[s]) for r in ref for s in ("home","away")}),
                    referenceTeams=sorted({canonical(code,r[s]) for r in ref for s in ("home","away")}),
                    parseCounts=counts,agreement=agreement,unresolvedExamples=missing)
                # Incomplete or conflicting cohorts are not silently used for evaluation.
                ready=(len(matched)>=.95*expected and agreement.get("reportedXgPairs",0)>=.95*expected
                       and agreement.get("scoreConflict",0)==0)
                predictions=replay(matched) if ready else []
                item.update(status="evaluated" if ready else "coverage_gate_failed",testRows=len(predictions))
                if ready and include_ml:
                    from recent_xg_ml import enrich
                    extended=enrich(matched,ref,code,canonical)
                    if [r[:7] for r in extended]!=predictions:raise ValueError("matched feature cohort changed")
                    rich[year].extend(extended)
                if ready:
                    from recent_xg_bayes import candidates
                    b=candidates(matched)
                    if [r for r,_ in b]!=predictions:raise ValueError("Bayes matched cohort changed")
                    bayes[year].extend(b)
                    pools[year].extend(predictions)
                leagues.append(dict(league=code,season=year,comparison=evaluate(predictions,minimum=MIN_LEAGUE_TEST)))
            except (OSError,ValueError,TypeError,KeyError,AttributeError) as exc:
                item.update(status="source_error",error=str(exc))
            coverage.append(item)
    report=dict(mode="two_completed_seasons_historical_research",seasons=list(YEARS),coverage=coverage,
        attribution="Understat, via xGTables historical archive",scoreReference="Football-Data.co.uk",
        perSeason={str(y):evaluate(pools[y]) for y in YEARS},
        seasonWeightSelection=season_weight_selection(pools[2024],pools[2025]) if all(c['status']=='evaluated' for c in coverage) else dict(status='coverage_gate_failed',productionModelValidated=False),
        leagueSeasonEvidence=leagues,allCohortsPassed=all(c["status"]=="evaluated" for c in coverage),
        pairedXgValuesIndependentlyVerified=False,upstreamRightsVerified=False,
        priorOnly=True,historyResetEachSeason=True,weightsFixedBeforeTest=True,
        prospectiveValidation=False,productionModelValidated=False,usedForTraining=False,
        existingArchivesModified=False)
    from recent_xg_dc import compare as compare_dc
    report['dixonColesXg']=compare_dc(pools[2024],pools[2025]) if report['allCohortsPassed'] else dict(status='coverage_gate_failed',productionModelValidated=False)
    from recent_xg_bayes import compare as compare_bayes
    report['bayesXgStrength']=compare_bayes(bayes[2024],bayes[2025]) if report['allCohortsPassed'] else dict(status='coverage_gate_failed',productionModelValidated=False)
    if include_ml:
        from recent_xg_ml import compare
        report["mlAblation"]=compare(rich[2024],rich[2025],extended=True,strength=True) if report["allCohortsPassed"] else dict(status="coverage_gate_failed",productionModelValidated=False)
        report["usedForTraining"]=report["mlAblation"]["status"]=="research_only"
        report["trainingScope"]="historical_research_only"
        from recent_xg_feature_selection import select
        report["featureSelection"]=select(rich[2024],rich[2025]) if report["allCohortsPassed"] else dict(status="coverage_gate_failed",productionModelValidated=False)
    return report
if __name__=="__main__":
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument("--ml",action="store_true")
    args=parser.parse_args()
    report=build(include_ml=args.ml);report["updatedAt"]=datetime.now(TR).isoformat()
    Path("recent_two_season_xg.json").write_text(json.dumps(report,indent=2)+"\n")
    print("RECENT_TWO_SEASON_XG",json.dumps(report))
    if not report["allCohortsPassed"] or any(x["status"]!="research_only" for x in report["perSeason"].values()) or report["seasonWeightSelection"]["status"]!="research_only" or report["dixonColesXg"]["status"]!="research_only" or report["bayesXgStrength"]["status"]!="research_only":
        raise SystemExit("incomplete two-season coverage; inspect report")
    if args.ml and (report["mlAblation"]["status"]!="research_only" or report["featureSelection"]["status"]!="research_only"):
        raise SystemExit("ML comparison incomplete; inspect report")
