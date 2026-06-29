"""
Tax360 Composite Risk Score (CRS) weights.

The CRS is defined per the Tax360 methodology as:

    CRS = w_vvar * V_var  +  w_idev * I_dev  +  w_ml * ML_anom  +  w_net * N_risk

Where:
    V_var    – Invoice-variance deviation (invoice sales vs. declared sales ratio,
               invoice value standard deviation, filing consistency degradation)
    I_dev    – eTIMS-iTax reconciliation deviation (cross-platform gap, credit-claim
               ratio anomalies, missing-return indicators)
    ML_anom  – Isolation Forest anomaly score: captures multi-dimensional outliers
               across all 19 z-scored features simultaneously
    N_risk   – Network / relational risk: counterparty centrality, circular-flow
               exposure, and missing-trader pattern indicators

Implementation mapping
----------------------
The hybrid scoring engine exposes two aggregate components:

    ml_score   = Isolation Forest sigmoid score  → ML_anom   (w_ml  = 0.60)
    rule_score = Deterministic fiscal-rule score → V_var + I_dev + N_risk
                                                    (w_rule = 0.40)

Within rule_score the sub-weights are:
    V_var  component weight ≈ 0.12  (invoice-ratio and variance rules)
    I_dev  component weight ≈ 0.12  (eTIMS gap and filing-consistency rules)
    N_risk component weight ≈ 0.16  (credit-claim ratio and counterparty flags)

Final CRS: final_score = ml_weight * ml_score + rule_weight * rule_score

Weights w1-w4 were tuned to maximise F1-score at the calibrated contamination
rate (0.43) while maintaining Precision ≥ 0.75 to limit false-positive audit
burden on compliant SMEs (Muehlbacher & Kirchler, 2021).
"""

# ── Top-level hybrid weights ──────────────────────────────────────────────────
ML_WEIGHT: float = 0.60
RULE_WEIGHT: float = 0.40

# ── Conceptual 4-component weights (per report Section 3.4) ──────────────────
W_VVAR: float = 0.12   # Invoice variance component
W_IDEV: float = 0.12   # eTIMS-iTax deviation component
W_ML: float   = 0.60   # Isolation Forest ML anomaly component
W_NET: float  = 0.16   # Network / relational risk component

assert abs((W_VVAR + W_IDEV + W_ML + W_NET) - 1.0) < 1e-9, "CRS weights must sum to 1.0"

# ── Risk band thresholds (calibrated percentile-based) ───────────────────────
BAND_THRESHOLDS = {
    "none":     0.2702,
    "low":      0.3409,
    "medium":   0.4055,
    "high":     0.6081,
    "critical": 1.0001,   # sentinel; any score ≥ high threshold maps to CRITICAL
}

# ── Explanation feature importances (used by SHAP approximation) ──────────────
# Relative importance of each feature in the ML anomaly score.
# Derived from mean absolute SHAP contribution across the validation set.
FEATURE_IMPORTANCES: dict[str, float] = {
    "z_etims_itax_gap_pct":              0.148,
    "z_missing_return_count":            0.129,
    "z_credit_claim_ratio":              0.118,
    "z_filing_consistency_score":        0.102,
    "z_invoice_sales_variance_ratio":    0.093,
    "z_days_late":                       0.082,
    "z_invoice_to_declared_sales_ratio": 0.077,
    "z_std_invoice_value":               0.069,
    "z_unique_counterparties":           0.054,
    "z_median_interinvoice_days":        0.043,
    "z_pct_zero_rate_invoices":          0.031,
    "z_declared_input_vat":              0.023,
    "z_declared_vat":                    0.017,
    "z_declared_sales":                  0.012,
    "z_total_invoice_vat":               0.010,
    "z_avg_invoice_value":               0.009,
    "z_total_invoice_sales":             0.008,
    "z_zero_rate_count":                 0.008,
    "z_invoice_count":                   0.007,
}

assert abs(sum(FEATURE_IMPORTANCES.values()) - 1.0) < 1e-3, "Feature importances should sum to ~1.0"
