"""
Synthetic data service – loads generated data into PostgreSQL DB.
Wraps tax360_synthetic_generator.py and runs the full pipeline.
"""
from __future__ import annotations

import logging
import sys
from pathlib import Path
from typing import Optional

import pandas as pd
from sqlalchemy.orm import Session

from backend.app.repositories.taxpayer_repository import TaxpayerRepository

logger = logging.getLogger("tax360.synthetic_data_service")


def seed_score_history(db: Session, n_months: int = 12, seed: int = 42,
                       clear_existing: bool = False) -> int:
    """
    Backfill synthetic monthly risk-score history for every taxpayer that has a
    current score.  Generates n_months-1 additional rows per taxpayer, each
    backdated by one calendar month, with realistic score drift and noise.

    When clear_existing=True, deletes all history rows older than 1 hour so the
    backfill starts clean (preserving only the latest scored rows).

    Returns the number of rows inserted.
    """
    import json
    import random
    from datetime import datetime, timezone, timedelta
    from backend.app.repositories.risk_repository import RiskRepository
    from backend.app.core.config import settings

    rng = random.Random(seed + 99)

    # Load calibrated thresholds for consistent banding
    calib_path = settings.ARTIFACT_DIR / "operational_calibration.json"
    calibration = json.loads(calib_path.read_text()) if calib_path.exists() else {}
    thresholds = calibration.get("thresholds", {})

    def _band(fs: float) -> str:
        # Band on FINAL SCORE (0.6×ml + 0.4×rule), not just ml_score.
        # Thresholds must match operational_calibration.json and scoring_service._band_for_score.
        if thresholds:
            if fs >= thresholds.get("high",   0.52):   return "CRITICAL"
            if fs >= thresholds.get("medium", 0.4055): return "HIGH"
            if fs >= thresholds.get("low",    0.3409): return "MEDIUM"
            if fs >= thresholds.get("none",   0.2702): return "LOW"
            return "NONE"
        # fallback (no calibration file)
        if fs >= 0.52: return "CRITICAL"
        if fs >= 0.41: return "HIGH"
        if fs >= 0.34: return "MEDIUM"
        if fs >= 0.27: return "LOW"
        return "NONE"

    if clear_existing:
        from backend.app.models.risk_score import RiskScoreModel
        cutoff = datetime.now(timezone.utc) - timedelta(hours=1)
        deleted = (
            db.query(RiskScoreModel)
            .filter(RiskScoreModel.created_at < cutoff.replace(tzinfo=None))
            .delete(synchronize_session=False)
        )
        db.commit()
        logger.info("seed_score_history: cleared %d stale history rows", deleted)

    # Fetch every taxpayer's latest (current) score
    current_scores = RiskRepository.top_risk(db, limit=100_000)
    if not current_scores:
        logger.warning("seed_score_history: no current scores found – run scoring first")
        return 0

    now = datetime.now(timezone.utc)
    rows = []

    for rec in current_scores:
        ml   = rec.ml_score
        rule = rec.rule_score

        # Drift is driven by ml_score (the calibrated anomaly signal)
        drift_per_month = rng.gauss(0.0, 0.015) + (ml - 0.5) * 0.008

        for month_back in range(1, n_months):
            ml_s   = max(0.0, min(1.0, ml   - drift_per_month * month_back + rng.gauss(0, 0.025)))
            rule_s = max(0.0, min(1.0, rule + rng.gauss(0, 0.030)))
            fs     = round(0.6 * ml_s + 0.4 * rule_s, 4)
            ts     = now - timedelta(days=30 * month_back)

            rows.append({
                "taxpayer_id":   rec.taxpayer_id,
                "ml_score":      round(ml_s,   4),
                "rule_score":    round(rule_s,  4),
                "final_score":   fs,
                "risk_band":     _band(fs),
                "model_version": "1.0",
                "created_at":    ts.replace(tzinfo=None),
            })

    from backend.app.repositories.risk_repository import RiskRepository as _RR
    inserted = _RR.batch_insert(db, rows)
    logger.info("seed_score_history: inserted %d historical score rows (%d taxpayers, %d months)",
                inserted, len(current_scores), n_months - 1)
    return inserted

# Ensure project root is importable
_ROOT = Path(__file__).resolve().parents[4]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))


def _taxpayer_row_to_db(row: pd.Series) -> dict:
    def _safe(val, default=None):
        import math
        if val is None:
            return default
        try:
            if isinstance(val, float) and math.isnan(val):
                return default
        except Exception:
            pass
        return val

    return {
        "taxpayer_id": str(row["taxpayer_id"]),
        "registered_name": str(row.get("registered_name", "")),
        "sector": _safe(row.get("sector")),
        "turnover_band": _safe(row.get("turnover_band")),
        "region": _safe(row.get("region")),
        "registration_date": pd.to_datetime(row.get("registration_date"), errors="coerce").date()
        if row.get("registration_date") else None,
        "active": bool(row.get("active", True)),
        "has_permanent_home_in_kenya": bool(row.get("has_permanent_home_in_kenya", False)),
        "days_present_current_year": int(row.get("days_present_in_kenya_current_year", 0) or 0),
        "average_days_present_last_two_years": _safe(
            row.get("average_days_present_last_two_years"), default=None
        ),
    }


