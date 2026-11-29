import unittest
from datetime import date,timedelta
from additional_country_research import collect_extra
class AdditionalCountryTests(unittest.TestCase):
    def test_competition_isolation_and_date_bounds(self):
        start=date(2020,7,1)
        records=["Date,Home,Away,HG,AG,League"]
        for i in range(65):
            d=(start+timedelta(days=i)).isoformat()
            records.append(f"{d},A,B,2,1,L1")
            records.append(f"{d},A,B,0,4,L2")
        raw=("\n".join(records)).encode()
        rows,meta=collect_extra("TEST",start,start+timedelta(days=65),start+timedelta(days=60),lambda _:raw)
        self.assertEqual(meta["matches"],130)
        self.assertEqual(set(rows),{"TEST:l1","TEST:l2"})
        self.assertEqual(len(rows["TEST:l1"]),5)
        self.assertEqual(len(rows["TEST:l2"]),5)
        self.assertNotEqual(rows["TEST:l1"][0][1]["legacy"],rows["TEST:l2"][0][1]["legacy"])
    def test_failed_source(self):
        rows,meta=collect_extra("TEST",date(2020,7,1),date(2022,7,1),date(2021,7,1),lambda _:b"bad")
        self.assertEqual(rows,{})
        self.assertEqual(meta["status"],"unavailable")
if __name__=="__main__":unittest.main()
