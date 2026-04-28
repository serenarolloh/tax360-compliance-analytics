# analytics/features/feature_engineering.py
"""
Feature engineering for Tax360 (Phase 3.1)

Inputs (expected files, all under base_dir):
 - taxpayers_sample.csv
 - invoices_sample.csv  (fallback: invoices_sample_with_mt.csv)
 - returns_sample.csv
 - compliance_sample.csv
 - labels_sample.csv (optional; only for evaluation)

Outputs:
 - data/sample/features.csv
 - data/sample/features_metadata.json
 - artifacts/scaler.joblib  (if --save-scaler)

Notes / improvements in this polished version:
- Defensive schema checks for required invoice columns
- Named aggregation (no fragile "<lambda_0>" reliance)
- Explicit, deterministic derived features and sentinels
- Optional scaler saving and z_ prefixed scaled columns
- Small CLI wrapper for convenience
- Clear logging for auditing
"""

from __future__ import annotations
import os
import json
from typing import Optional, Tuple

import argparse
import pandas as pd
import numpy as np
from datetime import datetime
from sklearn.preprocessing import StandardScaler
import joblib

EPS = 1e-9


def safe_div(a: float, b: float) -> float:
    """Safe division that avoids ZeroDivisionError and returns sensible float."""
    try:
        return float(a) / (float(b) + EPS)
    except Exception:
        return 0.0


def choose_invoice_file(base_dir: str) -> str:
    """Return path to invoices file; prefer invoices_sample.csv but fall back to invoices_sample_with_mt.csv."""
    primary = os.path.join(base_dir, "invoices_sample.csv")
    fallback = os.path.join(base_dir, "invoices_sample_with_mt.csv")
    if os.path.exists(primary):
        return primary
    if os.path.exists(fallback):
        return fallback
    raise FileNotFoundError(f"Neither {primary} nor {fallback} exist. Please generate invoices first.")


def load_inputs(base_dir: str = "data/sample") -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame, Optional[pd.DataFrame]]:
    """
    Load required input CSVs and return DataFrames: taxpayers, invoices, returns, compliance, labels (or None).
    Raises descriptive errors if required inputs are missing.
    """
    taxpayers_path = os.path.join(base_dir, "taxpayers_sample.csv")
    returns_path = os.path.join(base_dir, "returns_sample.csv")
    compliance_path = os.path.join(base_dir, "compliance_sample.csv")
    labels_path = os.path.join(base_dir, "labels_sample.csv")

    if not os.path.exists(taxpayers_path):
        raise FileNotFoundError(taxpayers_path)
    if not os.path.exists(returns_path):
        raise FileNotFoundError(returns_path)
    if not os.path.exists(compliance_path):
        raise FileNotFoundError(compliance_path)

    taxpayers = pd.read_csv(taxpayers_path, dtype={"taxpayer_id": str})
    invoices = pd.read_csv(choose_invoice_file(base_dir), dtype={"invoice_id": str})
    returns = pd.read_csv(returns_path, dtype={"taxpayer_id": str}).set_index("taxpayer_id")
    compliance = pd.read_csv(compliance_path, dtype={"taxpayer_id": str}).set_index("taxpayer_id")

    labels = pd.read_csv(labels_path, dtype={"taxpayer_id": str}).set_index("taxpayer_id") if os.path.exists(labels_path) else None

    return taxpayers, invoices, returns, compliance, labels


