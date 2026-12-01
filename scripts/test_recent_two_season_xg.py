import unittest
from datetime import date
from recent_two_season_xg import parse,reconcile,build,canonical
HEADER="fixture_id,understat_id,date,home,away,score,home_published_xg,away_published_xg,totals_unreliable,result_note\n"
class RecentXgTests(unittest.TestCase):
    def test_scope_flags_and_duplicate_rejection(self):
        raw=(HEADER+"a,1,2024-08-01,Arsenal,Chelsea,2-1,1.5,.8,false,\n"
             +"b,2,2024-08-02,Arsenal,Chelsea,0-0,0,0,true,\n"
             +"c,3,2024-08-03,Arsenal,Chelsea,1-1,1,1,false,\n"
             +"d,3,2024-08-04,Arsenal,Chelsea,1-1,1,1,false,\n"
             +"e,4,2025-08-01,Arsenal,Chelsea,1-1,1,1,false,\n").encode()
        rows,counts=parse(raw,"en.1",2024)
        self.assertEqual(len(rows),2)
        self.assertEqual(counts["ambiguous"],2)
        self.assertEqual(counts["invalid"],1)
        self.assertEqual(next(v[-1] for k,v in rows.items() if k[0]==date(2024,8,1)),(1.5,.8))
        self.assertIsNone(next(v[-1] for k,v in rows.items() if k[0]==date(2024,8,2)))
        ref=[dict(date="2024-08-01",home="Arsenal",away="Chelsea",score=[2,1]),
             dict(date="2024-08-02",home="Arsenal",away="Chelsea",score=[1,0])]
        matched,counts,_=reconcile(rows,ref,"en.1")
        self.assertEqual(len(matched),1)
        self.assertEqual(counts["scoreConflict"],1)
    def test_reviewed_aliases_do_not_relax_exact_scores(self):
        for code,a,b in (("en.1","Wolves","Wolverhampton Wanderers"),
                         ("es.1","Valladolid","Real Valladolid"),
                         ("es.1","Oviedo","Real Oviedo"),
                         ("de.1","M'gladbach","Borussia M'Gladbach"),
                         ("de.1","Mainz","Mainz 05"),
                         ("de.1","RB Leipzig","RasenBallsport Leipzig"),
                         ("de.1","FC Koln","Cologne"),
                         ("fr.1","St Etienne","Saint Etienne")):
            self.assertEqual(canonical(code,a),canonical(code,b),(code,a,b))
        raw=(HEADER+"a,1,2024-08-01,Arsenal,Wolverhampton Wanderers,2-1,1.5,.8,false,\n").encode()
        rows,_=parse(raw,"en.1",2024)
        ref=[dict(date="2024-08-01",home="Arsenal",away="Wolves",score=[2,0])]
        matched,counts,_=reconcile(rows,ref,"en.1")
        self.assertEqual(matched,[])
        self.assertEqual(counts["scoreConflict"],1)
    def test_source_failure_never_approves(self):
        def reader(url):raise OSError("offline")
        result=build(reader)
        self.assertEqual(len(result["coverage"]),10)
        self.assertFalse(result["allCohortsPassed"])
        self.assertFalse(result["productionModelValidated"])
        self.assertTrue(all(r["status"]=="source_error" for r in result["coverage"]))
if __name__=="__main__":unittest.main()
