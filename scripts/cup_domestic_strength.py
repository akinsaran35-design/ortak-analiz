"""Isolated cup replay using earlier domestic league matches only.
No production inference, raw data publication, or automatic approval.
"""
import json
from collections import defaultdict, Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from expanded_competition_history import load_season, probabilities, EXTRA_COMPETITIONS
from results_source_pilot import TR
from extra_league_score_audit import paired_date_bootstrap

DOMESTIC = ("eng.1","eng.2","eng.3","eng.4","esp.1","esp.2","por.1","por.2",
            "ger.1","ita.1","fra.1","ned.1","tur.1",
            "bel.1","sco.1","aut.1","sui.1","den.1","nor.1","swe.1","gre.1","pol.1","cze.1")
CUPS = {c:tuple(d for d in DOMESTIC if d.startswith(c.split(".")[0]+".")) if not c.startswith("uefa.") else DOMESTIC
        for c in EXTRA_COMPETITIONS if c not in ("ksa.1","ind.1","aus.1")}
MARKETS = ("over15","over25","btts")

class DomesticHistory:
    def __init__(self):
        self.venues=defaultdict(list)
        self.leagues=defaultdict(list)
        self.members=defaultdict(dict)
    def add(self,code,row):
        _,day,h,a,hg,ag=row
        self.venues[(code,h,"home")].append((hg,ag))
        self.venues[(code,a,"away")].append((ag,hg))
        self.leagues[code].append((hg,ag))
        for team in (h,a): self.members[team][code]=day
    def factors(self,team,venue,allowed):
        options=[(day,code) for code,day in self.members[team].items() if code in allowed]
        if not options: return None
        newest=max(day for day,_ in options)
        codes=[code for day,code in options if day==newest]
        if len(codes)!=1: return None
        code=codes[0]
        rows=self.venues[(code,team,venue)][-10:]
        league=self.leagues[code]
        if len(rows)<5 or len(league)<30: return None
        gf=sum(x[0 if venue=="home" else 1] for x in league)/len(league)
        ga=sum(x[1 if venue=="home" else 0] for x in league)/len(league)
        if min(gf,ga)<=0: return None
        # shrink within domestic division; no assumption that divisions have equal absolute strength
        attack=(sum(x[0] for x in rows)+5*gf)/(len(rows)+5)/gf
        defence=(sum(x[1] for x in rows)+5*ga)/(len(rows)+5)/ga
        return code,attack,defence

def evaluate(domestic,train,test,allowed):
    if train and test and max(r[1] for r in train)>=min(r[1] for r in test):
        raise ValueError("overlapping cup seasons")
    if len({r[0] for r in train+test})!=len(train)+len(test):
        raise ValueError("duplicate cup event")
    history=DomesticHistory()
    queue=sorted((r[1],code,r) for code,rows in domestic.items() if code in allowed for r in rows)
    if len({r[0] for _,_,r in queue})!=len(queue):
        raise ValueError("duplicate domestic event across sources")
    cup_ids={r[0] for r in train+test}
    if cup_ids.intersection(r[0] for _,_,r in queue):
        raise ValueError("cup event also present in domestic inputs")
    pos=0; prior=[(r[4],r[5]) for r in train]
    days=defaultdict(list)
    for r in test: days[r[1]].append(r)
    losses=defaultdict(lambda:{m:defaultdict(list) for m in MARKETS})
    counts=Counter()
    for day,rows in sorted(days.items()):
        while pos<len(queue) and queue[pos][0]<day:
            _,code,r=queue[pos]
            history.add(code,r);pos+=1
        for _,_,h,a,hg,ag in rows:
            if len(prior)<30: counts["cup_prior_missing"]+=1;continue
            hf=history.factors(h,"home",allowed)
            af=history.factors(a,"away",allowed)
            if not hf or not af: counts["domestic_history_missing"]+=1;continue
            mh=sum(x[0] for x in prior)/len(prior)
            ma=sum(x[1] for x in prior)/len(prior)
            # Relative domestic strength with fixed 50% shrinkage toward cup prior.
            # Cross-division/country results are reported separately, not absolute ratings.
            lh=max(.15,min(5.,mh*(.5+.5*hf[1]*af[2])))
            la=max(.15,min(5.,ma*(.5+.5*af[1]*hf[2])))
            actual=(hg+ag>=2,hg+ag>=3,hg>0 and ag>0)
            segment="same_division" if hf[0]==af[0] else "cross_division"
            counts[segment]+=1
            for m,p,q,y in zip(MARKETS,probabilities(lh,la),probabilities(mh,ma),actual):
                for scope in ("all",segment):
                    losses[scope][m][day].append(((q-y)**2-(p-y)**2))
        prior.extend((r[4],r[5]) for r in rows)
    return dict(heldOut=len(test),tested=counts["same_division"]+counts["cross_division"],counts=dict(counts),
                comparisons={scope:{m:paired_date_bootstrap(days) for m,days in metrics.items()} for scope,metrics in losses.items()},
                productionEnabled=False,usedHoldoutForSelection=False,minimumSample=100)

