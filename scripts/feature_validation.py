#!/usr/bin/env python3
"""
scripts/feature_validation.py

Phase 3.2 — Feature validation & profiling for Tax360.

Outputs (under data/sample/):
 - features_profile.html       (if profiling lib installed)
 - feature_validation.json     (summary metrics)
 - feature_correlations.csv
 - feature_outliers.csv        (top extreme rows flagged)
 - feature_label_samples.csv   (examples for each injected anomaly label)

Run:
  PYTHONPATH=$(pwd) python scripts/feature_validation.py

Requires:
  pandas, numpy, scipy, sklearn (for zscore), optionally ydata-profiling or pandas-profiling for HTML report.

This script is safe for ~10k rows; profiling will sample if dataset is large.
"""

from __future__ import annotations
import os
import json
import math
from typing import List, Dict

import pandas as pd
import numpy as np
from scipy import stats

# optional profiler
try:
    from ydata_profiling import ProfileReport as Profiler
    profiler_name = "ydata_profiling"
except Exception:
    try:
        from pandas_profiling import ProfileReport as Profiler
        profiler_name = "pandas_profiling"
    except Exception:
        Profiler = None
        profiler_name = None

BASE = "data/sample"
FEATURES_CSV = os.path.join(BASE, "features.csv")
OUT_DIR = BASE
PROFILE_HTML = os.path.join(OUT_DIR, "features_profile.html")
SUMMARY_JSON = os.path.join(OUT_DIR, "feature_validation.json")
CORR_CSV = os.path.join(OUT_DIR, "feature_correlations.csv")
OUTLIERS_CSV = os.path.join(OUT_DIR, "feature_outliers.csv")
LABEL_SAMPLES_CSV = os.path.join(OUT_DIR, "feature_label_samples.csv")

SAMPLE_FOR_PROFILE = 5000  # sample size used for profiling to limit memory use
OUTLIER_ZSCORE_THRESH = 4.0  # z-score threshold to consider a value extreme
TOP_OUTLIER_ROWS = 500  # how many top extreme rows to save

def safe_load_features(path: str) -> pd.DataFrame:
    if not os.path.exists(path):
        raise FileNotFoundError(path)
    df = pd.read_csv(path, dtype={"taxpayer_id": str})
    return df

def numeric_columns(df: pd.DataFrame) -> List[str]:
    # heuristics: exclude id and obvious categorical columns
    candidates = df.select_dtypes(include=[np.number]).columns.tolist()
    # keep numeric columns only
    return [c for c in candidates if c != "taxpayer_id"]

def compute_null_rates(df: pd.DataFrame) -> pd.Series:
    return df.isnull().mean().sort_values(ascending=False)

def compute_basic_stats(df: pd.DataFrame, numeric_cols: List[str]) -> Dict[str, Dict]:
    stats = {}
    for c in numeric_cols:
        ser = df[c].dropna().astype(float)
        if ser.size == 0:
            stats[c] = {"count": 0}
            continue
        desc = ser.describe(percentiles=[0.01, 0.05, 0.25, 0.5, 0.75, 0.95, 0.99]).to_dict()
        # add skew/kurtosis
        desc.update({
            "skew": float(ser.skew()),
            "kurtosis": float(ser.kurtosis()),
            "nan_count": int(ser.isna().sum()),
        })
        stats[c] = {k: (float(v) if isinstance(v, (np.floating, np.integer)) else v) for k, v in desc.items()}
    return stats

def flag_outliers(df: pd.DataFrame, numeric_cols: List[str], z_thresh: float = OUTLIER_ZSCORE_THRESH):
    # compute z score per numeric column (using robust behaviour)
    zscores = np.abs(stats.zscore(df[numeric_cols].fillna(0.0).values, nan_policy="omit"))
    # If only one numeric col, stats.zscore returns 1D array; normalize shape
    if zscores.ndim == 1:
        zscores = zscores.reshape(-1, 1)
    max_z = np.nanmax(zscores, axis=1)
    df_out = df.copy()
    df_out["max_numeric_zscore"] = max_z
    # flag rows exceeding threshold
    flagged = df_out[df_out["max_numeric_zscore"] >= z_thresh].sort_values("max_numeric_zscore", ascending=False)
    return flagged

def correlation_checks(df: pd.DataFrame, numeric_cols: List[str], top_k: int = 20):
    corr = df[numeric_cols].corr(method="pearson")
    # flatten high-correlation pairs (abs>0.9) excluding self
    pairs = []
    n = corr.shape[0]
    cols = corr.columns.tolist()
    for i in range(n):
        for j in range(i+1, n):
            a = cols[i]; b = cols[j]
            val = corr.iloc[i, j]
            pairs.append({"a": a, "b": b, "corr": float(val)})
    pairs = sorted(pairs, key=lambda x: -abs(x["corr"]))
    high = [p for p in pairs if abs(p["corr"]) >= 0.9]
    return corr, high[:top_k]

def label_coverage(df: pd.DataFrame):
    label_cols = [c for c in df.columns if c.startswith("anomaly_label_")]
    coverage = {}
    for c in label_cols:
        coverage[c] = {
            "count_true": int(df[c].sum()),
            "pct_true": float(df[c].mean())
        }
    return coverage, label_cols

