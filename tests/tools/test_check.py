"""The shared check command: requirements, labels, secrets, addresses, keys, Python, Rust and locks."""

from __future__ import annotations

import json
import re
import sys

import pytest

from tests.conftest import DECISIONS, MILESTONE, ROOT, TEST_FILE, Project

# Built from pieces so that this file does not itself contain a secret.
FAKE_KEYS = {
    "github": "ghp_" + "a1B2c3D4e5F6g7H8i9J0k1L2m3N4o5P6q7R8",
    "hugging face": "hf_" + "aBqDzFgHkJmLxNoPwQrStUvWyXcZeRtYuI",
    "private key": "-----BEGIN "
    + "RSA PRIVATE KEY-----\n"
    + "MIIEpAIBAAKCAQEA7x9Qk2" * 6
    + "\n-----END "
    + "RSA PRIVATE KEY-----",
}
WEB = "http:" + "//"


def with_unlocked_package(settings: str) -> str:
    """The settings with one more dependency, whatever is listed already."""
    start = "\ndependencies = ["
    assert settings.count(start) == 1, "the settings no longer have one list of dependencies"
    return settings.replace(start, start + '"rich>=13", ')


# --- M0-R5: every requirement is proved ------------------------------------------------------


@pytest.mark.requirement("M0-R5")
def test_requirements_need_a_test_or_a_written_check(project: Project) -> None:
    good = project.check("requirements")
    assert good.code == 0, good.out
    both = "Test for the page. Manual for the charts: open the page and see both"
    unproved = ["Test", "", "Manual", "Manual: todo", "Trust me", both]
    rows = "".join(f"| M9-R{n} | New thing | {proof} |\n" for n, proof in enumerate(unproved, 3))
    proved = "| M9-R20 | New thing | Manual: open the page and see both charts |\n"
    project.write("milestones/M9.md", MILESTONE + rows + proved)
    result = project.check("requirements")
    assert result.code != 0
    assert set(re.findall(r"M9-R\d+", result.out)) == {f"M9-R{n}" for n in range(3, 9)}


@pytest.mark.requirement("M0-R5")
def test_a_mention_is_not_a_test(project: Project) -> None:
    project.write("tests/test_example.py", '"""Covers M9-R1."""\n\n# requirement("M9-R1")\nX = "M9-R1"\n')
    assert project.check("requirements").code != 0
    never_run = TEST_FILE.replace("def test_adding", "def adding")
    project.write("tests/test_example.py", never_run)
    assert project.check("requirements").code != 0, "pytest does not run this function"
    (project.path / "tests" / "test_example.py").unlink()
    project.write("tests/example.py", TEST_FILE)
    assert project.check("requirements").code != 0, "pytest does not read this file"


@pytest.mark.requirement("M0-R5")
def test_requirements_not_accepted_yet_can_wait(project: Project) -> None:
    draft = MILESTONE.replace("M9", "M10").replace("Accepted", "Waiting for the user's acceptance")
    project.write("milestones/M10.md", draft)
    assert project.check("requirements").code == 0
    project.write("milestones/M10.md", draft + "| M10-R3 | Forgotten | Test |\n")
    project.write("tests/test_ten.py", TEST_FILE.replace("M9", "M10"))
    started = project.check("requirements")
    assert started.code != 0 and "M10-R3" in started.out, "tests exist, so the wait is over"


# --- M0-R23: decision labels -----------------------------------------------------------------


@pytest.mark.requirement("M0-R23")
def test_decisions_are_labelled(project: Project) -> None:
    def table(labels: list[str], first: int) -> str:
        return "".join(f"| D-{n:03d} | 2026-01-02 | A | B | {x} |\n" for n, x in enumerate(labels, first))

    good = table(
        ["User | Explicit | Accepted", "Model | Implicit | Not confirmed", "Model | Explicit | Accepted"], 2
    )
    project.write("decisions.md", DECISIONS + good)
    passed = project.check("decisions")
    assert passed.code == 0, passed.out
    bad = [
        "Claude + user | Explicit | Accepted",
        "User |  | Accepted",
        " | Explicit | Accepted",
        "User | Implicit | Accepted",
        "Accepted",
    ]
    project.write("decisions.md", DECISIONS + good + table(bad, 10))
    result = project.check("decisions")
    assert result.code != 0
    assert set(re.findall(r"D-\d+", result.out)) == {f"D-{n:03d}" for n in range(10, 15)}


