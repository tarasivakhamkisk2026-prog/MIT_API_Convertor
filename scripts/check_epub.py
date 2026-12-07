import argparse
import json
import os
from io import BytesIO
from pathlib import Path
from time import monotonic, sleep
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from uuid import uuid4
from zipfile import BadZipFile, ZipFile


def main() -> None:
    parser = argparse.ArgumentParser(description="Перевірити конвертацію Markdown в EPUB через API.")
    parser.add_argument("--url", default="http://127.0.0.1:8000")
    parser.add_argument("--output", type=Path, default=Path("data/check.epub"))
    args = parser.parse_args()
    key = os.environ.get("MIT_API_KEY")
    if not key:
        parser.error("Змінна MIT_API_KEY відсутня.")

    def request(path, *, data=None, content_type=None):
        headers = {"X-API-Key": key}
        if content_type:
            headers["Content-Type"] = content_type
        url = args.url.rstrip("/") + path
        with urlopen(Request(url, data=data, headers=headers), timeout=70) as response:
            return response.headers, response.read()

    boundary = uuid4().hex
    text = "Український текст для перевірки."
    upload = (
        f"--{boundary}\r\n"
        'Content-Disposition: form-data; name="file"; filename="sample.md"\r\n'
        "Content-Type: text/markdown\r\n\r\n"
        f"# Перша глава\n\n{text}\n"
        f"\r\n--{boundary}--\r\n"
    ).encode("utf-8")
    try:
        _, document = request("/files", data=upload, content_type=f"multipart/form-data; boundary={boundary}")
        payload = json.dumps({"file_id": json.loads(document)["id"], "target_format": "epub"}).encode()
        _, conversion = request("/conversions", data=payload, content_type="application/json")
        job_path = f"/conversions/{json.loads(conversion)['id']}"
        deadline = monotonic() + 75
        while monotonic() < deadline:
            _, state = request(job_path)
            job = json.loads(state)
            if job["status"] == "completed":
                break
            if job["status"] == "failed":
                raise ValueError(job["error"])
            sleep(0.5)
        else:
            raise ValueError("Конвертація не завершилася вчасно.")
        headers, book = request(f"{job_path}/result")
        if headers.get_content_type() != "application/epub+zip":
            raise ValueError("API повернув інший тип файла.")
        with ZipFile(BytesIO(book)) as epub:
            if epub.read("mimetype") != b"application/epub+zip":
                raise ValueError("Некоректний формат EPUB.")
            if not any(text.encode() in epub.read(name) for name in epub.namelist() if name.endswith(".xhtml")):
                raise ValueError("Тестовий текст відсутній в EPUB.")
    except HTTPError as error:
        parser.exit(1, f"HTTP {error.code}: {error.read().decode(errors='replace')}\n")
    except (URLError, BadZipFile, ValueError, KeyError) as error:
        parser.exit(1, f"Перевірка не пройшла: {error}\n")

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_bytes(book)
    print(f"EPUB перевірено і збережено у {args.output}")


if __name__ == "__main__":
    main()
