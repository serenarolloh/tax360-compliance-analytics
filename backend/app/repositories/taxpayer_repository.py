from __future__ import annotations

from typing import Optional, List, Dict, Any

from sqlalchemy import or_, func
from sqlalchemy.orm import Session

from backend.app.models.taxpayer import TaxpayerModel


class TaxpayerRepository:

    @staticmethod
    def get_by_id(db: Session, taxpayer_id: str) -> Optional[TaxpayerModel]:
        return db.query(TaxpayerModel).filter(TaxpayerModel.taxpayer_id == taxpayer_id).first()

    @staticmethod
    def get_by_pk(db: Session, pk: int) -> Optional[TaxpayerModel]:
        return db.query(TaxpayerModel).filter(TaxpayerModel.id == pk).first()

    @staticmethod
    def list(
        db: Session,
        skip: int = 0,
        limit: int = 50,
        sector: Optional[str] = None,
        region: Optional[str] = None,
        active: Optional[bool] = None,
        turnover_band: Optional[str] = None,
        search: Optional[str] = None,
    ) -> tuple[List[TaxpayerModel], int]:
        q = db.query(TaxpayerModel)

        if sector:
            q = q.filter(TaxpayerModel.sector == sector)
        if region:
            q = q.filter(TaxpayerModel.region == region)
        if active is not None:
            q = q.filter(TaxpayerModel.active == active)
        if turnover_band:
            q = q.filter(TaxpayerModel.turnover_band == turnover_band)
        if search:
            term = f"%{search.lower()}%"
            q = q.filter(
                or_(
                    func.lower(TaxpayerModel.taxpayer_id).like(term),
                    func.lower(TaxpayerModel.registered_name).like(term),
                )
            )

        total = q.count()
        rows = q.order_by(TaxpayerModel.taxpayer_id).offset(skip).limit(limit).all()
        return rows, total

    @staticmethod
    def search(db: Session, query: str, limit: int = 20) -> List[TaxpayerModel]:
        term = f"%{query.lower()}%"
        return (
            db.query(TaxpayerModel)
            .filter(
                or_(
                    func.lower(TaxpayerModel.taxpayer_id).like(term),
                    func.lower(TaxpayerModel.registered_name).like(term),
                )
            )
            .limit(limit)
            .all()
        )

    @staticmethod
    def create(db: Session, data: Dict[str, Any]) -> TaxpayerModel:
        obj = TaxpayerModel(**data)
        db.add(obj)
        db.commit()
        db.refresh(obj)
        return obj

    @staticmethod
    def batch_insert(db: Session, rows: List[Dict[str, Any]]) -> int:
        if not rows:
            return 0
        objs = [TaxpayerModel(**r) for r in rows]
        db.bulk_save_objects(objs)
        db.commit()
        return len(objs)

    @staticmethod
    def upsert(db: Session, data: Dict[str, Any]) -> TaxpayerModel:
        existing = db.query(TaxpayerModel).filter(
            TaxpayerModel.taxpayer_id == data["taxpayer_id"]
        ).first()
        if existing:
            for k, v in data.items():
                if k != "id":
                    setattr(existing, k, v)
            db.commit()
            db.refresh(existing)
            return existing
        return TaxpayerRepository.create(db, data)

    @staticmethod
    def batch_upsert(db: Session, rows: List[Dict[str, Any]]) -> int:
        existing_ids = {
            r[0]
            for r in db.query(TaxpayerModel.taxpayer_id).all()
        }
        to_insert = [r for r in rows if r["taxpayer_id"] not in existing_ids]
        to_update = [r for r in rows if r["taxpayer_id"] in existing_ids]

        if to_insert:
            db.bulk_save_objects([TaxpayerModel(**r) for r in to_insert])

        for r in to_update:
            db.query(TaxpayerModel).filter(
                TaxpayerModel.taxpayer_id == r["taxpayer_id"]
            ).update({k: v for k, v in r.items() if k != "id"})

        db.commit()
        return len(rows)

    @staticmethod
    def count(db: Session) -> int:
        return db.query(func.count(TaxpayerModel.id)).scalar() or 0

    @staticmethod
    def delete(db: Session, taxpayer_id: str) -> bool:
        obj = db.query(TaxpayerModel).filter(TaxpayerModel.taxpayer_id == taxpayer_id).first()
        if not obj:
            return False
        db.delete(obj)
        db.commit()
        return True
