# backend/app/api/v1/endpoints/score.py
from __future__ import annotations
import json
from typing import List, Optional, Dict, Any, Tuple

import pandas as pd
import numpy as np
from fastapi import APIRouter, HTTPException, status, Body, Request
from pydantic import BaseModel, Field
from datetime import datetime, timezone

router = APIRouter(tags=["score"])

# -------------------------
# Pydantic models
# -------------------------
class ScoreRequestSingle(BaseModel):
    taxpayer_id: str = Field(..., example="TP100005")

class FeatureRecord(BaseModel):
    taxpayer_id: str
    overrides: Optional[Dict[str, Any]] = None

class BatchRequest(BaseModel):
    taxpayer_ids: Optional[List[str]] = None
    records: Optional[List[FeatureRecord]] = None

class ScoreExplain(BaseModel):
    rule_reasons: List[str]
    ml_drivers: List[Dict[str, Any]]

class ScoreResponse(BaseModel):
    taxpayer_id: str
    ml_score: float
    rule_score: float
    final_score: float
    risk_band: str
    rank: Optional[int] = None
    explainer: ScoreExplain
    generated_at: str

# -------------------------
# Helper functions
# -------------------------
def compute_rule_score_from_row(row: pd.Series, policy: Dict) -> Tuple[float, List[str]]:
    rd = policy.get("rule_definitions", {}) if policy else {}
    contributions: List[float] = []
    reasons: List[str] = []

    mr = int(row.get("missing_return_count", 0)) if "missing_return_count" in row else 0
    if mr >= 2:
        contributions.append(float(rd.get("missing_return_2_plus", 0.0)))
        reasons.append(f"missing_return_count>=2 (+{rd.get('missing_return_2_plus')})")
    elif mr == 1:
        contributions.append(float(rd.get("missing_return_1_plus", 0.0)))
        reasons.append(f"missing_return_count==1 (+{rd.get('missing_return_1_plus')})")

    filing = str(row.get("filing_status", "")).upper() if "filing_status" in row else ""
    if filing == "MISSING":
        contributions.append(float(rd.get("filing_missing", 0.0)))
        reasons.append(f"filing_status=MISSING (+{rd.get('filing_missing')})")

    payment = str(row.get("payment_status", "")).upper() if "payment_status" in row else ""
    if payment == "UNPAID":
        contributions.append(float(rd.get("payment_unpaid", 0.0)))
        reasons.append(f"payment_status=UNPAID (+{rd.get('payment_unpaid')})")
    elif payment == "PARTIAL":
        contributions.append(float(rd.get("payment_partial", 0.0)))
        reasons.append(f"payment_status=PARTIAL (+{rd.get('payment_partial')})")

    ratio = float(row.get("invoice_to_declared_sales_ratio", 0.0)) if "invoice_to_declared_sales_ratio" in row else 0.0
    if ratio >= 3.0:
        contributions.append(float(rd.get("invoice_vs_declared_ratio_3.0", 0.0)))
        reasons.append(f"invoice_to_declared_sales_ratio>={3.0} (+{rd.get('invoice_vs_declared_ratio_3.0')})")
    elif ratio >= 1.5:
        contributions.append(float(rd.get("invoice_vs_declared_ratio_1.5", 0.0)))
        reasons.append(f"invoice_to_declared_sales_ratio>={1.5} (+{rd.get('invoice_vs_declared_ratio_1.5')})")

    raw = float(sum(contributions))
    return raw, reasons

def normalize_rule_score(raw_score: float, policy: Dict) -> float:
    if not policy:
        return 0.0
    rd = policy.get("rule_definitions", {})
    max_possible = sum([float(v) for v in rd.values() if isinstance(v, (int, float))])
    if max_possible <= 0:
        return 0.0
    return min(1.0, raw_score / max_possible)

def combine_scores(ml_score: float, rule_score: float, policy: Dict) -> float:
    w_ml = float(policy.get("ml_weight", 0.6)) if policy else 0.6
    w_rule = float(policy.get("rule_weight", 0.4)) if policy else 0.4
    return float(w_ml * ml_score + w_rule * rule_score)

def get_ml_drivers_from_row(row: pd.Series, top_k: int = 3):
    if "top_features" in row and pd.notna(row["top_features"]):
        try:
            parsed = json.loads(row["top_features"])
            return parsed[:top_k]
        except Exception:
            return []
    return []

