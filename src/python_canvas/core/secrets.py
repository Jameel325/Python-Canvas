"""Keeping API keys in the system's secure password store.

On Windows this is the Credential Manager; on Linux, the desktop's secret
service (such as GNOME Keyring or KWallet). Keys are never written to the
settings file or anywhere else on disk by Python Canvas. If no secure store
is available, the key simply isn't saved.
"""

from __future__ import annotations

SERVICE = "Python Canvas"


class SecretStoreError(Exception):
    """The key couldn't be saved. ``str(error)`` explains why."""


def _entry(provider: str) -> str:
    return f"{provider}-api-key"


def _keyring():
    import keyring

    return keyring


def store_available() -> bool:
    """True if this computer has a secure password store Python Canvas can use."""
    try:
        backend = _keyring().get_keyring()
    except Exception:
        return False
    name = f"{type(backend).__module__}.{type(backend).__name__}".lower()
    return "fail" not in name and "null" not in name and getattr(backend, "priority", 1) > 0


def get_api_key(provider: str) -> str | None:
    try:
        return _keyring().get_password(SERVICE, _entry(provider))
    except Exception:
        return None


def set_api_key(provider: str, key: str) -> None:
    if not store_available():
        raise SecretStoreError(
            "This computer has no secure password store that Python Canvas can use, so the key wasn't saved."
        )
    try:
        _keyring().set_password(SERVICE, _entry(provider), key)
    except Exception as error:
        raise SecretStoreError(f"The key couldn't be saved in the system's password store: {error}") from error


def delete_api_key(provider: str) -> None:
    try:
        _keyring().delete_password(SERVICE, _entry(provider))
    except Exception:
        pass
