from fastapi import APIRouter

from .endpoints import score
from .endpoints import catalog  # ensure relative import path matches

api_router = APIRouter()
api_router.include_router(score.router, prefix="/score", tags=["scoring"])
api_router.include_router(catalog.router, prefix="", tags=["catalog"])