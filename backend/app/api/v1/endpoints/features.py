from __future__ import annotations

from typing import Optional, Dict, Any

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from backend.app.core.database import get_db
from backend.app.repositories.feature_repository import FeatureRepository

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
