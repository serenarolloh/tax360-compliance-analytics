# backend/app/main.py
from __future__ import annotations

import json
import logging
import os
from pathlib import Path
from typing import Optional

import joblib
import pandas as pd
from fastapi import FastAPI, Request, HTTPException, Body
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware

from backend.app.api.v1.router import api_router
from backend.app.core.config import settings

logger = logging.getLogger("tax360")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

app = FastAPI(title="Tax360 Scoring API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ── Startup ───────────────────────────────────────────────────────────────────

@app.on_event("startup")
def on_startup():
    # Create DB tables if they don't exist (safe to call repeatedly)
    try:
        from backend.app.core.database import create_tables, check_connection
        if check_connection():
            create_tables()
            logger.info("Database ready.")
        else:
            logger.warning("Database not reachable at startup – DB features disabled.")
    except Exception as exc:
        logger.warning("DB startup check failed: %s", exc)

    # Load ML artifacts into app.state for legacy CSV-based endpoints
    _load_artifacts(app)


def _load_artifacts(app: FastAPI) -> dict:
    """Load model + scaler + policy + CSV feature tables into app.state (legacy support)."""
    app.state.model = None
    app.state.scaler = None
    app.state.policy = None
    app.state.features_df = None
    app.state.final_df = None

    ARTIFACTS = settings.ARTIFACT_DIR
    DATA_DIR = settings.DATA_DIR
    POLICY_PATH = DATA_DIR.parent / "policies" / "risk_policy.json"
    FEATURES_CSV = DATA_DIR / "features.csv"
    FINAL_RISKS_CSV = DATA_DIR / "final_risk_scores.csv"

    try:
        mpath = ARTIFACTS / "isolation_forest.joblib"
        if mpath.exists():
            app.state.model = joblib.load(mpath)
    except Exception as e:
        logger.warning("Model load failed: %s", e)

    try:
        spath = ARTIFACTS / "scaler.joblib"
        if spath.exists():
            app.state.scaler = joblib.load(spath)
    except Exception as e:
        logger.warning("Scaler load failed: %s", e)

    try:
        if POLICY_PATH.exists():
            with open(POLICY_PATH) as f:
                app.state.policy = json.load(f)
    except Exception as e:
        logger.warning("Policy load failed: %s", e)

    try:
        if FEATURES_CSV.exists():
            app.state.features_df = pd.read_csv(FEATURES_CSV, dtype={"taxpayer_id": str})
    except Exception as e:
        logger.warning("Features CSV load failed: %s", e)

    try:
        if FINAL_RISKS_CSV.exists():
            app.state.final_df = pd.read_csv(FINAL_RISKS_CSV, dtype={"taxpayer_id": str})
    except Exception as e:
        logger.warning("Final risk CSV load failed: %s", e)

    # Audit log writer
    try:
        ARTIFACTS.mkdir(parents=True, exist_ok=True)
        audit_path = ARTIFACTS / "audit.log"
        app.state.audit_log_path = audit_path

        def _write_audit(entry: dict):
            try:
                with open(audit_path, "a", encoding="utf-8") as fh:
                    fh.write(json.dumps(entry, default=str) + "\n")
            except Exception:
                pass

        app.state.write_audit = _write_audit
    except Exception as e:
        logger.warning("Audit log setup failed: %s", e)

    return {
        "model_loaded": bool(app.state.model),
        "scaler_loaded": bool(app.state.scaler),
        "policy_loaded": bool(app.state.policy),
        "features_rows": int(len(app.state.features_df)) if app.state.features_df is not None else 0,
    }


# ── Health endpoints ──────────────────────────────────────────────────────────

@app.get("/health")
def health():
    from backend.app.core.database import check_connection
    return {
        "status": "ok",
        "db_connected": check_connection(),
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
    from backend.app.core.database import check_connection
    db_ok = check_connection()
    model_ok = bool(app.state.model)
    ready = db_ok or model_ok  # ready if either DB or legacy CSV mode works
    return JSONResponse(
        status_code=200 if ready else 503,
        content={
            "ready": ready,
            "db_connected": db_ok,
            "model_loaded": model_ok,
        },
    )


# ── Admin endpoints ───────────────────────────────────────────────────────────

@app.post("/admin/reload")
def admin_reload(token: Optional[str] = Body(None, embed=True)):
    if settings.ADMIN_TOKEN:
        if not token or token != settings.ADMIN_TOKEN:
            raise HTTPException(status_code=401, detail="Invalid admin token")
    res = _load_artifacts(app)
    return {"reloaded": True, **res}


@app.post("/admin/rescore")
def admin_rescore(token: Optional[str] = Body(None, embed=True)):
    if settings.ADMIN_TOKEN:
        if not token or token != settings.ADMIN_TOKEN:
            raise HTTPException(status_code=401, detail="Invalid admin token")
    from backend.app.core.database import SessionLocal
    from backend.app.services.scoring_service import score_all_from_db, _reload_artifacts
    _reload_artifacts()
    db = SessionLocal()
    try:
        count = score_all_from_db(db)
    finally:
        db.close()
    return {"rescored": True, "count": count}


@app.post("/admin/seed")
def admin_seed(
    token:        Optional[str] = Body(None, embed=True),
    n_taxpayers:  int           = Body(1000),
    n_invoices:   int           = Body(20000),
    seed:         int           = Body(42),
    clear:        bool          = Body(False),
    from_csv:     bool          = Body(False),
):
    """
    Populate the database with synthetic data.
    from_csv=true: load from pre-generated CSVs in data/sample/ (faster, no generator import needed).
    from_csv=false: generate fresh synthetic data then load (requires generator in PYTHONPATH).
    """
    if settings.ADMIN_TOKEN:
        if not token or token != settings.ADMIN_TOKEN:
            raise HTTPException(status_code=401, detail="Invalid admin token")
    from backend.app.core.database import SessionLocal
    db = SessionLocal()
    try:
        if from_csv:
            from backend.app.services.synthetic_data_service import seed_from_existing_csvs
            summary = seed_from_existing_csvs(db, base_dir=str(settings.DATA_DIR))
        else:
            from backend.app.services.synthetic_data_service import seed_from_generator
            summary = seed_from_generator(
                db,
                n_taxpayers=n_taxpayers,
                n_invoices=n_invoices,
                seed=seed,
                base_dir=str(settings.DATA_DIR),
                clear_existing=clear,
            )
    finally:
        db.close()
    _load_artifacts(app)
    return {"seeded": True, "mode": "from_csv" if from_csv else "generated", **summary}


@app.post("/admin/backfill-history")
def admin_backfill_history(
    token:          Optional[str] = Body(None, embed=True),
    n_months:       int           = Body(12),
    seed:           int           = Body(42),
    clear_existing: bool          = Body(False),
):
    """Backfill synthetic monthly score history for all taxpayers that have a current score."""
    if settings.ADMIN_TOKEN:
        if not token or token != settings.ADMIN_TOKEN:
            raise HTTPException(status_code=401, detail="Invalid admin token")
    from backend.app.core.database import SessionLocal
    from backend.app.services.synthetic_data_service import seed_score_history
    db = SessionLocal()
    try:
        n = seed_score_history(db, n_months=n_months, seed=seed, clear_existing=clear_existing)
    finally:
        db.close()
    return {"backfilled": True, "history_rows_inserted": n}


# ── Global exception handler ──────────────────────────────────────────────────

@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    logger.exception("Unhandled exception: %s %s", request.method, request.url)
    return JSONResponse(status_code=500, content={"detail": "internal server error"})


app.include_router(api_router)
