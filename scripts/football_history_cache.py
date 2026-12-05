"""Bounded last-good historical scores only. Never replay old fixtures as live."""
import json
from datetime import date,datetime,timedelta
from pathlib import Path

PATH=Path("football_history_cache.json")
MAX_AGE=timedelta(hours=72)
SCORE_SUPPLEMENT=Path(__file__).resolve().parents[1]/"research/licensed-premier-league-2025-26-supplement.json"

def read():
    try:
        doc=json.loads(PATH.read_text(encoding="utf-8"))
        if doc.get("version")=="6.96" and isinstance(doc.get("seasons"),dict):return doc
    except (OSError,ValueError,TypeError,AttributeError):pass
    return {"version":"6.96","seasons":{}}

def rows_only(rows,season,cutoff):
    year=int(season[:4])
    grouped={}
    for r in rows:
        try:
            d=date.fromisoformat(r["date"])
            h,a=r["team1"],r["team2"]
            ft=r["score"]["ft"]
            if not date(year,7,1)<=d<date(year+1,7,1) or d>=cutoff or not all(isinstance(x,str) and x.strip() for x in (h,a)) or h==a or not isinstance(ft,list) or len(ft)!=2 or not all(type(n) is int and n>=0 for n in ft):continue
            key=(d.isoformat(),h,a)
            grouped.setdefault(key,[]).append(ft)
        except (KeyError,ValueError,TypeError,AttributeError):continue
    return [dict(date=k[0],team1=k[1],team2=k[2],score={"ft":v[0]}) for k,v in sorted(grouped.items()) if len({tuple(x) for x in v})==1]

def merge_score_supplement(scores,code,season,cutoff):
    """Keep reviewed missing scores in the historical cache only."""
    if (code,season)!=("en.1","2025-26"):
        return scores
    from licensed_sample_event_audit import identity
    doc=json.loads(SCORE_SUPPLEMENT.read_text(encoding="utf-8"))
    if (doc.get("league"),doc.get("season"),doc.get("license"),doc.get("sampleSha256"))!=(code,season,"CC BY 4.0","4b3ace44b3808bf1ade80161038af6f8b25bbd5e6b002f2db2a5e04d6fad6e1d"):
        raise ValueError("invalid_score_supplement_metadata")
    supplement=doc["rows"]
    if len(supplement)!=19 or any(r["score"]["ft"]!=[0,0] for r in supplement):
        raise ValueError("invalid_score_supplement")
    if len(rows_only(supplement,season,date(2026,7,1)))!=19:
        raise ValueError("invalid_score_supplement_rows")
    def pair(r):
        return identity(r["team1"]),identity(r["team2"])
    pairs={pair(r) for r in scores}
    extra_pairs=[pair(r) for r in supplement]
    if any(None in p or p[0]==p[1] for p in extra_pairs) or len(set(extra_pairs))!=19:
        raise ValueError("invalid_score_supplement_identity")
    if any(None in p for p in pairs):
        return scores
    added=[]
    for r in supplement:
        if date.fromisoformat(r["date"])<cutoff and pair(r) not in pairs:
            added.append(r)
            pairs.add(pair(r))
    return sorted([*scores,*added],key=lambda r:(r["date"],r["team1"],r["team2"]))

def fresh_score_coverage(rows,cutoff,score_parser):
    """Past kickoff dates are not proof a match was played."""
    report={"pastDatedRows":0,"validFinalScores":0,"missingOrInvalidFinalScores":0,
            "goallessFinalScores":0,"unknownDateRows":0}
    for row in rows:
        try:
            day=date.fromisoformat(str(row.get("date") or row.get("datetime"))[:10])
        except (ValueError,TypeError,AttributeError):
            report["unknownDateRows"]+=1
            continue
        if day>=cutoff:
            continue
        report["pastDatedRows"]+=1
        score=score_parser(row)
        if score is None:
            report["missingOrInvalidFinalScores"]+=1
        else:
            report["validFinalScores"]+=1
            report["goallessFinalScores"]+=tuple(score)==(0,0)
    return report

def supplement_fresh_history(rows,code,season,cutoff,score_parser):
    """Append reviewed historical results, never replace a fresh valid score."""
    if (code,season)!=("en.1","2025-26"):
        return list(rows),0
    scored=[]
    for row in rows:
        score=score_parser(row)
        if score is None:
            continue
        # Fail closed on unfamiliar source shapes instead of guessing identity.
        try:
            day=date.fromisoformat(row["date"])
            h,a=row["team1"],row["team2"]
            if not isinstance(h,str) or not isinstance(a,str):
                return list(rows),0
        except (KeyError,ValueError,TypeError):
            return list(rows),0
        # Include all valid source scores in pair guards, even conflicting dates.
        scored.append({"date":day.isoformat(),"team1":h,"team2":a,"score":{"ft":list(score)}})
    if not scored:
        return list(rows),0
    combined=merge_score_supplement(scored,code,season,cutoff)
    existing={ (r["date"],r["team1"],r["team2"],tuple(r["score"]["ft"])) for r in scored }
    added=[r for r in combined if (r["date"],r["team1"],r["team2"],tuple(r["score"]["ft"])) not in existing]
    return [*rows,*added],len(added)

def remember(doc,code,season,rows,now):
    scores=rows_only(rows,season,now.date())
    if not scores:return False
    scores=merge_score_supplement(scores,code,season,now.date())
    key=code+"|"+season
    old=doc["seasons"].get(key)
    # A suspiciously incomplete refresh must not erase known historical scores.
    if isinstance(old,dict) and isinstance(old.get("rows"),list) and len(scores)<len(old["rows"]):return False
    doc["seasons"][key]=dict(capturedAt=now.isoformat(),rows=scores)
    return True

def recover(doc,code,season,now):
    try:
        old=doc["seasons"][code+"|"+season]
        stamp=datetime.fromisoformat(old["capturedAt"])
        if stamp.tzinfo is None or not timedelta(0)<=now-stamp<=MAX_AGE:return [],None
        scores=rows_only(old["rows"],season,stamp.date())
        if len(scores)!=len(old["rows"]) or not scores:return [],None
        return scores,old["capturedAt"]
    except (KeyError,ValueError,TypeError,AttributeError):return [],None

def write(doc,now,codes,seasons):
    allowed={code+"|"+season for code in codes for season in seasons}
    doc["seasons"]={k:v for k,v in doc["seasons"].items() if k in allowed}
    doc["updatedAt"]=now.isoformat()
    tmp=PATH.with_suffix(".tmp")
    tmp.write_text(json.dumps(doc,ensure_ascii=False,separators=(",",":"))+"\n",encoding="utf-8")
    tmp.replace(PATH)
