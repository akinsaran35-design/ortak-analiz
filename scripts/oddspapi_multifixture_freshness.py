"""Opt-in aggregate feed-quality audit; no selections, raw odds or production changes."""
import argparse
import json
import os
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from statistics import median
from urllib.request import Request
from urllib.parse import urlencode
from urllib.error import HTTPError
from global_odds_account_guard import check_account
from global_odds_source_preflight import read_json
from oddspapi_prematch_batch import inventory, instant, read_batch
from oddspapi_paired_snapshot import snapshot, compare

def select_distinct(rows, after, limit=2):
    result = {}
    tournaments = set()
    for fid, identity in sorted(rows.items(), key=lambda item: (item[1][1], item[0])):
        tournament, kickoff = identity
        if kickoff <= after or tournament in tournaments:
            continue
        result[fid] = identity
        tournaments.add(tournament)
        if len(result) == limit:
            break
    return result

def freshness(data, prices, observed):
    ages, delays = [], []
    missing, invalid = 0, 0
    for (slug, mid, oid), (_, stamp) in prices.items():
        ages.append((observed-stamp).total_seconds())
        raw = data["bookmakerOdds"][slug]["markets"][mid]["outcomes"][oid]["players"]["0"].get("bookmakerChangedAt")
        if raw is None:
            missing += 1
            continue
        try:
            source = instant(raw)
            if source > stamp:
                raise ValueError("timestamp_order")
            delays.append((stamp-source).total_seconds())
        except (ValueError, TypeError, AttributeError, OverflowError):
            invalid += 1
    return {"observations":len(prices), "medianSecondsSinceRecordedChange":round(median(ages),2) if ages else None,
            "recordedChangesWithin15Minutes":sum(0<=a<=900 for a in ages),
            "bookmakerTimestampMissing":missing, "bookmakerTimestampInvalid":invalid,
            "validBookmakerTimestamps":len(delays),
            "medianReportedChangeToRecordedChangeSeconds":round(median(delays),2) if delays else None,
            "ageAloneProvesStaleness":False}

def run(key, enabled=False, reader=read_json, board_reader=read_batch, clock=None, sleeper=time.sleep):
    report={"mode":"research_only","status":"disabled","productionEnabled":False,
            "rawPublished":False,"quotaCallsAttempted":0,"eligibleFixtures":None,
            "selectedFixtures":0,"completedPairs":0,"samples":[],"intervalMinutes":15}
    if not enabled:
        return report
    clock=clock or (lambda:datetime.now(timezone.utc))
    account=check_account(key,reader)
    if not account.get("catalogAllowed") or account.get("remainingRequests",0)<10:
        report["status"]="account_guard_blocked"
        return report
    start=clock()
    end=start+timedelta(hours=12)
    def req(path,params,read):
        if report["quotaCallsAttempted"]>=5:
            raise ValueError("request_budget")
        report["quotaCallsAttempted"]+=1
        return read(Request("https://api.oddspapi.io/v4/"+path+"?"+urlencode({"apiKey":key,**params}),headers={"Accept":"application/json"}))
    def board(fid,identity):
        data=req("odds",{"fixtureId":fid,"verbosity":3,"language":"en","oddsFormat":"decimal"},board_reader)
        observed=clock()
        prices=snapshot(data,fid,identity,observed,end)
        return prices,observed,freshness(data,prices,observed)
    try:
        rows=inventory(req("fixtures",{"sportId":10,"statusId":0,"hasOdds":"true","from":start.isoformat(),"to":end.isoformat()},reader),start,end)
        cutoff=clock()+timedelta(minutes=25)
        report["eligibleFixtures"]=sum(kickoff>cutoff for _,kickoff in rows.values())
        chosen=select_distinct(rows,cutoff)
        report["selectedFixtures"]=len(chosen)
        if not chosen:
            report["status"]="no_eligible_fixture"
            return report
        first={}
        for fid,identity in chosen.items():
            if clock()+timedelta(minutes=20)>=identity[1]:
                continue
            prices,stamp,quality=board(fid,identity)
            sample={"status":"first_observation","firstQuality":quality}
            report["samples"].append(sample)
            if prices:
                first[fid]=(prices,stamp,sample)
        if not first:
            report["status"]="no_first_observations"
            return report
        sleeper(900)
        for fid,(prices,stamp,sample) in first.items():
            if clock()+timedelta(minutes=5)>=chosen[fid][1]:
                sample["status"]="kickoff_guard"
                continue
            second,t2,quality=board(fid,chosen[fid])
            comparison=compare(prices,second,stamp,t2)
            sample.update(secondQuality=quality,intervalSeconds=round((t2-stamp).total_seconds(),2),comparison=comparison)
            sample["status"]="paired" if comparison["validPairs"] else "no_valid_pairs"
            report["completedPairs"]+=comparison["validPairs"]>0
        report["status"]="complete" if report["completedPairs"]==len(chosen) else "partial_or_unavailable"
    except HTTPError as exc:
        report["status"]="http_"+str(exc.code)
    except (ValueError,TypeError,KeyError,AttributeError,OverflowError):
        report["status"]="invalid_response"
    except Exception:
        report["status"]="connection_error"
    return report

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--probe",action="store_true")
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    a.output.write_text(json.dumps(run(os.getenv("ODDSPAPI_API_KEY",""),a.probe),indent=2),encoding="utf-8")
