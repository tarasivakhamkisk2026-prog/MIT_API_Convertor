# MIT API Convertor

Курсовий проєкт з дисципліни «Мережні інформаційні технології». Автор — Тарас Іваха, КІСК-11.

## Тема

Вебсервіс для конвертації документів і підготовки електронних книг. Підтримує Markdown ↔ DOCX та Markdown або DOCX → EPUB.

## Як працює сервіс

Користувач завантажує документ, обирає формат і ставить завдання в чергу. Коли конвертація завершиться, можна завантажити готовий файл. Для DOCX із зображеннями результат Markdown видається як ZIP із текстом та зображеннями.

Назву, автора, мову й ISBN можна вказати вручну або імпортувати з Open Library.

## Стек технологій

| Компонент | Технології |
| --- | --- |
| Вебінтерфейс | HTML, CSS, JavaScript |
| API | Python, FastAPI, Uvicorn |
| Дані та завдання | SQLite |
| Конвертація документів | Pandoc |
| Каталог книжок | Open Library API |
| Розгортання | Ubuntu, systemd, Nginx, HTTPS |

## Локальний запуск

Потрібні Python 3.11+ і [Pandoc](https://pandoc.org/installing.html) у `PATH` або абсолютний шлях до нього в `PANDOC_BIN`.

```powershell
python -m pip install -r requirements.txt
$env:MIT_API_KEY = '<ключ API>'
python -m uvicorn app.main:app
```

Вебінтерфейс доступний на [`/converter/`](http://127.0.0.1:8000/converter/). Гостьові файли й історія ізольовані між браузерами та зберігаються до 24 годин. Для приватного сховища є команда `python -m app.cli browser-link`. Swagger доступний на [`/docs`](http://127.0.0.1:8000/docs). Файли й база зберігаються в `data/` або в каталозі `MIT_DATA_DIR`.

## API і CLI

Сервер і CLI використовують одну змінну `MIT_API_KEY`. CLI передає її в заголовку `X-API-Key`. Префікс команд у таблиці — `python -m app.cli`.

| API | Команда CLI |
| --- | --- |
| `POST /files` | `files upload book.md` |
| `GET /files` | `files list` |
| `GET /files/{id}` | `files get ID` |
| `GET /files/{id}/original` | `files original ID book.md` |
| `PATCH /files/{id}/metadata` | `files metadata ID --title "Назва"` |
| `POST /files/{id}/metadata/import` | `files import ID OL27482W` |
| `DELETE /files/{id}` | `files delete ID` |
| `GET /catalog/books?q=...` | `catalog search "The Hobbit"` |
| `POST /conversions` | `conversions create FILE_ID epub` |
| `GET /conversions` | `conversions list` |
| `GET /conversions/{id}` | `conversions get JOB_ID` |
| `GET /conversions/{id}/result` | `conversions result JOB_ID book.epub` |
| `POST /conversions/{id}/retry` | `conversions retry JOB_ID` |
| `DELETE /conversions/{id}` | `conversions delete JOB_ID` |
| `GET /health`, `GET /version`, `GET /openapi.json` | `health`, `version`, `endpoints` |

`POST /files` приймає поле `file` у multipart-запиті. Ліміт — 10 МіБ. `POST /conversions` приймає JSON із `file_id` і `target_format`, повертає `202 Accepted` і ID завдання.

Локальна перевірка Markdown → EPUB — `python scripts/check_epub.py`. Результат зберігається в `data/check.epub`.
