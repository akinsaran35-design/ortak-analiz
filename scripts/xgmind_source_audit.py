"""Read-only audit of XG Mind's published historical CSV; no model or score archive changes."""
import csv,io,json,math,hashlib
from collections import Counter,defaultdict
from datetime import datetime,date
from pathlib import Path
from results_source_pilot import read,TR

URL="https://raw.githubusercontent.com/ddzyx/xgmind-football-xg-dataset/main/data/european_football_xg_matches.csv"
REQUIRED={"match_id","match_date","league","home_team","away_team","home_score","away_score","xg_home","xg_away","data_provider"}
MAIN={"Premier League","Championship","Bundesliga","La Liga","Serie A","Ligue 1","Eredivisie","Primeira Liga","Süper Lig"}

def audit(raw,cutoff):
    if not isinstance(raw,bytes) or not 0<len(raw)<=5_000_000:raise ValueError("CSV size")
    reader=csv.DictReader(io.StringIO(raw.decode("utf-8-sig")))
    if not REQUIRED.issubset(reader.fieldnames or []) or len(set(reader.fieldnames))!=len(reader.fieldnames):
        raise ValueError("CSV schema")
    rows=list(reader)
    ids=Counter(r["match_id"] for r in rows)
    def identity(r):
        return tuple((r[k] or "").strip().casefold() for k in ("league","match_date","home_team","away_team"))
    keys=Counter(identity(r) for r in rows)
    groups=defaultdict(Counter); rejected=Counter();providers=Counter();dates=[]
    for r in rows:
        try:
            if None in r or any(r[k] is None for k in REQUIRED):raise ValueError("row schema")
            if not r["match_id"].isdigit() or int(r["match_id"])<=0:raise ValueError("id")
            if ids[r["match_id"]]!=1 or keys[identity(r)]!=1:
                rejected["duplicate_identity"]+=1;continue
            league,day,h,a=identity(r)
            d=date.fromisoformat(day)
            if not league or not h or not a or h==a or d>=cutoff:raise ValueError("identity/date")
            if any(not r[k].isdigit() for k in ("home_score","away_score")):raise ValueError("score")
        except (ValueError,TypeError,KeyError,AttributeError):
            rejected["invalid_fixture"]+=1;continue
        g=groups[r["league"].strip()];g["validFixtures"]+=1;dates.append(day)
        providers[r["data_provider"].strip()]+=1
        values=[r["xg_home"].strip(),r["xg_away"].strip()]
        if not all(values):
            g["missingXgPair"]+=1;continue
        try:
            if not all(math.isfinite(float(v)) and float(v)>=0 for v in values):raise ValueError("xg")
        except ValueError:
            g["invalidXgPair"]+=1;continue
        g["reportedXgPairs"]+=1
    return dict(version="7.44",mode="source_availability_research_only",source=URL,sha256=hashlib.sha256(raw).hexdigest(),
        inputRows=len(rows),rejected=dict(rejected),validFixtures=sum(g["validFixtures"] for g in groups.values()),
        reportedXgPairs=sum(g["reportedXgPairs"] for g in groups.values()),firstDate=min(dates,default=None),
        lastDate=max(dates,default=None),leagues={k:dict(v) for k,v in sorted(groups.items())},
        mainLeagueLabelsMissing=sorted(MAIN-set(groups)),providerLabels=dict(providers),
        publishedLicenseClaim="CC-BY-4.0",upstreamRightsVerified=False,xgMethodVerified=False,
        independentlyVerifiedXg=0,usedForTraining=False,productionModelValidated=False,existingArchivesModified=False)

def main():
    now=datetime.now(TR)
    report=audit(read(URL),now.date())
    report["updatedAt"]=now.isoformat()
    Path("xgmind_source_audit.json").write_text(json.dumps(report,indent=2,ensure_ascii=False)+"\n")
    print("XGMIND_AUDIT",json.dumps(report,ensure_ascii=False))
if __name__=="__main__":main()
