from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func as sqlfunc
from sqlalchemy.orm import Session

from backend.app.core.database import get_db
from backend.app.repositories.taxpayer_repository import TaxpayerRepository
from backend.app.repositories.risk_repository import RiskRepository

router = APIRouter(tags=["analytics"])


def _latest_subq(db, RiskScoreModel):
    """Subquery: latest created_at per taxpayer."""
    return (
        db.query(
            RiskScoreModel.taxpayer_id,
            sqlfunc.max(RiskScoreModel.created_at).label("max_dt"),
        )
        .group_by(RiskScoreModel.taxpayer_id)
        .subquery()
    )


@router.get("/analytics/summary")
def analytics_summary(db: Session = Depends(get_db)):
    from backend.app.models.compliance_flag import ComplianceFlagModel

    total_taxpayers = TaxpayerRepository.count(db)
    distribution    = RiskRepository.distribution(db)
    avg_score       = RiskRepository.avg_score(db)

    flagged_count  = distribution.get("CRITICAL", 0) + distribution.get("HIGH", 0)
    total_scored   = sum(distribution.values()) or 1
    compliance_rate = 1.0 - (flagged_count / max(1, total_scored))

    rev_row = (
        db.query(sqlfunc.sum(ComplianceFlagModel.amount_ksh))
        .filter(
            ComplianceFlagModel.severity.in_(["critical", "high"]),
            ComplianceFlagModel.amount_ksh.isnot(None),
        )
        .scalar()
    )
    revenue_at_risk = float(rev_row or 0)

    return {
        "total_taxpayers":  total_taxpayers,
        "flagged_count":    flagged_count,
        "compliance_rate":  round(compliance_rate, 4),
        "avg_risk_score":   round(avg_score, 4),
        "delta_flagged":    0.0,
        "delta_compliance": 0.0,
        "revenue_at_risk":  round(revenue_at_risk, 2),
        "risk_distribution": {
            "critical": distribution.get("CRITICAL", 0),
            "high":     distribution.get("HIGH",     0),
            "medium":   distribution.get("MEDIUM",   0),
            "low":      distribution.get("LOW",      0),
            "none":     distribution.get("NONE",     0),
        },
    }


@router.get("/analytics/trends")
def analytics_trends(
    period: str = Query("30d", description="30d | 90d | 1y"),
    db: Session = Depends(get_db),
):
    from backend.app.models.risk_score import RiskScoreModel

    days_map = {"30d": 30, "90d": 90, "1y": 365}
    days  = days_map.get(period, 30)
    since = (datetime.now(timezone.utc) - timedelta(days=days)).replace(tzinfo=None)

    rows = (
        db.query(
            sqlfunc.date_trunc("day", RiskScoreModel.created_at).label("day"),
            sqlfunc.avg(RiskScoreModel.ml_score).label("avg_score"),
            sqlfunc.count(RiskScoreModel.id).label("count"),
        )
        .filter(RiskScoreModel.created_at >= since)
        .group_by("day")
        .order_by("day")
        .all()
    )

    return [
        {
            "date":      r.day.strftime("%d %b") if r.day else "",
            "avg_score": round(float(r.avg_score), 4) if r.avg_score else 0.0,
            "count":     r.count,
        }
        for r in rows
    ]


@router.get("/analytics/sector-breakdown")
def sector_breakdown(db: Session = Depends(get_db)):
    from backend.app.models.taxpayer import TaxpayerModel
    from backend.app.models.risk_score import RiskScoreModel

    subq = _latest_subq(db, RiskScoreModel)
    rows = (
        db.query(
            TaxpayerModel.sector,
            sqlfunc.avg(RiskScoreModel.ml_score).label("avg_score"),
            sqlfunc.count(TaxpayerModel.id).label("count"),
        )
        .join(subq, TaxpayerModel.taxpayer_id == subq.c.taxpayer_id)
        .join(
            RiskScoreModel,
            (RiskScoreModel.taxpayer_id == subq.c.taxpayer_id)
            & (RiskScoreModel.created_at == subq.c.max_dt),
        )
        .group_by(TaxpayerModel.sector)
        .order_by(sqlfunc.avg(RiskScoreModel.ml_score).desc())
        .all()
    )
    return [
        {
            "sector":    r.sector or "Unknown",
            "avg_score": round(float(r.avg_score), 4) if r.avg_score else 0.0,
            "count":     r.count,
        }
        for r in rows
    ]


