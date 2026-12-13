"""Bounded aggregate market observation research. No betting recommendations."""
import json, os, math
from datetime import datetime, timezone, timedelta
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from urllib.parse import urlencode

ROOT=Path(__file__).resolve().parent.parent
LIMIT=80
def instant(s):
    t=datetime.fromisoformat(s.replace("Z","+00:00"))
    if t.tzinfo is None: raise ValueError("timezone required")
    return t
def capture(get, now, previous):
    day=now.date().isoformat()
    page=get("events/?"+urlencode(dict(status="upcoming",date_from=day,date_to=day,limit=100)))
    rows=page["results"]
    if not isinstance(rows,list):raise ValueError("invalid events")
    old=previous.get("observations",{}) if previous.get("date")==day else {}
    observations={}
    changes=[]
    price_pairs=0
    price_down=0
    price_up=0
    price_same=0
    seen=set()
    errors=0
    for row in rows[:LIMIT]:
        try:
            fid=str(int(row["id"]))
            if fid in seen:continue
            seen.add(fid)
            kickoff=instant(row.get("event_date") or row.get("start_time") or row.get("date") or row.get("kickoff"))
            if kickoff<=now or kickoff.date()!=now.date():continue
            response=get("events/"+fid+"/odds/")
            stamp=instant(response["last_update_at"])
            if not stamp<=now<kickoff or now-stamp>timedelta(hours=2):continue
            prices={k:v for k,v in response["odds"].items() if isinstance(k,str) and type(v) in (int,float) and math.isfinite(v) and v>1}
            if not prices:continue
            item={"sourceUpdatedAt":stamp.isoformat(),"observedAt":now.isoformat(),"marketCount":len(prices)}
            prior=old.get(fid,{})
            item["prices"]=prices
            # Internal cache only; public output remains aggregate.
            observations[fid]=item
            if prior:
                elapsed=(stamp-instant(prior["sourceUpdatedAt"])).total_seconds()
                if elapsed>0:
                    changes.append(elapsed)
                    for k,p in prices.items():
                        q=prior.get("prices",{}).get(k)
                        if type(q) not in (int,float) or not math.isfinite(q) or q<=1:continue
                        price_pairs+=1
                        price_down+=p<q
                        price_up+=p>q
                        price_same+=p==q
        except (KeyError,TypeError,ValueError,AttributeError):
            errors+=1
    return {"mode":"aggregate_feed_research","date":day,"updatedAt":now.isoformat(),"eligibleReported":page["count"],"examined":len(seen),"covered":len(observations),"updatedSincePrior":len(changes),"pairedPrices":price_pairs,"decreasedPrices":price_down,"increasedPrices":price_up,"unchangedPrices":price_same,"invalid":errors,"observations":observations,"productionEnabled":False,"bookmakerBreakdown":False}
if __name__=="__main__":
    token=os.environ.get("BSD_TOKEN")
    if not token:raise SystemExit("Missing API secret")
    calls=0
    def get(path):
        global calls
        if calls>=LIMIT+1:raise ValueError("request budget")
        calls+=1
        req=Request("https://sports.bzzoiro.com/api/v2/"+path,headers={"Authorization":"Token "+token,"Accept":"application/json"})
        try:
            with urlopen(req,timeout=15) as r:return json.load(r)
        except HTTPError as e:raise SystemExit("HTTP "+str(e.code))
    output=Path("bsd_feed_observations.json")
    previous=json.loads(output.read_text()) if output.exists() else {}
    report=capture(get,datetime.now(timezone.utc),previous)
    output.write_text(json.dumps(report,indent=2),encoding="utf-8")
    summary={k:v for k,v in report.items() if k!="observations"}
    Path("bsd_feed_summary.json").write_text(json.dumps(summary,indent=2),encoding="utf-8")
    print(json.dumps(summary))
