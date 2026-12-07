from fastapi import FastAPI

from .api.router import public_router


def create_app() -> FastAPI:
    app = FastAPI(title="MIT API Convertor", version="0.1.0")
    app.include_router(public_router)
    return app


app = create_app()
