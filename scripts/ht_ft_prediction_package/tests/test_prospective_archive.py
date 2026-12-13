"""Offline regression tests for research archive and settlement arithmetic."""
from datetime import datetime, timezone, timedelta
from copy import deepcopy
import pytest
from src.prospective_archive import merge, outcomes, evaluate, validate, CODES, MARKETS

NOW=datetime(2026,12,8,10,tzinfo=timezone.utc)
def record():
    return dict(league="E1",eventId="123",home="A",away="B",modelVersion="test",
        generatedAt=NOW.isoformat(),kickoff=(NOW+timedelta(hours=2)).isoformat(),
        htft={k: (0.4 if k=="DH" else 0.25 if k=="HH" else 0.05) for k in CODES},
        baselineGoals={k:0.3 for k in MARKETS},challengerGoals={k:0.2 for k in MARKETS})
def empty():
    return dict(mode="research_only",productionApproved=False,records={})

def test_archive_preserves_original():
    r=record()
    old=merge(empty(),[r],NOW)
    changed=deepcopy(r);changed["modelVersion"]="changed"
    assert merge(old,[changed],NOW)["records"]["E1:123"]==r

def test_started_match_rejected():
    with pytest.raises(ValueError):
        merge(empty(),[record()],NOW+timedelta(hours=2))

def test_invalid_probability_rejected():
    r=record();r["htft"]["HH"]=float("nan")
    with pytest.raises(ValueError):validate(r,NOW)

@pytest.mark.parametrize("ht,ft,expected",[
    ([1,1],[2,2],(1,1,1,0)),
    ([1,1],[2,1],(1,0,0,0)),
    ([1,0],[2,1],(0,1,0,0)),
    ([1,0],[2,0],(0,0,0,1)),
])
def test_half_btts_semantics(ht,ft,expected):
    _,y=outcomes(ht,ft)
    assert tuple(y[k] for k in ("ht_btts_yes","sh_btts_yes","both_halves_btts_yes","both_halves_btts_no"))==expected

def test_top_two_not_double_counted():
    r=record()
    first=evaluate(r,[0,0],[1,0])
    second=evaluate(r,[1,0],[2,0])
    miss=evaluate(r,[0,1],[0,2])
    assert [(v["top1"],v["secondOnly"],v["top2"]) for v in (first,second,miss)]==[(1,0,1),(0,1,1),(0,0,0)]

def test_impossible_score_rejected():
    with pytest.raises(ValueError):outcomes([2,0],[1,0])


@pytest.mark.parametrize("side,field,value",[
    ("home","historyThrough","2026-11-16"),
    ("away","historyThrough","2026-12-08"),
    ("home","goalsSample",9),
    ("away","shotsOnTargetSample",4),
    ("home","shotsOnTargetSample",True),
    ("away","historyThrough","invalid"),
])
def test_preview_rejects_bad_input_evidence(side,field,value):
    import pandas as pd
    from src.prospective_capture import valid_preview_evidence
    evidence={s:dict(historyThrough="2026-12-07",goalsSample=10,shotsOnTargetSample=5) for s in ("home","away")}
    cutoff=pd.Timestamp("2026-12-08")
    assert valid_preview_evidence({"inputEvidence":evidence},cutoff)
    evidence[side][field]=value
    assert not valid_preview_evidence({"inputEvidence":evidence},cutoff)

def test_preview_rejects_missing_evidence():
    import pandas as pd
    from src.prospective_capture import valid_preview_evidence
    assert not valid_preview_evidence({},pd.Timestamp("2026-12-08"))
