"""Milestone files: their requirements, what proves each one, and what was reviewed."""

from __future__ import annotations

import ast
import hashlib
import re
from collections.abc import Iterable, Iterator
from pathlib import Path

from tools.guard.repo import listed

ROW = re.compile(r"^\|\s*(M\d+-R\d+)\s*\|(.*)\|\s*$", re.M)
HIDING = {"xfail", "skip", "importorskip", "SkipTest", "skipTest", "skipIf", "skipUnless", "expectedFailure"}


def current(branch: str) -> int | None:
    """The milestone a branch belongs to: feat/m2-python-rag is milestone 2."""
    found = re.search(r"(?:^|[/_-])m(\d+)(?=$|[/_-])", branch, re.I)
    return int(found[1]) if found else None


def read(root: Path, number: int) -> str:
    path = root / "milestones" / f"M{number}.md"
    return path.read_text(encoding="utf-8") if path.is_file() else ""


def rows(text: str) -> dict[str, tuple[str, str]]:
    """Requirement ID -> (requirement, proof)."""
    found = {}
    for match in ROW.finditer(text):
        cells = [cell.strip() for cell in re.split(r"(?<!\\)\|", match[2])]
        found[match[1]] = (cells[0], " | ".join(cells[1:]))
    return found


def contract(text: str) -> str:
    """Hash of what the user agrees to: every requirement and what is left out."""
    requirements = [f"{name} {row[0]}" for name, row in rows(text).items()]
    if not requirements:
        return ""
    left_out = re.search(r"^## Not included\s*$(.*?)(?=^## |\Z)", text, re.M | re.S)
    agreed = "\n".join([*requirements, left_out[1].strip() if left_out else ""])
    return hashlib.sha256(re.sub(r"\s+", " ", agreed).encode()).hexdigest()


def fingerprint(root: Path, number: int | None, repo: Path | None = None) -> str:
    """Hash of the milestone file and all tests. `repo` is set when `root` is an export of what is staged."""
    names = listed(repo or root, "tests", staged=repo is not None)
    names = [name for name in names if name != "tests/pending.txt"]
    digest = hashlib.sha256()
    for name in [f"milestones/M{number}.md", *names]:
        path = root / name
        content = path.read_bytes().replace(b"\r\n", b"\n") if path.is_file() else b""
        digest.update(f"{name}\0{hashlib.sha256(content).hexdigest()}\n".encode())
    return digest.hexdigest()


def _requirement(node: ast.expr) -> Iterator[str]:
    """IDs named by pytest.mark.requirement("..."), alone or in a list."""
    if isinstance(node, ast.List | ast.Tuple):
        for item in node.elts:
            yield from _requirement(item)
    elif (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "requirement"
    ):
        yield from (a.value for a in node.args if isinstance(a, ast.Constant) and isinstance(a.value, str))


def _marks(body: list[ast.stmt], inherited: set[str]) -> Iterator[str]:
    for node in body:
        if isinstance(node, ast.Assign) and any(
            isinstance(target, ast.Name) and target.id == "pytestmark" for target in node.targets
        ):
            inherited = inherited | set(_requirement(node.value))
    for node in body:
        if not isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
            continue
        own = inherited | {name for item in node.decorator_list for name in _requirement(item)}
        if isinstance(node, ast.ClassDef):
            if node.name.startswith("Test"):
                yield from _marks(node.body, own)
        elif node.name.startswith("test"):
            yield from own


def tested(root: Path, files: Iterable[str]) -> set[str]:
    """Requirement IDs that a test pytest really runs is marked with."""
    found: set[str] = set()
    for name in files:
        if re.search(r"(?:^|/)(?:test_[^/]*|[^/]*_test)\.py$", name) and name.startswith("tests/"):
            try:
                tree = ast.parse((root / name).read_text(encoding="utf-8-sig"))
            except (SyntaxError, ValueError):
                continue  # The lint check reports it; its tests prove nothing.
            found |= set(_marks(tree.body, set()))
    return found


def unproved(text: str, tests: set[str]) -> list[str]:
    """Requirements with neither a test nor a written manual check."""
    missing = []
    for name, (requirement, proof) in rows(text).items():
        needs_test = re.match(r"tests?\b", proof, re.I) is not None
        manual = re.search(r"\bmanual\b(?:[^:]*:\s*(.*))?", proof, re.I)
        written = manual is not None and len((manual[1] or "").split()) >= 4
        proved = (not needs_test or name in tests) and (written or (needs_test and manual is None))
        if not proved:
            missing.append(f"{name} has no test or written manual check: {requirement}")
    return missing


def is_waiting(text: str) -> bool:
    return not re.search(r"^\*\*Status:\*\*\s*Accepted", text, re.M | re.I)


def _platform_only(call: ast.Call) -> bool:
    """True for skipif(sys.platform != "win32", ...), the one honest reason to skip."""
    test = call.args[0] if call.args else None
    return (
        isinstance(test, ast.Compare)
        and ast.unparse(test.left) == "sys.platform"
        and len(test.ops) == 1
        and isinstance(test.ops[0], ast.Eq | ast.NotEq)
        and isinstance(test.comparators[0], ast.Constant)
    )


def unfinished(root: Path, files: Iterable[str]) -> list[str]:
    """Requirements still waiting for code, and tests that are skipped or expected to fail."""
    pending = root / "tests" / "pending.txt"
    lines = pending.read_text(encoding="utf-8").splitlines() if pending.is_file() else []
    problems = [
        f"tests/pending.txt still lists {x.strip()}" for x in lines if x.strip() and x.strip()[0] != "#"
    ]
    for name in files:
        if not (name.startswith("tests/") and name.endswith(".py")) or name == "tests/conftest.py":
            continue
        try:
            tree = ast.parse((root / name).read_text(encoding="utf-8-sig"))
        except (SyntaxError, ValueError):
            problems.append(f"{name} cannot be read as Python")
            continue
        nodes = list(ast.walk(tree))
        honest = {id(n.func) for n in nodes if isinstance(n, ast.Call) and _platform_only(n)}
        for node in nodes:
            hidden = isinstance(node, ast.Attribute) and (
                node.attr in HIDING or (node.attr == "skipif" and id(node) not in honest)
            )
            if isinstance(node, ast.ImportFrom) and node.module in ("pytest", "unittest", "unittest.case"):
                hidden = any(alias.name in HIDING for alias in node.names)
            if hidden:
                problems.append(f"{name}:{getattr(node, 'lineno', 0)} skips a test or expects it to fail")
    return problems
