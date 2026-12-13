import unittest
from global_odds_account_guard import account_summary, check_account

def sample(**updates):
    sub = {"subscription_id":"private-id","is_active":True,"price":None,
           "request_limit":250,"request_count":5}
    sub.update(updates)
    return {"api_key":"private-key","current_subscription_id":"private-id","subscriptions":[sub]}

class AccountGuardTests(unittest.TestCase):
    def test_healthy_and_no_secret_output(self):
        result = account_summary(sample())
        self.assertTrue(result["catalogAllowed"])
        self.assertEqual(result["remainingRequests"],245)
        self.assertNotIn("private-",str(result))
    def test_reserve(self):
        self.assertFalse(account_summary(sample(request_count=245))["catalogAllowed"])
    def test_paid(self):
        self.assertFalse(account_summary(sample(price=29))["catalogAllowed"])
    def test_invalid(self):
        for data in (sample(is_active=False),sample(request_limit=True),sample(request_count=-1)):
            with self.assertRaises(ValueError):
                account_summary(data)
    def test_missing_key(self):
        self.assertFalse(check_account("",lambda req:self.fail("network"))["catalogAllowed"])
    def test_invalid_response(self):
        self.assertEqual(check_account("key",lambda req:{})["status"],"invalid_response")

if __name__ == "__main__":
    unittest.main()
