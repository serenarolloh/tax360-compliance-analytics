from __future__ import annotations

from typing import Optional, List, Dict, Any

from sqlalchemy import func as sqlfunc
from sqlalchemy.orm import Session

from backend.app.models.compliance_flag import ComplianceFlagModel


class ComplianceRepository:

    @staticmethod
    def get_by_id(db: Session, flag_id: int) -> Optional[ComplianceFlagModel]:
        return db.query(ComplianceFlagModel).filter(ComplianceFlagModel.id == flag_id).first()

    @staticmethod
    def list_for_taxpayer(db: Session, taxpayer_id: str) -> List[ComplianceFlagModel]:
        return (
            db.query(ComplianceFlagModel)
            .filter(ComplianceFlagModel.taxpayer_id == taxpayer_id)
            .order_by(ComplianceFlagModel.created_at.desc())
            .all()
        )

    @staticmethod
    def list(
        db: Session,
        skip: int = 0,
        limit: int = 50,
        taxpayer_id: Optional[str] = None,
        severity: Optional[str] = None,
        status: Optional[str] = None,
        category: Optional[str] = None,
    ) -> tuple[List[ComplianceFlagModel], int]:
        q = db.query(ComplianceFlagModel)
        if taxpayer_id:
            q = q.filter(ComplianceFlagModel.taxpayer_id == taxpayer_id)
        if severity:
            q = q.filter(ComplianceFlagModel.severity == severity.lower())
        if status:
            q = q.filter(ComplianceFlagModel.status == status)
        if category:
            q = q.filter(ComplianceFlagModel.category == category)
        total = q.count()
        rows = q.order_by(ComplianceFlagModel.created_at.desc()).offset(skip).limit(limit).all()
        return rows, total

    @staticmethod
    def anomalies(
        db: Session,
        skip: int = 0,
        limit: int = 50,
        status: Optional[str] = None,
    ) -> tuple[List[ComplianceFlagModel], int]:
        """Return flags with severity in critical/high – these are treated as anomaly flags."""
        q = db.query(ComplianceFlagModel).filter(
            ComplianceFlagModel.severity.in_(["critical", "high"])
        )
        if status:
            q = q.filter(ComplianceFlagModel.status == status)
        total = q.count()
        rows = q.order_by(ComplianceFlagModel.created_at.desc()).offset(skip).limit(limit).all()
        return rows, total

    @staticmethod
    def catalog_stats(db: Session) -> List[Dict[str, Any]]:
        """Aggregate stats per rule_id / rule_name."""
        rows = (
            db.query(
                ComplianceFlagModel.rule_id,
                ComplianceFlagModel.rule_name,
                ComplianceFlagModel.category,
                ComplianceFlagModel.severity,
                sqlfunc.count(ComplianceFlagModel.id).label("triggered_count"),
                sqlfunc.avg(ComplianceFlagModel.score_impact).label("avg_impact"),
                sqlfunc.max(ComplianceFlagModel.created_at).label("last_triggered"),
            )
            .group_by(
                ComplianceFlagModel.rule_id,
                ComplianceFlagModel.rule_name,
                ComplianceFlagModel.category,
                ComplianceFlagModel.severity,
            )
            .order_by(sqlfunc.count(ComplianceFlagModel.id).desc())
            .all()
        )
        return [
            {
                "id": r.rule_id,
                "name": r.rule_name,
                "category": r.category,
                "severity": r.severity,
                "triggered_count": r.triggered_count,
                "avg_impact": float(r.avg_impact) if r.avg_impact else 0.0,
                "last_triggered": r.last_triggered.isoformat() if r.last_triggered else None,
            }
            for r in rows
        ]

    @staticmethod
    def create(db: Session, data: Dict[str, Any]) -> ComplianceFlagModel:
        obj = ComplianceFlagModel(**data)
        db.add(obj)
        db.commit()
        db.refresh(obj)
        return obj

    @staticmethod
    def batch_insert(db: Session, rows: List[Dict[str, Any]]) -> int:
        if not rows:
            return 0
        db.bulk_save_objects([ComplianceFlagModel(**r) for r in rows])
        db.commit()
        return len(rows)

    @staticmethod
    def update_status(db: Session, flag_id: int, status: str, assigned_to: Optional[str] = None) -> Optional[ComplianceFlagModel]:
        obj = db.query(ComplianceFlagModel).filter(ComplianceFlagModel.id == flag_id).first()
        if not obj:
            return None
        obj.status = status
        if assigned_to is not None:
            obj.assigned_to = assigned_to
        db.commit()
        db.refresh(obj)
        return obj

    @staticmethod
    def delete_for_taxpayer(db: Session, taxpayer_id: str) -> int:
        count = (
            db.query(ComplianceFlagModel)
            .filter(ComplianceFlagModel.taxpayer_id == taxpayer_id)
            .delete()
        )
        db.commit()
        return count

    @staticmethod
    def count_by_severity(db: Session) -> Dict[str, int]:
        rows = (
            db.query(ComplianceFlagModel.severity, sqlfunc.count(ComplianceFlagModel.id))
            .group_by(ComplianceFlagModel.severity)
            .all()
        )
        return {sev: cnt for sev, cnt in rows}
