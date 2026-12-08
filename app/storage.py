import codecs
import logging
import os
import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from copy import copy
from datetime import UTC, datetime, timedelta
from functools import cache
from pathlib import Path, PurePosixPath
from typing import BinaryIO
from uuid import UUID, uuid4
from zipfile import BadZipFile, ZipFile
from zlib import error as DecompressionError

from .pandoc import FORMATS
from .schemas import ArtifactFormat, Conversion, Document, Metadata, SourceFormat, TargetFormat

MAX_UPLOAD_SIZE = 10 * 1024 * 1024
GUEST_FILE_LIMIT = 8
GUEST_JOB_LIMIT = 12
TOTAL_GUEST_FILES = 64
TOTAL_GUEST_JOBS = 80
GUEST_RETENTION = timedelta(hours=24)
logger = logging.getLogger(__name__)

SCHEMA = (
    """CREATE TABLE IF NOT EXISTS files (
        id TEXT PRIMARY KEY, filename TEXT NOT NULL, size INTEGER NOT NULL,
        format TEXT NOT NULL, metadata TEXT NOT NULL, created_at TEXT, workspace TEXT NOT NULL DEFAULT ''
    )""",
    """CREATE TABLE IF NOT EXISTS conversions (
        id TEXT PRIMARY KEY, file_id TEXT NOT NULL REFERENCES files(id), target_format TEXT NOT NULL,
        status TEXT NOT NULL, metadata TEXT NOT NULL, result_format TEXT, error TEXT,
        created_at TEXT, started_at TEXT, finished_at TEXT
    )""",
)

LEGACY_COLUMNS = {
    "files": {
        "format": "TEXT NOT NULL DEFAULT 'md'", "metadata": "TEXT NOT NULL DEFAULT '{}'",
        "created_at": "TEXT", "workspace": "TEXT NOT NULL DEFAULT ''",
    },
    "conversions": {
        "status": "TEXT NOT NULL DEFAULT 'completed'", "metadata": "TEXT NOT NULL DEFAULT '{}'",
        "result_format": "TEXT DEFAULT 'epub'", "error": "TEXT",
        "created_at": "TEXT", "started_at": "TEXT", "finished_at": "TEXT",
    },
}


class UploadTooLarge(Exception):
    pass


class InvalidUpload(Exception):
    pass


class Conflict(Exception):
    pass


class GuestLimit(Exception):
    pass


class NotFound(LookupError):
    pass


class UnsupportedConversion(ValueError):
    pass


def _now() -> str:
    return datetime.now(UTC).isoformat()


def _document(row: sqlite3.Row) -> Document:
    return Document(**(dict(row) | {"metadata": Metadata.model_validate_json(row["metadata"])}))


def _conversion(row: sqlite3.Row) -> Conversion:
    return Conversion(**(dict(row) | {"metadata": Metadata.model_validate_json(row["metadata"])}))


def _check_docx(path: Path) -> None:
    try:
        with ZipFile(path) as archive:
            entries = archive.infolist()
            if len(entries) > 2000 or sum(entry.file_size for entry in entries) > 50 * 1024 * 1024:
                raise InvalidUpload("Розпакований DOCX перевищує допустимий обсяг")
            for entry in entries:
                name = PurePosixPath(entry.filename)
                if name.is_absolute() or ".." in name.parts or "\\" in entry.filename or entry.flag_bits & 1:
                    raise InvalidUpload("Некоректна структура DOCX")
            if not {"[Content_Types].xml", "word/document.xml"} <= set(archive.namelist()):
                raise InvalidUpload("Файл не є документом DOCX")
            if archive.testzip() is not None:
                raise InvalidUpload("Пошкоджений DOCX")
    except (BadZipFile, DecompressionError, EOFError, NotImplementedError, RuntimeError) as error:
        raise InvalidUpload("Неможливо прочитати DOCX") from error


