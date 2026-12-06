"""
Example of how to obtain the UI-safe top-2 HT/FT display.
This file is for demonstration and testing only.
"""
import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "src"))

from data_loader import load_matches
from features import get_features_for_match
from models.predictor import get_ui_display

def demo():
    matches = load_matches(leagues=["E0"])
    if len(matches) < 50:
        print("Not enough matches loaded")
        return

    # Take a match in the middle
    idx = len(matches) // 2
    row = matches.iloc[idx]
    history = matches.iloc[:idx]

    features = get_features_for_match(history, row["home"], row["away"])
    ui = get_ui_display(features)

    print(f"Match: {row['home']} vs {row['away']} ({row['date'].date()})")
    print("UI payload:")
    import json
    print(json.dumps(ui, indent=2, ensure_ascii=False))

if __name__ == "__main__":
    demo()
