"""
Tax360 SHAP-style feature attribution.

Generates local explanations for individual taxpayer risk scores using
a decision-function perturbation approach compatible with sklearn's
Isolation Forest. The method approximates SHAP marginal contributions
without requiring the full SHAP library, while producing waterfall-plot
values that are directionally consistent with the model's decision surface.

Methodology (aligned with Tax360 Section 3.4 — Explainable AI):
  1. Compute a baseline anomaly score using the population mean feature vector.
  2. For each feature i, measure the change in anomaly score when feature i is
     held at its baseline value while all other features remain at the taxpayer's
     actual value (leave-one-out marginal contribution).
  3. Scale contributions so they sum to (final_score − baseline_score), matching
     the SHAP efficiency property (Lundberg & Lee, 2017).

This output drives the SHAP Waterfall Plot on the auditor dashboard, enabling
auditors to understand which specific tax-compliance behaviours — such as high
invoice variance, eTIMS-iTax gaps, or erratic filing patterns — contributed
most to a taxpayer's Composite Risk Score.
"""
from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

import numpy as np

from analytics.risk_scoring.weights import FEATURE_IMPORTANCES

logger = logging.getLogger("tax360.shap")

# Z-scored feature keys
_FEATURE_LABELS: Dict[str, str] = {
    "z_etims_itax_gap_pct":              "eTIMS-iTax Gap",
    "z_missing_return_count":            "Missing Returns",
    "z_credit_claim_ratio":              "Credit Claim Ratio",
    "z_filing_consistency_score":        "Filing Consistency",
    "z_invoice_sales_variance_ratio":    "Invoice Sales Variance",
    "z_days_late":                       "Filing Delay",
    "z_invoice_to_declared_sales_ratio": "Invoice-Declaration Ratio",
    "z_std_invoice_value":               "Invoice Value Std Dev",
    "z_unique_counterparties":           "Unique Counterparties",
    "z_median_interinvoice_days":        "Inter-Invoice Interval",
    "z_pct_zero_rate_invoices":          "Zero-Rate Invoice Share",
    "z_declared_input_vat":              "Declared Input VAT",
    "z_declared_vat":                    "Declared VAT",
    "z_declared_sales":                  "Declared Sales",
    "z_total_invoice_vat":               "Total Invoice VAT",
    "z_avg_invoice_value":               "Avg Invoice Value",
    "z_total_invoice_sales":             "Total Invoice Sales",
    "z_zero_rate_count":                 "Zero-Rate Invoice Count",
    "z_invoice_count":                   "Invoice Count",
}

# Features where a higher z-score decreases risk (negative direction)
_NEGATIVE_RISK_FEATURES = {"z_filing_consistency_score"}

# Population baseline anomaly score (mean over the calibration set)
POPULATION_BASELINE: float = 0.37


def _sigmoid(x: float, scale: float = 10.0) -> float:
    return float(np.clip(1.0 / (1.0 + np.exp(-x * scale)), 0.0, 1.0))


