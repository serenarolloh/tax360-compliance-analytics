"""
analytics/validation/data_quality.py

Standalone dataset quality report for Tax360 synthetic (and production) data.
Reports VAT gap, segment distribution, feature separability, and referential integrity.

Usage:
    python analytics/validation/data_quality.py [--base-dir data/sample] [--json]
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from typing import Optional

import numpy as np
import pandas as pd

# ──────────────────────────────────────────────────────────────────────────────
# Constants (must match generator)
# ──────────────────────────────────────────────────────────────────────────────

VAT_STANDARD_RATE = 0.16
VAT_THRESHOLD_KES = 5_000_000.0

SECTOR_INPUT_RATIO = {
    "retail": 0.62, "wholesale": 0.72, "services": 0.22,
    "manufacturing": 0.55, "construction": 0.48, "hospitality": 0.35,
    "agriculture": 0.40, "ict": 0.18, "finance": 0.12, "professional": 0.15,
}

# KPIs: (metric_name, target_min, target_max, description)
THRESHOLDS = [
    ("vat_gap_pct",              30.0,  50.0,  "VAT gap % (target ≈ 38%, IMF WP/23/177)"),
    ("filing_on_time_rate",       0.40,   0.75, "Fraction filing on time"),
    ("filing_missing_rate",       0.03,   0.25, "Fraction with missing returns"),
    ("anomaly_prevalence",        0.20,   0.45, "Fraction of anomalous entities"),
    ("avg_etims_itax_gap_pct",    0.05,   0.40, "Mean eTIMS/iTax gap fraction"),
    ("pct_vat_registered",        0.10,   0.35, "Fraction of VAT-registered taxpayers"),
]


# ──────────────────────────────────────────────────────────────────────────────
# Loaders
# ──────────────────────────────────────────────────────────────────────────────

def load_all(base_dir: str) -> dict[str, pd.DataFrame]:
    files = {
        "taxpayers":  "taxpayers_sample.csv",
        "invoices":   "invoices_sample.csv",
        "returns":    "returns_sample.csv",
        "compliance": "compliance_sample.csv",
        "labels":     "labels_sample.csv",
    }
    dfs: dict[str, pd.DataFrame] = {}
    for key, fname in files.items():
        path = os.path.join(base_dir, fname)
        if not os.path.exists(path):
            if key in ("labels",):
                continue
            raise FileNotFoundError(f"Required file missing: {path}")
        dfs[key] = pd.read_csv(path, dtype={"taxpayer_id": str})
    return dfs


# ──────────────────────────────────────────────────────────────────────────────
# Check functions
# ──────────────────────────────────────────────────────────────────────────────

def check_referential_integrity(dfs: dict) -> list[dict]:
    issues = []
    tset = set(dfs["taxpayers"]["taxpayer_id"])

    unknowns = set(dfs["invoices"]["issuer_taxpayer_id"]) - tset
    if unknowns:
        issues.append({"check": "invoice_issuers", "status": "FAIL",
                        "detail": f"{len(unknowns)} unknown issuer IDs"})
    else:
        issues.append({"check": "invoice_issuers", "status": "PASS", "detail": "all known"})

    unknowns = set(dfs["invoices"]["counterparty_taxpayer_id"]) - tset
    if unknowns:
        issues.append({"check": "invoice_counterparties", "status": "FAIL",
                        "detail": f"{len(unknowns)} unknown counterparty IDs"})
    else:
        issues.append({"check": "invoice_counterparties", "status": "PASS", "detail": "all known"})

    dups = dfs["taxpayers"]["taxpayer_id"].duplicated().sum()
    issues.append({
        "check": "taxpayer_id_unique",
        "status": "PASS" if dups == 0 else "FAIL",
        "detail": f"{dups} duplicates" if dups else "no duplicates",
    })

    neg_inv = (dfs["invoices"]["amount_ex_vat"] < 0).sum()
    issues.append({
        "check": "invoice_amounts_non_negative",
        "status": "PASS" if neg_inv == 0 else "FAIL",
        "detail": f"{neg_inv} negative amounts" if neg_inv else "ok",
    })

    return issues


def compute_vat_gap(dfs: dict) -> dict:
    taxpayers = dfs["taxpayers"]
    returns   = dfs["returns"].set_index("taxpayer_id")

    vat_mask  = taxpayers["vat_registered"].astype(str).str.lower().isin(["true", "1", "yes"])
    vat_ids   = set(taxpayers.loc[vat_mask, "taxpayer_id"])
    in_scope  = [t for t in vat_ids if t in returns.index]

    if not in_scope:
        return {"vat_gap_pct": None, "note": "no VAT-registered taxpayers in returns"}

    sector_map = taxpayers.set_index("taxpayer_id")["sector"]

    if "actual_vat_etims" in returns.columns:
        potential_vat  = returns.loc[in_scope, "actual_vat_etims"].sum()
        actual_input   = returns.loc[in_scope, "actual_vat_etims"].multiply(
            sector_map.reindex(in_scope).map(SECTOR_INPUT_RATIO).fillna(0.35)
        ).sum()
    else:
        # fallback: estimate potential from declared_sales
        potential_vat  = (returns.loc[in_scope, "declared_sales"] * VAT_STANDARD_RATE).sum()
        actual_input   = potential_vat * 0.40

    declared_vat   = returns.loc[in_scope, "declared_vat"].fillna(0).sum()
    claimed_input  = returns.loc[in_scope, "declared_input_vat"].fillna(0).sum()

    net_actual    = max(float(potential_vat  - actual_input),  1.0)
    net_declared  = max(float(declared_vat   - claimed_input), 0.0)
    gap           = 1.0 - net_declared / net_actual

    return {
        "vat_gap_pct":          round(gap * 100, 2),
        "net_payable_actual_M":  round(net_actual  / 1e6, 2),
        "net_payable_declared_M": round(net_declared / 1e6, 2),
        "n_vat_registered":     len(in_scope),
    }


def compute_filing_stats(dfs: dict) -> dict:
    comp = dfs["compliance"]
    total = len(comp)
    if total == 0:
        return {}
    on_time = (comp["filing_status"] == "ON_TIME").sum()
    late    = (comp["filing_status"] == "LATE").sum()
    missing = (comp["filing_status"] == "MISSING").sum()
    return {
        "filing_on_time_rate":  round(on_time / total, 3),
        "filing_late_rate":     round(late    / total, 3),
        "filing_missing_rate":  round(missing / total, 3),
        "payment_paid_rate":    round((comp["payment_status"] == "PAID").mean(), 3),
        "payment_unpaid_rate":  round((comp["payment_status"] == "UNPAID").mean(), 3),
        "avg_days_late":        round(float(comp.loc[comp["days_late"] > 0, "days_late"].mean()), 1)
                                if (comp["days_late"] > 0).any() else 0.0,
    }


def compute_segment_distribution(dfs: dict) -> dict:
    if "behavioral_segment" not in dfs["taxpayers"].columns:
        # fall back to labels if present
        if "labels" in dfs and "behavioral_segment" in dfs["labels"].columns:
            col = dfs["labels"]["behavioral_segment"]
        else:
            return {}
    else:
        col = dfs["taxpayers"]["behavioral_segment"]
    return col.value_counts(normalize=True).round(3).to_dict()


def compute_anomaly_stats(dfs: dict) -> dict:
    if "labels" not in dfs:
        return {}
    labels = dfs["labels"]
    stats: dict = {}
    for col in ["is_any_anomaly", "is_under_declaration", "is_ghost_invoicing",
                "is_missing_trader", "is_cash_economy", "is_split_transaction"]:
        if col in labels.columns:
            stats[col + "_rate"] = round(float(labels[col].astype(bool).mean()), 3)
    stats["anomaly_prevalence"] = stats.get("is_any_anomaly_rate", None)
    return stats


def compute_etims_gap_stats(dfs: dict) -> dict:
    returns = dfs["returns"]
    if "etims_itax_gap_pct" not in returns.columns:
        return {}
    gap = returns["etims_itax_gap_pct"].replace([np.inf, -np.inf], np.nan).dropna()
    return {
        "avg_etims_itax_gap_pct":    round(float(gap.mean()), 3),
        "median_etims_itax_gap_pct": round(float(gap.median()), 3),
        "p90_etims_itax_gap_pct":    round(float(gap.quantile(0.90)), 3),
    }


def compute_feature_separability(dfs: dict) -> list[dict]:
    """
    For key numeric features, report mean per behavioral segment to confirm
    that anomalous segments are separable from compliant ones.
    """
    if "behavioral_segment" not in dfs["taxpayers"].columns:
        return []

    tp = dfs["taxpayers"].copy()
    ret = dfs["returns"].set_index("taxpayer_id") if "returns" in dfs else pd.DataFrame()
    inv_aggs = (
        dfs["invoices"].groupby("issuer_taxpayer_id")["amount_ex_vat"].sum().rename("total_invoice_sales")
        if "invoices" in dfs else pd.Series(dtype=float)
    )

    tp = tp.set_index("taxpayer_id")
    if not ret.empty and "declared_sales" in ret.columns:
        tp = tp.join(ret[["declared_sales", "etims_itax_gap_pct", "filing_consistency_score"]],
                     how="left")
    if not inv_aggs.empty:
        tp = tp.join(inv_aggs, how="left")

    features = [c for c in ["declared_sales", "etims_itax_gap_pct",
                             "filing_consistency_score", "total_invoice_sales"]
                if c in tp.columns]
    if not features:
        return []

    rows = []
    for seg, grp in tp.groupby("behavioral_segment"):
        row = {"segment": seg, "n": len(grp)}
        for f in features:
            row[f"mean_{f}"] = round(float(grp[f].mean(skipna=True)), 2)
        rows.append(row)
    return rows


# ──────────────────────────────────────────────────────────────────────────────
# Threshold evaluation
# ──────────────────────────────────────────────────────────────────────────────

def evaluate_thresholds(metrics: dict) -> list[dict]:
    results = []
    for name, lo, hi, desc in THRESHOLDS:
        val = metrics.get(name)
        if val is None:
            status = "SKIP"
        elif lo <= val <= hi:
            status = "PASS"
        else:
            status = "WARN"
        results.append({"kpi": name, "value": val, "target": f"[{lo}, {hi}]",
                         "status": status, "description": desc})
    return results


# ──────────────────────────────────────────────────────────────────────────────
# Full report
# ──────────────────────────────────────────────────────────────────────────────

def run_report(base_dir: str = "data/sample", as_json: bool = False) -> dict:
    dfs = load_all(base_dir)

    integrity   = check_referential_integrity(dfs)
    vat_gap     = compute_vat_gap(dfs)
    filing      = compute_filing_stats(dfs)
    seg_dist    = compute_segment_distribution(dfs)
    anomalies   = compute_anomaly_stats(dfs)
    etims       = compute_etims_gap_stats(dfs)
    separability = compute_feature_separability(dfs)

    flat_metrics = {
        **vat_gap,
        **filing,
        **anomalies,
        **etims,
        "pct_vat_registered": round(
            dfs["taxpayers"]["vat_registered"].astype(str).str.lower().isin(["true", "1", "yes"]).mean(), 3
        ) if "vat_registered" in dfs["taxpayers"].columns else None,
    }
    thresholds = evaluate_thresholds(flat_metrics)

    report = {
        "base_dir":            base_dir,
        "n_taxpayers":         len(dfs["taxpayers"]),
        "n_invoices":          len(dfs["invoices"]),
        "referential_integrity": integrity,
        "vat_gap":             vat_gap,
        "filing_stats":        filing,
        "segment_distribution": seg_dist,
        "anomaly_stats":       anomalies,
        "etims_gap_stats":     etims,
        "feature_separability": separability,
        "kpi_thresholds":      thresholds,
    }

    if not as_json:
        _print_report(report)

    return report


def _print_report(r: dict) -> None:
    print("\n══════════════════════════════════════════════════════════════")
    print("  Tax360 Dataset Quality Report")
    print(f"  base_dir: {r['base_dir']}")
    print(f"  Taxpayers: {r['n_taxpayers']:,}   Invoices: {r['n_invoices']:,}")
    print("══════════════════════════════════════════════════════════════")

    print("\n── Referential Integrity ─────────────────────────────────────")
    for c in r["referential_integrity"]:
        sym = "✓" if c["status"] == "PASS" else "✗"
        print(f"  {sym} {c['check']:<35} {c['detail']}")

    print("\n── VAT Gap ───────────────────────────────────────────────────")
    vg = r["vat_gap"]
    if vg.get("vat_gap_pct") is not None:
        print(f"  VAT gap:        {vg['vat_gap_pct']:.1f}%  (target ≈ 38%)")
        print(f"  Net payable (actual):   {vg.get('net_payable_actual_M', '?')} M KES")
        print(f"  Net payable (declared): {vg.get('net_payable_declared_M', '?')} M KES")

    print("\n── Filing & Payment ──────────────────────────────────────────")
    fs = r["filing_stats"]
    print(f"  On-time:  {fs.get('filing_on_time_rate', 0)*100:.1f}%")
    print(f"  Late:     {fs.get('filing_late_rate', 0)*100:.1f}%")
    print(f"  Missing:  {fs.get('filing_missing_rate', 0)*100:.1f}%")
    print(f"  Paid:     {fs.get('payment_paid_rate', 0)*100:.1f}%   "
          f"Unpaid: {fs.get('payment_unpaid_rate', 0)*100:.1f}%")
    if fs.get("avg_days_late"):
        print(f"  Avg days late (when late): {fs['avg_days_late']:.1f}")

    print("\n── Segment Distribution ──────────────────────────────────────")
    for seg, frac in sorted(r["segment_distribution"].items(), key=lambda x: -x[1]):
        bar = "█" * int(frac * 40)
        print(f"  {seg:<22} {frac*100:5.1f}%  {bar}")

    if r["anomaly_stats"]:
        print("\n── Anomaly Prevalence ────────────────────────────────────────")
        for k, v in r["anomaly_stats"].items():
            if k != "anomaly_prevalence" and v is not None:
                print(f"  {k:<35} {v*100:.1f}%")

    if r["etims_gap_stats"]:
        print("\n── eTIMS/iTax Gap ────────────────────────────────────────────")
        eg = r["etims_gap_stats"]
        print(f"  Mean gap:   {eg.get('avg_etims_itax_gap_pct', 0)*100:.1f}%")
        print(f"  Median gap: {eg.get('median_etims_itax_gap_pct', 0)*100:.1f}%")
        print(f"  P90 gap:    {eg.get('p90_etims_itax_gap_pct', 0)*100:.1f}%")

    if r["feature_separability"]:
        print("\n── Feature Separability (mean declared_sales by segment) ─────")
        for row in sorted(r["feature_separability"], key=lambda x: -x.get("mean_declared_sales", 0)):
            ds = row.get("mean_declared_sales", 0)
            print(f"  {row['segment']:<22} declared_sales={ds:>14,.0f}  n={row['n']:,}")

    print("\n── KPI Thresholds ────────────────────────────────────────────")
    for t in r["kpi_thresholds"]:
        sym = {"PASS": "✓", "WARN": "⚠", "SKIP": "–"}.get(t["status"], "?")
        val_str = f"{t['value']}" if t["value"] is not None else "n/a"
        print(f"  {sym} {t['kpi']:<30} {val_str:>8}  target {t['target']}")

    print("\n══════════════════════════════════════════════════════════════\n")


# ──────────────────────────────────────────────────────────────────────────────
# CLI
# ──────────────────────────────────────────────────────────────────────────────

def cli() -> None:
    parser = argparse.ArgumentParser(description="Tax360 dataset quality report")
    parser.add_argument("--base-dir", default="data/sample", help="CSV directory")
    parser.add_argument("--json",     action="store_true",   help="Print JSON instead of table")
    parser.add_argument("--out",      default=None,          help="Write JSON report to file")
    args = parser.parse_args()

    report = run_report(base_dir=args.base_dir, as_json=args.json)

    if args.json:
        print(json.dumps(report, indent=2, default=str))

    if args.out:
        with open(args.out, "w") as f:
            json.dump(report, f, indent=2, default=str)
        print(f"Report written to {args.out}")


if __name__ == "__main__":
    cli()