# --- M0-R8: secrets --------------------------------------------------------------------------


@pytest.mark.requirement("M0-R8")
@pytest.mark.parametrize("kind", FAKE_KEYS)
def test_a_secret_cannot_be_committed(project: Project, kind: str) -> None:
    refused = project.commit("notes.md", f"key = '{FAKE_KEYS[kind]}'\n")
    assert refused.code != 0 and "secret" in refused.out.lower()
    assert FAKE_KEYS[kind] not in refused.out, "the secret must not be repeated in the output"
    assert project.commit("notes.md", "key = 'stored in the credential manager'\n").code == 0


@pytest.mark.requirement("M0-R8")
def test_a_secret_cannot_be_pushed_even_if_deleted_later(project: Project) -> None:
    project.write("notes.md", FAKE_KEYS["github"])
    project.save("oops")
    project.write("notes.md", "clean\n")
    project.save("removed")
    refused = project.git("push", "origin", "HEAD")
    assert refused.code != 0 and "secret" in refused.out.lower()


@pytest.mark.requirement("M0-R8")
def test_a_secret_added_while_merging_is_found(project: Project) -> None:
    project.merge_with_conflict(f"key = '{FAKE_KEYS['github']}'\n")
    refused = project.git("push", "origin", "HEAD")
    assert refused.code != 0 and "secret" in refused.out.lower()


@pytest.mark.requirement("M0-R8")
def test_a_secret_in_another_encoding_is_found(project: Project) -> None:
    project.write("notes.txt", f"key = '{FAKE_KEYS['github']}'\n", "utf-16")
    project.must("add", "-A")
    commit = project.git("commit", "-m", "x")
    assert commit.code != 0 and "secret" in commit.out.lower()
    project.save("written by Windows PowerShell")
    refused = project.git("push", "origin", "HEAD")
    assert refused.code != 0 and "secret" in refused.out.lower()


@pytest.mark.requirement("M0-R8")
def test_pushing_another_branch_or_a_tag_is_checked_too(project: Project) -> None:
    project.write("notes.md", FAKE_KEYS["github"])
    project.save("oops")
    project.must("tag", "v1")
    project.must("switch", "-q", "-c", "feat/m8-clean", "main")
    for target in ("feat/m9-example", "v1", "feat/m9-example:other", "--all", "--tags"):
        refused = project.git("push", "origin", target)
        assert refused.code != 0 and "secret" in refused.out.lower(), target
    clean = project.git("push", "origin", "feat/m8-clean")
    assert clean.code == 0, "only what is pushed matters: " + clean.out


@pytest.mark.requirement("M0-R8")
def test_a_secret_cannot_be_approved(project: Project) -> None:
    project.write("notes.md", FAKE_KEYS["github"])
    project.save("oops")
    first = project.git("push", "origin", "HEAD")
    assert "I approve publishing" not in first.out
    project.say(f"I approve publishing {FAKE_KEYS['github']}")
    assert project.git("push", "origin", "HEAD").code != 0


@pytest.mark.requirement("M0-R8")
def test_no_folder_is_exempt_from_the_secret_scan(project: Project) -> None:
    folders = ("src", "tests", "tests/data", "tools", "data", "configs", ".claude/hooks", "docs")
    for folder in folders:
        project.write(f"{folder}/found.txt", FAKE_KEYS["github"])
    project.must("add", "-A")
    result = project.check("secrets")
    out = result.out.replace("\\", "/")
    assert result.code != 0 and [f for f in folders if f"{f}/found.txt" not in out] == []


