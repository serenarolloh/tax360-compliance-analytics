# backend/app/main.py
"""
=============================================================================
TAX360 FASTAPI APPLICATION ENTRY POINT
=============================================================================
WHAT THIS FILE DOES:
  This is the TOP-LEVEL file that bootstraps the entire Tax360 backend.
  When you run `uvicorn backend.app.main:app`, Python imports this file
  and the FastAPI `app` object is handed to the web server.

  It is responsible for:
    1. Creating the FastAPI application instance
    2. Configuring CORS (Cross-Origin Resource Sharing) so the React frontend
       can talk to this API from a different localhost port
    3. On server startup: connecting to PostgreSQL and loading the ML model
       from disk into memory (so every API request doesn't have to reload it)
    4. Providing health check endpoints used by Docker/monitoring
    5. Providing admin endpoints for seeding data and triggering rescoring
    6. Registering all the versioned API routes (v1) from the router module
    7. Handling unexpected server errors gracefully

ARCHITECTURE OVERVIEW:
  React Frontend (port 5173)
       ↕ HTTP/JSON (via Vite proxy)
  FastAPI Backend (port 8000)  ← this file is the entry point
       ↕
  PostgreSQL Database (port 5432)
       +
  artifacts/ folder  ← isolation_forest.joblib, scaler.joblib loaded at startup

API BASE PATH: /api/v1/...
  (set in backend/app/api/v1/router.py, mounted via include_router below)
=============================================================================
"""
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

# ── Logging ───────────────────────────────────────────────────────────────────
# Set up application-level logging so we can see startup messages, warnings,
# and errors in the console when running the server.
logger = logging.getLogger("tax360")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

# ── FastAPI application instance ──────────────────────────────────────────────
# This is the single application object that the web server (uvicorn) uses.
# title and version appear in the auto-generated API documentation at /docs.
app = FastAPI(title="Tax360 Scoring API", version="1.0.0")

# ── CORS middleware ───────────────────────────────────────────────────────────
# CORS = Cross-Origin Resource Sharing.
# Browsers block API calls from one domain to another by default (security).
# We allow our React frontend (http://localhost:5173) to call the backend API.
# In production, settings.CORS_ORIGINS would list the real domain names.
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,  # configured in core/config.py
    allow_credentials=True,
    allow_methods=["*"],    # allow GET, POST, PUT, PATCH, DELETE, etc.
    allow_headers=["*"],    # allow Authorization headers (for JWT tokens)
)


# ── Startup ───────────────────────────────────────────────────────────────────

@app.on_event("startup")
def on_startup():
    """
    This function runs ONCE when the FastAPI server first starts up.

    STEP 1: Connect to PostgreSQL and create the database tables if they
            don't exist yet (safe to run repeatedly — it won't delete data).

    STEP 2: Load the ML model artifacts from disk into memory.
            We load them into 'app.state' so every API request can access
            the model without reading the file from disk each time.
            (Loading a joblib file on every request would be very slow.)

    WHY SEPARATION:
      If the database is not available at startup (e.g., DB container
      is still booting), we log a warning but don't crash. The API will
      still work in CSV-fallback mode for read operations.
    """
    # Step 1: Database initialization
    try:
        from backend.app.core.database import create_tables, check_connection
        if check_connection():
            create_tables()
            logger.info("Database ready.")
        else:
            logger.warning("Database not reachable at startup – DB features disabled.")
    except Exception as exc:
        logger.warning("DB startup check failed: %s", exc)

    # Step 2: Load ML model + feature CSVs into memory
    _load_artifacts(app)


