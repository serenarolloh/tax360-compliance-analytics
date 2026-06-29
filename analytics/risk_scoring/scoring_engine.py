"""
Tax360 Composite Risk Score (CRS) engine.

Implements the hybrid risk-scoring formula from the Tax360 methodology:

    CRS = w_vvar * V_var  +  w_idev * I_dev  +  w_ml * ML_anom  +  w_net * N_risk

The engine combines:
  1. Isolation Forest unsupervised anomaly detection (ML_anom)
  2. Deterministic fiscal-rule engine (V_var + I_dev + N_risk sub-components)

Reference: Tax360 Methodology, Section 3.4 — Hybrid Analytics and Risk Scoring
"""
from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import joblib
import numpy as np

from analytics.risk_scoring.weights import (
    ML_WEIGHT,
    RULE_WEIGHT,
    BAND_THRESHOLDS,
    FEATURE_IMPORTANCES,
)

logger = logging.getLogger("tax360.scoring_engine")

# Default z-scored feature columns fed to the Isolation Forest
_DEFAULT_Z_COLS: List[str] = list(FEATURE_IMPORTANCES.keys())


# ── Model loading ─────────────────────────────────────────────────────────────

def load_model(artifact_dir: str | Path = "artifacts") -> Tuple[Any, Any, Dict]:
    """Load Isolation Forest, scaler, and operational calibration from disk."""
    artifact_dir = Path(artifact_dir)
    model = joblib.load(artifact_dir / "isolation_forest.joblib")
    scaler = joblib.load(artifact_dir / "scaler.joblib")
    calibration = json.loads((artifact_dir / "operational_calibration.json").read_text())
    logger.info("Artifacts loaded from %s", artifact_dir)
    return model, scaler, calibration


# ── ML anomaly score (ML_anom component) ─────────────────────────────────────

def compute_ml_score(
    feature_vector: Dict[str, Any],
    model: Any,
    calibration: Dict,
    z_cols: Optional[List[str]] = None,
) -> float:
    """
    Compute ML_anom for a single taxpayer feature vector.

    Applies a sigmoid transformation to the Isolation Forest decision function:
        score = σ(−decision_function(x) · sigmoid_scale)

    Returns a value in [0, 1] where 1 = maximum anomaly.
    """
    if model is None:
        return 0.0
    cols = z_cols or calibration.get("z_cols") or _DEFAULT_Z_COLS
    cols = [c for c in cols if c in feature_vector]
    if not cols:
        return 0.0
    scale = float(calibration.get("sigmoid_scale", 1.0))
    x = np.array([float(feature_vector.get(c, 0.0)) for c in cols]).reshape(1, -1)
    raw = float(np.ravel(-model.decision_function(x))[0])
    return float(np.clip(1.0 / (1.0 + np.exp(-raw * scale)), 0.0, 1.0))


# ── Fiscal rule score (V_var + I_dev + N_risk sub-components) ─────────────────

