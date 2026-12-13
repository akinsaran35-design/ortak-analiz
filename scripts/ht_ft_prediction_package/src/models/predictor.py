"""
Unified predictor: runs Poisson, Bayes, and Monte Carlo, compares them,
and exposes a UI-safe interface that returns only the top-2 HT/FT combinations
with real (non-inflated) probabilities, or PAS if data is insufficient.
"""
from typing import Dict, List, Tuple, Optional
import numpy as np
from .poisson_model import predict_poisson
from .bayes_model import predict_bayes
from .monte_carlo_model import predict_monte_carlo


HTFT_LABELS = {
    "HH": "İY/MS 1/1",
    "HD": "İY/MS 1/X",
    "HA": "İY/MS 1/2",
    "DH": "İY/MS X/1",
    "DD": "İY/MS X/X",
    "DA": "İY/MS X/2",
    "AH": "İY/MS 2/1",
    "AD": "İY/MS 2/X",
    "AA": "İY/MS 2/2",
}


def top_two_htft(ht_ft_probs: Dict[str, float]) -> List[Dict]:
    """Return the two highest probability HT/FT combinations with labels and raw probs."""
    sorted_items = sorted(ht_ft_probs.items(), key=lambda x: -x[1])
    result = []
    for code, prob in sorted_items[:2]:
        result.append({
            "code": code,
            "label": HTFT_LABELS.get(code, code),
            "probability": round(float(prob), 4),  # raw, not inflated
            "percentage": round(float(prob) * 100, 1),
        })
    return result


def predict_all_models(features: Dict) -> Dict:
    """Run all three models and return full results + comparison."""
    if not features.get("sufficient_data", False):
        return {
            "status": "PAS",
            "reason": "insufficient_data",
            "ui": {"status": "PAS", "message": "Veri yetersiz"},
        }

    poisson = predict_poisson(features)
    bayes = predict_bayes(features)
    mc = predict_monte_carlo(features)

    # Simple ensemble: average of the three for HT/FT
    ensemble_htft = {}
    for code in HTFT_LABELS.keys():
        probs = []
        for m in [poisson, bayes, mc]:
            if m.get("status") == "OK" and "ht_ft" in m:
                probs.append(m["ht_ft"].get(code, 0.0))
        ensemble_htft[code] = float(np.mean(probs)) if probs else 0.0

    # Renormalize ensemble
    total = sum(ensemble_htft.values())
    if total > 0:
        ensemble_htft = {k: v / total for k, v in ensemble_htft.items()}

    ui_top2 = top_two_htft(ensemble_htft)

    return {
        "status": "OK",
        "poisson": poisson,
        "bayes": bayes,
        "monte_carlo": mc,
        "ensemble_htft": ensemble_htft,
        "ui": {
            "status": "OK",
            "top_two": ui_top2,
            "note": "Yalnızca en yüksek iki kombinasyon gösterilir. Yüzdeler yapay olarak yükseltilmemiştir.",
        },
    }


def get_ui_display(features: Dict) -> Dict:
    """
    Safe interface for the existing mobile UI.
    Returns only what the UI should show: top 2 HT/FT or PAS.
    Does not alter any existing production models.
    """
    result = predict_all_models(features)
    if result["status"] != "OK":
        return {"status": "PAS", "message": "Veri yetersiz - PAS"}
    return result["ui"]
