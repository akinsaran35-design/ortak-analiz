"""Empirical-Bayes venue attack/defence shrinkage, matched historical xG research."""
from collections import defaultdict
import math
from statsbomb_xg_research import replay
from recent_xg_dc import rates
from team_strength_research import probability
from extra_league_score_audit import MARKETS,paired_date_bootstrap
from league_calibration_research import summarize
from verified_outcome_model_replay import binary_diagnostics

PRIORS=(5,10,20)
WEIGHTS=(0.,.5)
WINDOW=20

def posterior(observations,league_mean,strength):
    return strength*league_mean+sum(observations),strength+len(observations)

def intensity(attack,defence,league_mean):
    """Product of independent Gamma factors, moment-matched to one Gamma.
    This is an approximation, not a full hierarchical posterior."""
    sa,ra=attack;sd,rd=defence
    mean=max(.15,min(4.,(sa/ra)*(sd/rd)/league_mean))
    shape=1/(1/sa+1/sd+1/(sa*sd))
    return mean,shape

def candidates(matches):
    """Generate every fixed candidate before observing the target day's results."""
    eligible={(r[0],r[7],r[8]):r[:7] for r in replay(matches,with_identity=True)}
    days=defaultdict(list)
    for d,mid,h,a,hg,ag,xg in matches:days[d].append((mid,h,a,hg,ag,xg))
    league=defaultdict(list);history=defaultdict(list);out=[]
    for d,batch in sorted(days.items()):
        for mid,h,a,hg,ag,xg in sorted(batch):
            key=(d,h,a)
            if key not in eligible:continue
            models={}
            for w in WEIGHTS:
                lg=league[w][-300:]
                means=tuple(max(.15,sum(v[i] for v in lg)/len(lg)) for i in (0,1)) if lg else (1.4,1.1)
                for n in PRIORS:
                    pair=[]
                    for i,(attack,defence) in enumerate((((h,"home","for"),(a,"away","against")),
                                                         ((a,"away","for"),(h,"home","against")))):
                        p=posterior(history[(w,*attack)][-WINDOW:],means[i],n)
                        q=posterior(history[(w,*defence)][-WINDOW:],means[i],n)
                        pair.append(intensity(p,q,means[i]))
                    models[(n,w)]=tuple(pair)
            out.append((eligible[key],models))
        for mid,h,a,hg,ag,xg in sorted(batch):
            for w in WEIGHTS:
                # Fractional xG contributes pseudo-counts; absent xG uses observed goals.
                v=tuple((1-w)*g+w*x for g,x in zip((hg,ag),xg)) if xg is not None else (hg,ag)
                league[w].append(v)
                for team,venue,gf,ga in ((h,"home",*v),(a,"away",v[1],v[0])):
                    history[(w,team,venue,"for")].append(gf)
                    history[(w,team,venue,"against")].append(ga)
    return out

def mass(mean,shape,k):
    if shape is None:return math.exp(-mean+k*math.log(mean)-math.lgamma(k+1))
    p=shape/(shape+mean)
    return math.exp(math.lgamma(k+shape)-math.lgamma(shape)-math.lgamma(k+1)+shape*math.log(p)+k*math.log1p(-p))

def distribution(item,config):
    row,models=item
    if config is None:return tuple((v,None) for v in rates(row))
    n,w,predictive=config
    return tuple((m,s if predictive else None) for m,s in models[(n,w)])

def score_mass(pair,h,a):
    return mass(*pair[0],h)*mass(*pair[1],a)

def markets(pair):
    h,a=[[mass(*p,k) for k in range(3)] for p in pair]
    p0=h[0]*a[0];p1=h[1]*a[0]+h[0]*a[1];p2=h[2]*a[0]+h[1]*a[1]+h[0]*a[2]
    return tuple(max(0.,min(1.,v)) for v in (1-p0-p1,1-p0-p1-p2,(1-h[0])*(1-a[0])))

def exact_loss(items,config):
    return -sum(math.log(max(1e-15,score_mass(distribution(it,config),*it[0][4:6]))) for it in items)/len(items)

