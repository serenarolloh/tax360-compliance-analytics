# backend/app/api/v1/endpoints/catalog.py
from __future__ import annotations
from typing import Optional, List, Dict, Any
from fastapi import APIRouter, Request, HTTPException, Query
import pandas as pd
import os
import json
from pydantic import BaseModel

router = APIRouter(tags=["catalog"])

class RiskRow(BaseModel):
    taxpayer_id: str
    final_score: float
    risk_band: str
    rank: Optional[int] = None
    top_features: Optional[List[Dict[str, Any]]] = None

class EntityView(BaseModel):
    taxpayer_id: str
    profile: Dict[str, Any]
    features: Dict[str, Any]
    recent_invoices: List[Dict[str, Any]]
    recent_returns: List[Dict[str, Any]]

@router.get("/risks", response_model=List[RiskRow])
def get_risks(limit: int = Query(50, ge=1, le=1000), offset: int = Query(0, ge=0), request: Request = None, risk_band: Optional[str] = None):
    """
    Return a paginated list of top risks.
    Reads from request.app.state.final_df if available, else falls back to data/sample/final_risk_scores.csv.
    """
    s = request.app.state
    final_df = getattr(s, "final_df", None)
    if final_df is None:
        sample_path = os.path.join("data", "sample", "final_risk_scores.csv")
        if os.path.exists(sample_path):
            final_df = pd.read_csv(sample_path, dtype={"taxpayer_id": str})
        else:
            # try features fallback: sort by final_score column if present
            features = getattr(s, "features_df", None)
            if features is None or features.empty:
                return []
            final_df = features.copy()
            # If final_score column isn't present, attempt to use risk_score or ml_score
            if "final_score" not in final_df.columns:
                if "risk_score" in final_df.columns:
                    final_df["final_score"] = pd.to_numeric(final_df["risk_score"], errors="coerce").fillna(0.0)
                elif "ml_score" in final_df.columns:
                    final_df["final_score"] = pd.to_numeric(final_df["ml_score"], errors="coerce").fillna(0.0)
                else:
                    final_df["final_score"] = 0.0
            # Ensure risk_band exists
            if "risk_band" not in final_df.columns:
                final_df["risk_band"] = "UNKNOWN"
            # Keep only needed columns
            final_df = final_df[["taxpayer_id", "final_score", "risk_band"]].fillna({"risk_band": "UNKNOWN"})
            final_df["rank"] = final_df["final_score"].rank(ascending=False, method="first").astype(int)

    df = final_df.copy()
    if risk_band and "risk_band" in df.columns:
        df = df[df["risk_band"].astype(str).str.upper() == risk_band.upper()]
    # sort by final_score if present, else leave ordering
    if "final_score" in df.columns:
        df = df.sort_values(by="final_score", ascending=False).reset_index(drop=True)
        df["rank"] = df.index + 1
    else:
        df = df.reset_index(drop=True)
        if "rank" not in df.columns:
            df["rank"] = df.index + 1

    page = df.iloc[offset: offset + limit]
    results: List[RiskRow] = []
    for _, r in page.iterrows():
        top_features = None
        if "top_features" in r and pd.notna(r["top_features"]):
            try:
                top_features = json.loads(r["top_features"])
            except Exception:
                top_features = None
        results.append(RiskRow(
            taxpayer_id=str(r["taxpayer_id"]),
            final_score=float(r.get("final_score", 0.0)),
            risk_band=str(r.get("risk_band", "UNKNOWN")),
            rank=int(r.get("rank")) if "rank" in r else None,
            top_features=top_features
        ))
    return results

