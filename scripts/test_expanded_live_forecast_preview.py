import unittest
from datetime import datetime, timedelta

from expanded_live_forecast_preview import FORECAST_LEAGUES, build
from results_source_pilot import TR


class ExpandedLivePreviewTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 12, 18, 12, tzinfo=TR)
        self.schedule = {
            "version": "1",
            "source": "ESPN",
            "updatedAt": self.now.isoformat(),
            "predictionsEnabled": False,
            "usedForSettlement": False,
            "rows": [],
        }
        for i, code in enumerate(sorted(FORECAST_LEAGUES), 1):
            self.schedule["rows"].append({
                "code": code,
                "eventId": str(90000 + i),
                "homeId": str(1000 + i),
                "awayId": str(2000 + i),
                "home": f"Home {i}",
                "away": f"Away {i}",
                "date": "2026-12-19",
                "kickoff": "2026-12-19T18:00:00+03:00",
                "state": "pre",
                "status": "STATUS_SCHEDULED",
            })

    def history(self, code, year, now):
        rows = []
        fixture = next(row for row in self.schedule["rows"] if row["code"] == code)
        for i in range(6):
            day = (now.date() - timedelta(days=i + 1)).isoformat()
            rows.append((f"{code}-h-{i}", day, fixture["homeId"], f"op-h-{i}", 2, 1))
            rows.append((f"{code}-a-{i}", day, f"op-a-{i}", fixture["awayId"], 1, 1))
        audit = {
            "accepted": len(rows),
            "teams": 14,
            "errors": [],
            "identityConflicts": 0,
            "excluded": {},
        }
        return rows, audit

    def test_build_uses_exact_ids_and_marks_forecasts_experimental(self):
        result = build(self.schedule, self.now, self.history)
        self.assertEqual(result["allowedLeagues"], sorted(FORECAST_LEAGUES))
        self.assertEqual(result["recorded"], len(FORECAST_LEAGUES))
        self.assertEqual(result["insufficient"], 0)
        self.assertFalse(result["scoresIndependentlyCorroborated"])
        self.assertFalse(result["productionEnabled"])
        self.assertTrue(all(row["status"] == "forecast" for row in result["rows"]))
        self.assertTrue(all(row["forecast"]["identitySource"] == "ESPN numeric team IDs" for row in result["rows"]))
        self.assertTrue(all(len(row["forecast"]["expectedGoals"]) == 2 for row in result["rows"]))
        self.assertTrue(all(not row["forecast"]["dixonColesRhoFitted"] for row in result["rows"]))

    def test_conflicted_history_is_not_used(self):
        def conflicted(code, year, now):
            rows, audit = self.history(code, year, now)
            audit["identityConflicts"] = 1
            return rows, audit

        result = build(self.schedule, self.now, conflicted)
        self.assertEqual(result["recorded"], 0)
        self.assertEqual(result["insufficient"], len(FORECAST_LEAGUES))
        self.assertEqual(result["sourceErrors"], sorted(FORECAST_LEAGUES))

    def test_rejects_stale_schedule_and_non_scheduled_rows(self):
        stale = dict(self.schedule, updatedAt=(self.now - timedelta(hours=3)).isoformat())
        with self.assertRaises(ValueError):
            build(stale, self.now, self.history)

        started = dict(self.schedule)
        started["rows"] = [dict(self.schedule["rows"][0], state="in")]
        self.assertEqual(build(started, self.now, self.history)["rows"], [])


if __name__ == "__main__":
    unittest.main()
