from fastapi import APIRouter

from .endpoints import score, catalog, auth, taxpayers, risk, compliance, analytics, features

api_router = APIRouter()

# ── Auth ──────────────────────────────────────────────────────────────────────
api_router.include_router(auth.router, prefix="/auth", tags=["auth"])

# ── Taxpayers ─────────────────────────────────────────────────────────────────
api_router.include_router(taxpayers.router, prefix="/taxpayers", tags=["taxpayers"])

# ── Risk (new DB-backed endpoints — must come before legacy /score/{id} catch-all) ──
api_router.include_router(risk.router, prefix="", tags=["risk"])

# ── Legacy endpoints (kept for backward compatibility) ────────────────────────
api_router.include_router(score.router,   prefix="/score",  tags=["scoring"])
api_router.include_router(catalog.router, prefix="",        tags=["catalog"])

# ── Compliance ────────────────────────────────────────────────────────────────
api_router.include_router(compliance.router, prefix="", tags=["compliance"])

# ── Analytics ─────────────────────────────────────────────────────────────────
api_router.include_router(analytics.router, prefix="", tags=["analytics"])

# ── Features ─────────────────────────────────────────────────────────────────
api_router.include_router(features.router, prefix="", tags=["features"])
