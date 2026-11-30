"""Matched exact-score research on six historical leagues; not a live model."""
import math,json
from datetime import date,datetime
from pathlib import Path
from collections import Counter
from extra_league_training_inventory import build
from extra_league_features import feature_rows
from extra_league_retraining import partition,MIN_TRAIN,MIN_TUNE,MIN_TEST
from extra_league_score_audit import paired_date_bootstrap
from score_backtest import score_probability,RHOS
from results_source_pilot import TR

SHARED=(0.,.05,.1,.15,.2)
DISPERSION=(0.,.05,.1,.2,.4)
WEIGHTS=(0.,.25,.5,.75,1.)
def cap(v):return max(.15,min(4.,v))

def prepare(rows):
    scores={(r["league"],r["date"],r["home"],r["away"]):r["score"] for r in rows}
    out=feature_rows(rows)
    for r in out:
        r["observedScore"]=scores[(r["league"],r["date"],r["home"],r["away"])]
    return out

def rates(r,w):
    f=r["features"]
    h,a=cap(f["leagueHomeGoals"]),cap(f["leagueAwayGoals"])
    x=(f["home_last10_goals_for"]+f["away_last10_goals_against"])/2
    y=(f["away_last10_goals_for"]+f["home_last10_goals_against"])/2
    return cap((1-w)*h+w*x),cap((1-w)*a+w*y)

def poisson_mass(mean,k):
    if mean==0:return float(k==0)
    return math.exp(-mean+k*math.log(mean)-math.lgamma(k+1))

def bivariate_score(h,a,i,j,fraction):
    if not 0<=fraction<=.2:raise ValueError("shared fraction")
    c=min(h,a)*fraction
    return math.fsum(poisson_mass(h-c,i-k)*poisson_mass(a-c,j-k)*poisson_mass(c,k)
                     for k in range(min(i,j)+1))

def negative_binomial_mass(mean,k,alpha):
    """Gamma-Poisson predictive mass, variance = mean + alpha * mean**2."""
    if not math.isfinite(mean) or mean<0 or type(k) is not int or k<0 or not math.isfinite(alpha) or not 0<=alpha<=.4:
        raise ValueError("invalid negative binomial parameters")
    if mean==0 or alpha==0:return poisson_mass(mean,k)
    shape=1/alpha
    z=math.log1p(alpha*mean)
    return math.exp(math.lgamma(k+shape)-math.lgamma(shape)-math.lgamma(k+1)
                    -shape*z+k*(math.log(alpha*mean)-z))

def prob(r,model,i,j):
    kind,w,p=model
    h,a=rates(r,w)
    if kind=="bivariate":return bivariate_score(h,a,i,j,p)
    if kind=="negative_binomial":return negative_binomial_mass(h,i,p)*negative_binomial_mass(a,j,p)
    return score_probability(h,a,i,j,p)

def losses(rows,model):
    return [-math.log(max(1e-15,prob(r,model,*r["observedScore"]))) for r in rows]

def evaluate(rows,model,baseline):
    loss=losses(rows,model);base=losses(rows,baseline)
    top1=top3=0;mass=0.;by_day={}
    for r,l,b in zip(rows,loss,base):
        rank=sorted(((prob(r,model,i,j),i,j) for i in range(11) for j in range(11)),
                    key=lambda x:(-x[0],x[1],x[2]))[:3]
        actual=tuple(r["observedScore"])
        top1+=int(actual==rank[0][1:])
        top3+=int(actual in [x[1:] for x in rank])
        mass+=sum(x[0] for x in rank)
        by_day.setdefault(r["date"],[]).append(b-l)
    n=len(rows)
    return dict(matches=n,model=list(model),top1Rate=round(100*top1/n,3),
        top3Rate=round(100*top3/n,3),meanTop3Probability=round(mass/n,6),
        logLoss=round(sum(loss)/n,6),pairedLogLossImprovement=paired_date_bootstrap(by_day))

def compare(rows):
    train,tune,test=partition(rows)
    report=dict(mode="historical_exact_score_research_only",repeatedHoldout=True,
        independentValidation=False,productionModelValidated=False,existingArchivesModified=False,
        xgIncluded=False,trainingSourceVerification="single_source_only",
        trainMatches=len(train),tuneMatches=len(tune),testMatches=len(test),status="insufficient_data")
    if len(train)<MIN_TRAIN or len(tune)<MIN_TUNE or len(test)<MIN_TEST:return report
    baseline=("poisson",0.,0.)
    def choose(models,group):
        return min(models,key=lambda m:sum(losses(group,m)))
    w=choose([("poisson",w,0.) for w in WEIGHTS],train)[1]
    candidates={"leaguePoisson":baseline,"teamPoisson":("poisson",w,0.),
                "dixonColes":choose([("poisson",w,rho) for rho in RHOS],train),
                "bivariate":choose([("bivariate",w,p) for p in SHARED],train),
                "negativeBinomial":choose([("negative_binomial",w,p) for p in DISPERSION],train)}
    selected=min(candidates,key=lambda name:sum(losses(tune,candidates[name])))
    report.update(status="evaluated",selectedOnTune=selected,weights=list(WEIGHTS),
        sharedFractions=list(SHARED),rhoGrid=list(RHOS),dispersionGrid=list(DISPERSION),
        testLeagueCounts=dict(Counter(r["league"] for r in test)),
        models={name:evaluate(test,m,baseline) for name,m in candidates.items()})
    return report

if __name__=="__main__":
    inventory,rows=build()
    if inventory["successfulSources"]!=inventory["requestedSources"]:raise SystemExit("incomplete sources")
    report=compare(prepare(rows))
    report["updatedAt"]=datetime.now(TR).isoformat()
    Path("exact_score_distribution_research.json").write_text(json.dumps(report,indent=2)+"\n")
    print("EXACT_SCORE_DISTRIBUTION",json.dumps(report))
    if report["status"]!="evaluated":raise SystemExit("insufficient historical data")
