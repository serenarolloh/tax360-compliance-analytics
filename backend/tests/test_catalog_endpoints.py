# backend/tests/test_catalog_endpoints.py
import os, json
from fastapi.testclient import TestClient
from backend.app.main import app
import pandas as pd

def setup_catalog_state():
    # minimal features csv
    df = pd.DataFrame([{"taxpayer_id":"TPTEST01","registered_name":"Test Ltd","sector":"retail","turnover_band":"low","region":"Nairobi","active":True,"final_score":0.1,"risk_band":"LOW"}])
    app.state.features_df = df

    # final risk list
    final = pd.DataFrame([{"taxpayer_id":"TPTEST01","final_score":0.1,"risk_band":"LOW","rank":1,"top_features":json.dumps([{"f":"z_invoice_count","v":1.2}])}])
    app.state.final_df = final

def test_risks_list():
    setup_catalog_state()
    client = TestClient(app)
    resp = client.get("/risks")
    assert resp.status_code == 200
    data = resp.json()
    assert isinstance(data, list)
    assert any(r["taxpayer_id"]=="TPTEST01" for r in data)

def test_entity_view():
    setup_catalog_state()
    client = TestClient(app)
    resp = client.get("/entity/TPTEST01")
    assert resp.status_code == 200
    j = resp.json()
    assert j["taxpayer_id"] == "TPTEST01"
    assert "features" in j