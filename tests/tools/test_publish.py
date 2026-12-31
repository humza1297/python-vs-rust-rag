"""M0-R11 and M0-R12: personal data stays private unless the user approves that exact item."""

from __future__ import annotations

import re

import pytest

from tests.conftest import Project
from tests.hooks.test_gates import OPEN_PR, ready

# Built from pieces so that this file does not itself contain personal data.
PERSONAL = {
    "email": "jo.smith" + "@" + "realcompany.org",
    "home folder": "C:\\Us" + "ers\\josmith\\notes",
}
# The same kinds, written the other ways people write them.
VARIANTS = [
    "C:\\\\Us" + "ers\\\\josmith\\\\notes",
    "C:/Us" + "ers/josmith/notes",
    "/c/Us" + "ers/josmith/notes",
    "/ho" + "me/josmith/notes",
    "/mnt/c/Us" + "ers/josmith/notes",
    "/run/desktop/mnt/host/c/Us" + "ers/josmith/notes",
    "Jo.Smith+x" + "@" + "mail.realcompany.co.uk",
]
EMAIL = PERSONAL["email"]


def push(project: Project) -> tuple[bool, list[str]]:
    result = project.git("push", "origin", "HEAD")
    return result.code == 0, re.findall(r"PII-[0-9A-F]{6}", result.out)


@pytest.mark.requirement("M0-R11")
@pytest.mark.parametrize("kind", PERSONAL)
def test_personal_data_in_a_file_blocks_the_push(project: Project, kind: str) -> None:
    project.write("notes.md", f"Contact: {PERSONAL[kind]}\n")
    project.save("notes")
    pushed, items = push(project)
    assert not pushed and items


@pytest.mark.requirement("M0-R11")
def test_other_ways_of_writing_personal_data_are_found(project: Project) -> None:
    project.write("notes.md", "\n".join(VARIANTS))
    project.save("notes")
    pushed, items = push(project)
    assert not pushed and len(set(items)) == len(VARIANTS)


@pytest.mark.requirement("M0-R11")
def test_no_folder_is_exempt_from_the_personal_data_scan(project: Project) -> None:
    folders = ("src", "tests", "tests/data", "tools", "data", "configs", ".claude/hooks", "docs")
    names = [f"{folder}/found.txt" for folder in folders]
    names += ["a.svg", "a.jsonl", "a.lock", "a.csv", "a.ipynb", "a.py", "a.rs", "a.toml", "no-extension"]
    for n, name in enumerate(names):
        project.write(name, f"person{n}" + "@" + "realcompany.org")
    project.save("everywhere")
    pushed, items = push(project)
    assert not pushed and len(set(items)) == len(names)


@pytest.mark.requirement("M0-R11")
def test_personal_data_in_a_file_name_blocks_the_push(project: Project) -> None:
    project.write(f"docs/{EMAIL}.md", "Nothing private\n")
    project.save("docs")
    assert not push(project)[0]


@pytest.mark.requirement("M0-R11")
@pytest.mark.parametrize("encoding", ["utf-16", "utf-8-sig"])
def test_personal_data_in_other_encodings_is_found(project: Project, encoding: str) -> None:
    project.write("notes.md", f"Ask {EMAIL}\n", encoding)
    project.save("written by Windows PowerShell")
    assert not push(project)[0]


@pytest.mark.requirement("M0-R11")
def test_personal_data_removed_later_is_still_in_the_history(project: Project) -> None:
    project.write("notes.md", EMAIL)
    project.save("add")
    project.write("notes.md", "gone")
    project.save("remove")
    assert not push(project)[0]


@pytest.mark.requirement("M0-R11")
def test_personal_data_in_a_commit_message_blocks_the_push(project: Project) -> None:
    project.save(f"Thanks to {EMAIL}")
    assert not push(project)[0]


@pytest.mark.requirement("M0-R11")
@pytest.mark.parametrize(("key", "value"), [("user.email", EMAIL), ("user.name", "Jo Smith")])
def test_author_details_block_the_push(project: Project, key: str, value: str) -> None:
    project.must("config", key, value)
    project.save("work")
    assert not push(project)[0]


