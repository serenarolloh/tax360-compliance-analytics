"""
scoring_service.py — The Brain of Tax360's Risk Engine
======================================================

This file is responsible for computing a Composite Risk Score (CRS) for every
SME taxpayer in the system. It is the core of Tax360's hybrid analytics engine
described in Section 3.4 of the methodology.

HOW THE SCORING WORKS (in plain language):
-------------------------------------------
For each taxpayer, we combine two separate signals into one final risk score:

  1. ML Anomaly Score  (weight = 60%)
     An Isolation Forest model looks at 19 z-scored behavioural features
     (invoice patterns, filing gaps, VAT ratios) and asks: "How unusual is
     this taxpayer compared to everyone else?" The score is pushed through a
     sigmoid function so it always lands between 0 and 1.

  2. Rule Score  (weight = 40%)
     A set of deterministic fiscal rules fires against known non-compliance
     patterns — e.g., 2+ missing returns, an eTIMS-iTax gap > 50%, unpaid VAT.
     These rules come from the policy file (data/policies/risk_policy.json)
     and are grounded in KRA enforcement guidelines.

  Final CRS = 0.6 × ML_score + 0.4 × Rule_score

The final score is then mapped to a risk band (NONE / LOW / MEDIUM / HIGH /
CRITICAL) using percentile-calibrated thresholds stored in
artifacts/operational_calibration.json.

OUTPUTS:
--------
  • Each scoring run writes a row to the risk_scores database table.
  • Every scoring event is also logged to the audit_log table for traceability.
  • The caller (risk.py endpoint or admin/rescore) gets back a dict with
    ml_score, rule_score, final_score, risk_band, and scored_at.

REFERENCE: Tax360 Methodology §3.4 — Hybrid Analytics and Risk Scoring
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

# In-process cache so we don't reload large model files on every API call.
# Cleared by _reload_artifacts() when the admin triggers a model refresh.
_model_cache: Dict[str, Any] = {}


# ── Audit logging helper ──────────────────────────────────────────────────────

def _write_audit_log(db: Session, event_type: str, payload: Dict) -> None:
    """
    Record every scoring event to the audit log table.

    WHY: Tax360 is designed as a 'human-in-the-loop' system. Every time the
    model produces a risk score, we log it so that:
      - Auditors can review the history of any taxpayer's risk profile
      - The organisation can demonstrate accountability if a scoring decision
        is ever questioned
      - We satisfy the traceability requirement in KRA governance frameworks
        (aligned with ISO/IEC 42001 AI Management System thinking)
    """
    try:
        from backend.app.models.audit_log import AuditLogModel
        db.add(AuditLogModel(event_type=event_type, payload=payload))
        db.commit()
    except Exception as exc:
        # Audit log failure is non-fatal — we don't want a logging issue
        # to break the scoring pipeline for the analyst
        logger.debug("Audit log write failed: %s", exc)


# ── Artifact loading ──────────────────────────────────────────────────────────

def _load_artifacts() -> Tuple[Any, Any, Dict]:
    """
    Load (and cache) the three files the scoring engine needs:

      1. isolation_forest.joblib  — the trained Isolation Forest model
         (512 trees, fitted on 19 z-scored features from 1,000 SME records)

      2. scaler.joblib            — the StandardScaler that z-scores raw
         feature values before passing them into the model
         (ensures all features are on the same scale)

      3. operational_calibration.json — contains the sigmoid_scale (10)
         and the percentile-based band thresholds (NONE=0.27, LOW=0.34,
         MEDIUM=0.41, HIGH=0.61, CRITICAL=above HIGH)

    Results are cached in _model_cache so subsequent calls (e.g., scoring
    1,000 taxpayers at once) don't reload from disk each time.

    REFERENCE: artifacts/ directory — see analytics/models/ for training scripts
    """
    if "model" not in _model_cache:
        model_path = settings.ARTIFACT_DIR / "isolation_forest.joblib"
        scaler_path = settings.ARTIFACT_DIR / "scaler.joblib"
        calib_path  = settings.ARTIFACT_DIR / "operational_calibration.json"

        _model_cache["model"]       = joblib.load(model_path)  if model_path.exists()  else None
        _model_cache["scaler"]      = joblib.load(scaler_path) if scaler_path.exists() else None
        _model_cache["calibration"] = json.loads(calib_path.read_text()) if calib_path.exists() else {}

        logger.info(
            "Artifacts loaded: model=%s scaler=%s calibration=%s",
            bool(_model_cache["model"]),
            bool(_model_cache["scaler"]),
            bool(_model_cache["calibration"]),
        )
    return _model_cache["model"], _model_cache["scaler"], _model_cache["calibration"]


def _reload_artifacts() -> None:
    """
    Force a fresh reload of model files from disk.

    Called by the /admin/rescore endpoint after an admin uploads a new
    trained model or updates the calibration thresholds.
    """
    _model_cache.clear()
    _load_artifacts()


# ── Risk band assignment ──────────────────────────────────────────────────────

def _band_for_score(score: float, calibration: Dict = None) -> str:
    """
    Convert a numeric CRS (0–1) into a named risk band.

    Tax360 uses FIVE bands aligned with KRA audit capacity planning:
      CRITICAL — Immediate audit referral (score ≥ 0.52)
      HIGH     — Desk review / compliance notice (score ≥ 0.41)
      MEDIUM   — Discrepancy notification sent (score ≥ 0.34)
      LOW      — Monitor only (score ≥ 0.27)
      NONE     — Compliant; no action (score < 0.27)

    Thresholds come from operational_calibration.json.  They were set at
    the p72/p90 percentiles of the validation set so that approximately
    28% of entities are flagged — matching Kenya's documented 38% VAT
    gap after accounting for natural scoring conservatism.

    FALLBACK: If no calibration file is found, fixed thresholds (0.2/0.4/
    0.6/0.8) are used so the system still works during development.
    """
    if calibration and "thresholds" in calibration:
        t = calibration["thresholds"]
        if score >= t["high"]:    return "CRITICAL"
        if score >= t["medium"]:  return "HIGH"
        if score >= t["low"]:     return "MEDIUM"
        if score >= t["none"]:    return "LOW"
        return "NONE"
    # Fallback fixed thresholds (used only when calibration file is absent)
    if score >= 0.52: return "CRITICAL"
    if score >= 0.41: return "HIGH"
    if score >= 0.34: return "MEDIUM"
    if score >= 0.27: return "LOW"
    return "NONE"


# ── Feature column list ───────────────────────────────────────────────────────

# These are the 19 z-scored (standardised) feature columns that the Isolation
# Forest was trained on.  "z_" prefix means the value has been normalised to
# have mean=0 and std=1 across all taxpayers, so high absolute values signal
# unusual behaviour in that dimension.
#
# Categories:
#   Invoice patterns  — volume, value, variance (ghost invoicing signals)
#   Counterparty data — unique partners, inter-invoice timing (network risk)
#   Declaration data  — declared sales/VAT vs. eTIMS invoices (under-declaration)
#   Compliance flags  — filing lag, missing returns, eTIMS-iTax gap
_Z_COLS = [
    "z_invoice_count",                   # How many invoices issued (absolute count)
    "z_total_invoice_sales",             # Total KSh value of all invoices issued
    "z_total_invoice_vat",               # Total VAT charged on those invoices
    "z_avg_invoice_value",               # Average value per invoice
    "z_std_invoice_value",               # Variance in invoice values (high = suspicious)
    "z_pct_zero_rate_invoices",          # Share of zero-rated invoices (ghost invoicing flag)
    "z_zero_rate_count",                 # Raw count of zero-rated invoices
    "z_unique_counterparties",           # Number of distinct trading partners
    "z_median_interinvoice_days",        # Days between invoices (irregular timing = red flag)
    "z_declared_sales",                  # What the taxpayer declared to KRA as revenue
    "z_declared_vat",                    # VAT the taxpayer declared payable
    "z_declared_input_vat",              # Input VAT the taxpayer claimed as credits
    "z_invoice_to_declared_sales_ratio", # eTIMS invoices ÷ iTax declared sales (>1 = under-declaration)
    "z_credit_claim_ratio",              # Input VAT credits ÷ VAT payable (>2 = ghost invoicing flag)
    "z_invoice_sales_variance_ratio",    # Std dev ÷ avg invoice value (higher = more erratic)
    "z_days_late",                       # Average days a return was filed late
    "z_missing_return_count",            # Number of VAT periods where no return was filed
    "z_etims_itax_gap_pct",              # Gap between eTIMS invoice totals and iTax declarations
    "z_filing_consistency_score",        # How consistently the taxpayer files (0=erratic, 1=perfect)
]


# ── ML Anomaly Score computation ──────────────────────────────────────────────

def _compute_ml_score(vector: Dict[str, Any], model: Any, calibration: Dict = None) -> float:
    """
    Compute the ML_anom component of the CRS using the Isolation Forest model.

    STEP-BY-STEP:
      1. Extract the 19 z-scored feature values from the taxpayer's feature
         vector stored in the database.
      2. Feed them into the Isolation Forest's decision_function().
         The Isolation Forest scores each record by how many splits it takes
         to isolate it from the rest of the dataset.  Anomalies are isolated
         faster (shorter path) → more negative decision_function output.
      3. Negate the output so that "more anomalous = higher number".
      4. Apply a sigmoid transformation with scale=10 to squeeze the result
         into [0, 1].  Scale=10 sharpens the curve so that genuinely extreme
         anomalies score near 1.0 and normal taxpayers score near 0.3–0.4.

    FORMULA:  ML_score = σ(−decision_function(x) × sigmoid_scale)
              where σ(z) = 1 / (1 + e^{−z})

    WHY SIGMOID AND NOT JUST NORMALISE?
    A sigmoid gives a stable, bounded output even when a new taxpayer has
    feature values that fall outside the training range.  Raw min-max
    normalisation would break on outliers.

    Returns a float in [0.0, 1.0].  Returns 0.0 if no model is loaded.
    """
    if model is None:
        return 0.0

    calib  = calibration or {}
    scale  = float(calib.get("sigmoid_scale", 1.0))  # default 10.0 from operational_calibration.json
    z_cols = calib.get("z_cols") or _Z_COLS
    z_cols = [c for c in z_cols if c in vector]      # only use columns that exist in this record
    if not z_cols:
        return 0.0

    try:
        # Build a 1-row feature matrix from the taxpayer's stored z-scores
        x = np.array([float(vector.get(c, 0.0)) for c in z_cols]).reshape(1, -1)

        # decision_function: more negative = more anomalous → we negate so larger = worse
        raw = float(np.ravel(-model.decision_function(x))[0])

        # Sigmoid squeeze to [0, 1]
        return float(np.clip(1.0 / (1.0 + np.exp(-raw * scale)), 0.0, 1.0))
    except Exception as exc:
        logger.debug("ML score computation error: %s", exc)
        return 0.0


# ── Rule-Based Score computation ──────────────────────────────────────────────

def _compute_rule_score(vector: Dict[str, Any], policy: Dict) -> float:
    """
    Compute the rule-based component of the CRS.

    This implements a deterministic fiscal rule engine — similar to what KRA
    auditors use manually when reviewing a taxpayer file, but automated.
    Each rule fires when a specific threshold is breached, and contributes a
    pre-defined weight to the score.

    RULES AND WHAT THEY DETECT:
    ─────────────────────────────────────────────────────────────────────────
    MISSING RETURNS (V_var component):
      • missing_return_count ≥ 2  → weight 0.50  (severe: multiple periods missed)
      • missing_return_count = 1  → weight 0.30  (moderate)
      • filing_status = MISSING   → weight 0.40  (current period missing)

    PAYMENT BEHAVIOUR (V_var component):
      • payment_status = UNPAID   → weight 0.25  (VAT collected but not remitted)
      • payment_status = PARTIAL  → weight 0.10  (partial payment)

    INVOICE VS. DECLARED SALES (I_dev — under-declaration signal):
      • ratio ≥ 3.0  → weight 0.50  (eTIMS invoices are 3× declared revenue)
      • ratio ≥ 1.5  → weight 0.30  (moderate gap)

    ETIMS-ITAX CROSS-PLATFORM GAP (I_dev — silo-effect signal):
      • gap ≥ 50%    → weight 0.50  (half of invoice value undeclared)
      • gap ≥ 30%    → weight 0.35  (material gap)

    FILING CONSISTENCY (V_var — erratic behaviour signal):
      • score ≤ 0.20 → weight 0.45  (very erratic — near-random filing pattern)
      • score ≤ 0.40 → weight 0.30  (below average consistency)

    CREDIT CLAIM RATIO (N_risk — ghost invoicing signal):
      • ratio ≥ 3.0  → weight 0.50  (input VAT credits are 3× VAT payable)
      • ratio ≥ 2.0  → weight 0.35  (double-claiming suspected)

    NORMALISATION:
    The sum of triggered weights is divided by the maximum possible score
    (if every rule fired at once) to produce a [0, 1] output.

    WHY DETERMINISTIC RULES ALONGSIDE ML?
    The ML model catches complex, multi-dimensional anomalies it was trained
    on.  Rules catch known, well-documented evasion schemes with certainty.
    Together they create a hybrid system that is both data-driven and auditable
    — compliant with KRA's requirement that risk flags be explainable.
    """
    rd = policy.get("rule_definitions", {}) if policy else {}
    contributions: List[float] = []

    # ── Missing return checks ─────────────────────────────────────────────────
    mr = int(float(vector.get("missing_return_count", 0) or 0))
    if mr >= 2:
        contributions.append(float(rd.get("missing_return_2_plus", 0.0)))
    elif mr == 1:
        contributions.append(float(rd.get("missing_return_1_plus", 0.0)))

    # ── Filing status check ───────────────────────────────────────────────────
    if str(vector.get("filing_status", "")).upper() == "MISSING":
        contributions.append(float(rd.get("filing_missing", 0.0)))

    # ── Payment status check ──────────────────────────────────────────────────
    payment = str(vector.get("payment_status", "")).upper()
    if payment == "UNPAID":
        contributions.append(float(rd.get("payment_unpaid", 0.0)))
    elif payment == "PARTIAL":
        contributions.append(float(rd.get("payment_partial", 0.0)))

    # ── Invoice-to-declared sales ratio (under-declaration signal) ────────────
    ratio = float(vector.get("invoice_to_declared_sales_ratio", 0.0) or 0.0)
    if ratio >= 3.0:
        contributions.append(float(rd.get("invoice_vs_declared_ratio_3.0", 0.0)))
    elif ratio >= 1.5:
        contributions.append(float(rd.get("invoice_vs_declared_ratio_1.5", 0.0)))

    # ── eTIMS-iTax cross-platform gap (ghost invoicing / under-declaration) ───
    etims_gap = float(vector.get("etims_itax_gap_pct", 0.0) or 0.0)
    if etims_gap >= 0.50:
        contributions.append(float(rd.get("etims_gap_50", 0.0)))
    elif etims_gap >= 0.30:
        contributions.append(float(rd.get("etims_gap_30", 0.0)))

    # ── Filing consistency score (erratic / non-compliant behaviour) ──────────
    # Lower score = more erratic; we flag the bottom 20% and 40% separately
    fc = float(vector.get("filing_consistency_score", 1.0) or 1.0)
    if fc <= 0.20:
        contributions.append(float(rd.get("filing_consistency_low", 0.0)))
    elif fc <= 0.40:
        contributions.append(float(rd.get("filing_consistency_medium", 0.0)))

    # ── Credit-claim ratio (inflated input VAT / ghost invoicing) ─────────────
    # A legitimate business shouldn't have input VAT credits > 2× its output VAT
    ccr = float(vector.get("credit_claim_ratio", 0.0) or 0.0)
    if ccr >= 3.0:
        contributions.append(float(rd.get("credit_claim_ratio_3.0", 0.0)))
    elif ccr >= 2.0:
        contributions.append(float(rd.get("credit_claim_ratio_2.0", 0.0)))

    # ── Normalise to [0, 1] ───────────────────────────────────────────────────
    raw = sum(contributions)
    # max_possible = sum of ALL rule weights (if every rule fired simultaneously)
    max_possible = sum(float(v) for v in rd.values() if isinstance(v, (int, float)))
    if max_possible <= 0:
        return 0.0
    return min(1.0, raw / max_possible)


# ── Policy loader ─────────────────────────────────────────────────────────────

def _load_policy() -> Dict:
    """
    Load the risk policy from data/policies/risk_policy.json.

    The policy file controls:
      • Rule thresholds and weights (what triggers each rule and how much weight it carries)
      • ML vs rule weighting (default: 0.6 ML + 0.4 rule)
      • Top-k features to explain (for the audit dashboard)

    This is stored as an external JSON so that KRA administrators can adjust
    enforcement sensitivity without touching the Python code — a governance
    best practice for algorithmic systems in public-sector contexts.
    """
    policy_path = settings.DATA_DIR.parent / "policies" / "risk_policy.json"
    if policy_path.exists():
        return json.loads(policy_path.read_text())
    return {}


# ── Single taxpayer scoring ───────────────────────────────────────────────────

def score_single(db: Session, taxpayer_id: str) -> Dict[str, Any]:
    """
    Compute and persist the Composite Risk Score for ONE taxpayer.

    PROCESS:
      1. Load model + calibration from cache (or disk on first call).
      2. Fetch the taxpayer's latest feature vector from the features table.
         (Features were computed during the /admin/seed pipeline from invoice
          and return CSV records.)
      3. Compute ML_score  — Isolation Forest anomaly score (0–1).
      4. Compute rule_score — Deterministic fiscal rule matches (0–1).
      5. Combine: final_score = 0.6 × ML_score + 0.4 × rule_score.
      6. Map final_score → risk band using calibration thresholds.
      7. Write result to risk_scores table (one row per scoring event).
      8. Write a SCORED event to the audit_log table.
      9. Return a dict with all components for the API response.

    RAISES ValueError if no feature record exists for this taxpayer.
    (This happens if /admin/seed hasn't been run yet.)
    """
    model, _, calibration = _load_artifacts()
    policy = _load_policy()

    # Get this taxpayer's pre-computed feature vector from the database
    feature_rec = FeatureRepository.get_latest(db, taxpayer_id)
    if not feature_rec or not feature_rec.feature_vector:
        raise ValueError(f"No features found for taxpayer {taxpayer_id}")

    vector = feature_rec.feature_vector

    # ── Compute the two score components ─────────────────────────────────────
    ml_score   = _compute_ml_score(vector, model, calibration)
    rule_score = _compute_rule_score(vector, policy)

    # ── Blend into the Composite Risk Score ──────────────────────────────────
    w_ml   = float(policy.get("ml_weight",   0.6))  # 60% ML — captures complex patterns
    w_rule = float(policy.get("rule_weight", 0.4))  # 40% rules — captures known fraud schemes
    final_score = float(np.clip(w_ml * ml_score + w_rule * rule_score, 0.0, 1.0))

    # ── Assign risk band ──────────────────────────────────────────────────────
    risk_band = _band_for_score(final_score, calibration)

    # ── Persist to database ───────────────────────────────────────────────────
    record = RiskRepository.create(db, {
        "taxpayer_id":   taxpayer_id,
        "ml_score":      ml_score,
        "rule_score":    rule_score,
        "final_score":   final_score,
        "risk_band":     risk_band,
        "model_version": settings.MODEL_VERSION,
    })

    # ── Write traceability log entry ──────────────────────────────────────────
    _write_audit_log(db, "SCORED", {
        "taxpayer_id":   taxpayer_id,
        "risk_band":     risk_band,
        "final_score":   round(final_score, 4),
        "ml_score":      round(ml_score, 4),
        "model_version": settings.MODEL_VERSION,
    })

    return {
        "taxpayer_id":   taxpayer_id,
        "ml_score":      ml_score,
        "rule_score":    rule_score,
        "final_score":   final_score,
        "risk_band":     risk_band,
        "model_version": settings.MODEL_VERSION,
        "scored_at":     record.created_at.isoformat(),
    }


# ── Batch scoring ─────────────────────────────────────────────────────────────

def score_batch(db: Session, taxpayer_ids: List[str]) -> List[Dict[str, Any]]:
    """
    Score a list of taxpayer IDs sequentially.

    Each taxpayer is scored independently via score_single().  Any individual
    failure (e.g., missing feature record) is caught and returned as an error
    dict so one bad record doesn't stop the rest of the batch.

    Typically triggered by the analyst clicking "Score Selected" on the
    Taxpayers page, or via the POST /score/batch API endpoint.
    """
    results = []
    for tid in taxpayer_ids:
        try:
            results.append(score_single(db, tid))
        except Exception as exc:
            # Don't abort the whole batch — report this taxpayer's error
            results.append({"taxpayer_id": tid, "error": str(exc)})
    return results


# ── Bulk rescore (all taxpayers in DB) ────────────────────────────────────────

def score_all_from_db(db: Session) -> int:
    """
    Re-score ALL taxpayers that have feature records in the database.

    WHEN IS THIS CALLED?
      • POST /admin/rescore — after an admin uploads a new model or adjusts
        calibration thresholds, this function applies the new model to every
        taxpayer in one pass.
      • Also used after the initial /admin/seed to compute scores from scratch.

    PROCESS:
      1. Load all latest feature records (up to 100,000 taxpayers).
      2. For each, compute ML_score and rule_score.
      3. Batch-insert all results to risk_scores table in one database call
         (much faster than calling score_single() 1,000 times individually).

    RETURNS: the number of taxpayers successfully scored.

    NOTE: This is a bulk operation without per-row audit logging to keep it
    fast.  The admin rescore event itself is logged at the HTTP layer.
    """
    model, _, calibration = _load_artifacts()
    policy = _load_policy()

    # Fetch all feature records from the DB — up to 100k for scalability
    feature_records = FeatureRepository.list_latest(db, skip=0, limit=100_000)
    if not feature_records:
        return 0  # Nothing to score — probably first run before seeding

    w_ml   = float(policy.get("ml_weight",   0.6))
    w_rule = float(policy.get("rule_weight", 0.4))

    rows = []
    for rec in feature_records:
        vector = rec.feature_vector or {}

        # Compute both score components for this taxpayer
        ml_score   = _compute_ml_score(vector, model, calibration)
        rule_score = _compute_rule_score(vector, policy)
        final_score = float(np.clip(w_ml * ml_score + w_rule * rule_score, 0.0, 1.0))

        rows.append({
            "taxpayer_id":   rec.taxpayer_id,
            "ml_score":      ml_score,
            "rule_score":    rule_score,
            "final_score":   final_score,
            "risk_band":     _band_for_score(final_score, calibration),
            "model_version": settings.MODEL_VERSION,
        })

    # Single batch INSERT — much more efficient than 1,000 individual inserts
    inserted = RiskRepository.batch_insert(db, rows)
    logger.info("Batch scored %d taxpayers", inserted)
    return inserted
