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
    from extra_league_training_inventory import deduplicate
    from collections import defaultdict
    unique,_,_=deduplicate(rows)
    days=defaultdict(list)
    targets=defaultdict(list)
    for r in unique:
        if r.get("verification")=="single_source_only":days[r["date"]].append(r)
    for r in out:targets[r["date"]].append(r)
    elo=defaultdict(lambda:1500.)
    for day,group in sorted(days.items()):
        for r in targets[day]:
            l,h,a=r["league"],r["home"],r["away"]
            r["features"]["eloGap"]=elo[l,h]-elo[l,a]
            r["observedScore"]=scores[(l,day,h,a)]
        changes=defaultdict(float)
        for r in group:
            l,h,a=r["league"],r["home"],r["away"]
            x,y=r["score"]
            expected=1/(1+10**((elo[l,a]-elo[l,h]-60)/400))
            delta=20*((1 if x>y else .5 if x==y else 0)-expected)
            changes[l,h]+=delta
            changes[l,a]-=delta
        for k,v in changes.items():elo[k]+=v
    return out

def rates(r,w):
    f=r["features"]
    h,a=cap(f["leagueHomeGoals"]),cap(f["leagueAwayGoals"])
    x=(f["home_last10_goals_for"]+f["away_last10_goals_against"])/2
    y=(f["away_last10_goals_for"]+f["home_last10_goals_against"])/2
    return cap((1-w)*h+w*x),cap((1-w)*a+w*y)

VENUE_PRIOR=5
def venue_rates(r,w):
    """Venue-specific attack and opposition defence; shrink sparse history to league means."""
    f=r["features"]
    h,a=cap(f["leagueHomeGoals"]),cap(f["leagueAwayGoals"])
    def shrunk(prefix,direction,prior):
        n=f.get(prefix+"_last10_goals_sample",0)
        v=f.get(prefix+"_last10_goals_"+direction)
        if not n or v is None:return prior
        return (n*v+VENUE_PRIOR*prior)/(n+VENUE_PRIOR)
    ha=shrunk("homeVenue","for",h)
    ad=shrunk("awayVenue","against",h)
    aa=shrunk("awayVenue","for",a)
    hd=shrunk("homeVenue","against",a)
    return cap((1-w)*h+w*ha*ad/h),cap((1-w)*a+w*aa*hd/a)

def weighted_venue_rates(r,w):
    """Recent five matches get extra weight; opposing attack/defence are combined."""
    f=r["features"]
    h,a=cap(f["leagueHomeGoals"]),cap(f["leagueAwayGoals"])
    def blend(prefix,direction,prior):
        n=f.get(prefix+"_last10_goals_sample",0)
        v=f.get(prefix+"_last10_goals_"+direction)
        n5=f.get(prefix+"_last5_goals_sample",0)
        v5=f.get(prefix+"_last5_goals_"+direction)
        if not n or v is None:return prior
        extra=n5 if n5 and v5 is not None else 0
        return (n*v+extra*(v5 if extra else 0)+VENUE_PRIOR*prior)/(n+extra+VENUE_PRIOR)
    ha=blend("homeVenue","for",h)
    ad=blend("awayVenue","against",h)
    aa=blend("awayVenue","for",a)
    hd=blend("homeVenue","against",a)
    return cap((1-w)*h+w*ha*ad/h),cap((1-w)*a+w*aa*hd/a)

def hybrid_rates(r,w):
    """Combine venue-specific opposition defence with recent overall form."""
    h,a=weighted_venue_rates(r,w)
    x,y=rates(r,w)
    return cap(math.sqrt(h*x)),cap(math.sqrt(a*y))

def enriched_rates(r,w,shots=False):
    f=r["features"]
    h,a=hybrid_rates(r,w)
    gap=max(-400,min(400,f.get("eloGap",0)))
    h,a=h*math.exp(w*gap/800),a*math.exp(-w*gap/800)
    if shots:
        def shot_rate(side,opp):
            keys=[side+"_last10_shotsOnTarget_for",opp+"_last10_shotsOnTarget_against"]
            vals=[f.get(k) for k in keys]
            samples=[f.get(side+"_last10_shotsOnTarget_sample",0),f.get(opp+"_last10_shotsOnTarget_sample",0)]
            if any(v is None for v in vals) or min(samples)<5:return None
            return .28*sum(vals)/2
        x,y=shot_rate("home","away"),shot_rate("away","home")
        if x is not None:h=(1-w/2)*h+w/2*x
        if y is not None:a=(1-w/2)*a+w/2*y
    return cap(h),cap(a)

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
    h,a=enriched_rates(r,w,kind=="elo_shots") if kind in ("elo","elo_shots") else hybrid_rates(r,w) if kind=="hybrid" else weighted_venue_rates(r,w) if kind=="weighted_venue" else venue_rates(r,w) if kind=="venue" else rates(r,w)
    if kind=="bivariate":return bivariate_score(h,a,i,j,p)
    if kind=="negative_binomial":return negative_binomial_mass(h,i,p)*negative_binomial_mass(a,j,p)
    return score_probability(h,a,i,j,p)

def losses(rows,model):
    return [-math.log(max(1e-15,prob(r,model,*r["observedScore"]))) for r in rows]

