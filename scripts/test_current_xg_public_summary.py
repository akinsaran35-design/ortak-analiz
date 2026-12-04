import unittest
from current_xg_public_summary import prospective_summary, MODELS, MARKETS
from datetime import datetime, timezone

class PublicLedgerTest(unittest.TestCase):
    def test_aggregate_only(self):
        base=dict(mode="isolated_xg_prospective_research",productionEnabled=False,automaticApproval=False,identicalEvaluationCohort=True,recorded=44,settled=0,pending=44)
        pair=dict(base,recorded=8,pending=8,sameCaptureDayRequired=True,sameSourceDataEstablished=False,models={m:dict.fromkeys(MARKETS) for m in ("archived_daily",*MODELS)})
        r=dict(base,archivedBaselineComparison=pair,previews=["private fixture row"])
        stamp=datetime.now(timezone.utc).isoformat()
        x=prospective_summary(r,stamp)
        self.assertEqual(x["overall"]["recorded"],44)
        self.assertEqual(x["matched"]["recorded"],8)
        self.assertNotIn("previews",x)
        self.assertIsNone(x["brier"]["fixed_blend"]["over15"])
        pair["models"]["fixed_blend"]["over15"]=.1
        with self.assertRaises(ValueError):prospective_summary(r,stamp)
        pair.update(settled=1,pending=7)
        r.update(settled=1,pending=43)
        pair["models"]={m:dict.fromkeys(MARKETS,.2) for m in ("archived_daily",*MODELS)}
        self.assertEqual(prospective_summary(r,stamp)["brier"]["fixed_blend"]["over15"],.2)
        pair["productionEnabled"]=True
        with self.assertRaises(ValueError):prospective_summary(r,stamp)

if __name__=="__main__":unittest.main()
