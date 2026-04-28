"""
Scoring service – integrates Isolation Forest + rule engine, reads features from DB,
writes results to risk_scores table.
"""
from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Dict, Any, List, Optional, Tuple

import joblib
import numpy as np
import pandas as pd
from sqlalchemy.orm import Session

from backend.app.core.config import settings
from backend.app.repositories.feature_repository import FeatureRepository
from backend.app.repositories.risk_repository import RiskRepository
from backend.app.repositories.taxpayer_repository import TaxpayerRepository

logger = logging.getLogger("tax360.scoring_service")

_model_cache: Dict[str, Any] = {}


def _write_audit_log(db: Session, event_type: str, payload: Dict) -> None:
    try:
        from backend.app.models.audit_log import AuditLogModel
        db.add(AuditLogModel(event_type=event_type, payload=payload))
        db.commit()
    except Exception as exc:
        logger.debug("Audit log write failed: %s", exc)


def _load_artifacts() -> Tuple[Any, Any, Dict]:
    """Load isolation forest model, scaler, and calibration. Cached in-process."""
    if "model" not in _model_cache:
        model_path = settings.ARTIFACT_DIR / "isolation_forest.joblib"
        scaler_path = settings.ARTIFACT_DIR / "scaler.joblib"
        calib_path = settings.ARTIFACT_DIR / "operational_calibration.json"

        _model_cache["model"] = joblib.load(model_path) if model_path.exists() else None
        _model_cache["scaler"] = joblib.load(scaler_path) if scaler_path.exists() else None
        _model_cache["calibration"] = json.loads(calib_path.read_text()) if calib_path.exists() else {}

        logger.info(
            "Artifacts loaded: model=%s scaler=%s calibration=%s",
            bool(_model_cache["model"]),
            bool(_model_cache["scaler"]),
            bool(_model_cache["calibration"]),
        )
    return _model_cache["model"], _model_cache["scaler"], _model_cache["calibration"]


def _reload_artifacts() -> None:
    _model_cache.clear()
    _load_artifacts()


def _band_for_score(score: float, calibration: Dict = None) -> str:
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
    if score >= 0.8:
        return "CRITICAL"
    if score >= 0.6:
        return "HIGH"
    if score >= 0.4:
        return "MEDIUM"
    if score >= 0.2:
        return "LOW"
    return "NONE"


_Z_COLS = [
    "z_invoice_count", "z_total_invoice_sales", "z_total_invoice_vat",
    "z_avg_invoice_value", "z_std_invoice_value", "z_pct_zero_rate_invoices",
    "z_zero_rate_count", "z_unique_counterparties", "z_median_interinvoice_days",
    "z_declared_sales", "z_declared_vat", "z_declared_input_vat",
    "z_invoice_to_declared_sales_ratio", "z_credit_claim_ratio",
    "z_invoice_sales_variance_ratio", "z_days_late", "z_missing_return_count",
    "z_etims_itax_gap_pct", "z_filing_consistency_score",
]


def _compute_ml_score(vector: Dict[str, Any], model: Any, calibration: Dict = None) -> float:
    if model is None:
        return 0.0
    calib = calibration or {}
    scale = float(calib.get("sigmoid_scale", 1.0))
    z_cols = calib.get("z_cols") or _Z_COLS
    z_cols = [c for c in z_cols if c in vector]
    if not z_cols:
        return 0.0
    try:
        x = np.array([float(vector.get(c, 0.0)) for c in z_cols]).reshape(1, -1)
        raw = float(np.ravel(-model.decision_function(x))[0])
        return float(np.clip(1.0 / (1.0 + np.exp(-raw * scale)), 0.0, 1.0))
    except Exception as exc:
        logger.debug("ML score computation error: %s", exc)
        return 0.0