@router.get("/entity/{taxpayer_id}", response_model=EntityView)
def get_entity(taxpayer_id: str, request: Request, invoices_limit: int = 20):
    """
    Return taxpayer profile + features + recent invoices + recent returns.
    """
    s = request.app.state
    features_df = getattr(s, "features_df", None)
    if features_df is None or features_df.empty:
        raise HTTPException(status_code=500, detail="Feature store not available")

    # find taxpayer row
    row_df = features_df[features_df["taxpayer_id"] == str(taxpayer_id)]
    if row_df.empty:
        raise HTTPException(status_code=404, detail=f"Taxpayer {taxpayer_id} not found")

    row = row_df.iloc[0].to_dict()

    # try to load invoices and returns from sample CSVs if present (defensive)
    invoices_path = os.path.join("data", "sample", "invoices_sample.csv")
    returns_path = os.path.join("data", "sample", "returns_sample.csv")
    invoices: List[Dict[str, Any]] = []
    returns: List[Dict[str, Any]] = []

    # invoices: parse invoice_date if present in header, else read without parse_dates
    if os.path.exists(invoices_path):
        header = pd.read_csv(invoices_path, nrows=0)
        parse_dates = ["invoice_date"] if "invoice_date" in header.columns else None
        inv_df = pd.read_csv(invoices_path, dtype=str, parse_dates=parse_dates)
        if "issuer_taxpayer_id" in inv_df.columns:
            try:
                if parse_dates and "invoice_date" in inv_df.columns:
                    inv_df = inv_df.sort_values(by="invoice_date", ascending=False)
                invoices = inv_df[inv_df["issuer_taxpayer_id"] == taxpayer_id].head(invoices_limit).to_dict(orient="records")
            except Exception:
                invoices = inv_df[inv_df["issuer_taxpayer_id"] == taxpayer_id].head(invoices_limit).to_dict(orient="records")
        else:
            invoices = []

    # returns: read defensively and only sort by period if present
    if os.path.exists(returns_path):
        ret_df = pd.read_csv(returns_path, dtype=str)
        # filter for taxpayer first to reduce operations
        if "taxpayer_id" in ret_df.columns:
            filtered = ret_df[ret_df["taxpayer_id"] == taxpayer_id]
            if not filtered.empty:
                if "period" in filtered.columns:
                    try:
                        # If period is parseable as datetime-like, sort accordingly; else sort lexicographically
                        # try to coerce to datetime for better ordering, but fallback to string sort
                        try:
                            filtered["__period_dt"] = pd.to_datetime(filtered["period"], errors="coerce")
                            if filtered["__period_dt"].notna().any():
                                filtered = filtered.sort_values(by="__period_dt", ascending=False)
                            else:
                                filtered = filtered.sort_values(by="period", ascending=False)
                        except Exception:
                            filtered = filtered.sort_values(by="period", ascending=False)
                        returns = filtered.head(5).drop(columns=[c for c in filtered.columns if c == "__period_dt"], errors="ignore").to_dict(orient="records")
                    except Exception:
                        returns = filtered.head(5).to_dict(orient="records")
                else:
                    # no period column — just return latest 5 rows as-is (or by index)
                    returns = filtered.head(5).to_dict(orient="records")
            else:
                returns = []
        else:
            returns = []

    profile = {
        "taxpayer_id": taxpayer_id,
        "registered_name": row.get("registered_name", None),
        "sector": row.get("sector", None),
        "turnover_band": row.get("turnover_band", None),
        "region": row.get("region", None),
        "active": bool(row.get("active", False)),
    }

    # exclude heavy/unneeded keys from features (adjust as desired)
    features = {k: row[k] for k in row.keys() if k not in ["taxpayer_id", "registered_name"]}

    return EntityView(
        taxpayer_id=taxpayer_id,
        profile=profile,
        features=features,
        recent_invoices=invoices,
        recent_returns=returns
    )

@router.get("/search")
def search(query: str = Query(..., min_length=1), limit: int = Query(20, ge=1, le=200), request: Request = None):
    s = request.app.state
    features_df = getattr(s, "features_df", None)
    if features_df is None or features_df.empty:
        return []
    q = str(query).lower()
    # search in taxpayer_id and registered_name if available
    matches = features_df[
        features_df["taxpayer_id"].str.contains(q, case=False, na=False) |
        features_df.get("registered_name", pd.Series(dtype=str)).str.contains(q, case=False, na=False)
    ]
    matches = matches.head(limit)
    cols = [c for c in ["taxpayer_id", "registered_name", "sector", "turnover_band", "region"] if c in matches.columns]
    return matches[cols].to_dict(orient="records")