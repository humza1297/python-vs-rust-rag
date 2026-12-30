"""The shared check command: requirements, labels, secrets, addresses, keys, Python, Rust and locks."""

from __future__ import annotations

import json
import re
import sys

import pytest

from tests.conftest import DECISIONS, MILESTONE, TEST_FILE, Project

# Built from pieces so that this file does not itself contain a secret.
FAKE_KEYS = {
    "github": "ghp_" + "a1B2c3D4e5F6g7H8i9J0k1L2m3N4o5P6q7R8",
    "aws": "AKIA" + "Z7QH2XW5RT3KJ6MN",
    "private key": "-----BEGIN " + "RSA PRIVATE KEY-----\n"
    + "MIIEpAIBAAKCAQEA7x9Qk2" * 6
    + "\n-----END " + "RSA PRIVATE KEY-----",
}
WEB = "http:" + "//"


# --- M0-R5: every requirement is proved ------------------------------------------------------


@pytest.mark.requirement("M0-R5")
def test_requirements_need_a_test_or_a_written_check(project: Project) -> None:
    good = project.check("requirements")
    assert good.code == 0, good.out
    unproved = ["Test", "", "Manual", "Manual: todo", "Trust me"]
    rows = "".join(f"| M9-R{n} | New thing | {proof} |\n" for n, proof in enumerate(unproved, 3))
    proved = "| M9-R20 | New thing | Manual: open the page and see both charts |\n"
    project.write("milestones/M9.md", MILESTONE + rows + proved)
    result = project.check("requirements")
    assert result.code != 0
    assert set(re.findall(r"M9-R\d+", result.out)) == {f"M9-R{n}" for n in range(3, 8)}


@pytest.mark.requirement("M0-R5")
def test_a_mention_is_not_a_test(project: Project) -> None:
    project.write("tests/test_example.py", '"""Covers M9-R1."""\n\n# requirement("M9-R1")\nX = "M9-R1"\n')
    assert project.check("requirements").code != 0


@pytest.mark.requirement("M0-R5")
def test_requirements_not_accepted_yet_can_wait(project: Project) -> None:
    draft = MILESTONE.replace("M9", "M10").replace("Accepted", "Waiting for the user's acceptance")
    project.write("milestones/M10.md", draft)
    assert project.check("requirements").code == 0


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
def test_a_secret_cannot_be_approved(project: Project) -> None:
    project.write("notes.md", FAKE_KEYS["github"])
    project.save("oops")
    first = project.git("push", "origin", "HEAD")
    assert "I approve publishing" not in first.out
    project.say(f"I approve publishing {FAKE_KEYS['github']}")
    assert project.git("push", "origin", "HEAD").code != 0


# --- M0-R9: keys come from encrypted storage -------------------------------------------------


PLAIN_KEYS = [
    'import os\nK = os.getenv("OPENAI_API_KEY")',
    'import os\nK = os.environ["HF_TOKEN"]',
    'import os\nK = os.environ.get("DB_PASSWORD", "")',
    "from os import getenv\nK = getenv('CLIENT_SECRET')",
    "from dotenv import load_dotenv\nload_dotenv()",
]


@pytest.mark.requirement("M0-R9")
def test_reading_keys_any_other_way_fails(project: Project) -> None:
    good = 'import os\nfrom tools.keystore import get_key\nK = get_key("HF")\nP = os.getenv("PORT")\n'
    project.write("app/good.py", good)
    passed = project.check("keys")
    assert passed.code == 0, passed.out
    for n, line in enumerate(PLAIN_KEYS):
        project.write(f"app/bad{n}.py", line + "\n")
    result = project.check("keys")
    assert result.code != 0 and "good.py" not in result.out
    assert set(re.findall(r"bad\d", result.out)) == {f"bad{n}" for n in range(len(PLAIN_KEYS))}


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
    bad = ["api.example.com/v1", "8.8.8.8/", "localhost.evil.com/", "localhost@evil.com/"]
    good = ["localhost:11434", "127.0.0.1:8000", "ollama:11434"]
    kinds = ("py", "yaml", "rs", "toml", "Dockerfile")
    for kind in kinds:
        project.write(
            f"app/good.{kind}", "\n".join([f'U: "{WEB}{x}"' for x in good] + ["https://a.example.com"])
        )
    passed = project.check("addresses")
    assert passed.code == 0, passed.out
    for kind in kinds:
        for n, address in enumerate([*(WEB + x for x in bad), "HTTP:" + "//api.example.com"]):
            project.write(f"app/bad{n}.{kind}", f'U: "{address}"\n')
    result = project.check("addresses")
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
def test_code_in_new_folders_is_checked_too(project: Project) -> None:
    project.write("app/main.py", BAD_PYTHON["types"])
    assert project.check("types").code != 0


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


# --- M0-R16: locked versions -----------------------------------------------------------------


@pytest.mark.requirement("M0-R16")
def test_versions_must_be_locked(project: Project) -> None:
    result = project.check("lock")
    assert result.code == 0, result.out
    settings = (project.path / "pyproject.toml").read_text(encoding="utf-8")
    project.write("pyproject.toml", settings.replace('"httpx>=0.27",', '"httpx>=0.27",\n    "rich>=13",'))
    assert project.check("lock").code != 0, "a new package that is not locked"
    project.write("pyproject.toml", settings)
    (project.path / "uv.lock").unlink()
    assert project.check("lock").code != 0


# --- The command itself ----------------------------------------------------------------------


@pytest.mark.requirement("M0-R13")
def test_unknown_or_broken_checks_never_pass(project: Project) -> None:
    result = project.run(sys.executable, "tools/check.py", "--only", "no-such-check")
    assert result.code != 0 and "no-such-check" in result.out
