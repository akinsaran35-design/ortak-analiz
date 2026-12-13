"""Offline regression tests for the prospective score verification gate."""
import sys
from pathlib import Path
from datetime import datetime, timezone, timedelta
import json
import pandas as pd
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from prospective_archive import MARKETS, CODES, merge, outcomes
from prospective_results import report, espn_score

K=datetime(2026,12,9,19,45,tzinfo=timezone.utc)
def fixture():
    return dict(league="E1",eventId="123",home="Preston",away="Portsmouth",
        modelVersion="test",kickoff=K.isoformat(),generatedAt=(K-timedelta(hours=4)).isoformat(),
        htft={k:1/9 for k in CODES},baselineGoals={k:.5 for k in MARKETS},
        challengerGoals={k:.4 for k in MARKETS})
def archive():
    return merge(dict(mode="research_only",productionApproved=False,records={}),[fixture()],K-timedelta(hours=1))
def history():
    return pd.DataFrame([dict(league="E1",home="Preston",away="Portsmouth",
        date=pd.Timestamp("2026-12-09"),ht_hg=1,ht_ag=0,ft_hg=2,ft_ag=1)])
def payload():
    def team(side,name,first,second):
        return dict(homeAway=side,team=dict(displayName=name),score=str(first+second),
                    linescores=[dict(displayValue=str(first)),dict(displayValue=str(second))])
    return dict(events=[dict(id="123",competitions=[dict(date=K.isoformat(),
        status=dict(type=dict(completed=True,name="STATUS_FULL_TIME")),
        competitors=[team("home","Preston",1,1),team("away","Portsmouth",0,1)])])])
def run(p,now=None,h=None):
    return report(archive(),history() if h is None else h,now or K+timedelta(hours=4),
                  reader=lambda url:json.dumps(p).encode())
def test_matching_sources_settle():
    r=run(payload())
    assert r["settled"]==1 and r["rows"][0]["ht"]==[1,0]
    assert r["rows"][0]["ft"]==[2,1]
    assert r["metrics"]["baselineBrier"]["sh_btts_yes"]==.25
def test_pending_does_not_count():
    r=run(payload(),K+timedelta(hours=1))
    assert r["settled"]==0 and r["metrics"] is None and r["counts"]=={"pending":1}
def test_conflicting_halftime_never_settles():
    p=payload()
    p["events"][0]["competitions"][0]["competitors"][0]["linescores"]=[{"displayValue":"0"},{"displayValue":"2"}]
    r=run(p)
    assert r["settled"]==0 and r["counts"]=={"conflict":1}
def test_missing_periods_never_settle():
    p=payload()
    del p["events"][0]["competitions"][0]["competitors"][0]["linescores"]
    assert run(p)["settled"]==0
def test_rescheduled_match_never_settles():
    p=payload()
    p["events"][0]["competitions"][0]["date"]=(K+timedelta(days=1)).isoformat()
    assert run(p)["settled"]==0
def test_csv_missing_never_settles():
    assert run(payload(),h=history().iloc[:0])["settled"]==0
def test_both_halves_no_is_not_complement():
    _,y=outcomes([1,1],[2,1])
    assert y["both_halves_btts_yes"]==0 and y["both_halves_btts_no"]==0
def test_duplicate_forecast_preserves_first_record():
    old=archive()
    new=fixture();new["modelVersion"]="changed"
    assert merge(old,[new],K-timedelta(minutes=30))==old
def test_late_capture_rejected():
    with pytest.raises(ValueError):
        merge(dict(mode="research_only",productionApproved=False,records={}),[fixture()],K)

@pytest.mark.parametrize("fault",["wrong_event","not_final","wrong_team","invalid_total","extra_period","duplicate_event"])
def test_reject_invalid_provider_identity_or_score(fault):
    p=payload();e=p["events"][0];c=e["competitions"][0];t=c["competitors"][0]
    if fault=="wrong_event":e["id"]="999"
    elif fault=="not_final":c["status"]["type"]["completed"]=False
    elif fault=="wrong_team":t["team"]["displayName"]="Unrelated"
    elif fault=="invalid_total":t["score"]="3"
    elif fault=="extra_period":t["linescores"].append({"displayValue":"0"})
    elif fault=="duplicate_event":p["events"].append(e.copy())
    r=run(p)
    assert r["settled"]==0 and r["metrics"] is None

def test_conflicting_csv_never_settles():
    h=history()
    other=h.copy();other["ht_hg"]=0
    r=run(payload(),h=pd.concat([h,other],ignore_index=True))
    assert r["settled"]==0 and r["metrics"] is None
