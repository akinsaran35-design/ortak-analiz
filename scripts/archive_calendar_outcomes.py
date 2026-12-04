"""Persist corroborated corrected-date research outcomes without settling forecast archives."""
import json,math
from collections import defaultdict,Counter
from datetime import datetime,date,timedelta
from pathlib import Path
from archive_calendar_audit import stamp,TR
from multi_league_results import APPROVED,source_urls,observed_sources
from league_config import FIXTURE_CODES

FIELDS=("archive","league","home","away","archivedDate","recordedAt")
CONFLICTS=frozenset(("schedule_conflict","duplicate_risk","invalid_evidence","conflict","archive_conflict","ambiguous"))
def identity(row): return tuple(row[x] for x in FIELDS)
def score_valid(x): return isinstance(x,list) and len(x)==2 and all(type(v) is int and v>=0 for v in x)
def probability(x): return type(x) in (int,float) and math.isfinite(x) and 0<=x<=1

def collect(ledger,replay,archives,now):
    if not isinstance(ledger,dict): raise ValueError("invalid outcome ledger")
    out=dict(ledger)
    index=defaultdict(list)
    dates=Counter()
    for kind,archive in archives.items():
        for rec in archive.values():
            if kind=="performance":
                h,a=rec["match"].split(" – ");code=FIXTURE_CODES[rec["league"]]
            else: h,a,code=rec["home"],rec["away"],rec["league"]
            index[(kind,code,h,a,rec["date"],rec["recordedAt"])].append(rec)
            dates[(kind,code,h,a,rec["date"])]+=1
    try:
        fresh=replay["version"]=="4.72" and replay["mode"]=="research_only" and timedelta(0)<=now-stamp(replay["updatedAt"])<=timedelta(minutes=30)
    except (KeyError,ValueError,TypeError,AttributeError): fresh=False
    if fresh:
        for row in replay["rows"]:
            try:
                ident=identity(row);kind,code,h,a,old,recorded=ident
                if row["status"] in CONFLICTS and ident in index:
                    key=json.dumps(list(ident)+["quarantine",row["status"]],ensure_ascii=False)
                    if key not in out:
                        out[key]={**{k:row[k] for k in FIELDS},"observationType":"conflict","reason":row["status"],"observedAt":now.isoformat(),"replayUpdatedAt":replay["updatedAt"]}
                    continue
                if row["status"]!="research_score_verified": continue
                new=row["corroboratedDate"];kick=stamp(row["kickoff"])
                if code not in APPROVED: continue
                group=dict(league=code,date=new,sources=list(source_urls(code,new)),
                    openMatchdaySource=row.get("openMatchdaySource"),openLigaDBSource=row.get("openLigaDBSource"))
                pairs=observed_sources(group,row)
                if len(pairs)<2 or len({tuple(score) for _,score in pairs})!=1:continue
                if row["sources"]!=[u for u,_ in pairs]:continue
                result=pairs[0][1]
                if "verifiedScore" in row and row["verifiedScore"]!=result:continue
                if not row["eventId"] or old==new or abs((date.fromisoformat(new)-date.fromisoformat(old)).days)>2: continue
                if kick.astimezone(TR).date()!=date.fromisoformat(new) or not stamp(recorded)<kick<now: continue
                if date.fromisoformat(new)>=now.astimezone(TR).date(): continue
                if len(index[ident])!=1 or dates[ident[:4]+(new,)]: continue
                rec=index[ident][0]
                if rec["result"] is not None: continue
                key=json.dumps(list(ident)+[row["eventId"],new,row["kickoff"],result],ensure_ascii=False)
                if key not in out:
                    out[key]={**{k:row[k] for k in FIELDS},"eventId":row["eventId"],"corroboratedDate":new,"kickoff":row["kickoff"],"result":list(result),"sources":list(row["sources"]),"observedAt":now.isoformat(),"replayUpdatedAt":replay["updatedAt"]}
            except (KeyError,TypeError,ValueError,AttributeError): continue
    groups=defaultdict(list)
    quarantine={identity(e) for e in out.values() if e.get("observationType")=="conflict"}
    score_observations=[e for e in out.values() if e.get("observationType")!="conflict"]
    for e in score_observations: groups[identity(e)].append(e)
    event_identities=defaultdict(set)
    for ident,items in groups.items():
        for e in items: event_identities[(ident[0],e["eventId"])].add(ident)
    event_variants=defaultdict(set)
    event_quarantine=set()
    for ident,items in groups.items():
        for e in items:
            event_variants[e["eventId"]].add((ident[1],ident[2],ident[3],e["corroboratedDate"],stamp(e["kickoff"]),tuple(e["result"])))
            if ident in quarantine: event_quarantine.add(e["eventId"])
    status=Counter(); pairs=defaultdict(list); eligible_events=set()
    for ident,items in groups.items():
        variants={(x["eventId"],x["corroboratedDate"],x["kickoff"],tuple(x["result"])) for x in items}
        if len(variants)!=1: status["conflicting_observations"]+=1;continue
        e=items[0];kind=ident[0];rec=index.get(ident,[])
        if len(event_variants[e["eventId"]])!=1:
            status["cross_archive_conflict"]+=1;continue
        if len(event_identities[(kind,e["eventId"])])!=1:
            status["duplicate_event"]+=1;continue
        if ident in quarantine or e["eventId"] in event_quarantine:
            status["quarantined_conflict"]+=1;continue
        if len(rec)!=1 or dates[ident[:4]+(e["corroboratedDate"],)] or rec[0]["result"] is not None:
            status["excluded_archive_state"]+=1;continue
        rec=rec[0];h,a=e["result"]
        if kind=="prospective":
            p={k:rec.get(k) for k in ("old","candidate","baseline")}
            actual={k:int(h+a>=3) for k in p}
        else:
            labels={"1.5 Üst":int(h+a>=2),"2.5 Üst":int(h+a>=3),"KG Var":int(h>0 and a>0)}
            markets=rec.get("markets")
            p={k:markets.get(k) if isinstance(markets,dict) else None for k in labels}
            p={k:v/100 if type(v) in (int,float) else None for k,v in p.items()}
            actual=labels
        if not all(probability(x) for x in p.values()): status["invalid_probability"]+=1;continue
        status["eligible_research"]+=1
        eligible_events.add(e["eventId"])
        for market,v in p.items(): pairs[(kind,market)].append((v,actual[market]))
    metrics={kind:{} for kind in archives}
    for (kind,market),rows in pairs.items():
        metrics[kind][market]={"tested":len(rows),"brier":sum((p-y)**2 for p,y in rows)/len(rows)}
        correct=sum((p>=.5)==bool(y) for p,y in rows)
        metrics[kind][market]["classification"]={"threshold":.5,"descriptiveOnly":True,"tested":len(rows),"correct":correct,"incorrect":len(rows)-correct}
    return out,{"version":"4.83","updatedAt":now.isoformat(),"mode":"research_only","observations":len(score_observations),"newObservations":len(score_observations)-sum(e.get("observationType")!="conflict" for e in ledger.values()),"conflictObservations":len(out)-len(score_observations),"quarantinedIdentities":len(quarantine),"archiveIdentities":len(groups),"uniqueEligibleEvents":len(eligible_events),"counts":dict(status),"metrics":metrics,"decision":"PAS","includedInMainValidation":False}

def main():
    def load(name): return json.loads(Path(name).read_text(encoding="utf-8"))
    path=Path("archive_calendar_outcomes.json")
    ledger,report=collect(load(path) if path.exists() else {},load("archive_calendar_result_replay.json"),{"prospective":load("prospective_archive.json"),"performance":load("prediction_archive.json")},datetime.now(TR))
    path.write_text(json.dumps(ledger,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    Path("archive_calendar_outcome_status.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(report,ensure_ascii=False))
if __name__=="__main__": main()
