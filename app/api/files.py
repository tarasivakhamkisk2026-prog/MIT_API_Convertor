from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile

from ..schemas import Document
from ..storage import MAX_UPLOAD_SIZE, EmptyUpload, Storage, UploadTooLarge, get_storage

router = APIRouter(prefix="/files", tags=["Файли"])


@router.post("", status_code=201, summary="Завантажити Markdown")
def upload_markdown(
    file: Annotated[UploadFile, File()], storage: Annotated[Storage, Depends(get_storage)]
) -> Document:
    filename = (file.filename or "").replace("\\", "/").rsplit("/", 1)[-1]
    if Path(filename).suffix.lower() not in {".md", ".markdown"}:
        raise HTTPException(415, "Потрібен файл Markdown")
    if file.size is not None and file.size > MAX_UPLOAD_SIZE:
        raise HTTPException(413, "Розмір файла перевищує 10 МіБ")
    try:
        return storage.save_document(filename, file.file)
    except UploadTooLarge as error:
        raise HTTPException(413, "Розмір файла перевищує 10 МіБ") from error
    except UnicodeDecodeError as error:
        raise HTTPException(422, "Файл має бути в UTF-8") from error
    except EmptyUpload as error:
        raise HTTPException(422, "Файл порожній") from error
