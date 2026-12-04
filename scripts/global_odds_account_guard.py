"""Read-only OddsPapi account check. Never emit account identifiers or API keys."""
from urllib.request import Request
from urllib.parse import urlencode
from urllib.error import HTTPError
from global_odds_source_preflight import read_json

def account_summary(data):
    if not isinstance(data, dict):
        raise ValueError("invalid_account")
    current = data.get("current_subscription_id")
    subscriptions = data.get("subscriptions")
    if not isinstance(current, str) or not current or not isinstance(subscriptions, list):
        raise ValueError("invalid_subscription")
    matches = [s for s in subscriptions if isinstance(s, dict) and s.get("subscription_id") == current]
    if len(matches) != 1 or matches[0].get("is_active") is not True:
        raise ValueError("inactive_or_ambiguous_subscription")
    s = matches[0]
    limit, used = s.get("request_limit"), s.get("request_count")
    if type(limit) is not int or type(used) is not int or limit <= 0 or used < 0:
        raise ValueError("invalid_quota")
    price = s.get("price")
    if "price" not in s or (price is not None and (type(price) not in (int, float) or price != 0)):
        return {"status": "nonzero_or_unknown_price", "catalogAllowed": False}
    remaining = max(0, limit-used)
    return {"status": "quota_available" if remaining > 5 else "quota_reserve",
            "requestLimit": limit, "requestCount": used, "remainingRequests": remaining,
            "catalogAllowed": remaining > 5, "reportedPriceZeroOrNull": True,
            "freeEntitlementIndependentlyVerified": False}

def check_account(key, reader=read_json):
    if not key:
        return {"status": "missing_key", "catalogAllowed": False}
    try:
        req = Request("https://api.oddspapi.io/v4/account?" + urlencode({"apiKey": key}),
                      headers={"Accept":"application/json"})
        return account_summary(reader(req))
    except HTTPError as exc:
        return {"status":"http_"+str(exc.code), "catalogAllowed":False}
    except (ValueError, TypeError, KeyError):
        return {"status":"invalid_response", "catalogAllowed":False}
    except Exception:
        return {"status":"connection_error", "catalogAllowed":False}
