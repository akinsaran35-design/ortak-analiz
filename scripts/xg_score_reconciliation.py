"""Independent score-source reconciliation; does not independently verify xG values."""
import csv,io,json,math,hashlib
from collections import Counter,defaultdict
from datetime import date,datetime
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from urllib.request import urlopen,Request
from match_odds import normalize
from xg_source_coverage_audit import URL,REQUIRED
from results_source_pilot import TR

LEAGUES={"Premier League":"E0","Championship":"E1","Bundesliga":"D1",
    "La Liga":"SP1","Serie A":"I1","Ligue 1":"F1","Eredivisie":"N1","Primeira Liga":"P1"}

def read(url):
    with urlopen(Request(url,headers={"User-Agent":"OrtakAnaliz research"}),timeout=30) as f:
        raw=f.read(10_000_001)
    if len(raw)>10_000_000:
        raise ValueError("oversize source")
    return raw

def identity(league,day,h,a):
    h,a=normalize(h),normalize(a)
    if not h or not a or h==a:
        raise ValueError("invalid team identity")
    return league,day,h,a

def parse_xg(raw,today):
    reader=csv.DictReader(io.StringIO(raw.decode("utf-8-sig")))
    if not REQUIRED.issubset(reader.fieldnames or []):
        raise ValueError("xG schema")
    groups=defaultdict(list)
    ids=Counter()
    for r in reader:
        try:
            day=date.fromisoformat(r["match_date"][:10])
            if day>=today or r["league"] not in LEAGUES:
                continue
            k=identity(r["league"],day.isoformat(),r["home_team"],r["away_team"])
            mid=r["match_id"].strip()
            if not mid:
                raise ValueError("missing ID")
            ids[mid]+=1
            score=tuple(int(r[c]) for c in ("home_score","away_score"))
            if min(score)<0:
                raise ValueError("score")
            xg=tuple(float(r[c]) for c in ("xg_home","xg_away"))
            if not all(math.isfinite(v) and v>=0 for v in xg):
                raise ValueError("xG")
            groups[k].append((mid,score,xg))
        except (ValueError,TypeError,AttributeError):
            continue
    return {k:v[0][1:] for k,v in groups.items() if len(v)==1 and ids[v[0][0]]==1}

def parse_scores(raw,league,today):
    reader=csv.DictReader(io.StringIO(raw.decode("utf-8-sig")))
    if not {"Date","HomeTeam","AwayTeam","FTHG","FTAG"}.issubset(reader.fieldnames or []):
        raise ValueError("score schema")
    groups=defaultdict(list)
    for r in reader:
        try:
            day=None
            for fmt in ("%d/%m/%Y","%d/%m/%y"):
                try:
                    day=datetime.strptime(r["Date"],fmt).date()
                    break
                except (ValueError,TypeError):
                    pass
            if day is None or day>=today:
                continue
            k=identity(league,day.isoformat(),r["HomeTeam"],r["AwayTeam"])
            score=tuple(int(r[c]) for c in ("FTHG","FTAG"))
            if min(score)<0:
                raise ValueError("score")
            groups[k].append(score)
        except (ValueError,TypeError,AttributeError):
            continue
    return groups

def reconcile(xg,scores):
    by=defaultdict(Counter)
    for k,(score,values) in xg.items():
        c=by[k[0]]
        c["candidates"]+=1
        others=scores.get(k,[])
        if len(others)>1:
            c["ambiguous"]+=1
        elif not others:
            c["unmatched"]+=1
        elif score!=others[0]:
            c["scoreConflict"]+=1
        else:
            c["scoreMatched"]+=1
    return {l:dict(c,scoreMatchPct=round(100*c["scoreMatched"]/c["candidates"],2)) for l,c in sorted(by.items())}

def build(today,reader=read):
    raw=reader(URL)
    xg=parse_xg(raw,today)
    jobs=set()
    for league,day,_,_ in xg:
        d=date.fromisoformat(day)
        y=d.year-(d.month<7)
        jobs.add((league,y))
    def fetch(job):
        league,y=job
        url=f"https://football-data.co.uk/mmz4281/{y%100:02d}{(y+1)%100:02d}/{LEAGUES[league]}.csv"
        try:
            content=reader(url)
            return parse_scores(content,league,today),dict(url=url,sha256=hashlib.sha256(content).hexdigest(),error=None)
        except (OSError,ValueError,TypeError) as exc:
            return {},dict(url=url,error=type(exc).__name__)
    scores=defaultdict(list)
    sources=[]
    with ThreadPoolExecutor(max_workers=4) as pool:
        for group,source in pool.map(fetch,sorted(jobs)):
            sources.append(source)
            for k,v in group.items():
                scores[k].extend(v)
    by=reconcile(xg,scores)
    return dict(mode="xg_score_reconciliation_research_only",source=URL,
        sourceSha256=hashlib.sha256(raw).hexdigest(),sources=sources,
        completeSources=all(s["error"] is None for s in sources),
        candidateMatches=len(xg),scoreMatched=sum(c.get("scoreMatched",0) for c in by.values()),
        leagues=by,teamMatching="normalized_exact_only",scoreAgreementIsNotXgValidation=True,
        providerValuesIndependentlyVerified=False,usedForTraining=False,
        productionModelValidated=False,existingArchivesModified=False)

if __name__=="__main__":
    now=datetime.now(TR)
    report=build(now.date())
    report["capturedAt"]=now.isoformat()
    Path("xg_score_reconciliation.json").write_text(json.dumps(report,indent=2)+"\n")
    print("XG_SCORE_RECONCILIATION",json.dumps(report))
    if not report["completeSources"] or not report["scoreMatched"]:
        raise SystemExit("incomplete reconciliation")
