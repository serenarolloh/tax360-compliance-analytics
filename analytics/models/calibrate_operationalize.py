#!/usr/bin/env python3
"""
Calibrate ML risk scores into operational audit queues (Phase 3.4).

Outputs:
 - data/sample/final_risk_scores.csv    (taxpayer_id, ml_score, rule_score, final_score, risk_band, explainer_json)
 - data/policies/risk_policy.json       (if not existing, created with defaults)
 - data/sample/final_risk_evaluation.json
 - artifacts/operational_calibration.json (metadata)

How to run:
  PYTHONPATH=$(pwd) python analytics/models/calibrate_operationalize.py

Notes:
 - Expects these inputs:
    - data/sample/risk_scores.csv  (from IsolationForest train)
    - data/sample/features.csv
 - If labels exist (anomaly_label_any), the script will compute precision/recall at exact counts.
 - Policy (counts) drives band assignment (HIGH = top N_high cases, etc).
"""

from __future__ import annotations
import os
import json
from typing import Dict, Any, List, Tuple
import pandas as pd
import numpy as np
from datetime import datetime
import math

BASE = "data/sample"
POLICY_DIR = "data/policies"
POLICY_PATH = os.path.join(POLICY_DIR, "risk_policy.json")
RISK_SCORES_CSV = os.path.join(BASE, "risk_scores.csv")
FEATURES_CSV = os.path.join(BASE, "features.csv")

OUT_FINAL = os.path.join(BASE, "final_risk_scores.csv")
OUT_EVAL = os.path.join(BASE, "final_risk_evaluation.json")
ARTIFACT_META = os.path.join("artifacts", "operational_calibration.json")

# Default policy (capacity-driven)
DEFAULT_POLICY = {
    "generated_at": None,
    "policy_name": "default_capacity_policy",
    "high_risk_count": 200,      # number of FULL audits
    "medium_risk_count": 800,    # number of desk reviews (after high)
    "ml_weight": 0.6,            # weight for ML score
    "rule_weight": 0.4,          # weight for rule score
    "rule_definitions": {
        "missing_return_1_plus": 0.30,
        "missing_return_2_plus": 0.50,
        "filing_missing": 0.40,
        "payment_unpaid": 0.25,
        "payment_partial": 0.10,
        "invoice_vs_declared_ratio_1.5": 0.30,
        "invoice_vs_declared_ratio_3.0": 0.50
    },
    "explain_top_k_features": 3
}


def ensure_policy():
    os.makedirs(POLICY_DIR, exist_ok=True)
    if not os.path.exists(POLICY_PATH):
        policy = DEFAULT_POLICY.copy()
        policy["generated_at"] = datetime.utcnow().isoformat() + "Z"
        with open(POLICY_PATH, "w") as f:
            json.dump(policy, f, indent=2)
        print(f"[policy] Wrote default policy to {POLICY_PATH}")
    else:
        print(f"[policy] Using existing policy at {POLICY_PATH}")
    with open(POLICY_PATH, "r") as f:
        return json.load(f)


def safe_load_csv(path: str) -> pd.DataFrame:
    if not os.path.exists(path):
        raise FileNotFoundError(path)
    return pd.read_csv(path, dtype={"taxpayer_id": str})


