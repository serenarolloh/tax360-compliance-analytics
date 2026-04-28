from __future__ import annotations

from datetime import datetime
from typing import Optional, TYPE_CHECKING

from sqlalchemy import String, Integer, Float, DateTime, func, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.app.core.database import Base

if TYPE_CHECKING:
    from backend.app.models.taxpayer import TaxpayerModel

VALID_STATUSES = {"New", "Under Review", "Escalated", "Closed"}
VALID_SEVERITIES = {"critical", "high", "medium", "low"}


class ComplianceFlagModel(Base):
    __tablename__ = "compliance_flags"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    taxpayer_id: Mapped[str] = mapped_column(
        String(50), ForeignKey("taxpayers.taxpayer_id", ondelete="CASCADE"), nullable=False, index=True
    )
    rule_id: Mapped[str] = mapped_column(String(20), nullable=False)
    rule_name: Mapped[str] = mapped_column(String(255), nullable=False)
    category: Mapped[Optional[str]] = mapped_column(String(100))
    severity: Mapped[str] = mapped_column(String(20), nullable=False, default="medium")
    score_impact: Mapped[float] = mapped_column(Float, default=0.0)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="New", index=True)
    assigned_to: Mapped[Optional[str]] = mapped_column(String(100))
    period: Mapped[Optional[str]] = mapped_column(String(20))
    amount_ksh: Mapped[Optional[float]] = mapped_column(Float)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), nullable=False, index=True)

    taxpayer: Mapped["TaxpayerModel"] = relationship("TaxpayerModel", back_populates="compliance_flags")

    def __repr__(self) -> str:
        return f"<ComplianceFlag {self.rule_id} taxpayer={self.taxpayer_id} severity={self.severity}>"
