"""Milestone 1: the clean slate, the research report and the method report."""

from __future__ import annotations

import ast
import re
import tomllib
from itertools import pairwise

import pytest

from tests.conftest import ROOT

DELETED = (
    "src/rag_sandbox",
    "configs/baseline_dense.yaml",
    "configs/hybrid_rerank_small_chunks.yaml",
    "configs/hybrid_rrf.yaml",
    "configs/ollama_live.yaml",
    "data/corpus/tech_kb.jsonl",
    "data/eval/golden_qa.jsonl",
    "scripts/download_beir_scifact.py",
    "results/phase2_baseline_sweep.json",
    "tests/test_eval_metrics.py",
    "tests/test_pipeline_and_api.py",
    "tests/test_python_backend.py",
)
KEPT = (
    "CLAUDE.md",
    "decisions.md",
    "README.md",
    "milestones/M0.md",
    "tools/check.py",
    ".claude/hooks/gates.py",
    ".claude/agents/code-reviewer.md",
    ".githooks/pre-commit",
    ".githooks/pre-push",
    ".github/workflows/checks.yml",
    "tests/hooks/test_gates.py",
    "tests/tools/test_check.py",
)
# These may name deleted files, because they tell the project's history.
HISTORY = {"decisions.md", "METHOD_REPORT.md", "tests/test_project.py"}
FOLDERS = (".claude", ".githooks", ".github", "milestones", "src", "tests", "tools")
TOOLS = {"keyring", "mypy", "pip-audit", "pytest", "pytest-asyncio", "pytest-xdist", "ruff"}
# Packages whose import name differs, and packages that are started as a command.
IMPORTED_AS = {"pyyaml": "yaml", "faiss-cpu": "faiss"}
COMMANDS = {"uvicorn"}
QUESTIONS = ("time", "python", "librar", "measured", "fair", "laptop", "document", "reach", "model")
LABELS = ("Measured", "Company claim", "Our guess")
QUANTITY = (
    r"\d\s*(?:%|x\b|×|ms\b|s\b|seconds?\b|minutes?\b|times\b|users?\b|requests?\b|tokens?\b|queries\b)"
    r"|\d[^|]* per second\b"
)
CAUGHT_BY = ("Lint and types", "Tests", "Hooks", "GitHub", "Review agents", "Claude", "User")


def read(name: str) -> str:
    return (ROOT / name).read_text(encoding="utf-8")


def sections(text: str) -> dict[str, str]:
    """The text under each second-level heading."""
    parts = re.split(r"^## (.+)$", text, flags=re.M)
    return dict(zip([title.strip() for title in parts[1::2]], parts[2::2], strict=True))


def table_rows(text: str) -> list[list[str]]:
    """The cells of every table row, without header rows and their separators."""
    lines = [*text.splitlines(), ""]
    separator = re.compile(r"\|[|:\s-]+")
    rows = [
        line
        for line, following in pairwise(lines)
        if line.startswith("|") and not separator.fullmatch(line) and not separator.fullmatch(following)
    ]
    return [[cell.strip() for cell in re.split(r"(?<!\\)\|", line)[1:-1]] for line in rows]


def package(requirement: str) -> str:
    found = re.match(r"[\w.-]+", requirement)
    assert found, requirement
    return found[0].lower()


@pytest.mark.requirement("M1-R1")
def test_the_old_project_is_gone_and_the_guardrails_stay() -> None:
    assert [name for name in DELETED if (ROOT / name).exists()] == []
    assert [name for name in KEPT if not (ROOT / name).is_file()] == []
    assert "Phase 1 Research Report" not in read("RESEARCH_REPORT.md"), "this is still the old report"


@pytest.mark.requirement("M1-R2")
def test_nothing_mentions_a_deleted_file() -> None:
    names = [name.rpartition("/")[2] for name in DELETED]
    files = [path for path in ROOT.iterdir() if path.is_file()]
    files += [path for folder in FOLDERS for path in (ROOT / folder).rglob("*") if path.is_file()]
    mentions = []
    for path in files:
        name = path.relative_to(ROOT).as_posix()
        if "__pycache__" in name or ".egg-info/" in name or name in HISTORY:
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        mentions += [f"{name}: {old}" for old in names if old in text]
    assert mentions == []


