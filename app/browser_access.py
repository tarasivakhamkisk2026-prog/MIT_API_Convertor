import hmac
from time import time
from typing import Literal

Purpose = Literal["link", "session"]
BROWSER_COOKIE = "mit_browser_session"
LINK_LIFETIME = 30 * 24 * 60 * 60
SESSION_LIFETIME = 24 * 60 * 60


def _signature(key: str, purpose: Purpose, expires: str) -> bytes:
    return hmac.new(key.encode(), f"mit-converter:{purpose}:{expires}".encode(), "sha256").hexdigest().encode()


def sign_access(key: str, purpose: Purpose, deadline: int) -> str:
    expires = str(deadline)
    return expires + "." + _signature(key, purpose, expires).decode("ascii")


def access_expiry(key: str, purpose: Purpose, access: str | None) -> int | None:
    if not access or len(access) > 76:
        return None
    expires, marker, signature = access.partition(".")
    if not marker or not expires.isascii() or not expires.isdecimal():
        return None
    deadline = int(expires)
    if deadline > time() and hmac.compare_digest(signature.encode(), _signature(key, purpose, expires)):
        return deadline
    return None