def spot_check_anomalies(df: pd.DataFrame, label_cols: List[str], sample_n: int = 10):
    samples = []
    for c in label_cols:
        if c not in df.columns:
            continue
        subset = df[df[c] == True]
        if subset.shape[0] == 0:
            continue
        # pick top by invoice_to_declared_sales_ratio if present, else sample
        key = "invoice_to_declared_sales_ratio" if "invoice_to_declared_sales_ratio" in df.columns else None
        if key:
            subset_sorted = subset.sort_values(key, ascending=False) if hasattr(subset, "sort_values") else subset
            try:
                # show top rows by this key
                sel = subset.sort_values("invoice_to_declared_sales_ratio", ascending=False).head(sample_n)
            except Exception:
                sel = subset.head(sample_n)
        else:
            sel = subset.head(sample_n)
        samples.append((c, sel))
    return samples

def create_profile(df: pd.DataFrame, out_html: str):
    if Profiler is None:
        print("[profile] No profiling package available (ydata_profiling or pandas_profiling). Skipping HTML profile.")
        return None
    # sample for memory safety
    sample_df = df.sample(min(len(df), SAMPLE_FOR_PROFILE), random_state=42)
    profile = Profiler(sample_df, title="Tax360 Features Profile", minimal=True)
    profile.to_file(out_html)
    return out_html

def main():
    print("[validate] Loading features:", FEATURES_CSV)
    df = safe_load_features(FEATURES_CSV)
    numeric_cols = numeric_columns(df)

    print("[validate] Computing null rates...")
    nulls = compute_null_rates(df)
    print(nulls.head(20).to_string())

    print("[validate] Computing basic stats for numeric columns...")
    basic_stats = compute_basic_stats(df, numeric_cols)

    print("[validate] Flagging extreme outliers (z>%.1f)..." % OUTLIER_ZSCORE_THRESH)
    outliers = flag_outliers(df, numeric_cols, z_thresh=OUTLIER_ZSCORE_THRESH)
    print("Outliers flagged:", len(outliers))

    print("[validate] Computing correlations and high-correlation pairs...")
    corr_matrix, high_corr_pairs = correlation_checks(df, numeric_cols)
    print("High-correlation pairs (abs>=0.9):", len(high_corr_pairs))

    print("[validate] Checking label coverage...")
    label_cov, label_cols = label_coverage(df)
    print("Label coverage:", label_cov)

    print("[validate] Spot-checking anomaly samples...")
    labeled_samples = spot_check_anomalies(df, label_cols, sample_n=10)
    for label_name, sample_df in labeled_samples:
        print(f"Sample for {label_name}: rows={len(sample_df)}")
        # print first few ids and principal stats
        cols_shallow = ["taxpayer_id", "total_invoice_sales", "declared_sales", "invoice_to_declared_sales_ratio", "credit_claim_ratio", "unique_counterparties"]
        cols_print = [c for c in cols_shallow if c in sample_df.columns]
        print(sample_df[cols_print].head(5).to_string(index=False))

    # Save results
    print("[validate] Writing outputs...")
    summary = {
        "n_rows": int(len(df)),
        "n_numeric_cols": len(numeric_cols),
        "null_rates_top": nulls.head(50).to_dict(),
        "high_corr_pairs_count": len(high_corr_pairs),
        "high_corr_pairs": high_corr_pairs[:50],
        "label_coverage": label_cov,
        "outliers_count": int(len(outliers)),
    }
    # write correlation CSV
    corr_matrix.to_csv(CORR_CSV)
    # write outliers CSV (top N)
    outliers.sort_values("max_numeric_zscore", ascending=False).head(TOP_OUTLIER_ROWS).to_csv(OUTLIERS_CSV, index=False)
    # label samples CSV (concatenate a small slice of each)
    frames = []
    for label_name, sample_df in labeled_samples:
        tmp = sample_df.head(25).copy()
        tmp["_label_source"] = label_name
        frames.append(tmp)
    if frames:
        pd.concat(frames, ignore_index=True).to_csv(LABEL_SAMPLES_CSV, index=False)

    with open(SUMMARY_JSON, "w") as f:
        json.dump(summary, f, indent=2)

    # produce profile HTML (best-effort)
    if Profiler is not None:
        print(f"[profile] Generating HTML profile with {profiler_name} (may take a moment)...")
        try:
            out_html = create_profile(df, PROFILE_HTML)
            if out_html:
                print("[profile] Wrote profiling HTML to", out_html)
        except Exception as e:
            print("[profile] Profiling failed:", str(e))
    else:
        print("[profile] Profiling skipped (no lib installed). Install 'ydata-profiling' for HTML profiling.")

    print("[validate] Wrote summary JSON to", SUMMARY_JSON)
    print("[validate] Wrote correlation CSV to", CORR_CSV)
    print("[validate] Wrote outliers CSV to", OUTLIERS_CSV)
    if os.path.exists(LABEL_SAMPLES_CSV):
        print("[validate] Wrote label sample CSV to", LABEL_SAMPLES_CSV)
    print("[validate] Completed feature validation.")

if __name__ == "__main__":
    main()
