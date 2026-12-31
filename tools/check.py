"""Runs every check: python tools/check.py [--only format,lint] [--ci]

The commit hook, GitHub and Claude's edit hook all use these same checks.
"""

from __future__ import annotations

import argparse
import ast
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
from collections import Counter
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tools.guard import leaks, milestones, publish
from tools.guard.repo import GuardError, decode, git, listed

GUARD_TESTS = ("tests/hooks", "tests/tools")
KEY_WORD = (
    r"(?:api_?key|access_?key|secret_?key|private_?key|auth_?key|token|secret|password|passwd|credentials?)"
)
# Settings of text models that only look like keys, such as pad_token.
NOT_KEY = r"(?:pad|eos|bos|unk|sep|cls|mask|max)_token"
KEY_NAME = re.compile(rf"^(?!{NOT_KEY}$)(?:.*[_-])?{KEY_WORD}$", re.I)
KEY_VARIABLE = re.compile(
    r"(?:^|[^a-z])(?:api)?(?:keys?|token|secrets?|password|passwd|credentials?)(?:[^a-z]|$)", re.I
)
# Prose and data may mention addresses. Everything else is code or settings.
NOT_CODE = (".md", ".svg", ".jsonl", ".csv", ".txt", ".lock")


@dataclass(frozen=True)
class Target:
    """What to check: files under `root`, which is the project or a copy of what is staged."""

    repo: Path
    root: Path
    files: tuple[str, ...]
    ci: bool = False
    committing: bool = False

    def old(self) -> set[str]:
        """Files from before the restart, listed by name in pyproject.toml until milestone 1 deletes them."""
        path = self.root / "pyproject.toml"
        settings = tomllib.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
        return set(settings.get("tool", {}).get("ruff", {}).get("extend-exclude", []))

    def named(self, *endings: str) -> list[str]:
        old = self.old()
        return [name for name in self.files if name.endswith(endings) and name not in old]

    def text(self, name: str) -> str:
        return decode((self.root / name).read_bytes())


def python(repo: Path) -> str:
    """The project's own Python, which has the checking tools installed."""
    for name in (".venv/Scripts/python.exe", ".venv/bin/python"):
        if (repo / name).is_file():
            return str(repo / name)
    return sys.executable


