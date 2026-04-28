from __future__ import annotations

from typing import Optional, List, Dict, Any

from sqlalchemy import func as sqlfunc
from sqlalchemy.orm import Session

from backend.app.models.risk_score import RiskScoreModel


class RiskRepository:

    @staticmethod
    def get_latest(db: Session, taxpayer_id: str) -> Optional[RiskScoreModel]:
        return (
            db.query(RiskScoreModel)
            .filter(RiskScoreModel.taxpayer_id == taxpayer_id)
            .order_by(RiskScoreModel.created_at.desc())
            .first()
        )

    @staticmethod
    def get_history(db: Session, taxpayer_id: str, limit: int = 12) -> List[RiskScoreModel]:
        return (
            db.query(RiskScoreModel)
            .filter(RiskScoreModel.taxpayer_id == taxpayer_id)
            .order_by(RiskScoreModel.created_at.desc())
            .limit(limit)
            .all()
        )

    @staticmethod
    def top_risk(
        db: Session,
        limit: int = 20,
        risk_band: Optional[str] = None,
    ) -> List[RiskScoreModel]:
        """Return one (latest) risk score per taxpayer, sorted descending by final_score."""
        subq = (
            db.query(
                RiskScoreModel.taxpayer_id,
                sqlfunc.max(RiskScoreModel.created_at).label("max_dt"),
            )
            .group_by(RiskScoreModel.taxpayer_id)
            .subquery()
        )
        q = (
            db.query(RiskScoreModel)
            .join(
                subq,
                (RiskScoreModel.taxpayer_id == subq.c.taxpayer_id)
                & (RiskScoreModel.created_at == subq.c.max_dt),
            )
        )
        if risk_band:
            q = q.filter(RiskScoreModel.risk_band == risk_band.upper())
        return q.order_by(RiskScoreModel.final_score.desc()).limit(limit).all()

    @staticmethod
    def distribution(db: Session) -> Dict[str, int]:
        """Count taxpayers per risk band (latest score only)."""
        subq = (
            db.query(
                RiskScoreModel.taxpayer_id,
                sqlfunc.max(RiskScoreModel.created_at).label("max_dt"),
            )
            .group_by(RiskScoreModel.taxpayer_id)
            .subquery()
        )
        rows = (
            db.query(RiskScoreModel.risk_band, sqlfunc.count(RiskScoreModel.id))
            .join(
                subq,
                (RiskScoreModel.taxpayer_id == subq.c.taxpayer_id)
                & (RiskScoreModel.created_at == subq.c.max_dt),
            )
            .group_by(RiskScoreModel.risk_band)
            .all()
        )
        return {band: count for band, count in rows}

    @staticmethod
    def avg_score(db: Session) -> float:
        subq = (
            db.query(
                RiskScoreModel.taxpayer_id,
                sqlfunc.max(RiskScoreModel.created_at).label("max_dt"),
            )
            .group_by(RiskScoreModel.taxpayer_id)
            .subquery()
        )
        result = (
            db.query(sqlfunc.avg(RiskScoreModel.final_score))
            .join(
                subq,
                (RiskScoreModel.taxpayer_id == subq.c.taxpayer_id)
                & (RiskScoreModel.created_at == subq.c.max_dt),
            )
            .scalar()
        )
        return float(result) if result is not None else 0.0

    @staticmethod
    def create(db: Session, data: Dict[str, Any]) -> RiskScoreModel:
        obj = RiskScoreModel(**data)
        db.add(obj)
        db.commit()
        db.refresh(obj)
        return obj

    @staticmethod
    def batch_insert(db: Session, rows: List[Dict[str, Any]]) -> int:
        if not rows:
            return 0
        db.bulk_save_objects([RiskScoreModel(**r) for r in rows])
        db.commit()
        return len(rows)

    @staticmethod
    def list_latest_all(db: Session, skip: int = 0, limit: int = 100) -> List[RiskScoreModel]:
        subq = (
            db.query(
                RiskScoreModel.taxpayer_id,
                sqlfunc.max(RiskScoreModel.created_at).label("max_dt"),
            )
            .group_by(RiskScoreModel.taxpayer_id)
            .subquery()
        )
        return (
            db.query(RiskScoreModel)
            .join(
                subq,
                (RiskScoreModel.taxpayer_id == subq.c.taxpayer_id)
                & (RiskScoreModel.created_at == subq.c.max_dt),
            )
            .order_by(RiskScoreModel.final_score.desc())
            .offset(skip)
            .limit(limit)
            .all()
        )