def _compute_rule_score(vector: Dict[str, Any], policy: Dict) -> float:
    rd = policy.get("rule_definitions", {}) if policy else {}
    contributions: List[float] = []

    mr = int(float(vector.get("missing_return_count", 0) or 0))
    if mr >= 2:
        contributions.append(float(rd.get("missing_return_2_plus", 0.0)))
    elif mr == 1:
        contributions.append(float(rd.get("missing_return_1_plus", 0.0)))

    if str(vector.get("filing_status", "")).upper() == "MISSING":
        contributions.append(float(rd.get("filing_missing", 0.0)))

    payment = str(vector.get("payment_status", "")).upper()
    if payment == "UNPAID":
        contributions.append(float(rd.get("payment_unpaid", 0.0)))
    elif payment == "PARTIAL":
        contributions.append(float(rd.get("payment_partial", 0.0)))

    ratio = float(vector.get("invoice_to_declared_sales_ratio", 0.0) or 0.0)
    if ratio >= 3.0:
        contributions.append(float(rd.get("invoice_vs_declared_ratio_3.0", 0.0)))
    elif ratio >= 1.5:
        contributions.append(float(rd.get("invoice_vs_declared_ratio_1.5", 0.0)))

    # eTIMS / iTax cross-platform gap (ghost invoicing / under-declaration signal)
    etims_gap = float(vector.get("etims_itax_gap_pct", 0.0) or 0.0)
    if etims_gap >= 0.50:
        contributions.append(float(rd.get("etims_gap_50", 0.0)))
    elif etims_gap >= 0.30:
        contributions.append(float(rd.get("etims_gap_30", 0.0)))

    # Filing consistency score (low = erratic / non-compliant behaviour)
    fc = float(vector.get("filing_consistency_score", 1.0) or 1.0)
    if fc <= 0.20:
        contributions.append(float(rd.get("filing_consistency_low", 0.0)))
    elif fc <= 0.40:
        contributions.append(float(rd.get("filing_consistency_medium", 0.0)))

    # Credit-claim ratio (inflated input VAT / ghost invoicing)
    ccr = float(vector.get("credit_claim_ratio", 0.0) or 0.0)
    if ccr >= 3.0:
        contributions.append(float(rd.get("credit_claim_ratio_3.0", 0.0)))
    elif ccr >= 2.0:
        contributions.append(float(rd.get("credit_claim_ratio_2.0", 0.0)))

    raw = sum(contributions)
    max_possible = sum(float(v) for v in rd.values() if isinstance(v, (int, float)))
    if max_possible <= 0:
        return 0.0
    return min(1.0, raw / max_possible)


def _load_policy() -> Dict:
    policy_path = settings.DATA_DIR.parent / "policies" / "risk_policy.json"
    if policy_path.exists():
        return json.loads(policy_path.read_text())
    return {}


def score_single(db: Session, taxpayer_id: str) -> Dict[str, Any]:
    """Score a single taxpayer; reads features from DB, writes result to DB."""
    model, _, calibration = _load_artifacts()
    policy = _load_policy()

    feature_rec = FeatureRepository.get_latest(db, taxpayer_id)
    if not feature_rec or not feature_rec.feature_vector:
        raise ValueError(f"No features found for taxpayer {taxpayer_id}")

    vector = feature_rec.feature_vector
    ml_score = _compute_ml_score(vector, model, calibration)
    rule_score = _compute_rule_score(vector, policy)

    w_ml = float(policy.get("ml_weight", 0.6))
    w_rule = float(policy.get("rule_weight", 0.4))
    final_score = float(np.clip(w_ml * ml_score + w_rule * rule_score, 0.0, 1.0))
    # Use ml_score for band: calibrated thresholds were computed on ml_score distribution
    risk_band = _band_for_score(ml_score, calibration)

    record = RiskRepository.create(db, {
        "taxpayer_id": taxpayer_id,
        "ml_score": ml_score,
        "rule_score": rule_score,
        "final_score": final_score,
        "risk_band": risk_band,
        "model_version": settings.MODEL_VERSION,
    })
    _write_audit_log(db, "SCORED", {
        "taxpayer_id": taxpayer_id,
        "risk_band": risk_band,
        "final_score": round(final_score, 4),
        "ml_score": round(ml_score, 4),
        "model_version": settings.MODEL_VERSION,
    })
    return {
        "taxpayer_id": taxpayer_id,
        "ml_score": ml_score,
        "rule_score": rule_score,
        "final_score": final_score,
        "risk_band": risk_band,
        "model_version": settings.MODEL_VERSION,
        "scored_at": record.created_at.isoformat(),
    }


def score_batch(db: Session, taxpayer_ids: List[str]) -> List[Dict[str, Any]]:
    """Batch score multiple taxpayers."""
    results = []
    for tid in taxpayer_ids:
        try:
            results.append(score_single(db, tid))
        except Exception as exc:
            results.append({"taxpayer_id": tid, "error": str(exc)})
    return results


def score_all_from_db(db: Session) -> int:
    """
    Score every taxpayer that has feature records in the DB.
    Useful for initial seeding or scheduled re-scoring.
    """
    model, _, calibration = _load_artifacts()
    policy = _load_policy()

    feature_records = FeatureRepository.list_latest(db, skip=0, limit=100_000)
    if not feature_records:
        return 0

    w_ml = float(policy.get("ml_weight", 0.6))
    w_rule = float(policy.get("rule_weight", 0.4))

    rows = []
    for rec in feature_records:
        vector = rec.feature_vector or {}
        ml_score = _compute_ml_score(vector, model, calibration)
        rule_score = _compute_rule_score(vector, policy)
        final_score = float(np.clip(w_ml * ml_score + w_rule * rule_score, 0.0, 1.0))
        rows.append({
            "taxpayer_id": rec.taxpayer_id,
            "ml_score": ml_score,
            "rule_score": rule_score,
            "final_score": final_score,
            "risk_band": _band_for_score(ml_score, calibration),
            "model_version": settings.MODEL_VERSION,
        })

    inserted = RiskRepository.batch_insert(db, rows)
    logger.info("Batch scored %d taxpayers", inserted)
    return inserted
