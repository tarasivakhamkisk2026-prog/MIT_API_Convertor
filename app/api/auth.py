import os
from secrets import compare_digest
from time import time
from typing import Annotated

from fastapi import APIRouter, HTTPException, Request, Response, Security
from fastapi.security import APIKeyHeader
from pydantic import BaseModel, Field

from ..browser_access import BROWSER_COOKIE, SESSION_LIFETIME, access_expiry, sign_access

api_key = APIKeyHeader(name="X-API-Key", auto_error=False)
browser_router = APIRouter()


class BrowserAccess(BaseModel):
    access: str = Field(max_length=76)


def _require_same_origin(request: Request) -> None:
    origin = f"{request.url.scheme}://{request.url.netloc}"
    if request.headers.get("origin") != origin:
        raise HTTPException(403, "Запит з іншого джерела")


@browser_router.post("/converter/session", include_in_schema=False, status_code=204)
def create_browser_session(payload: BrowserAccess, request: Request) -> Response:
    _require_same_origin(request)
    expected = os.environ.get("MIT_API_KEY")
    expires = access_expiry(expected, "link", payload.access) if expected else None
    if expires is None:
        raise HTTPException(401, "Недійсне посилання доступу")

    now = int(time())
    deadline = min(expires, now + SESSION_LIFETIME)
    response = Response(status_code=204, headers={"Cache-Control": "no-store"})
    response.set_cookie(
        BROWSER_COOKIE, sign_access(expected, "session", deadline), max_age=deadline - now,
        httponly=True, secure=request.url.scheme == "https", samesite="strict",
    )
    return response


def require_api_key(request: Request, key: Annotated[str | None, Security(api_key)]) -> None:
    expected = os.environ.get("MIT_API_KEY")
    if expected and key is not None and compare_digest(key.encode(), expected.encode()):
        return
    if expected and key is None and access_expiry(expected, "session", request.cookies.get(BROWSER_COOKIE)):
        if request.method not in {"GET", "HEAD", "OPTIONS"}:
            _require_same_origin(request)
        return
    raise HTTPException(401, "Потрібен дійсний ключ API або активна сесія")
