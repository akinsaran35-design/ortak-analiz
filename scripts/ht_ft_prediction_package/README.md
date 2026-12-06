# HT/FT and Half-Time Market Prediction Models

**Research-only package.**  
These models are **not activated in production** until independent chronological backtests confirm positive expected value and stable calibration.  
They do **not** overwrite or modify any existing production files, frozen models, or the mobile UI.

## What this package provides

- İY/MS (HT/FT) – all 9 combinations calculated in the background.
- UI shows **only the two highest-probability combinations** with real (non-inflated) percentages.
- If data is insufficient → **PAS**.
- First-half BTTS Yes/No, Second-half BTTS Yes/No.
- Both halves BTTS Yes, Both halves BTTS No.
- HT and SH Over/Under 0.5, 1.5, 2.5.
- Last 5 / 7 / 10 match form comparison.
- Home/away attack and defense coefficients.
- Empirical effect of half-time score on second-half scoring.
- Side-by-side comparison of **Poisson**, **Bayes** (shrunk empirical), and **Monte Carlo** models.
- Chronological backtest with strict no-leakage, Brier Score, Log Loss, and realization frequency (calibration bins).
- Unit tests and GitHub Actions workflow.

## Data source

Real HT and FT scores from [football-data.co.uk](https://www.football-data.co.uk/) for the last two seasons (default: 2024/25 and 2025/26).  
CSVs are downloaded and cached automatically.

## Quick start

```bash
cd ht_ft_prediction_package
pip install -r requirements.txt

# Run unit tests
python -m pytest tests/ -v

# Run a backtest (Premier League)
python src/backtest.py
```

## UI integration (safe)

Call `get_ui_display(features)` from `src/models/predictor.py`.  
It returns either:

```json
{
  "status": "OK",
  "top_two": [
    {"code": "HH", "label": "İY/MS 1/1", "probability": 0.182, "percentage": 18.2},
    {"code": "DD", "label": "İY/MS X/X", "probability": 0.141, "percentage": 14.1}
  ]
}
```

or

```json
{"status": "PAS", "message": "Veri yetersiz - PAS"}
```

**Do not** inject these probabilities into the existing money-line or production decision engine until the backtest gate is passed.

## Backtest metrics tracked

- Top-1 accuracy (highest combo correct)
- Top-2 coverage (actual result among the two shown)
- Joint success of the displayed pair
- Brier Score and Log Loss for all binary markets
- Calibration tables (predicted vs realized frequency)

## Important constraints followed

- No artificial probability inflation.
- No production activation of unverified models.
- No uncontrolled overwrites of existing files.
- Mobile UI contract preserved (only top-2 or PAS).
