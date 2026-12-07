# MIT API Convertor

Курсовий проєкт з дисципліни «Мережні інформаційні технології». Автор — Тарас Іваха, КІСК-11.

## Тема

Вебсервіс для конвертації документів і підготовки електронних книг. У першій версії можна буде перетворити Markdown на DOCX і навпаки, а також створити EPUB із Markdown або DOCX.

## Як працюватиме сервіс

Користувач завантажує документ, обирає вихідний формат і запускає конвертацію. На сторінці можна переглянути стан завдання та завантажити готовий файл.

Для EPUB можна буде вказати назву й автора вручну або знайти видання у каталозі Open Library за назвою чи ISBN і застосувати його метадані.

## Стек технологій

| Компонент | Технології |
| --- | --- |
| Вебінтерфейс | HTML, CSS, JavaScript |
| API | Python, FastAPI, Uvicorn |
| Дані та завдання | SQLite |
| Конвертація документів | Pandoc |
| Каталог книжок | Open Library API |
| Розгортання | Ubuntu, systemd, Nginx, HTTPS |

## Далі

Додати решту форматів, історію конвертацій та імпорт метаданих.

## Перевірка API

FastAPI працює на Oracle Cloud за Nginx із HTTPS. [`GET /health`](https://api.taras-ivakha.politechlinux.webuniverseua.com/health) повертає `200 OK` і `{"status":"ok"}`.

## Markdown → EPUB

- `POST /files` приймає поле `file` з Markdown у UTF-8 до 10 МіБ.
- `POST /conversions` приймає `file_id` і `target_format: "epub"`.
- `GET /conversions/{id}/result` повертає готовий EPUB.

Цей етап підтримує текстовий Markdown. Для запуску потрібен [Pandoc](https://pandoc.org/installing.html) у `PATH` або шлях до нього в `PANDOC_BIN`. Робочі запити потребують `X-API-Key`.

```powershell
python -m pip install -r requirements.txt
$env:MIT_API_KEY = 'local-test-key'
python -m uvicorn app.main:app
```

В іншому терміналі встанови той самий `MIT_API_KEY` і запусти `python scripts/check_epub.py`. Скрипт завантажить тестовий Markdown, перевірить EPUB і збереже його в `data/check.epub`.