@pytest.mark.requirement("M0-R8")
def test_github_finds_secrets_that_are_already_committed(project: Project) -> None:
    project.write("notes.md", "clean\n")
    project.save("clean")
    clean = project.check("secrets", ci=True)
    assert clean.code == 0, clean.out
    project.write("notes.md", FAKE_KEYS["github"])
    project.save("oops")
    assert project.check("secrets", ci=True).code != 0
    assert project.check("secrets").code != 0, "nothing is staged, but the file still holds the key"
    project.write("notes.md", "clean again\n")
    project.save("removed")
    assert project.check("secrets", ci=True).code != 0, "it is still in the branch's history"


@pytest.mark.requirement("M0-R8")
def test_no_kind_of_file_is_exempt_from_the_secret_scan(project: Project) -> None:
    settings = project.path / ".gitleaks.toml"
    kept = settings.read_text(encoding="utf-8") if settings.exists() else ""
    names = ("docs/chart.svg", "results/run.json")
    for name in names:
        project.write(name, FAKE_KEYS["github"])
        project.must("add", "-f", name)
    project.write(".gitleaks.toml", f"{kept}\n# {FAKE_KEYS['github']}\n")
    project.must("add", "-A")
    out = project.git("commit", "-m", "x").out.replace("\\", "/")
    assert [name for name in (*names, ".gitleaks.toml") if name not in out] == []
    for name in (*names, ".gitleaks.toml"):
        project.must("switch", "-q", "-f", "--detach", "main")
        project.write(name, (kept if name == ".gitleaks.toml" else "") + f"\n# {FAKE_KEYS['github']}\n")
        project.must("add", "-f", name)
        project.save("one file")
        refused = project.git("push", "origin", "HEAD:refs/heads/one-file")
        assert refused.code != 0 and "secret" in refused.out.lower(), name


def notebook(*cells: str) -> str:
    """A Colab notebook as it is saved on disk, where every quote inside a cell is escaped."""
    made = [
        {"cell_type": "code", "metadata": {}, "outputs": [], "source": cell.splitlines(keepends=True)}
        for cell in cells
    ]
    return json.dumps({"cells": made, "metadata": {}, "nbformat": 4, "nbformat_minor": 5}, indent=1)


@pytest.mark.requirement("M0-R8")
def test_a_secret_in_a_notebook_is_found_everywhere(project: Project) -> None:
    text = notebook(f'login("{FAKE_KEYS["hugging face"]}")\n')
    commit = project.commit("colab.ipynb", text)
    assert commit.code != 0 and "secret in colab.ipynb" in commit.out
    project.save("committed without the hook")
    refused = project.git("push", "origin", "HEAD")
    assert refused.code != 0 and "secret in colab.ipynb" in refused.out
    project.must("rm", "-q", "colab.ipynb")
    project.save("removed")
    assert "secret in colab.ipynb" in project.check("secrets", ci=True).out


@pytest.mark.requirement("M0-R8")
def test_marking_a_secret_as_allowed_does_not_help(project: Project) -> None:
    line = f"key = '{FAKE_KEYS['github']}'"
    assert project.commit("notes.md", f"{line}  # gitleaks:allow\n").code != 0
    project.write("notes.md", "clean\n")
    project.write(".gitleaksignore", "notes.md:github-pat:1\n")
    project.must("add", "-A")
    assert project.git("commit", "-m", "x").code != 0, "the ignore file itself is refused"
    project.write("notes.md", f"{line}  # gitleaks:allow\n")
    project.save("committed without the hook")
    commit = project.must("rev-parse", "HEAD")
    project.write(".gitleaksignore", f"{commit}:notes.md:github-pat:1\nnotes.md:github-pat:1\n")
    project.save("and listed as ignored")
    refused = project.git("push", "origin", "HEAD")
    assert refused.code != 0 and "secret" in refused.out.lower()


