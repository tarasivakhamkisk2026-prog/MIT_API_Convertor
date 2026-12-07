from pathlib import Path
from typing import Annotated

from fastapi import Depends, HTTPException, Query
from fastapi.responses import FileResponse

from ..storage import Storage, get_storage

StorageDep = Annotated[Storage, Depends(get_storage)]
Limit = Annotated[int, Query(ge=1, le=100)]
Offset = Annotated[int, Query(ge=0)]
TYPES = {
    "md": "text/markdown",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "epub": "application/epub+zip",
    "zip": "application/zip",
}
BINARY = {"schema": {"type": "string", "format": "binary"}}


def attachment(path: Path, filename: str, extension: str) -> FileResponse:
    if not path.is_file():
        raise HTTPException(404, "Файл недоступний")
    return FileResponse(
        path, filename=filename, media_type=TYPES[extension],
        headers={"Cache-Control": "private, no-store"},
    )
