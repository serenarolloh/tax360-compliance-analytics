from __future__ import annotations

from typing import Optional, List, Any, Dict

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session

from backend.app.core.database import get_db
from backend.app.repositories.taxpayer_repository import TaxpayerRepository
from backend.app.repositories.risk_repository import RiskRepository
from backend.app.repositories.compliance_repository import ComplianceRepository

router = APIRouter(tags=["taxpayers"])


class TaxpayerOut(BaseModel):
    id: str
    pin: str
    name: str
    sector: Optional[str] = None
    region: Optional[str] = None
    risk_score: float = 0.0
    risk_band: Optional[str] = None
    violations: int = 0
    last_filed: Optional[str] = None
    status: str = "Active"
    tax_types: List[str] = ["VAT", "PAYE"]
    turnover_band: Optional[str] = None
    active: bool = True

    class Config:
        from_attributes = True


class TaxpayerDetail(TaxpayerOut):
    registered_name: Optional[str] = None
    registration_date: Optional[str] = None
    has_permanent_home_in_kenya: bool = False
    days_present_current_year: int = 0


class TaxpayerListResponse(BaseModel):
    items: List[TaxpayerOut]
    total: int
    skip: int
    limit: int


def _enrich(t, db: Session) -> dict:
    risk = RiskRepository.get_latest(db, t.taxpayer_id)
    violations = len(ComplianceRepository.list_for_taxpayer(db, t.taxpayer_id))
    return {
        "id": t.taxpayer_id,
        "pin": t.taxpayer_id,
        "name": t.registered_name,
        "sector": t.sector,
        "region": t.region,
        "risk_score": round(risk.final_score, 4) if risk else 0.0,
        "risk_band":  risk.risk_band.lower() if risk and risk.risk_band else "none",
        "violations": violations,
        "last_filed": t.registration_date.isoformat() if t.registration_date else None,
        "status": "Active" if t.active else "Inactive",
        "tax_types": ["VAT", "PAYE"],
        "turnover_band": t.turnover_band,
        "active": t.active,
    }


@router.get("", response_model=TaxpayerListResponse)
def list_taxpayers(
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=500),
    sector: Optional[str] = None,
    region: Optional[str] = None,
    active: Optional[bool] = None,
    q: Optional[str] = None,
    db: Session = Depends(get_db),
):
    rows, total = TaxpayerRepository.list(
        db, skip=skip, limit=limit,
        sector=sector, region=region, active=active, search=q
    )
    items = [_enrich(t, db) for t in rows]
    return TaxpayerListResponse(items=items, total=total, skip=skip, limit=limit)


@router.get("/search")
def search_taxpayers(
    q: str = Query(..., min_length=1),
    limit: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
):
    rows = TaxpayerRepository.search(db, q, limit=limit)
    return [
        {
            "id": t.taxpayer_id,
            "name": t.registered_name,
            "sector": t.sector,
            "region": t.region,
            "turnover_band": t.turnover_band,
        }
        for t in rows
    ]


@router.get("/{taxpayer_id}", response_model=TaxpayerDetail)
def get_taxpayer(taxpayer_id: str, db: Session = Depends(get_db)):
    t = TaxpayerRepository.get_by_id(db, taxpayer_id)
    if not t:
        raise HTTPException(status_code=404, detail=f"Taxpayer {taxpayer_id} not found")
    base = _enrich(t, db)
    base.update({
        "registered_name": t.registered_name,
        "registration_date": t.registration_date.isoformat() if t.registration_date else None,
        "has_permanent_home_in_kenya": t.has_permanent_home_in_kenya,
        "days_present_current_year": t.days_present_current_year,
    })
    return base