@pytest.mark.requirement("M0-R8")
def test_secrets_in_messages_and_pr_text_are_blocked(project: Project) -> None:
    from tests.hooks.test_gates import ready

    ready(project)
    command = f"gh pr create --title M9 --body 'key {FAKE_KEYS['github']}'"
    assert project.shell(command) == "deny"
    commit = project.git("commit", "--allow-empty", "-m", f"use {FAKE_KEYS['github']}")
    assert commit.code != 0 and "secret" in commit.out.lower()
    project.save(f"use {FAKE_KEYS['github']}")
    refused = project.git("push", "origin", "HEAD")
    assert refused.code != 0 and "secret" in refused.out.lower()


@pytest.mark.requirement("M0-R8")
@pytest.mark.requirement("M0-R13")
def test_the_staged_version_is_what_gets_checked(project: Project) -> None:
    from tests.hooks.test_gates import ACCEPT

    project.say(ACCEPT)
    project.review("test-reviewer")
    for name, bad, good in (
        ("notes.md", FAKE_KEYS["github"], "clean\n"),
        ("tools/sample.py", BAD_PYTHON["types"], "X = 1\n"),
    ):
        project.write(name, bad)
        project.must("add", name)
        project.write(name, good)
        assert project.git("commit", "-m", "x").code != 0, name
        project.must("add", name)
        clean = project.git("commit", "-m", "x")
        assert clean.code == 0, clean.out


# --- M0-R9: keys come from encrypted storage -------------------------------------------------


PLAIN_KEYS = [
    'from pathlib import Path\nK = Path("hf_token.txt").read_text()',
    'API_KEY = open("key.txt").read()',
    'from os import environ\nK = environ["HF_TOKEN"]',
    'import os\nK = os.getenv("OPENAI_API_KEY")',
    'import os\nK = os.environ["HF_TOKEN"]',
    'import os\nK = os.environ.get("DB_PASSWORD", "")',
    "from os import getenv\nK = getenv('CLIENT_SECRET')",
    "from dotenv import load_dotenv\nload_dotenv()",
]


@pytest.mark.requirement("M0-R9")
def test_reading_keys_any_other_way_fails(project: Project) -> None:
    good = 'import os\nfrom tools.keystore import get_key\nK = get_key("HF")\nP = os.getenv("PORT")\n'
    good += 'T = open("corpus.txt").read()\n'
    project.write("app/good.py", good)
    passed = project.check("keys")
    assert passed.code == 0, passed.out
    for n, line in enumerate(PLAIN_KEYS):
        project.write(f"app/bad{n}.py", line + "\n")
    result = project.check("keys")
    assert result.code != 0 and "good.py" not in result.out
    assert set(re.findall(r"bad\d", result.out)) == {f"bad{n}" for n in range(len(PLAIN_KEYS))}


@pytest.mark.requirement("M0-R9")
def test_keys_in_notebooks_fail(project: Project) -> None:
    colab = [
        "!pip install x\n%matplotlib inline\nfiles = !ls\nprint(files)\n",
        "%%bash\nif true; then ls; fi\n",
    ]
    project.write("app/good.ipynb", notebook(*colab, 'import os\nP = os.getenv("PORT")\n'))
    more = "%%time\nimport os\nP = os.getenv('PORT')\n"
    split = "!pip install -q x \\\n    y z\nok = (\n    1\n    != 2\n)\n"
    project.write("app/good2.ipynb", notebook(more, split))
    passed = project.check("keys")
    assert passed.code == 0, passed.out
    bad = [
        'import os\nK = os.getenv("HF_TOKEN")\n',
        '!ls\nconnect(api_key="abcdef")\n',
        "%env HF_TOKEN=abcdef\n",
        "%%bash\nexport HF_TOKEN=abcdef\n",
        "%%time\nimport os\nK = os.getenv('HF_TOKEN')\n",
        "%%capture\nimport os\nK = os.environ['HF_TOKEN']\n",
        "%env HF_TOKEN abcdef\n",
    ]
    for n, cell in enumerate(bad):
        project.write(f"app/bad{n}.ipynb", notebook("x = 1\n", cell))
    result = project.check("keys")
    assert set(re.findall(r"bad\d", result.out)) == {f"bad{n}" for n in range(len(bad))}
    assert "good" not in result.out


