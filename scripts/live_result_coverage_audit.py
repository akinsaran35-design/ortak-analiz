"""Separate final-score coverage audit. ESPN-only scores never settle predictions."""
import json
from collections import Counter
from datetime import datetime,timedelta
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from live_refresh_snapshot import LIVE_SOURCES
from live_statistics_pilot import BASE
from multi_league_results import APPROVED
from results_source_pilot import TR,read
from afc_official_results import audit as afc_audit

def inspect(payload,r):
    comp,=payload["header"]["competitions"]
    if str(comp["id"])!=r["eventId"]:raise ValueError("event mismatch")
    if datetime.fromisoformat(comp["date"].replace("Z","+00:00"))!=datetime.fromisoformat(r["kickoff"]):raise ValueError("kickoff mismatch")
    teams={t["homeAway"]:t for t in comp["competitors"]}
    if len(comp["competitors"])!=2 or set(teams)!={"home","away"}:raise ValueError("orientation")
    if any(teams[s]["team"]["displayName"]!=r[s] for s in teams):raise ValueError("team mismatch")
    status=comp["status"]["type"]
    if status.get("state")!="post" or status.get("completed") is not True or status.get("name")!="STATUS_FULL_TIME":
        return {"status":"not_confirmed_full_time"}
    raw=[str(teams[s].get("score","")) for s in ("home","away")]
    if not all(v.isascii() and v.isdigit() for v in raw):raise ValueError("score")
    final=list(map(int,raw))
    if any(v<r["score"][i] for i,v in enumerate(final)):return {"status":"score_conflict"}
    return {"status":"single_source_final","observedScore":final}

def build(records,prior,now,reader=read):
    # Audit only fixtures outside existing dual-source coverage. Bounded probes; preserve prior observations.
    previous=prior.get("observations",{})
    out={k:v for k,v in previous.items() if k in records}
    candidates=[]
    for key,r in records.items():
        if r["league"] in APPROVED:continue
        if r["league"] not in LIVE_SOURCES:continue
        if not isinstance(r["eventId"],str) or not r["eventId"].isascii() or not r["eventId"].isdigit():continue
        kickoff=datetime.fromisoformat(r["kickoff"])
        if not timedelta(minutes=105)<=now-kickoff<=timedelta(days=14):continue
        old=out.get(key,{})
        if old.get("status") in ("single_source_final","score_conflict"):continue
        if old.get("checkedAt") and now-datetime.fromisoformat(old["checkedAt"])<timedelta(hours=1):continue
        candidates.append((key,r))
    candidates.sort(key=lambda x:(out.get(x[0],{}).get("checkedAt",""),x[1]["kickoff"],x[0]))
    def query(item):
        key,r=item
        url=BASE+LIVE_SOURCES[r["league"]][1]+"/summary?event="+r["eventId"]
        try:result=inspect(json.loads(reader(url)),r)
        except (OSError,ValueError,KeyError,TypeError,AttributeError):result={"status":"unavailable_or_invalid"}
        return key,dict(result,source=url,checkedAt=now.isoformat(),independentlyVerified=False)
    with ThreadPoolExecutor(max_workers=4) as pool:
        out.update(pool.map(query,candidates[:8]))
    counts=Counter()
    for key,r in records.items():
        if r["league"] in APPROVED:counts["dual_source_route_available"]+=1
        else:counts[out.get(key,{}).get("status","awaiting_first_probe")]+=1
    return dict(version="1.0",mode="live_result_coverage_audit_only",updatedAt=now.isoformat(),
                predictionsEnabled=False,usedForSettlement=False,independentVerificationRequired=True,
                dualSourceCompetitions=len(APPROVED),liveCompetitions=len(LIVE_SOURCES),
                recorded=len(records),counts=dict(counts),probes=min(len(candidates),8),observations=out)

def main():
    import sys
    ledger,report=sys.argv[1:]
    def load(path,default):return json.loads(Path(path).read_text()) if Path(path).exists() else default
    records,previous,now=load(ledger,{}),load(report,{}),datetime.now(TR)
    data=build(records,previous,now)
    old=previous.get("afcOfficialAudit",{})
    last=old.get("checkedAt")
    # An earlier no-due response must not suppress a newly eligible match.
    new_final=any(v.get("status")=="single_source_final" and previous.get("observations",{}).get(k,{}).get("status")!="single_source_final" for k,v in data["observations"].items())
    if last and old.get("status")!="no_due_afc_records" and not new_final and now-datetime.fromisoformat(last)<timedelta(minutes=30):
        data["afcOfficialAudit"]=old
    else:
        candidate=afc_audit(records,data,now,read)
        data["afcOfficialAudit"]=dict(candidate,checkedAt=now.isoformat())
    print("AFC_OFFICIAL_AUDIT "+json.dumps(data["afcOfficialAudit"],ensure_ascii=False))
    tmp=Path(report+".tmp")
    tmp.write_text(json.dumps(data,ensure_ascii=False,indent=2)+"\n")
    tmp.replace(report)
    print("LIVE_RESULT_COVERAGE "+json.dumps({k:v for k,v in data.items() if k!="observations"}))
if __name__=="__main__":main()
