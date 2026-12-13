"""Bounded historical-data coverage research, no forecasts or raw publication."""
import argparse
import json
import math
import os
import time
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.request import Request, build_opener
from urllib.parse import urlencode
from urllib.error import HTTPError
from global_odds_source_preflight import read_json, NoRedirect
from global_odds_account_guard import check_account

def read_inventory(req):
    """Bound historical fixture lists separately from small account responses."""
    limit = 8*1024*1024
    with build_opener(NoRedirect()).open(req, timeout=30) as response:
        raw = response.read(limit+1)
    if len(raw)>limit:
        raise ValueError("inventory_size_limit")
    return json.loads(raw)

def validation_reason(exc):
    # Fixed labels only; never serialize exception messages from untrusted input.
    if isinstance(exc, json.JSONDecodeError):
        return "invalid_json"
    allowed = {"response_size","inventory_size_limit","invalid_fixtures",
               "invalid_fixture","invalid_or_duplicate_id","not_settled_soccer",
               "outside_requested_window","missing_category","timezone_required",
               "fixture_mismatch","invalid_books","unexpected_book",
               "invalid_history","invalid_snapshot","inventory_count_mismatch"}
    if type(exc) is ValueError and len(exc.args)==1 and isinstance(exc.args[0],str) and exc.args[0] in allowed:
        return exc.args[0]
    return "missing_or_invalid_field"

def provider_error_code(exc):
    """Return an allowlisted provider code, never the response message or URL."""
    allowed = {"FIXTURE_NOT_FOUND","NOT_FOUND","INVALID_PARAMETER","MISSING_PARAMETER",
               "MISSING_PARAMETERS","RESTRICTED_ACCESS","REQUEST_LIMIT_EXCEEDED",
               "RATE_LIMITED","UNAUTHORIZED","NO_ODDS_FOUND","HISTORICAL_ODDS_NOT_FOUND"}
    try:
        body = json.loads(exc.read(16384))
        if not isinstance(body, dict):
            return None
        code = body.get("code")
        if not isinstance(code, str):
            nested = body.get("error")
            code = nested.get("code") if isinstance(nested, dict) else None
        return code if isinstance(code,str) and code in allowed else None
    except Exception:
        return None

def instant(s):
    t = datetime.fromisoformat(s.replace("Z", "+00:00"))
    if t.tzinfo is None:
        raise ValueError("timezone_required")
    return t

def fixture_inventory(data, start, end, exclusions=None):
    if not isinstance(data, list):
        raise ValueError("invalid_fixtures")
    rows = {}
    seen = set()
    for item in data:
        if not isinstance(item, dict):
            raise ValueError("invalid_fixture")
        fid = item.get("fixtureId")
        if not isinstance(fid, str) or not fid.strip() or fid in seen:
            raise ValueError("invalid_or_duplicate_id")
        seen.add(fid)
        if item.get("sportId") != 10 or item.get("statusId") != 2 or type(item.get("hasOdds")) is not bool:
            raise ValueError("not_settled_soccer")
        kickoff = instant(item["startTime"])
        if not start <= kickoff < end:
            if exclusions is not None:
                exclusions["beforeWindow" if kickoff < start else "atOrAfterWindow"] += 1
            continue
        category = item.get("categorySlug")
        if not isinstance(category, str) or not category.strip():
            raise ValueError("missing_category")
        rows[fid] = (kickoff, category, item["hasOdds"])
    return rows

def history_coverage(data, fixture, kickoff):
    if not isinstance(data, dict) or data.get("fixtureId") != fixture:
        raise ValueError("fixture_mismatch")
    books = data.get("bookmakers")
    if not isinstance(books, dict):
        raise ValueError("invalid_books")
    # A single documented full-time outcome is a coverage sample, not a movement signal.
    snapshots, covered = 0, 0
    for slug, book in books.items():
        if slug != "pinnacle":
            raise ValueError("unexpected_book")
        rows = book.get("markets", {}).get("101", {}).get("outcomes", {}).get("101", {}).get("players", {}).get("0", [])
        if not isinstance(rows, list):
            raise ValueError("invalid_history")
        timestamps = set()
        for row in rows:
            stamp = instant(row["createdAt"])
            price = row["price"]
            if type(price) not in (int,float) or not math.isfinite(price) or price <= 1 or type(row["active"]) is not bool:
                raise ValueError("invalid_snapshot")
            if stamp < kickoff and row["active"]:
                timestamps.add(stamp)
        snapshots += len(timestamps)
        covered += bool(timestamps)
    return {"prematchActiveTimestamps": snapshots, "booksWithSamples": covered}

