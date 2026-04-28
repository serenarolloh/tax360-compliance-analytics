from __future__ import annotations

from typing import Optional, List, Dict, Any

from fastapi import APIRouter, Depends, HTTPException, Query, Body
from pydantic import BaseModel
from sqlalchemy.orm import Session

from backend.app.core.database import get_db
from backend.app.repositories.risk_repository import RiskRepository
from backend.app.repositories.taxpayer_repository import TaxpayerRepository
from backend.app.services import scoring_service

router = APIRouter(tags=["risk"])


class ScoreRequest(BaseModel):
    taxpayer_id: str


class BatchScoreRequest(BaseModel):
    taxpayer_ids: List[str]


class ScoreOut(BaseModel):
    taxpayer_id: str
    ml_score: float
    rule_score: float
    final_score: float
    risk_band: str
    model_version: str = "1.0"
    scored_at: Optional[str] = None
    error: Optional[str] = None


class TopRiskItem(BaseModel):
    id: str
    name: str
    sector: Optional[str] = None
    risk_score: float
    violations: int = 0
    risk_band: str


class RiskDistribution(BaseModel):
    counts: Dict[str, int]
    total: int


@router.post("/score", response_model=ScoreOut)
def score_taxpayer(req: ScoreRequest, db: Session = Depends(get_db)):
    try:
        result = scoring_service.score_single(db, req.taxpayer_id)
        return ScoreOut(**result)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Scoring failed: {exc}")


@router.post("/score/batch", response_model=List[ScoreOut])
def score_batch(req: BatchScoreRequest, db: Session = Depends(get_db)):
    if not req.taxpayer_ids:
        raise HTTPException(status_code=400, detail="taxpayer_ids list is empty")
    results = scoring_service.score_batch(db, req.taxpayer_ids)
    return [ScoreOut(**r) for r in results]


@router.get("/score/top-risk", response_model=List[TopRiskItem])
def top_risk(
    limit: int = Query(20, ge=1, le=1000),
    risk_band: Optional[str] = None,
    db: Session = Depends(get_db),
):
    from backend.app.repositories.compliance_repository import ComplianceRepository
    scores = RiskRepository.top_risk(db, limit=limit, risk_band=risk_band)
    items = []
    for s in scores:
        tp = TaxpayerRepository.get_by_id(db, s.taxpayer_id)
        violations = len(ComplianceRepository.list_for_taxpayer(db, s.taxpayer_id))
        items.append(TopRiskItem(
            id=s.taxpayer_id,
            name=tp.registered_name if tp else s.taxpayer_id,
            sector=tp.sector if tp else None,
            risk_score=round(s.final_score, 4),
            violations=violations,
            risk_band=s.risk_band,
        ))
    return items


@router.get("/score/distribution", response_model=RiskDistribution)
def risk_distribution(db: Session = Depends(get_db)):
    raw = RiskRepository.distribution(db)
    counts = {
        "critical": raw.get("CRITICAL", 0),
        "high": raw.get("HIGH", 0),
        "medium": raw.get("MEDIUM", 0),
        "low": raw.get("LOW", 0),
        "none": raw.get("NONE", 0),
    }
    return RiskDistribution(counts=counts, total=sum(counts.values()))


@router.get("/score/history/{taxpayer_id}")
def score_history(
    taxpayer_id: str,
    limit: int = Query(12, ge=1, le=60),
    db: Session = Depends(get_db),
):
    records = RiskRepository.get_history(db, taxpayer_id, limit=limit)
    if not records:
        raise HTTPException(status_code=404, detail=f"No score history for {taxpayer_id}")
    return [
        {
            "date": r.created_at.strftime("%b %y"),
            "score": round(r.final_score, 4),
            "ml_score": round(r.ml_score, 4),
            "rule_score": round(r.rule_score, 4),
            "risk_band": r.risk_band,
        }
        for r in reversed(records)
    ]


@router.get("/score/{taxpayer_id}", response_model=ScoreOut)
def get_latest_score(taxpayer_id: str, db: Session = Depends(get_db)):
    record = RiskRepository.get_latest(db, taxpayer_id)
    if not record:
        raise HTTPException(status_code=404, detail=f"No score for taxpayer {taxpayer_id}")
    return ScoreOut(
        taxpayer_id=record.taxpayer_id,
        ml_score=record.ml_score,
        rule_score=record.rule_score,
        final_score=record.final_score,
        risk_band=record.risk_band,
        model_version=record.model_version,
        scored_at=record.created_at.isoformat(),
    )
