import unittest
from datetime import date
from recent_xg_ml import compare,features,labels,fit_predict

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
    def test_real_fit_all_five_classes(self):
        # Vary prior-only inputs independently of the five outcome classes.
        train=[]
        for k in range(12):
            for h,a in ((0,0),(2,0),(1,1),(3,0),(2,1)):
                g=(.6+.1*k,1.7-.05*k)
                x=(.9+.07*k,1.4-.03*k)
                train.append((date(2024,10,1),g,x,tuple((u+v)/2 for u,v in zip(g,x)),h,a,g))
        test=[row(2025,0,0),row(2025,2,1)]
        for name in ("catboost","xgboost"):
            for use in (False,True):
                pred=fit_predict(train,test,name,use)
                self.assertEqual(len(pred),2)
                self.assertTrue(all(len(p)==3 and all(0<=v<=1 for v in p)
                                    and p[0]+1e-9>=max(p[1:]) for p in pred))
    def test_fail_closed(self):
        self.assertEqual(compare([],[])["status"],"insufficient_data")
        with self.assertRaises(ValueError):compare([row(2025)],[row(2024)],minimum=1)
        with self.assertRaises(ValueError):compare([row(2024)],[row(2025)],lambda *a:[(.1,.8,.2)],minimum=1)
if __name__=="__main__":unittest.main()
