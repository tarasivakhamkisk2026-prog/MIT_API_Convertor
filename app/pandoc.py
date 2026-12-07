import os
import re
import subprocess
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from .schemas import ArtifactFormat, Metadata, SourceFormat, TargetFormat

FORMATS = {
    "md": frozenset({"docx", "epub"}),
    "docx": frozenset({"md", "epub"}),
}
PANDOC_TIMEOUT = 60


def convert(
    source: Path,
    source_format: SourceFormat,
    target: TargetFormat,
    metadata: Metadata,
    title: str,
    work: Path,
) -> tuple[Path, ArtifactFormat]:
    reader = "gfm-raw_html" if source_format == "md" else "docx"
    writer = {"md": "gfm-raw_html", "docx": "docx", "epub": "epub3"}[target]
    output = work / f"document.{target}"
    fields = {
        "title": metadata.title or title,
        "author": metadata.author,
        "lang": metadata.language,
        "identifier": f"isbn:{metadata.isbn}" if metadata.isbn else None,
    }
    metadata_args = [f"--metadata={key}:" + re.sub(r'([\\`*_\[\]<>])', r'\\\1', value)
                     for key, value in fields.items() if value]
    media_args = ["--extract-media=media"] if target == "md" else []
    # Pandoc читає лише переданий документ.
    subprocess.run(
        [
            os.environ.get("PANDOC_BIN", "pandoc"), "--sandbox",
            "--from", reader, "--to", writer, *metadata_args, *media_args,
            "--output", str(output), "--", str(source),
        ],
        cwd=work,
        check=True,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        timeout=PANDOC_TIMEOUT,
    )
    if not output.is_file() or output.stat().st_size == 0:
        raise OSError("Pandoc не створив файл")

    media = [path for path in (work / "media").rglob("*") if path.is_file()]
    if media:
        archive = work / "document.zip"
        with ZipFile(archive, "w", ZIP_DEFLATED) as book:
            for path in [output, *media]:
                book.write(path, path.relative_to(work).as_posix())
        return archive, "zip"
    return output, target
