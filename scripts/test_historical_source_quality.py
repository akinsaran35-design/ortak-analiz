import unittest
from datetime import date,timedelta
from historical_source_quality import compare_history
from prospective_fallback import recover
class QualityTests(unittest.TestCase):
    def setUp(self):
        self.d=date(2026,11,29)
        self.rows=[(self.d-timedelta(days=i),"hull city","nottingham forest",2,1) for i in range(1,6)]
    def test_agreement(self):
        report=compare_history(self.rows,self.rows,self.d)
        self.assertTrue(report["eligible"])
        self.assertEqual(report["agreed"],5)
    def test_conflicts_and_unknown(self):
        rows=self.rows[:-1]+[(*self.rows[-1][:3],0,0)]
        self.assertFalse(compare_history(self.rows,rows,self.d)["eligible"])
        self.assertEqual(len(compare_history(self.rows,rows,self.d)["conflicts"]),1)
        self.assertFalse(compare_history(self.rows,self.rows[:4],self.d)["eligible"])
        self.assertFalse(compare_history(self.rows,self.rows+[(self.d,"a","b",1,0)],self.d)["eligible"])
        self.assertFalse(compare_history(self.rows,self.rows+[(*self.rows[-1][:3],0,0)],self.d)["eligible"])
    def test_fallback_rejects_disagreement(self):
        args=("en.1","Hull City AFC","Nottingham Forest FC",self.d,{})
        loader=lambda *args:(self.rows,"test")
        self.assertIsNotNone(recover(*args,loader=loader,primary_history=self.rows))
        changed=self.rows[:-1]+[(*self.rows[-1][:3],0,0)]
        self.assertIsNone(recover(*args,loader=loader,primary_history=changed))
if __name__=="__main__":unittest.main()
