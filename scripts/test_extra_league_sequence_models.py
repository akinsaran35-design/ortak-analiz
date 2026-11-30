import unittest
import numpy as np
from extra_league_sequence_models import raw,fit_scaler,transform,fit,compare,internal_split
from test_extra_league_retraining import row

def sample(day,i):
    r=row(day,i)
    seq=[[float(j+i%5),0.,3.,None,None,None,None,None,None,float(5-j)] for j in range(5)]
    r["sequences"]={"home":seq,"away":seq}
    return r

class SequenceModelTests(unittest.TestCase):
    def test_missing_stats_and_train_scaling(self):
        x=raw([sample("2024-06-01",0),sample("2024-06-02",1)])
        s=fit_scaler(x)
        self.assertEqual(float(s[0][3]),0.)
        z=transform(x,s)
        self.assertEqual(tuple(z.shape),(2,2,5,20))
        self.assertTrue(np.isfinite(z.numpy()).all())
        self.assertTrue((z[...,13]==1).all())
        self.assertTrue((z[...,3]==0).all())
    def test_both_real_models(self):
        train=[sample(f"2024-06-0{d}",i) for d in range(1,6) for i in range(5)]
        inner,valid=internal_split(train)
        self.assertEqual((len(inner),len(valid)),(20,5))
        self.assertLess(max(r["date"] for r in inner),min(r["date"] for r in valid))
        for kind in ("lstm","transformer"):
            diagnostics={}
            a,b=fit(train,train[:5],train[5:10],kind,epochs=2,diagnostics=diagnostics)
            self.assertLessEqual(diagnostics["bestEpoch"],2)
            self.assertLess(diagnostics["fitLastDate"],diagnostics["validationFirstDate"])
            self.assertEqual(len(a),5)
            self.assertEqual(len(b),5)
            self.assertTrue(all(0<=v<=1 for p in a+b for v in p))
            self.assertTrue(all(p[0]>=max(p[1:])-1e-6 for p in a+b))
    def test_reject_single_date(self):
        with self.assertRaises(ValueError):
            internal_split([sample("2024-06-01",i) for i in range(25)])
    def test_insufficient_sample_never_approved(self):
        r=compare([sample("2024-06-01",0)])
        self.assertEqual(r["status"],"insufficient_data")
        self.assertFalse(r["productionModelValidated"])
        self.assertFalse(r["independentValidation"])

if __name__=="__main__":
    unittest.main()
