"""Audit age of actual completed scores separately from download timestamps.
Descriptive data quality only; never creates, ranks or modifies predictions.
"""
import json
from datetime import date,datetime,timedelta
from pathlib import Path
from league_config import LEAGUES
from football_history_cache import rows_only
from results_source_pilot import TR

MAX_CONTENT_AGE_DAYS=21

def build(cache,now):
    today=now.astimezone(TR).date()
    year=today.year-(today.month<7)
    season=f"{year}-{str(year+1)[-2:]}"
    groups=[]
    for label,code,_ in LEAGUES:
        g=dict(league=code,name=label,season=season,status="missing",completedRows=0,latestCompletedDate=None,contentAgeDays=None,capturedAt=None,captureAgeHours=None)
        try:
            entry=cache["seasons"][code+"|"+season]
            captured=datetime.fromisoformat(entry["capturedAt"])
            if captured.tzinfo is None or captured>now:raise ValueError("invalid capture time")
            rows=rows_only(entry["rows"],season,captured.astimezone(TR).date())
            if len(rows)!=len(entry["rows"]):raise ValueError("invalid historical cache rows")
            g.update(capturedAt=captured.isoformat(),captureAgeHours=round((now-captured).total_seconds()/3600,2),completedRows=len(rows))
            if rows:
                latest=max(date.fromisoformat(x["date"]) for x in rows)
                age=(today-latest).days
                g.update(latestCompletedDate=latest.isoformat(),contentAgeDays=age,status="stale_content" if age>MAX_CONTENT_AGE_DAYS else "recent_content")
        except KeyError:pass
        except (ValueError,TypeError,AttributeError):g["status"]="invalid"
        groups.append(g)
    return dict(version=1,mode="descriptive_source_quality_only",updatedAt=now.isoformat(),thresholdDays=MAX_CONTENT_AGE_DAYS,groups=groups,staleLeagues=sum(g["status"]=="stale_content" for g in groups),recentLeagues=sum(g["status"]=="recent_content" for g in groups),missingOrInvalidLeagues=sum(g["status"] in ("missing","invalid") for g in groups),predictionsModified=False,limitation="Age is not proof of missing fixtures or score correctness; recent download does not establish recent completed results.")

def main():
    cache=json.loads(Path("football_history_cache.json").read_text())
    report=build(cache,datetime.now(TR))
    Path("history_content_freshness.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n")
    print("HISTORY CONTENT FRESHNESS:",json.dumps(report,ensure_ascii=False))
if __name__=="__main__":main()
