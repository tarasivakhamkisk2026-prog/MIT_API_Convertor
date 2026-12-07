import logging
from subprocess import CalledProcessError, TimeoutExpired
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse

from ..schemas import Conversion, ConversionRequest
from ..storage import Storage, get_storage

router = APIRouter(prefix="/conversions", tags=["Конвертації"])
logger = logging.getLogger(__name__)
StorageDep = Annotated[Storage, Depends(get_storage)]


@router.post("", status_code=201, summary="Створити EPUB")
def convert_markdown(request: ConversionRequest, storage: StorageDep) -> Conversion:
    document = storage.get_document(request.file_id)
    if document is None or not storage.source_path(document.id).is_file():
        raise HTTPException(404, "Файл не знайдено")
    try:
        return storage.save_epub(document)
    except FileNotFoundError as error:
        raise HTTPException(503, "Pandoc недоступний") from error
    except TimeoutExpired as error:
        raise HTTPException(504, "Конвертація тривала понад 60 секунд") from error
    except CalledProcessError as error:
        logger.warning("Pandoc завершився з кодом %s", error.returncode)
        raise HTTPException(500, "Не вдалося створити EPUB") from error


@router.get(
    "/{conversion_id}/result",
    response_class=FileResponse,
    responses={200: {"content": {"application/epub+zip": {"schema": {"type": "string", "format": "binary"}}}}},
    summary="Завантажити EPUB",
)
def download_epub(conversion_id: UUID, storage: StorageDep) -> FileResponse:
    filename = storage.get_result_filename(conversion_id)
    path = storage.result_path(conversion_id)
    if not filename or not path.is_file():
        raise HTTPException(404, "Результат не знайдено")
    return FileResponse(
        path, filename=filename, media_type="application/epub+zip",
        headers={"Cache-Control": "private, no-store"},
    )
