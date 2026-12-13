"""Read-only alternative-source probe. No credential, no data; never modify model archives."""
import json,os,re
from urllib.request import Request,build_opener,HTTPRedirectHandler
from urllib.error import HTTPError,URLError
from pathlib import Path

BASE="https://api.pitchapi.dev/v1/"
TARGETS=(("sco.1","Scotland","Premiership"),("bel.1","Belgium","First Division A"),
    ("ger.2","Germany","2. Bundesliga"),("esp.2","Spain","LaLiga2"),
    ("ita.2","Italy","Serie B"),("fra.2","France","Ligue 2"))

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        return None

def get(path,key):
    if not re.fullmatch(r"[a-zA-Z0-9_/]+",path):
        raise ValueError("invalid path")
    req=Request(BASE+path,headers={"X-API-KEY":key,"Accept":"application/json"})
    with build_opener(NoRedirect()).open(req,timeout=20) as res:
        raw=res.read(4_000_001)
    if len(raw)>4_000_000:
        raise ValueError("response exceeds limit")
    payload=json.loads(raw)
    if not isinstance(payload,dict) or "data" not in payload or "error" in payload:
        raise ValueError("invalid envelope")
    return payload["data"]

def catalog(data):
    rows=data.get("leagues") if isinstance(data,dict) else data
    if not isinstance(rows,list):
        raise ValueError("invalid league catalogue")
    out=[]
    for code,country,name in TARGETS:
        matches=[]
        for item in rows:
            if not isinstance(item,dict):
                continue
            nation=item.get("country")
            if isinstance(nation,dict):
                nation=nation.get("name")
            if item.get("name")==name and nation==country and isinstance(item.get("id"),str) and re.fullmatch(r"l_[A-Za-z0-9]{6}",item["id"]):
                matches.append(item["id"])
        out.append(dict(league=code,country=country,name=name,status="matched" if len(matches)==1 else "missing_or_ambiguous",providerId=matches[0] if len(matches)==1 else None))
    ids=[v["providerId"] for v in out if v["providerId"]]
    for v in out:
        if v["providerId"] and ids.count(v["providerId"])>1:
            v.update(status="duplicate_provider_id",providerId=None)
    return out

SAFE_CODES={"UNAUTHORIZED","INVALID_PARAMETER","RESOURCE_NOT_FOUND","ANALYTICS_UNAVAILABLE",
    "HALVES_UNAVAILABLE","INTERNAL_SERVER_ERROR","RATE_LIMIT_EXCEEDED","DAILY_QUOTA_EXCEEDED",
    "FORBIDDEN","ACCESS_DENIED","IP_NOT_ALLOWED"}

def safe_http_diagnostics(exc):
    result=dict(httpStatus=exc.code,responseFormat="unknown",providerErrorCode=None,requestId=None)
    try:
        content_type=exc.headers.get_content_type() if exc.headers else ""
        request_id=exc.headers.get("X-Request-ID","") if exc.headers else ""
        # Only conventional UUID-shaped request IDs are safe to log.
        if re.fullmatch(r"[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}",request_id):
            result["requestId"]=request_id
        raw=exc.read(8192)
        if content_type=="application/json":
            result["responseFormat"]="json"
            payload=json.loads(raw)
            error=payload.get("error") if isinstance(payload,dict) else None
            code=error.get("code") if isinstance(error,dict) else None
            if isinstance(code,str) and code in SAFE_CODES:
                result["providerErrorCode"]=code
        elif content_type=="text/html":
            result["responseFormat"]="html"
        elif content_type.startswith("text/"):
            result["responseFormat"]="text"
    except (OSError,ValueError,TypeError,AttributeError):
        pass
    return result