def compute_rule_score(row: pd.Series, policy: Dict[str, Any]) -> Tuple[float, List[str]]:
    """
    Rule scoring: deterministic contributions with reasons list.
    Returns raw rule score (un-normalized) and list of driver strings.
    We'll normalize later by dividing by sum of max possible contributions.
    """
    contributions = []
    reasons = []
    rd = policy.get("rule_definitions", {})

    # missing returns
    mr = int(row.get("missing_return_count", 0))
    if mr >= 2:
        contributions.append(rd.get("missing_return_2_plus", 0.0))
        reasons.append(f"missing_return_count>=2 (+{rd.get('missing_return_2_plus')})")
    elif mr == 1:
        contributions.append(rd.get("missing_return_1_plus", 0.0))
        reasons.append(f"missing_return_count==1 (+{rd.get('missing_return_1_plus')})")

    filing = str(row.get("filing_status", "")).upper()
    if filing == "MISSING":
        contributions.append(rd.get("filing_missing", 0.0))
        reasons.append(f"filing_status=MISSING (+{rd.get('filing_missing')})")

    payment = str(row.get("payment_status", "")).upper()
    if payment == "UNPAID":
        contributions.append(rd.get("payment_unpaid", 0.0))
        reasons.append(f"payment_status=UNPAID (+{rd.get('payment_unpaid')})")
    elif payment == "PARTIAL":
        contributions.append(rd.get("payment_partial", 0.0))
        reasons.append(f"payment_status=PARTIAL (+{rd.get('payment_partial')})")

    # invoice vs declared ratio
    ratio = float(row.get("invoice_to_declared_sales_ratio", 0.0))
    if ratio >= 3.0:
        contributions.append(rd.get("invoice_vs_declared_ratio_3.0", 0.0))
        reasons.append(f"invoice_to_declared_sales_ratio>={3.0} (+{rd.get('invoice_vs_declared_ratio_3.0')})")
    elif ratio >= 1.5:
        contributions.append(rd.get("invoice_vs_declared_ratio_1.5", 0.0))
        reasons.append(f"invoice_to_declared_sales_ratio>={1.5} (+{rd.get('invoice_vs_declared_ratio_1.5')})")

    raw = float(sum(contributions))
    return raw, reasons


def normalize_rule_score(raw_score: float, policy: Dict[str, Any]) -> float:
    # max possible = sum of all rule def contributions (conservative upper bound)
    rd = policy.get("rule_definitions", {})
    max_possible = sum([float(v) for v in rd.values() if isinstance(v, (int, float))])
    if max_possible <= 0:
        return 0.0
    return min(1.0, raw_score / max_possible)


def combine_scores(ml_score: float, rule_score: float, policy: Dict[str, Any]) -> float:
    w_ml = float(policy.get("ml_weight", 0.6))
    w_rule = float(policy.get("rule_weight", 0.4))
    return float(w_ml * ml_score + w_rule * rule_score)


def assign_bands_by_counts(df: pd.DataFrame, policy: Dict[str, Any]) -> pd.DataFrame:
    """
    Assign bands deterministically by rank using counts in policy.
    Expects df to have 'final_score' column.
    """
    N = len(df)
    high_n = min(int(policy.get("high_risk_count", 200)), N)
    med_n = min(int(policy.get("medium_risk_count", 800)), max(0, N - high_n))

    # sort descending
    df = df.sort_values("final_score", ascending=False).reset_index(drop=True)
    df["rank"] = df.index + 1
    df["risk_band"] = "LOW"
    if high_n > 0:
        df.loc[df.index < high_n, "risk_band"] = "HIGH"
    if med_n > 0:
        df.loc[(df.index >= high_n) & (df.index < (high_n + med_n)), "risk_band"] = "MEDIUM"
    return df


def explain_for_row(row: pd.Series, top_features_field: str = "top_features", k: int = 3) -> Dict[str, Any]:
    """
    Build an explainability payload:
     - rule_reasons: list from compute_rule_score
     - ml_drivers: parse top_features JSON (list of dicts with f and v)
    """
    ml_drivers = []
    try:
        if top_features_field in row and pd.notna(row[top_features_field]):
            ml_list = json.loads(row[top_features_field])
            # take top k by abs value if present
            ml_drivers = ml_list[:k]
    except Exception:
        ml_drivers = []

    # include prominent rule reasons precomputed on row if present
    rule_reasons = row.get("_rule_reasons", []) if "_rule_reasons" in row else []
    return {
        "rule_reasons": rule_reasons,
        "ml_drivers": ml_drivers
    }


