import logging
import sqlite3
from pathlib import Path
from subprocess import CalledProcessError, TimeoutExpired
from tempfile import TemporaryDirectory
from threading import Event
from time import monotonic

from .pandoc import convert
from .schemas import Conversion
from .storage import Storage, get_guest_storage, get_storage

logger = logging.getLogger(__name__)


def process(storage: Storage, job: Conversion) -> None:
    try:
        document = storage.get_worker_document(job.file_id)
        source = storage.source_path(document)
        if not source.is_file():
            storage.fail(job.id, "Оригінал недоступний")
            return
        with TemporaryDirectory(dir=storage.results, prefix="work-") as directory:
            output, result_format = convert(
                source, document.format, job.target_format, job.metadata,
                Path(document.filename).stem, Path(directory),
            )
            storage.finish(job.id, output, result_format)
    except FileNotFoundError:
        storage.fail(job.id, "Pandoc недоступний")
    except TimeoutExpired:
        storage.fail(job.id, "Перевищено час конвертації")
    except CalledProcessError as error:
        logger.warning("Pandoc завершився з кодом %s", error.returncode)
        storage.fail(job.id, "Pandoc не зміг прочитати або сконвертувати документ")
    except (LookupError, OSError, sqlite3.Error):
        logger.exception("Помилка завдання %s", job.id)
        storage.fail(job.id, "Не вдалося зберегти результат")


def run(storage: Storage, stop: Event) -> None:
    guest = get_guest_storage()
    next_cleanup = 0.0
    while not stop.is_set():
        try:
            now = monotonic()
            if now >= next_cleanup:
                next_cleanup = now + 60
                guest.prune_guest_files()
            job = storage.claim()
            if job is not None:
                process(storage, job)
                continue
            job = guest.claim()
            if job is not None:
                process(guest, job)
                continue
        except sqlite3.OperationalError:
            logger.exception("Сховище тимчасово недоступне")
        stop.wait(0.5)


if __name__ == "__main__":
    try:
        run(get_storage(), Event())
    except KeyboardInterrupt:
        pass