@pytest.mark.requirement("M1-R2")
def test_every_package_is_used() -> None:
    settings = tomllib.loads(read("pyproject.toml"))
    project = settings["project"]
    wanted = [*project.get("dependencies", []), *sum(project.get("optional-dependencies", {}).values(), [])]
    imported: set[str] = set()
    for path in [*(ROOT / "src").rglob("*.py"), *(ROOT / "bench").rglob("*.py")]:
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import):
                imported |= {alias.name.partition(".")[0] for alias in node.names}
            elif isinstance(node, ast.ImportFrom) and node.module:
                imported.add(node.module.partition(".")[0])
    names = [name for name in map(package, wanted) if name not in COMMANDS]
    assert [name for name in names if IMPORTED_AS.get(name, name.replace("-", "_")) not in imported] == []
    tools = {package(name) for group in settings["dependency-groups"].values() for name in group}
    assert {name for name in tools if not name.startswith("types-")} <= TOOLS


@pytest.mark.requirement("M1-R3")
def test_no_file_escapes_the_strict_checks() -> None:
    settings = tomllib.loads(read("pyproject.toml"))["tool"]
    ruff, mypy = settings["ruff"], settings["mypy"]
    assert not {"exclude", "extend-exclude", "include"} & {*ruff, *ruff["lint"]}
    assert ruff["lint"]["per-file-ignores"] == {"tests/**": ["S101"]}
    assert mypy["strict"] is True
    assert not {"exclude", "overrides", "ignore_errors"} & set(mypy)


@pytest.mark.requirement("M1-R4")
def test_each_question_has_its_own_section() -> None:
    found = sections(read("RESEARCH_REPORT.md"))
    for number, word in enumerate(QUESTIONS, 1):
        matching = [title for title in found if title.startswith(f"{number}. ")]
        assert len(matching) == 1, f"question {number} needs one section"
        assert word in matching[0].lower(), matching[0]
        assert len(found[matching[0]].split()) >= 40, f"question {number} is hardly answered"


@pytest.mark.requirement("M1-R5")
def test_the_main_part_is_short_and_comes_first() -> None:
    main, heading, details = read("RESEARCH_REPORT.md").partition("\n## Technical details")
    assert heading and details.strip(), "technical details come after the main part"
    assert len(main.split()) <= 2200
    assert all(f"\n## {number}. " in main for number in range(1, len(QUESTIONS) + 1)), (
        "the answers belong in the main part"
    )


@pytest.mark.requirement("M1-R6")
def test_numbers_in_tables_say_where_they_come_from() -> None:
    rows = [row for row in table_rows(read("RESEARCH_REPORT.md")) if re.search(QUANTITY, " | ".join(row))]
    assert len(rows) >= 5, "the report has hardly any numbers"
    for row in rows:
        labels = [label for label in LABELS if any(cell.startswith(label) for cell in row)]
        assert len(labels) == 1, f"no single label: {row}"
        assert labels == ["Our guess"] or "](https://" in " ".join(row), f"no link: {row}"


@pytest.mark.requirement("M1-R13")
@pytest.mark.parametrize("milestone", ["M0", "M1"])
def test_the_method_report_covers_each_milestone(milestone: str) -> None:
    found = [
        body for title, body in sections(read("METHOD_REPORT.md")).items() if title.startswith(milestone)
    ]
    assert len(found) == 1, f"{milestone} needs one section"
    rows = {row[0]: row[1:] for row in table_rows(found[0])}
    for name in (*CAUGHT_BY, "Slipped through", "Cost more than it helped"):
        assert name in rows, f"{milestone} says nothing about: {name}"
        assert rows[name] and all(rows[name]), f"{milestone} has an empty cell for: {name}"
    assert re.search(r"Opus \d", found[0]), "name the Claude model behind the milestone"


@pytest.mark.requirement("M1-R14")
@pytest.mark.parametrize("name", ["README.md", "CLAUDE.md"])
def test_the_front_pages_describe_the_new_project(name: str) -> None:
    text = read(name)
    targets = {target for target in re.findall(r"\]\(([^)#]+)", text) if "://" not in target}
    assert {"RESEARCH_REPORT.md", "METHOD_REPORT.md"} <= targets
    assert [target for target in targets if not (ROOT / target).exists()] == []
    assert "20% less" in text and "twice the users" in text, "the exact pass mark"
    assert not re.search(r"Evaluation & Benchmarking Sandbox|4-Phase Roadmap|project is restarting", text), (
        "this describes the old project"
    )
