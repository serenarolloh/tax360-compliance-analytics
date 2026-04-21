# backend/app/main.py
from __future__ import annotations
import os
import json
import logging
from pathlib import Path
from typing import Optional

import joblib
import pandas as pd
from fastapi import FastAPI, Request, HTTPException, Body
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware

from backend.app.api.v1.router import api_router  # your router

# ---- Config / paths ----
ROOT = Path("/app")  # container root
ARTIFACTS = (ROOT / "artifacts")
DATA_DIR = (ROOT / "data")
POLICY_PATH = DATA_DIR / "policies" / "risk_policy.json"
FEATURES_CSV = DATA_DIR / "sample" / "features.csv"
FINAL_RISKS_CSV = DATA_DIR / "sample" / "final_risk_scores.csv"
AUDIT_LOG = ARTIFACTS / "audit.log"

# admin token env
ADMIN_TOKEN = os.environ.get("TAX360_ADMIN_TOKEN", "")

# ---- Logging ----
logger = logging.getLogger("tax360")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

app = FastAPI(title="Tax360 Scoring API", version="0.1.0")

# Dev-friendly CORS (tighten for production)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _load_artifacts(app: FastAPI) -> dict:
    """Load model, scaler, policy and feature tables into app.state (idempotent)."""
    app.state.model = None
    app.state.scaler = None
    app.state.policy = None
    app.state.features_df = None
    app.state.final_df = None

    try:
        mpath = ARTIFACTS / "isolation_forest.joblib"
        if mpath.exists():
            app.state.model = joblib.load(mpath)
            logger.info("Loaded model from %s", mpath)
        else:
            logger.info("Model not found at %s", mpath)
    except Exception as e:
        logger.exception("Failed loading model: %s", e)

    try:
        spath = ARTIFACTS / "scaler.joblib"
        if spath.exists():
            app.state.scaler = joblib.load(spath)
            logger.info("Loaded scaler from %s", spath)
        else:
            logger.info("Scaler not found at %s", spath)
    except Exception as e:
        logger.exception("Failed loading scaler: %s", e)

    try:
        if POLICY_PATH.exists():
            with open(POLICY_PATH, "r") as f:
                app.state.policy = json.load(f)
            logger.info("Loaded policy from %s", POLICY_PATH)
        else:
            logger.info("Policy not found at %s", POLICY_PATH)
    except Exception as e:
        logger.exception("Failed loading policy: %s", e)

    try:
        if FEATURES_CSV.exists():
            app.state.features_df = pd.read_csv(FEATURES_CSV, dtype={"taxpayer_id": str})
            logger.info("Loaded features (%d rows) from %s", len(app.state.features_df), FEATURES_CSV)
        else:
            logger.info("Features CSV not found at %s", FEATURES_CSV)
    except Exception as e:
        logger.exception("Failed loading features CSV: %s", e)

    try:
        if FINAL_RISKS_CSV.exists():
            app.state.final_df = pd.read_csv(FINAL_RISKS_CSV, dtype={"taxpayer_id": str})
            logger.info("Loaded final risk CSV (%d rows) from %s", len(app.state.final_df), FINAL_RISKS_CSV)
        else:
            logger.info("Final risk CSV not found at %s", FINAL_RISKS_CSV)
    except Exception as e:
        logger.exception("Failed loading final risk CSV: %s", e)

    # init audit log path + writer
    try:
        ARTIFACTS.mkdir(parents=True, exist_ok=True)
        app.state.audit_log_path = AUDIT_LOG
        def _write_audit(entry: dict):
            try:
                with open(app.state.audit_log_path, "a", encoding="utf-8") as fh:
                    fh.write(json.dumps(entry, default=str) + "\n")
            except Exception as e:
                logger.exception("Failed writing audit entry: %s", e)
        app.state.write_audit = _write_audit
        logger.info("Audit log path set to %s", app.state.audit_log_path)
    except Exception as e:
        logger.exception("Failed setting up audit log: %s", e)

    return {
        "model_loaded": bool(app.state.model),
        "scaler_loaded": bool(app.state.scaler),
        "policy_loaded": bool(app.state.policy),
        "features_rows": int(len(app.state.features_df)) if app.state.features_df is not None else 0,
    }


@app.on_event("startup")
def on_startup():
    res = _load_artifacts(app)
    logger.info("Startup loaded artifacts: %s", res)


# Health endpoints
@app.get("/health")
def health():
    return {
        "status": "ok",
        "model_loaded": bool(app.state.model),
        "scaler_loaded": bool(app.state.scaler),
        "policy_loaded": bool(app.state.policy),
        "features_rows": int(len(app.state.features_df)) if app.state.features_df is not None else 0,
    }


@app.get("/health/live")
def liveness():
    return {"live": True}


@app.get("/health/ready")
def readiness():
    ready = bool(app.state.model and app.state.scaler and app.state.features_df is not None)
    status = 200 if ready else 503
    return JSONResponse(status_code=status, content={
        "ready": ready,
        "model_loaded": bool(app.state.model),
        "scaler_loaded": bool(app.state.scaler),
        "policy_loaded": bool(app.state.policy),
        "features_rows": int(len(app.state.features_df)) if app.state.features_df is not None else 0,
    })


# Admin reload endpoint
@app.post("/admin/reload")
def admin_reload(token: Optional[str] = Body(None, embed=True)):
    if ADMIN_TOKEN:
        if not token or token != ADMIN_TOKEN:
            raise HTTPException(status_code=401, detail="Invalid admin token")
    res = _load_artifacts(app)
    return {"reloaded": True, **res}


# global exception handler (keeps behavior the same)
@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    logger.exception("Unhandled exception while processing request: %s %s", request.method, request.url)
    return JSONResponse(status_code=500, content={"detail": "internal server error"})


# include your router
app.include_router(api_router)