def compute_rule_score(feature_vector: Dict[str, Any], rule_definitions: Dict) -> float:
    """
    Evaluate deterministic fiscal compliance rules.

    Sub-components:
      V_var  — Invoice variance: high invoice-to-declared-sales ratio, low filing consistency
      I_dev  — eTIMS-iTax deviation: large cross-platform gap, erratic filing patterns
      N_risk — Network risk: elevated credit-claim ratio, missing-trader indicators

    Returns a normalised score in [0, 1].
    """
    rd = rule_definitions or {}
    contributions: List[float] = []

    # ── V_var: Invoice variance rules ─────────────────────────────────────────
    ratio = float(feature_vector.get("invoice_to_declared_sales_ratio", 0.0) or 0.0)
    if ratio >= 3.0:
        contributions.append(float(rd.get("invoice_vs_declared_ratio_3.0", 0.0)))
    elif ratio >= 1.5:
        contributions.append(float(rd.get("invoice_vs_declared_ratio_1.5", 0.0)))

    fc = float(feature_vector.get("filing_consistency_score", 1.0) or 1.0)
    if fc <= 0.20:
        contributions.append(float(rd.get("filing_consistency_low", 0.0)))
    elif fc <= 0.40:
        contributions.append(float(rd.get("filing_consistency_medium", 0.0)))

    # ── I_dev: eTIMS-iTax deviation rules ────────────────────────────────────
    etims_gap = float(feature_vector.get("etims_itax_gap_pct", 0.0) or 0.0)
    if etims_gap >= 0.50:
        contributions.append(float(rd.get("etims_gap_50", 0.0)))
    elif etims_gap >= 0.30:
        contributions.append(float(rd.get("etims_gap_30", 0.0)))

    mr = int(float(feature_vector.get("missing_return_count", 0) or 0))
    if mr >= 2:
        contributions.append(float(rd.get("missing_return_2_plus", 0.0)))
    elif mr == 1:
        contributions.append(float(rd.get("missing_return_1_plus", 0.0)))

    if str(feature_vector.get("filing_status", "")).upper() == "MISSING":
        contributions.append(float(rd.get("filing_missing", 0.0)))

    # ── N_risk: Network / relational risk rules ───────────────────────────────
    ccr = float(feature_vector.get("credit_claim_ratio", 0.0) or 0.0)
    if ccr >= 3.0:
        contributions.append(float(rd.get("credit_claim_ratio_3.0", 0.0)))
    elif ccr >= 2.0:
        contributions.append(float(rd.get("credit_claim_ratio_2.0", 0.0)))

    payment = str(feature_vector.get("payment_status", "")).upper()
    if payment == "UNPAID":
        contributions.append(float(rd.get("payment_unpaid", 0.0)))
    elif payment == "PARTIAL":
        contributions.append(float(rd.get("payment_partial", 0.0)))

    raw = sum(contributions)
    max_possible = sum(float(v) for v in rd.values() if isinstance(v, (int, float)))
    if max_possible <= 0:
        return 0.0
    return float(np.clip(raw / max_possible, 0.0, 1.0))


# ── Composite Risk Score ───────────────────────────────────────────────────────

def compute_crs(
    feature_vector: Dict[str, Any],
    model: Any,
    calibration: Dict,
    rule_definitions: Dict,
    ml_weight: float = ML_WEIGHT,
    rule_weight: float = RULE_WEIGHT,
) -> Dict[str, float]:
    """
    Compute the full Composite Risk Score (CRS) for one taxpayer.

    Returns a dict with ml_score, rule_score, final_score, and risk_band.
    """
    ml_score   = compute_ml_score(feature_vector, model, calibration)
    rule_score = compute_rule_score(feature_vector, rule_definitions)
    final_score = float(np.clip(ml_weight * ml_score + rule_weight * rule_score, 0.0, 1.0))
    risk_band   = band_for_score(final_score, calibration)
    return {
        "ml_score":    round(ml_score,    4),
        "rule_score":  round(rule_score,  4),
        "final_score": round(final_score, 4),
        "risk_band":   risk_band,
    }


def band_for_score(score: float, calibration: Optional[Dict] = None) -> str:
    """Map a final CRS value to a risk band label."""
    if calibration and "thresholds" in calibration:
        t = calibration["thresholds"]
        if score >= t["high"]:
            return "CRITICAL"
        if score >= t["medium"]:
            return "HIGH"
        if score >= t["low"]:
            return "MEDIUM"
        if score >= t["none"]:
            return "LOW"
        return "NONE"
    # fallback fixed thresholds
    for band, threshold in [
        ("CRITICAL", BAND_THRESHOLDS["high"]),
        ("HIGH",     BAND_THRESHOLDS["medium"]),
        ("MEDIUM",   BAND_THRESHOLDS["low"]),
        ("LOW",      BAND_THRESHOLDS["none"]),
    ]:
        if score >= threshold:
            return band
    return "NONE"
