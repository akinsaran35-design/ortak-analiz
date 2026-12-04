# Global odds source preflight
Research only. No changes to daily predictions, public app or existing odds archive.

- OddsPapi: https://oddspapi.io/en/docs/get-bookmakers (catalogue, clones, live flag; not country of origin or actual account access).
- OddFeeds: https://oddfeeds.com/guides/first-request (fixture country catalogue, NOT bookmaker country).
- No geographic allowlist. Catalogue totals may overlap; cannot be added as independent sources.
- API keys are not included. No paid subscription or automatic network calls. Run only after confirming free-tier entitlement and permitted use.
- Test: python -m unittest discover -s scripts -p test_global_odds_source_preflight.py
- Opt-in: python scripts/global_odds_source_preflight.py --probe --output /tmp/global-odds-preflight.json
- Set ODDSPAPI_API_KEY and/or ODDFEEDS_API_KEY securely in environment; never commit keys.
- The output contains only aggregate counts and access status; no raw prices or bookmaker details.
- Before actual odds ingestion: verify source-country metadata (exclude Turkish bookmakers, not Turkish fixtures), account market availability, independent bookmaker identities, timestamps, exact period/line/side, usage rights, and prospective result reconciliation. First observed price is not necessarily opening price. No changes to model confidence without an out-of-sample comparison.
