"""The only place that reads API keys.

Store a key once with: python -m keyring set rag-sandbox NAME
"""

from __future__ import annotations

import os

import keyring

SERVICE = "rag-sandbox"


def get_key(name: str) -> str:
    """Read a key from Windows Credential Manager, or from the encrypted secrets on GitHub."""
    on_github = os.environ.get("GITHUB_ACTIONS") == "true"
    value = os.environ.get(name) if on_github else keyring.get_password(SERVICE, name)
    if not value:
        raise LookupError(f"{name} is not stored. Run: python -m keyring set {SERVICE} {name}")
    return value
