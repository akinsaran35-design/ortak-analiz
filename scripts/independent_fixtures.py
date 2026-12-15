"""Upcoming schedule only; independent of scores and predictions."""
import json
from datetime import datetime,timedelta
from pathlib import Path
from collections import Counter
from schedule_first import boards
from scoreboard_snapshot import TR

def build_report(now, snapshots):
    rows=[]
    for board in snapshots:
        for group in board["groups"]:
            if group["error"] is not None or group["invalid"]!=0: continue
            for x in group["rows"]:
                if x["state"]!="pre" or x["status"]!="STATUS_SCHEDULED": continue
                kickoff=datetime.fromisoformat(x["kickoff"])
                if kickoff.tzinfo is None or kickoff<=now or kickoff.astimezone(TR).date().isoformat()!=board["date"]: continue
                rows.append(dict(date=board["date"],league=group["leagueName"],eventId=x["eventId"],home=x["home"],away=x["away"],kickoff=x["kickoff"],state=x["state"],status=x["status"]))
    counts=Counter(x["eventId"] for x in rows)
    identities=Counter((x["date"],x["league"],x["home"],x["away"]) for x in rows)
    rows=[x for x in rows if counts[x["eventId"]]==1 and identities[(x["date"],x["league"],x["home"],x["away"])]==1]
    return dict(version="1",source="ESPN",updatedAt=now.isoformat(),predictionsEnabled=False,usedForSettlement=False,rows=sorted(rows,key=lambda x:(x["date"],x["kickoff"],x["league"])))
if __name__=="__main__":
    now=datetime.now(TR)
    report=build_report(now,boards(now))
    Path("independent_fixtures.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print("Independent future fixtures:",len(report["rows"]))
