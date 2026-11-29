import unittest
from datetime import date,timedelta
from prospective_fallback import recover
class ProspectiveFallbackTests(unittest.TestCase):
    def test_cutoff_and_cache(self):
        today=date(2026,11,29)
        rows=[(today-timedelta(days=i),"hull city","nottingham forest",2,1) for i in range(1,6)]
        calls=[]
        def load(*args):
            calls.append(args)
            return rows+[(today,"hull city","nottingham forest",99,99)],"test"
        cache={}
        args=("en.1","Hull City AFC","Nottingham Forest FC",today,cache,load)
        a=recover(*args)
        self.assertIsNotNone(a)
        self.assertEqual(len(a[0]),5)
        self.assertEqual(a[3],"test")
        self.assertEqual(a,recover(*args))
        self.assertEqual(len(calls),1)
    def test_missing_history(self):
        today=date(2026,11,29)
        self.assertIsNone(recover("en.1","Hull City AFC","Nottingham Forest FC",today,{},lambda *args:([],"test")))
        self.assertIsNone(recover("unknown","a","b",today,{}))
if __name__=="__main__":unittest.main()