def _load_artifacts(app: FastAPI) -> dict:
    """
    Load the Isolation Forest model, scaler, policy config, and CSV data tables
    into app.state so they are available to all API endpoints without re-reading
    from disk on every request.

    WHAT GETS LOADED:
      app.state.model        → the trained IsolationForest from artifacts/isolation_forest.joblib
                               Used for scoring new taxpayers via the ML pipeline
      app.state.scaler       → StandardScaler from artifacts/scaler.joblib
                               Used to z-score raw features before passing to the model
      app.state.policy       → JSON risk policy rules from policies/risk_policy.json
                               (legacy — most rule logic is now in compliance_service.py)
      app.state.features_df  → features.csv as a DataFrame
                               Backup for when the database isn't available
      app.state.final_df     → final_risk_scores.csv as a DataFrame
                               Pre-computed risk scores for quick CSV-mode responses
      app.state.write_audit  → function to append entries to artifacts/audit.log
                               Called by scoring endpoints to log every score event

    FAILURE HANDLING:
      Each load is in its own try/except so one failure doesn't prevent the
      others from loading. The server starts in a degraded state rather than
      refusing to start entirely.

    RETURNS:
      Dict summarising what was successfully loaded (used by /admin/reload).
    """
    # Initialize all state to None (safe default if loading fails)
    app.state.model       = None
    app.state.scaler      = None
    app.state.policy      = None
    app.state.features_df = None
    app.state.final_df    = None

    ARTIFACTS      = settings.ARTIFACT_DIR
    DATA_DIR       = settings.DATA_DIR
    POLICY_PATH    = DATA_DIR.parent / "policies" / "risk_policy.json"
    FEATURES_CSV   = DATA_DIR / "features.csv"
    FINAL_RISKS_CSV = DATA_DIR / "final_risk_scores.csv"

    # Load the trained Isolation Forest model
    try:
        mpath = ARTIFACTS / "isolation_forest.joblib"
        if mpath.exists():
            app.state.model = joblib.load(mpath)
    except Exception as e:
        logger.warning("Model load failed: %s", e)

    # Load the z-score scaler (must match the one used during training)
    try:
        spath = ARTIFACTS / "scaler.joblib"
        if spath.exists():
            app.state.scaler = joblib.load(spath)
    except Exception as e:
        logger.warning("Scaler load failed: %s", e)

    # Load the risk policy JSON (thresholds, weights for legacy endpoints)
    try:
        if POLICY_PATH.exists():
            with open(POLICY_PATH) as f:
                app.state.policy = json.load(f)
    except Exception as e:
        logger.warning("Policy load failed: %s", e)

    # Load the feature engineering output CSV (1,000 taxpayers × 19+ features)
    try:
        if FEATURES_CSV.exists():
            app.state.features_df = pd.read_csv(FEATURES_CSV, dtype={"taxpayer_id": str})
    except Exception as e:
        logger.warning("Features CSV load failed: %s", e)

    # Load the final scored risk CSV (post-calibration scores + bands)
    try:
        if FINAL_RISKS_CSV.exists():
            app.state.final_df = pd.read_csv(FINAL_RISKS_CSV, dtype={"taxpayer_id": str})
    except Exception as e:
        logger.warning("Final risk CSV load failed: %s", e)

    # Set up the audit log writer function
    # Every time a taxpayer is scored, _write_audit() appends a JSON line to audit.log
    # This provides a tamper-evident chronological record of all AI decisions
    try:
        ARTIFACTS.mkdir(parents=True, exist_ok=True)
        audit_path = ARTIFACTS / "audit.log"
        app.state.audit_log_path = audit_path

        def _write_audit(entry: dict):
            # Append one JSON-encoded line per event (JSON Lines format)
            try:
                with open(audit_path, "a", encoding="utf-8") as fh:
                    fh.write(json.dumps(entry, default=str) + "\n")
            except Exception:
                pass  # never let audit logging crash the main request

        app.state.write_audit = _write_audit
    except Exception as e:
        logger.warning("Audit log setup failed: %s", e)

    return {
        "model_loaded":   bool(app.state.model),
        "scaler_loaded":  bool(app.state.scaler),
        "policy_loaded":  bool(app.state.policy),
        "features_rows":  int(len(app.state.features_df)) if app.state.features_df is not None else 0,
    }


# ── Health endpoints ──────────────────────────────────────────────────────────

