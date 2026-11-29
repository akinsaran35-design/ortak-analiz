import unittest
from datetime import datetime,date
from prospective_schedule import scheduled_fixtures,safe_history
from prospective_capture_window import capture_status
from archive_fixture_gate import eligible
class ScheduleCaptureTests(unittest.TestCase):
    def test_verified_fixture_only(self):
        now=datetime.fromisoformat("2026-11-29T19:00:00+03:00")
        stamp=now.isoformat()
        ev=dict(date="2026-11-30",kickoff="2026-11-30T20:00:00+03:00",eventId="123",match="Man City – Arsenal")
        audit=dict(version="4.92",mode="research_only",source="ESPN",archivesModified=False,dailyUpdatedAt=stamp,updatedAt=stamp,dates=[ev["date"]],rows=[dict(league="en.1",status="same_date",espn=[ev])])
        index=eligible(audit,now,stamp)
        row=dict(date=ev["date"],league="İngiltere Premier Lig",match="Manchester City FC – Arsenal FC",fixtureSource="ESPN",fixtureEventId="123",fixtureKickoff=ev["kickoff"])
        daily=dict(fixtureSource="ESPN",upcoming=[row])
        result=scheduled_fixtures(daily,index,now)
        self.assertEqual(len(result["en.1"]),1)
        self.assertEqual(result["en.1"][0][0],date(2026,11,30))
        for change in [dict(date="2026-11-29"),dict(fixtureEventId="456"),dict(fixtureKickoff="2026-11-30T21:00:00+03:00")]:
            self.assertEqual(scheduled_fixtures(dict(daily,upcoming=[dict(row,**change)]),index,now),{})
        self.assertEqual(scheduled_fixtures(dict(daily,upcoming=[row,row]),index,now),{})
        self.assertEqual(scheduled_fixtures(daily,{},now),{})
        self.assertEqual(capture_status("en.1",date(2026,11,30),"Manchester City FC","Arsenal FC",None,now.date(),set(),{("en.1","Man City","Arsenal","2026-11-30")}),"calendar_blocked")
    def test_conflicting_historical_scores_removed(self):
        day=date(2026,11,20)
        rows=[(day,"Man City","Arsenal",2,1),(day,"Manchester City FC","Arsenal FC",1,1),(day,"Chelsea","Liverpool",0,0),(day,"Chelsea FC","Liverpool FC",0,0),(date(2026,11,30),"Chelsea","Liverpool",3,3)]
        clean,audit=safe_history("en.1",rows,date(2026,11,29))
        self.assertEqual(len(clean),1)
        self.assertEqual(clean[0][-2:],(0,0))
        self.assertEqual(audit["conflicts"],1)
if __name__=="__main__":unittest.main()
