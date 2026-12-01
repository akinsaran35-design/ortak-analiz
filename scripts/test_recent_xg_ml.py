import unittest
from datetime import date
from recent_xg_ml import compare,features,labels

def row(y,h=2,a=1):
    return (date(y,10,1),(1.,1.),(2.,1.),(1.5,1.),h,a,(1.,1.))
class XgMlTests(unittest.TestCase):
    def test_matched_rows_and_feature_isolation(self):
        train=[row(2024)]*5
        test=[row(2025)]*5
        calls=[]
        def fake(a,b,name,use):
            self.assertEqual(a,train);self.assertEqual(b,test)
            calls.append((name,use))
            return [(.8,.6,.5)]*len(b)
        result=compare(train,test,fake,minimum=1)
        self.assertEqual(len(calls),4)
        self.assertEqual(result["testMatches"],5)
        self.assertEqual(len(result["marketMetrics"]["over15"]),6)
        self.assertEqual(result["pairedBrierImprovement"]["over15"]["catboost_xg_vs_catboost_goals"]["meanImprovement"],0)
        self.assertFalse(result["productionModelValidated"])
        self.assertEqual(features(row(2025),True),features(row(2025,9,9),True))
        self.assertEqual(features(row(2025),False),(1.,1.))
        self.assertEqual(labels(row(2025)),(1,1,1))
    def test_fail_closed(self):
        self.assertEqual(compare([],[])["status"],"insufficient_data")
        with self.assertRaises(ValueError):compare([row(2025)],[row(2024)],minimum=1)
        with self.assertRaises(ValueError):compare([row(2024)],[row(2025)],lambda *a:[(.1,.8,.2)],minimum=1)
if __name__=="__main__":unittest.main()
