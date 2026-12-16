"""Upcoming schedule only; independent of scores and predictions."""
import json
from datetime import datetime,timedelta
from pathlib import Path
from collections import Counter
from schedule_first import boards
from scoreboard_snapshot import TR, build

# Schedule-only expansion: never add these codes to the nine-league model.
EXTRA_COMPETITIONS = {
    "eng.league_cup": "İngiltere Lig Kupası",
    "eng.fa": "İngiltere FA Cup",
    "esp.copa_del_rey": "İspanya Kral Kupası",
    "por.taca.portugal": "Portekiz Kupası",
    "uefa.champions": "UEFA Şampiyonlar Ligi",
    "uefa.europa": "UEFA Avrupa Ligi",
    "uefa.europa.conf": "UEFA Konferans Ligi",
    "ksa.1": "Suudi Arabistan Pro Ligi",
    "ind.1": "Hindistan Süper Ligi",
    "aus.1": "Avustralya A-League",
}

def expanded_boards(now, reader=build):
    return boards(now, reader=lambda timestamp, query_date: reader(
        timestamp, query_date=query_date, extra_codes=tuple(EXTRA_COMPETITIONS)))


def build_report(now, snapshots):
    rows=[]
    coverage=[]
    for board in snapshots:
        for group in board["groups"]:
            healthy=group["error"] is None and group["invalid"]==0
            league=EXTRA_COMPETITIONS.get(group["league"],group["leagueName"])
            coverage.append(dict(date=board["date"],league=league,code=group["league"],healthy=healthy))
            if not healthy: continue
            for x in group["rows"]:
                if x["state"]!="pre" or x["status"]!="STATUS_SCHEDULED": continue
                kickoff=datetime.fromisoformat(x["kickoff"])
                if kickoff.tzinfo is None or kickoff<=now or kickoff.astimezone(TR).date().isoformat()!=board["date"]: continue
                row=dict(date=board["date"],league=league,eventId=x["eventId"],home=x["home"],away=x["away"],kickoff=x["kickoff"],state=x["state"],status=x["status"])
                if group["league"] in EXTRA_COMPETITIONS:
                    home_id,away_id=x.get("homeId"),x.get("awayId")
                    if all(isinstance(v,str) and v.isascii() and v.isdigit() for v in (home_id,away_id)) and home_id!=away_id:
                        row.update(code=group["league"],homeId=home_id,awayId=away_id)
                rows.append(row)
    counts=Counter(x["eventId"] for x in rows)
    identities=Counter((x["date"],x["league"],x["home"],x["away"]) for x in rows)
    rows=[x for x in rows if counts[x["eventId"]]==1 and identities[(x["date"],x["league"],x["home"],x["away"])]==1]
    return dict(version="1",source="ESPN",updatedAt=now.isoformat(),predictionsEnabled=False,usedForSettlement=False,coverage=coverage,rows=sorted(rows,key=lambda x:(x["date"],x["kickoff"],x["league"])))
if __name__=="__main__":
    now=datetime.now(TR)
    report=build_report(now,expanded_boards(now))
    Path("independent_fixtures.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print("Independent future fixtures:",len(report["rows"]))
    print("Coverage:",json.dumps(report["coverage"],ensure_ascii=False))
    print("Fixture counts by competition and date:",json.dumps([{"date":d,"league":l,"count":n} for (d,l),n in sorted(Counter((x["date"],x["league"]) for x in report["rows"]).items())],ensure_ascii=False))