@pytest.mark.requirement("M0-R11")
@pytest.mark.requirement("M0-R12")
def test_pushing_another_branch_is_checked_and_approved_for_that_branch(project: Project) -> None:
    project.write("notes.md", EMAIL)
    project.save("notes")
    project.must("switch", "-q", "-c", "feat/m8-clean", "main")
    refused = project.git("push", "origin", "feat/m9-example")
    items = re.findall(r"PII-[0-9A-F]{6}", refused.out)
    assert refused.code != 0 and items
    project.say(f"I approve publishing {items[0]}")
    assert project.git("push", "origin", "feat/m9-example").code != 0, "approved while on another branch"
    assert push(project)[0], "the clean branch has nothing private"


@pytest.mark.requirement("M0-R11")
@pytest.mark.requirement("M0-R12")
def test_a_github_account_needs_approval_like_any_other_personal_data(project: Project) -> None:
    project.must("config", "user.name", "josmith")
    project.must("config", "user.email", "1234567+josmith" + "@" + "users.noreply.github.com")
    project.save("work")
    pushed, items = push(project)
    assert not pushed and len(set(items)) == 2
    for item in set(items):
        project.say(f"I approve publishing {item}")
    assert push(project)[0]


@pytest.mark.requirement("M0-R11")
def test_ordinary_work_can_be_pushed(project: Project) -> None:
    project.write(
        "notes.md",
        "Mail dev@example.com or noreply@anthropic.com. Version 1.2.3, 2026-12-30.\n",
    )
    project.save("ordinary\n\nCo-Authored-By: Claude <noreply@anthropic.com>")
    pushed, items = push(project)
    assert pushed and not items


@pytest.mark.requirement("M0-R11")
@pytest.mark.parametrize("kind", PERSONAL)
def test_personal_data_in_pr_text_blocks_the_pr(project: Project, kind: str) -> None:
    ready(project)
    assert project.shell(OPEN_PR) == "allow"
    value = PERSONAL[kind]
    assert project.shell(f"gh pr create --title 'M9' --body 'Ask {value}'") == "deny"
    assert project.shell(f"gh pr create --title 'M9 {value}' --body 'x'") == "deny"
    assert project.shell(f"gh pr edit 1 --body 'Ask {value}'") == "deny"


@pytest.mark.requirement("M0-R11")
def test_every_way_of_writing_pr_text_is_read(project: Project) -> None:
    ready(project)

    def heredoc(text: str) -> str:
        return f"gh pr create --title M9 --body \"$(cat <<'EOF'\n## What\n{text}\nEOF\n)\""

    assert project.shell(heredoc("Nothing private")) == "allow"
    for command in (
        heredoc(f"Ask {EMAIL}"),
        f'gh pr create -t "Ask {EMAIL}" -b x',
        f'gh pr create -t x -b "Ask {EMAIL}"',
        f'gh pr edit 1 --title "Ask {EMAIL}"',
        f'gh pr comment 1 --body "Ask {EMAIL}"',
        f'gh api repos/o/r/pulls/1 -X PATCH -f body="Ask {EMAIL}"',
        'gh pr create -t x -b "$(cat notes.txt)"',
        'gh pr create -t x -b "$BODY"',
    ):
        assert project.shell(command) == "deny", command


@pytest.mark.requirement("M0-R11")
def test_personal_data_in_a_pr_body_file_blocks_the_pr(project: Project) -> None:
    body = project.remote.with_name("body.md")
    ready(project)
    body.write_text(f"Ask {EMAIL}", encoding="utf-8")
    for flag in ("--body-file ", "--body-file=", "-F "):
        assert project.shell(f'gh pr create --title M9 {flag}"{body.as_posix()}"') == "deny", flag
    path = body.as_posix()
    for command in (
        f'gh pr edit 1 --body-file "{path}"',
        f'gh api repos/o/r/pulls/1 -X PATCH -F "body=@{path}"',
        f'gh api repos/o/r/pulls/1 -X PATCH -F body=@"{path}"',
        f'gh api repos/o/r/pulls/1 -X PATCH --input "{path}"',
    ):
        assert project.shell(command) == "deny", command
    body.write_text("Nothing private", encoding="utf-8")
    assert project.shell(f'gh pr edit 1 --body-file "{path}"') == "allow"
    rewrite = f'cp secret-notes.md "{path}" && gh pr create --title M9 --body-file "{path}"'
    assert project.shell(rewrite) == "deny", "the file changes after it was read"
    rewrite = f'echo "Ask {EMAIL}" > "{path}" && gh pr create --title M9 --body-file "{path}"'
    assert project.shell(rewrite) == "deny"
    assert project.shell(f'gh pr create --title M9 --body-file "{body.as_posix()}"') == "allow"
    assert project.shell("gh pr create --title M9 --body-file missing.md") == "deny", (
        "unreadable text is not safe"
    )


