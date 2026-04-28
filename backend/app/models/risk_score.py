from __future__ import annotations

from datetime import datetime
from typing import Optional, TYPE_CHECKING

from sqlalchemy import String, Integer, Float, DateTime, func, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.app.core.database import Base

if TYPE_CHECKING:
    from backend.app.models.taxpayer import TaxpayerModel


class RiskScoreModel(Base):
    __tablename__ = "risk_scores"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    taxpayer_id: Mapped[str] = mapped_column(
        String(50), ForeignKey("taxpayers.taxpayer_id", ondelete="CASCADE"), nullable=False, index=True
    )
    ml_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    rule_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    final_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    risk_band: Mapped[str] = mapped_column(String(20), nullable=False, default="LOW")
    model_version: Mapped[str] = mapped_column(String(20), nullable=False, default="1.0")
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), nullable=False, index=True)

    taxpayer: Mapped["TaxpayerModel"] = relationship("TaxpayerModel", back_populates="risk_scores")

    def __repr__(self) -> str:
        return f"<RiskScore taxpayer={self.taxpayer_id} final={self.final_score:.3f} band={self.risk_band}>"