@router.get("/analytics/turnover-breakdown")
def turnover_breakdown(db: Session = Depends(get_db)):
    from backend.app.models.taxpayer import TaxpayerModel
    from backend.app.models.risk_score import RiskScoreModel

    _ORDER = {"micro": 0, "small": 1, "medium": 2, "large": 3}

    subq = _latest_subq(db, RiskScoreModel)
    rows = (
        db.query(
            TaxpayerModel.turnover_band,
            sqlfunc.avg(RiskScoreModel.ml_score).label("avg_score"),
            sqlfunc.count(TaxpayerModel.id).label("count"),
        )
        .join(subq, TaxpayerModel.taxpayer_id == subq.c.taxpayer_id)
        .join(
            RiskScoreModel,
            (RiskScoreModel.taxpayer_id == subq.c.taxpayer_id)
            & (RiskScoreModel.created_at == subq.c.max_dt),
        )
        .group_by(TaxpayerModel.turnover_band)
        .all()
    )
    result = [
        {
            "turnover_band": (r.turnover_band or "Unknown").title(),
            "avg_score":     round(float(r.avg_score), 4) if r.avg_score else 0.0,
            "count":         r.count,
        }
        for r in rows
    ]
    result.sort(key=lambda x: _ORDER.get(x["turnover_band"].lower(), 99))
    return result


@router.get("/analytics/band-trends")
def band_trends(
    n_months: int = Query(12, ge=2, le=24),
    db: Session = Depends(get_db),
):
    """Monthly risk band distribution over the past n_months."""
    from backend.app.models.risk_score import RiskScoreModel

    since = (datetime.now(timezone.utc) - timedelta(days=30 * n_months)).replace(tzinfo=None)

    rows = (
        db.query(
            sqlfunc.date_trunc("month", RiskScoreModel.created_at).label("month"),
            RiskScoreModel.risk_band,
            sqlfunc.count(RiskScoreModel.id).label("count"),
        )
        .filter(RiskScoreModel.created_at >= since)
        .group_by("month", RiskScoreModel.risk_band)
        .order_by("month")
        .all()
    )

    months: dict = {}
    for r in rows:
        if r.month:
            key = r.month.strftime("%b %y")
            if key not in months:
                months[key] = {
                    "month":    key,
                    "critical": 0,
                    "high":     0,
                    "medium":   0,
                    "low":      0,
                    "none":     0,
                }
            band = (r.risk_band or "none").lower()
            if band in months[key]:
                months[key][band] = r.count

    return list(months.values())


@router.get("/analytics/compliance-summary")
def compliance_summary(db: Session = Depends(get_db)):
    """Compliance flags grouped by category and severity."""
    from backend.app.models.compliance_flag import ComplianceFlagModel

    rows = (
        db.query(
            ComplianceFlagModel.category,
            ComplianceFlagModel.severity,
            sqlfunc.count(ComplianceFlagModel.id).label("count"),
            sqlfunc.avg(ComplianceFlagModel.score_impact).label("avg_impact"),
        )
        .group_by(ComplianceFlagModel.category, ComplianceFlagModel.severity)
        .order_by(sqlfunc.count(ComplianceFlagModel.id).desc())
        .all()
    )
    return [
        {
            "category":   r.category or "unknown",
            "severity":   r.severity or "low",
            "count":      r.count,
            "avg_impact": round(float(r.avg_impact or 0), 3),
        }
        for r in rows
    ]


@router.get("/analytics/risk-map")
def risk_map(db: Session = Depends(get_db)):
    """Risk density matrix: average ML score per sector × region cell."""
    from backend.app.models.taxpayer import TaxpayerModel
    from backend.app.models.risk_score import RiskScoreModel

    subq = _latest_subq(db, RiskScoreModel)
    rows = (
        db.query(
            TaxpayerModel.sector,
            TaxpayerModel.region,
            sqlfunc.avg(RiskScoreModel.ml_score).label("avg_score"),
            sqlfunc.count(TaxpayerModel.id).label("count"),
        )
        .join(subq, TaxpayerModel.taxpayer_id == subq.c.taxpayer_id)
        .join(
            RiskScoreModel,
            (RiskScoreModel.taxpayer_id == subq.c.taxpayer_id)
            & (RiskScoreModel.created_at == subq.c.max_dt),
        )
        .group_by(TaxpayerModel.sector, TaxpayerModel.region)
        .all()
    )
    return [
        {
            "sector":    r.sector or "Unknown",
            "region":    r.region or "Unknown",
            "avg_score": round(float(r.avg_score), 4) if r.avg_score else 0.0,
            "count":     r.count,
        }
        for r in rows
    ]


