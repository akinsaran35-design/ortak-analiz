"""Compare two observations of one fixture; aggregate research only."""
import argparse
import json
import math
import os
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from statistics import median
from urllib.request import Request
from urllib.parse import urlencode
from urllib.error import HTTPError
from oddspapi_prematch_batch import inventory, instant, valid_fixture, read_batch
from global_odds_source_preflight import read_json
from global_odds_account_guard import check_account

def snapshot(data, fid, identity, observed, end):
    if not valid_fixture(data, observed, end) or data["fixtureId"] != fid:
        raise ValueError("fixture_mismatch_or_started")
    if (data["tournamentId"], instant(data["startTime"])) != identity:
        raise ValueError("fixture_identity_changed")
    result = {}
    for slug, book in data["bookmakerOdds"].items():
        if book.get("bookmakerIsActive") is not True or book.get("suspended") is not False:
            continue
        for mid, market in book.get("markets", {}).items():
            if market.get("marketActive") is not True:
                continue
            for oid, outcome in market.get("outcomes", {}).items():
                p = outcome.get("players", {}).get("0", {})
                price = p.get("price")
                if p.get("active") is not True or type(price) not in (int,float) or not math.isfinite(price) or price <= 1:
                    continue
                try:
                    stamp = instant(p["changedAt"])
                except (ValueError, TypeError, KeyError, AttributeError):
                    continue
                if stamp > observed or stamp >= identity[1]:
                    continue
                result[(slug, mid, oid)] = (price, stamp)
    return result

def compare(first, second, t1, t2):
    if t2 <= t1:
        raise ValueError("observation_order")
    common = first.keys() & second.keys()
    counts = dict(paired=len(common), removed=len(first.keys()-second.keys()),
                  added=len(second.keys()-first.keys()), unchanged=0,
                  decreased=0, increased=0, inconsistent=0, refreshedSamePrice=0)
    magnitudes = []
    for k in common:
        p1,s1=first[k]
        p2,s2=second[k]
        if s2 < s1 or (p1 != p2 and not t1 < s2 <= t2):
            counts["inconsistent"] += 1
        elif p2 < p1:
            counts["decreased"] += 1
            magnitudes.append((p1-p2)/p1*100)
        elif p2 > p1:
            counts["increased"] += 1
            magnitudes.append((p2-p1)/p1*100)
        else:
            counts["unchanged"] += 1
            counts["refreshedSamePrice"] += s2 > s1
    counts["medianAbsoluteChangePct"] = round(median(magnitudes), 4) if magnitudes else None
    counts["validPairs"] = counts["paired"] - counts["inconsistent"]
    counts["changedSharePct"] = round(100*len(magnitudes)/counts["validPairs"], 4) if counts["validPairs"] else None
    return counts

def run(key, enabled=False, reader=read_json, board_reader=read_batch, clock=None, sleeper=time.sleep, interval_minutes=1):
    report={"mode":"research_only","status":"disabled","productionEnabled":False,
            "rawPublished":False,"quotaCallsAttempted":0,"coverage":None,
            "verifiedForeignBookmakers":None,"independentBookmakers":None}
    if type(interval_minutes) is not int or interval_minutes not in (1,15,30,60):
        raise ValueError("unsupported_interval")
    report["requestedIntervalMinutes"]=interval_minutes
    if not enabled:
        return report
    clock=clock or (lambda:datetime.now(timezone.utc))
    account=check_account(key,reader)
    if not account.get("catalogAllowed") or account.get("remainingRequests",0)<8:
        report["status"]="account_guard_blocked"
        return report
    start=clock()
    end=start+timedelta(hours=12)
    def request(path, params, read):
        report["quotaCallsAttempted"]+=1
        req=Request("https://api.oddspapi.io/v4/"+path+"?"+urlencode({"apiKey":key,**params}),headers={"Accept":"application/json"})
        return read(req)
    try:
        rows=inventory(request("fixtures",{"sportId":10,"statusId":0,"hasOdds":"true","from":start.isoformat(),"to":end.isoformat()},reader),start,end)
        eligible={k:v for k,v in rows.items() if v[1]>clock()+timedelta(minutes=max(20,interval_minutes+10))}
        report["eligibleFixtures"]=len(eligible)
        if not eligible:
            report["status"]="no_eligible_fixture"
            return report
        fid=min(eligible,key=lambda k:(eligible[k][1],k))
        args={"fixtureId":fid,"verbosity":3,"language":"en","oddsFormat":"decimal"}
        a=request("odds",args,board_reader)
        t1=clock()
        first=snapshot(a,fid,eligible[fid],t1,end)
        del a
        report["firstCount"]=len(first)
        if not first:
            report["status"]="empty_first_snapshot"
            return report
        if clock()+timedelta(minutes=interval_minutes+5)>=eligible[fid][1]:
            report["status"]="kickoff_guard"
            return report
        sleeper(interval_minutes*60)
        if clock()+timedelta(minutes=5)>=eligible[fid][1]:
            report["status"]="kickoff_guard"
            return report
        b=request("odds",args,board_reader)
        t2=clock()
        second=snapshot(b,fid,eligible[fid],t2,end)
        report["secondCount"]=len(second)
        report["intervalSeconds"]=round((t2-t1).total_seconds(),2)
        report["coverage"]=compare(first,second,t1,t2)
        report["status"]="paired_observations_received" if report["coverage"]["validPairs"] else "no_valid_matching_observations"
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
    p.add_argument("--interval-minutes",type=int,choices=(1,15,30,60),default=1)
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    a.output.write_text(json.dumps(run(os.getenv("ODDSPAPI_API_KEY",""),a.probe,interval_minutes=a.interval_minutes),indent=2),encoding="utf-8")
