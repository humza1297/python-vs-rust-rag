"""Finds secrets with gitleaks. There is no way to approve one."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
from collections.abc import Iterable
from pathlib import Path

from tools.guard.repo import GuardError


def program() -> str:
    found = shutil.which("gitleaks")
    if found:
        return found
    local = os.environ.get("LOCALAPPDATA")  # winget installs it here before PATH is refreshed.
    packages = Path(local, "Microsoft", "WinGet", "Packages") if local else None
    for path in sorted(packages.glob("Gitleaks.Gitleaks_*/gitleaks.exe")) if packages else []:
        return str(path)
    raise GuardError("gitleaks is not installed, so secrets cannot be ruled out")


def find(texts: Iterable[tuple[str, str]]) -> list[str]:
    """Scan (label, text) pairs. Returns one line per secret, without the secret itself.

    The texts are copied under neutral names into an empty folder. That way no file type, folder,
    project setting, ignore file or "allow" comment can hide anything from the scan.
    """
    scanner = program()
    labels: list[str] = []
    with tempfile.TemporaryDirectory(prefix="guard-") as name:
        folder = Path(name)
        (folder / "in").mkdir()
        for label, text in texts:
            # The empty first line stops gitleaks from skipping content that starts like a binary file.
            (folder / "in" / f"{len(labels)}.txt").write_text(f"\n{text}\n", encoding="utf-8")
            labels.append(label)
            if '\\"' in text:  # Notebooks and other JSON escape quotes, which hides keys from gitleaks.
                plain = text.replace('\\"', '"')
                (folder / "in" / f"{len(labels)}.txt").write_text(f"\n{plain}\n", encoding="utf-8")
                labels.append(label)
        report = folder / "report.json"
        env = {k: v for k, v in os.environ.items() if not k.startswith("GITLEAKS")}
        command = [scanner, "dir", ".", "--no-banner", "--redact", "--ignore-gitleaks-allow"]
        command += ["--exit-code", "3", "--report-format", "json", "--report-path", str(report)]
        done = subprocess.run(
            command, cwd=folder / "in", env=env, capture_output=True, text=True, encoding="utf-8", check=False
        )
        if done.returncode not in (0, 3) or not report.is_file():
            raise GuardError(f"gitleaks failed, so secrets cannot be ruled out: {done.stderr.strip()[-300:]}")
        found = json.loads(report.read_text(encoding="utf-8") or "[]") or []
    if done.returncode == 3 and not found:
        raise GuardError("gitleaks found a secret but did not say where")
    places = {(labels[int(Path(f["File"]).stem)], int(f["StartLine"]) - 1, f["RuleID"]) for f in found}
    return [f"secret in {label}, line {line} ({rule})" for label, line, rule in sorted(places)]