@pytest.mark.requirement("M0-R9")
def test_tokenizer_settings_are_not_keys(project: Project) -> None:
    project.write(
        "app/a.py",
        'PAD_TOKEN = "[PAD]"\nt.eos_token = "</s>"\nload(unk_token="[UNK]")\nD = {"sep_token": "x"}\n',
    )
    project.write("app/a.json", '{"pad_token": "[PAD]", "mask_token": "[MASK]"}\n')
    project.write("app/a.yaml", "bos_token: <s>\ncls_token: x\nmax_token: 512\n")
    project.write("app/a.Dockerfile", "ENV MAX_TOKEN 5\n")
    passed = project.check("keys")
    assert passed.code == 0, passed.out
    project.write("app/b.yaml", "pad_token: x\nhf_token: abcdef\n")
    assert "b.yaml:2" in project.check("keys").out


@pytest.mark.requirement("M0-R9")
def test_keys_in_other_languages_and_settings_fail(project: Project) -> None:
    project.write("app/good.yaml", "token: ${{ secrets.HF_TOKEN }}\napi_key:\nmax_tokens: 256\n")
    project.write("app/good.rs", 'let p = std::env::var("PORT");\n')
    passed = project.check("keys")
    assert passed.code == 0, passed.out
    project.write("app/bad1.rs", 'let k = std::env::var("API_KEY");\n')
    project.write("app/bad2.yaml", "api_key: abcdef\n")
    project.write("app/bad3.Dockerfile", "ENV HF_TOKEN=abcdef\n")
    project.write("app/spaced.Dockerfile", "ENV HF_TOKEN abcdef\n")
    project.write("app/bad4.py", 'connect(api_key="abcdef")\n')
    project.write("app/bad5.json", '{"client_secret": "abcdef"}\n')
    project.write("app/bad6.toml", 'password = "abcdef"\n')
    project.write("app/bad7.sh", "export HF_TOKEN=abcdef\n")
    project.write("app/bad8.ps1", '$env:HF_TOKEN = "abcdef"\n')
    project.write("app/bad9.yaml", "environment:\n  - HF_TOKEN=abcdef\n")
    project.write("app/bad0.rs", 'use std::env;\nlet k = env::var("API_KEY");\n')
    result = project.check("keys")
    assert set(re.findall(r"bad\d", result.out)) == {f"bad{n}" for n in range(10)}
    assert "spaced.Dockerfile" in result.out


@pytest.mark.requirement("M0-R9")
@pytest.mark.requirement("M0-R10")
def test_keys_and_addresses_are_checked_wherever_new_code_is(project: Project) -> None:
    folders = ("src", "src/rag_app", "scripts", "tools", "tests", ".claude/hooks")
    for folder in folders:
        text = f'import os\nK = os.getenv("API_KEY")\nU = "{WEB}api.example.com"\n'
        project.write(f"{folder}/fresh.py", text)
    for name in ("keys", "addresses"):
        found = project.check(name).out.replace("\\", "/")
        assert [f for f in folders if f"{f}/fresh.py" not in found] == [], name


@pytest.mark.requirement("M0-R9")
def test_env_files_cannot_be_committed(project: Project) -> None:
    for name in (".env", "config/.env.local"):
        project.write(name, "PORT=1\n")
        project.must("add", "-f", name)
        assert project.check("keys").code != 0, name
        project.must("rm", "-q", "--cached", name)


