"""V4.69: dual-source settlement input for nine smoke-tested leagues."""
import json
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path
from results_source_pilot import csv_results, espn_results, read, TR
from nine_league_results_pilot import SOURCES, result_key
from league_config import LEAGUES, FIXTURE_CODES
from open_matchday_coverage import url as open_matchday_url, parse as open_matchday_parse

APPROVED=frozenset(("en.1","en.2","de.1","es.1","it.1","fr.1","nl.1","pt.1","tr.1"))
SPORTS={code:sport for _,code,sport in LEAGUES}

RETRY_DAYS=30

def openligadb_url(code,day):
    if code!="de.1": return None
    d=date.fromisoformat(day)
    season=d.year if d.month>=7 else d.year-1
    return f"https://api.openligadb.de/getmatchdata/bl1/{season}"

def openligadb_results(payload,day,identify):
    """Full-time Bundesliga scores from direct upstream; reject duplicate identities."""
    rows={}; duplicates=set()
    if not isinstance(payload,list): return rows
    for match in payload:
        if not isinstance(match,dict) or match.get("matchIsFinished") is not True: continue
        if str(match.get("matchDateTime",""))[:10]!=day: continue
        home=(match.get("team1") or {}).get("teamName","")
        away=(match.get("team2") or {}).get("teamName","")
        k=identify(day,home,away)
        if not k[1] or not k[2] or k[1]==k[2]: continue
        results=[r for r in (match.get("matchResults") or []) if r.get("resultTypeID")==2]
        if len(results)!=1: continue
        score=[results[0].get("pointsTeam1"),results[0].get("pointsTeam2")]
        if any(type(n) is not int or n<0 for n in score): continue
        if k in rows: duplicates.add(k)
        else: rows[k]=score
    for k in duplicates: rows.pop(k,None)
    return rows


def within_window(day,now):
    return now.date()-timedelta(days=RETRY_DAYS)<=date.fromisoformat(day)<now.date()

def source_urls(code,day):
    d=date.fromisoformat(day)
    y=d.year if d.month>=7 else d.year-1
    csv_code,espn_code=SOURCES[code]
    return (f"https://football-data.co.uk/mmz4281/{y%100:02d}{(y+1)%100:02d}/{csv_code}.csv",
            f"https://site.api.espn.com/apis/site/v2/sports/soccer/{espn_code}/scoreboard?dates={day.replace('-','')}")

def combined_archive(prospective,performance):
    """Union both immutable forecast ledgers, without inventing forecasts or results."""
    groups=defaultdict(lambda: {"prospective":[],"performance":[]})
    for record in prospective.values():
        code=record["league"]
        if code in APPROVED:
            groups[(code,record["date"],record["home"],record["away"])]["prospective"].append(record)
    for record in performance.values():
        code=FIXTURE_CODES.get(record["league"])
        if code not in APPROVED:continue
        home,away=record["match"].split(" – ")
        groups[(code,record["date"],home,away)]["performance"].append(dict(record,league=code,home=home,away=away))
    out={};counts=Counter()
    for ident,group in groups.items():
        p,f=group["prospective"],group["performance"]
        if len(p)>1 or len(f)>1:
            # Preserve ambiguous rows for the existing canonical duplicate guard.
            counts["duplicateIdentities"]+=1
            for i,r in enumerate(p+f):out[(ident,i)]=r
            continue
        rows=p+f
        settled=[r["result"] for r in rows if r["result"] is not None]
        if len(settled)==2 and settled[0]!=settled[1]:
            counts["conflictingIdentities"]+=1
            for i,r in enumerate(rows):out[(ident,i)]=r
            continue
        counts["shared" if p and f else "prospectiveOnly" if p else "performanceOnly"]+=1
        out[ident]=dict(rows[0],result=settled[0] if settled else None)
    return out,dict(counts)

