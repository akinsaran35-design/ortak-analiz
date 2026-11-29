import unittest
from datetime import date
from warehouse_model_research import training_groups
from ml_historical_research import compare
from team_strength_research import MODELS

class CohortTests(unittest.TestCase):
    def test_alternate_files_excluded_not_destroyed(self):
        k=(date(2025,8,1),"a","b");j=(date(2025,8,2),"c","d")
        groups={"en.1":{k:(1,0)},"en.1-full":{k:(1,0),j:(2,0)},"en.2":{j:(0,1)}}
        accepted,audit=training_groups(groups)
        self.assertEqual(set(accepted),{"en.1","en.2"})
        self.assertEqual(audit[0]["exactOverlap"],1)
        self.assertEqual(audit[0]["uniqueRows"],1)
        self.assertEqual(audit[0]["agree"],1)
        self.assertEqual(len(groups["en.1-full"]),2)
    def test_cohort_metrics_are_fixed_candidate_and_complete(self):
        rows=[];labels={}
        for y in (2023,2024,2025):
            for i in range(120):
                rates={m:(.8+i%5*.25,1.0+i%3*.2) for m in MODELS}
                row=(date(y,8,1),rates,i%4,(i//4)%3)
                rows.append(row);labels[id(row)]="a" if i%2 else "b"
        r=compare(rows,date(2024,7,1),date(2025,7,1),cohort_by_row=labels)
        self.assertEqual(r["counts"]["test"],120)
        self.assertEqual(sum(v["tested"] for v in r["cohorts"].values()),120)
        for group in r["cohorts"].values():
            self.assertEqual(group["status"],"insufficient_sample")
            for m,x in group["markets"].items():
                self.assertEqual(x["selected"],r["markets"][m]["selected"])
                self.assertEqual(x["candidate"]["tested"],60)
            self.assertEqual(group["exactScore"]["selected"],r["exactScore"]["selected"])
if __name__=="__main__":unittest.main()
