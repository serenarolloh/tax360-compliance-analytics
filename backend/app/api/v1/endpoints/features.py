from __future__ import annotations

from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from backend.app.core.database import get_db
from backend.app.repositories.feature_repository import FeatureRepository
from backend.app.repositories.risk_repository import RiskRepository

router = APIRouter(tags=["features"])


@router.get("/features/{taxpayer_id}")
def get_features(taxpayer_id: str, db: Session = Depends(get_db)):
    record = FeatureRepository.get_latest(db, taxpayer_id)
    if not record:
        raise HTTPException(status_code=404, detail=f"No features for taxpayer {taxpayer_id}")
    return {
        "taxpayer_id": taxpayer_id,
        "computed_at": record.computed_at.isoformat(),
        "features": record.feature_vector or {},
    }


@router.get("/features/{taxpayer_id}/shap")
def get_shap_contributions(
    taxpayer_id: str,
    top_k: int = 8,
    db: Session = Depends(get_db),
):
    """
    Return SHAP-style feature attribution waterfall for a single taxpayer.

    Uses leave-one-out marginal contributions from the Isolation Forest
    decision function to explain which features drove the ML anomaly score
    above or below the population baseline.
    """
    feature_rec = FeatureRepository.get_latest(db, taxpayer_id)
    if not feature_rec or not feature_rec.feature_vector:
        raise HTTPException(status_code=404, detail=f"No features for taxpayer {taxpayer_id}")

    risk_rec = RiskRepository.get_latest(db, taxpayer_id)
    ml_score = float(risk_rec.ml_score) if risk_rec else 0.37

    try:
        from backend.app.services.scoring_service import _load_artifacts
        model, _, calibration = _load_artifacts()
    except Exception:
        model, calibration = None, {}

    from analytics.explainability.shap_placeholder import (
        compute_shap_contributions,
        waterfall_summary,
    )

    contributions = compute_shap_contributions(
        feature_vector=feature_rec.feature_vector,
        model=model,
        calibration=calibration,
        ml_score=ml_score,
        top_k=top_k,
    )
    summary = waterfall_summary(contributions, ml_score)

    return {
        "taxpayer_id": taxpayer_id,
        "ml_score":    ml_score,
        "baseline":    summary["baseline"],
        "top_driver":  summary["top_driver"],
        "waterfall":   summary["steps"],
    }
