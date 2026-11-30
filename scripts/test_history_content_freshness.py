import unittest
from datetime import datetime
from history_content_freshness import build
class FreshnessTests(unittest.TestCase):
    def test_recent_download_does_not_hide_old_scores(self):
        now=datetime.fromisoformat("2026-11-30T06:55:00+03:00")
        def row(d):return {"date":d,"team1":"A","team2":"B","score":{"ft":[1,0]}}
        cache={"seasons":{"en.1|2026-27":{"capturedAt":"2026-11-30T06:00:00+03:00","rows":[row("2026-09-20")]},"tr.1|2026-27":{"capturedAt":"2026-11-30T06:00:00+03:00","rows":[row("2026-11-23")]},"es.1|2026-27":{"capturedAt":"2026-11-30T06:00:00+03:00","rows":[row("2026-12-01")]}}}
        report=build(cache,now)
        groups={g["league"]:g for g in report["groups"]}
        self.assertEqual(groups["en.1"]["status"],"stale_content")
        self.assertEqual(groups["en.1"]["contentAgeDays"],71)
        self.assertEqual(groups["tr.1"]["status"],"recent_content")
        self.assertEqual(groups["es.1"]["status"],"invalid")
        self.assertEqual(report["staleLeagues"],1)
        self.assertEqual(report["recentLeagues"],1)
        self.assertFalse(report["predictionsModified"])
if __name__=="__main__":unittest.main()