def get_rank_if_available(taxpayer_id: str, final_df: Optional[pd.DataFrame]):
    if final_df is None:
        return None
    row = final_df[final_df["taxpayer_id"] == taxpayer_id]
    if row.empty:
        return None
    return int(row.iloc[0].get("rank")) if "rank" in row.columns else None

# -------------------------
# Endpoints
# -------------------------
@router.get("/health")
def health(request: Request):
    s = request.app.state
    features_rows = int(len(getattr(s, "features_df"))) if getattr(s, "features_df", None) is not None else 0
    return {
        "status": "ok",
        "model_loaded": bool(getattr(s, "model", None)),
        "scaler_loaded": bool(getattr(s, "scaler", None)),
        "policy_loaded": bool(getattr(s, "policy", None)),
        "features_rows": features_rows,
    }

@router.get("/policy")
def get_policy(request: Request):
    policy = getattr(request.app.state, "policy", None)
    if not policy:
        raise HTTPException(status_code=404, detail="Policy not found")
    return policy

@router.get("/{taxpayer_id}", response_model=ScoreResponse)
def score_taxpayer(taxpayer_id: str, request: Request):
    s = request.app.state
    features_df: pd.DataFrame = getattr(s, "features_df", None)
    policy: dict = getattr(s, "policy", {}) or {}
    model = getattr(s, "model", None)
    final_df = getattr(s, "final_df", None)

    if features_df is None or features_df.empty:
        raise HTTPException(status_code=500, detail="Feature store not available")

    row_df = features_df[features_df["taxpayer_id"] == str(taxpayer_id)]
    if row_df.empty:
        # explicit, friendly 404 for tests and clients
        raise HTTPException(status_code=404, detail=f"Taxpayer {taxpayer_id} not found in features table")
    row = row_df.iloc[0]

    # rule score
    raw_rule, rule_reasons = compute_rule_score_from_row(row, policy or {})
    rule_score = normalize_rule_score(raw_rule, policy or {})

    # ML score retrieval / computation
    ml_score: Optional[float] = None
    if "risk_score" in row:
        try:
            ml_score = float(row["risk_score"])
        except Exception:
            ml_score = None
    elif final_df is not None and "ml_score" in final_df.columns:
        sel = final_df[final_df["taxpayer_id"] == taxpayer_id]
        if not sel.empty:
            try:
                ml_score = float(sel.iloc[0]["ml_score"])
            except Exception:
                ml_score = None

    if ml_score is None:
        # compute from model + z_ columns if possible
        if model is None:
            raise HTTPException(status_code=500, detail="ML model not available to compute ml_score")
        z_cols = [c for c in features_df.columns if c.startswith("z_")]
        if len(z_cols) == 0:
            raise HTTPException(status_code=500, detail="No z_ columns available; cannot compute ml_score")
        try:
            x = np.array([float(row[c]) for c in z_cols]).reshape(1, -1)
            raw_arr = -model.decision_function(x)  # higher = more anomalous
            raw_scalar = float(np.ravel(raw_arr)[0])
            # Map raw_scalar to 0..1 with sigmoid for a stable score
            ml_score = float(1.0 / (1.0 + np.exp(-raw_scalar)))
            ml_score = float(np.clip(ml_score, 0.0, 1.0))
        except Exception:
            raise HTTPException(status_code=500, detail="Failed to compute ml_score from model")

    final_score = combine_scores(ml_score, rule_score, policy or {})

    rank = get_rank_if_available(str(taxpayer_id), final_df)
    ml_drivers = get_ml_drivers_from_row(row)
    expl = ScoreExplain(rule_reasons=rule_reasons, ml_drivers=ml_drivers)

    resp = ScoreResponse(
        taxpayer_id=str(taxpayer_id),
        ml_score=float(ml_score),
        rule_score=float(rule_score),
        final_score=float(final_score),
        risk_band=str(row.get("risk_band", "UNKNOWN")) if "risk_band" in row else "UNKNOWN",
        rank=rank,
        explainer=expl,
        generated_at=datetime.now(timezone.utc).isoformat(),
    )

    # Audit (best-effort)
    try:
        audit_entry = {
            "ts": datetime.now(timezone.utc).isoformat(),
            "taxpayer_id": taxpayer_id,
            "final_score": resp.final_score,
            "ml_score": resp.ml_score,
            "rule_score": resp.rule_score,
            "model_loaded": bool(model),
            "policy_name": policy.get("policy_name") if isinstance(policy, dict) else None,
            "source_ip": request.client.host if request.client else None,
        }
        write_audit = getattr(request.app.state, "write_audit", None)
        if write_audit:
            write_audit(audit_entry)
    except Exception:
        # audit must not break the response
        pass

    return resp