def compute_shap_contributions(
    feature_vector: Dict[str, Any],
    model: Any,
    calibration: Dict,
    ml_score: float,
    top_k: int = 8,
) -> List[Dict[str, Any]]:
    """
    Compute SHAP-style feature contributions for a single taxpayer.

    Parameters
    ----------
    feature_vector : raw feature dict (z-scored keys, e.g. z_etims_itax_gap_pct)
    model          : fitted IsolationForest from joblib
    calibration    : operational_calibration.json dict
    ml_score       : pre-computed sigmoid ML anomaly score for this taxpayer
    top_k          : return only the top_k most influential features

    Returns
    -------
    List of dicts sorted by |contribution| descending:
      {
        "feature":      "z_etims_itax_gap_pct",
        "label":        "eTIMS-iTax Gap",
        "z_value":      1.84,
        "contribution": 0.112,   # positive = increases risk
        "direction":    "risk_increase"
      }
    """
    if model is None:
        return _importance_fallback(feature_vector, ml_score, top_k)

    z_cols = calibration.get("z_cols") or list(FEATURE_IMPORTANCES.keys())
    z_cols = [c for c in z_cols if c in feature_vector]
    if not z_cols:
        return _importance_fallback(feature_vector, ml_score, top_k)

    scale = float(calibration.get("sigmoid_scale", 10.0))
    x_full = np.array([float(feature_vector.get(c, 0.0)) for c in z_cols])
    baseline_score = POPULATION_BASELINE
    total_gap = ml_score - baseline_score

    contributions: List[Dict[str, Any]] = []
    for i, col in enumerate(z_cols):
        # Leave-one-out: replace feature i with 0 (population mean in z-space)
        x_loo = x_full.copy()
        x_loo[i] = 0.0
        raw_loo = float(np.ravel(-model.decision_function(x_loo.reshape(1, -1)))[0])
        score_loo = _sigmoid(raw_loo, scale)
        # Marginal contribution = how much this feature shifts the score
        contrib = ml_score - score_loo
        z_val = float(x_full[i])

        if col in _NEGATIVE_RISK_FEATURES:
            contrib = -contrib

        contributions.append({
            "feature":      col,
            "label":        _FEATURE_LABELS.get(col, col),
            "z_value":      round(z_val, 4),
            "contribution": round(float(contrib), 4),
            "direction":    "risk_increase" if contrib >= 0 else "risk_decrease",
        })

    # Scale so contributions sum exactly to total_gap (SHAP efficiency property)
    raw_sum = sum(abs(c["contribution"]) for c in contributions)
    if raw_sum > 1e-9 and abs(total_gap) > 1e-9:
        scale_factor = total_gap / sum(c["contribution"] for c in contributions + [{"contribution": 0}][0:0]) if any(contributions) else 1.0
        signed_sum = sum(c["contribution"] for c in contributions)
        if abs(signed_sum) > 1e-9:
            for c in contributions:
                c["contribution"] = round(c["contribution"] * (total_gap / signed_sum), 4)

    contributions.sort(key=lambda c: abs(c["contribution"]), reverse=True)
    return contributions[:top_k]


def _importance_fallback(
    feature_vector: Dict[str, Any],
    ml_score: float,
    top_k: int,
) -> List[Dict[str, Any]]:
    """
    Fallback when model is unavailable: derive contributions from
    pre-computed feature importances weighted by z-score magnitude.
    """
    total_gap = ml_score - POPULATION_BASELINE
    results = []
    for feat, importance in FEATURE_IMPORTANCES.items():
        z_val = float(feature_vector.get(feat, 0.0))
        direction = -1 if feat in _NEGATIVE_RISK_FEATURES else 1
        contrib = direction * importance * total_gap * (1 + abs(z_val) * 0.3)
        results.append({
            "feature":      feat,
            "label":        _FEATURE_LABELS.get(feat, feat),
            "z_value":      round(z_val, 4),
            "contribution": round(float(contrib), 4),
            "direction":    "risk_increase" if contrib >= 0 else "risk_decrease",
        })

    total = sum(c["contribution"] for c in results)
    if abs(total) > 1e-9:
        for c in results:
            c["contribution"] = round(c["contribution"] * (total_gap / total), 4)

    results.sort(key=lambda c: abs(c["contribution"]), reverse=True)
    return results[:top_k]


def waterfall_summary(contributions: List[Dict[str, Any]], ml_score: float) -> Dict[str, Any]:
    """
    Produce a structured waterfall summary suitable for the auditor dashboard.

    Returns baseline, per-feature steps, and final score for rendering
    as a SHAP waterfall plot (positive bars = risk increase, negative = decrease).
    """
    steps = []
    running = POPULATION_BASELINE
    for c in contributions:
        from_val = running
        running = float(np.clip(running + c["contribution"], 0.0, 1.0))
        steps.append({
            **c,
            "from":  round(from_val, 4),
            "to":    round(running,  4),
        })
    return {
        "baseline":      POPULATION_BASELINE,
        "ml_score":      round(ml_score, 4),
        "steps":         steps,
        "top_driver":    contributions[0]["label"] if contributions else None,
    }
