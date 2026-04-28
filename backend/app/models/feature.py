from __future__ import annotations

from datetime import datetime
from typing import Any, Optional, TYPE_CHECKING

from sqlalchemy import String, Integer, DateTime, func, ForeignKey, JSON
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.app.core.database import Base

if TYPE_CHECKING:
    from backend.app.models.taxpayer import TaxpayerModel


class FeatureModel(Base):
    __tablename__ = "features"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    taxpayer_id: Mapped[str] = mapped_column(
        String(50), ForeignKey("taxpayers.taxpayer_id", ondelete="CASCADE"), nullable=False, index=True
    )
    feature_vector: Mapped[Optional[Any]] = mapped_column(JSON)
    computed_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), nullable=False)

    taxpayer: Mapped["TaxpayerModel"] = relationship("TaxpayerModel", back_populates="features")

    def __repr__(self) -> str:
        return f"<Feature taxpayer={self.taxpayer_id} computed_at={self.computed_at}>"