def compare(train,test,minimum=250):
    report=dict(status="insufficient_data",trainingMatches=len(train),testMatches=len(test),
        repeatedHistoricalHoldout=True,independentValidation=False,productionModelValidated=False,
        automaticApproval=False,usedTestForSelection=False,selectionMetric="exact_score_log_loss",
        priorStrengths=list(PRIORS),xgPseudoCountWeights=list(WEIGHTS),venueHistoryWindow=WINDOW,
        posteriorApproximation="independent Gamma attack and defence factors, moment-matched Gamma-Poisson",
        fractionalXgIsPseudoLikelihood=True,historyResetEachSeason=True)
    if min(len(train),len(test))<minimum:return report
    if max(it[0][0] for it in train)>=min(it[0][0] for it in test):raise ValueError("overlapping seasons")
    grid=[(n,w,p) for n in PRIORS for w in WEIGHTS for p in (False,True)]
    losses={c:exact_loss(train,c) for c in grid}
    baseline_loss=exact_loss(train,None)
    best=min(grid,key=lambda c:(losses[c],c))
    selected=best if baseline_loss-losses[best]>=.001 else None
    configs={"poisson_xg":None,"selected":selected,
        "bayes_goals":min((c for c in grid if c[1]==0 and c[2]),key=lambda c:(losses[c],c)),
        "bayes_xg":min((c for c in grid if c[1]==.5 and c[2]),key=lambda c:(losses[c],c)),
        "shrinkage_poisson_xg":min((c for c in grid if c[1]==.5 and not c[2]),key=lambda c:(losses[c],c))}
    def details(c):
        return dict(priorMatches=c[0],xgWeight=c[1],gammaPredictive=c[2],trainingLogLoss=losses[c]) if c is not None else dict(model="fixed_poisson_xg",trainingLogLoss=baseline_loss)
    predictions={name:[markets(distribution(it,c)) for it in test] for name,c in configs.items()}
    metrics={};paired={};exact={};score_paired={}
    for i,m in enumerate(MARKETS):
        y=[int((it[0][4]+it[0][5]>=2,it[0][4]+it[0][5]>=3,it[0][4]>0 and it[0][5]>0)[i]) for it in test]
        metrics[m]={name:dict(**summarize(list(zip([p[i] for p in ps],y))),diagnostics=binary_diagnostics([p[i] for p in ps],y)) for name,ps in predictions.items()}
        paired[m]={}
        for name,ps in predictions.items():
            if name=="poisson_xg":continue
            days=defaultdict(list)
            for it,b,p,z in zip(test,predictions["poisson_xg"],ps,y):
                days[it[0][0].isoformat()].append((b[i]-z)**2-(p[i]-z)**2)
            paired[m][name]=paired_date_bootstrap(days)
    for name,c in configs.items():
        top1=top3=0;days=defaultdict(list)
        for it in test:
            pair=distribution(it,c);actual=it[0][4:6]
            # Each marginal mode is <= mean <= 4; top three are within 0..10.
            h,a=[[mass(*p,k) for k in range(11)] for p in pair]
            ranks=sorted(((u*v,i,j) for i,u in enumerate(h) for j,v in enumerate(a)),key=lambda r:(-r[0],r[1],r[2]))[:3]
            top1+=actual==ranks[0][1:];top3+=actual in [r[1:] for r in ranks]
            q=score_mass(pair,*actual);b=score_mass(distribution(it,None),*actual)
            days[it[0][0].isoformat()].append(math.log(max(q,1e-15))-math.log(max(b,1e-15)))
        exact[name]=dict(tested=len(test),top1Rate=100*top1/len(test),top3Rate=100*top3/len(test),logLoss=exact_loss(test,c))
        if name!="poisson_xg":score_paired[name]=paired_date_bootstrap(days)
    report.update(status="research_only",trainingGrid=[details(c) for c in grid],
        fittedConfigurations={k:details(v) for k,v in configs.items()},marketMetrics=metrics,
        exactScore=exact,pairedBrierImprovement=paired,pairedExactLogLossImprovement=score_paired,
        jointScoreDistributionAvailable=True)
    return report
