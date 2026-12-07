from pathlib import Path
from uuid import UUID

from fastapi import APIRouter, Response

from ..schemas import Conversion, ConversionRequest
from ..storage import Conflict
from .common import BINARY, TYPES, Limit, Offset, StorageDep, attachment

router = APIRouter(prefix="/conversions", tags=["Конвертації"])


@router.post("", status_code=202, summary="Поставити конвертацію в чергу")
def create_conversion(request: ConversionRequest, storage: StorageDep) -> Conversion:
    return storage.enqueue(request.file_id, request.target_format)


@router.get("", summary="Переглянути історію конвертацій")
def list_conversions(storage: StorageDep, limit: Limit = 50, offset: Offset = 0) -> list[Conversion]:
    return storage.list_conversions(limit, offset)


@router.get("/{conversion_id}", summary="Перевірити стан конвертації")
def get_conversion(conversion_id: UUID, storage: StorageDep) -> Conversion:
    return storage.get_conversion(conversion_id)


@router.get(
    "/{conversion_id}/result", response_class=Response, summary="Завантажити результат",
    responses={200: {"content": {media_type: BINARY for media_type in TYPES.values()}}},
)
def download_result(conversion_id: UUID, storage: StorageDep) -> Response:
    job = storage.get_conversion(conversion_id)
    if job.status != "completed" or job.result_format is None:
        raise Conflict("Результат конвертації ще недоступний")
    document = storage.get_document(job.file_id)
    filename = Path(document.filename).with_suffix(f".{job.result_format}").name
    return attachment(storage.result_path(job.id, job.result_format), filename, job.result_format)


@router.post("/{conversion_id}/retry", status_code=202, summary="Повторити невдалу конвертацію")
def retry_conversion(conversion_id: UUID, storage: StorageDep) -> Conversion:
    return storage.retry(conversion_id)


@router.delete("/{conversion_id}", status_code=204, summary="Видалити завершену конвертацію")
def delete_conversion(conversion_id: UUID, storage: StorageDep) -> Response:
    storage.delete_conversion(conversion_id)
    return Response(status_code=204)
