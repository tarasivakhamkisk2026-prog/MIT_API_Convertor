import os
import re
import subprocess
from functools import cache
from pathlib import Path

from fastapi import APIRouter
from pydantic import BaseModel

router = APIRouter()
VERSION = "0.2.0"
GIT_SHA = re.compile(r"[0-9a-f]{40}(?:[0-9a-f]{24})?")


class Version(BaseModel):
    version: str
    git_commit: str | None
    author: str
    group: str


@cache
def git_commit() -> str | None:
    deployed = os.environ.get("MIT_GIT_COMMIT", "")
    if GIT_SHA.fullmatch(deployed):
        return deployed
    root = Path(__file__).resolve().parents[2]
    if root.parent.name == "releases" and GIT_SHA.fullmatch(root.name):
        return root.name
    if not (root / ".git").exists():
        return None
    try:
        result = subprocess.check_output(
            ["git", "-C", str(root), "rev-parse", "HEAD"],
            stderr=subprocess.DEVNULL, text=True, timeout=2,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return result.strip()


@router.get("/version", summary="Переглянути версію API")
def version() -> Version:
    return Version(version=VERSION, git_commit=git_commit(), author="Іваха Тарас Іванович", group="КІСК-11")
