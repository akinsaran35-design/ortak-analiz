import json
import unittest
from datetime import date, datetime, timezone
from pathlib import Path
from football_history_cache import merge_score_supplement, remember, SCORE_SUPPLEMENT

class SupplementTests(unittest.TestCase):
    def setUp(self):
        self.rows=json.loads(SCORE_SUPPLEMENT.read_text(encoding="utf-8"))["rows"]
        self.now=datetime(2026,12,5,tzinfo=timezone.utc)
        self.cache=json.loads((Path(__file__).resolve().parents[1]/"football_history_cache.json").read_text(encoding="utf-8"))
        self.full=self.cache["seasons"]["en.1|2025-26"]["rows"]
    def test_repository_cache_includes_reviewed_rows(self):
        self.assertEqual(len(self.rows),19)
        self.assertTrue(all(r in self.full for r in self.rows))
        self.assertEqual(len({(r["team1"],r["team2"]) for r in self.full}),len(self.full))
    def test_refresh_reinstates_missing_reviewed_rows(self):
        base=[r for r in self.full if r not in self.rows]
        merged=merge_score_supplement(base,"en.1","2025-26",self.now.date())
        self.assertEqual(merged,self.full)
        self.assertTrue(remember(self.cache,"en.1","2025-26",base,self.now))
        self.assertEqual(self.cache["seasons"]["en.1|2025-26"]["rows"],self.full)
    def test_no_duplicate_or_override(self):
        r=self.rows[0]
        changed=dict(r,score={"ft":[1,0]})
        merged=merge_score_supplement([changed],"en.1","2025-26",self.now.date())
        self.assertIn(changed,merged)
        self.assertNotIn(r,merged)
        self.assertEqual(len(merged),19)
        self.assertEqual(merge_score_supplement(self.full,"en.1","2025-26",self.now.date()),self.full)
    def test_cutoff_and_other_seasons(self):
        self.assertEqual(merge_score_supplement([],"en.1","2025-26",date(2025,12,1)),[])
        self.assertEqual(merge_score_supplement([],"de.1","2025-26",self.now.date()),[])
        self.assertEqual(merge_score_supplement([],"en.1","2026-27",self.now.date()),[])

if __name__=="__main__":
    unittest.main()
