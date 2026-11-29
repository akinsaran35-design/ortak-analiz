import unittest
from open_matchday_coverage import url, parse

class OpenMatchdayCoverageTests(unittest.TestCase):
    def test_url_and_provenance(self):
        self.assertIn("GER_1_bundesliga/results_2627.csv", url("de.1", "2026-11-27"))
        identify=lambda d,h,a:(d,h,a)
        header=b"date,home,away,ft_home,ft_away,source\n"
        rows=parse(header+b"2026-11-27,A,B,2,1,espn\n2026-11-27,C,D,1,0,openligadb\n", "2026-11-27", identify)
        self.assertFalse(rows[("2026-11-27","A","B")]["independentOfEspn"])
        self.assertTrue(rows[("2026-11-27","C","D")]["independentOfEspn"])
        self.assertEqual(parse(header+b"2026-11-27,A,B,2,1,espn\n2026-11-27,A,B,2,1,espn\n", "2026-11-27", identify)[("2026-11-27","A","B")], None)
        self.assertEqual(parse(header+b"2026-11-27,A,B,,1,espn\n", "2026-11-27", identify), {})
if __name__=="__main__": unittest.main()