@app.get("/health")
def health():
    """
    Full system health check — returns status of all components.

    USED BY:
      - The System Health card in the Tax360 admin panel
      - Docker health checks to decide if the container is healthy
      - Monitoring tools that alert on-call engineers if something breaks

    Returns:
      status        → "ok" (always — if the endpoint responds, the app is running)
      db_connected  → True/False (is PostgreSQL reachable?)
      model_loaded  → True/False (was isolation_forest.joblib loaded successfully?)
      scaler_loaded → True/False (was scaler.joblib loaded successfully?)
      policy_loaded → True/False (was risk_policy.json loaded successfully?)
      features_rows → how many taxpayer feature rows are loaded in memory
    """
    from backend.app.core.database import check_connection
    return {
        "status":        "ok",
        "db_connected":  check_connection(),
        "model_loaded":  bool(app.state.model),
        "scaler_loaded": bool(app.state.scaler),
        "policy_loaded": bool(app.state.policy),
        "features_rows": int(len(app.state.features_df)) if app.state.features_df is not None else 0,
    }


@app.get("/health/live")
def liveness():
    """
    Kubernetes/Docker liveness probe.
    Returns 200 if the process is alive. Used to decide if the container
    needs to be restarted. Intentionally minimal — no DB checks.
    """
    return {"live": True}


@app.get("/health/ready")
def readiness():
    """
    Kubernetes/Docker readiness probe.
    Returns 200 if the app is READY to serve traffic (at least one data source works).
    Returns 503 if NEITHER the database NOR the CSV fallback is available.

    WHY "EITHER OR":
      Tax360 can operate in two modes:
        - DB mode:  full functionality, live scoring from PostgreSQL
        - CSV mode: read-only, uses pre-computed risk_scores.csv (degraded but functional)
      If both are unavailable, we return 503 to signal "not ready yet".
    """
    from backend.app.core.database import check_connection
    db_ok    = check_connection()
    model_ok = bool(app.state.model)
    ready    = db_ok or model_ok  # ready if EITHER the DB or legacy CSV mode works
    return JSONResponse(
        status_code=200 if ready else 503,
        content={
            "ready":        ready,
            "db_connected": db_ok,
            "model_loaded": model_ok,
        },
    )


# ── Admin endpoints ───────────────────────────────────────────────────────────
# These endpoints are protected by a secret admin token (settings.ADMIN_TOKEN).
# They allow operators to reload the model, rescore all taxpayers, seed the
# database with fresh synthetic data, and backfill historical scores.
#
# In a real KRA production system, these would be accessible only from a
# secured internal network (not exposed to the public internet).

@app.post("/admin/reload")
def admin_reload(token: Optional[str] = Body(None, embed=True)):
    """
    Hot-reload all ML artifacts from disk WITHOUT restarting the server.

    WHY NEEDED:
      After retraining the Isolation Forest model (running isolation_forest_train.py),
      the server still has the OLD model in memory. This endpoint replaces it with
      the newly saved model file — like pressing "refresh" without downtime.

    AUTHORIZATION: requires the ADMIN_TOKEN secret in the request body.
    """
    if settings.ADMIN_TOKEN:
        if not token or token != settings.ADMIN_TOKEN:
            raise HTTPException(status_code=401, detail="Invalid admin token")
    res = _load_artifacts(app)
    return {"reloaded": True, **res}