@router.get("/analytics/network-centrality")
def network_centrality(db: Session = Depends(get_db)):
    """Taxpayers ranked by relational risk centrality within suspicious clusters."""
    from backend.app.models.taxpayer import TaxpayerModel
    from backend.app.models.risk_score import RiskScoreModel
    from backend.app.models.compliance_flag import ComplianceFlagModel

    subq = _latest_subq(db, RiskScoreModel)
    risk_rows = (
        db.query(
            TaxpayerModel.taxpayer_id,
            TaxpayerModel.registered_name,
            TaxpayerModel.sector,
            TaxpayerModel.region,
            RiskScoreModel.ml_score,
            RiskScoreModel.final_score,
            RiskScoreModel.risk_band,
        )
        .join(subq, TaxpayerModel.taxpayer_id == subq.c.taxpayer_id)
        .join(
            RiskScoreModel,
            (RiskScoreModel.taxpayer_id == subq.c.taxpayer_id)
            & (RiskScoreModel.created_at == subq.c.max_dt),
        )
        .filter(RiskScoreModel.risk_band.in_(["CRITICAL", "HIGH", "MEDIUM"]))
        .order_by(RiskScoreModel.ml_score.desc())
        .limit(100)
        .all()
    )

    tp_ids = [r.taxpayer_id for r in risk_rows]
    flag_rows = (
        db.query(ComplianceFlagModel.taxpayer_id, ComplianceFlagModel.category)
        .filter(ComplianceFlagModel.taxpayer_id.in_(tp_ids))
        .all()
    )

    tp_categories: dict = {}
    for flag in flag_rows:
        tp_categories.setdefault(flag.taxpayer_id, set()).add(flag.category)

    result = []
    for r in risk_rows:
        cats_a = tp_categories.get(r.taxpayer_id, set())
        centrality = 0
        for other_id, cats_b in tp_categories.items():
            if other_id != r.taxpayer_id:
                shared = len(cats_a & cats_b)
                if shared >= 2:
                    centrality += shared
        result.append({
            "taxpayer_id":          r.taxpayer_id,
            "name":                 r.registered_name,
            "sector":               r.sector or "Unknown",
            "region":               r.region or "Unknown",
            "risk_score":           round(float(r.ml_score), 4),
            "final_score":          round(float(r.final_score), 4),
            "risk_band":            r.risk_band,
            "violation_categories": sorted(cats_a),
            "centrality_score":     centrality,
        })

    result.sort(key=lambda x: (-x["centrality_score"], -x["risk_score"]))
    return result[:50]


@router.get("/audit-trail")
def audit_trail(
    limit: int = Query(100, ge=1, le=500),
    skip: int = Query(0, ge=0),
    event_type: Optional[str] = Query(None, description="SCORED | FLAG_CREATED | all"),
    taxpayer_id: Optional[str] = None,
    db: Session = Depends(get_db),
):
    """Unified audit trail: scoring events + compliance flag events merged by time."""
    from backend.app.models.risk_score import RiskScoreModel
    from backend.app.models.compliance_flag import ComplianceFlagModel

    events: list = []

    # ── Scoring events ────────────────────────────────────────────
    if event_type in (None, "SCORED"):
        score_q = db.query(RiskScoreModel).order_by(RiskScoreModel.created_at.desc())
        if taxpayer_id:
            score_q = score_q.filter(RiskScoreModel.taxpayer_id == taxpayer_id)
        for rs in score_q.limit(300).all():
            events.append({
                "event_type":    "SCORED",
                "taxpayer_id":   rs.taxpayer_id,
                "taxpayer_name": None,
                "detail":        f"Risk band: {rs.risk_band} · Score: {rs.final_score:.3f}",
                "metadata": {
                    "risk_band":   rs.risk_band,
                    "final_score": round(float(rs.final_score), 4),
                    "ml_score":    round(float(rs.ml_score), 4),
                    "rule_score":  round(float(rs.rule_score), 4),
                },
                "created_at": rs.created_at.isoformat() if rs.created_at else None,
            })

    # ── Compliance flag events ────────────────────────────────────
    if event_type in (None, "FLAG_CREATED"):
        flag_q = db.query(ComplianceFlagModel).order_by(ComplianceFlagModel.created_at.desc())
        if taxpayer_id:
            flag_q = flag_q.filter(ComplianceFlagModel.taxpayer_id == taxpayer_id)
        for fl in flag_q.limit(300).all():
            events.append({
                "event_type":    "FLAG_CREATED",
                "taxpayer_id":   fl.taxpayer_id,
                "taxpayer_name": None,
                "detail":        f"{fl.rule_name} · {fl.severity.upper()} · impact +{fl.score_impact:.2f}",
                "metadata": {
                    "rule_id":      fl.rule_id,
                    "category":     fl.category,
                    "severity":     fl.severity,
                    "status":       fl.status,
                    "score_impact": fl.score_impact,
                },
                "created_at": fl.created_at.isoformat() if fl.created_at else None,
            })

    events.sort(key=lambda e: e["created_at"] or "", reverse=True)
    total = len(events)

    # Batch-enrich taxpayer names for the page we're returning
    page_events = events[skip: skip + limit]
    tp_ids = list({e["taxpayer_id"] for e in page_events})
    tp_map: dict = {}
    for tp_id in tp_ids[:200]:
        tp = TaxpayerRepository.get_by_id(db, tp_id)
        if tp:
            tp_map[tp_id] = tp.registered_name
    for e in page_events:
        e["taxpayer_name"] = tp_map.get(e["taxpayer_id"], e["taxpayer_id"])

    return {"items": page_events, "total": total, "skip": skip, "limit": limit}
