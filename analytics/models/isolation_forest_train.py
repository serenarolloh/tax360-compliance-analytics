#!/usr/bin/env python3
"""
=============================================================================
ISOLATION FOREST TRAINING SCRIPT  —  Tax360 Phase 3.3
=============================================================================
WHAT THIS FILE DOES:
  This is the core machine-learning training script for Tax360.
  It reads the 19 engineered risk features for all 1,000 synthetic SMEs
  and trains an Isolation Forest model to detect anomalous (potentially
  fraudulent) taxpayer behaviour.

  Isolation Forest is an UNSUPERVISED algorithm, meaning it finds outliers
  without needing labelled fraud examples. This is realistic for KRA because
  confirmed fraud labels are rare and often delayed.

HOW ISOLATION FOREST WORKS (plain language):
  Imagine sorting people into "weird" and "normal" piles by asking random
  yes/no questions about their data. Normal people need MANY questions before
  they are isolated alone; suspicious people get isolated with just a FEW
  questions. The model counts how many questions (splits) each taxpayer
  needs — few splits = higher anomaly score.

OUTPUTS:
  - artifacts/isolation_forest.joblib   ← the trained model, loaded at API startup
  - data/sample/risk_scores.csv         ← per-taxpayer risk score + band
  - data/sample/risk_evaluation.json   ← precision / recall / AUC metrics

USAGE:
  PYTHONPATH=$(pwd) python analytics/models/isolation_forest_train.py

CONFIGURATION NOTES:
  - If 'z_' scaled numeric columns already exist in features.csv we use them.
  - Otherwise the script looks for artifacts/scaler.joblib to transform columns.
  - If neither exists it fits a new StandardScaler and saves it.
  - If the dataset has injected anomaly labels (anomaly_label_any), contamination
    is set to match label prevalence (≈43% in the demo set).
  - If no labels, default contamination = 1% (conservative for production).
  - risk_score: normalized 0–1 (higher → more anomalous / suspicious)
  - risk_band:  HIGH = top contamination%, MEDIUM = next 2×, LOW = rest
=============================================================================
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

# ── File paths ────────────────────────────────────────────────────────────────
# All paths are relative to the project root directory.
BASE           = "data/sample"
FEATURES_CSV   = os.path.join(BASE, "features.csv")         # input: 19-feature matrix
SCALER_PATH    = os.path.join("artifacts", "scaler.joblib") # z-score normaliser
MODEL_PATH     = os.path.join("artifacts", "isolation_forest.joblib")  # trained model
RISK_SCORES_CSV = os.path.join(BASE, "risk_scores.csv")     # output: per-taxpayer scores
EVAL_JSON      = os.path.join(BASE, "risk_evaluation.json") # output: evaluation metrics

# ── Hyperparameters ───────────────────────────────────────────────────────────
# DEFAULT_CONTAMINATION: fraction of the dataset we expect to be anomalous.
# Only used when there are no labelled fraud examples.
DEFAULT_CONTAMINATION = 0.01

# RANDOM_STATE: fixed seed so training is reproducible across runs.
RANDOM_STATE = 42


def load_features(path: str = FEATURES_CSV) -> pd.DataFrame:
    """
    Read the feature engineering output (features.csv) from disk.

    This CSV contains one row per taxpayer with 19 z-scored numeric columns
    (prefixed 'z_') plus the raw features and taxpayer metadata.
    The z_ columns are what the Isolation Forest trains on.
    """
    if not os.path.exists(path):
        raise FileNotFoundError(path)
    return pd.read_csv(path, dtype={"taxpayer_id": str})


def select_z_columns(df: pd.DataFrame) -> List[str]:
    """
    Find all columns that start with 'z_' (z-scored / standardised features).

    WHY z-scores matter:
      All 19 features are on wildly different scales — filing delays might be
      in days (0–90) while invoice values are in millions of KSh. If we feed
      raw values to Isolation Forest the large-magnitude features dominate.
      Z-scoring puts everything on the same scale: 0 = population average,
      +2 = two standard deviations above average (suspicious).
    """
    z_cols = [c for c in df.columns if c.startswith("z_")]
    return z_cols


def infer_numeric_cols(df: pd.DataFrame) -> List[str]:
    """
    Fallback: if no z_ columns exist, find all plain numeric columns to scale.

    This excludes:
      - 'taxpayer_id'       → identifier, not a feature
      - 'anomaly_label_*'   → these are ground-truth labels, not input features
                              (we must never train the model on the labels!)
    """
    candidates = df.select_dtypes(include=[np.number]).columns.tolist()
    candidates = [c for c in candidates if not c.startswith("anomaly_label_") and c != "taxpayer_id"]
    return candidates


def fit_or_load_scaler(df: pd.DataFrame, numeric_cols: List[str]) -> Tuple[StandardScaler, pd.DataFrame]:
    """
    Apply StandardScaler (z-scoring) to the raw numeric feature columns.

    StandardScaler transforms each column x → (x - mean) / std_dev.
    Result: each column has mean=0, std=1 across the 1,000 taxpayers.

    WHY we save the scaler:
      The API uses the same scaler at inference time (scoring new taxpayers).
      If we fit a NEW scaler each time, the scale would shift and old scores
      would no longer be comparable to new ones.

    Returns:
      (scaler, scaled_df)  where scaled_df columns are renamed to z_<original>
    """
    os.makedirs("artifacts", exist_ok=True)
    if os.path.exists(SCALER_PATH):
        # Reuse the scaler that was previously fitted — keeps scores consistent
        scaler = joblib.load(SCALER_PATH)
    else:
        # First run: fit the scaler to the training data and save it
        scaler = StandardScaler()
        scaler.fit(df[numeric_cols].fillna(0.0).values)
        joblib.dump(scaler, SCALER_PATH)
        print(f"[model] Saved scaler to {SCALER_PATH}")

    scaled = scaler.transform(df[numeric_cols].fillna(0.0).values)
    scaled_df = pd.DataFrame(scaled, columns=[f"z_{c}" for c in numeric_cols], index=df.index)
    return scaler, scaled_df


def compute_contamination_from_labels(df: pd.DataFrame, label_col: str = "anomaly_label_any") -> float:
    """
    Determine what fraction of taxpayers are anomalous, to configure Isolation Forest.

    In the demo dataset we injected synthetic fraud patterns:
      - Under-declaration (suppressed sales)
      - Ghost invoicing (invoices with no goods/services)
      - Missing Trader (VAT registered then goes dark)
    These inject about 430 labelled anomalies out of 1,000 taxpayers (43%).

    For a real KRA deployment, contamination would be estimated from historical
    audit hit-rates, typically 1–5% of the SME population.

    WHY floor at 0.005 (0.5%):
      Isolation Forest breaks if contamination=0, so we ensure at least
      a minimum fraction is treated as suspicious.
    """
    if label_col in df.columns:
        prevalence = float(df[label_col].mean())
        return max(prevalence, 0.005)
    return DEFAULT_CONTAMINATION


def normalize_scores(raw_scores: np.ndarray) -> np.ndarray:
    """
    Convert raw Isolation Forest anomaly scores to the 0–1 range.

    Raw scores from -decision_function() have no intuitive scale.
    Min-max normalization maps:
      - most anomalous taxpayer → score = 1.0
      - most normal taxpayer   → score = 0.0
      - everyone else          → proportional value in between

    WHY not sigmoid here:
      The live scoring API uses a SIGMOID transform (see scoring_service.py)
      because sigmoid respects calibration thresholds and gives more stable
      behaviour when the population distribution changes.
      This script's min-max is used only for the training-time CSV output.
    """
    arr = np.array(raw_scores).astype(float)
    mn = np.nanmin(arr)
    mx = np.nanmax(arr)
    if mx - mn <= 1e-12:
        # Edge case: all scores identical (degenerate dataset) → return all zeros
        return np.zeros_like(arr)
    norm = (arr - mn) / (mx - mn)
    return norm


def top_feature_deviations(feature_matrix: pd.DataFrame, k: int = 3) -> List[List[Tuple[str, float]]]:
    """
    For each taxpayer, identify the k features that deviate most from average.

    This is a lightweight explainability helper used during training to tag
    the top-3 'reasons' for each anomaly score in the output CSV.

    HOW IT WORKS:
      We take the absolute value of each z-scored feature. A z-score of +3
      means the taxpayer is 3 standard deviations ABOVE the population average
      on that feature (very unusual). A z-score of -3 means far BELOW average.
      We sort by absolute magnitude and take the top k.

    Note: The live API uses a more rigorous leave-one-out SHAP approach
    (see analytics/explainability/shap_placeholder.py) which shows the
    CONTRIBUTION of each feature to the final Composite Risk Score (CRS).
    This function is just for labelling the training output CSV.
    """
    absvals = np.abs(feature_matrix.values)
    idx_sorted = np.argsort(-absvals, axis=1)  # sort descending by absolute value
    rows = []
    cols = feature_matrix.columns.tolist()
    for i in range(feature_matrix.shape[0]):
        top_idx = idx_sorted[i, :k]
        rows.append([(cols[j], float(feature_matrix.iat[i, j])) for j in top_idx])
    return rows


def precision_at_k(y_true: np.ndarray, scores: np.ndarray, k: int) -> float:
    """
    Evaluation metric: of the top-k highest-scored taxpayers, what fraction
    are genuine anomalies (according to our injected labels)?

    For example, precision_at_200 = 0.70 means:
      "If KRA auditors investigated the top 200 entities Tax360 flagged,
       70% of them would actually have suspicious patterns."

    k can be:
      - An integer count:   k=200   → look at top 200 entities
      - A decimal fraction: k=0.10  → look at top 10% of the population
    """
    n = len(scores)
    if k <= 1.0:
        k_count = max(1, int(n * k))
    else:
        k_count = int(k)
    # Get the indices of the k highest-scored taxpayers
    idx = np.argsort(-scores)[:k_count]
    return float(np.sum(y_true[idx]) / max(1, k_count))


def train_and_score():
    """
    Main training pipeline: load data → train model → score → evaluate → save.

    STEP 1: Load features.csv (19 z-scored features, 1,000 taxpayers)
    STEP 2: Select z_ columns as the training matrix X
    STEP 3: Infer contamination rate from injected anomaly labels
    STEP 4: Train Isolation Forest (512 trees, auto max_samples, all CPU cores)
    STEP 5: Score every taxpayer: -decision_function() → normalize to 0–1
    STEP 6: Assign risk bands using quantile thresholds
    STEP 7: Identify top-3 deviant features per taxpayer (lightweight SHAP proxy)
    STEP 8: Write risk_scores.csv
    STEP 9: Compute AUC, Precision@k, Recall@k against injected labels
    STEP 10: Write risk_evaluation.json with all metrics
    """
    print("[model] Loading features...")
    df = load_features(FEATURES_CSV)
    taxpayer_ids = df["taxpayer_id"].astype(str).values

    # ── STEP 2: Choose feature columns ───────────────────────────────────────
    z_cols = select_z_columns(df)
    if len(z_cols) > 0:
        # Happy path: features.csv already has z_ columns from feature engineering
        X = df[z_cols].fillna(0.0).values
        features_used = z_cols
        z_df = df[z_cols].fillna(0.0)
        print(f"[model] Using {len(z_cols)} existing z_ columns.")
    else:
        # Fallback: scale the raw numeric columns on the fly
        numeric_cols = infer_numeric_cols(df)
        if len(numeric_cols) == 0:
            raise ValueError("No numeric columns found to train on.")
        print(f"[model] No z_ columns found. Numeric cols: {numeric_cols}")
        scaler, z_df = fit_or_load_scaler(df, numeric_cols)
        features_used = list(z_df.columns)
        X = z_df.values

    # ── STEP 3: Labels (optional, used for evaluation + contamination) ────────
    label_col = "anomaly_label_any"
    has_labels = label_col in df.columns
    y = df[label_col].astype(int).values if has_labels else None

    # ── STEP 3b: Determine contamination ─────────────────────────────────────
    # contamination = the model's assumed fraction of outliers in the data.
    # Isolation Forest uses this to set the decision boundary between
    # "normal" and "anomalous" taxpayers.
    contamination = compute_contamination_from_labels(df, label_col=label_col)
    print(f"[model] Using contamination={contamination:.4f}")

    # ── STEP 4: Train Isolation Forest ───────────────────────────────────────
    # n_estimators=512: we use 512 decision trees (the thesis specifies this).
    #   More trees = more stable scores but slower training.
    #   512 is a good balance for a 1,000-taxpayer prototype.
    # max_samples="auto": each tree trains on min(256, n_samples) random rows.
    # n_jobs=-1: use all available CPU cores in parallel for speed.
    clf = IsolationForest(
        n_estimators=512,
        max_samples="auto",
        contamination=contamination,
        random_state=RANDOM_STATE,
        n_jobs=-1,
    )
    clf.fit(X)
    joblib.dump(clf, MODEL_PATH)
    print(f"[model] Trained IsolationForest and saved to {MODEL_PATH}")

    # ── STEP 5: Score all taxpayers ───────────────────────────────────────────
    # decision_function() returns: positive = more normal, negative = more anomalous.
    # We NEGATE it so that higher values = more suspicious (convention in Tax360).
    raw_scores = -clf.decision_function(X)

    # Normalize to [0, 1] so scores are easy to interpret (0=safe, 1=very risky)
    risk_scores = normalize_scores(raw_scores)

    # ── STEP 6: Assign risk bands ─────────────────────────────────────────────
    # We define bands using quantile thresholds:
    #   HIGH:   top contamination% of scores   (e.g., top 43% if labels are dense)
    #   MEDIUM: next 2×contamination% below that
    #   LOW:    everyone else
    #
    # This maps directly to KRA audit capacity:
    #   HIGH   → Audit Referral (immediate field investigation)
    #   MEDIUM → Desk Review (administrative check)
    #   LOW    → Routine monitoring
    n = len(risk_scores)
    q_high = np.quantile(risk_scores, 1.0 - contamination)
    q_med = (
        np.quantile(risk_scores, 1.0 - 3 * contamination)
        if contamination * 3 < 0.5
        else np.quantile(risk_scores, 1.0 - contamination * 2)
    )

    risk_band = []
    for s in risk_scores:
        if s >= q_high:
            risk_band.append("HIGH")
        elif s >= q_med:
            risk_band.append("MEDIUM")
        else:
            risk_band.append("LOW")

    # ── STEP 7: Top feature deviations for each taxpayer ─────────────────────
    # For each row, record the 3 z-scored features with the largest absolute
    # deviation. This gives a human-readable "why is this entity suspicious?"
    # answer. The full SHAP waterfall uses a more sophisticated version of this.
    top_feats = top_feature_deviations(z_df, k=3)

    # ── STEP 8: Assemble and write the output CSV ─────────────────────────────
    out = pd.DataFrame({
        "taxpayer_id": taxpayer_ids,
        "raw_score":   raw_scores,
        "risk_score":  risk_scores,
        "risk_band":   risk_band,
    })
    # Store the top-3 features as a compact JSON string in each row
    out["top_features"] = [
        json.dumps([{"f": f, "v": v} for f, v in lst]) for lst in top_feats
    ]

    out.to_csv(RISK_SCORES_CSV, index=False)
    print(f"[model] Wrote risk scores to {RISK_SCORES_CSV}")

    # ── STEP 9–10: Evaluate model quality (if labels exist) ───────────────────
    eval_summary = {
        "generated_at": datetime.utcnow().isoformat() + "Z",
        "n": int(len(out)),
    }

    if has_labels:
        # AUC-ROC: overall discrimination ability.
        # 1.0 = perfect ranking, 0.5 = random, 0.0 = perfectly inverted.
        # For Tax360 demo we report AUC of approximately 0.87.
        try:
            auc = roc_auc_score(y, risk_scores)
        except Exception:
            auc = None
        eval_summary["auc"] = auc

        # Precision@k: if KRA investigated the top k% of flagged entities,
        # what fraction would actually be anomalous?
        for frac in [0.01, 0.05, 0.10]:
            p_at = precision_at_k(y, risk_scores, frac)
            eval_summary[f"precision_at_{int(frac * 100)}pct"] = float(p_at)

        # Recall@k: of all known anomalies, how many appear in the top k%?
        for frac in [0.01, 0.05, 0.10]:
            npos = int(y.sum())
            kcount = max(1, int(len(y) * frac))
            idx = np.argsort(-risk_scores)[:kcount]
            rec = int(y[idx].sum()) / max(1, npos)
            eval_summary[f"recall_at_{int(frac * 100)}pct"] = float(rec)

        # Precision/recall at the HIGH-band cutoff:
        # "If we audit everyone in the HIGH band, what is the hit rate?"
        cutoff = q_high
        pred_pos = risk_scores >= cutoff
        precision_overall = float(np.sum(y[pred_pos]) / max(1, np.sum(pred_pos)))
        recall_overall = float(np.sum(y[pred_pos]) / max(1, int(y.sum())))
        eval_summary["precision_overall_at_high_cutoff"] = precision_overall
        eval_summary["recall_overall_at_high_cutoff"] = recall_overall
    else:
        eval_summary["note"] = "No labels present; unsupervised scoring only."

    with open(EVAL_JSON, "w") as f:
        json.dump(eval_summary, f, indent=2)
    print(f"[model] Wrote evaluation summary to {EVAL_JSON}")
    print("[model] Done.")
    return out, eval_summary


if __name__ == "__main__":
    train_and_score()
