import unittest
from datetime import datetime,date
from schedule_first import select, boards
class ScheduleTests(unittest.TestCase):
    def test_five_day_window_uses_turkey_date(self):
        now=datetime.fromisoformat('2026-12-14T22:30:00+00:00')
        self.assertEqual(boards(now,reader=lambda now,query_date:query_date),
                         ['2026-12-15','2026-12-16','2026-12-17','2026-12-18','2026-12-19'])

    def test_actual_dates_and_identity(self):
        now=datetime.fromisoformat("2026-11-29T19:10:00+03:00")
        history=[(date(2026,11,20),"RC Celta de Vigo","Villarreal CF",1,1)]
        def event(eid,home,away,kickoff,state="pre",status="STATUS_SCHEDULED"):
            return dict(eventId=eid,home=home,away=away,kickoff=kickoff,state=state,status=status)
        good=event("1","Celta Vigo","Villarreal","2026-11-29T17:30:00Z")
        board=dict(date="2026-11-29",groups=[dict(league="es.1",error=None,invalid=0,rows=[good,event("2","Elche","Atlético Madrid","2026-11-28T17:30:00Z"),event("3","Valencia","Osasuna","2026-11-29T13:00:00Z","post","STATUS_FULL_TIME")])])
        rows,metadata,healthy=select("es.1","soccer_spain_la_liga",history,[board],now)
        self.assertEqual(rows,[(date(2026,11,29),"RC Celta de Vigo","Villarreal CF",None)])
        self.assertEqual(metadata[rows[0][:3]]["fixtureEventId"],"1")
        self.assertEqual(healthy,1)
        board["groups"][0]["rows"].append(good)
        self.assertEqual(select("es.1","soccer_spain_la_liga",history,[board],now)[0],[])
if __name__=="__main__":unittest.main()
