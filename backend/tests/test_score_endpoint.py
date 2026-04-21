# tests/test_score_endpoint.py
import os
import json
import pandas as pd
import numpy as np
from fastapi.testclient import TestClient
from backend.app.main import app
from backend.app.api.v1.endpoints import score as score_mod

# Dummy model used for tests: exposes decision_function(X) -> numpy array
class DummyModel:
    def decision_function(self, X):
        # return a single constant negative value per row (shape: n_samples,)
        # using -0.5 so raw = -(-0.5) = 0.5, but normalization in the code maps single-value raw to 0.0
        return np.array([-0.5] * X.shape[0])

def setup_test_state():
    # small features DataFrame with z_ columns plus rule columns
    df = pd.DataFrame([
        {
            "taxpayer_id": "TPTEST01",
            "missing_return_count": 1,
            "filing_status": "ON_TIME",
            "payment_status": "PAID",
            "invoice_to_declared_sales_ratio": 1.0,
            "risk_score": 0.1,
            "z_invoice_count": 0.1,
            "z_total_invoice_sales": 0.2,
            "z_pct_zero_rate_invoices": 0.0,
            "risk_band": "LOW",
            "top_features": json.dumps([{"f":"z_pct_zero_rate_invoices","v":0.0}])
        },
        {
            "taxpayer_id": "TP100001",
            "missing_return_count": 0,
            "filing_status": "MISSING",
            "payment_status": "UNPAID",
            "invoice_to_declared_sales_ratio": 3.5,
            "risk_score": 0.8,
            "z_invoice_count": 1.5,
            "z_total_invoice_sales": 2.1,
            "z_pct_zero_rate_invoices": 0.8,
            "risk_band": "HIGH",
            "top_features": json.dumps([{"f":"z_pct_zero_rate_invoices","v":1.2}])
        }
    ])
    # set app state
    app.state.features_df = df
    app.state.policy = {
        "policy_name": "test_policy",
        "ml_weight": 0.6,
        "rule_weight": 0.4,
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
    # set dummy model
    app.state.model = DummyModel()
    # ensure artifacts path exists for audit log
    os.makedirs("artifacts", exist_ok=True)
    app.state.audit_log_path = os.path.join("artifacts", "audit.log")
    # remove existing audit.log for clean tests
    try:
        os.remove(app.state.audit_log_path)
    except FileNotFoundError:
        pass
    # write_audit function
    def _write_audit(entry: dict):
        with open(app.state.audit_log_path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry) + "\n")
    app.state.write_audit = _write_audit

def test_score_taxpayer_success():
    setup_test_state()
    client = TestClient(app)
    resp = client.get("/score/TPTEST01")
    assert resp.status_code == 200
    j = resp.json()
    assert j["taxpayer_id"] == "TPTEST01"
    assert "ml_score" in j and "rule_score" in j and "final_score" in j
    # audit.log should be created after request
    assert os.path.exists(app.state.audit_log_path)
    with open(app.state.audit_log_path, "r", encoding="utf-8") as fh:
        lines = fh.readlines()
    assert len(lines) >= 1
    entry = json.loads(lines[-1])
    assert entry["taxpayer_id"] == "TPTEST01"

def test_score_taxpayer_404_for_missing():
    setup_test_state()
    client = TestClient(app)
    resp = client.get("/score/DOESNOTEXIST")
    assert resp.status_code == 404
    j = resp.json()
    assert j["detail"].startswith("Taxpayer")