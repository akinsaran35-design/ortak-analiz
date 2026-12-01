"""Coherent Dixon-Coles and rate calibration on matched prior-only xG forecasts."""
from collections import defaultdict
import math
from extra_league_score_audit import dc_probabilities,dc_tau,MARKETS,paired_date_bootstrap
from score_backtest import score_probability,score_metrics
from league_calibration_research import summarize
from verified_outcome_model_replay import binary_diagnostics

RHOS=(-.15,-.10,-.05,0.,.05)
SCALES=(.85,.90,.95,1.,1.05,1.10,1.15)
LOW=((0,0),(0,1),(1,0),(1,1))

def rates(row,scale=1.):
    return tuple(max(.15,min(4.,scale*(g+x)/2)) for g,x in zip(row[6],row[2]))

def score_rows(rows,scale):
    return [(r[0],*rates(r,scale),*r[4:6]) for r in rows]

def exact_loss(rows,scale,rho):
    scores=score_rows(rows,scale)
    if any(dc_tau(h,a,x,y,rho)<=0 for _,h,a,_,_ in scores for x,y in LOW):
        raise ValueError("invalid correction")
    return -sum(math.log(max(1e-15,score_probability(h,a,x,y,rho))) for _,h,a,x,y in scores)/len(scores)

def compare(train,test,minimum=250):
    report=dict(status="insufficient_data",trainingMatches=len(train),testMatches=len(test),
        independentValidation=False,repeatedHistoricalHoldout=True,productionModelValidated=False,
        automaticApproval=False,usedTestForSelection=False,selectionMetric="exact_score_log_loss")
    if min(len(train),len(test))<minimum:return report
    if max(r[0] for r in train)>=min(r[0] for r in test):raise ValueError("overlapping seasons")
    # Fixed bounds on rates guarantee positive tau for every candidate.
    grid=[dict(scale=s,rho=r,loss=exact_loss(train,s,r)) for s in SCALES for r in RHOS]
    dc=min((c for c in grid if c["scale"]==1.),key=lambda c:(c["loss"],abs(c["rho"])))
    calibrated=min((c for c in grid if c["rho"]==0.),key=lambda c:(c["loss"],abs(c["scale"]-1)))
    joint=min(grid,key=lambda c:(c["loss"],abs(c["scale"]-1),abs(c["rho"])))
    configs={"poisson_xg":dict(scale=1.,rho=0.),"dixon_coles_xg":dc,"calibrated_poisson_xg":calibrated,"calibrated_dc_xg":joint}
    pred={name:[dc_probabilities(*rates(r,c["scale"]),c["rho"]) for r in test] for name,c in configs.items()}
    scores={name:score_metrics(score_rows(test,c["scale"]),c["rho"]) for name,c in configs.items()}
    markets={};paired={}
    for i,m in enumerate(MARKETS):
        y=[int((r[4]+r[5]>=2,r[4]+r[5]>=3,r[4]>0 and r[5]>0)[i]) for r in test]
        markets[m]={name:dict(**summarize(list(zip([p[i] for p in ps],y))),diagnostics=binary_diagnostics([p[i] for p in ps],y)) for name,ps in pred.items()}
        paired[m]={}
        for name,ps in pred.items():
            if name=="poisson_xg":continue
            days=defaultdict(list)
            for row,b,p,z in zip(test,pred["poisson_xg"],ps,y):
                days[row[0].isoformat()].append((b[i]-z)**2-(p[i]-z)**2)
            paired[m][name]=paired_date_bootstrap(days)
    exact_paired={}
    for name,c in configs.items():
        if name=="poisson_xg":continue
        days=defaultdict(list)
        for r in test:
            x,y=r[4:6]
            p=score_probability(*rates(r),x,y,0.)
            q=score_probability(*rates(r,c["scale"]),x,y,c["rho"])
            days[r[0].isoformat()].append(math.log(max(q,1e-15))-math.log(max(p,1e-15)))
        exact_paired[name]=paired_date_bootstrap(days)
    report.update(status="research_only",rhoGrid=list(RHOS),scaleGrid=list(SCALES),
        fittedConfigurations=configs,trainingGrid=grid,marketMetrics=markets,exactScore=scores,
        pairedBrierImprovement=paired,pairedExactLogLossImprovement=exact_paired,
        jointScoreDistributionAvailable=True)
    return report
