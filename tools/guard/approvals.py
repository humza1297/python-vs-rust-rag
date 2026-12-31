"""Records of what the user accepted and what the review agents said.

They live in .git/approvals/, one small file per record. Only the record_* hooks write approvals,
from the user's own message or a reviewer's final reply. They never contain personal data.
"""

from __future__ import annotations

import hashlib
import json
import re
import secrets
import time
from pathlib import Path
from typing import Any

from tools.guard import milestones
from tools.guard.repo import branch, commit_of, git, git_folder, git_ok, is_clean

PR_REVIEWERS = {"code-reviewer": "PASS", "goal-drift-reviewer": "ALIGNED", "tester": "PASS"}
VERDICTS = {"test-reviewer": "PASS", **PR_REVIEWERS}
NUMBERS = [
    "zero",
    "one",
    "two",
    "three",
    "four",
    "five",
    "six",
    "seven",
    "eight",
    "nine",
    "ten",
    "eleven",
    "twelve",
    "thirteen",
    "fourteen",
    "fifteen",
    "sixteen",
    "seventeen",
    "eighteen",
    "nineteen",
    "twenty",
]
CONDITION = (
    r"\b(?:if|once|when|whenever|after|unless|until|before|provided|providing|assuming|should|would|will|"
    r"could|might|may|except|as long as|as soon as)\b"
)
NEGATION = r"\b(?:not|never|cannot|no longer|refuse|\w+n['\u2019]t|dont|cant|wont)\b"
MIN_EXPLANATION = 25
APPROVAL = r"\bI approve publishing PII[- ]?([0-9A-F]{6})\b"
# The only words that may come before an approval in its sentence.
LEAD_IN = {
    "yes",
    "yeah",
    "yep",
    "ok",
    "okay",
    "sure",
    "and",
    "also",
    "so",
    "then",
    "now",
    "please",
    "go",
    "ahead",
    "do",
    "it",
}
QUOTE = "[\"'`\u201c\u201d\u2018\u2019]"


def folder(root: Path) -> Path:
    return git_folder(root) / "approvals"


