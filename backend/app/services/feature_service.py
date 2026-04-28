"""
Feature engineering service.
Bridges the analytics/features/feature_engineering.py pipeline with the DB.
"""
from __future__ import annotations

import logging
from typing import Dict, Any, List, Optional
from datetime import datetime, timezone

import pandas as pd
from sqlalchemy.orm import Session

from backend.app.repositories.feature_repository import FeatureRepository
from backend.app.repositories.taxpayer_repository import TaxpayerRepository

logger = logging.getLogger("tax360.feature_service")


def _row_to_vector(row: pd.Series) -> Dict[str, Any]:
    """Convert a DataFrame row to a JSON-safe dict, skipping NaN."""
    result = {}
    for k, v in row.items():
        if pd.isna(v) if not isinstance(v, (list, dict)) else False:
            result[k] = None
        elif hasattr(v, "item"):
            result[k] = v.item()
        elif isinstance(v, bool):
            result[k] = bool(v)
        else:
            try:
                result[k] = float(v) if isinstance(v, (int, float)) else str(v)
            except Exception:
                result[k] = str(v)
    return result


class FeatureService:

    @staticmethod
    def persist_from_dataframe(db: Session, features_df: pd.DataFrame) -> int:
        """
        Persist feature vectors from a features DataFrame into the DB.
        One record per taxpayer (upsert latest).
        Returns count of persisted rows.
        """
        if features_df is None or features_df.empty:
            return 0

        count = 0
        for _, row in features_df.iterrows():
            taxpayer_id = str(row.get("taxpayer_id", ""))
            if not taxpayer_id:
                continue
            vector = _row_to_vector(row.drop(labels=["taxpayer_id"], errors="ignore"))
            FeatureRepository.upsert_latest(db, taxpayer_id, vector)
            count += 1

        logger.info("Persisted %d feature vectors", count)
        return count

    @staticmethod
    def get_feature_vector(db: Session, taxpayer_id: str) -> Optional[Dict[str, Any]]:
        record = FeatureRepository.get_latest(db, taxpayer_id)
        if not record:
            return None
        return record.feature_vector

    @staticmethod
    def get_all_as_dataframe(db: Session, limit: int = 10000) -> pd.DataFrame:
        """
        Load all latest feature records into a DataFrame for batch ML scoring.
        """
        records = FeatureRepository.list_latest(db, skip=0, limit=limit)
        if not records:
            return pd.DataFrame()

        rows = []
        for rec in records:
            row = {"taxpayer_id": rec.taxpayer_id}
            if rec.feature_vector:
                row.update(rec.feature_vector)
            rows.append(row)
        return pd.DataFrame(rows)

    @staticmethod
    def run_and_persist_from_csvs(db: Session, base_dir: str = "data/sample") -> int:
        """
        Execute the full feature engineering pipeline from CSV files and persist to DB.
        """
        try:
            from analytics.features.feature_engineering import engineer_features
            features_df, _ = engineer_features(base_dir=base_dir, save_out=True, save_scaler=True)
            return FeatureService.persist_from_dataframe(db, features_df)
        except Exception as exc:
            logger.exception("Feature engineering pipeline failed: %s", exc)
            raise
