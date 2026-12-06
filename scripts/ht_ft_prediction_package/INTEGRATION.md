# Integration Notes – Do Not Break Existing System

## Placement

Place this entire folder as:

```
scripts/ht_ft_prediction_package/
```

or as a top-level research directory.  
It is completely self-contained and does not import or modify any existing production modules (`score_model.py`, `dixon_coles.py`, frozen `.cbm` models, `mobile-v487.js`, etc.).

## UI (mobile-v487.js / dashboard)

Add a **new optional card** or secondary section. Do not replace existing prediction displays.

Example safe call (Python side, exposed via API if needed):

```python
from src.models.predictor import get_ui_display
from src.features import get_features_for_match

# history = DataFrame of matches strictly before the target match
features = get_features_for_match(history, home_team, away_team)
ui_payload = get_ui_display(features)
# Return ui_payload to frontend
```

Frontend should render:

- If `status == "PAS"` → show “PAS”
- Else show the two labels + percentages from `top_two`
- Never show all 9 combinations in the main view
- Never scale or boost the percentages

## Success measurement

The backtest already computes:

- Individual success of the #1 prediction
- Coverage of the shown top-2 pair
- Separate Brier/LogLoss for every market

These can be logged into the existing `prediction_archive.json` / `performance.json` style files under a new key `ht_ft_research` without touching current production metrics.

## Activation gate

Models stay in research mode until:

1. Chronological backtest on ≥ 2 seasons shows stable calibration
2. Top-2 coverage meaningfully exceeds the base rate of the two most common HT/FT outcomes
3. No data leakage is detected in the feature pipeline

Only then consider a controlled integration behind a feature flag.
