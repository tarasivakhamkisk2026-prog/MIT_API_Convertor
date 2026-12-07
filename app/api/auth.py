import os
from secrets import compare_digest
from typing import Annotated

from fastapi import HTTPException, Security
from fastapi.security import APIKeyHeader

api_key = APIKeyHeader(name="X-API-Key", auto_error=False)


def require_api_key(key: Annotated[str | None, Security(api_key)]) -> None:
    expected = os.environ.get("MIT_API_KEY")
    if not expected or not key or not compare_digest(key.encode(), expected.encode()):
        raise HTTPException(401, "Потрібен дійсний ключ API")