def _remove(path: Path) -> None:
    try:
        path.unlink(missing_ok=True)
    except OSError:
        logger.warning("Не вдалося прибрати файл %s", path.name)


class Storage:
    def __init__(self, root: Path):
        self.root = root
        self.workspace = ""
        self.root.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.files = root / "files"
        self.results = root / "conversions"
        for directory in (self.files, self.results):
            directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        self._initialize()

    def for_workspace(self, workspace: str) -> "Storage":
        scoped = copy(self)
        scoped.workspace = workspace
        return scoped

    @contextmanager
    def connect(self, *, write: bool = False) -> Iterator[sqlite3.Connection]:
        with closing(sqlite3.connect(self.root / "index.sqlite3", timeout=10)) as db, db:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys = ON")
            if write:
                db.execute("BEGIN IMMEDIATE")
            yield db

    def _initialize(self) -> None:
        with self.connect(write=True) as db:
            for ddl in SCHEMA:
                db.execute(ddl)
            # Додаємо поля до бази першої версії.
            for table, columns in LEGACY_COLUMNS.items():
                present = {row["name"] for row in db.execute(f"PRAGMA table_info({table})")}
                for name, definition in columns.items():
                    if name not in present:
                        db.execute(f"ALTER TABLE {table} ADD COLUMN {name} {definition}")
            db.execute("CREATE INDEX IF NOT EXISTS conversions_file ON conversions(file_id)")
            db.execute("CREATE INDEX IF NOT EXISTS conversions_queue ON conversions(status, created_at)")
            db.execute("CREATE INDEX IF NOT EXISTS files_workspace ON files(workspace, created_at)")

    def source_path(self, document: Document) -> Path:
        return self.files / f"{document.id}.{document.format}"

    def result_path(self, conversion_id: UUID, result_format: ArtifactFormat) -> Path:
        return self.results / f"{conversion_id}.{result_format}"

    def save_document(self, filename: str, file: BinaryIO, source_format: SourceFormat) -> Document:
        document = Document(id=uuid4(), filename=filename, size=0, format=source_format, created_at=_now())
        path = self.source_path(document)
        decoder = codecs.getincrementaldecoder("utf-8")() if source_format == "md" else None
        output = path.open("xb")
        try:
            with output:
                while chunk := file.read(64 * 1024):
                    document.size += len(chunk)
                    if document.size > MAX_UPLOAD_SIZE:
                        raise UploadTooLarge
                    if decoder:
                        decoder.decode(chunk)
                    output.write(chunk)
                if decoder:
                    decoder.decode(b"", final=True)
                if not document.size:
                    raise InvalidUpload("Файл порожній")
            if source_format == "docx":
                _check_docx(path)
            with self.connect(write=True) as db:
                if self.workspace:
                    counts = db.execute(
                        "SELECT COUNT(*), COUNT(CASE WHEN workspace = ? THEN 1 END) FROM files",
                        (self.workspace,),
                    ).fetchone()
                    if counts[0] >= TOTAL_GUEST_FILES or counts[1] >= GUEST_FILE_LIMIT:
                        raise GuestLimit("Ліміт файлів у гостьовому сховищі вичерпано")
                db.execute(
                    """INSERT INTO files (id, filename, size, format, metadata, created_at, workspace)
                       VALUES (?, ?, ?, ?, ?, ?, ?)""",
                    (str(document.id), filename, document.size, source_format, "{}",
                     document.created_at.isoformat(), self.workspace),
                )
        except Exception:
            _remove(path)
            raise
        return document

    def list_documents(self, limit: int, offset: int) -> list[Document]:
        with self.connect() as db:
            rows = db.execute(
                "SELECT * FROM files WHERE workspace = ? ORDER BY created_at DESC, rowid DESC LIMIT ? OFFSET ?",
                (self.workspace, limit, offset),
            )
            return [_document(row) for row in rows]

    def _get_file(self, db: sqlite3.Connection, document_id: UUID) -> Document:
        row = db.execute(
            "SELECT * FROM files WHERE id = ? AND workspace = ?", (str(document_id), self.workspace),
        ).fetchone()
        if row is None:
            raise NotFound("Файл не знайдено")
        return _document(row)

    def get_document(self, document_id: UUID) -> Document:
        with self.connect() as db:
            return self._get_file(db, document_id)

    def get_worker_document(self, document_id: UUID) -> Document:
        with self.connect() as db:
            row = db.execute("SELECT * FROM files WHERE id = ?", (str(document_id),)).fetchone()
            if row is None:
                raise NotFound("Файл не знайдено")
            return _document(row)

    def update_metadata(self, document_id: UUID, changes: Metadata) -> Document:
        with self.connect(write=True) as db:
            document = self._get_file(db, document_id)
            document.metadata = Metadata(**(document.metadata.model_dump() | changes.model_dump(exclude_unset=True)))
            db.execute(
                "UPDATE files SET metadata = ? WHERE id = ? AND workspace = ?",
                (document.metadata.model_dump_json(), str(document_id), self.workspace),
            )
            return document

    def delete_document(self, document_id: UUID) -> None:
        try:
            with self.connect(write=True) as db:
                row = db.execute(
                    "DELETE FROM files WHERE id = ? AND workspace = ? RETURNING *",
                    (str(document_id), self.workspace),
                ).fetchone()
                if row is None:
                    raise NotFound("Файл не знайдено")
        except sqlite3.IntegrityError as error:
            raise Conflict("Файл пов’язаний із наявними конвертаціями") from error
        _remove(self.source_path(_document(row)))

    def _enqueue(self, db: sqlite3.Connection, file_id: UUID, target: TargetFormat, metadata: Metadata) -> Conversion:
        if self.workspace:
            counts = db.execute(
                """SELECT COUNT(*),
                          COUNT(CASE WHEN files.workspace = :workspace THEN 1 END),
                          COUNT(CASE WHEN status IN ('queued', 'running') THEN 1 END),
                          COUNT(CASE WHEN files.workspace = :workspace AND status IN ('queued', 'running')
                                     THEN 1 END)
                   FROM conversions JOIN files ON conversions.file_id = files.id""",
                {"workspace": self.workspace},
            ).fetchone()
            if counts[0] >= TOTAL_GUEST_JOBS or counts[1] >= GUEST_JOB_LIMIT:
                raise GuestLimit("Ліміт гостьових конвертацій вичерпано")
            if counts[2] >= 6 or counts[3] >= 2:
                raise GuestLimit("Гостьова черга заповнена")
        created = _now()
        job = Conversion(id=uuid4(), file_id=file_id, target_format=target, metadata=metadata, created_at=created)
        db.execute(
            """INSERT INTO conversions (id, file_id, target_format, status, metadata, created_at, result_format)
               VALUES (?, ?, ?, 'queued', ?, ?, NULL)""",
            (str(job.id), str(file_id), target, metadata.model_dump_json(), created),
        )
        return job

    def enqueue(self, file_id: UUID, target: TargetFormat) -> Conversion:
        with self.connect(write=True) as db:
            document = self._get_file(db, file_id)
            if target not in FORMATS[document.format]:
                raise UnsupportedConversion("Цей напрямок конвертації недоступний")
            return self._enqueue(db, file_id, target, document.metadata)

    def list_conversions(self, limit: int, offset: int) -> list[Conversion]:
        with self.connect() as db:
            rows = db.execute(
                """SELECT conversions.* FROM conversions JOIN files ON conversions.file_id = files.id
                   WHERE files.workspace = ?
                   ORDER BY conversions.created_at DESC, conversions.rowid DESC LIMIT ? OFFSET ?""",
                (self.workspace, limit, offset),
            )
            return [_conversion(row) for row in rows]

    def _get_job(self, db: sqlite3.Connection, job_id: UUID) -> Conversion:
        row = db.execute(
            """SELECT conversions.* FROM conversions JOIN files ON conversions.file_id = files.id
               WHERE conversions.id = ? AND files.workspace = ?""",
            (str(job_id), self.workspace),
        ).fetchone()
        if row is None:
            raise NotFound("Конвертацію не знайдено")
        return _conversion(row)

    def get_conversion(self, job_id: UUID) -> Conversion:
        with self.connect() as db:
            return self._get_job(db, job_id)

    def retry(self, job_id: UUID) -> Conversion:
        with self.connect(write=True) as db:
            job = self._get_job(db, job_id)
            if job.status != "failed":
                raise Conflict("Повторити можна лише невдалу конвертацію")
            return self._enqueue(db, job.file_id, job.target_format, job.metadata)

    def delete_conversion(self, job_id: UUID) -> None:
        with self.connect(write=True) as db:
            job = self._get_job(db, job_id)
            if job.status not in {"completed", "failed"}:
                raise Conflict("Конвертація ще триває")
            db.execute("DELETE FROM conversions WHERE id = ?", (str(job_id),))
        if job.result_format:
            _remove(self.result_path(job.id, job.result_format))

    def claim(self) -> Conversion | None:
        expired = (datetime.now(UTC) - timedelta(minutes=3)).isoformat()
        with self.connect(write=True) as db:
            db.execute(
                """UPDATE conversions SET status = 'failed', error = ?, finished_at = ?
                   WHERE status = 'running' AND started_at < ?""",
                ("Виконання було перервано", _now(), expired),
            )
            row = db.execute(
                """UPDATE conversions SET status = 'running', started_at = ?
                   WHERE id = (SELECT id FROM conversions WHERE status = 'queued' ORDER BY created_at, rowid LIMIT 1)
                   RETURNING *""",
                (_now(),),
            ).fetchone()
            return _conversion(row) if row else None

    def finish(self, job_id: UUID, output: Path, result_format: ArtifactFormat) -> None:
        path = self.result_path(job_id, result_format)
        moved = False
        try:
            with self.connect(write=True) as db:
                changed = db.execute(
                    """UPDATE conversions SET status = 'completed', finished_at = ?, result_format = ?
                       WHERE id = ? AND status = 'running'""", (_now(), result_format, str(job_id)),
                ).rowcount
                if changed:
                    output.replace(path)
                    moved = True
        except Exception:
            if moved:
                _remove(path)
            raise

    def fail(self, job_id: UUID, message: str) -> None:
        with self.connect(write=True) as db:
            db.execute(
                """UPDATE conversions SET status = 'failed', finished_at = ?, error = ?
                   WHERE id = ? AND status = 'running'""", (_now(), message, str(job_id)),
            )


    def prune_guest_files(self) -> None:
        cutoff = (datetime.now(UTC) - GUEST_RETENTION).isoformat()
        paths = []
        with self.connect(write=True) as db:
            expired = db.execute(
                """SELECT * FROM files WHERE workspace <> '' AND created_at < ? AND NOT EXISTS (
                       SELECT 1 FROM conversions WHERE conversions.file_id = files.id
                       AND status IN ('queued', 'running')
                   ) LIMIT 64""", (cutoff,),
            ).fetchall()
            for row in expired:
                results = db.execute(
                    "DELETE FROM conversions WHERE file_id = ? RETURNING id, result_format", (row["id"],),
                ).fetchall()
                db.execute("DELETE FROM files WHERE id = ?", (row["id"],))
                paths.append(self.source_path(_document(row)))
                paths.extend(
                    self.result_path(UUID(item["id"]), item["result_format"]) for item in results if item["result_format"]
                )
        for path in paths:
            _remove(path)


@cache
def _storage(root: Path) -> Storage:
    return Storage(root)


def get_storage() -> Storage:
    return _storage(Path(os.environ.get("MIT_DATA_DIR", "data")).resolve())


def get_guest_storage() -> Storage:
    return _storage(get_storage().root / "guest")