def select_samples(inventory, limit):
    """Deterministic category-diverse coverage sample, not a representative survey."""
    ordered = sorted(inventory, key=lambda fid: (inventory[fid][0], fid))
    selected, categories = [], set()
    for fid in ordered:
        category = inventory[fid][1]
        if category in categories:
            continue
        selected.append(fid)
        categories.add(category)
        if len(selected) == limit:
            return selected
    selected_set = set(selected)
    return (selected + [fid for fid in ordered if fid not in selected_set])[:limit]

def run(key, enabled=False, reader=read_json, now=None, sample_count=1, sleeper=time.sleep, days_ago=1):
    if type(sample_count) is not int or sample_count not in (1,3,5):
        raise ValueError("unsupported_sample_count")
    if type(days_ago) is not int or days_ago not in (1,7,30,90):
        raise ValueError("unsupported_days_ago")
    report = {"mode":"research_only","productionEnabled":False,"rawPublished":False,
              "fixtureCount":None,"fixtureCategories":None,"sample":None,"status":"disabled",
              "stage":"disabled","providerErrorCode":None,"requestsAttempted":0,
              "settledFixtureCount":None,"validationReason":None,"inventoryRowsReceived":None,
              "excludedOutsideWindow":None,"requestedWindowUTC":None,
              "historicalSampleAttempted":False,"sampleCurrentOddsFlag":None,
              "historicalCoverage":None,"requestedSampleCount":sample_count,
              "samplingRepresentative":False,"historicalSpacingSeconds":6,"spacingWaits":0,
              "requestedDaysAgo":days_ago,"settledCategoryCount":None}
    if not enabled:
        return report
    report["stage"] = "account"
    account = check_account(key, reader)
    if not account["catalogAllowed"]:
        report["status"] = account["status"]
        return report
    if sample_count > 1 and account.get("remainingRequests",0) < sample_count+6:
        report["status"] = "quota_reserve"
        return report
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        raise ValueError("timezone_required")
    start = now.astimezone(timezone.utc).replace(hour=0,minute=0,second=0,microsecond=0)-timedelta(days=days_ago)
    end = start+timedelta(days=1)
    report["requestedWindowUTC"] = {"start":start.isoformat(),"endExclusive":end.isoformat()}
    def get(path, params):
        report["stage"] = path
        report["requestsAttempted"] += 1
        read = read_inventory if path == "fixtures" and reader is read_json else reader
        return read(Request("https://api.oddspapi.io/v4/"+path+"?"+urlencode({"apiKey":key,**params}),headers={"Accept":"application/json"}))
    try:
        data = get("fixtures",{"sportId":10,"statusId":2,"language":"en","from":start.strftime("%Y-%m-%dT%H:%M:%SZ"),"to":end.strftime("%Y-%m-%dT%H:%M:%SZ")})
        report["inventoryRowsReceived"] = len(data) if isinstance(data,list) else None
        exclusions = {"beforeWindow":0,"atOrAfterWindow":0}
        inventory = fixture_inventory(data,start,end,exclusions)
        if len(inventory)+sum(exclusions.values()) != len(data):
            raise ValueError("inventory_count_mismatch")
        report["excludedOutsideWindow"] = exclusions
        report["settledFixtureCount"] = len(inventory)
        report["settledCategoryCount"] = len({v[1] for v in inventory.values()})
        rows = {fid: v for fid,v in inventory.items() if v[2]}
        report.update(fixtureCount=len(rows),fixtureCategories=len(set(v[1] for v in rows.values())),status="fixture_inventory_received")
        if not inventory:
            report["status"] = "no_in_window_fixtures"
            return report
        # Current odds availability does not establish historical coverage.
        selected = sorted(inventory)[:1] if sample_count == 1 else select_samples(inventory,sample_count)
        coverage = {"selectedFixtures":len(selected),"selectedCategories":len({inventory[f][1] for f in selected}),
                    "attemptedFixtures":0,"fixturesWithHistory":0,"emptyFixtures":0,
                    "failedFixtures":0,"unattemptedFixtures":len(selected),
                    "activePrematchTimestamps":0,"failureCounts":{},"providerErrorCounts":{}}
        report["historicalCoverage"] = coverage
        for index,fid in enumerate(selected):
            # Provider documents a 5-second minimum between historical requests.
            # Wait six seconds after the preceding response, including a 404.
            # A 429 still terminates the run; do not retry or bypass provider limits.
            if index:
                sleeper(6)
                report["spacingWaits"] += 1
            report["historicalSampleAttempted"] = True
            coverage["attemptedFixtures"] += 1
            coverage["unattemptedFixtures"] -= 1
            if sample_count == 1:
                report["sampleCurrentOddsFlag"] = inventory[fid][2]
            try:
                result = get("historical-odds",{"fixtureId":fid,"bookmakers":"pinnacle","outcomeId":101})
                sample = history_coverage(result,fid,inventory[fid][0])
                if sample_count == 1:
                    report["sample"] = sample
                n = sample["prematchActiveTimestamps"]
                coverage["activePrematchTimestamps"] += n
                coverage["fixturesWithHistory" if n else "emptyFixtures"] += 1
            except Exception as exc:
                coverage["failedFixtures"] += 1
                reason = ("http_"+str(exc.code) if isinstance(exc,HTTPError) else
                          validation_reason(exc) if isinstance(exc,(ValueError,TypeError,KeyError,AttributeError,OverflowError)) else "connection_error")
                coverage["failureCounts"][reason] = coverage["failureCounts"].get(reason,0)+1
                if isinstance(exc,HTTPError):
                    code = provider_error_code(exc)
                    label = code or "unknown"
                    coverage["providerErrorCounts"][label] = coverage["providerErrorCounts"].get(label,0)+1
                    report["providerErrorCode"] = code
                    # Mark consumed error body so the outer handler cannot overwrite this code.
                    exc.coverage_code_read = True
                # Only a non-restricted 404 may be isolated; no retry of the same fixture.
                if (not isinstance(exc,HTTPError) or exc.code != 404 or sample_count == 1 or
                        report["providerErrorCode"] in {"RESTRICTED_ACCESS","UNAUTHORIZED","REQUEST_LIMIT_EXCEEDED","RATE_LIMITED","INVALID_PARAMETER","MISSING_PARAMETER","MISSING_PARAMETERS"}):
                    raise
        if coverage["failedFixtures"]:
            report["status"] = "partial_history_coverage"
        elif coverage["fixturesWithHistory"]:
            report["status"] = "sample_received" if sample_count == 1 else "coverage_sample_received"
        else:
            report["status"] = "sample_without_active_prematch_timestamps" if sample_count == 1 else "coverage_sample_empty"
    except HTTPError as exc:
        report["status"] = "http_"+str(exc.code)
        if not getattr(exc,"coverage_code_read",False):
            report["providerErrorCode"] = provider_error_code(exc)
    except (ValueError,TypeError,KeyError,AttributeError,OverflowError) as exc:
        report["status"] = "invalid_response"
        report["validationReason"] = validation_reason(exc)
    except Exception:
        report["status"] = "connection_error"
    return report

if __name__ == "__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--probe",action="store_true")
    p.add_argument("--sample-count",type=int,choices=(1,3,5),default=1)
    p.add_argument("--days-ago",type=int,choices=(1,7,30,90),default=1)
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    a.output.write_text(json.dumps(run(os.getenv("ODDSPAPI_API_KEY",""),a.probe,sample_count=a.sample_count,days_ago=a.days_ago),indent=2))
