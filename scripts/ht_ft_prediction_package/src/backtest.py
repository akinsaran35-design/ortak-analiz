"""
Chronological backtest with strict data leakage control.
For each match, features and model are built only from matches before that date.
Computes Brier Score, Log Loss, and realization frequency (calibration bins)
for HT/FT top-2 (individual and joint), BTTS halves, and O/U markets.
"""
import pandas as pd
import numpy as np
from typing import Dict, List, Any
from datetime import datetime
import logging

from data_loader import load_matches
from features import get_features_for_match, attack_defense_coefficients, ht_score_effect_table
from models.predictor import predict_all_models, top_two_htft
from models.poisson_model import predict_poisson
from models.conditional_research import conditional_markets
from models.opponent_research import opponent_markets

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def brier_score(probs: List[float], outcomes: List[int]) -> float:
    """Brier score (lower is better)."""
    if not probs:
        return float("nan")
    return float(np.mean((np.array(probs) - np.array(outcomes)) ** 2))


def log_loss(probs: List[float], outcomes: List[int], eps: float = 1e-15) -> float:
    """Binary log loss."""
    if not probs:
        return float("nan")
    p = np.clip(np.array(probs), eps, 1 - eps)
    o = np.array(outcomes)
    return float(-np.mean(o * np.log(p) + (1 - o) * np.log(1 - p)))


def realization_frequency(probs: List[float], outcomes: List[int], bins: int = 10) -> List[Dict]:
    """Calibration: average predicted prob vs actual frequency in bins."""
    if len(probs) < bins * 2:
        return []
    df = pd.DataFrame({"p": probs, "o": outcomes})
    df["bin"] = pd.cut(df["p"], bins=np.linspace(0, 1, bins + 1), labels=False, include_lowest=True)
    cal = []
    for b, group in df.groupby("bin"):
        if len(group) < 5:
            continue
        cal.append({
            "bin": int(b),
            "avg_predicted": round(float(group["p"].mean()), 4),
            "actual_frequency": round(float(group["o"].mean()), 4),
            "count": int(len(group)),
        })
    return cal


def actual_htft(row: pd.Series) -> str:
    """Derive actual HT/FT code from a match row."""
    hth, hta = int(row["ht_hg"]), int(row["ht_ag"])
    fth, fta = int(row["ft_hg"]), int(row["ft_ag"])
    if hth > hta:
        ht = "H"
    elif hth == hta:
        ht = "D"
    else:
        ht = "A"
    if fth > fta:
        ft = "H"
    elif fth == fta:
        ft = "D"
    else:
        ft = "A"
    return ht + ft