def precision_recall_at_counts(y_true: np.ndarray, scores: np.ndarray, counts: List[int]) -> Dict[str, Any]:
    """
    Compute precision and recall at exact top-k counts.
    """
    out = {}
    n = len(scores)
    order = np.argsort(-scores)
    total_positives = int(np.sum(y_true))
    for k in counts:
        k = min(max(1, int(k)), n)
        top_idx = order[:k]
        tp = int(np.sum(y_true[top_idx]))
        precision = float(tp) / float(k)
        recall = float(tp) / max(1, total_positives)
        out[f"precision_at_{k}"] = precision
        out[f"recall_at_{k}"] = recall
    return out


def main():
    os.makedirs("artifacts", exist_ok=True)
    policy = ensure_policy()

    # load data
    risk_df = safe_load_csv(RISK_SCORES_CSV)
    features_df = safe_load_csv(FEATURES_CSV)

    # merge on taxpayer_id (risk_df should have taxpayer_id)
    df = pd.merge(risk_df, features_df, on="taxpayer_id", how="left", suffixes=("_ml", "_feat"))
    print(f"[calibrate] Merged; rows={len(df)}")

    # compute deterministic rule score per row
    raw_rules = []
    rule_reasons_list = []
    for _, r in df.iterrows():
        raw, reasons = compute_rule_score(r, policy)
        raw_rules.append(raw)
        rule_reasons_list.append(reasons)
    df["_rule_raw"] = raw_rules
    df["_rule_reasons"] = rule_reasons_list
    df["rule_score"] = df["_rule_raw"].apply(lambda x: normalize_rule_score(x, policy))

    # combine
    df["ml_score"] = df["risk_score"].astype(float)  # from model
    df["final_score"] = df.apply(lambda r: combine_scores(r["ml_score"], r["rule_score"], policy), axis=1)

    # assign bands by counts
    df = assign_bands_by_counts(df, policy)

    # construct explainers and output fields
    explains = []
    for _, r in df.iterrows():
        expl = explain_for_row(r, top_features_field="top_features", k=policy.get("explain_top_k_features", 3))
        explains.append(json.dumps(expl))
    df["explainer"] = explains

    # write final CSV
    out_df = df[[
        "taxpayer_id", "ml_score", "rule_score", "final_score", "risk_band", "rank", "explainer"
    ]]
    out_df.to_csv(OUT_FINAL, index=False)
    print(f"[calibrate] Wrote final risk scores to {OUT_FINAL}")

    # evaluation if labels exist
    label_col = "anomaly_label_any"
    eval_summary = {
        "generated_at": datetime.utcnow().isoformat() + "Z",
        "n": int(len(df)),
        "policy": policy
    }

    if label_col in df.columns:
        y = df[label_col].astype(int).values
        # compute metrics at counts
        high_n = min(int(policy.get("high_risk_count", 200)), len(df))
        med_n = min(int(policy.get("medium_risk_count", 800)), max(0, len(df) - high_n))
        counts = [high_n, high_n + med_n]
        perf = precision_recall_at_counts(y, df["final_score"].values, counts)
        eval_summary["operational_performance"] = perf
        # overall distribution stats
        eval_summary["labels_total"] = int(y.sum())
        # top candidates list sample (top 50)
        top50 = df.sort_values("final_score", ascending=False).head(50)[["taxpayer_id", "final_score", label_col, "rank"]]
        eval_summary["top50_sample"] = top50.to_dict(orient="records")
    else:
        eval_summary["note"] = "No labels present"

    with open(OUT_EVAL, "w") as f:
        json.dump(eval_summary, f, indent=2)
    print(f"[calibrate] Wrote evaluation summary to {OUT_EVAL}")

    # save artifact metadata
    meta = {
        "generated_at": datetime.utcnow().isoformat() + "Z",
        "input_risk_scores": RISK_SCORES_CSV,
        "features": FEATURES_CSV,
        "policy_used": policy,
        "output_final": OUT_FINAL,
        "evaluation": OUT_EVAL
    }
    with open(ARTIFACT_META, "w") as f:
        json.dump(meta, f, indent=2)
    print(f"[calibrate] Wrote artifact metadata to {ARTIFACT_META}")

    print("[calibrate] Done.")
    return 0


if __name__ == "__main__":
    main()
