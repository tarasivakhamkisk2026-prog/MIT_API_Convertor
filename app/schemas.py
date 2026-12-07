from typing import Literal
from uuid import UUID

from pydantic import BaseModel


class Document(BaseModel):
    id: UUID
    filename: str
    size: int


class ConversionRequest(BaseModel):
    file_id: UUID
    target_format: Literal["epub"]


class Conversion(BaseModel):
    id: UUID
    file_id: UUID
    target_format: Literal["epub"]
    status: Literal["completed"] = "completed"