def run(command: list[str], cwd: Path, ok: tuple[int, ...] = (0,), **extra: str) -> list[str]:
    """Run a tool. Returns its output as the problem if it fails or is not installed."""
    skip = ("GIT_", "PYTEST_", "GITLEAKS")
    env = {k: v for k, v in os.environ.items() if not k.startswith(skip)} | extra
    program = shutil.which(command[0], path=env.get("PATH"))
    if program is None:
        return [f"{command[0]} is not installed"]
    done = subprocess.run(
        [program, *command[1:]],
        cwd=cwd,
        env=env,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    output = (done.stdout + done.stderr).strip()[-6000:]
    return [] if done.returncode in ok else [output or f"{command[0]} failed with code {done.returncode}"]


# --- Python ----------------------------------------------------------------------------------


def check_format(target: Target) -> list[str]:
    files = target.named(".py", ".pyi", ".ipynb")
    return run([python(target.repo), "-m", "ruff", "format", "--diff", *files], target.root) if files else []


def check_lint(target: Target) -> list[str]:
    files = target.named(".py", ".pyi", ".ipynb")
    command = [python(target.repo), "-m", "ruff", "check", "--output-format", "concise", *files]
    return run(command, target.root) if files else []


def check_types(target: Target) -> list[str]:
    files = target.named(".py", ".pyi")
    # Kept next to the installed packages, so that temporary copies of the project share it.
    cache = str((target.repo / ".venv").resolve() / "mypy-cache")
    command = [
        python(target.repo),
        "-m",
        "mypy",
        "--no-error-summary",
        "--no-sqlite-cache",
        "--cache-dir",
        cache,
        *files,
    ]
    return run(command, target.root) if files else []


def check_tests(target: Target) -> list[str]:
    command = [python(target.repo), "-m", "pytest", "-q", "-p", "no:cacheprovider"]
    present = [f for f in GUARD_TESTS if any(name.startswith(f + "/") for name in target.files)]
    if present and target.committing:
        # The slow tests of the guardrails themselves. GitHub runs them on every pull request.
        return run([*command, *(f"--ignore={folder}" for folder in present)], target.root, ok=(0, 5))
    return run([*command, *(["-n", "4"] if present else [])], target.root)


# --- Milestones and decisions ----------------------------------------------------------------


def check_requirements(target: Target) -> list[str]:
    tests = milestones.tested(target.root, target.files)
    problems = []
    for name in target.files:
        if re.fullmatch(r"milestones/M\d+\.md", name):
            text = target.text(name)
            if not milestones.is_waiting(text) or tests & set(milestones.rows(text)):
                problems += milestones.unproved(text, tests)
    return problems


def check_decisions(target: Target) -> list[str]:
    if "decisions.md" not in target.files:
        return ["decisions.md is missing"]
    problems = []
    for name, rest in re.findall(r"^\|\s*(D-\d+)\s*\|(.*)$", target.text("decisions.md"), re.M):
        cells = [cell.strip() for cell in re.split(r"(?<!\\)\|", rest.rstrip().removesuffix("|"))]
        if len(cells) != 6 or not all(cells):
            problems.append(f"{name} needs a date, decision, reason, By, Type and Status")
        elif (cells[3], cells[4]) not in {("User", "Explicit"), ("Model", "Explicit"), ("Model", "Implicit")}:
            problems.append(f"{name} must be User and Explicit, or Model and Explicit or Implicit")
    return problems


def check_pending(target: Target) -> list[str]:
    return milestones.unfinished(target.root, [n for n in target.files if n not in target.old()])


# --- Secrets, addresses and keys -------------------------------------------------------------


def check_secrets(target: Target) -> list[str]:
    texts = [(name, f"{name}\n\n{target.text(name)}") for name in target.files]
    if target.ci:
        texts += publish.collect(target.repo, git(target.repo, "rev-list", "HEAD").split()).texts
    problems = [
        n + " would hide secrets from the scan" for n in target.files if n.endswith(".gitleaksignore")
    ]
    return problems + leaks.find(texts)


def _leaves_machine(address: str) -> bool:
    host = address.rpartition("@")[2].lower()
    return not re.fullmatch(
        r"(?:127\.0\.0\.1|0\.0\.0\.0|\[::1\]|host\.docker\.internal|[a-z][a-z0-9_-]*)(?::\d+)?", host
    )


def check_addresses(target: Target) -> list[str]:
    problems = []
    for name in sorted(set(target.files) - target.old()):
        if name.lower().endswith(NOT_CODE):
            continue
        for number, line in enumerate(target.text(name).splitlines(), 1):
            for address in re.findall(r"http:/{2}([^\s/\"'`<>\\,;)?#]*)", line, re.I):
                if _leaves_machine(address):
                    problems.append(f"{name}:{number} is not encrypted, use https")
    return problems


def _literal(node: ast.AST | None) -> str:
    return node.value if isinstance(node, ast.Constant) and isinstance(node.value, str) else ""


def _name(node: ast.AST) -> str:
    if isinstance(node, ast.Name):
        return node.id
    return node.attr if isinstance(node, ast.Attribute) else ""


def _call_problems(node: ast.Call) -> Iterator[str]:
    called = ast.unparse(node.func)
    given = " ".join(_literal(arg) for arg in node.args)
    if KEY_VARIABLE.search(given):
        if re.search(r"(?:^|\.)(?:getenv|environ\.get|environ\.pop)$", called):
            yield "reads a key from a plain variable"
        if re.search(r"(?:^|\.)(?:open|Path)$", called):
            yield "reads a key from a plain file"
    if any(word.arg and KEY_NAME.search(word.arg) and _literal(word.value) for word in node.keywords):
        yield "contains a key"


def _python_keys(tree: ast.AST) -> Iterator[tuple[int, str]]:
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            yield from ((node.lineno, problem) for problem in _call_problems(node))
        elif isinstance(node, ast.Subscript) and ast.unparse(node.value).endswith("environ"):
            if KEY_VARIABLE.search(_literal(node.slice)):
                yield node.lineno, "reads a key from a plain variable"
        elif isinstance(node, ast.Import | ast.ImportFrom):
            modules = [alias.name for alias in node.names]
            modules += [node.module or ""] if isinstance(node, ast.ImportFrom) else []
            if any(module.split(".")[0] == "dotenv" for module in modules):
                yield node.lineno, "reads keys from a plain file"
        elif isinstance(node, ast.Assign | ast.AnnAssign):
            names = node.targets if isinstance(node, ast.Assign) else [node.target]
            if _literal(node.value) and any(KEY_NAME.search(_name(name)) for name in names):
                yield node.lineno, "contains a key"
        elif isinstance(node, ast.Dict):
            for key, value in zip(node.keys, node.values, strict=True):
                if key and KEY_NAME.search(_literal(key)) and _literal(value):
                    yield value.lineno, "contains a key"


SETTING = re.compile(
    rf"(?<![\w-])[\"']?(?!{NOT_KEY}\b)(?:[\w-]*[_-])?{KEY_WORD}[\"']?\s*[:=]\s*([\"']?)([^\s\"',}}]+)", re.I
)
DOCKER_SETTING = re.compile(rf"^\s*(?:ENV|ARG)\s+(?!{NOT_KEY}\b)(?:\w*_)?{KEY_WORD}\s+()(\S+)", re.I)


def _other_keys(name: str, text: str) -> Iterator[tuple[int, str]]:
    for number, line in enumerate(text.splitlines(), 1):
        if re.match(r"\s*(?:#|//)", line):
            continue
        variables = re.findall(r"env(?:::var(?:_os)?|!)\s*\(\s*\"([^\"]+)\"", line)
        if any(KEY_VARIABLE.search(variable) for variable in variables):
            yield number, "reads a key from a plain variable"
        for found in [*SETTING.finditer(line), *DOCKER_SETTING.finditer(line)]:
            filled_in = found[2].lower().startswith(("$", "null", "~", "#", "true", "false"))
            is_code = name.endswith(".rs") and not found[1]  # A type or a variable, not a value.
            if not filled_in and not is_code:
                yield number, "contains a key"


# A line for the shell (!) or the notebook (%), with the lines a backslash joins to it.
MAGIC = re.compile(r"^([ \t]*)(?:[\w, ]+=[ \t]*)?((?:!(?!=)|%(?=[a-zA-Z]))(?:.*\\\n)*.*)$", re.M)
PYTHON_CELL = re.compile(r"\A\s*%%(?:time|timeit|capture|prun)\b.*")


def _notebook_keys(text: str) -> Iterator[tuple[int, str]]:
    """Check each code cell. Lines for the shell or the notebook itself (! and %) are not Python."""
    for number, cell in enumerate(json.loads(text)["cells"], 1):
        if cell["cell_type"] != "code":
            continue
        code = PYTHON_CELL.sub("", "".join(cell["source"]), count=1)
        if code.lstrip().startswith("%%"):
            shell, code = code, ""
        else:
            shell = "\n".join(found[2] for found in MAGIC.finditer(code))
            code = MAGIC.sub(r"\1pass", code)
        shell = re.sub(r"^\s*%env\s+(\w+)[ \t]+", r"\1=", shell, flags=re.M)
        for _, what in [*_other_keys("cell", shell), *_python_keys(ast.parse(code))]:
            yield number, f"(cell) {what}"


def check_keys(target: Target) -> list[str]:
    problems = []
    endings = (".rs", ".yaml", ".yml", ".json", ".toml", ".sh", ".ps1", ".cfg", ".ini")
    for name in sorted(set(target.files) - target.old()):
        found: list[tuple[int, str]] = []
        if re.search(r"(?:^|/)\.env(?:\.[^/]*)?$", name):
            found = [(1, "is a plain file for keys")]
        elif name.endswith((".py", ".pyi")):
            try:
                found = list(_python_keys(ast.parse(target.text(name))))
            except (SyntaxError, ValueError):
                found = [(1, "cannot be read as Python")]
        elif name.lower().endswith(".ipynb"):
            try:
                found = list(_notebook_keys(target.text(name)))
            except (SyntaxError, ValueError, KeyError, TypeError):
                found = [(1, "cannot be read as a Python notebook")]
        elif name.lower().endswith(endings) or "dockerfile" in name.lower():
            found = list(_other_keys(name, target.text(name)))
        problems += [f"{name}:{line} {what}. Use tools/keystore.py" for line, what in found]
    return problems


# --- Rust and packages -----------------------------------------------------------------------


def check_rust(target: Target) -> list[str]:
    projects = [Path(name).parent for name in target.files if Path(name).name == "Cargo.toml"]
    problems = [
        f"{name} belongs to no Cargo.toml, so nothing checks it"
        for name in target.files
        if name.endswith(".rs") and not set(Path(name).parents) & set(projects)
    ]
    build = str(target.repo / "target" / "checks")
    for folder in projects:
        place = ["--manifest-path", str(target.root / folder / "Cargo.toml")]
        problems += run(["cargo", "fmt", *place, "--check"], target.root)
        strict = ["--all-targets", "--all-features", "--", "-D", "warnings", "-F", "unsafe_code"]
        problems += run(["cargo", "clippy", "--quiet", *place, *strict], target.root, CARGO_TARGET_DIR=build)
    return problems


def check_lock(target: Target) -> list[str]:
    if "uv.lock" not in target.files:
        return ["uv.lock is missing"]
    return run(["uv", "lock", "--check"], target.root)


def check_audit(target: Target) -> list[str]:
    """Look up every locked package, extras included, in the public list of known vulnerabilities."""
    locked = tomllib.loads(target.text("uv.lock"))["package"]
    pinned = sorted({(p["name"], p["version"]) for p in locked if "registry" in p.get("source", {})})
    print(f"audit covers {len(pinned)} packages in uv.lock, extras included")
    # A package locked in two versions needs two lists, because one list may name it only once.
    lists: list[list[str]] = []
    seen: Counter[str] = Counter()
    for name, version in pinned:
        if seen[name] == len(lists):
            lists.append([])
        lists[seen[name]].append(f"{name}=={version}")
        seen[name] += 1
    problems = [] if pinned else ["uv.lock names no packages"]
    with tempfile.TemporaryDirectory(prefix="guard-") as folder:
        for number, lines in enumerate(lists):
            path = Path(folder, f"{number}.txt")
            path.write_text("\n".join(lines) + "\n", encoding="utf-8")
            command = [python(target.repo), "-m", "pip_audit", "--disable-pip", "--no-deps", "-r", str(path)]
            problems += run(command, target.root)
    return problems


# --- The command -----------------------------------------------------------------------------

CHECKS: dict[str, Callable[[Target], list[str]]] = {
    "format": check_format,
    "lint": check_lint,
    "types": check_types,
    "tests": check_tests,
    "requirements": check_requirements,
    "decisions": check_decisions,
    "secrets": check_secrets,
    "addresses": check_addresses,
    "keys": check_keys,
    "rust": check_rust,
    "lock": check_lock,
}
ON_GITHUB = {"pending": check_pending, "audit": check_audit}


def attempt(name: str, target: Target) -> list[str]:
    """Run one check. A check that breaks has not passed."""
    try:
        return (CHECKS | ON_GITHUB)[name](target)
    except (GuardError, OSError, ValueError, KeyError) as error:
        return [f"The check could not finish: {type(error).__name__}: {error}"]


def report(names: list[str], target: Target) -> bool:
    """Run checks side by side and print the result of each. Returns True if all passed."""
    with ThreadPoolExecutor(4) as pool:
        results = dict(zip(names, pool.map(lambda name: attempt(name, target), names), strict=True))
    for name, problems in results.items():
        print(f"FAILED {name}" if problems else f"passed {name}")
        for problem in problems:
            print("  " + problem.replace("\n", "\n  "))
    return not any(results.values())


def project(root: Path, ci: bool = False) -> Target:
    """Everything in the working folder that git does not ignore."""
    return Target(root, root, tuple(listed(root)), ci)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--only", help="names of checks, separated by commas")
    parser.add_argument("--ci", action="store_true", help="also run what only GitHub needs")
    options = parser.parse_args()
    names = options.only.split(",") if options.only else [*CHECKS, *(ON_GITHUB if options.ci else [])]
    unknown = [name for name in names if name not in CHECKS | ON_GITHUB]
    if unknown:
        print(f"There is no check called {', '.join(unknown)}")
        return 2
    return 0 if report(names, project(Path(__file__).resolve().parents[1], options.ci)) else 1


if __name__ == "__main__":
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    raise SystemExit(main())
