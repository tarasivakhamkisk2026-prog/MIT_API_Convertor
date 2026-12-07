from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, Field, StringConstraints

SourceFormat = Literal["md", "docx"]
TargetFormat = Literal["md", "docx", "epub"]
ArtifactFormat = Literal["md", "docx", "epub", "zip"]
ConversionStatus = Literal["queued", "running", "completed", "failed"]
MetadataText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
ISBN = Annotated[str, StringConstraints(pattern=r"^(\d{9}[\dXx]|\d{13})$")]


class Metadata(BaseModel):
    title: MetadataText | None = None
    author: MetadataText | None = None
    language: Annotated[str, StringConstraints(pattern=r"^[A-Za-z]{2,8}(-[A-Za-z0-9]{1,8}){0,3}$")] | None = None
    isbn: ISBN | None = None


class Book(BaseModel):
    work_id: str
    metadata: Metadata


class ImportRequest(BaseModel):
    work_id: Annotated[str, StringConstraints(pattern=r"^OL[0-9]+W$")]
    isbn: ISBN | None = None


class Document(BaseModel):
    id: UUID
    filename: str
    size: int
    format: SourceFormat = "md"
    metadata: Metadata = Field(default_factory=Metadata)
    created_at: datetime | None = None


class ConversionRequest(BaseModel):
    file_id: UUID
    target_format: TargetFormat


class Conversion(BaseModel):
    id: UUID
    file_id: UUID
    target_format: TargetFormat
    status: ConversionStatus = "queued"
    metadata: Metadata = Field(default_factory=Metadata)
    result_format: ArtifactFormat | None = None
    error: str | None = None
    created_at: datetime | None = None
    finished_at: datetime | None = None