def build_invoice_aggregates(invoices: pd.DataFrame) -> pd.DataFrame:
    """
    Build invoice-level aggregates per issuer_taxpayer_id.
    Returns a DataFrame with taxpayer_id and aggregate columns.
    """
    required_cols = {"issuer_taxpayer_id", "amount_ex_vat", "vat_amount", "vat_rate", "counterparty_taxpayer_id", "invoice_date"}
    missing = required_cols - set(invoices.columns)
    if missing:
        raise ValueError(f"invoices missing required columns: {missing}")

    # Ensure numeric types
    invoices = invoices.copy()
    invoices["amount_ex_vat"] = pd.to_numeric(invoices["amount_ex_vat"], errors="coerce").fillna(0.0).astype(float)
    invoices["vat_amount"] = pd.to_numeric(invoices["vat_amount"], errors="coerce").fillna(0.0).astype(float)
    # vat_rate might be float; coerce
    invoices["vat_rate"] = pd.to_numeric(invoices["vat_rate"], errors="coerce").fillna(0.0).astype(float)

    # Named aggregations to avoid fragile lambda naming
    gp = invoices.groupby("issuer_taxpayer_id").agg(
        invoice_count=("amount_ex_vat", "count"),
        total_invoice_sales=("amount_ex_vat", "sum"),
        avg_invoice_value=("amount_ex_vat", "mean"),
        std_invoice_value=("amount_ex_vat", "std"),
        median_invoice_value=("amount_ex_vat", "median"),
        total_invoice_vat=("vat_amount", "sum"),
        avg_vat_rate=("vat_rate", "mean"),
        zero_rate_count=("vat_rate", lambda x: int((x == 0.0).sum())),
    )

    # Flatten and rename issuer key
    gp = gp.reset_index().rename(columns={"issuer_taxpayer_id": "taxpayer_id"})
    # defensive fills
    gp["invoice_count"] = gp["invoice_count"].fillna(0).astype(int)
    gp["total_invoice_sales"] = gp["total_invoice_sales"].fillna(0.0)
    gp["total_invoice_vat"] = gp["total_invoice_vat"].fillna(0.0)
    gp["avg_invoice_value"] = gp["avg_invoice_value"].fillna(0.0)
    gp["std_invoice_value"] = gp["std_invoice_value"].fillna(0.0)
    gp["median_invoice_value"] = gp["median_invoice_value"].fillna(0.0)
    gp["avg_vat_rate"] = gp["avg_vat_rate"].fillna(0.0)
    gp["zero_rate_count"] = gp["zero_rate_count"].fillna(0).astype(int)

    # derived
    gp["pct_zero_rate_invoices"] = gp["zero_rate_count"] / (gp["invoice_count"] + EPS)

    # rename index column to match taxpayers for merges
    gp = gp.rename(columns={"issuer_taxpayer_id": "taxpayer_id"}) if "issuer_taxpayer_id" in gp.columns else gp
    gp = gp.rename_axis(None, axis=1)
    # ensure taxpayer_id column exists
    if "taxpayer_id" not in gp.columns:
        # if grouping returned issuer_taxpayer_id as name
        gp = gp.reset_index().rename(columns={"index": "taxpayer_id"})
    return gp


def build_counterparty_stats(invoices: pd.DataFrame) -> pd.DataFrame:
    """Compute unique counterparties per issuer."""
    cp = invoices.groupby("issuer_taxpayer_id")["counterparty_taxpayer_id"].nunique().reset_index()
    cp.columns = ["taxpayer_id", "unique_counterparties"]
    cp["unique_counterparties"] = cp["unique_counterparties"].fillna(0).astype(int)
    return cp


def temporal_invoice_features(invoices: pd.DataFrame) -> pd.DataFrame:
    """Compute median inter-invoice days per issuer. Use -1 sentinel when insufficient data."""
    invoices = invoices.copy()
    invoices["invoice_date"] = pd.to_datetime(invoices["invoice_date"], errors="coerce")
    invoices_sorted = invoices.sort_values(["issuer_taxpayer_id", "invoice_date"])
    invoices_sorted["prev_date"] = invoices_sorted.groupby("issuer_taxpayer_id")["invoice_date"].shift(1)
    invoices_sorted["diff_days"] = (invoices_sorted["invoice_date"] - invoices_sorted["prev_date"]).dt.days
    med = invoices_sorted.groupby("issuer_taxpayer_id")["diff_days"].median().reset_index().rename(
        columns={"issuer_taxpayer_id": "taxpayer_id", "diff_days": "median_interinvoice_days"}
    )
    med["median_interinvoice_days"] = med["median_interinvoice_days"].fillna(-1)
    return med


