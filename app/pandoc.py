import os
import subprocess
from pathlib import Path


def markdown_to_epub(source: Path, destination: Path, title: str) -> None:
    # Конвертуємо в sandbox.
    subprocess.run(
        [
            os.environ.get("PANDOC_BIN", "pandoc"),
            "--sandbox",
            "--from=gfm-raw_html",
            "--to=epub3",
            f"--metadata=title:{title}",
            "--output",
            str(destination),
            "--",
            str(source),
        ],
        check=True,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        timeout=60,
    )