def _key(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def _load(root: Path, name: str) -> dict[str, Any]:
    try:
        data = json.loads((folder(root) / f"{name}.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _save(root: Path, name: str, data: dict[str, Any]) -> None:
    folder(root).mkdir(parents=True, exist_ok=True)
    (folder(root) / f"{name}.json").write_text(json.dumps(data), encoding="utf-8")


# --- What the user typed ---------------------------------------------------------------------


def own_words(message: str) -> str:
    """Leave out everything the user did not type: notifications, pasted blocks and quotes."""
    if re.search(r"\[SYSTEM NOTIFICATION|Another Claude session sent a message", message):
        return ""
    message = re.sub(r"<([a-zA-Z][\w-]*)\b[^>]*>.*?</\1\b[^>]*>", "\n", message, flags=re.S)
    message = re.split(r"<(?:task-notification|agent-message|pasted_content|system-reminder)\b", message)[0]
    return re.sub(r"^\s*>.*$", "", message, flags=re.M)


def _around(text: str, phrase: re.Match[str]) -> tuple[str, str]:
    """The rest of the sentence before and after the phrase."""
    start = max(text.rfind(mark, 0, phrase.start()) for mark in ".!?\n") + 1
    return text[start : phrase.start()], re.split(r"[.!?\n]", text[phrase.end() :])[0]


def _is_said(text: str, phrase: re.Match[str]) -> bool:
    """True if the user gives this approval. False if the sentence only talks about the phrase."""
    before, after = (re.sub(APPROVAL, " ", part, flags=re.I) for part in _around(text, phrase))
    if not set(re.findall(r"\w+", before.lower())) <= LEAD_IN:
        return False
    following = re.findall(r"\w+", after.lower())
    quoted = re.search(rf"{QUOTE}\s*$", before) and re.match(rf"\s*{QUOTE}", after)
    return set(following) <= LEAD_IN if quoted else following[:1] not in (["is"], ["means"], ["mean"])


def _stated(text: str, phrase: re.Match[str]) -> bool:
    """True if the phrase is a plain statement: no question, no condition, no negation."""
    before, after = _around(text, phrase)
    end = text[phrase.end() + len(after) :]
    clause, _, rest = after.partition(",")
    return not (
        (end and end[0] == "?")
        or re.search(f"{CONDITION}|{NEGATION}", before, re.I)
        or re.search(CONDITION, clause, re.I)
        or re.match(rf"\W*(?:(?:but|and|only|just)\W+)*{CONDITION}", rest, re.I)
    )


def record_message(root: Path, message: str) -> list[str]:
    """Record what the user approved in this message. Returns notes for Claude."""
    text = own_words(message)
    notes = []
    for found in re.finditer(rf"\baccept milestone (?:m?(\d+)|({'|'.join(NUMBERS)}))\b", text, re.I):
        number = int(found[1]) if found[1] else NUMBERS.index(found[2].lower())
        explained = len(re.findall(r"\w+", text)) - 3 >= MIN_EXPLANATION
        agreed = milestones.contract(milestones.read(root, number))
        if not _stated(text, found):
            notes.append(f"Milestone {number} was NOT recorded: the message is not a plain acceptance.")
        elif not explained:
            notes.append(
                f"Milestone {number} was NOT recorded: the user has not explained it in their own words."
            )
        elif not agreed:
            notes.append(f"Milestone {number} was NOT recorded: milestones/M{number}.md has no requirements.")
        else:
            _save(root, f"milestone-{number}", {"agreed": agreed, "at": time.time()})
            notes.append(f"Milestone {number} is recorded as accepted. Check that the explanation is right.")
    approvals = list(re.finditer(APPROVAL, text, re.I))
    if not approvals and re.search(r"\bI approve publishing\b", text, re.I):
        notes.append("Publishing was NOT approved: the message has no complete item ID.")
    for found in approvals:
        item, name = f"PII-{found[1].upper()}", branch(root)
        if _stated(text, found) and _is_said(text, found):
            record = {"base": commit_of(root, "refs/remotes/origin/main"), "at": time.time()}
            _save(root, f"publish-{_key(name)}-{item}", record)
            notes.append(f"Publishing {item} is approved for the pull request of {name}.")
        else:
            notes.append(f"{item} was NOT approved: the message is not a plain approval.")
    return notes


def is_accepted(root: Path, number: int, text: str) -> bool:
    agreed = milestones.contract(text)
    return bool(agreed) and _load(root, f"milestone-{number}").get("agreed") == agreed


# --- Personal data ---------------------------------------------------------------------------


def item_id(root: Path, value: str) -> str:
    """A short name for one piece of personal data. The random salt stops anyone guessing it back."""
    path = folder(root) / "salt"
    if not path.is_file():
        folder(root).mkdir(parents=True, exist_ok=True)
        try:
            with path.open("x", encoding="utf-8") as file:
                file.write(secrets.token_hex(32))
        except FileExistsError:
            pass
    salted = path.read_text(encoding="utf-8") + value.casefold()
    return "PII-" + hashlib.sha256(salted.encode()).hexdigest()[:6].upper()


def publish_record(root: Path, item: str, name: str) -> dict[str, Any]:
    return _load(root, f"publish-{_key(name)}-{item}")


def end_publish_record(root: Path, item: str, name: str) -> None:
    (folder(root) / f"publish-{_key(name)}-{item}.json").unlink(missing_ok=True)


# --- Review agents ---------------------------------------------------------------------------


def _state(root: Path, agent: str) -> str:
    """What this agent is looking at. Empty when a review of it could not count."""
    if agent == "test-reviewer":
        return milestones.fingerprint(root, milestones.current(branch(root)))
    return commit_of(root, "HEAD") if is_clean(root) else ""


def review_started(root: Path, agent: str, run: str) -> None:
    _save(root, f"started-{_key(agent + run)}", {"state": _state(root, agent), "at": time.time_ns()})


def review_finished(root: Path, agent: str, run: str, reply: str) -> None:
    lines = [line for line in reply.splitlines() if line.strip()] or [""]
    good = re.fullmatch(rf"\W*Verdict:\W*{VERDICTS[agent]}\W*", lines[-1], re.I) is not None
    start = _load(root, f"started-{_key(agent + run)}")
    state = _state(root, agent)
    passed = good and bool(state) and start.get("state") == state
    if passed and _load(root, f"review-{agent}").get("started", 0) > start["at"]:
        return  # A newer run has already spoken.
    _save(root, f"review-{agent}", {"passed": passed, "state": state, "started": start.get("at", 0)})


def tests_reviewed(root: Path, state: str) -> bool:
    record = _load(root, "review-test-reviewer")
    return record.get("passed") is True and record.get("state") == state


def missing_reviews(root: Path, commit: str) -> list[str]:
    """Review agents that have not passed this exact commit."""
    records = {agent: _load(root, f"review-{agent}") for agent in PR_REVIEWERS}
    return [a for a, r in records.items() if r.get("passed") is not True or r.get("state") != commit]


def pr_opened(root: Path, name: str) -> None:
    _save(root, f"pr-{_key(name)}", {"at": time.time()})


def has_pr(root: Path, name: str) -> bool:
    return bool(_load(root, f"pr-{_key(name)}"))


# --- Milestone 0 builds the guardrails, so they cannot apply to it yet -----------------------


def setup_merged(root: Path) -> bool:
    """True from the moment main contains the guardrails, even if main is later forgotten."""
    if _load(root, "m0-merged"):
        return True
    refs = ("refs/heads/main", "refs/remotes/origin/main")
    if any(git_ok(root, "cat-file", "-e", f"{ref}:.claude/hooks/gates.py") for ref in refs):
        _save(root, "m0-merged", {"at": time.time()})
        return True
    return False


def is_setup(root: Path) -> bool:
    return milestones.current(branch(root)) == 0 and not setup_merged(root)


def hooks_are_on(root: Path) -> bool:
    try:
        return git(root, "config", "--get", "core.hooksPath").strip() == ".githooks"
    except Exception:  # noqa: BLE001 - not set, or git is broken: either way they are not on.
        return False