@pytest.mark.requirement("M0-R9")
def test_keystore_reads_only_the_encrypted_stores(monkeypatch: pytest.MonkeyPatch) -> None:
    import keyring

    from tools import keystore

    stored = {("rag-sandbox", "HF"): "from-the-credential-manager"}
    monkeypatch.setattr(keyring, "get_password", lambda service, name: stored.get((service, name)))
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    monkeypatch.setenv("HF", "from-a-plain-variable")
    assert keystore.get_key("HF") == "from-the-credential-manager"
    monkeypatch.setenv("OTHER", "from-a-plain-variable")
    with pytest.raises(LookupError, match="OTHER"):
        keystore.get_key("OTHER")
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    assert keystore.get_key("OTHER") == "from-a-plain-variable"


@pytest.mark.requirement("M0-R9")
@pytest.mark.skipif(sys.platform != "win32", reason="Windows Credential Manager only exists on Windows")
def test_windows_uses_the_credential_manager() -> None:
    import keyring

    assert "Windows" in type(keyring.get_keyring()).__module__ + type(keyring.get_keyring()).__name__


# --- M0-R10: encrypted connections -----------------------------------------------------------


@pytest.mark.requirement("M0-R10")
def test_only_encrypted_addresses_leave_the_machine(project: Project) -> None:
    bad = [
        "api.example.com/v1",
        "8.8.8.8/",
        "192.168.1.5/",
        "10.0.0.5/",
    ]
    good = ["localhost:11434", "127.0.0.1:8000", "ollama:11434", "0.0.0.0:8000", "host.docker.internal:11434"]
    kinds = ("py", "yaml", "yml", "rs", "toml", "json", "sh", "ps1", "Dockerfile")
    for kind in kinds:
        project.write(
            f"app/good.{kind}", "\n".join([f'U: "{WEB}{x}"' for x in good] + ["https://a.example.com"])
        )
    passed = project.check("addresses")
    assert passed.code == 0, passed.out
    for kind in kinds:
        for n, address in enumerate([*(WEB + x for x in bad), "HTTP:" + "//api.example.com"]):
            project.write(f"app/bad{n}.{kind}", f'U: "{address}"\n')
    project.write("app/variable.py", f'URL = f"{WEB}{{host}}/v1"\n')
    project.write(".githooks/no-extension", f"#!/bin/sh\ncurl {WEB}api.example.com\n")
    project.write("app/mixed.yaml", f"urls: {WEB}localhost:1 {WEB}api.example.com\n")
    project.write("app/Dockerfile", f"RUN curl {WEB}api.example.com\n")
    result = project.check("addresses")
    assert re.search(r"app.Dockerfile", result.out) and "mixed.yaml" in result.out
    assert "no-extension" in result.out and "variable.py" in result.out
    assert result.code != 0 and "good." not in result.out
    assert {f"bad{n}.{k}" for n in range(5) for k in kinds} == set(re.findall(r"bad\d\.\w+", result.out))


# --- M0-R13: Python checks -------------------------------------------------------------------

BAD_PYTHON = {
    "format": "x = [1,2]\n",
    "lint": "import os\n",
    "types": 'def half(n: int) -> int:\n    return "x"\n',
    "untyped": "def half(n):  # noqa: ANN001, ANN201\n    return n\n",
}


@pytest.mark.requirement("M0-R13")
@pytest.mark.parametrize("kind", BAD_PYTHON)
def test_bad_python_is_reported_on_edit(project: Project, kind: str) -> None:
    def after_edit(text: str) -> str:
        path = project.write("tools/sample.py", text)
        payload = {"tool_name": "Write", "tool_input": {"file_path": str(path)}}
        result = project.hook("check_edit.py", hook_event_name="PostToolUse", **payload)
        assert result.code == 0, result.out
        return str(json.loads(result.out).get("decision", "")) if result.out.strip() else ""

    assert after_edit(BAD_PYTHON[kind]) == "block"
    assert after_edit("def half(n: int) -> int:\n    return n // 2\n") == ""