def run_backtest(leagues: List[str] = None, min_history: int = 80, sample_every: int = 1) -> Dict[str, Any]:
    """
    Full chronological backtest.
    Processes matches in date order. Features use only prior data.
    """
    if leagues is None:
        leagues = ["E0", "E1", "SP1", "I1", "D1", "F1", "N1", "P1", "T1"]

    matches = load_matches(leagues=leagues)
    matches = matches.sort_values("date").reset_index(drop=True)
    logger.info(f"Backtesting on {len(matches)} matches")

    # Storage for metrics
    records = []
    # For top-2 joint success: both correct, first correct, second correct
    top1_correct = []
    top2_correct = []
    both_top_correct = []  # both of the shown top-2 were among actual? Wait, better: whether the actual was one of the top-2

    # Binary markets
    market_keys = [
        "ht_btts_yes", "sh_btts_yes", "both_halves_btts_yes", "both_halves_btts_no",
        "ht_over_05", "ht_over_15", "ht_over_25",
        "sh_over_05", "sh_over_15", "sh_over_25",
    ]
    market_probs = {k: [] for k in market_keys}
    market_outcomes = {k: [] for k in market_keys}
    comparison = []
    window_comparison = []
    blend_records = []
    opponent_records = []
    opponent_blend_records = []

    for idx in range(min_history, len(matches), sample_every):
        row = matches.iloc[idx]
        history = matches[(matches["date"] < row["date"]) & (matches["league"] == row["league"])]

        if len(history) < min_history:
            continue
        features = get_features_for_match(history, row["home"], row["away"])
        if not features["sufficient_data"]:
            continue

        pred = predict_all_models(features)
        if pred["status"] != "OK":
            continue

        # Actual outcomes
        actual_code = actual_htft(row)
        actual_ht_btts = int(row["ht_hg"] > 0 and row["ht_ag"] > 0)
        actual_sh_btts = int(row["sh_hg"] > 0 and row["sh_ag"] > 0)
        actual_both_yes = int(actual_ht_btts and actual_sh_btts)
        actual_both_no = int(not actual_ht_btts and not actual_sh_btts)
        actual_ht_total = row["ht_hg"] + row["ht_ag"]
        actual_sh_total = row["sh_hg"] + row["sh_ag"]

        # Ensemble top-2
        ensemble = pred["ensemble_htft"]
        top2 = top_two_htft(ensemble)
        top2_codes = [t["code"] for t in top2]

        is_top1 = int(actual_code == top2_codes[0]) if top2 else 0
        is_in_top2 = int(actual_code in top2_codes)
        top1_correct.append(is_top1)
        top2_correct.append(is_in_top2)
        # Joint: both predictions "successful" if actual is one of them (coverage)
        both_top_correct.append(is_in_top2)

        challenger = conditional_markets(features, history)
        if challenger is not None:
            ranked = sorted(challenger["ht_ft"], key=challenger["ht_ft"].get, reverse=True)
            comparison.append({
                "date": str(row["date"].date()), "league": row["league"],
                "baseline_top1": is_top1, "baseline_top2": is_in_top2,
                "challenger_top1": int(actual_code == ranked[0]),
                "challenger_top2": int(actual_code in ranked[:2]),
                "baseline_logloss": -float(np.log(max(1e-15, ensemble[actual_code]))),
                "challenger_logloss": -float(np.log(max(1e-15, challenger["ht_ft"][actual_code]))),
                "binary": {k: (pred["poisson"][k], challenger[k]) for k in market_keys},
            })

        # Matched samples only: all three windows must have full history.
        if all(features[f"{side}_form10"]["matches"] >= 10 for side in ("home", "away")):
            candidates = {}
            for window in (5, 7, 10):
                variant = dict(features)
                for side in ("home", "away"):
                    variant[f"{side}_form7"] = features[f"{side}_form{window}"]
                candidate = conditional_markets(variant, history)
                if candidate is not None:
                    candidates[str(window)] = candidate["ht_ft"]
            if len(candidates) == 3:
                window_comparison.append({
                    "date": str(row["date"].date()),
                    "actual": actual_code,
                    "models": {"baseline": ensemble, **candidates},
                })

        # Preserve individual distributions for a matched, chronological research audit.
        components = [pred.get(k,{}) for k in ("poisson","bayes","monte_carlo")]
        if all(m.get("status") == "OK" and set(m.get("ht_ft",{})) == set(ensemble)
               and all(np.isfinite(v) and v >= 0 for v in m["ht_ft"].values())
               and abs(sum(m["ht_ft"].values())-1)<1e-5 for m in components):
            blend_records.append({"date": str(row["date"].date()), "league": row["league"],
                                  "actual": actual_code, "components": [m["ht_ft"] for m in components],
                                  "baseline": ensemble})

        adjusted = opponent_markets(features, history, row["home"], row["away"])
        if adjusted is not None:
            opponent_blend_records.append({"date": str(row["date"].date()), "actual": actual_code,
                "baseline": ensemble, "opponent": adjusted["ht_ft"]})
        if adjusted is not None and challenger is not None:
            opponent_records.append({"date": str(row["date"].date()), "league": row["league"],
                "actual": actual_code, "models": {"baseline": ensemble,
                "conditional": challenger["ht_ft"], "opponent": adjusted["ht_ft"]},
                "binary": {k: (pred["poisson"][k], challenger[k], adjusted[k]) for k in market_keys}})

        # Store for binary markets (using Poisson as primary, or ensemble average)
        p_src = pred["poisson"]  # or average across models
        for key in market_keys:
            p = p_src[key]
            if not np.isfinite(p) or not 0 <= p <= 1:
                raise ValueError(f"Invalid probability: {key}={p}")
            market_probs[key].append(p)
            if key == "ht_btts_yes":
                market_outcomes[key].append(actual_ht_btts)
            elif key == "sh_btts_yes":
                market_outcomes[key].append(actual_sh_btts)
            elif key == "both_halves_btts_yes":
                market_outcomes[key].append(actual_both_yes)
            elif key == "both_halves_btts_no":
                market_outcomes[key].append(actual_both_no)
            elif key.startswith("ht_over"):
                line = float(key.split("_")[-1].replace("05", "0.5").replace("15", "1.5").replace("25", "2.5"))
                market_outcomes[key].append(int(actual_ht_total > line))
            elif key.startswith("sh_over"):
                line = float(key.split("_")[-1].replace("05", "0.5").replace("15", "1.5").replace("25", "2.5"))
                market_outcomes[key].append(int(actual_sh_total > line))

        if challenger is not None:
            comparison[-1]["outcomes"] = {k: market_outcomes[k][-1] for k in market_keys}

        if adjusted is not None and challenger is not None:
            opponent_records[-1]["outcomes"] = {k: market_outcomes[k][-1] for k in market_keys}

        records.append({
            "date": str(row["date"].date()),
            "league": row["league"],
            "home": row["home"],
            "away": row["away"],
            "actual_htft": actual_code,
            "top1": top2_codes[0] if top2 else None,
            "top1_prob": top2[0]["probability"] if top2 else None,
            "top2": top2_codes[1] if len(top2) > 1 else None,
            "in_top2": is_in_top2,
        })

    # Compute summary metrics
    n = len(records)
    summary = {
        "n_matches_evaluated": n,
        "top1_accuracy": float(np.mean(top1_correct)) if top1_correct else None,
        "top2_coverage": float(np.mean(top2_correct)) if top2_correct else None,  # actual was among the two shown
        "joint_top2_success_rate": float(np.mean(both_top_correct)) if both_top_correct else None,
        "second_only_accuracy": float(np.mean(np.array(top2_correct) - np.array(top1_correct))) if n else None,
        "league_counts": pd.Series([r["league"] for r in records]).value_counts().to_dict(),
        "markets": {},
    }

    for key in market_keys:
        probs = market_probs[key]
        outs = market_outcomes[key]
        if len(probs) < 20:
            continue
        summary["markets"][key] = {
            "brier": round(brier_score(probs, outs), 4),
            "log_loss": round(log_loss(probs, outs), 4),
            "mean_predicted": round(float(np.mean(probs)), 4),
            "actual_rate": round(float(np.mean(outs)), 4),
            "calibration": realization_frequency(probs, outs),
        }

    # Fixed chronological holdout: final 20% of distinct dates.
    # No selection or tuning using the holdout results.
    dates = sorted({r["date"] for r in comparison})
    if len(dates) >= 5:
        cutoff = dates[int(len(dates)*0.8)]
        holdout = [r for r in comparison if r["date"] >= cutoff]
        summary["conditional_research"] = {
            "productionApproved": False, "testFrom": cutoff, "matchedN": len(holdout),
            "metrics": {k: float(np.mean([r[k] for r in holdout]))
                        for k in ("baseline_top1","baseline_top2","challenger_top1","challenger_top2",
                                  "baseline_logloss","challenger_logloss")},
            "binary_brier": {k: {
                "baseline": float(np.mean([(r["binary"][k][0]-r["outcomes"][k])**2 for r in holdout])),
                "challenger": float(np.mean([(r["binary"][k][1]-r["outcomes"][k])**2 for r in holdout]))
            } for k in market_keys},
        }
    # Select window on earlier validation dates only, then report later dates.
    dates_w = sorted({r["date"] for r in window_comparison})
    if len(dates_w) >= 10:
        val_start, test_start = (dates_w[int(len(dates_w)*q)] for q in (0.6, 0.8))
        validation = [r for r in window_comparison if val_start <= r["date"] < test_start]
        test = [r for r in window_comparison if r["date"] >= test_start]
        def window_metrics(rows, name):
            probs = [r["models"][name] for r in rows]
            ranked = [sorted(p, key=p.get, reverse=True) for p in probs]
            actual = [r["actual"] for r in rows]
            return {
                "top1": float(np.mean([a == t[0] for a,t in zip(actual,ranked)])),
                "top2": float(np.mean([a in t[:2] for a,t in zip(actual,ranked)])),
                "logloss": float(np.mean([-np.log(max(1e-15,p[a])) for a,p in zip(actual,probs)])),
            }
        names = ("baseline","5","7","10")
        if len(validation) >= 100 and len(test) >= 100:
            vm = {name: window_metrics(validation,name) for name in names}
            winner = min(names,key=lambda name: vm[name]["logloss"])
            summary["form_window_research"] = {
                "productionApproved": False,
                "status": "exploratory_previously_reviewed_period",
                "validationFrom": val_start, "testFrom": test_start,
                "validationN": len(validation), "testN": len(test),
                "selectedOnValidation": winner, "validation": vm,
                "test": {name: window_metrics(test,name) for name in names},
                "note": "Fresh prospective evaluation required; prior test period has already been reviewed.",
            }
    # Fit weights on the earlier validation interval; never optimize on the later interval.
    blend_dates = sorted({r["date"] for r in blend_records})
    if len(blend_dates) >= 10:
        start, end = (blend_dates[int(len(blend_dates)*q)] for q in (.6,.8))
        val = [r for r in blend_records if start <= r["date"] < end]
        test = [r for r in blend_records if r["date"] >= end]
        if len(val) >= 100 and len(test) >= 100:
            grid = [(i/10,j/10,(10-i-j)/10) for i in range(11) for j in range(11-i)]
            grid.append((1/3,1/3,1/3))
            def mixture(r,w):
                return {k: sum(a*m[k] for a,m in zip(w,r["components"])) for k in r["baseline"]}
            def loss(rows,w):
                return float(np.mean([-np.log(max(1e-15,mixture(r,w)[r["actual"]])) for r in rows]))
            weights = min(grid,key=lambda w: loss(val,w))
            def measure(rows,fn):
                ps = [fn(r) for r in rows]
                ranks = [sorted(p,key=p.get,reverse=True) for p in ps]
                return {"top1":float(np.mean([r["actual"]==t[0] for r,t in zip(rows,ranks)])),
                        "top2":float(np.mean([r["actual"] in t[:2] for r,t in zip(rows,ranks)])),
                        "logloss":float(np.mean([-np.log(max(1e-15,p[r["actual"]])) for r,p in zip(rows,ps)]))}
            summary["blend_research"] = {
                "productionApproved":False, "status":"exploratory_previously_reviewed_period",
                "validationFrom":start,"testFrom":end,"validationN":len(val),"testN":len(test),
                "weights":dict(zip(("poisson","bayes","monte_carlo"),weights)),
                "validation":{"baseline":measure(val,lambda r:r["baseline"]),"blend":measure(val,lambda r:mixture(r,weights))},
                "test":{"baseline":measure(test,lambda r:r["baseline"]),"blend":measure(test,lambda r:mixture(r,weights))},
            }
    # Research-only league calibration. Fit on early dates, choose regularization
    # on validation dates, and measure on the later, previously reviewed cohort.
    if len(blend_dates) >= 10:
        fit_end, val_end = (blend_dates[int(len(blend_dates)*q)] for q in (.6,.8))
        fit = [r for r in blend_records if r["date"] < fit_end]
        valid = [r for r in blend_records if fit_end <= r["date"] < val_end]
        audit = [r for r in blend_records if r["date"] >= val_end]
        if len(fit) >= 200 and len(valid) >= 100 and len(audit) >= 100:
            codes = sorted(fit[0]["baseline"])
            def residual(rows):
                return np.array([sum(float(r["actual"]==k)-r["baseline"][k] for r in rows)
                                 for k in codes])
            global_res = residual(fit)
            global_bias = global_res/(len(fit)+100)
            grouped = {l:[r for r in fit if r["league"]==l] for l in sorted({r["league"] for r in fit})}
            local_res = {l:residual(rows) for l,rows in grouped.items()}
            def calibrated(r, strength):
                p = np.array([r["baseline"][k] for k in codes])
                l = r["league"]
                if l in grouped:
                    bias = (local_res[l]+100*global_bias)/(len(grouped[l])+100)
                else:
                    bias = global_bias
                q = np.maximum(1e-8,p+strength*bias)
                q /= q.sum()
                return dict(zip(codes,q))
            def cal_metrics(rows, fn):
                ps = [fn(r) for r in rows]
                ranks = [sorted(p,key=p.get,reverse=True) for p in ps]
                return {"n":len(rows),
                        "top1":float(np.mean([r["actual"]==t[0] for r,t in zip(rows,ranks)])),
                        "top2":float(np.mean([r["actual"] in t[:2] for r,t in zip(rows,ranks)])),
                        "logloss":float(np.mean([-np.log(max(1e-15,p[r["actual"]])) for r,p in zip(rows,ps)])),
                        "multiclass_brier":float(np.mean([sum((p[k]-float(r["actual"]==k))**2 for k in codes) for r,p in zip(rows,ps)]))}
            choices = (0.,.25,.5,.75,1.)
            # Zero explicitly retains unmodified baseline.
            def apply(r,s):
                return r["baseline"] if s==0 else calibrated(r,s)
            strength = min(choices,key=lambda s:cal_metrics(valid,lambda r:apply(r,s))["logloss"])
            compare = lambda rows: {"baseline":cal_metrics(rows,lambda r:r["baseline"]),
                                    "calibrated":cal_metrics(rows,lambda r:apply(r,strength))}
            summary["league_calibration_research"] = {
                "productionApproved":False,"status":"exploratory_previously_reviewed_period",
                "fitN":len(fit),"validationFrom":fit_end,"testFrom":val_end,
                "selectedStrength":strength,"leagueFitCounts":{l:len(rs) for l,rs in grouped.items()},
                "validation":compare(valid),"test":compare(audit),
                "perLeague":{l:compare(rs) for l in sorted({r["league"] for r in audit})
                             if len(rs:=[r for r in audit if r["league"]==l])>=20},
                "note":"Fresh prospective evaluation required before deployment.",
            }
    # Same chronological cohort, no tuning on the reviewed test period.
    odates = sorted({r["date"] for r in opponent_records})
    if len(odates) >= 10:
        cutoff = odates[int(len(odates)*.8)]
        audit = [r for r in opponent_records if r["date"] >= cutoff]
        def opponent_metrics(rows,name):
            ps = [r["models"][name] for r in rows]
            ranked = [sorted(p,key=p.get,reverse=True) for p in ps]
            return {"n":len(rows),
                    "top1":float(np.mean([r["actual"]==t[0] for r,t in zip(rows,ranked)])),
                    "top2":float(np.mean([r["actual"] in t[:2] for r,t in zip(rows,ranked)])),
                    "logloss":float(np.mean([-np.log(max(1e-15,p[r["actual"]])) for r,p in zip(rows,ps)]))}
        names = ("baseline","conditional","opponent")
        if len(audit)>=100:
            summary["opponent_strength_research"] = {
                "productionApproved":False,"status":"exploratory_previously_reviewed_period",
                "testFrom":cutoff,"matchedN":len(audit),
                "metrics":{name:opponent_metrics(audit,name) for name in names},
                "binary_brier":{k:{name:float(np.mean([(r["binary"][k][i]-r["outcomes"][k])**2 for r in audit]))
                                  for i,name in enumerate(names)} for k in market_keys},
                "note":"Fresh prospective evaluation required.",
            }
    # Tune only on earlier dates, keeping the reviewed final period separate.
    dates_o = sorted({r["date"] for r in opponent_blend_records})
    if len(dates_o) >= 10:
        start, end = (dates_o[int(len(dates_o)*q)] for q in (.6,.8))
        val = [r for r in opponent_blend_records if start <= r["date"] < end]
        test = [r for r in opponent_blend_records if r["date"] >= end]
        if len(val) >= 100 and len(test) >= 100:
            def evaluate_mix(rows, w):
                probs = [{k:(1-w)*r["baseline"][k]+w*r["opponent"][k] for k in r["baseline"]} for r in rows]
                ranked = [sorted(p,key=p.get,reverse=True) for p in probs]
                return {"n":len(rows),
                    "top1":float(np.mean([r["actual"]==t[0] for r,t in zip(rows,ranked)])),
                    "top2":float(np.mean([r["actual"] in t[:2] for r,t in zip(rows,ranked)])),
                    "logloss":float(np.mean([-np.log(max(1e-15,p[r["actual"]])) for r,p in zip(rows,probs)])),
                    "brier":float(np.mean([sum((p[k]-float(r["actual"]==k))**2 for k in p) for r,p in zip(rows,probs)]))}
            base = evaluate_mix(val,0.)
            candidates = [(w,evaluate_mix(val,w)) for w in (0.,.1,.2,.3,.4,.5,.6,.7,.8,.9,1.)]
            eligible = [(w,m) for w,m in candidates if m["top1"]>=base["top1"] and m["top2"]>=base["top2"] and m["brier"]<=base["brier"]]
            chosen = min(eligible,key=lambda x:x[1]["logloss"])[0]
            before, after = evaluate_mix(test,0.), evaluate_mix(test,chosen)
            summary["opponent_weight_audit"] = {"productionApproved":False,"validationFrom":start,"testFrom":end,
                "selectedWeight":chosen,"validation":dict(baseline=base,selected=evaluate_mix(val,chosen)),
                "test":dict(baseline=before,selected=after),
                "historicalGatePassed":bool(chosen>0 and after["top1"]>=before["top1"] and after["top2"]>=before["top2"] and after["logloss"]<before["logloss"] and after["brier"]<=before["brier"]),
                "note":"Previously reviewed holdout; independent prospective evidence required."}
    summary["sample_records"] = records[:5]  # for inspection
    return summary


if __name__ == "__main__":
    result = run_backtest(leagues=["E0", "E1", "SP1", "I1", "D1", "F1", "N1", "P1", "T1"], min_history=100, sample_every=1)
    import json
    print(json.dumps({k: v for k, v in result.items() if k != "sample_records"}, indent=2, default=str))
    print(f"\nEvaluated {result['n_matches_evaluated']} matches")
    print(f"Top-1 accuracy: {result.get('top1_accuracy')}")
    print(f"Top-2 coverage: {result.get('top2_coverage')}")
