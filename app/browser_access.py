import hmac
import re
from time import time
from uuid import uuid4

BROWSER_COOKIE = "mit_browser_session"
GUEST_COOKIE = "mit_guest_workspace"
LINK_LIFETIME = 30 * 24 * 60 * 60
SESSION_LIFETIME = 24 * 60 * 60


def _signature(key: str, purpose: str, expires: str) -> bytes:
    return hmac.new(key.encode(), f"mit-converter:{purpose}:{expires}".encode(), "sha256").hexdigest().encode()


def sign_access(key: str, purpose: str, deadline: int) -> str:
    expires = str(deadline)
    return expires + "." + _signature(key, purpose, expires).decode("ascii")


def access_expiry(key: str, purpose: str, access: str | None) -> int | None:
    if not access or len(access) > 76:
        return None
    expires, marker, signature = access.partition(".")
    if not marker or not expires.isascii() or not expires.isdecimal():
        return None
    deadline = int(expires)
    if deadline > time() and hmac.compare_digest(signature.encode(), _signature(key, purpose, expires)):
        return deadline
    return None


def new_guest_cookie(key: str) -> str:
    workspace = uuid4().hex
    access = sign_access(key, "guest:" + workspace, int(time()) + SESSION_LIFETIME)
    return workspace + "." + access


def guest_workspace(key: str, cookie: str | None) -> str | None:
    workspace, _, access = (cookie or "").partition(".")
    if re.fullmatch(r"[a-f0-9]{32}", workspace) and access_expiry(key, "guest:" + workspace, access):
        return workspace
    return None
