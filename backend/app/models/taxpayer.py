from __future__ import annotations

from datetime import datetime, date
from typing import Optional, TYPE_CHECKING

from sqlalchemy import String, Boolean, Integer, Float, Date, DateTime, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.app.core.database import Base

if TYPE_CHECKING:
    from backend.app.models.feature import FeatureModel
    from backend.app.models.risk_score import RiskScoreModel
    from backend.app.models.compliance_flag import ComplianceFlagModel


class TaxpayerModel(Base):
    __tablename__ = "taxpayers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    taxpayer_id: Mapped[str] = mapped_column(String(50), unique=True, index=True, nullable=False)
    registered_name: Mapped[str] = mapped_column(String(255), nullable=False)
    sector: Mapped[Optional[str]] = mapped_column(String(100))
    turnover_band: Mapped[Optional[str]] = mapped_column(String(20))
    region: Mapped[Optional[str]] = mapped_column(String(100))
    registration_date: Mapped[Optional[date]] = mapped_column(Date)
    active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    has_permanent_home_in_kenya: Mapped[bool] = mapped_column(Boolean, default=False)
    days_present_current_year: Mapped[int] = mapped_column(Integer, default=0)
    average_days_present_last_two_years: Mapped[Optional[float]] = mapped_column(Float)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), nullable=False)

    features: Mapped[list["FeatureModel"]] = relationship(
        "FeatureModel", back_populates="taxpayer", cascade="all, delete-orphan"
    )
    risk_scores: Mapped[list["RiskScoreModel"]] = relationship(
        "RiskScoreModel", back_populates="taxpayer", cascade="all, delete-orphan"
    )
    compliance_flags: Mapped[list["ComplianceFlagModel"]] = relationship(
        "ComplianceFlagModel", back_populates="taxpayer", cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:
        return f"<Taxpayer {self.taxpayer_id} – {self.registered_name}>"
