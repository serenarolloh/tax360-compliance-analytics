#!/usr/bin/env python3
"""
scripts/generate_compliance_from_synthetic.py

Reads:
  - data/sample/taxpayers_sample.csv
  - data/sample/returns_sample.csv

Writes:
  - data/sample/compliance_sample.csv

Usage (from project root):
  python -m scripts.generate_compliance_from_synthetic
or
  PYTHONPATH=$(pwd) python scripts/generate_compliance_from_synthetic.py
"""
import os
import pandas as pd
from datetime import date, datetime

# imports from your project
from backend.app.domain.taxpayer import Taxpayer
from analytics.compliance_rules.rule_engine import evaluate_compliance_for_period

IN_DIR = "data/sample"
OUT_DIR = IN_DIR

def load_taxpayers(path):
    df = pd.read_csv(path, dtype={"taxpayer_id": str})
    # convert registration_date to date
    df["registration_date"] = pd.to_datetime(df["registration_date"]).dt.date
    # normalize average_days_present_last_two_years -> None if NaN
    df["average_days_present_last_two_years"] = df["average_days_present_last_two_years"].where(
        pd.notnull(df["average_days_present_last_two_years"]), None
    )
    return df

def load_returns(path):
    df = pd.read_csv(path, dtype={"taxpayer_id": str})
    return df.set_index("taxpayer_id")

def main():
    taxpayers_df = load_taxpayers(os.path.join(IN_DIR, "taxpayers_sample.csv"))
    returns_df = load_returns(os.path.join(IN_DIR, "returns_sample.csv"))

    rows = []
    # choose a fixed due date for the evaluation (example: last day of year)
    # adjust this if your returns use different due date semantics
    due_date = date(date.today().year - 1, 12, 31)

    for _, r in taxpayers_df.iterrows():
        tp = Taxpayer(
            taxpayer_id=r["taxpayer_id"],
            registered_name=r["registered_name"],
            sector=r["sector"],
            registration_date=r["registration_date"],
            active=bool(r["active"]),
            has_permanent_home_in_kenya=bool(r["has_permanent_home_in_kenya"]),
            days_present_in_kenya_current_year=int(r["days_present_in_kenya_current_year"]),
            average_days_present_last_two_years=(None if pd.isna(r["average_days_present_last_two_years"]) else float(r["average_days_present_last_two_years"])),
            turnover_band=(None if pd.isna(r["turnover_band"]) else r["turnover_band"]),
            region=(None if pd.isna(r["region"]) else r["region"])
        )

        # Grab declared amounts for the taxpayer from returns
        ret = returns_df.loc[tp.taxpayer_id] if tp.taxpayer_id in returns_df.index else None
        amount_due = None
        if ret is not None:
            # you can choose to use declared_vat as amount_due or compute liability differently
            amount_due = float(ret.get("declared_vat", 0.0))

        # For this deterministic evaluation we don't have per-taxpayer submission_date in synthetic returns.
        # We'll assume submission_date equals due_date (ON_TIME) unless you add a submission_date column to returns.
        submission_date = None
        if "submission_date" in returns_df.columns:
            val = returns_df.loc[tp.taxpayer_id].get("submission_date")
            if pd.notnull(val):
                submission_date = pd.to_datetime(val).date()

        cs = evaluate_compliance_for_period(tp, due_date, submission_date, amount_due, amount_paid=amount_due)

        row = {
            "taxpayer_id": tp.taxpayer_id,
            "is_tax_resident": cs.is_tax_resident,
            "filing_status": cs.filing_status,
            "payment_status": cs.payment_status,
            "days_late": cs.days_late,
            "missing_return_count": cs.missing_return_count
        }
        rows.append(row)

    out_df = pd.DataFrame(rows)
    out_path = os.path.join(OUT_DIR, "compliance_sample.csv")
    out_df.to_csv(out_path, index=False)
    print(f"Wrote compliance results to {out_path}; rows={len(out_df)}")

if __name__ == "__main__":
    main()