@pytest.mark.requirement("M0-R13")
@pytest.mark.parametrize("kind", BAD_PYTHON)
def test_bad_python_cannot_be_committed(project: Project, kind: str) -> None:
    from tests.hooks.test_gates import ACCEPT

    project.say(ACCEPT)
    project.review("test-reviewer")
    assert project.commit("tools/sample.py", BAD_PYTHON[kind]).code != 0
    good = project.commit("tools/sample.py", "def half(n: int) -> int:\n    return n // 2\n")
    assert good.code == 0, good.out


@pytest.mark.requirement("M0-R13")
def test_new_code_is_checked_wherever_it_is(project: Project) -> None:
    for name in (
        "app/main.py",
        "src/new.py",
        "src/rag_app/new.py",
        ".claude/hooks/new.py",
        "scripts/new.py",
        "tests/test_new.py",
    ):
        path = project.write(name, BAD_PYTHON["types"])
        assert project.check("types").code != 0, name
        project.write(name, BAD_PYTHON["lint"])
        assert project.check("lint").code != 0, name
        project.write(name, BAD_PYTHON["format"])
        assert project.check("format").code != 0, name
        path.unlink()


@pytest.mark.requirement("M0-R13")
def test_failing_tests_cannot_be_committed(project: Project) -> None:
    from tests.hooks.test_gates import ACCEPT

    project.say(ACCEPT)
    assert project.commit("tests/test_example.py", TEST_FILE.replace("== 2", "== 3")).code != 0


# --- M0-R14: Rust checks ---------------------------------------------------------------------

CARGO = '[package]\nname = "sample"\nversion = "0.1.0"\nedition = "2021"\n'
GOOD_RUST = "//! Sample.\n\n/// Halves a number.\npub fn half(n: u32) -> u32 {\n    n / 2\n}\n"
BAD_RUST = {
    "format": GOOD_RUST.replace("    n / 2", "n/2"),
    "lint": GOOD_RUST.replace("    n / 2", "    let r = n / 2;\n    return r;"),
    "unsafe": GOOD_RUST.replace("    n / 2", "    unsafe { *std::ptr::addr_of!(n) / 2 }"),
    "unsafe, switched off": "#![allow(unsafe_code)]\n"
    + GOOD_RUST.replace("    n / 2", "    unsafe { *std::ptr::addr_of!(n) / 2 }"),
    "types": GOOD_RUST.replace("    n / 2", '    "x"'),
}


@pytest.mark.requirement("M0-R14")
@pytest.mark.parametrize("kind", BAD_RUST)
def test_bad_rust_fails(project: Project, kind: str) -> None:
    project.write("crate/Cargo.toml", CARGO)
    project.write("crate/src/lib.rs", BAD_RUST[kind])
    assert project.check("rust").code != 0


@pytest.mark.requirement("M0-R14")
def test_good_rust_passes_and_no_rust_is_fine(project: Project) -> None:
    assert project.check("rust").code == 0
    project.write("crate/Cargo.toml", CARGO)
    project.write("crate/src/lib.rs", GOOD_RUST)
    result = project.check("rust")
    assert result.code == 0, result.out
    loose = project.write("loose/x.rs", GOOD_RUST)
    assert project.check("rust").code != 0, "a loose file beside a good crate"
    loose.unlink()
    project.write("other/Cargo.toml", CARGO)
    project.write("other/src/lib.rs", BAD_RUST["lint"])
    assert project.check("rust").code != 0, "a second crate"


@pytest.mark.requirement("M0-R14")
def test_rust_tests_are_checked_too(project: Project) -> None:
    project.write("crate/Cargo.toml", CARGO)
    project.write("crate/src/lib.rs", GOOD_RUST)
    body = "    let n = 4_u32;\n    assert_eq!(unsafe { *std::ptr::addr_of!(n) }, 4);\n"
    project.write("crate/tests/a.rs", f"//! Tests.\n\n#[test]\nfn reads() {{\n{body}}}\n")
    assert project.check("rust").code != 0


@pytest.mark.requirement("M0-R14")
def test_rust_that_no_project_file_covers_fails(project: Project) -> None:
    project.write("crate/src/lib.rs", GOOD_RUST)
    assert project.check("rust").code != 0


