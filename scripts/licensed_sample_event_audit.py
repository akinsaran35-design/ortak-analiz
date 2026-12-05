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

# Explicit aliases only; unknown identities remain unmatched.
TEAM_GROUPS = [
    ("bournemouth","afc bournemouth"),("arsenal","arsenal fc"),("aston villa","aston villa fc"),
    ("brentford","brentford fc"),("brighton","brighton & hove albion","brighton & hove albion fc","brighton and hove albion"),
    ("burnley","burnley fc"),("chelsea","chelsea fc"),("crystal palace","crystal palace fc"),
    ("everton","everton fc"),("fulham","fulham fc"),("leeds united","leeds united fc","leeds"),
    ("liverpool","liverpool fc"),("manchester city","manchester city fc","man city"),
    ("manchester united","manchester united fc","man utd"),("newcastle united","newcastle united fc","newcastle"),
    ("nottingham forest","nottingham forest fc","notts forest"),("sunderland","sunderland afc","sunderland fc"),
    ("tottenham hotspur","tottenham hotspur fc","tottenham","spurs"),
    ("west ham united","west ham united fc","west ham"),
    ("wolverhampton wanderers","wolverhampton wanderers fc","wolves","wolverhampton")
]
ALIASES = {alias: group[0] for group in TEAM_GROUPS for alias in group}

def identity(name):
    return ALIASES.get(" ".join(name.casefold().split()))

def compare_cache(sample, cache):
    rows=cache["seasons"]["en.1|2025-26"]["rows"]
    index={}
    for row in rows:
        h,a=identity(row["team1"]),identity(row["team2"])
        score=row["score"]["ft"]
        if not h or not a or h==a or not isinstance(score,list) or len(score)!=2 or any(type(x) is not int or x<0 for x in score):
            raise ValueError("invalid_cache_row")
        k=(row["date"],h,a)
        if k in index:
            raise ValueError("duplicate_cache_identity")
        index[k]=tuple(score)
    counts={"scoreAgreement":0,"scoreConflict":0,"notInCache":0,"unresolvedTeamIdentity":0}
    seen=set()
    for day,home,away,score in sample:
        h,a=identity(home),identity(away)
        if not h or not a:
            counts["unresolvedTeamIdentity"]+=1
            continue
        k=(day,h,a)
        if h==a or k in seen:
            raise ValueError("duplicate_canonical_sample_identity")
        seen.add(k)
        label="notInCache" if k not in index else "scoreAgreement" if index[k]==score else "scoreConflict"
        counts[label]+=1
    if sum(counts.values())!=len(sample):
        raise ValueError("reconciliation_count_mismatch")
    return {"cachePath":"football_history_cache.json","cacheSeason":"en.1|2025-26",
            "cacheRows":len(rows),"sampleRows":len(sample),**counts,
            "sourceIndependenceEstablished":False,"cacheModified":False}

def audit(raw, cache=None):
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
    sample_rows=[]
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
        sample_rows.append((stamp.date().isoformat(),home,away,(h,a)))
        teams.update((home,away))
        dates.append(stamp.date().isoformat())
    if not dates:
        raise ValueError("no_premier_league_events")
    report = {"source":SOURCE,"license":"CC BY 4.0","attribution":ATTRIBUTION,
            "sha256":hashlib.sha256(raw).hexdigest(),"allSportEvents":total,
            "premierLeagueEvents":len(keys),"excludedOtherEvents":total-len(keys),
            "teams":len(teams),"firstUTCDate":min(dates),"lastUTCDate":max(dates),
            "matchesPublisherDeclaredCounts":total==2123 and len(keys)==231 and len(teams)==20,
            "scoreIndependentlyVerified":False,"oddsRead":False,"productionEnabled":False}
    if cache is not None:
        report["cacheComparison"]=compare_cache(sample_rows,cache)
    return report

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("file",type=Path)
    p.add_argument("--cache",type=Path)
    a=p.parse_args()
    with a.file.open("rb") as f:
        raw=f.read(LIMIT+1)
    cache=json.loads(a.cache.read_text(encoding="utf-8")) if a.cache else None
    print(json.dumps(audit(raw,cache),indent=2))
