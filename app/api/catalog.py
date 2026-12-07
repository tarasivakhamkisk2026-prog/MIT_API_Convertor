from typing import Annotated

from fastapi import APIRouter, Query
from pydantic import StringConstraints

from ..catalog import search_books
from ..schemas import Book

router = APIRouter(prefix="/catalog", tags=["Каталог"])


@router.get("/books", summary="Знайти книжку за назвою або ISBN")
def find_books(
    q: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200), Query()],
    limit: Annotated[int, Query(ge=1, le=20)] = 5,
) -> tuple[Book, ...]:
    return search_books(q, limit)
