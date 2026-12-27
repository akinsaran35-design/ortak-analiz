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

def archive_identity(code,day,home,away):
    return (code,day,result_key(home,code,SPORTS[code]),result_key(away,code,SPORTS[code]))

def combined_archive(prospective,performance):
    """Union both immutable forecast ledgers, without inventing forecasts or results."""
    groups=defaultdict(lambda: {"prospective":[],"performance":[]})
    for record in prospective.values():
        code=record["league"]
        if code in APPROVED:
            groups[archive_identity(code,record["date"],record["home"],record["away"])]["prospective"].append(record)
    for record in performance.values():
        code=FIXTURE_CODES.get(record["league"])
        if code not in APPROVED:continue
        home,away=record["match"].split(" – ")
        groups[archive_identity(code,record["date"],home,away)]["performance"].append(dict(record,league=code,home=home,away=away))
    out={};counts=Counter()
    for ident,group in groups.items():
        p,f=group["prospective"],group["performance"]
        first=(p+f)[0]
        ident=(first["league"],first["date"],first["home"],first["away"])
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
            mirror_superseded=provider=="openligadb" and d is not None
            independent=independent and not mirror_superseded
            direct_agrees=d is not None and ((a is not None and a==d) or (b is not None and b==d) or (independent and provider!="openligadb" and c==d))
            direct_conflict=d is not None and ((a is not None and a!=d) or (b is not None and b!=d) or (independent and c is not None and c!=d))
            corroborated=(a is not None and b is not None and a==b) or (independent and c is not None and ((a is not None and a==c) or (b is not None and b==c))) or direct_agrees
            conflict=(a is not None and b is not None and a!=b) or (independent and c is not None and ((a is not None and a!=c) or (b is not None and b!=c))) or direct_conflict
            status='conflict' if conflict else 'corroborated' if corroborated else 'incomplete'
            if not k[1] or not k[2] or k[1]==k[2] or ids[k]!=1: status='ambiguous'
            result=a if a is not None else b if b is not None else d if mirror_superseded else c if c is not None else d
            if status=='corroborated' and r['result'] is not None and r['result']!=result: status='archive_conflict'
            evidence_count=sum(x is not None for x in (a,b,d)) + int(independent and c is not None)
            reason = ('no_matching_score' if evidence_count==0 else 'single_independent_score' if evidence_count==1 else 'uncorroborated_scores') if status=='incomplete' else status
            out['rows'].append(dict(archivePending=r["result"] is None,date=day,home=r['home'],away=r['away'],csv=a,espn=b,status=status,evidenceCount=evidence_count,evidenceReason=reason,openMatchday=c,openMatchdayProvider=provider,openMatchdayIndependent=independent,openLigaDB=d,openMatchdayMirrorSuperseded=mirror_superseded))
        if day==now.date().isoformat():
            observations.append(out)
        else:
            reports.append(out)
    return {"version":"4.70","updatedAt":now.isoformat(),"mode":"research_only","approvedLeagues":sorted(APPROVED),"excludedLeagues":[],"groups":reports,"todayObservations":observations,"observationDate":now.date().isoformat()}

def observed_sources(group,row):
    """Return only actual independent score observations from known source URLs."""
    code,day=group["league"],group["date"]
    urls=source_urls(code,day)
    if group["sources"]!=list(urls):return []
    pairs=[]
    def add(url,score):
        if url and isinstance(score,list) and len(score)==2 and all(type(n) is int and n>=0 for n in score):
            pairs.append((url,score))
    add(urls[0],row.get("csv"))
    add(urls[1],row.get("espn"))
    direct=group.get("openLigaDBSource")
    if direct and direct==openligadb_url(code,day):add(direct,row.get("openLigaDB"))
    extra=group.get("openMatchdaySource")
    provider=row.get("openMatchdayProvider")
    if extra==open_matchday_url(code,day) and row.get("openMatchdayIndependent") is True and provider in ("openligadb","fixturedl","soccerway"):
        # A mirror of the direct OpenLigaDB feed is not a third source.
        if not (provider=="openligadb" and any(u==direct for u,_ in pairs)):add(extra,row.get("openMatchday"))
        # Direct provider observation takes precedence over its mirror.
    return pairs

def verified_rows(report,now,include_today=False):
    try:
        stamp=datetime.fromisoformat(report["updatedAt"])
        if report["version"]!="4.70" or not timedelta(0)<=now-stamp<=timedelta(minutes=30): return []
        out=[]
        groups=list(report["groups"])
        if include_today and report.get("observationDate")==now.date().isoformat():
            groups+=list(report.get("todayObservations",[]))
        for group in groups:
            code,day=group["league"],group["date"]
            same_day=day==now.date().isoformat()
            if code not in APPROVED or not (within_window(day,now) or (include_today and same_day and report.get("observationDate")==day)): continue
            urls=source_urls(code,day)
            if group["sources"]!=list(urls): continue
            for r in group["rows"]:
                if r["date"]!=day or r["status"]!="corroborated": continue
                pairs=observed_sources(group,r)
                if len(pairs)<2 or len({tuple(score) for _,score in pairs})!=1:continue
                result=pairs[0][1]
                if same_day and not any(url==urls[1] for url,_ in pairs):continue
                item=dict(date=day,league=code,home=r["home"],away=r["away"],result=result,sources=[url for url,_ in pairs])
                if same_day:item["sameDayFinalObservedAt"]=report["updatedAt"]
                out.append(item)
        return out
    except (ValueError,TypeError,KeyError,AttributeError): return []

def main():
    now=datetime.now(TR)
    archive=json.loads(Path("prospective_archive.json").read_text())
    performance=json.loads(Path("prediction_archive.json").read_text())
    combined,coverage=combined_archive(archive,performance)
    report=build_report(combined,now)
    report["retryDays"]=RETRY_DAYS
    report["pendingEvidenceReasons"]=dict(Counter(r["evidenceReason"] for g in report["groups"] for r in g["rows"] if r["status"]=="incomplete" and r["archivePending"]))
    report["archiveCoverage"]=coverage
    report["automaticVerifiedCount"]=len(verified_rows(report,datetime.now(TR)))
    Path("multi_league_results.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n")
    print("V4.70 result audit:",json.dumps({"verified":report["automaticVerifiedCount"],"groups":[{"league":g["league"],"date":g["date"],"counts":dict(Counter(r["status"] for r in g["rows"])),"errors":g["errors"]} for g in report["groups"]]},ensure_ascii=False))

if __name__=="__main__": main()
