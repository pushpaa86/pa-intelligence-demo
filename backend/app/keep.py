"""Locks the permission a person gives us, so it is unreadable in the database file or a copy of it.
The lock is made from the provider's own secret, which lives only in the environment."""

import base64
import os
import hashlib
import json
import secrets
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken


FILE = Path(__file__).resolve().parent.parent / "connect.key"


def own_key() -> str:
    """For database logins. CONNECT_KEY if it is set; otherwise a key made once and kept in a file beside the app, never in the database."""
    if os.environ.get("CONNECT_KEY", "").strip():
        return os.environ["CONNECT_KEY"].strip()
    if not FILE.exists():
        try:
            with os.fdopen(os.open(FILE, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as f:
                f.write(secrets.token_urlsafe(48))
        except FileExistsError:
            pass
    return FILE.read_text().strip()


def _lock(secret: str) -> Fernet:
    return Fernet(base64.urlsafe_b64encode(hashlib.scrypt(secret.encode(), salt=b"pa-intelligence-connections", n=2 ** 14, r=8, p=1, dklen=32)))


def close(what: dict, secret: str) -> str:
    return _lock(secret).encrypt(json.dumps(what).encode()).decode()


def open_(text: str, secret: str) -> dict | None:
    """None when the secret was changed. The person then has to connect again."""
    try:
        return json.loads(_lock(secret).decrypt(text.encode()))
    except (InvalidToken, ValueError):
        return None
