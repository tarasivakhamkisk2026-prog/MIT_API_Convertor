import argparse
import json
import os
import shutil
from pathlib import Path
from tempfile import NamedTemporaryFile
from time import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen
from uuid import UUID, uuid4

from .browser_access import LINK_LIFETIME, sign_access
from .storage import MAX_UPLOAD_SIZE


def command(commands, name, method, path, *, id_arg=False, paginated=False, fields=(), download=False):
    parser = commands.add_parser(name)
    parser.set_defaults(method=method, path=path, fields=fields, download=download)
    if id_arg:
        parser.add_argument("id", type=UUID)
    if paginated:
        parser.add_argument("--limit", type=int, default=50)
        parser.add_argument("--offset", type=int, default=0)
    if download:
        parser.add_argument("output", type=Path)
    return parser


def arguments():
    parser = argparse.ArgumentParser(description="Клієнт MIT API Convertor")
    parser.add_argument("--url", default=os.environ.get("MIT_API_URL", "http://127.0.0.1:8000"))
    groups = parser.add_subparsers(required=True)
    command(groups, "health", "GET", "/health")
    command(groups, "version", "GET", "/version")
    command(groups, "endpoints", "GET", "/openapi.json")
    groups.add_parser("browser-link", help="Посилання доступу до вебінтерфейсу").set_defaults(browser_link=True)

    files = groups.add_parser("files").add_subparsers(required=True)
    upload = command(files, "upload", "POST", "/files")
    upload.add_argument("file", type=Path)
    command(files, "list", "GET", "/files", paginated=True)
    command(files, "get", "GET", "/files/{id}", id_arg=True)
    command(files, "original", "GET", "/files/{id}/original", id_arg=True, download=True)
    metadata_fields = ("title", "author", "language", "isbn")
    metadata = command(files, "metadata", "PATCH", "/files/{id}/metadata", id_arg=True, fields=metadata_fields)
    for field in metadata_fields:
        metadata.add_argument(f"--{field}", help="Порожній рядок очищає поле.")
    fill = command(files, "import", "POST", "/files/{id}/metadata/import", id_arg=True, fields=("work_id", "isbn"))
    fill.add_argument("work_id")
    fill.add_argument("--isbn")
    command(files, "delete", "DELETE", "/files/{id}", id_arg=True)

    catalog = groups.add_parser("catalog").add_subparsers(required=True)
    search = command(catalog, "search", "GET", "/catalog/books")
    search.add_argument("q")
    search.add_argument("--limit", type=int, default=5)

    jobs = groups.add_parser("conversions").add_subparsers(required=True)
    create = command(jobs, "create", "POST", "/conversions", fields=("file_id", "target_format"))
    create.add_argument("file_id", type=UUID)
    create.add_argument("target_format", choices=("md", "docx", "epub"))
    command(jobs, "list", "GET", "/conversions", paginated=True)
    command(jobs, "get", "GET", "/conversions/{id}", id_arg=True)
    command(jobs, "result", "GET", "/conversions/{id}/result", id_arg=True, download=True)
    command(jobs, "retry", "POST", "/conversions/{id}/retry", id_arg=True)
    command(jobs, "delete", "DELETE", "/conversions/{id}", id_arg=True)
    return parser


def multipart(file: Path) -> tuple[bytes, str]:
    with file.open("rb") as stream:
        content = stream.read(MAX_UPLOAD_SIZE + 1)
    if len(content) > MAX_UPLOAD_SIZE:
        raise ValueError("Файл перевищує 10 МіБ")
    name = file.name.replace('"', "_").replace("\r", "_").replace("\n", "_")
    boundary = uuid4().hex
    header = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="file"; filename="{name}"\r\n'
        "Content-Type: application/octet-stream\r\n\r\n"
    )
    body = header.encode() + content + f"\r\n--{boundary}--\r\n".encode()
    return body, f"multipart/form-data; boundary={boundary}"


def save(stream, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, delete=False) as temporary:
        working = Path(temporary.name)
        try:
            shutil.copyfileobj(stream, temporary)
            temporary.close()
            working.replace(path)
        finally:
            temporary.close()
            working.unlink(missing_ok=True)


def main() -> None:
    parser = arguments()
    args = parser.parse_args()
    options = vars(args)
    key = os.environ.get("MIT_API_KEY")
    base = args.url.rstrip("/")
    if options.get("browser_link"):
        if not key:
            parser.error("Змінна MIT_API_KEY відсутня.")
        address = urlsplit(base)
        if address.scheme not in {"http", "https"} or not address.netloc or address.query or address.fragment:
            parser.error("Некоректна базова адреса API.")
        print(base + "/converter/#access=" + sign_access(key, "link", int(time()) + LINK_LIFETIME))
        return

    url = base + args.path.format(id=options.get("id"))
    params = {name: options[name] for name in ("q", "limit", "offset") if name in options}
    if params:
        url += "?" + urlencode(params)
    headers = {"X-API-Key": key} if key else {}
    data = None
    try:
        if "file" in options:
            data, headers["Content-Type"] = multipart(args.file)
        elif args.fields:
            payload = {name: options[name] or None for name in args.fields if options[name] is not None}
            data = json.dumps(payload, default=str).encode()
            headers["Content-Type"] = "application/json"

        with urlopen(Request(url, data=data, headers=headers, method=args.method), timeout=20) as response:
            if args.download:
                save(response, args.output)
                print(args.output)
            elif body := response.read():
                print(json.dumps(json.loads(body), ensure_ascii=False, indent=2))
    except HTTPError as error:
        parser.exit(1, f"HTTP {error.code}: {error.read().decode(errors='replace')}\n")
    except (URLError, OSError, ValueError) as error:
        parser.exit(1, f"Помилка: {error}\n")


if __name__ == "__main__":
    main()