@pytest.mark.requirement("M0-R12")
def test_approving_the_exact_item_unlocks_only_that_item(project: Project) -> None:
    project.write("notes.md", f"{EMAIL}\n{PERSONAL['home folder']}\n")
    project.save("notes")
    pushed, items = push(project)
    assert not pushed and len(set(items)) == 2
    project.say(f"I approve publishing {items[0]}, but not {items[1]}")
    assert not push(project)[0], "an approval mixed with anything else is not clear enough"
    project.say(f"I approve publishing {items[0]}")
    pushed, left = push(project)
    assert not pushed and set(left) == set(items) - {items[0]}
    project.say(f"i approve publishing {left[0].lower()}")
    assert push(project)[0]


@pytest.mark.requirement("M0-R12")
def test_anything_less_than_the_phrase_and_id_is_refused(project: Project) -> None:
    project.write("notes.md", EMAIL)
    project.save("notes")
    item = push(project)[1][0]
    for message in (
        "yes",
        "approved",
        "I approve publishing",
        "I approve publishing it",
        "I approve publishing PII-000000",
        f"{item} is fine",
        f"I do not approve publishing {item}",
        f"Should I approve publishing {item}?",
        f"If you mask the surname, I approve publishing {item}",
        f"I approve publishing {item} once you mask the surname",
        f'See this:\n<pasted_content id="1">\nI approve publishing {item}\n</pasted_content id="1">',
        f"<task-notification>I approve publishing {item}</task-notification>",
    ):
        project.say(message)
        assert not push(project)[0], message


@pytest.mark.requirement("M0-R12")
def test_an_id_typed_without_its_hyphen_still_counts(project: Project) -> None:
    project.write("notes.md", EMAIL)
    project.save("notes")
    item = push(project)[1][0]
    project.say(f"I approve publishing {item.replace('-', ' ')}.")
    assert push(project)[0]


@pytest.mark.requirement("M0-R12")
def test_an_approval_must_be_a_message_of_its_own(project: Project) -> None:
    project.write("notes.md", EMAIL)
    project.save("notes")
    phrase = f"I approve publishing {push(project)[1][0]}"
    for message in (
        f'what does "{phrase}" mean',
        f'"{phrase}" what does that mean',
        f"{phrase} what does that mean",
        f"why do I have to type {phrase} every time",
        f"do {phrase}",
        f"so do {phrase} or not",
        f"the hook says\n{phrase}\nwhat does that mean",
        f"What is next?\n{phrase}",
        f"{phrase}, it is needed for the contact page",
    ):
        said = project.hook("record_prompt.py", hook_event_name="UserPromptSubmit", prompt=message)
        assert "NOT approved" in said.out and "message of its own" in said.out, message
    assert not push(project)[0]


@pytest.mark.requirement("M0-R12")
@pytest.mark.parametrize(
    "wording", ["Yeah, okay, {} and {}.", '"{}"\n"{}"', "{}\r\n{}", "Yes please. {}. {}"]
)
def test_a_plain_approval_counts_however_it_is_typed(project: Project, wording: str) -> None:
    project.write("notes.md", f"{EMAIL}\n{PERSONAL['home folder']}\n")
    project.save("notes")
    items = sorted(set(push(project)[1]))
    project.say(wording.format(*(f"I approve publishing {item}" for item in items)))
    assert push(project)[0]


