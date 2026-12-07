from pathlib import Path
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, File, HTTPException, Response, UploadFile

from ..catalog import get_book
from ..schemas import Document, ImportRequest, Metadata, SourceFormat
from ..storage import MAX_UPLOAD_SIZE, InvalidUpload, NotFound, UploadTooLarge
from .common import BINARY, TYPES, Limit, Offset, StorageDep, attachment

router = APIRouter(prefix="/files", tags=["Файли"])
EXTENSIONS: dict[str, SourceFormat] = {".md": "md", ".markdown": "md", ".docx": "docx"}


@router.post("", status_code=201, summary="Завантажити файл")
def upload_document(file: Annotated[UploadFile, File()], storage: StorageDep) -> Document:
    filename = (file.filename or "").replace("\\", "/").rsplit("/", 1)[-1]
    source_format = EXTENSIONS.get(Path(filename).suffix.lower())
    if source_format is None:
        raise HTTPException(415, "Потрібен файл Markdown або DOCX")
    if len(filename) > 250 or not filename.isprintable():
        raise HTTPException(422, "Некоректне ім’я файла")
    if file.size is not None and file.size > MAX_UPLOAD_SIZE:
        raise HTTPException(413, "Розмір файла перевищує 10 МіБ")
    try:
        return storage.save_document(filename, file.file, source_format)
    except UploadTooLarge as error:
        raise HTTPException(413, "Розмір файла перевищує 10 МіБ") from error
    except UnicodeDecodeError as error:
        raise HTTPException(422, "Markdown має бути в UTF-8") from error
    except InvalidUpload as error:
        raise HTTPException(422, str(error)) from error


@router.get("", summary="Переглянути файли")
def list_documents(storage: StorageDep, limit: Limit = 50, offset: Offset = 0) -> list[Document]:
    return storage.list_documents(limit, offset)


@router.get("/{file_id}", summary="Переглянути файл")
def get_document(file_id: UUID, storage: StorageDep) -> Document:
    return storage.get_document(file_id)


@router.get(
    "/{file_id}/original", response_class=Response, summary="Завантажити оригінал",
    responses={200: {"content": {TYPES[fmt]: BINARY for fmt in ("md", "docx")}}},
)
def download_document(file_id: UUID, storage: StorageDep) -> Response:
    document = storage.get_document(file_id)
    return attachment(storage.source_path(document), document.filename, document.format)


@router.patch("/{file_id}/metadata", summary="Змінити метадані")
def update_metadata(file_id: UUID, metadata: Metadata, storage: StorageDep) -> Document:
    return storage.update_metadata(file_id, metadata)


@router.post("/{file_id}/metadata/import", summary="Імпортувати метадані з Open Library")
def import_metadata(file_id: UUID, payload: ImportRequest, storage: StorageDep) -> Document:
    storage.get_document(file_id)
    book = get_book(payload.work_id, payload.isbn)
    if book is None:
        raise NotFound("Книжку не знайдено")
    changes = Metadata(**book.metadata.model_dump(exclude_none=True))
    return storage.update_metadata(file_id, changes)


@router.delete("/{file_id}", status_code=204, summary="Видалити оригінал")
def delete_document(file_id: UUID, storage: StorageDep) -> Response:
    storage.delete_document(file_id)
    return Response(status_code=204)
