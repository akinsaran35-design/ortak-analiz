import unittest
from datetime import date,datetime,timedelta
from current_xg_shadow_preview import forecast,rates,TR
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
    def test_reject_started_stale_or_insufficient(self):
        self.assertIsNone(forecast(self.history[:4],self.fixture,"en.1",self.now))
        self.assertIsNone(forecast(self.history,dict(self.fixture,date="2026-12-01",kickoff="2026-12-01T11:00:00+03:00"),"en.1",self.now))
        self.assertIsNone(rates(self.history,"arsenal","chelsea",date(2027,1,1)))
if __name__=="__main__":unittest.main()
