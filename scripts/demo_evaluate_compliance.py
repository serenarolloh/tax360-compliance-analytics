# scripts/demo_evaluate_compliance.py
from datetime import date
from backend.app.domain.taxpayer import Taxpayer
from analytics.compliance_rules.rule_engine import evaluate_compliance_for_period

# sample taxpayer (use actual Taxpayer dataclass in your project)
tp = Taxpayer(
    taxpayer_id="TP100001",
    registered_name="Demo Business",
    sector="retail",
    registration_date=date(2018,6,1),
    active=True,
    has_permanent_home_in_kenya=False,
    days_present_in_kenya_current_year=190,
    average_days_present_last_two_years=130.0,
    turnover_band="SMALL",
    region="Nairobi"
)

# Suppose due date is 2025-12-31, filing submitted 2026-01-15 (late), amount due 12000, paid 12000
due_date = date(2025, 12, 31)
submission_date = date(2026, 1, 15)
amount_due = 12000.0
amount_paid = 12000.0

cs = evaluate_compliance_for_period(tp, due_date, submission_date, amount_due, amount_paid)
print(cs.to_dict())
print(cs.explainable_summary())
