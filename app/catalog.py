import json
import re
from functools import lru_cache
from time import monotonic
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from .schemas import Book, Metadata

ISBN_PATTERN = re.compile(r"(?:[0-9]{9}[0-9Xx]|[0-9]{13})\Z")
WORK_PATTERN = re.compile(r"(?:/works/)?(OL[0-9]+W)\Z")
LANGUAGE_PATTERN = re.compile(r"[A-Za-z]{2,8}(?:-[A-Za-z0-9]{1,8}){0,3}\Z")


class CatalogUnavailable(Exception):
    pass


@lru_cache(maxsize=64)
def _search(query: str, limit: int, isbn: str | None, _cache_window: int) -> tuple[Book, ...]:
    params = urlencode({"q": query, "limit": limit, "fields": "key,title,author_name,language,isbn"})
    request = Request(
        f"https://openlibrary.org/search.json?{params}",
        headers={
            "Accept": "application/json",
            "User-Agent": "MIT-API-Convertor (https://github.com/tarasivakhamkisk2026-prog/MIT_API_Convertor)",
        },
    )
    try:
        with urlopen(request, timeout=8) as response:
            payload = json.loads(response.read(2 * 1024 * 1024))
        records = payload["docs"]
        if not isinstance(records, list):
            raise ValueError("Очікувався список книжок")
    except (URLError, TimeoutError, ValueError, KeyError, TypeError) as error:
        raise CatalogUnavailable from error

    books = []
    for record in records:
        if not isinstance(record, dict):
            continue
        key = WORK_PATTERN.fullmatch(record.get("key") or "")
        title = (record.get("title") or "").strip()[:200]
        if not key or not title:
            continue
        authors = ", ".join(record.get("author_name") or [])[:200].strip()
        language = next((item for item in (record.get("language") or []) if LANGUAGE_PATTERN.fullmatch(item)), None)
        found_isbn = next((item for item in (record.get("isbn") or []) if ISBN_PATTERN.fullmatch(item)), None)
        metadata = Metadata(title=title, author=authors or None, language=language, isbn=isbn or found_isbn)
        books.append(Book(work_id=key[1], metadata=metadata))
    return tuple(books)


def search_books(query: str, limit: int) -> tuple[Book, ...]:
    candidate = re.sub(r"[-\s]", "", query)
    isbn = candidate.upper() if ISBN_PATTERN.fullmatch(candidate) else None
    return _search(f"isbn:{isbn}" if isbn else query, limit, isbn, int(monotonic() // 300))


def get_book(work_id: str, isbn: str | None) -> Book | None:
    query = f"key:/works/{work_id}"
    if isbn:
        query += f" AND isbn:{isbn.upper()}"
    books = _search(query, 1, isbn, int(monotonic() // 300))
    return next((book for book in books if book.work_id == work_id), None)
