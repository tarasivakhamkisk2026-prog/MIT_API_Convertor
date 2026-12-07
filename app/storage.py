import codecs
import os
import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import BinaryIO
from uuid import UUID, uuid4

from .pandoc import markdown_to_epub
from .schemas import Conversion, Document

MAX_UPLOAD_SIZE = 10 * 1024 * 1024

SCHEMA = """
CREATE TABLE IF NOT EXISTS files (
    id TEXT PRIMARY KEY,
    filename TEXT NOT NULL,
    size INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS conversions (
    id TEXT PRIMARY KEY,
    file_id TEXT NOT NULL REFERENCES files(id),
    target_format TEXT NOT NULL
);
"""


class UploadTooLarge(Exception):
    pass


class EmptyUpload(Exception):
    pass


class Storage:
    def __init__(self, root: Path):
        self.root = root

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        self.root.mkdir(mode=0o700, parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.root / "index.sqlite3")) as db, db:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys = ON")
            db.executescript(SCHEMA)
            yield db

    def save_document(self, filename: str, file: BinaryIO) -> Document:
        document_id = uuid4()
        source = self.source_path(document_id)
        source.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        size = 0
        decoder = codecs.getincrementaldecoder("utf-8")()
        output = source.open("xb")
        try:
            with output:
                while chunk := file.read(64 * 1024):
                    size += len(chunk)
                    if size > MAX_UPLOAD_SIZE:
                        raise UploadTooLarge
                    decoder.decode(chunk)
                    output.write(chunk)
                decoder.decode(b"", final=True)
                if size == 0:
                    raise EmptyUpload
            with self.connect() as db:
                db.execute("INSERT INTO files VALUES (?, ?, ?)", (str(document_id), filename, size))
        except Exception:
            source.unlink(missing_ok=True)
            raise
        return Document(id=document_id, filename=filename, size=size)

    def get_document(self, document_id: UUID) -> Document | None:
        with self.connect() as db:
            row = db.execute("SELECT * FROM files WHERE id = ?", (str(document_id),)).fetchone()
        return Document(**dict(row)) if row else None

    def save_epub(self, document: Document) -> Conversion:
        conversion = Conversion(id=uuid4(), file_id=document.id, target_format="epub")
        result = self.result_path(conversion.id)
        result.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with TemporaryDirectory(dir=result.parent) as staging:
            output = Path(staging) / "book.epub"
            markdown_to_epub(self.source_path(document.id), output, Path(document.filename).stem)
            try:
                output.replace(result)
                with self.connect() as db:
                    db.execute(
                        "INSERT INTO conversions VALUES (?, ?, ?)",
                        (str(conversion.id), str(conversion.file_id), conversion.target_format),
                    )
            except Exception:
                result.unlink(missing_ok=True)
                raise
        return conversion

    def get_result_filename(self, conversion_id: UUID) -> str | None:
        with self.connect() as db:
            row = db.execute(
                """SELECT files.filename, conversions.target_format FROM conversions
                   JOIN files ON files.id = conversions.file_id WHERE conversions.id = ?""",
                (str(conversion_id),),
            ).fetchone()
        return Path(row["filename"]).with_suffix(f".{row['target_format']}").name if row else None

    def source_path(self, document_id: UUID) -> Path:
        return self.root / "files" / f"{document_id}.md"

    def result_path(self, conversion_id: UUID) -> Path:
        return self.root / "conversions" / f"{conversion_id}.epub"


def get_storage() -> Storage:
    return Storage(Path(os.environ.get("MIT_DATA_DIR", "data")).resolve())