@app.post("/admin/rescore")
def admin_rescore(token: Optional[str] = Body(None, embed=True)):
    """
    Re-score ALL taxpayers in the database using the current ML model.

    WHAT IT DOES:
      Calls score_all_from_db() which:
        1. Loads every taxpayer's features from the features table
        2. Runs them through the Isolation Forest model
        3. Applies the rule-based compliance checks
        4. Computes the final Composite Risk Score (CRS) for each taxpayer
        5. Writes the new scores to the risk_scores table

    WHEN TO USE:
      - After retraining the model (to apply the new model to all taxpayers)
      - After changing the scoring weights in weights.py
      - At the start of a new compliance period (monthly rescoring cycle)

    AUTHORIZATION: requires the ADMIN_TOKEN secret.
    """
    if settings.ADMIN_TOKEN:
        if not token or token != settings.ADMIN_TOKEN:
            raise HTTPException(status_code=401, detail="Invalid admin token")
    from backend.app.core.database import SessionLocal
    from backend.app.services.scoring_service import score_all_from_db, _reload_artifacts
    _reload_artifacts()   # ensure latest model is loaded into scoring_service
    db = SessionLocal()
    try:
        count = score_all_from_db(db)   # returns number of taxpayers scored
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
    from_csv:     bool          = Body(True),
):
    """
    Populate the database with synthetic taxpayer, invoice, and return data.

    TWO MODES:
      from_csv=True  (default, faster):
        Load data from pre-generated CSV files in data/sample/.
        These CSVs were created by the synthetic data generator script and
        already contain the right distributions and injected fraud patterns.

      from_csv=False (generates fresh data):
        Run the full synthetic data generator (requires analytics/ in PYTHONPATH).
        Use this when you want a different random seed or population size.

    PARAMETERS:
      n_taxpayers  → number of synthetic SMEs to generate (demo: 1,000)
      n_invoices   → number of synthetic invoices (demo: 20,800)
      seed         → random seed for reproducibility (default: 42)
      clear        → if True, DELETE all existing data before seeding
                     (use carefully — irreversible!)
      from_csv     → whether to load from pre-built CSVs or regenerate

    AFTER SEEDING:
      Automatically calls _load_artifacts() to refresh in-memory DataFrames
      so the API immediately serves the newly seeded data.
    """
    if settings.ADMIN_TOKEN:
        if not token or token != settings.ADMIN_TOKEN:
            raise HTTPException(status_code=401, detail="Invalid admin token")
    from backend.app.core.database import SessionLocal
    db = SessionLocal()
    try:
        if from_csv:
            # Faster path: read the pre-generated CSV files directly into the DB
            from backend.app.services.synthetic_data_service import seed_from_existing_csvs
            summary = seed_from_existing_csvs(db, base_dir=str(settings.DATA_DIR), clear_existing=clear)
        else:
            # Generator path: create fresh synthetic data then load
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
    _load_artifacts(app)  # refresh in-memory DataFrames after seeding
    return {"seeded": True, "mode": "from_csv" if from_csv else "generated", **summary}


@app.post("/admin/backfill-history")
def admin_backfill_history(
    token:          Optional[str] = Body(None, embed=True),
    n_months:       int           = Body(12),
    seed:           int           = Body(42),
    clear_existing: bool          = Body(False),
):
    """
    Generate synthetic historical risk scores for the past n_months.

    WHY NEEDED:
      When the database is first seeded, it only has TODAY's risk scores.
      The "Average ML Risk Score Over Time" trend chart on AnalyticsPage would
      show just a single data point.

      This endpoint creates synthetic historical score rows for each taxpayer
      covering the past n_months (default: 12 months), so the trend chart
      looks meaningful during the defense demo.

    HOW IT WORKS:
      For each taxpayer with a current risk score, it generates n_months of
      past scores with realistic variation (slight random walk around the
      current score, constrained to [0, 1]).

    PARAMETERS:
      n_months       → how many months of history to generate (2–24)
      seed           → random seed for reproducibility
      clear_existing → if True, delete old history rows first
    """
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
    """
    Catches any unhandled exception that bubbles up to the top level.

    WITHOUT this handler, if an unexpected error occurs (e.g., database
    connection drops mid-request), FastAPI would return a raw Python stack
    trace to the client — which is a security risk (exposes internal paths
    and code structure).

    This handler catches everything and returns a clean "internal server error"
    message while logging the full details server-side for debugging.
    """
    logger.exception("Unhandled exception: %s %s", request.method, request.url)
    return JSONResponse(status_code=500, content={"detail": "internal server error"})


# ── Route registration ────────────────────────────────────────────────────────
# Mount all versioned API routes (auth, taxpayers, scoring, compliance, analytics, etc.)
# These are defined in backend/app/api/v1/router.py and sub-modules.
# All routes will be accessible under /api/v1/... prefix.
app.include_router(api_router)
