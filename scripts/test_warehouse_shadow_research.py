import unittest
from datetime import date,datetime,timedelta,timezone
from warehouse_shadow_research import feature_rates,merge_history
class ShadowTests(unittest.TestCase):
    def test_no_target_day_score_leakage(self):
        cutoff=date(2026,11,29)
        rows={(cutoff-timedelta(days=i),"a","b"):(i%3,1) for i in range(1,80)}
        baseline=feature_rates(rows,"a","b",cutoff,5,date(2026,7,1))
        rows[(cutoff,"a","b")]=(9,9)
        rows[(cutoff+timedelta(days=1),"a","b")]=(8,8)
        self.assertEqual(feature_rates(rows,"a","b",cutoff,5,date(2026,7,1)),baseline)
    def test_fresh_history_and_conflicts(self):
        now=datetime(2026,11,29,20,tzinfo=timezone(timedelta(hours=3)))
        def row(day,score):return dict(date=day,team1="A",team2="B",score={"ft":score})
        def entry(rows):return dict(capturedAt=now.isoformat(),rows=rows)
        cache={"seasons":{"en.1|2025-26":entry([row("2026-05-01",[1,0])]),"en.1|2026-27":entry([row("2026-11-25",[2,0])])}}
        base={(date(2026,5,1),"a","b"):(1,0)}
        rows,names=merge_history("en.1",base,cache,now-timedelta(minutes=1),now,date(2026,7,1))
        self.assertEqual(len(rows),2)
        self.assertEqual(names["a"],{"a"})
        with self.assertRaises(ValueError):merge_history("en.1",{(date(2026,5,1),"a","b"):(0,0)},cache,now-timedelta(minutes=1),now,date(2026,7,1))
        with self.assertRaises(ValueError):merge_history("en.1",base,cache,now+timedelta(seconds=1),now,date(2026,7,1))
if __name__=="__main__":unittest.main()
