import unittest
from datetime import date,timedelta
from team_strength_research import replay
from warehouse_shadow_forecasts import fixture_rates,canonical
class ShadowTests(unittest.TestCase):
    def test_targets_never_update_history(self):
        today=date(2026,11,29)
        rows={(today-timedelta(days=60-i),"a","b"):(i%3,1) for i in range(60)}
        d=today+timedelta(days=1)
        a=replay(rows,d,include_identity=True,targets=[(d,"a","b"),(d+timedelta(days=1),"a","b")])
        b=replay(rows,d,include_identity=True,targets=[(d+timedelta(days=1),"a","b")])
        self.assertEqual(len(a),2)
        self.assertEqual(a[1],b[0])
        self.assertEqual(a[0][2:4],(None,None))
        self.assertEqual(fixture_rates(rows,d,"a","b",today,5),a[0][1])
        with self.assertRaises(ValueError):fixture_rates(rows,d,"a","b",today+timedelta(days=30),5)
    def test_canonical_conflict(self):
        d=date(2026,11,20)
        with self.assertRaises(ValueError):
            canonical("en.1",[((d,"Man City","Arsenal"),(2,1)),((d,"Manchester City FC","Arsenal FC"),(0,0))],d+timedelta(days=1))
if __name__=="__main__":unittest.main()
