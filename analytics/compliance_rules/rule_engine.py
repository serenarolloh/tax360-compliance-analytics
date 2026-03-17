# analytics/compliance_rules/rule_engine.py
from datetime import date
from typing import Optional

from backend.app.domain.taxpayer import Taxpayer
from backend.app.domain.compliance import ComplianceStatus

from analytics.compliance_rules.tax_residency import determine_tax_residency
from analytics.compliance_rules.filing_rules import determine_filing_status, determine_payment_status


def evaluate_compliance_for_period(
    taxpayer: Taxpayer,
    due_date: date,
    submission_date: Optional[date],
    amount_due: Optional[float],
    amount_paid: Optional[float]
) -> ComplianceStatus:
    """
    Evaluate compliance facts for a taxpayer for one reporting period (e.g., annual).

    Policy decisions implemented here:
    - Non-resident taxpayers have no filing obligation for the period and are treated
      as not requiring returns (missing_return_count = 0, filing_status = "MISSING").
    - Inactive taxpayers (taxpayer.active == False) are treated similarly (no obligation).
    - Otherwise, filing_status and payment_status are determined deterministically
      by the filing_rules helpers.
    """
    # Residency determination first
    is_resident, residency_reason = determine_tax_residency(taxpayer)

    # If taxpayer is not active OR not resident => no filing obligation
    if not taxpayer.active or not is_resident:
        # We set payment_status to "PAID" to indicate "no liability" for this evaluation window,
        # filing_status "MISSING" but missing_return_count = 0 to reflect no enforcement obligation.
        return ComplianceStatus(
            is_tax_resident=is_resident,
            filing_status="MISSING",
            payment_status="PAID",
            days_late=None,
            missing_return_count=0
        )

    # Normal evaluation path for active residents
    filing_status, days_late = determine_filing_status(submission_date, due_date)
    payment_status = determine_payment_status(amount_paid, amount_due)

    missing_return_count = 0 if filing_status != "MISSING" else 1

    cs = ComplianceStatus(
        is_tax_resident=is_resident,
        filing_status=filing_status,
        payment_status=payment_status,
        days_late=days_late,
        missing_return_count=missing_return_count
    )

    return cs