def top_scores(r,model):
    return sorted(((prob(r,model,i,j),i,j) for i in range(11) for j in range(11)),
                  key=lambda x:(-x[0],x[1],x[2]))[:3]

def coverage_calibration(pairs):
    bins=[]
    for i in range(5):
        group=[(p,y) for p,y in pairs if min(4,int(p*5))==i]
        if group:
            bins.append(dict(lower=i/5,upper=(i+1)/5,matches=len(group),
                meanProbability=sum(p for p,y in group)/len(group),
                observedFrequency=sum(y for p,y in group)/len(group)))
    n=len(pairs)
    return dict(matches=n,brier=sum((p-y)**2 for p,y in pairs)/n if n else None,
                bins=bins)

def evaluate(rows,model,baseline):
    loss=losses(rows,model);base=losses(rows,baseline)
    top1=top2=top3=0;mass=0.;by_day={};top1_pairs=[];top2_pairs=[];top3_pairs=[];paired_top3={}
    for r,l,b in zip(rows,loss,base):
        rank=top_scores(r,model)
        actual=tuple(r["observedScore"])
        hit1=int(actual==rank[0][1:])
        hit2=int(actual in [x[1:] for x in rank[:2]])
        hit3=int(actual in [x[1:] for x in rank])
        base_hit3=int(actual in [x[1:] for x in top_scores(r,baseline)])
        p3=sum(x[0] for x in rank)
        top1+=hit1
        top2+=hit2
        top2_pairs.append((sum(x[0] for x in rank[:2]),hit2))
        top3+=hit3
        mass+=p3
        top1_pairs.append((rank[0][0],hit1))
        top3_pairs.append((p3,hit3))
        paired_top3.setdefault(r["date"],[]).append(hit3-base_hit3)
        by_day.setdefault(r["date"],[]).append(b-l)
    n=len(rows)
    return dict(matches=n,model=list(model),top1Rate=round(100*top1/n,3),
        top2Rate=round(100*top2/n,3),top3Rate=round(100*top3/n,3),
        top1Hits=top1,top2Hits=top2,top3Hits=top3,meanTop3Probability=round(mass/n,6),
        logLoss=round(sum(loss)/n,6),pairedLogLossImprovement=paired_date_bootstrap(by_day),
        top1Calibration=coverage_calibration(top1_pairs),top2Calibration=coverage_calibration(top2_pairs),top3Calibration=coverage_calibration(top3_pairs),
        pairedTop3HitRateImprovement=paired_date_bootstrap(paired_top3))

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
    vw=choose([("venue",v,0.) for v in WEIGHTS],train)[1]
    candidates["venuePoisson"]=("venue",vw,0.)
    candidates["venueDixonColes"]=choose([("venue",vw,rho) for rho in RHOS],train)
    rw=choose([("weighted_venue",v,0.) for v in WEIGHTS],train)[1]
    candidates["weightedVenuePoisson"]=("weighted_venue",rw,0.)
    candidates["weightedVenueDixonColes"]=choose([("weighted_venue",rw,rho) for rho in RHOS],train)
    hw=choose([("hybrid",v,0.) for v in WEIGHTS],train)[1]
    candidates["hybridPoisson"]=("hybrid",hw,0.)
    candidates["hybridDixonColes"]=choose([("hybrid",hw,rho) for rho in RHOS],train)
    for kind,name in (("elo","elo"),("elo_shots","eloShots")):
        ew=choose([(kind,v,0.) for v in WEIGHTS],train)[1]
        candidates[name+"Poisson"]=(kind,ew,0.)
        candidates[name+"DixonColes"]=choose([(kind,ew,rho) for rho in RHOS],train)
    report["shotCoverageTest"]=sum(all(r["features"].get(side+"_last10_shotsOnTarget_sample",0)>=5 for side in ("home","away")) for r in test)
    selected=min(candidates,key=lambda name:sum(losses(tune,candidates[name])))
    report.update(status="evaluated",selectedOnTune=selected,weights=list(WEIGHTS),
        sharedFractions=list(SHARED),rhoGrid=list(RHOS),dispersionGrid=list(DISPERSION),venuePriorMatches=VENUE_PRIOR,
        testLeagueCounts=dict(Counter(r["league"] for r in test)),
        models={name:evaluate(test,m,baseline) for name,m in candidates.items()},
        selectedModelLeagueEvidence={code:evaluate([r for r in test if r["league"]==code],candidates[selected],baseline)
            for code in sorted({r["league"] for r in test}) if sum(r["league"]==code for r in test)>=100},
        leagueEvidenceMinimum=100,leagueEvidenceExploratory=True)
    return report

if __name__=="__main__":
    inventory,rows=build()
    if inventory["successfulSources"]!=inventory["requestedSources"]:raise SystemExit("incomplete sources")
    report=compare(prepare(rows))
    report["updatedAt"]=datetime.now(TR).isoformat()
    Path("exact_score_distribution_research.json").write_text(json.dumps(report,indent=2)+"\n")
    print("EXACT_SCORE_DISTRIBUTION",json.dumps(report))
    if report["status"]!="evaluated":raise SystemExit("insufficient historical data")