@router.post("/batch", response_model=List[ScoreResponse])
def score_batch(req: BatchRequest = Body(...), request: Request = None):
    results: List[ScoreResponse] = []
    if (not req.taxpayer_ids) and (not req.records):
        raise HTTPException(status_code=400, detail="Provide taxpayer_ids or full records")

    # Score by taxpayer_id list
    for tid in (req.taxpayer_ids or []):
        try:
            resp = score_taxpayer(tid, request)
            results.append(resp)
        except HTTPException as e:
            results.append(ScoreResponse(
                taxpayer_id=tid,
                ml_score=0.0,
                rule_score=0.0,
                final_score=0.0,
                risk_band="ERROR",
                rank=None,
                explainer=ScoreExplain(rule_reasons=[f"error: {e.detail}"], ml_drivers=[]),
                generated_at=datetime.now(timezone.utc).isoformat(),
            ))

    # Score records with overrides
    for rec in (req.records or []):
        tid = rec.taxpayer_id
        s = request.app.state
        features_df: pd.DataFrame = getattr(s, "features_df", None)
        policy: dict = getattr(s, "policy", {}) or {}
        model = getattr(s, "model", None)
        final_df = getattr(s, "final_df", None)

        if features_df is None or features_df.empty:
            raise HTTPException(status_code=500, detail="Feature store not available")

        row_df = features_df[features_df["taxpayer_id"] == tid]
        if row_df.empty:
            row_ser = pd.Series({"taxpayer_id": tid})
        else:
            row_ser = row_df.iloc[0].copy()

        if rec.overrides:
            for k, v in rec.overrides.items():
                row_ser[k] = v

        raw_rule, rule_reasons = compute_rule_score_from_row(row_ser, policy or {})
        rule_score = normalize_rule_score(raw_rule, policy or {})

        ml_score: Optional[float] = None
        if "risk_score" in row_ser:
            try:
                ml_score = float(row_ser["risk_score"])
            except Exception:
                ml_score = None
        else:
            if final_df is not None and "ml_score" in final_df.columns:
                sel = final_df[final_df["taxpayer_id"] == tid]
                if not sel.empty:
                    try:
                        ml_score = float(sel.iloc[0]["ml_score"])
                    except Exception:
                        ml_score = None

        if ml_score is None:
            if model is None:
                ml_score = 0.0
            else:
                z_cols = [c for c in features_df.columns if c.startswith("z_")]
                try:
                    x = np.array([float(row_ser[c]) for c in z_cols]).reshape(1, -1)
                    raw_arr = -model.decision_function(x)
                    raw_scalar = float(np.ravel(raw_arr)[0])
                    ml_score = float(1.0 / (1.0 + np.exp(-raw_scalar)))
                    ml_score = float(np.clip(ml_score, 0.0, 1.0))
                except Exception:
                    ml_score = 0.0

        final_score = combine_scores(ml_score, rule_score, policy or {})
        ml_drivers = get_ml_drivers_from_row(row_ser)
        expl = ScoreExplain(rule_reasons=rule_reasons, ml_drivers=ml_drivers)
        resp = ScoreResponse(
            taxpayer_id=tid,
            ml_score=float(ml_score),
            rule_score=float(rule_score),
            final_score=float(final_score),
            risk_band=str(row_ser.get("risk_band", "UNKNOWN")) if "risk_band" in row_ser else "UNKNOWN",
            rank=get_rank_if_available(tid, final_df),
            explainer=expl,
            generated_at=datetime.now(timezone.utc).isoformat(),
        )

        # audit (best-effort)
        try:
            audit_entry = {
                "ts": datetime.now(timezone.utc).isoformat(),
                "taxpayer_id": tid,
                "final_score": resp.final_score,
                "ml_score": resp.ml_score,
                "rule_score": resp.rule_score,
                "model_loaded": bool(model),
                "policy_name": policy.get("policy_name") if isinstance(policy, dict) else None,
                "source_ip": request.client.host if request.client else None,
            }
            write_audit = getattr(request.app.state, "write_audit", None)
            if write_audit:
                write_audit(audit_entry)
        except Exception:
            pass

        results.append(resp)

    return results