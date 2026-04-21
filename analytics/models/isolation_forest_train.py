#!/usr/bin/env python3
"""
Train & score IsolationForest risk model for Tax360 (Phase 3.3).

Outputs:
 - artifacts/isolation_forest.joblib
 - data/sample/risk_scores.csv
 - data/sample/risk_evaluation.json

Usage:
  PYTHONPATH=$(pwd) python analytics/models/isolation_forest_train.py

Notes:
 - If 'z_' scaled numeric columns exist in features.csv we use them.
 - Else the script looks for artifacts/scaler.joblib to transform numeric columns.
 - If neither exists, it fits a StandardScaler to numeric cols and uses those (and saves scaler).
 - If labels (anomaly_label_any) exist, contamination is set to max(label_prevalence, 0.01).
 - If no labels, default contamination = 0.01.
 - risk_score: normalized anomaly score (0..1), higher -> more anomalous
 - risk_band: HIGH (top contamination fraction), MEDIUM (next 2*contamination), LOW otherwise
"""

from __future__ import annotations
import os, json
from typing import List, Tuple, Optional
import numpy as np
import pandas as pd
from datetime import datetime
import joblib

from sklearn.ensemble import IsolationForest
from sklearn.preprocessing import StandardScaler
from sklearn.metrics import roc_auc_score, precision_recall_curve, precision_score, recall_score

BASE = "data/sample"
FEATURES_CSV = os.path.join(BASE, "features.csv")
SCALER_PATH = os.path.join("artifacts", "scaler.joblib")
MODEL_PATH = os.path.join("artifacts", "isolation_forest.joblib")
RISK_SCORES_CSV = os.path.join(BASE, "risk_scores.csv")
EVAL_JSON = os.path.join(BASE, "risk_evaluation.json")

DEFAULT_CONTAMINATION = 0.01
RANDOM_STATE = 42

def load_features(path: str = FEATURES_CSV) -> pd.DataFrame:
    if not os.path.exists(path):
        raise FileNotFoundError(path)
    return pd.read_csv(path, dtype={"taxpayer_id": str})

def select_z_columns(df: pd.DataFrame) -> List[str]:
    z_cols = [c for c in df.columns if c.startswith("z_")]
    return z_cols

def infer_numeric_cols(df: pd.DataFrame) -> List[str]:
    # fallback to numeric columns excluding id and label columns
    candidates = df.select_dtypes(include=[np.number]).columns.tolist()
    # remove label columns and z_ columns because they may be included anyway
    candidates = [c for c in candidates if not c.startswith("anomaly_label_") and c != "taxpayer_id"]
    return candidates

def fit_or_load_scaler(df: pd.DataFrame, numeric_cols: List[str]) -> Tuple[StandardScaler, pd.DataFrame]:
    """
    Returns (scaler, transformed_df_numeric). If artifacts/scaler.joblib exists, load and use it.
    Otherwise fit new scaler on df[numeric_cols], save to artifacts/.
    """
    os.makedirs("artifacts", exist_ok=True)
    if os.path.exists(SCALER_PATH):
        scaler = joblib.load(SCALER_PATH)
    else:
        scaler = StandardScaler()
        scaler.fit(df[numeric_cols].fillna(0.0).values)
        joblib.dump(scaler, SCALER_PATH)
        print(f"[model] Saved scaler to {SCALER_PATH}")
    scaled = scaler.transform(df[numeric_cols].fillna(0.0).values)
    scaled_df = pd.DataFrame(scaled, columns=[f"z_{c}" for c in numeric_cols], index=df.index)
    return scaler, scaled_df

def compute_contamination_from_labels(df: pd.DataFrame, label_col: str = "anomaly_label_any") -> float:
    if label_col in df.columns:
        prevalence = float(df[label_col].mean())
        # avoid zero or extremely small values; use at least 0.005
        return max(prevalence, 0.005)
    return DEFAULT_CONTAMINATION

def normalize_scores(raw_scores: np.ndarray) -> np.ndarray:
    """Map raw anomaly scores to 0..1 where higher means more anomalous.
    raw_scores assumed larger -> more anomalous. We'll min-max scale.
    """
    # safety
    arr = np.array(raw_scores).astype(float)
    # min-max to [0,1]
    mn = np.nanmin(arr)
    mx = np.nanmax(arr)
    if mx - mn <= 1e-12:
        return np.zeros_like(arr)
    norm = (arr - mn) / (mx - mn)
    return norm

def top_feature_deviations(feature_matrix: pd.DataFrame, k: int = 3) -> List[List[Tuple[str,float]]]:
    """
    For each row, pick top-k features by absolute value (largest deviation from 0),
    returning list of lists of (feature_name, value).
    Input: feature_matrix should be z-scored numeric frame (columns are z_*)
    """
    absvals = np.abs(feature_matrix.values)
    idx_sorted = np.argsort(-absvals, axis=1)  # descending
    rows = []
    cols = feature_matrix.columns.tolist()
    for i in range(feature_matrix.shape[0]):
        top_idx = idx_sorted[i, :k]
        rows.append([(cols[j], float(feature_matrix.iat[i,j])) for j in top_idx])
    return rows

