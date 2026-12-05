"""Audit the public CC BY 4.0 events sample only. No odds ingestion."""
import argparse
import csv
import hashlib
import io
import json
from datetime import datetime
from pathlib import Path

SOURCE = "https://huggingface.co/datasets/odds-api-io/historical-closing-odds-sample"
LIMIT = 2 * 1024 * 1024
ATTRIBUTION = "Closing odds data from Odds-API.io, licensed under CC BY 4.0."
FIELDS = {"event_id","league","kickoff_utc","home_team","away_team","home_score","away_score","home_score_regulation","away_score_regulation","result"}

def audit(raw):
    if len(raw)>LIMIT:
        raise ValueError("size_limit")
    reader=csv.DictReader(io.StringIO(raw.decode("utf-8-sig"),newline=""))
    if not reader.fieldnames or not FIELDS.issubset(reader.fieldnames) or len(set(reader.fieldnames))!=len(reader.fieldnames):
        raise ValueError("invalid_header")
    total=0
    ids=set()
    keys=set()
    teams=set()
    dates=[]
    for row in reader:
        total+=1
        if total>10000 or None in row or any(row.get(k) is None for k in FIELDS):
            raise ValueError("invalid_row")
        eid=row["event_id"].strip()
        if not eid.isascii() or not eid.isdecimal() or int(eid)<=0 or int(eid) in ids:
            raise ValueError("invalid_or_duplicate_event")
        ids.add(int(eid))
        if row["league"].strip().casefold() not in {"premier league","english premier league","england premier league","england - premier league"}:
            continue
        stamp=datetime.fromisoformat(row["kickoff_utc"].replace("Z","+00:00"))
        if stamp.tzinfo is None or stamp.utcoffset().total_seconds()!=0:
            raise ValueError("not_utc")
        home,away=(row[k].strip().casefold() for k in ("home_team","away_team"))
        if not home or not away or home==away:
            raise ValueError("invalid_teams")
        key=(stamp.date(),home,away)
        if key in keys:
            raise ValueError("duplicate_fixture")
        keys.add(key)
        scores=[int(row[k]) for k in ("home_score","away_score","home_score_regulation","away_score_regulation")]
        if min(scores)<0 or max(scores)>30 or scores[:2]!=scores[2:]:
            raise ValueError("invalid_football_scores")
        h,a=scores[:2]
        if row["result"]!=("home" if h>a else "away" if a>h else "draw"):
            raise ValueError("result_mismatch")
        teams.update((home,away))
        dates.append(stamp.date().isoformat())
    if not dates:
        raise ValueError("no_premier_league_events")
    return {"source":SOURCE,"license":"CC BY 4.0","attribution":ATTRIBUTION,
            "sha256":hashlib.sha256(raw).hexdigest(),"allSportEvents":total,
            "premierLeagueEvents":len(keys),"excludedOtherEvents":total-len(keys),
            "teams":len(teams),"firstUTCDate":min(dates),"lastUTCDate":max(dates),
            "matchesPublisherDeclaredCounts":total==2123 and len(keys)==231 and len(teams)==20,
            "scoreIndependentlyVerified":False,"oddsRead":False,"productionEnabled":False}

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("file",type=Path)
    a=p.parse_args()
    with a.file.open("rb") as f:
        raw=f.read(LIMIT+1)
    print(json.dumps(audit(raw),indent=2))
