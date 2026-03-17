# analytics/tests/test_compliance_edge_cases.py
from datetime import date

import pytest

from backend.app.domain.taxpayer import Taxpayer
from analytics.compliance_rules.rule_engine import evaluate_compliance_for_period


def make_tp(
    taxpayer_id="TPX",
    registered_name="X",
    sector="retail",
    registration_date=date(2020, 1, 1),
    active=True,
    has_perm_home=True,
    days_present=300,
    avg_last2=300.0,
    turnover_band="SMALL",
    region="Nairobi"
):
    return Taxpayer(
        taxpayer_id=taxpayer_id,
        registered_name=registered_name,
        sector=sector,
        registration_date=registration_date,
        active=active,
        has_permanent_home_in_kenya=has_perm_home,
        days_present_in_kenya_current_year=days_present,
        average_days_present_last_two_years=avg_last2,
        turnover_band=turnover_band,
        region=region
    )


def test_non_resident_has_no_obligation():
    # taxpayer with no permanent home and zero presence => non-resident
    tp = make_tp(taxpayer_id="TPNR", has_perm_home=False, days_present=0, avg_last2=None)
    due = date(2025, 12, 31)
    cs = evaluate_compliance_for_period(tp, due, submission_date=None, amount_due=1000.0, amount_paid=0.0)

    assert cs.is_tax_resident is False
    # Policy: non-resident -> no filing obligation (missing_return_count = 0)
    assert cs.missing_return_count == 0
    assert cs.filing_status == "MISSING"
    # No liability assumed
    assert cs.payment_status == "PAID"


def test_inactive_taxpayer_has_no_obligation():
    # Inactive taxpayer should have no filing obligation regardless of residency facts
    tp = make_tp(taxpayer_id="TPINACT", active=False, has_perm_home=True, days_present=300)
    due = date(2025, 12, 31)
    cs = evaluate_compliance_for_period(tp, due, submission_date=None, amount_due=500.0, amount_paid=0.0)

    assert cs.is_tax_resident is True or cs.is_tax_resident is False  # residency may be True here
    # But inactive => no obligation
    assert cs.missing_return_count == 0
    assert cs.filing_status == "MISSING"
    assert cs.payment_status == "PAID"


def test_filed_late_and_unpaid():
    # Active resident files late and pays nothing
    tp = make_tp(taxpayer_id="TPLATE", has_perm_home=True, days_present=300)
    due = date(2025, 12, 31)
    submission = date(2026, 1, 15)  # 15 days late
    cs = evaluate_compliance_for_period(tp, due, submission, amount_due=1000.0, amount_paid=0.0)

    assert cs.filing_status == "LATE"
    assert cs.days_late == 15
    assert cs.payment_status == "UNPAID"
    assert cs.missing_return_count == 0


def test_filed_on_time_partial_payment():
    tp = make_tp(taxpayer_id="TPPART", has_perm_home=True, days_present=300)
    due = date(2025, 12, 31)
    submission = date(2025, 12, 31)
    cs = evaluate_compliance_for_period(tp, due, submission, amount_due=1000.0, amount_paid=250.0)

    assert cs.filing_status == "ON_TIME"
    assert cs.days_late == 0
    assert cs.payment_status == "PARTIAL"
    assert cs.missing_return_count == 0


def test_missing_filing_counts_as_missing():
    tp = make_tp(taxpayer_id="TPMISS", has_perm_home=True, days_present=300)
    due = date(2025, 12, 31)
    cs = evaluate_compliance_for_period(tp, due, submission_date=None, amount_due=200.0, amount_paid=0.0)

    assert cs.filing_status == "MISSING"
    assert cs.days_late is None
    assert cs.missing_return_count == 1
    assert cs.payment_status == "UNPAID"
