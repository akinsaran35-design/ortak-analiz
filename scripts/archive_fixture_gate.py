"""Require a positive scheduled fixture observation before new archive capture."""
from datetime import datetime,timedelta
from pathlib import Path
import json
from league_config import LEAGUES
from fixture_coverage_audit import ident,TR

def eligible(report,now,daily_stamp):
    out={}
    try:
        stamp=datetime.fromisoformat(report["updatedAt"])
        if report["version"]!="4.92" or report["mode"]!="research_only" or report["source"]!="ESPN" or report["archivesModified"] is not False or report["dailyUpdatedAt"]!=daily_stamp or not timedelta(0)<=now-stamp<=timedelta(minutes=30):return {}
        for r in report["rows"]:
            if r["status"] not in ("same_date","espn_only") or len(r["espn"])!=1:continue
            e=r["espn"][0]
            d=e["date"]
            k=datetime.fromisoformat(e["kickoff"])
            if k.tzinfo is None or k<=now or k.astimezone(TR).date().isoformat()!=d or d<=now.astimezone(TR).date().isoformat() or d not in report["dates"] or not str(e["eventId"]).isdigit():continue
            h,a=e["match"].split(" – ")
            key=(*ident(r["league"],h,a),d)
            if not key[1] or not key[2] or key[1]==key[2]:continue
            if key in out:out[key]=None
            else:out[key]=dict(eventId=e["eventId"],kickoff=e["kickoff"],observedAt=report["updatedAt"],source="ESPN")
        return {k:v for k,v in out.items() if v is not None}
    except (KeyError,ValueError,TypeError,AttributeError):return {}
def load(root,now,daily_stamp):
    try:return eligible(json.loads((Path(root)/"fixture_coverage_audit.json").read_text()),now,daily_stamp)
    except (OSError,ValueError):return {}
def evidence(index,league,home,away,day):
    try:return index.get((*ident(league,home,away),day))
    except (ValueError,KeyError,TypeError,AttributeError):return None
