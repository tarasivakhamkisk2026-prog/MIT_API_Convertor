from fastapi import APIRouter, Depends

from .auth import require_api_key
from .conversions import router as conversions_router
from .files import router as files_router
from .health import router as health_router

# Без API-ключа.
public_router = APIRouter(tags=["Службові"])
public_router.include_router(health_router)

api_router = APIRouter(dependencies=[Depends(require_api_key)])
api_router.include_router(files_router)
api_router.include_router(conversions_router)