def seed_from_generator(
    db: Session,
    n_taxpayers: int = 1000,
    n_invoices: int = 20000,
    seed: int = 42,
    base_dir: str = "data/sample",
    clear_existing: bool = False,
) -> dict:
    """
    Generate synthetic data, insert taxpayers into DB, run feature engineering,
    run scoring, and run compliance evaluation.
    Returns a summary dict.
    """
    from tax360_synthetic_generator import (
        generate_taxpayers,
        generate_invoices,
        generate_returns,
        generate_compliance,
        generate_labels,
    )
    import os

    logger.info("Generating synthetic dataset: n=%d invoices=%d seed=%d", n_taxpayers, n_invoices, seed)

    if clear_existing:
        from backend.app.core.database import SessionLocal
        # Truncate tables in FK-safe order
        from sqlalchemy import text
        db.execute(text("TRUNCATE compliance_flags, risk_scores, features, taxpayers RESTART IDENTITY CASCADE"))
        db.commit()
        logger.info("Cleared existing data.")

    taxpayers_df = generate_taxpayers(N=n_taxpayers, seed=seed)
    invoices_df = generate_invoices(taxpayers_df, M=n_invoices, seed=seed)
    returns_df = generate_returns(taxpayers_df, seed=seed, invoices=invoices_df)
    compliance_df = generate_compliance(taxpayers_df, returns_df, seed=seed)
    labels_df = generate_labels(taxpayers_df, seed=seed)

    # Write CSVs for feature_engineering.py (it reads from files)
    os.makedirs(base_dir, exist_ok=True)
    taxpayers_df.to_csv(f"{base_dir}/taxpayers_sample.csv", index=False)
    invoices_df.to_csv(f"{base_dir}/invoices_sample.csv", index=False)
    returns_df.to_csv(f"{base_dir}/returns_sample.csv", index=False)
    compliance_df.to_csv(f"{base_dir}/compliance_sample.csv", index=False)
    labels_df.to_csv(f"{base_dir}/labels_sample.csv", index=False)
    logger.info("Synthetic CSVs written to %s", base_dir)

    # Insert taxpayers into DB
    rows = [_taxpayer_row_to_db(row) for _, row in taxpayers_df.iterrows()]
    inserted = TaxpayerRepository.batch_upsert(db, rows)
    logger.info("Taxpayers upserted: %d", inserted)

    # Feature engineering pipeline
    from backend.app.services.feature_service import FeatureService
    n_features = FeatureService.run_and_persist_from_csvs(db, base_dir=base_dir)
    logger.info("Features persisted: %d", n_features)

    # Risk scoring
    from backend.app.services.scoring_service import score_all_from_db
    n_scored = score_all_from_db(db)
    logger.info("Risk scores computed: %d", n_scored)

    # Compliance evaluation
    from backend.app.services.compliance_service import evaluate_all
    n_flags = evaluate_all(db)
    logger.info("Compliance flags created: %d", n_flags)

    # Backfill 12-month score history so charts have meaningful trends
    n_history = seed_score_history(db, n_months=12, seed=seed)

    return {
        "taxpayers_inserted": inserted,
        "features_persisted": n_features,
        "risk_scores_computed": n_scored,
        "compliance_flags_created": n_flags,
        "history_rows_inserted": n_history,
    }


def seed_from_existing_csvs(db: Session, base_dir: str = "data/sample",
                             clear_existing: bool = False) -> dict:
    """
    Skip generation – read existing CSVs from base_dir, insert to DB and run pipelines.
    Useful when CSVs already exist.
    """
    import os
    from sqlalchemy import text

    taxpayers_path = os.path.join(base_dir, "taxpayers_sample.csv")
    if not os.path.exists(taxpayers_path):
        raise FileNotFoundError(f"taxpayers_sample.csv not found in {base_dir}")

    if clear_existing:
        db.execute(text(
            "TRUNCATE compliance_flags, risk_scores, features, taxpayers RESTART IDENTITY CASCADE"
        ))
        db.commit()
        logger.info("seed_from_existing_csvs: cleared all tables")

    taxpayers_df = pd.read_csv(taxpayers_path, dtype={"taxpayer_id": str})
    rows = [_taxpayer_row_to_db(row) for _, row in taxpayers_df.iterrows()]
    inserted = TaxpayerRepository.batch_upsert(db, rows)
    logger.info("Taxpayers upserted from CSV: %d", inserted)

    from backend.app.services.feature_service import FeatureService
    n_features = FeatureService.run_and_persist_from_csvs(db, base_dir=base_dir)

    from backend.app.services.scoring_service import score_all_from_db
    n_scored = score_all_from_db(db)

    from backend.app.services.compliance_service import evaluate_all
    n_flags = evaluate_all(db)

    n_history = seed_score_history(db, n_months=12)

    return {
        "taxpayers_inserted": inserted,
        "features_persisted": n_features,
        "risk_scores_computed": n_scored,
        "compliance_flags_created": n_flags,
        "history_rows_inserted": n_history,
    }
