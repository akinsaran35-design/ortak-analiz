import unittest
from datetime import datetime
from archive_fixture_gate import eligible,evidence
class GateTests(unittest.TestCase):
    def test_positive_date_and_conflicts(self):
        now=datetime.fromisoformat("2026-11-29T19:00:00+03:00")
        stamp=now.isoformat()
        row=dict(league="es.1",status="same_date",espn=[dict(date="2026-11-30",kickoff="2026-11-30T21:00:00+03:00",match="Elche CF – Club Atlético de Madrid",eventId="123")])
        report=dict(version="4.92",mode="research_only",source="ESPN",archivesModified=False,dailyUpdatedAt=stamp,updatedAt=stamp,dates=["2026-11-30"],rows=[row])
        result=eligible(report,now,stamp)
        self.assertEqual(len(result),1)
        self.assertIsNotNone(evidence(result,"es.1","Elche CF","Club Atlético de Madrid","2026-11-30"))
        self.assertIsNone(evidence(result,"es.1","Elche CF","Club Atlético de Madrid","2026-11-29"))
        self.assertEqual(eligible(dict(report,rows=[dict(row,status="date_difference")]),now,stamp),{})
        self.assertEqual(eligible(dict(report,rows=[row,row]),now,stamp),{})
        self.assertEqual(eligible(report,now,"different"),{})
if __name__=="__main__":unittest.main()
