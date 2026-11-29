"""Historical exact-score comparison. Fixed chronological holdout; research only."""
import math
from datetime import date
from collections import defaultdict

RHOS=(-.15,-.10,-.05,0.,.05)
MIN_TRAIN=100
MIN_TEST=50

def correction(h,a,i,j,rho):
    return {(0,0):1-h*a*rho,(0,1):1+h*rho,(1,0):1+a*rho,(1,1):1-rho}.get((i,j),1.)

def score_probability(h,a,i,j,rho):
    tau=correction(h,a,i,j,rho)
    if tau<=0: return 0.
    return math.exp(-h-a+i*math.log(h)+j*math.log(a)-math.lgamma(i+1)-math.lgamma(j+1))*tau

def log_loss(rows,rho):
    return -sum(math.log(max(1e-15,score_probability(h,a,hg,ag,rho))) for _,h,a,hg,ag in rows)/len(rows)

def score_metrics(rows,rho):
    top1=top3=0
    mass=0.
    for _,h,a,hg,ag in rows:
        # Rates are capped at 4; the top three are within this grid.
        ranks=sorted(((score_probability(h,a,i,j,rho),i,j) for i in range(11) for j in range(11)),key=lambda x:(-x[0],x[1],x[2]))[:3]
        top1+=int((hg,ag)==ranks[0][1:])
        top3+=int((hg,ag) in [x[1:] for x in ranks])
        mass+=sum(x[0] for x in ranks)
    n=len(rows)
    return dict(tested=n,top1Correct=top1,top3Correct=top3,top1Rate=round(100*top1/n,3),top3Rate=round(100*top3/n,3),meanTop3Probability=round(mass/n,6),logLoss=round(log_loss(rows,rho),6))

def compare(rows):
    """Input rows contain date, strictly prior-data rates and observed scores."""
    clean=[]
    for d,h,a,hg,ag in rows:
        if not isinstance(d,date) or not all(type(v) in (int,float) and math.isfinite(v) and .15<=v<=4 for v in (h,a)) or not all(type(v) is int and v>=0 for v in (hg,ag)):
            raise ValueError("invalid historical score row")
        clean.append((d,h,a,hg,ag))
    dates=sorted({x[0] for x in clean})
    if len(dates)<2:return dict(status="insufficient_data",available=len(clean))
    cutoff=dates[int(len(dates)*.7)]
    train=[x for x in clean if x[0]<cutoff]
    test=[x for x in clean if x[0]>=cutoff]
    base=dict(train=len(train),test=len(test),cutoff=cutoff.isoformat(),testStart=min(x[0] for x in test).isoformat(),trainEnd=max(x[0] for x in train).isoformat(),status="research_only")
    if len(train)<MIN_TRAIN or len(test)<MIN_TEST:return dict(base,status="insufficient_data")
    fitted=min(RHOS,key=lambda r:(log_loss(train,r),abs(r)))
    return dict(base,fittedRho=fitted,rhoGrid=list(RHOS),poisson=score_metrics(test,0.),fixedDixonColes=score_metrics(test,-.05),fittedDixonColes=score_metrics(test,fitted))

def build(by_league):
    return dict(version="1.0",mode="historical_research_only",modelCalibrated=False,liveEnabled=False,method="Chronological 70/30 split by distinct match dates. Rates use only earlier match dates. Rho fitted on training only; all models evaluated on identical held-out matches.",sourceVerification="single_source_historical",overall=compare([row for rows in by_league.values() for row in rows]),leagues={code:compare(rows) for code,rows in by_league.items()})
