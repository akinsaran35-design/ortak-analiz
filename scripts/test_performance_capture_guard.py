import unittest
from performance_capture_guard import index,audit,canonical_blocked,capture_status

class GuardTests(unittest.TestCase):
    def test_alias_and_event_identity(self):
        row=dict(date="2026-11-30",league="İngiltere Premier Lig",match="Manchester City FC – Arsenal FC")
        ev=dict(source="ESPN",eventId="123")
        old=dict(row,fixtureEvidence=ev,result=None)
        identities,events,_=index({"a":old})
        alias=dict(row,match="Man City – Arsenal")
        self.assertEqual(capture_status(alias,ev,identities,events,set()),"already_recorded")
        self.assertEqual(capture_status(dict(alias,date="2026-12-01"),ev,identities,events,set()),"event_already_recorded")
        self.assertEqual(capture_status(dict(alias,date="2026-12-01"),dict(ev,eventId="456"),identities,events,set()),"eligible")
        self.assertEqual(capture_status(alias,None,{}, {},set()),"unverified")
        blocked=canonical_blocked({("en.1","Man City","Arsenal","2026-11-30")})
        self.assertEqual(capture_status(row,ev,{}, {},blocked),"calendar_blocked")
        result=audit({"a":old,"b":dict(alias,fixtureEvidence=ev)})
        self.assertEqual(result["canonicalDuplicateGroups"],1)
        self.assertEqual(result["canonicalDuplicateExcess"],1)
        self.assertEqual(result["eventDuplicateGroups"],1)
        self.assertIsNone(old["result"])
if __name__=="__main__":unittest.main()