def precision_at_k(y_true: np.ndarray, scores: np.ndarray, k: int) -> float:
    """Precision among top-k highest scored items. k may be integer count or fraction (0..1)."""
    n = len(scores)
    if k <= 1.0:
        k_count = max(1, int(n * k))
    else:
        k_count = int(k)
    idx = np.argsort(-scores)[:k_count]
    return float(np.sum(y_true[idx]) / max(1, k_count))

def train_and_score():
    print("[model] Loading features...")
    df = load_features(FEATURES_CSV)
    taxpayer_ids = df["taxpayer_id"].astype(str).values

    # choose input columns: prefer z_ columns
    z_cols = select_z_columns(df)
    if len(z_cols) > 0:
        X = df[z_cols].fillna(0.0).values
        features_used = z_cols
        z_df = df[z_cols].fillna(0.0)
        print(f"[model] Using {len(z_cols)} existing z_ columns.")
    else:
        # fallback: find numeric_columns and scale them
        numeric_cols = infer_numeric_cols(df)
        if len(numeric_cols) == 0:
            raise ValueError("No numeric columns found to train on.")
        print(f"[model] No z_ columns found. Numeric cols: {numeric_cols}")
        scaler, z_df = fit_or_load_scaler(df, numeric_cols)
        features_used = list(z_df.columns)
        X = z_df.values

    # labels (optional)
    label_col = "anomaly_label_any"
    has_labels = label_col in df.columns
    y = df[label_col].astype(int).values if has_labels else None

    # determine contamination
    contamination = compute_contamination_from_labels(df, label_col=label_col)
    print(f"[model] Using contamination={contamination:.4f}")

    # train Isolation Forest
    clf = IsolationForest(n_estimators=512, max_samples="auto", contamination=contamination, random_state=RANDOM_STATE, n_jobs=-1)
    clf.fit(X)
    joblib.dump(clf, MODEL_PATH)
    print(f"[model] Trained IsolationForest and saved to {MODEL_PATH}")

    # scoring: decision_function (higher -> more normal). We'll invert it to make higher->more anomalous.
    # use -decision_function so larger means more anomalous
    raw_scores = -clf.decision_function(X)
    # normalize
    risk_scores = normalize_scores(raw_scores)

    # risk band: top contamination fraction -> HIGH; next 2*contamination -> MEDIUM; else LOW
    n = len(risk_scores)
    # compute thresholds as quantiles
    q_high = np.quantile(risk_scores, 1.0 - contamination)
    q_med = np.quantile(risk_scores, 1.0 - 3 * contamination) if contamination * 3 < 0.5 else np.quantile(risk_scores, 1.0 - contamination*2)
    risk_band = []
    for s in risk_scores:
        if s >= q_high:
            risk_band.append("HIGH")
        elif s >= q_med:
            risk_band.append("MEDIUM")
        else:
            risk_band.append("LOW")

    # top feature deviations for explainability
    top_feats = top_feature_deviations(z_df, k=3)  # list of lists

    # assemble output DataFrame
    out = pd.DataFrame({
        "taxpayer_id": taxpayer_ids,
        "raw_score": raw_scores,
        "risk_score": risk_scores,
        "risk_band": risk_band
    })
    # add top features as JSON-ish string
    out["top_features"] = [json.dumps([{"f": f, "v": v} for f, v in lst]) for lst in top_feats]

    # write CSV
    out.to_csv(RISK_SCORES_CSV, index=False)
    print(f"[model] Wrote risk scores to {RISK_SCORES_CSV}")

    # evaluation (if labels present)
    eval_summary = {"generated_at": datetime.utcnow().isoformat() + "Z", "n": int(len(out))}
    if has_labels:
        # AUC
        try:
            auc = roc_auc_score(y, risk_scores)
        except Exception:
            auc = None
        eval_summary["auc"] = auc
        # Precision@k for top 1%, 5%, 10%
        for frac in [0.01, 0.05, 0.10]:
            p_at = precision_at_k(y, risk_scores, frac)
            eval_summary[f"precision_at_{int(frac*100)}pct"] = float(p_at)
        # recall @ same points
        for frac in [0.01, 0.05, 0.10]:
            # recall for top-k: compute how many true positives in top-k divided by total positives
            npos = int(y.sum())
            kcount = max(1, int(len(y) * frac))
            idx = np.argsort(-risk_scores)[:kcount]
            rec = int(y[idx].sum()) / max(1, npos)
            eval_summary[f"recall_at_{int(frac*100)}pct"] = float(rec)
        # overall precision/recall using contamination threshold as cutoff
        cutoff = q_high
        pred_pos = risk_scores >= cutoff
        precision_overall = float(np.sum(y[pred_pos]) / max(1, np.sum(pred_pos)))
        recall_overall = float(np.sum(y[pred_pos]) / max(1, int(y.sum())))
        eval_summary["precision_overall_at_high_cutoff"] = precision_overall
        eval_summary["recall_overall_at_high_cutoff"] = recall_overall
    else:
        eval_summary["note"] = "No labels present; unsupervised scoring only."

    # save evaluation JSON
    with open(EVAL_JSON, "w") as f:
        json.dump(eval_summary, f, indent=2)
    print(f"[model] Wrote evaluation summary to {EVAL_JSON}")
    print("[model] Done.")
    return out, eval_summary

if __name__ == "__main__":
    train_and_score()
