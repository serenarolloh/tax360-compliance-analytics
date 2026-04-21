# analytics/tests/test_compliance_rules.py
import pytest
from datetime import date

from backend.app.domain.taxpayer import Taxpayer
from analytics.compliance_rules.tax_residency import determine_tax_residency
from analytics.compliance_rules.filing_rules import determine_filing_status, determine_payment_status

def test_residency_permanent_home():
    tp = Taxpayer("TPX","X", "retail", date(2020,1,1), True, True, 10, 300.0, "SMALL", "Nairobi")
    is_res, reason = determine_tax_residency(tp)
    assert is_res is True
    assert reason == "permanent_home_and_present"

def test_residency_183_days():
    tp = Taxpayer("TPY","Y","services", date(2019,1,1), True, False, 190, None, "SMALL", "Nairobi")
    is_res, reason = determine_tax_residency(tp)
    assert is_res is True
    assert reason == "183_or_more_days_current_year"

def test_filing_on_time_and_late():
    due = date(2025,12,31)
    status, days = determine_filing_status(date(2025,12,31), due)
    assert status == "ON_TIME" and days == 0
    status, days = determine_filing_status(date(2026,1,15), due)
    assert status == "LATE" and days == 15

def test_payment_statuses():
    assert determine_payment_status(100.0, 100.0) == "PAID"
    assert determine_payment_status(50.0, 100.0) == "PARTIAL"
    assert determine_payment_status(0.0, 100.0) == "UNPAID"
