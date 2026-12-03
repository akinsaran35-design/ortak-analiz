import unittest
from datetime import date,datetime,timedelta
from current_xg_shadow_preview import forecast,rates,TR,pair_archived_baseline
from statsbomb_xg_research import replay

class ShadowTests(unittest.TestCase):
    def setUp(self):
        self.now=datetime(2026,12,1,12,tzinfo=TR)
        self.history=[(date(2026,11,10)+timedelta(days=i*3),i+1,"arsenal","chelsea",2,1,(1.5,.8)) for i in range(5)]
        self.fixture=dict(eventId="123",date="2026-12-02",kickoff="2026-12-02T20:00:00+03:00",home="arsenal",away="chelsea")
    def test_model_parity_and_future_leakage(self):
        result=forecast(self.history,self.fixture,"en.1",self.now)
        self.assertIsNotNone(result)
        target=(date(2026,12,2),99,"arsenal","chelsea",0,0,(0.,0.))
        historical=replay(self.history+[target])[-1]
        for name,i in (("goals_only",1),("prior_xg",2),("fixed_blend",3)):
            self.assertEqual(tuple(result["models"][name]["rates"]),historical[i])
            p=result["models"][name]["probabilities"]
            self.assertTrue(0<=p["over25"]<=p["over15"]<=1)
        leaked=(date(2026,12,1),88,"arsenal","chelsea",8,8,(8.,8.))
        self.assertEqual(result,forecast(self.history+[leaked,target],self.fixture,"en.1",self.now))
    def test_pair_real_archive_requires_exact_fixture_and_capture_day(self):
        p=forecast(self.history,self.fixture,"en.1",self.now)
        now=self.now+timedelta(minutes=10)
        r=dict(date=self.fixture["date"],league="İngiltere Premier Lig",match="arsenal – chelsea",
            recordedAt=self.now.isoformat(),result=None,modelVersion="1.6",
            markets={"1.5 Üst":80,"2.5 Üst":55,"KG Var":50},
            fixtureEvidence=dict(eventId="123",source="ESPN",kickoff=self.fixture["kickoff"],observedAt=self.now.isoformat()),
            forecastTiming=dict(version="6.82",historyCutoffExclusive="2026-12-01",historyThrough="2026-11-29",
                generationStartedAt=self.now.isoformat(),generationCompletedAt=self.now.isoformat()))
        out=pair_archived_baseline([p],{"a":r},now)
        self.assertEqual(out["matched"],1)
        self.assertEqual(out["pairs"][0]["models"]["archived_daily"]["over15"],.8)
        self.assertFalse(out["productionEnabled"])
        self.assertFalse(out["appendOnlyLedger"])
        self.assertEqual(pair_archived_baseline([p],{"a":r,"b":r},now)["matched"],0)
        self.assertEqual(pair_archived_baseline([p],{"a":dict(r,fixtureEvidence=dict(r["fixtureEvidence"],eventId="999"))},now)["matched"],0)
        self.assertEqual(pair_archived_baseline([p],{"a":dict(r,forecastTiming=dict(r["forecastTiming"],historyCutoffExclusive="2026-11-30"))},now)["matched"],0)
        self.assertEqual(pair_archived_baseline([p],{"a":dict(r,result=[1,1])},now)["matched"],0)
        self.assertEqual(pair_archived_baseline([p],{"a":r},datetime(2026,12,3,tzinfo=TR))["matched"],0)

    def test_reject_started_stale_or_insufficient(self):
        self.assertIsNone(forecast(self.history[:4],self.fixture,"en.1",self.now))
        self.assertIsNone(forecast(self.history,dict(self.fixture,date="2026-12-01",kickoff="2026-12-01T11:00:00+03:00"),"en.1",self.now))
        self.assertIsNone(rates(self.history,"arsenal","chelsea",date(2027,1,1)))
if __name__=="__main__":unittest.main()
