import unittest
from datetime import date
from daily_history_integrity import clean_history

class HistoryIntegrityTests(unittest.TestCase):
    def test_canonical_duplicates_conflicts_and_cutoff(self):
        day=date(2026,11,20)
        rows=[(day,"Man City","Arsenal",2,1),(day,"Manchester City FC","Arsenal FC",1,1),
              (day,"Chelsea","Liverpool",0,0),(day,"Chelsea FC","Liverpool FC",0,0),
              (date(2026,11,30),"Chelsea","Liverpool",3,3)]
        clean,canonical,audit=clean_history("en.1",rows,date(2026,11,29))
        self.assertEqual(len(clean),1)
        self.assertEqual(clean[0][-2:],(0,0))
        self.assertEqual(len(canonical),1)
        self.assertEqual(audit["conflicts"],1)
        self.assertEqual(audit["removedRows"],4)
        self.assertEqual(audit["acceptedRows"],1)
    def test_consistent_display_name_across_dates(self):
        d1=date(2026,11,20);d2=date(2026,11,21)
        rows=[(d1,"Man City","Arsenal",2,1),(d1,"Manchester City FC","Arsenal FC",2,1),(d2,"Manchester City FC","Chelsea FC",0,0)]
        clean,canonical,audit=clean_history("en.1",rows,date(2026,11,29))
        self.assertEqual(len(clean),2)
        self.assertEqual(clean[0][1],clean[1][1])
        self.assertEqual(audit["conflicts"],0)
        self.assertEqual(audit["removedRows"],1)
if __name__=="__main__":unittest.main()