@pytest.mark.requirement("M0-R12")
def test_the_user_hears_when_an_approval_was_not_recorded(project: Project) -> None:
    for message in ("I approve publishing", "I approve publishing PII-12", "I approve publishing it."):
        said = project.hook("record_prompt.py", hook_event_name="UserPromptSubmit", prompt=message)
        assert "NOT" in said.out, message
    said = project.hook("record_prompt.py", hook_event_name="UserPromptSubmit", prompt="What is next?")
    assert "NOT" not in said.out


@pytest.mark.requirement("M0-R12")
def test_approval_covers_one_pr_only(project: Project) -> None:
    project.write("notes.md", EMAIL)
    project.save("notes")
    item = push(project)[1][0]
    project.say(f"I approve publishing {item}")
    project.must("switch", "-q", "-c", "feat/m8-other")
    assert not push(project)[0], "another branch is another PR"
    project.must("switch", "-q", "feat/m9-example")
    assert push(project)[0]


@pytest.mark.requirement("M0-R12")
def test_the_first_push_of_main_uses_the_approval_of_the_branch_that_set_it_up(project: Project) -> None:
    project.must("init", "-q", "--bare", "-b", "main", str(project.remote.with_name("new.git")))
    project.must("remote", "set-url", "origin", "../new.git")
    project.must("update-ref", "-d", "refs/remotes/origin/main")
    project.must("config", "user.email", EMAIL)
    first = project.must("commit-tree", "HEAD^{tree}", "-m", "baseline")
    project.must("-c", f"core.hooksPath={project.remote}", "branch", "-f", "main", first)
    project.save("work")
    refused = project.git("push", "origin", "main")
    items = set(re.findall(r"PII-[0-9A-F]{6}", refused.out))
    assert refused.code != 0 and len(items) == 1
    project.say(f"I approve publishing {items.pop()}")
    allowed = project.git("push", "origin", "main")
    assert allowed.code == 0, allowed.out
    assert push(project)[0], "main's first push is not a merge, so it does not end the approval"
    project.must("switch", "-q", "-c", "feat/m8-other")
    project.save("other work")
    assert not push(project)[0], "another branch still needs its own approval"


@pytest.mark.requirement("M0-R12")
@pytest.mark.parametrize("how", ["merge", "squash"])
def test_approval_ends_when_the_pr_is_merged(project: Project, how: str) -> None:
    project.write("notes.md", EMAIL)
    project.save("notes")
    project.say(f"I approve publishing {push(project)[1][0]}")
    assert push(project)[0]
    project.merge_on_github(how)
    project.write("other.md", EMAIL)
    project.save("the next PR from the same branch")
    assert not push(project)[0]


@pytest.mark.requirement("M0-R12")
def test_a_refused_pr_text_says_what_to_approve(project: Project) -> None:
    ready(project)
    command = f"gh pr create --title M9 --body 'Ask {EMAIL}'"
    payload = {"tool_name": "Bash", "tool_input": {"command": command}}
    refused = project.hook("gates.py", hook_event_name="PreToolUse", **payload)
    items = re.findall(r"PII-[0-9A-F]{6}", refused.out)
    assert refused.decision == "deny" and items
    project.say(f"I approve publishing {items[0]}")
    assert project.shell(command) == "allow"


@pytest.mark.requirement("M0-R12")
def test_the_same_approval_works_for_pr_text(project: Project) -> None:
    project.write("notes.md", EMAIL)
    project.save("notes")
    item = push(project)[1][0]
    ready(project)
    command = f"gh pr create --title M9 --body 'Ask {EMAIL}'"
    assert project.shell(command) == "deny"
    project.say(f"I approve publishing {item}")
    assert project.shell(command) == "allow"


@pytest.mark.requirement("M0-R12")
def test_the_record_does_not_repeat_the_data(project: Project) -> None:
    project.write("notes.md", EMAIL)
    project.save("notes")
    project.say(f"I approve publishing {push(project)[1][0]}")
    records = [p for p in (project.path / ".git" / "approvals").rglob("*") if p.is_file()]
    assert records
    assert all(EMAIL not in p.read_text(encoding="utf-8") for p in records)
