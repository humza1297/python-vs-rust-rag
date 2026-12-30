"""M0-R18 and M0-R20: the agents and skills exist and say what they must."""

from __future__ import annotations

import pytest

from tests.conftest import ROOT


def parts(path: str) -> tuple[dict[str, str], str]:
    """Split a file into its header fields and body."""
    _, header, body = (ROOT / path).read_text(encoding="utf-8").split("---\n", 2)
    fields = dict(line.split(": ", 1) for line in header.strip().splitlines())
    return fields, body


@pytest.mark.requirement("M0-R18")
@pytest.mark.parametrize(
    ("name", "topics"),
    [
        ("test-reviewer", ("requirement", "tests")),
        ("code-reviewer", ("security", "logic", "personal data")),
        ("goal-drift-reviewer", ("decisions.md", "claude.md", "milestone", "implicit")),
        ("tester", ("temporary copy", "edge case")),
        ("finding-judge", ("this project", "drop")),
    ],
)
def test_each_reviewer_is_its_own_agent(name: str, topics: tuple[str, ...]) -> None:
    fields, body = parts(f".claude/agents/{name}.md")
    assert fields["name"] == name and fields["description"]
    tools = {tool.strip() for tool in fields["tools"].split(",")}
    assert tools and not tools & {"Edit", "Write", "NotebookEdit", "Agent"}, "reviewers only report"
    text = body.lower()
    assert all(topic in text for topic in topics)
    assert "what this project handles" in text or name == "goal-drift-reviewer"
    assert "verdict: " + ("aligned" if name == "goal-drift-reviewer" else "pass") in text


@pytest.mark.requirement("M0-R20")
@pytest.mark.parametrize(
    ("name", "mentions"),
    [
        ("milestone-start", ("align-questions", "in-your-own-words", "test-reviewer", "accept milestone")),
        (
            "checkpoint-review",
            ("code-reviewer", "goal-drift-reviewer", "tester", "finding-judge", "parallel"),
        ),
    ],
)
def test_project_skills_cover_their_steps(name: str, mentions: tuple[str, ...]) -> None:
    fields, body = parts(f".claude/skills/{name}/SKILL.md")
    assert fields["name"] == name and fields["description"].startswith("Use when")
    assert all(mention in body.lower() for mention in mentions)
