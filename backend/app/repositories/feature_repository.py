from __future__ import annotations

from typing import Optional, List, Dict, Any

from sqlalchemy.orm import Session

from backend.app.models.feature import FeatureModel


class FeatureRepository:

    @staticmethod
    def get_latest(db: Session, taxpayer_id: str) -> Optional[FeatureModel]:
        return (
            db.query(FeatureModel)
            .filter(FeatureModel.taxpayer_id == taxpayer_id)
            .order_by(FeatureModel.computed_at.desc())
            .first()
        )

    @staticmethod
    def get_all_for_taxpayer(db: Session, taxpayer_id: str) -> List[FeatureModel]:
        return (
            db.query(FeatureModel)
            .filter(FeatureModel.taxpayer_id == taxpayer_id)
            .order_by(FeatureModel.computed_at.desc())
            .all()
        )

    @staticmethod
    def list_latest(db: Session, skip: int = 0, limit: int = 100) -> List[FeatureModel]:
        """Return the most recent feature record per taxpayer, paginated."""
        from sqlalchemy import func as sqlfunc
        subq = (
            db.query(
                FeatureModel.taxpayer_id,
                sqlfunc.max(FeatureModel.computed_at).label("max_dt"),
            )
            .group_by(FeatureModel.taxpayer_id)
            .subquery()
        )
        return (
            db.query(FeatureModel)
            .join(
                subq,
                (FeatureModel.taxpayer_id == subq.c.taxpayer_id)
                & (FeatureModel.computed_at == subq.c.max_dt),
            )
            .offset(skip)
            .limit(limit)
            .all()
        )

    @staticmethod
    def create(db: Session, data: Dict[str, Any]) -> FeatureModel:
        obj = FeatureModel(**data)
        db.add(obj)
        db.commit()
        db.refresh(obj)
        return obj

    @staticmethod
    def batch_insert(db: Session, rows: List[Dict[str, Any]]) -> int:
        if not rows:
            return 0
        db.bulk_save_objects([FeatureModel(**r) for r in rows])
        db.commit()
        return len(rows)

    @staticmethod
    def upsert_latest(db: Session, taxpayer_id: str, feature_vector: Dict[str, Any]) -> FeatureModel:
        """Replace the latest feature record for this taxpayer."""
        existing = (
            db.query(FeatureModel)
            .filter(FeatureModel.taxpayer_id == taxpayer_id)
            .order_by(FeatureModel.computed_at.desc())
            .first()
        )
        if existing:
            existing.feature_vector = feature_vector
            from datetime import datetime, timezone
            existing.computed_at = datetime.now(timezone.utc)
            db.commit()
            db.refresh(existing)
            return existing
        return FeatureRepository.create(db, {"taxpayer_id": taxpayer_id, "feature_vector": feature_vector})

    @staticmethod
    def delete_for_taxpayer(db: Session, taxpayer_id: str) -> int:
        count = (
            db.query(FeatureModel)
            .filter(FeatureModel.taxpayer_id == taxpayer_id)
            .delete()
        )
        db.commit()
        return count
