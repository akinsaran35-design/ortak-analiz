import unittest
from datetime import datetime,timedelta
from expanded_current_preview import preview
from results_source_pilot import TR

class BridgeTests(unittest.TestCase):
    def setUp(self):
        self.now=datetime(2026,12,16,12,tzinfo=TR)
        self.report=dict(updatedAt=self.now.isoformat(),source="ESPN",rows=[dict(code="ksa.1",eventId="99",homeId="1",awayId="2",kickoff=(self.now+timedelta(days=1)).isoformat(),state="pre",status="STATUS_SCHEDULED")])
        self.history=[(str(i), (self.now.date()-timedelta(days=i+1)).isoformat(),"1","2",2,1) for i in range(6)]
    def loader(self,code,year,now):
        return self.history,dict(errors=[],identityConflicts=0,excluded={})
    def test_forecast(self):
        result=preview(self.report,self.now,self.loader)
        self.assertFalse(result["productionEnabled"])
        self.assertIsNotNone(result["rows"][0]["forecast"])
    def test_stale(self):
        self.report["updatedAt"]=(self.now-timedelta(hours=3)).isoformat()
        with self.assertRaises(ValueError):
            preview(self.report,self.now,self.loader)
    def test_conflict(self):
        self.history.append((*self.history[0][:4],3,1))
        self.assertIsNone(preview(self.report,self.now,self.loader)["rows"][0]["forecast"])
    def test_started(self):
        self.report["rows"][0]["kickoff"]=self.now.isoformat()
        self.assertEqual(preview(self.report,self.now,self.loader)["rows"],[])
    def test_same_day(self):
        self.history=[(str(i),self.now.date().isoformat(),"1","2",2,1) for i in range(6)]
        self.assertIsNone(preview(self.report,self.now,self.loader)["rows"][0]["forecast"])

if __name__=="__main__":
    unittest.main()
