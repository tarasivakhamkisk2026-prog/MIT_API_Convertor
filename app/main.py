import asyncio
import os
from contextlib import asynccontextmanager
from pathlib import Path
from threading import Event

from fastapi import Depends, FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from .api.auth import browser_router, require_guest_workspace
from .api.common import guest_storage
from .api.router import api_router, data_router, public_router
from .api.version import VERSION
from .catalog import CatalogUnavailable
from .storage import Conflict, GuestLimit, NotFound, UnsupportedConversion, get_storage
from .worker import run


@asynccontextmanager
async def lifespan(_app: FastAPI):
    if os.environ.get("MIT_EMBEDDED_WORKER", "1") == "0":
        yield
        return
    stop = Event()
    storage = await asyncio.to_thread(get_storage)
    worker = asyncio.create_task(asyncio.to_thread(run, storage, stop))
    try:
        yield
    finally:
        stop.set()
        await worker


async def handle_domain_error(_request: Request, error: Exception) -> JSONResponse:
    statuses = {NotFound: 404, Conflict: 409, UnsupportedConversion: 422, GuestLimit: 429, CatalogUnavailable: 503}
    detail = "Каталог Open Library тимчасово недоступний" if isinstance(error, CatalogUnavailable) else str(error)
    return JSONResponse({"detail": detail}, status_code=statuses[type(error)])


def create_app() -> FastAPI:
    app = FastAPI(title="MIT API Convertor", version=VERSION, lifespan=lifespan)
    app.include_router(public_router)
    app.include_router(api_router)
    app.include_router(browser_router)
    guest = FastAPI(openapi_url=None, docs_url=None, redoc_url=None, dependencies=[Depends(require_guest_workspace)])
    guest.dependency_overrides[get_storage] = guest_storage
    guest.include_router(data_router)
    app.mount("/converter/api", guest)
    app.mount("/converter", StaticFiles(directory=Path(__file__).with_name("web"), html=True), name="converter")
    for error in (NotFound, Conflict, UnsupportedConversion, GuestLimit, CatalogUnavailable):
        app.add_exception_handler(error, handle_domain_error)
        guest.add_exception_handler(error, handle_domain_error)
    return app


app = create_app()
