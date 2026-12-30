"""Finds the personal data this project could leak: email addresses, home folders and the user's name."""

from __future__ import annotations

import re

# Reviewed by hand. Only made-up or public addresses belong here.
ALLOWED_EMAILS = {
    "noreply@anthropic.com",
    "noreply@github.com",
    "git@github.com",
    "localhost@evil.com",
    "bob@corp.io",
}
ALLOWED_DOMAINS = re.compile(
    r"(?:^|\.)(?:example\.(?:com|org|net)|example|test|invalid)$|^pytest\.mark\.", re.I
)
ALLOWED_NAMES = {"example", "github", "claude"}
ALLOWED_FOLDERS = {
    "public",
    "default",
    "runner",
    "runneradmin",
    "user",
    "username",
    "name",
    "you",
    "app",
    "root",
}

EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@(?:[A-Za-z0-9-]+\.)+[A-Za-z]{2,}(?![\w-])")
HOME = re.compile(
    r"(?:(?<![A-Za-z])[A-Za-z]:|(?<![\w.}])/(?:(?:run/desktop/)?mnt/(?:host/)?)?[a-z](?=/)|(?<![\w.}]))[\\/]+(?:Users|home)[\\/]+"
    r"([^\\/\s\"'`<>|:*?$%{}()\[\],;]+)"
)


def is_private_name(name: str) -> bool:
    return bool(name.strip()) and name.strip().lower() not in ALLOWED_NAMES


def find(text: str, own_name: str = "") -> dict[str, str]:
    """Personal data in the text: value -> kind. `own_name` is the name git signs commits with."""
    found = {}
    for match in EMAIL.finditer(text):
        domain = match[0].rpartition("@")[2]
        if match[0].lower() not in ALLOWED_EMAILS and not ALLOWED_DOMAINS.search(domain):
            found[match[0]] = "email"
    for match in HOME.finditer(text):
        if match[1].lower() not in ALLOWED_FOLDERS:
            found[match[0]] = "home folder"
    if len(own_name) >= 4 and is_private_name(own_name):
        rest = HOME.sub(" ", EMAIL.sub(" ", text))
        for match in re.finditer(rf"(?<!\w){re.escape(own_name)}(?!\w)", rest, re.I):
            found[match[0]] = "name"
    return found
