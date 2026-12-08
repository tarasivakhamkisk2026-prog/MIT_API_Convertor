from fastapi import APIRouter, Depends

from .auth import require_api_key
from .catalog import router as catalog_router
from .conversions import router as conversions_router
from .files import router as files_router
from .health import router as health_router
from .version import router as version_router

# Без API-ключа.
public_router = APIRouter(tags=["Службові"])
public_router.include_router(health_router)
public_router.include_router(version_router)

data_router = APIRouter()
data_router.include_router(files_router)
data_router.include_router(conversions_router)
data_router.include_router(catalog_router)

api_router = APIRouter(dependencies=[Depends(require_api_key)])
api_router.include_router(data_router)