def run(key,reader=get):
    report=dict(version="6.51c",source="PitchAPI",mode="connection_catalog_probe",
        status="missing_key",keyFormatValid=False,leagues=[],matched=0,xgValidated=False,xtValidated=False,
        usedForTraining=False,existingArchivesModified=False,productionModelValidated=False)
    if not key:
        return report
    if not re.fullmatch(r"pk_(?:live|test)_[A-Za-z0-9_-]+",key):
        report["status"]="invalid_key_format"
        return report
    report["keyFormatValid"]=True
    # Report only safe diagnostics, never raw response or exception text.
    try:
        data=reader("leagues",key)
        rows=data.get("leagues") if isinstance(data,dict) else data
        report["leagues"]=catalog(data)
        # Inspect only public league metadata; never log arbitrary response fields.
        report["catalogCount"]=len(rows)
        def safe_name(v):
            return v if isinstance(v,str) and len(v)<=100 and re.fullmatch(r"[\w .&'()/–-]+",v) else None
        report["catalogMetadata"]=[]
        for item in rows[:150]:
            if not isinstance(item,dict):continue
            nation=item.get("country")
            if isinstance(nation,dict):nation=nation.get("name")
            ident=item.get("id")
            report["catalogMetadata"].append(dict(name=safe_name(item.get("name")),country=safe_name(nation),id=ident if isinstance(ident,str) and re.fullmatch(r"l_[A-Za-z0-9]{6}",ident) else None))
        report["matched"]=sum(v["status"]=="matched" for v in report["leagues"])
        report["status"]="catalog_received"
    except HTTPError as exc:
        report.update(status="http_error",**safe_http_diagnostics(exc))
    except (URLError,OSError,ValueError,TypeError,KeyError,AttributeError) as exc:
        report.update(status="connection_or_schema_error",errorType=type(exc).__name__)
    return report

def xg_pilot(rows,key,reader):
    # Exact unique catalogue names only; country-ambiguous names remain excluded.
    import math
    from datetime import date
    targets=("Super Lig","1. Lig","LaLiga","LaLiga2","Ligue 1","Ligue 2","Eredivisie","Liga Portugal","Championship","2. Bundesliga")
    output=[]
    for name in targets:
        item=dict(name=name,status="unavailable",validShotMatches=0)
        output.append(item)
        candidates=[v for v in rows if isinstance(v,dict) and v.get("name")==name and isinstance(v.get("id"),str) and re.fullmatch(r"l_[A-Za-z0-9]{6}",v["id"])]
        if len(candidates)!=1:
            item["status"]="ambiguous_catalogue";continue
        ident=candidates[0]["id"]
        item["providerId"]=ident
        try:
            data=reader("leagues/"+ident+"/matches",key)
            matches=data.get("matches") if isinstance(data,dict) else data
            if not isinstance(matches,list):raise ValueError("match schema")
            item["returnedMatches"]=len(matches)
            eligible=[]
            for m in matches:
                if not isinstance(m,dict):continue
                mid=m.get("id")
                if not isinstance(mid,str) or not re.fullmatch(r"m_[A-Za-z0-9]+",mid):continue
                if type(m.get("score_home")) is not int or type(m.get("score_away")) is not int:continue
                try:d=date.fromisoformat(m["date"])
                except (KeyError,TypeError,ValueError):continue
                if d>=date.today():continue
                eligible.append((d,mid))
            item["eligibleMatches"]=len(eligible)
            for d,mid in sorted(set(eligible),reverse=True)[:2]:
                shots=reader("matches/"+mid+"/shots",key)
                periods=shots.get("periods") if isinstance(shots,dict) else None
                if not isinstance(periods,list):continue
                allshots=[s for period in periods if isinstance(period,dict) for s in (period.get("shots") or [])]
                if not allshots:continue
                if any(not isinstance(s,dict) or type(s.get("expected_goals")) not in (int,float) or not math.isfinite(s["expected_goals"]) or not 0<=s["expected_goals"]<=1 or not isinstance(s.get("team_id"),str) for s in allshots):continue
                if len({s["team_id"] for s in allshots})!=2:continue
                item["validShotMatches"]+=1
            item["status"]="shot_schema_observed" if item["validShotMatches"] else "no_valid_shot_sample"
        except HTTPError as exc:item.update(status="http_error",**safe_http_diagnostics(exc))
        except (URLError,OSError,ValueError,TypeError,KeyError,AttributeError) as exc:item.update(status="schema_or_connection_error",errorType=type(exc).__name__)
    return dict(mode="research_only",productionApproved=False,independentScoreAgreement=False,leagues=output)

if __name__=="__main__":
    report=run(os.environ.get("PITCHAPI_API_KEY","").strip())
    if report["status"]=="catalog_received" and os.environ.get("PITCHAPI_XG_PILOT")=="1":
        try:
            key=os.environ["PITCHAPI_API_KEY"].strip()
            data=get("leagues",key)
            rows=data.get("leagues") if isinstance(data,dict) else data
            report["xgPilot"]=xg_pilot(rows,key,get)
        except (HTTPError,URLError,OSError,ValueError,TypeError,KeyError,AttributeError) as exc:
            report["xgPilot"]=dict(mode="research_only",status="unavailable",errorType=type(exc).__name__)
    Path("pitchapi_connection_report.json").write_text(json.dumps(report,indent=2)+"\n")
    print("PITCHAPI_PROBE",json.dumps(report))
