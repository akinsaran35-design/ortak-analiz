import unittest
from datetime import date
from recent_xg_ml import compare,features,labels,fit_predict,enrich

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
    def test_exact_join_and_target_day_isolation(self):
        from datetime import timedelta
        start=date(2024,8,1)
        matched=[];ref=[]
        for i in range(6):
            d=start+timedelta(days=7*i)
            matched.append((d,i+1,"a","b",2,1,(1.5,1.)))
            ref.append(dict(league="en.1",date=d.isoformat(),home="a",away="b",
                score=[2,1],stats={"shots":[10+i,6],"corners":[4,3]},source="fixture"))
        first=enrich(matched,ref,"en.1",lambda c,n:n)
        self.assertEqual(len(first),1)
        self.assertEqual(len(first[0][7]),119)
        self.assertEqual(len(features(first[0],"form_xg")),123)
        self.assertEqual(len(first[0][8]),24)
        self.assertEqual(len(features(first[0],"strength_xg")),147)
        self.assertEqual(first[0][7]["home_last5_shots_for"],12)
        changed=list(matched)
        changed[-1]=(*matched[-1][:4],4,0,(9.,8.))
        new_ref=[dict(r) for r in ref]
        new_ref[-1].update(score=[4,0],stats={"shots":[99,99]})
        second=enrich(changed,new_ref,"en.1",lambda c,n:n)
        self.assertEqual(first[0][7],second[0][7])
        self.assertEqual(first[0][2],second[0][2])
        self.assertEqual(first[0][8],second[0][8])
        with self.assertRaises(ValueError):enrich(changed,ref,"en.1",lambda c,n:n)
    def test_extended_comparison_preserves_matched_rows(self):
        train=[(*row(2024),{"feature":1.})]*5
        test=[(*row(2025),{"feature":2.})]*5
        calls=[]
        def fake(a,b,name,use):
            calls.append((name,use))
            return [(.8,.6,.5)]*len(b)
        result=compare(train,test,fake,minimum=1,extended=True)
        self.assertEqual(len(calls),8)
        self.assertEqual(result["featureSets"]["formPlusXg"],5)
        self.assertEqual(len(result["marketMetrics"]["over15"]),10)
        self.assertIn("catboost_form_xg_vs_catboost_form",result["pairedBrierImprovement"]["btts"])
    def test_strength_date_batch_isolation(self):
        from recent_xg_strength import strength_rows
        from datetime import timedelta
        d=date(2024,8,1)
        rows=[(d,1,"a","b",2,0,(1.8,.4)),(d,2,"a","c",1,1,(1.,1.)),
              (d+timedelta(days=7),3,"a","b",0,0,None)]
        features=strength_rows(rows)
        self.assertEqual(features[(d,"a","c")]["elo_home"],1500)
        self.assertEqual(features[(d,"a","c")]["home_strength5_matches"],0)
        self.assertEqual(features[(d+timedelta(days=7),"a","b")]["home_strength5_matches"],2)
        self.assertGreater(features[(d+timedelta(days=7),"a","b")]["elo_home"],1500)
    def test_fail_closed(self):
        self.assertEqual(compare([],[])["status"],"insufficient_data")
        with self.assertRaises(ValueError):compare([row(2025)],[row(2024)],minimum=1)
        with self.assertRaises(ValueError):compare([row(2024)],[row(2025)],lambda *a:[(.1,.8,.2)],minimum=1)
if __name__=="__main__":unittest.main()