# --- M0-R16: locked versions -----------------------------------------------------------------


@pytest.mark.requirement("M0-R16")
def test_versions_must_be_locked(project: Project) -> None:
    result = project.check("lock")
    assert result.code == 0, result.out
    settings = (project.path / "pyproject.toml").read_text(encoding="utf-8")
    project.write("pyproject.toml", with_unlocked_package(settings))
    assert project.check("lock").code != 0, "a new package that is not locked"
    project.write("pyproject.toml", settings)
    (project.path / "uv.lock").unlink()
    assert project.check("lock").code != 0


# --- The command itself ----------------------------------------------------------------------


@pytest.mark.requirement("M0-R13")
def test_unknown_or_broken_checks_never_pass(project: Project) -> None:
    result = project.run(sys.executable, "tools/check.py", "--only", "no-such-check")
    assert result.code != 0 and "no-such-check" in result.out


@pytest.mark.requirement("M0-R13")
@pytest.mark.requirement("M0-R14")
@pytest.mark.requirement("M0-R8")
def test_a_missing_tool_fails_the_check(project: Project) -> None:
    project.write("crate/Cargo.toml", CARGO)
    project.write("crate/src/lib.rs", GOOD_RUST)
    for name in ("rust", "secrets", "lock"):
        assert project.check(name, hide_tools=True).code != 0, name


@pytest.mark.requirement("M0-R5")
@pytest.mark.requirement("M0-R8")
@pytest.mark.requirement("M0-R9")
@pytest.mark.requirement("M0-R10")
@pytest.mark.requirement("M0-R13")
@pytest.mark.requirement("M0-R14")
@pytest.mark.requirement("M0-R16")
@pytest.mark.requirement("M0-R23")
def test_the_plain_command_and_the_commit_run_every_check(project: Project) -> None:
    from tests.hooks.test_gates import ACCEPT

    clean = project.run(sys.executable, "tools/check.py")
    assert clean.code == 0, clean.out
    project.say(ACCEPT)
    project.review("test-reviewer")
    settings = (project.path / "pyproject.toml").read_text(encoding="utf-8")
    bad = {
        "format": ("tools/a.py", BAD_PYTHON["format"]),
        "lint": ("tools/b.py", BAD_PYTHON["lint"]),
        "types": ("tools/c.py", BAD_PYTHON["types"]),
        "tests": ("tests/test_bad.py", "def test_bad() -> None:\n    assert not 1\n"),
        "requirements": ("milestones/M8.md", MILESTONE.replace("M9", "M8")),
        "decisions": ("decisions.md", DECISIONS + "| D-002 | 2026-01-02 | A | B | Accepted |\n"),
        "secrets": ("notes.md", FAKE_KEYS["github"]),
        "addresses": ("app/a.yaml", f"url: {WEB}api.example.com\n"),
        "keys": ("app/b.yaml", "api_key: abcdef\n"),
        "rust": ("crate/src/lib.rs", GOOD_RUST),
        "lock": ("pyproject.toml", with_unlocked_package(settings)),
    }
    for name, text in bad.values():
        project.write(name, text)
    project.must("add", "-A")
    for result in (project.run(sys.executable, "tools/check.py"), project.git("commit", "-m", "x")):
        assert result.code != 0
        assert set(re.findall(r"FAILED (\w+)", result.out)) == set(bad)


@pytest.mark.requirement("M0-R5")
@pytest.mark.requirement("M0-R7")
@pytest.mark.requirement("M0-R16")
def test_github_runs_the_full_command() -> None:
    text = (ROOT / ".github" / "workflows" / "checks.yml").read_text(encoding="utf-8")
    commands = [line.strip() for line in text.splitlines() if "tools/check.py" in line]
    assert len(commands) == 1 and commands[0].endswith("tools/check.py --ci")
    assert "uv sync --frozen" in text and "pip install" not in text, "use the locked versions"
    assert "pull_request:" in text and "continue-on-error" not in text and "paths" not in text
