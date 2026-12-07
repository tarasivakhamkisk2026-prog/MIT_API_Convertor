from fastapi import APIRouter

from .health import router as health_router

# Без API-ключа.
public_router = APIRouter(tags=["Службові"])
public_router.include_router(health_router)
