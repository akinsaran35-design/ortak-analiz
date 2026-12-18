import json
import unittest
from datetime import datetime, timezone, timedelta
from fixture_publication import embed, extract, publish_forecast, validate
from pathlib import Path
from tempfile import TemporaryDirectory

class PublicationTests(unittest.TestCase):
    def report(self):
        return dict(version="1",source="ESPN",predictionsEnabled=False,usedForSettlement=False,updatedAt=datetime.now(timezone.utc).isoformat(),rows=[{"home":"</script><script>alert(1)</script>","away":"B"}])
    def test_safe_embedding_roundtrip(self):
        r=self.report()
        html=embed('<html><script src="./money-v497.js"></script></html>',r)
        self.assertNotIn("<script>alert",html)
        self.assertEqual(extract(html),r)
        with self.assertRaises(ValueError): embed(html,r)
    def test_reject_stale_future_or_prediction(self):
        for hours in (-2,1):
            r=self.report();r["updatedAt"]=(datetime.now(timezone.utc)+timedelta(hours=hours)).isoformat()
            with self.assertRaises(ValueError):validate(r)
        r=self.report();r["predictionsEnabled"]=True
        with self.assertRaises(ValueError):validate(r)
    def test_publishes_only_current_experimental_report(self):
        schedule=self.report()
        preview=dict(version="1",mode="expanded_current_forecast_research",
                     source="ESPN",historySource="ESPN",
                     updatedAt=schedule["updatedAt"],
                     fixturesUpdatedAt=schedule["updatedAt"],
                     scoresIndependentlyCorroborated=False,
                     modelCalibrated=False,productionEnabled=False,
                     bettingRecommendation=False,rows=[])
        schedule["expandedCurrentForecastPreview"]=preview
        with TemporaryDirectory() as directory:
            site=Path(directory)
            publish_forecast(site,schedule)
            output=json.loads((site/"expanded_current_preview.json").read_text())
            self.assertEqual(output,preview)
            schedule.pop("expandedCurrentForecastPreview")
            publish_forecast(site,schedule)
            self.assertFalse((site/"expanded_current_preview.json").exists())
        bad=dict(preview,productionEnabled=True)
        with self.assertRaises(ValueError):
            publish_forecast(Path("."),dict(schedule,expandedCurrentForecastPreview=bad))
if __name__=="__main__":unittest.main()
