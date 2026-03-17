#!/usr/bin/env bash
set -eu

# ensure directories exist
mkdir -p data/sample artifacts data/policies

# minimal features file (one dummy row) to avoid startup failures
cat > data/sample/features.csv <<'CSV'
taxpayer_id,is_tax_resident,active,sector,turnover_band,region,invoice_count
TPTEST01,True,True,retail,low,Nairobi,1
CSV

# minimal policy
cat > data/policies/risk_policy.json <<'JSON'
{
  "policy_name": "ci_minimal",
  "ml_weight": 0.6,
  "rule_weight": 0.4,
  "rule_definitions": {
    "missing_return_1_plus": 0.3,
    "missing_return_2_plus": 0.5,
    "filing_missing": 0.4,
    "payment_unpaid": 0.25,
    "payment_partial": 0.1,
    "invoice_vs_declared_ratio_1.5": 0.3,
    "invoice_vs_declared_ratio_3.0": 0.5
  }
}
JSON

# optional: empty scaler & model placeholders so joblib.load doesn't blow up if code tries to load them
python - <<'PY'
import joblib, os
os.makedirs("artifacts", exist_ok=True)
joblib.dump({"dummy": True}, "artifacts/scaler.joblib")
joblib.dump({"dummy": True}, "artifacts/isolation_forest.joblib")
PY

echo "CI artifacts prepared"