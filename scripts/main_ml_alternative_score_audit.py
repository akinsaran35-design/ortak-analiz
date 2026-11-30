"""Read-only alternative score evidence audit; frozen settlement policy unchanged."""
import json
from collections import defaultdict,Counter
from datetime import datetime,date
from pathlib import Path
from backtest import BASE,team
from fixture_schema import matches_in,final_score
from results_source_pilot import read,TR
from main_leagues_ml_preflight import identity
from nine_league_results_pilot import SOURCES
from extra_ml_settlement import espn_evidence,csv_evidence
from extra_prospective_reliability import aware

def openfootball_index(raw,code):
    out=defaultdict(list)
    for m in matches_in(json.loads(raw)):
        try:
            d=date.fromisoformat(m["date"][:10]).isoformat()
            h,a=identity(code,team(m.get("team1"))),identity(code,team(m.get("team2")))
            if h and a and h!=a:out[(d,h,a)].append(final_score(m))
        except (ValueError,TypeError,KeyError,AttributeError):continue
    return out

def audit(ledger,now,reader=read):
    now=now.astimezone(TR)
    caches={};errors=[];counts=Counter();groups=defaultdict(Counter)
    def fetch(url,parse):
        if url not in caches:
            try:caches[url]=parse(reader(url))
            except (OSError,ValueError,TypeError,KeyError,AttributeError) as exc:
                caches[url]=None;errors.append(dict(source=url,error=type(exc).__name__))
        return caches[url]
    for k,f in sorted(ledger["forecasts"].items()):
        code=f["league"];d=date.fromisoformat(f["date"])
        def note(reason):
            counts[reason]+=1;groups[code][reason]+=1
        if k in ledger["quarantine"]:note("quarantined");continue
        if k in ledger["settlements"]:note("already_settled");continue
        if d>=now.date():note("not_yet_eligible");continue
        if aware(f["recordedAt"])>=aware(f["kickoff"]):note("invalid_forecast_time");continue
        if code=="tr.1":note("alternative_provenance_unconfirmed");continue
        if code not in SOURCES:note("unsupported_league");continue
        year=d.year-(d.month<7)
        csv,espn=SOURCES[code]
        cu=f"https://football-data.co.uk/mmz4281/{year%100:02d}{(year+1)%100:02d}/{csv}.csv"
        eu=f"https://site.api.espn.com/apis/site/v2/sports/soccer/{espn}/scoreboard?dates={d:%Y%m%d}"
        ou=f"{BASE}/{year}-{(year+1)%100:02d}/{code}.json"
        c=fetch(cu,lambda raw:csv_evidence(raw,code,identity))
        e=fetch(eu,json.loads)
        ident=(f["date"],f["home"],f["away"])
        entries=c.get(ident,[]) if c is not None else []
        if len(entries)>1:note("ambiguous_csv");continue
        if e is None:note("espn_unavailable");continue
        try:b,reason=espn_evidence(e,f,identity)
        except (ValueError,TypeError,KeyError,AttributeError):note("espn_invalid");continue
        if reason:note("espn_identity_conflict");continue
        if b is None:note("espn_final_missing");continue
        if entries and entries[0] is not None:
            note("original_sources_agree" if entries[0]==b else "original_sources_conflict");continue
        o=fetch(ou,lambda raw:openfootball_index(raw,code))
        if o is None:note("alternative_unavailable");continue
        alt=o.get(ident,[])
        if len(alt)>1:note("ambiguous_alternative");continue
        if not alt or alt[0] is None:note("alternative_missing");continue
        note("alternative_score_agreement" if alt[0]==b else "alternative_score_conflict")
    return dict(version="7.46",mode="alternative_score_audit_only",recorded=len(ledger["forecasts"]),
        counts=dict(counts),byLeague={k:dict(v) for k,v in sorted(groups.items())},sourceErrors=errors,
        uniqueRequests=len(caches),alternativeSource="OpenFootball",alternativeUpstreamIndependenceVerified=False,
        frozenSettlementPolicyChanged=False,usedForSettlement=False,productionModelValidated=False,automaticApproval=False)

if __name__=="__main__":
    report=audit(json.loads(Path("main_ml_prospective_ledger.json").read_text()),datetime.now(TR))
    report["updatedAt"]=datetime.now(TR).isoformat()
    Path("main_ml_alternative_score_audit.json").write_text(json.dumps(report,indent=2)+"\n")
    print("MAIN_ML_ALT_SCORE",json.dumps(report))
