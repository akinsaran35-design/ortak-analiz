"""Read-only independent source comparison for same-league historical scores."""
import json
from datetime import date,datetime,timedelta
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from backtest import fetch,team
from prospective_history import canonical_history
from forecast_history_fallback import history_fallback
from fixture_schema import final_score
from league_config import LEAGUES
from results_source_pilot import TR

MIN_AGREEMENT=5

def index(rows,cutoff):
    out={};blocked=set();invalid=0
    for d,h,a,hg,ag in rows:
        if not isinstance(d,date) or d>=cutoff or not h or not a or h==a or any(type(x) is not int or x<0 for x in (hg,ag)):
            invalid+=1;continue
        key=(d,h,a);value=(hg,ag)
        if key in out and out[key]!=value:blocked.add(key)
        out[key]=value
    return {k:v for k,v in out.items() if k not in blocked},blocked,invalid

def compare_history(primary,secondary,cutoff):
    a,ab,ai=index(primary,cutoff);b,bb,bi=index(secondary,cutoff)
    shared=set(a)&set(b)
    conflicts=[dict(date=k[0].isoformat(),home=k[1],away=k[2],primary=a[k],secondary=b[k]) for k in sorted(shared) if a[k]!=b[k]]
    agreed=len(shared)-len(conflicts)
    return dict(primaryRows=len(a),secondaryRows=len(b),matched=len(shared),agreed=agreed,conflicts=conflicts,primaryOnly=len(set(a)-set(b)),secondaryOnly=len(set(b)-set(a)),internalConflicts=len(ab)+len(bb),invalidRows=ai+bi,eligible=agreed>=MIN_AGREEMENT and not conflicts and not ab and not bb and not ai and not bi)

def corroborated_history(primary,secondary,cutoff):
    a,ab,ai=index(primary,cutoff);b,bb,bi=index(secondary,cutoff)
    shared=set(a)&set(b)
    rows=sorted((d,h,away,*a[d,h,away]) for d,h,away in shared if a[d,h,away]==b[d,h,away])
    audit=compare_history(primary,secondary,cutoff)
    audit["corroboratedRows"]=len(rows)
    audit["predictionEligible"]=len(rows)>=MIN_AGREEMENT and not ab and not bb and not ai and not bi
    return rows,audit

def reconciled_research_history(primary,secondary,cutoff):
    """Keep corroborated history; supplement recent nonconflicting CSV finals for research only."""
    rows,audit=corroborated_history(primary,secondary,cutoff)
    a,ab,ai=index(primary,cutoff);b,bb,bi=index(secondary,cutoff)
    additions=[]
    if audit["predictionEligible"]:
        additions=[(*k,*b[k]) for k in sorted(set(b)-set(a)) if 0<(cutoff-k[0]).days<=21]
    audit["singleSourceRecentRows"]=len(additions)
    return sorted(rows+additions),audit


def probe(entry,cutoff,fetcher=fetch,loader=history_fallback):
    label,code,_=entry
    year=cutoff.year-(cutoff.month<7);season=f"{year}-{str(year+1)[-2:]}"
    try:
        raw=fetcher(season,code)
        rows=[]
        for m in raw:
            try:
                d=date.fromisoformat(m["date"][:10]);ft=final_score(m)
                if date(year,7,1)<=d<cutoff and ft is not None:rows.append((d,team(m.get("team1")),team(m.get("team2")),*ft))
            except (ValueError,TypeError,KeyError):continue
        primary,quality=canonical_history(code,rows,cutoff)
        secondary,url=loader(label,code,cutoff)
        report=compare_history(primary,secondary,cutoff)
        if quality["conflicts"] or quality["invalid"]:report["eligible"]=False
        return dict(league=code,status="compared",primarySource="openfootball_or_configured_turkey_source",secondarySource=url,primaryIdentityAudit=quality,**report)
    except (OSError,ValueError,TypeError,KeyError,AttributeError) as exc:return dict(league=code,status="unavailable",eligible=False,error=type(exc).__name__)

def main():
    now=datetime.now(TR)
    with ThreadPoolExecutor(max_workers=4) as pool:groups=list(pool.map(lambda e:probe(e,now.date()),LEAGUES))
    report=dict(mode="historical_quality_audit",updatedAt=now.isoformat(),minimumAgreement=MIN_AGREEMENT,groups=groups,comparedLeagues=sum(g["status"]=="compared" for g in groups),eligibleLeagues=sum(g["eligible"] for g in groups),matched=sum(g.get("matched",0) for g in groups),agreed=sum(g.get("agreed",0) for g in groups),conflicts=sum(len(g.get("conflicts",[])) for g in groups),limitation="Exact canonical league/date/team matches only; unmatched records are not treated as conflicts or independently verified. Audit does not settle outcomes or approve models.")
    Path("historical_source_quality.json").write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps(report,indent=2))
if __name__=="__main__":main()