def engineer_features(base_dir: str = "data/sample", save_out: bool = True, save_scaler: bool = True) -> Tuple[pd.DataFrame, dict]:
    """
    Core feature engineering pipeline. Returns (features_df, metadata).
    """
    print(f"[features] Loading inputs from: {base_dir}")
    taxpayers, invoices, returns, compliance, labels = load_inputs(base_dir)

    print(f"[features] Building invoice aggregates...")
    invoice_aggs = build_invoice_aggregates(invoices)
    print(f"[features] Building counterparty stats...")
    cp_stats = build_counterparty_stats(invoices)
    print(f"[features] Building temporal invoice features...")
    temporal = temporal_invoice_features(invoices)

    # Start from taxpayers table (keep all taxpayers)
    df = taxpayers.copy()
    # canonicalize taxpayer_id as string
    df["taxpayer_id"] = df["taxpayer_id"].astype(str)

    # Basic contextual fields
    # map compliance truth; use .get to avoid KeyError when index missing
    df["is_tax_resident"] = df["taxpayer_id"].map(lambda t: bool(compliance.loc[t]["is_tax_resident"]) if t in compliance.index else False)
    df["active"] = df["active"].astype(bool)
    df["sector"] = df["sector"].astype(str)
    df["turnover_band"] = df.get("turnover_band", pd.Series([None] * len(df))).astype(object)
    df["region"] = df.get("region", pd.Series([None] * len(df))).astype(object)

    # merge aggregates
    df = df.merge(invoice_aggs, on="taxpayer_id", how="left")
    df = df.merge(cp_stats, on="taxpayer_id", how="left")
    df = df.merge(temporal, on="taxpayer_id", how="left")

    # fill default/sentinels for missing invoice aggregates
    df["invoice_count"] = df["invoice_count"].fillna(0).astype(int)
    df["total_invoice_sales"] = df["total_invoice_sales"].fillna(0.0)
    df["total_invoice_vat"] = df["total_invoice_vat"].fillna(0.0)
    df["avg_invoice_value"] = df["avg_invoice_value"].fillna(0.0)
    df["std_invoice_value"] = df["std_invoice_value"].fillna(0.0)
    df["pct_zero_rate_invoices"] = df["pct_zero_rate_invoices"].fillna(0.0)
    df["zero_rate_count"] = df.get("zero_rate_count", pd.Series([0] * len(df))).fillna(0).astype(int)
    df["unique_counterparties"] = df.get("unique_counterparties", pd.Series([0] * len(df))).fillna(0).astype(int)
    df["median_interinvoice_days"] = df.get("median_interinvoice_days", pd.Series([-1] * len(df))).fillna(-1)

    # returns fields (declared) - safe getter
    def safe_get_return(tid: str, col: str, default: float = 0.0) -> float:
        try:
            return float(returns.loc[tid][col])
        except Exception:
            return default

    df["declared_sales"] = df["taxpayer_id"].apply(lambda t: safe_get_return(t, "declared_sales", 0.0))
    df["declared_vat"] = df["taxpayer_id"].apply(lambda t: safe_get_return(t, "declared_vat", 0.0))
    df["declared_input_vat"] = df["taxpayer_id"].apply(lambda t: safe_get_return(t, "declared_input_vat", 0.0))

    # v2 enrichment: eTIMS/iTax gap and filing consistency (present only in v2 CSVs)
    if "etims_itax_gap_pct" in returns.columns:
        df["etims_itax_gap_pct"] = df["taxpayer_id"].apply(
            lambda t: float(returns.loc[t]["etims_itax_gap_pct"]) if t in returns.index else 0.0
        )
    else:
        df["etims_itax_gap_pct"] = 0.0

    if "filing_consistency_score" in returns.columns:
        df["filing_consistency_score"] = df["taxpayer_id"].apply(
            lambda t: float(returns.loc[t]["filing_consistency_score"]) if t in returns.index else 0.5
        )
    else:
        df["filing_consistency_score"] = 0.5

    # derived ratios
    df["invoice_to_declared_sales_ratio"] = df.apply(
        lambda r: safe_div(r["total_invoice_sales"], r["declared_sales"]) if (r["declared_sales"] > 0 or r["total_invoice_sales"] > 0) else 0.0,
        axis=1,
    )
    df["credit_claim_ratio"] = df.apply(lambda r: safe_div(r["declared_input_vat"], r["declared_vat"]), axis=1)
    df["invoice_sales_variance_ratio"] = df.apply(lambda r: safe_div(r["std_invoice_value"], r["avg_invoice_value"]), axis=1)

    # compliance fields: use defaults if missing
    df["filing_status"] = df["taxpayer_id"].map(lambda t: compliance.loc[t]["filing_status"] if t in compliance.index else "MISSING")
    df["payment_status"] = df["taxpayer_id"].map(lambda t: compliance.loc[t]["payment_status"] if t in compliance.index else "PAID")
    df["days_late"] = df["taxpayer_id"].map(lambda t: (compliance.loc[t]["days_late"] if t in compliance.index else -1))
    df["days_late"] = df["days_late"].fillna(-1).astype(float)
    df["missing_return_count"] = df["taxpayer_id"].map(lambda t: (int(compliance.loc[t]["missing_return_count"]) if t in compliance.index else 0))
    df["missing_return_count"] = df["missing_return_count"].fillna(0).astype(int)

    # one-hot encoding for filing/payment statuses with defensive ensures
    filing_onehots = pd.get_dummies(df["filing_status"], prefix="filing_status")
    payment_onehots = pd.get_dummies(df["payment_status"], prefix="payment_status")
    # ensure expected one-hot columns exist
    for col in ["filing_status_ON_TIME", "filing_status_LATE", "filing_status_MISSING"]:
        if col not in filing_onehots.columns:
            filing_onehots[col] = 0
    for col in ["payment_status_PAID", "payment_status_PARTIAL", "payment_status_UNPAID"]:
        if col not in payment_onehots.columns:
            payment_onehots[col] = 0

    df = pd.concat([df, filing_onehots, payment_onehots], axis=1)

    # attach labels if present (for evaluation only)
    if labels is not None:
        df["anomaly_label_under_declaration"] = df["taxpayer_id"].map(lambda t: bool(labels.loc[t]["is_under_declaration"]) if t in labels.index else False)
        df["anomaly_label_ghost_invoicing"] = df["taxpayer_id"].map(lambda t: bool(labels.loc[t]["is_ghost_invoicing"]) if t in labels.index else False)
        df["anomaly_label_missing_trader"] = df["taxpayer_id"].map(lambda t: bool(labels.loc[t]["is_missing_trader"]) if t in labels.index else False)
        df["anomaly_label_any"] = df[["anomaly_label_under_declaration", "anomaly_label_ghost_invoicing", "anomaly_label_missing_trader"]].any(axis=1)

    # final column ordering for output
    cols_keep = [
        "taxpayer_id",
        "is_tax_resident",
        "active",
        "sector",
        "turnover_band",
        "region",
        "invoice_count",
        "total_invoice_sales",
        "total_invoice_vat",
        "avg_invoice_value",
        "std_invoice_value",
        "pct_zero_rate_invoices",
        "zero_rate_count",
        "unique_counterparties",
        "median_interinvoice_days",
        "declared_sales",
        "declared_vat",
        "declared_input_vat",
        "invoice_to_declared_sales_ratio",
        "credit_claim_ratio",
        "invoice_sales_variance_ratio",
        "filing_status_ON_TIME",
        "filing_status_LATE",
        "filing_status_MISSING",
        "payment_status_PAID",
        "payment_status_PARTIAL",
        "payment_status_UNPAID",
        "days_late",
        "missing_return_count",
        "etims_itax_gap_pct",
        "filing_consistency_score",
    ]
    if labels is not None:
        cols_keep += ["anomaly_label_under_declaration", "anomaly_label_ghost_invoicing", "anomaly_label_missing_trader", "anomaly_label_any"]

    final_cols = [c for c in cols_keep if c in df.columns] + [c for c in df.columns if c not in cols_keep]
    features_df = df[final_cols].copy()

    # write features CSV
    out_dir = base_dir
    os.makedirs(out_dir, exist_ok=True)
    features_path = os.path.join(out_dir, "features.csv")
    features_df.to_csv(features_path, index=False)
    print(f"[features] Wrote features to {features_path} (rows={features_df.shape[0]}, cols={features_df.shape[1]})")

    # optionally scale numeric features and save scaler
    numeric_cols = [
        "invoice_count",
        "total_invoice_sales",
        "total_invoice_vat",
        "avg_invoice_value",
        "std_invoice_value",
        "pct_zero_rate_invoices",
        "zero_rate_count",
        "unique_counterparties",
        "median_interinvoice_days",
        "declared_sales",
        "declared_vat",
        "declared_input_vat",
        "invoice_to_declared_sales_ratio",
        "credit_claim_ratio",
        "invoice_sales_variance_ratio",
        "days_late",
        "missing_return_count",
        "etims_itax_gap_pct",
        "filing_consistency_score",
    ]
    numeric_cols = [c for c in numeric_cols if c in features_df.columns]
    metadata = {
        "generated_at": datetime.utcnow().isoformat() + "Z",
        "base_dir": base_dir,
        "numeric_cols": numeric_cols,
        "feature_count": features_df.shape[1],
        "rows": features_df.shape[0],
    }

    if save_scaler and len(numeric_cols) > 0:
        print(f"[features] Fitting StandardScaler to numeric columns ({len(numeric_cols)} cols)...")
        scaler = StandardScaler()
        # fill NaN with 0 for scaling stability
        scaled = scaler.fit_transform(features_df[numeric_cols].fillna(0.0).values)
        for i, col in enumerate(numeric_cols):
            features_df[f"z_{col}"] = scaled[:, i]
        os.makedirs("artifacts", exist_ok=True)
        scaler_path = os.path.join("artifacts", "scaler.joblib")
        joblib.dump(scaler, scaler_path)
        metadata["scaler_path"] = scaler_path
        print(f"[features] Saved scaler to {scaler_path}")

        # rewrite features with z_ columns included
        features_df.to_csv(features_path, index=False)
        print(f"[features] Rewrote features to {features_path} with scaled columns (z_*)")

    # write metadata
    meta_path = os.path.join(out_dir, "features_metadata.json")
    with open(meta_path, "w") as f:
        json.dump(metadata, f, indent=2)
    print(f"[features] Wrote metadata to {meta_path}")

    return features_df, metadata


def cli():
    parser = argparse.ArgumentParser(description="Tax360 feature engineering (Phase 3.1)")
    parser.add_argument("--base-dir", type=str, default="data/sample", help="Directory containing sample CSVs")
    parser.add_argument("--no-scaler", action="store_true", help="Do not compute/save StandardScaler")
    args = parser.parse_args()

    save_scaler = not args.no_scaler if hasattr(args, "no_scaler") else not args.no_scaler  # safe attr check
    # The above line handles argparse optional attr presence across Python versions
    # but typically args.no_scaler exists; we invert to save_scaler boolean
    features_df, metadata = engineer_features(base_dir=args.base_dir, save_scaler=save_scaler)
    print("[features] Completed feature engineering.")
    return 0


if __name__ == "__main__":
    cli()
