from __future__ import annotations

from typing import Optional, List, Dict, Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session

from backend.app.core.database import get_db
from backend.app.repositories.compliance_repository import ComplianceRepository
from backend.app.repositories.taxpayer_repository import TaxpayerRepository
from backend.app.services import compliance_service

router = APIRouter(tags=["compliance"])


class FlagOut(BaseModel):
    id: int
    taxpayer_id: str
    taxpayer_name: Optional[str] = None
    sector: Optional[str] = None
    rule_id: str
    rule_name: str
    category: Optional[str] = None
    severity: str
    score_impact: float
    status: str
    assigned_to: Optional[str] = None
    period: Optional[str] = None
    amount_ksh: Optional[float] = None
    created_at: Optional[str] = None

    class Config:
        from_attributes = True


class AnomalyFlagOut(BaseModel):
    id: str
    taxpayer_id: str
    taxpayer_name: Optional[str] = None
    sector: Optional[str] = None
    anomaly_score: float
    features: List[Dict[str, Any]] = []
    flagged_date: Optional[str] = None
    status: str
    assigned_to: Optional[str] = None

    class Config:
        from_attributes = True


class FlagListResponse(BaseModel):
    items: List[FlagOut]
    total: int
    skip: int
    limit: int


class CatalogItem(BaseModel):
    id: str
    name: str
    category: Optional[str] = None
    severity: str
    triggered_count: int = 0
    avg_impact: float = 0.0
    last_triggered: Optional[str] = None


class EvaluateRequest(BaseModel):
    taxpayer_id: str


def _enrich_flag(flag, db: Session) -> dict:
    tp = TaxpayerRepository.get_by_id(db, flag.taxpayer_id)
    return {
        "id": flag.id,
        "taxpayer_id": flag.taxpayer_id,
        "taxpayer_name": tp.registered_name if tp else flag.taxpayer_id,
        "sector": tp.sector if tp else None,
        "rule_id": flag.rule_id,
        "rule_name": flag.rule_name,
        "category": flag.category,
        "severity": flag.severity,
        "score_impact": flag.score_impact,
        "status": flag.status,
        "assigned_to": flag.assigned_to,
        "period": flag.period,
        "amount_ksh": flag.amount_ksh,
        "created_at": flag.created_at.isoformat() if flag.created_at else None,
    }


@router.post("/compliance/evaluate")
def evaluate(req: EvaluateRequest, db: Session = Depends(get_db)):
    try:
        flags = compliance_service.evaluate_taxpayer(db, req.taxpayer_id)
        return {"taxpayer_id": req.taxpayer_id, "flags_created": len(flags), "flags": flags}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.get("/compliance/results", response_model=FlagListResponse)
def get_results(
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=500),
    taxpayer_id: Optional[str] = None,
    severity: Optional[str] = None,
    status: Optional[str] = None,
    category: Optional[str] = None,
    db: Session = Depends(get_db),
):
    flags, total = ComplianceRepository.list(
        db, skip=skip, limit=limit,
        taxpayer_id=taxpayer_id, severity=severity,
        status=status, category=category,
    )
    items = [_enrich_flag(f, db) for f in flags]
    return FlagListResponse(items=items, total=total, skip=skip, limit=limit)


@router.get("/compliance/anomalies")
def get_anomalies(
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=500),
    status: Optional[str] = None,
    db: Session = Depends(get_db),
):
    from backend.app.repositories.risk_repository import RiskRepository
    from backend.app.repositories.feature_repository import FeatureRepository

    # Feature config: key, label, risk_direction (1=high is risky, -1=low is risky), expected ranges
    _FEAT_CFG = [
        {"key": "etims_itax_gap_pct",             "label": "eTIMS-iTax Invoice Gap",    "dir": 1,  "lo": 0.0, "hi": 1.0,  "w": 0.25},
        {"key": "missing_return_count",            "label": "Missing Returns",            "dir": 1,  "lo": 0.0, "hi": 6.0,  "w": 0.22},
        {"key": "credit_claim_ratio",              "label": "Credit Claim Ratio",         "dir": 1,  "lo": 0.0, "hi": 5.0,  "w": 0.18},
        {"key": "filing_consistency_score",        "label": "Filing Consistency",         "dir": -1, "lo": 0.0, "hi": 1.0,  "w": 0.15},
        {"key": "declared_vs_invoice_variance",    "label": "Declaration Variance",       "dir": 1,  "lo": 0.0, "hi": 2.0,  "w": 0.10},
        {"key": "days_late_avg",                   "label": "Avg Filing Delay (days)",    "dir": 1,  "lo": 0.0, "hi": 90.0, "w": 0.07},
        {"key": "tax_paid_ratio",                  "label": "Tax Payment Ratio",          "dir": -1, "lo": 0.0, "hi": 2.0,  "w": 0.03},
    ]

    flags, total = ComplianceRepository.anomalies(db, skip=skip, limit=limit, status=status)
    items = []
    for flag in flags:
        tp   = TaxpayerRepository.get_by_id(db, flag.taxpayer_id)
        risk = RiskRepository.get_latest(db, flag.taxpayer_id)
        feat = FeatureRepository.get_latest(db, flag.taxpayer_id)

        anomaly_score = round(risk.ml_score if risk else flag.score_impact, 4)
        baseline      = 0.37  # population avg ML score

        # Compute pseudo-SHAP contributions from feature vector
        fvec = feat.feature_vector if feat else {}
        contributions = []
        for fc in _FEAT_CFG:
            val = float(fvec.get(fc["key"], 0.0) or 0.0)
            norm = (val - fc["lo"]) / max(1e-6, fc["hi"] - fc["lo"])  # 0–1
            raw_contrib = fc["dir"] * (norm - 0.5) * 2.0 * fc["w"]   # signed contribution
            contributions.append({
                "name":         fc["key"],
                "label":        fc["label"],
                "value":        round(val, 4),
                "contribution": round(raw_contrib * (anomaly_score - baseline + 0.01), 4),
            })
        contributions.sort(key=lambda x: abs(x["contribution"]), reverse=True)

        items.append({
            "id":            f"AF-{str(flag.id).zfill(8)}",
            "taxpayer_id":   flag.taxpayer_id,
            "taxpayer_name": tp.registered_name if tp else flag.taxpayer_id,
            "sector":        tp.sector if tp else None,
            "region":        tp.region if tp else None,
            "anomaly_score": anomaly_score,
            "baseline_score": baseline,
            "features":      contributions,
            "flagged_date":  flag.created_at.strftime("%d %b %Y") if flag.created_at else None,
            "status":        flag.status,
            "assigned_to":   flag.assigned_to,
        })
    return {"items": items, "total": total}


@router.get("/compliance/catalog", response_model=List[CatalogItem])
def get_catalog(db: Session = Depends(get_db)):
    db_stats = ComplianceRepository.catalog_stats(db)
    if db_stats:
        return [CatalogItem(**item) for item in db_stats]
    # Fallback: return static catalog with zero counts when DB has no data yet
    return [
        CatalogItem(**{**r, "triggered_count": 0, "avg_impact": 0.0})
        for r in compliance_service.get_catalog()
    ]


@router.patch("/compliance/flags/{flag_id}")
def update_flag(
    flag_id: int,
    status: Optional[str] = None,
    assigned_to: Optional[str] = None,
    db: Session = Depends(get_db),
):
    flag = ComplianceRepository.update_status(db, flag_id, status=status or "New", assigned_to=assigned_to)
    if not flag:
        raise HTTPException(status_code=404, detail=f"Flag {flag_id} not found")
    return _enrich_flag(flag, db)
