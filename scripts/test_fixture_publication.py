import unittest
from datetime import datetime, timezone, timedelta
from fixture_publication import embed, extract, validate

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
if __name__=="__main__":unittest.main()
