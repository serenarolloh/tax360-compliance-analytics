# backend/app/domain/compliance.py
"""
Domain model: ComplianceStatus

This class represents derived, rule-determined compliance facts for a taxpayer
for a given year/period. It is produced by deterministic rules (e.g., residency,
filing timeliness, payment completeness). This object is *derived* and should
be computed by a rules engine; it is included here so downstream components
can consume a stable contract.
"""

from dataclasses import dataclass, asdict
from typing import Optional, Dict, Any


@dataclass
class ComplianceStatus:
    """
    Fields:
    - is_tax_resident: bool -> whether taxpayer is legally resident for the income year
    - filing_status: ON_TIME | LATE | MISSING
    - payment_status: PAID | PARTIAL | UNPAID
    - days_late: optional integer describing how late the filing was (if any)
    - missing_return_count: integer count of missing returns in the evaluation window
    """
    is_tax_resident: bool

    filing_status: str          # e.g. "ON_TIME", "LATE", "MISSING"
    payment_status: str         # e.g. "PAID", "PARTIAL", "UNPAID"

    days_late: Optional[int] = None
    missing_return_count: int = 0

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serializable mapping of compliance state."""
        return asdict(self)

    def explainable_summary(self) -> Dict[str, Any]:
        """
        Small helper that returns a plain-language summary structure useful
        for dashboards or audit logs. This is intentionally simple.
        """
        return {
            "resident": self.is_tax_resident,
            "filing_status": self.filing_status,
            "payment_status": self.payment_status,
            "days_late": self.days_late,
            "missing_return_count": self.missing_return_count,
        }