def build(now,reader=None):
    end=now.astimezone(TR).year-(now.astimezone(TR).month<7)
    years=[end-2,end-1]
    def load(code):
        values=[load_season(code,y,now,**({"reader":reader} if reader else {})) for y in years]
        # Numeric ESPN identifier is a candidate for the same Czech competition.
        # Never combine partial feeds or substitute an unrelated competition.
        if code=="cze.1" and all(not rows for rows,_ in values):
            candidate=[load_season("5347",y,now,**({"reader":reader} if reader else {})) for y in years]
            aliasProbe=dict(code="5347",accepted=sum(len(rows) for rows,_ in candidate),
                            errors=sum(len(r["errors"]) for _,r in candidate),
                            identityVerified=False,usedForEvaluation=False)
        else:
            aliasProbe=None
        rows=[r for v,_ in values for r in v]
        reports=[r for _,r in values]
        clean=all(not r["errors"] and not r["identityConflicts"] and not r["excluded"].get("invalid",0) for r in reports)
        clean=clean and len({r[0] for r in rows})==len(rows)
        return code,values,dict(code=code,accepted=len(rows),usable=clean and bool(rows),errors=sum(len(r["errors"]) for r in reports),errorDetails=[e for r in reports for e in r["errors"]][:4],aliasProbe=aliasProbe)
    with ThreadPoolExecutor(max_workers=4) as pool:
        loaded={c:(v,r) for c,v,r in pool.map(load,(*DOMESTIC,*CUPS))}
    domestic={c:[x for rows,_ in loaded[c][0] for x in rows] for c in DOMESTIC if loaded[c][1]["usable"]}
    groups=[]
    for code,allowed in CUPS.items():
        v,coverage=loaded[code]
        available=tuple(c for c in allowed if c in domestic)
        evaluation=None
        if coverage["usable"] and available:
            try: evaluation=evaluate(domestic,v[0][0],v[1][0],available)
            except ValueError as exc: evaluation=dict(error=str(exc),productionEnabled=False)
        groups.append(dict(code=code,league=EXTRA_COMPETITIONS[code],coverage=coverage,domesticSources=list(available),missingSources=sorted(set(allowed)-set(available)),evaluation=evaluation))
    return dict(version="1",mode="historical_research_only",seasonStartYears=years,domesticCoverage=[loaded[c][1] for c in DOMESTIC],
                groups=groups,updatedAt=now.isoformat(),productionEnabled=False,upstreamRightsVerified=False,
                scoreCorroborationVerified=False,coverageVerified=False,archivesModified=False)
if __name__=="__main__":
    r=build(datetime.now(TR))
    Path("cup_domestic_strength_preview.json").write_text(json.dumps(r,ensure_ascii=False,indent=2)+"\n")
    print("CUP_DOMESTIC_STRENGTH",json.dumps(r,ensure_ascii=False),flush=True)
    if not any((g["evaluation"] or {}).get("tested",0)>=100 for g in r["groups"]):
        raise SystemExit("No cup has at least 100 matched chronological examples")
