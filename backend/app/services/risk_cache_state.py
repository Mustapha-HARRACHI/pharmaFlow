from __future__ import annotations

from threading import Lock


_risk_cache_lock = Lock()
_last_error: str | None = None


def acquire(*, blocking: bool = False) -> bool:
    return _risk_cache_lock.acquire(blocking=blocking)


def release() -> None:
    _risk_cache_lock.release()


def is_running() -> bool:
    return _risk_cache_lock.locked()


def get_error() -> str | None:
    return _last_error


def clear_error() -> None:
    global _last_error
    _last_error = None


def set_error(message: str) -> None:
    global _last_error
    _last_error = message
