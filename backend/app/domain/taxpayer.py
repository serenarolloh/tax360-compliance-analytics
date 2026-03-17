# backend/app/domain/taxpayer.py
"""
Domain model: Taxpayer

This file defines the minimal, technology-agnostic representation of a taxpayer
as required by Tax360. It contains only observable facts (no derived fields,
no business logic for residency rules). Small helper methods are included for
safe serialization and basic validation of input facts.
"""

from dataclasses import dataclass, asdict
from datetime import date
from typing import Optional, Dict, Any


@dataclass
class Taxpayer:
    """
    Represents a registered taxpayer entity.

    Fields:
    - taxpayer_id: authoritative identifier (string because IDs may contain letters)
    - registered_name: legal name used for filings
    - sector: economic sector classification (used for segmentation)
    - registration_date: date of registration (date type avoids timezone ambiguity)
    - active: whether the registration is currently active
    - has_permanent_home_in_kenya: observable fact used to determine residency
    - days_present_in_kenya_current_year: numeric presence for the year of income
    - average_days_present_last_two_years: average presence for the two preceding years (nullable)
    - turnover_band: regulatory size classification (MICRO, SMALL, MEDIUM, LARGE) - optional
    - region: administrative region of operation - optional
    """
    taxpayer_id: str
    registered_name: str
    sector: str

    registration_date: date
    active: bool

    # Residency-related observable facts (required so residency can be determined)
    has_permanent_home_in_kenya: bool
    days_present_in_kenya_current_year: int
    average_days_present_last_two_years: Optional[float] = None

    # Contextual, optional fields
    turnover_band: Optional[str] = None
    region: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serializable dict representation (dates -> ISO strings)."""
        d = asdict(self)
        # convert date to ISO string
        if isinstance(d.get("registration_date"), date):
            d["registration_date"] = d["registration_date"].isoformat()
        return d

    def validate_basic(self) -> None:
        """
        Basic validation of observable facts.
        Raises ValueError for clearly invalid inputs (keeps domain integrity).
        This is intentionally lightweight — heavy validation belongs to ingestion layer.
        """
        if not isinstance(self.taxpayer_id, str) or not self.taxpayer_id.strip():
            raise ValueError("taxpayer_id must be a non-empty string")

        if not isinstance(self.registered_name, str) or not self.registered_name.strip():
            raise ValueError("registered_name must be a non-empty string")

        if not isinstance(self.registration_date, date):
            raise ValueError("registration_date must be a datetime.date instance")

        if not isinstance(self.has_permanent_home_in_kenya, bool):
            raise ValueError("has_permanent_home_in_kenya must be a boolean")

        if not isinstance(self.days_present_in_kenya_current_year, int):
            raise ValueError("days_present_in_kenya_current_year must be an integer")

        if not (0 <= self.days_present_in_kenya_current_year <= 366):
            raise ValueError("days_present_in_kenya_current_year must be between 0 and 366")

        if self.average_days_present_last_two_years is not None:
            if not (0 <= self.average_days_present_last_two_years <= 366):
                raise ValueError("average_days_present_last_two_years must be between 0 and 366 or null")
