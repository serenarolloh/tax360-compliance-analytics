# tests/test_rule_scoring.py
import pandas as pd
from backend.app.api.v1.endpoints import score as score_mod

def test_compute_rule_score_missing_returns_and_filing():
    # build a small row with missing returns and missing filing
    row = pd.Series({
        "missing_return_count": 2,
        "filing_status": "MISSING",
        "payment_status": "UNPAID",
        "invoice_to_declared_sales_ratio": 4.0
    })
    policy = {
        "rule_definitions": {
            "missing_return_1_plus": 0.30,
            "missing_return_2_plus": 0.50,
            "filing_missing": 0.40,
            "payment_unpaid": 0.25,
            "payment_partial": 0.10,
            "invoice_vs_declared_ratio_1.5": 0.30,
            "invoice_vs_declared_ratio_3.0": 0.50
        }
    }

    raw, reasons = score_mod.compute_rule_score_from_row(row, policy)
    # expected contributions: missing_return_2_plus + filing_missing + payment_unpaid + ratio_3.0
    expected_raw = 0.50 + 0.40 + 0.25 + 0.50
    assert abs(raw - expected_raw) < 1e-9
    # check reasons contain tokens
    assert any("missing_return_count>=2" in r for r in reasons)
    assert any("filing_status=MISSING" in r for r in reasons)
    assert any("payment_status=UNPAID" in r for r in reasons)
    assert any("invoice_to_declared_sales_ratio" in r for r in reasons)

def test_normalize_rule_score_with_policy():
    raw = 0.5 + 0.4 + 0.25 + 0.5
    policy = {
        "rule_definitions": {
            "missing_return_1_plus": 0.30,
            "missing_return_2_plus": 0.50,
            "filing_missing": 0.40,
            "payment_unpaid": 0.25,
            "payment_partial": 0.10,
            "invoice_vs_declared_ratio_1.5": 0.30,
            "invoice_vs_declared_ratio_3.0": 0.50
        }
    }
    norm = score_mod.normalize_rule_score(raw, policy)
    # max_possible is sum of all values above
    max_possible = sum(policy["rule_definitions"].values())
    assert abs(norm - (raw / max_possible)) < 1e-9