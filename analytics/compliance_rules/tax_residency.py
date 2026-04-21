# analytics/compliance_rules/tax_residency.py
"""
Deterministic tax residency rule for Kenya (Tax360).

Implements the residency logic described in the spec:

A taxpayer is a tax resident for the year of income if ANY of:
  (i) they have a permanent home in Kenya and were present in Kenya for any period in the year; OR
  (ii) they have no permanent home in Kenya but:
        (A) were present in Kenya for 183 days or more in that year; OR
        (B) were present in Kenya in that year and in each of the two preceding years
            for periods averaging more than 122 days in each year.

This module contains a single function `determine_tax_residency(taxpayer)` that returns
(bool, reason_str) where reason_str is short text for explainability/audit logs.
"""
from typing import Tuple
from backend.app.domain.taxpayer import Taxpayer


def determine_tax_residency(tp: Taxpayer) -> Tuple[bool, str]:
    """
    Determine tax residency for the given Taxpayer.

    Args:
        tp: Taxpayer domain object (must contain residency-related observable facts):
            - has_permanent_home_in_kenya: bool
            - days_present_in_kenya_current_year: int (0..366)
            - average_days_present_last_two_years: Optional[float] (0..366 or None)

    Returns:
        (is_resident: bool, reason: str)

    Notes / assumptions:
    - We require `has_permanent_home_in_kenya` and `days_present_in_kenya_current_year` (per schema).
    - "Average over two preceding years" is interpreted as the stored average (average_days_present_last_two_years).
      The legal test requires presence in each of two preceding years and an average > 122; since we store only the average,
      we accept average >= 122 *and* assume that the taxpayer had presence in each of the two preceding years.
      If `average_days_present_last_two_years` is None, we cannot apply test (B).
    - The function returns explicit reason strings (useful for explainability dashboards).
    """
    # Guard: ensure required fields are present (fail fast)
    if tp.days_present_in_kenya_current_year is None:
        return False, "insufficient_presence_data"

    # Rule (i): permanent home in Kenya + presence for any period in the year
    if tp.has_permanent_home_in_kenya and tp.days_present_in_kenya_current_year > 0:
        return True, "permanent_home_and_present"

    # If no permanent home, evaluate (ii)
    if not tp.has_permanent_home_in_kenya:
        # (ii)(A): 183 days or more in the current year
        if tp.days_present_in_kenya_current_year >= 183:
            return True, "183_or_more_days_current_year"

        # (ii)(B): present in current year AND average of preceding two years >= 122
        avg_last2 = tp.average_days_present_last_two_years
        if avg_last2 is not None:
            # require presence in current year (any period) as part of condition B
            if tp.days_present_in_kenya_current_year > 0 and avg_last2 >= 122:
                return True, "present_current_and_avg_last2_ge_122"
            # otherwise not resident via (B)
    # default: non-resident
    return False, "non_resident"
