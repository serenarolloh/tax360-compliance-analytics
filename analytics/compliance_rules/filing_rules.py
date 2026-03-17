# analytics/compliance_rules/filing_rules.py
"""
Deterministic filing & payment helpers.

Functions:
- determine_filing_status(submission_date, due_date) -> (status_str, days_late)
- determine_payment_status(amount_paid, amount_due) -> status_str

Status enums used:
- filing_status: "ON_TIME", "LATE", "MISSING"
- payment_status: "PAID", "PARTIAL", "UNPAID"
"""
from datetime import date
from typing import Optional, Tuple


def determine_filing_status(submission_date: Optional[date], due_date: date) -> Tuple[str, Optional[int]]:
    """
    Determine filing status.

    Args:
        submission_date: date when return was submitted (None if not submitted).
        due_date: statutory due date for the return.

    Returns:
        (filing_status, days_late)
        - filing_status: "ON_TIME" | "LATE" | "MISSING"
        - days_late: None if ON_TIME or MISSING, else positive integer
    """
    if submission_date is None:
        return "MISSING", None

    if submission_date <= due_date:
        return "ON_TIME", 0

    days_late = (submission_date - due_date).days
    # ensure non-negative
    days_late = max(0, days_late)
    return "LATE", days_late


def determine_payment_status(amount_paid: Optional[float], amount_due: Optional[float]) -> str:
    """
    Determine payment status given amounts.

    Rules:
    - If amount_due is None or 0.0 -> treat as PAID (no liability)
    - If amount_paid is None -> treat as UNPAID (no payment recorded)
    - If amount_paid >= amount_due -> PAID
    - If 0 < amount_paid < amount_due -> PARTIAL
    - If amount_paid == 0 -> UNPAID

    Returns:
        "PAID" | "PARTIAL" | "UNPAID"
    """
    if amount_due is None or float(amount_due) == 0.0:
        return "PAID"

    if amount_paid is None:
        return "UNPAID"

    # coerce to float
    paid = float(amount_paid)
    due = float(amount_due)

    if paid >= due:
        return "PAID"
    if 0.0 < paid < due:
        return "PARTIAL"
    return "UNPAID"
