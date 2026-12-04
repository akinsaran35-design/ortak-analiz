"""Opt-in aggregate-only prematch batch coverage test. No forecasts or public odds."""
import argparse
import json
import math
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.request import Request, build_opener
from urllib.parse import urlencode
from urllib.error import HTTPError
from global_odds_source_preflight import NoRedirect, read_json
from global_odds_account_guard import check_account

def instant(value):
    t = datetime.fromisoformat(value.replace("Z","+00:00"))
    if t.tzinfo is None:
        raise ValueError("timezone_required")
    return t

def valid_fixture(row, start, end):
    return (isinstance(row,dict) and type(row.get("sportId")) is int and row["sportId"]==10
            and type(row.get("statusId")) is int and row["statusId"]==0
            and row.get("hasOdds") is True and row.get("trueStartTime") is None
            and row.get("trueEndTime") is None and start < instant(row["startTime"]) < end
            and isinstance(row.get("fixtureId"),str) and bool(row["fixtureId"].strip())
            and type(row.get("tournamentId")) is int and row["tournamentId"]>0)

def inventory(data,start,end):
    if not isinstance(data,list):
        raise ValueError("invalid_fixture_list")
    rows={}
    for row in data:
        if not valid_fixture(row,start,end):
            continue
        fid=row["fixtureId"]
        if fid in rows:
            raise ValueError("duplicate_fixture")
        rows[fid]=(row["tournamentId"],instant(row["startTime"]))
    return rows

def batch_rows(data):
    if isinstance(data,list):
        return data
    if isinstance(data,dict) and "fixtureId" in data:
        return [data]
    if isinstance(data,dict) and isinstance(data.get("fixtures"),list):
        return data["fixtures"]
    if isinstance(data,dict) and all(isinstance(v,dict) and v.get("fixtureId")==k for k,v in data.items()):
        return list(data.values())
    raise ValueError("unknown_batch_shape")

def summarize(data,expected,start,end):
    seen=set()
    covered=set()
    books=set()
    markets=set()
    count=0
    for row in batch_rows(data):
        if not valid_fixture(row,start,end):
            continue
        fid=row["fixtureId"]
        if fid not in expected or expected[fid]!=(row["tournamentId"],instant(row["startTime"])):
            continue
        if fid in seen:
            raise ValueError("duplicate_batch_fixture")
        seen.add(fid)
        kickoff=instant(row["startTime"])
        offered=row.get("bookmakerOdds")
        if not isinstance(offered,dict):
            raise ValueError("missing_bookmaker_odds")
        for slug,book in offered.items():
            if not isinstance(book,dict) or book.get("bookmakerIsActive") is not True or book.get("suspended") is not False:
                continue
            for mid,market in book.get("markets",{}).items():
                if market.get("marketActive") is not True:
                    continue
                for outcome in market.get("outcomes",{}).values():
                    price=outcome.get("players",{}).get("0",{})
                    if price.get("active") is not True:
                        continue
                    v=price.get("price")
                    if type(v) not in (float,int) or not math.isfinite(v) or v<=1:
                        continue
                    try:
                        changed=instant(price["changedAt"])
                    except (ValueError,KeyError,TypeError,AttributeError):
                        continue
                    if changed>start or changed>=kickoff:
                        continue
                    count+=1
                    books.add(slug)
                    markets.add(mid)
                    covered.add(fid)
    return {"matchedFixtures":len(seen),"fixturesWithValidPrices":len(covered),
            "observedBookmakerSlugs":len(books),"observedMarketIds":len(markets),
            "activeStandardPrices":count,"independentBookmakers":None,
            "verifiedForeignBookmakers":None,"movementVerified":False}

def read_batch(req):
    # Large boards are documented. Bound memory and fail closed if exceeded.
    limit=96*1024*1024
    with build_opener(NoRedirect()).open(req,timeout=60) as response:
        raw=response.read(limit+1)
    if len(raw)>limit:
        raise ValueError("batch_size_limit")
    return json.loads(raw)

def run(key,enabled=False,reader=read_json,batch_reader=read_batch,clock=None):
    report={"mode":"research_only","status":"disabled","productionEnabled":False,
            "rawPublished":False,"quotaChargedCallsAttempted":0,
            "fixtureCount":None,"tournamentsQueried":None,"coverage":None,
            "requestStage":None,"providerErrorCode":None,"fixturesQueried":0,"strategy":"direct_fixture_coverage"}
    if not enabled:
        return report
    clock=clock or (lambda:datetime.now(timezone.utc))
    account=check_account(key,reader)
    if not account.get("catalogAllowed") or account.get("remainingRequests",0)<7:
        report["status"]="account_guard_blocked"
        return report
    start=clock()
    end=start+timedelta(hours=12)
    def request(path,params,read):
        report["requestStage"]=path
        report["quotaChargedCallsAttempted"]+=1
        req=Request("https://api.oddspapi.io/v4/"+path+"?"+urlencode({"apiKey":key,**params}),headers={"Accept":"application/json"})
        return read(req)
    try:
        rows=inventory(request("fixtures",{"sportId":10,"statusId":0,"hasOdds":"true",
                            "from":start.isoformat(),"to":end.isoformat()},reader),start,end)
        report["fixtureCount"]=len(rows)
        # Select one future fixture with at least 15 minutes before kickoff.
        if not rows:
            report["status"]="no_future_fixtures"
            return report
        eligible={k:v for k,v in rows.items() if v[1]>clock()+timedelta(minutes=15)}
        if not eligible:
            report["status"]="no_eligible_fixture"
            return report
        fid=min(eligible,key=lambda k:(eligible[k][1],k))
        expected={fid:eligible[fid]}
        report["tournamentsQueried"]=0
        report["fixturesQueried"]=1
        data=request("odds",{"fixtureId":fid,"verbosity":3,"language":"en","oddsFormat":"decimal"},batch_reader)
        report["coverage"]=summarize(data,expected,clock(),end)
        report["status"]="direct_coverage_received" if report["coverage"]["fixturesWithValidPrices"] else "no_valid_prices"
    except HTTPError as exc:
        report["status"]="http_"+str(exc.code)
        try:
            body=json.loads(exc.read(8192))
            code=body.get("code")
            if isinstance(code,str) and code in ("MISSING_PARAMETER","MISSING_PARAMETERS","INVALID_PARAMETER","RESTRICTED_ACCESS","RATE_LIMIT_EXCEEDED","UNAUTHORIZED"):
                report["providerErrorCode"]=code
        except (ValueError,TypeError,AttributeError,OSError):
            pass
    except (ValueError,TypeError,KeyError,AttributeError,OverflowError):
        report["status"]="invalid_or_oversized_response"
    except Exception:
        report["status"]="connection_error"
    return report

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--probe",action="store_true")
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    a.output.write_text(json.dumps(run(os.getenv("ODDSPAPI_API_KEY",""),a.probe),indent=2),encoding="utf-8")
