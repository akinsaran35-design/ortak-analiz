import unittest
from datetime import date
from fifteen_year_research import windows
class WindowTests(unittest.TestCase):
    def test_shared_final_dates(self):
        rows=[(date(y,8,1),{},1,0) for y in range(2009,2027)]
        calls=[]
        def fake(part,selection,test):
            calls.append((part,selection,test));return {"n":len(part)}
        result=windows(rows,2026,fake)
        self.assertEqual((result["longRows"],result["shortRows"],result["addedOlderRows"]),(15,10,5))
        self.assertEqual(calls[0][1:],calls[1][1:])
        self.assertEqual([r for r in calls[0][0] if r[0]>=calls[0][1]],[r for r in calls[1][0] if r[0]>=calls[1][1]])
if __name__=="__main__":unittest.main()