def build_report(archive,now,reader=read):
    groups=defaultdict(list)
    for r in archive.values():
        if r["league"] in APPROVED and (within_window(r["date"],now) or r["date"]==now.date().isoformat()):
            groups[(r["league"],r["date"])].append(r)
    reports=[]
    observations=[]
    cache={}
    for (code,day),records in sorted(groups.items()):
        urls=source_urls(code,day)
        identify=lambda d,h,a:(d,result_key(h,code,SPORTS[code]),result_key(a,code,SPORTS[code]))
        out={"league":code,"date":day,"sources":list(urls),"openMatchdaySource":open_matchday_url(code,day),"openMatchdayErrors":[],"openLigaDBSource":openligadb_url(code,day),"openLigaDBErrors":[],"errors":[],"rows":[]}
        primary={};secondary={};extra={};direct={}
        try:
            if urls[0] not in cache: cache[urls[0]]=csv_results(reader(urls[0]),identify)
            primary=cache[urls[0]]
        except (OSError,ValueError,KeyError,TypeError,AttributeError) as exc: out['errors'].append('csv:'+type(exc).__name__)
        try: secondary=espn_results(json.loads(reader(urls[1])),day,identify)
        except (OSError,ValueError,KeyError,TypeError,AttributeError) as exc: out['errors'].append('espn:'+type(exc).__name__)
        try:
            extra_url=out['openMatchdaySource']
            if extra_url not in cache: cache[extra_url]=reader(extra_url)
            extra=open_matchday_parse(cache[extra_url],day,identify)
        except (OSError,ValueError,KeyError,TypeError,AttributeError,UnicodeError) as exc: out['openMatchdayErrors'].append(type(exc).__name__)
        if out["openLigaDBSource"]:
            try:
                u=out["openLigaDBSource"]
                if u not in cache: cache[u]=json.loads(reader(u))
                direct=openligadb_results(cache[u],day,identify)
            except (OSError,ValueError,KeyError,TypeError,AttributeError,AssertionError) as exc:
                out["openLigaDBErrors"].append(type(exc).__name__)
        ids=Counter(identify(day,r['home'],r['away']) for r in records)
        for r in records:
            k=identify(day,r['home'],r['away'])
            a,b=primary.get(k),secondary.get(k)
            third=extra.get(k)
            c=third['score'] if third else None
            provider=third['provider'] if third else None
            independent=bool(third and third['independentOfEspn'])
            d=direct.get(k)
            # Open-Matchday(openligadb) is a mirror, not a separate provider.
            direct_agrees=d is not None and ((a is not None and a==d) or (b is not None and b==d) or (independent and provider!="openligadb" and c==d))
            direct_conflict=d is not None and ((a is not None and a!=d) or (b is not None and b!=d) or (independent and c is not None and c!=d))
            corroborated=(a is not None and b is not None and a==b) or (independent and c is not None and ((a is not None and a==c) or (b is not None and b==c))) or direct_agrees
            conflict=(a is not None and b is not None and a!=b) or (independent and c is not None and ((a is not None and a!=c) or (b is not None and b!=c))) or direct_conflict
            status='conflict' if conflict else 'corroborated' if corroborated else 'incomplete'
            if not k[1] or not k[2] or k[1]==k[2] or ids[k]!=1: status='ambiguous'
            result=a if a is not None else b if b is not None else c if c is not None else d
            if status=='corroborated' and r['result'] is not None and r['result']!=result: status='archive_conflict'
            out['rows'].append(dict(date=day,home=r['home'],away=r['away'],csv=a,espn=b,status=status,openMatchday=c,openMatchdayProvider=provider,openMatchdayIndependent=independent,openLigaDB=d))
        if day==now.date().isoformat():
            observations.append(out)
        else:
            reports.append(out)
    return {"version":"4.70","updatedAt":now.isoformat(),"mode":"research_only","approvedLeagues":sorted(APPROVED),"excludedLeagues":[],"groups":reports,"todayObservations":observations,"observationDate":now.date().isoformat()}

def verified_rows(report,now):
    try:
        stamp=datetime.fromisoformat(report["updatedAt"])
        if report["version"]!="4.70" or not timedelta(0)<=now-stamp<=timedelta(minutes=30): return []
        out=[]
        for group in report["groups"]:
            code,day=group["league"],group["date"]
            if code not in APPROVED or not within_window(day,now): continue
            urls=source_urls(code,day)
            if group["sources"]!=list(urls): continue
            for r in group["rows"]:
                result=r["csv"] if r["csv"] is not None else r["espn"] if r["espn"] is not None else r.get("openMatchday") if r.get("openMatchday") is not None else r.get("openLigaDB")
                if r["date"]!=day or r["status"]!="corroborated": continue
                a,b,c=r["csv"],r["espn"],r.get("openMatchday")
                d=r.get("openLigaDB")
                direct_ok=(group.get("openLigaDBSource")==openligadb_url(code,day) and d is not None and ((a is not None and a==d) or (b is not None and b==d) or (r.get("openMatchdayIndependent") is True and r.get("openMatchdayProvider")!="openligadb" and c==d)))
                if not ((a is not None and b is not None and a==b) or (r.get("openMatchdayIndependent") is True and c is not None and ((a is not None and a==c) or (b is not None and b==c)))) and not direct_ok: continue
                if not isinstance(result,list) or len(result)!=2 or not all(type(x) is int and x>=0 for x in result): continue
                out.append(dict(date=day,league=code,home=r["home"],away=r["away"],result=result,sources=list(urls)+([group["openMatchdaySource"]] if r.get("openMatchdayIndependent") else [])+([group["openLigaDBSource"]] if d is not None else [])))
        return out
    except (ValueError,TypeError,KeyError,AttributeError): return []

def main():
    now=datetime.now(TR)
    archive=json.loads(Path("prospective_archive.json").read_text())
    performance=json.loads(Path("prediction_archive.json").read_text())
    combined,coverage=combined_archive(archive,performance)
    report=build_report(combined,now)
    report["retryDays"]=RETRY_DAYS
    report["archiveCoverage"]=coverage
    report["automaticVerifiedCount"]=len(verified_rows(report,datetime.now(TR)))
    Path("multi_league_results.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n")
    print("V4.70 result audit:",json.dumps({"verified":report["automaticVerifiedCount"],"groups":[{"league":g["league"],"date":g["date"],"counts":dict(Counter(r["status"] for r in g["rows"])),"errors":g["errors"]} for g in report["groups"]]},ensure_ascii=False))

if __name__=="__main__": main()
