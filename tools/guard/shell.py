"""Splits a Bash or PowerShell command line into the programs it runs.

This is an early, clear refusal for ordinary commands. It cannot understand every trick;
the git hooks and GitHub check the result itself.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import PureWindowsPath

QUOTED, STDIN, END = "\ue000", "\ue001", "\ue002"
WRAPPERS = {"sudo", "env", "command", "time", "nohup", "exec", "winpty", "stdbuf", "nice", "builtin"}
SHELLS = {"bash", "sh", "zsh", "dash", "pwsh", "powershell", "cmd", "eval", "iex", "invoke-expression"}
UV_VALUES = {"--with", "--python", "-p", "--group", "--extra", "--project", "--directory", "--package"}


@dataclass
class Word:
    """One argument. `unclear` means the shell fills in part of it when the command runs."""

    text: str
    unclear: bool = False


@dataclass
class Command:
    """One program with its arguments, the files it is redirected to, and any heredoc it reads."""

    words: list[Word] = field(default_factory=list)
    writes: list[str] = field(default_factory=list)
    stdin: str = ""
    assigned: list[str] = field(default_factory=list)

    @property
    def program(self) -> str:
        name = PureWindowsPath(self.words[0].text).name.lower() if self.words else ""
        name = re.sub(r"\.(?:exe|cmd|bat|ps1)$", "", name)
        return "python" if re.fullmatch(r"py|pythonw?[\d.]*", name) else name

    @property
    def args(self) -> list[str]:
        return [word.text for word in self.words[1:]]


class _Reader:
    def __init__(self, text: str) -> None:
        self.kept: list[str] = []
        self.text = self._lift_blocks(text)
        self.commands: list[Command] = []
        self.command = Command()
        self.word: Word | None = None
        self.target = False  # The next word is a redirection target.
        self.at = 0

    def _keep(self, mark: str, text: str) -> str:
        self.kept.append(text)
        return f"{mark}{len(self.kept) - 1}{END}"

    def _lift_blocks(self, text: str) -> str:
        """Take out heredocs and here-strings, so that their text is not read as commands."""
        text = re.sub(
            r"\$\(\s*cat\s+<<-?\s*(['\"])(\w+)\1[ \t]*\r?\n(.*?)^[ \t]*\2[ \t]*\r?\n?\s*\)",
            lambda m: self._keep(QUOTED, m[3]),
            text,
            flags=re.S | re.M,
        )
        text = re.sub(r"@'\r?\n(.*?)\r?\n'@", lambda m: self._keep(QUOTED, m[1]), text, flags=re.S)
        return re.sub(
            r"<<-?\s*(['\"]?)(\w+)\1([^\n]*)\n(.*?)^[ \t]*\2[ \t]*$",
            lambda m: f" {self._keep(STDIN, m[4])} {m[3]}",
            text,
            flags=re.S | re.M,
        )

    def _add(self, text: str, unclear: bool = False) -> None:
        self.word = self.word or Word("")
        self.word.text += text
        self.word.unclear = self.word.unclear or unclear

    def _end_word(self) -> None:
        if self.word is None:
            return
        word, self.word = self.word, None
        if self.target:
            self.target = False
            self.command.writes.append(word.text)
        elif word.text in ("{", "}") and not word.unclear:
            self._end_command()
        else:
            self.command.words.append(word)

    def _end_command(self) -> None:
        self._end_word()
        self.target = False
        if self.command.words or self.command.writes:
            self.commands.append(self.command)
        self.command = Command()

    def _nested(self, start: int) -> int:
        """Read a $( ... ) starting after its opening bracket. Returns the position after it."""
        depth, at = 1, start
        while at < len(self.text) and depth:
            depth += {"(": 1, ")": -1}.get(self.text[at], 0)
            at += 1
        inner = _Reader("")
        inner.kept, inner.text = self.kept, self.text[start : at - 1]
        self.commands += inner.read()
        return at

    def _dollar(self) -> None:
        if self.text.startswith("$(", self.at):
            self.at = self._nested(self.at + 2)
            self._add("$()", unclear=True)
        else:
            self._add("$", unclear=True)
            self.at += 1

    def _backtick(self) -> None:
        close = self.text.find("`", self.at + 1)
        if close > 0:
            inner = _Reader("")
            inner.kept, inner.text = self.kept, self.text[self.at + 1 : close]
            self.commands += inner.read()
        self._add("`", unclear=True)
        self.at += 1

    def _quoted(self) -> None:
        self.at += 1
        self._add("")
        while self.at < len(self.text) and self.text[self.at] != '"':
            char = self.text[self.at]
            if char == "\\" and self.text[self.at + 1 : self.at + 2] in ('"', "$", "`"):
                self._add(self.text[self.at + 1])
                self.at += 2
            elif char == "$":
                self._dollar()
            elif char == "`":
                self._backtick()
            elif char == QUOTED:
                self._kept_text()
            else:
                self._add(char)
                self.at += 1
        self.at += 1

    def _kept_text(self) -> None:
        end = self.text.index(END, self.at)
        kept = self.kept[int(self.text[self.at + 1 : end])]
        if self.text[self.at] == QUOTED:
            self._add(kept)
        else:
            self.command.stdin += kept
        self.at = end + 1

    def _redirect(self) -> None:
        if self.word and re.fullmatch(r"\d|\*|&", self.word.text):
            self.word = None  # A stream number, as in 2>.
        self._end_word()
        found = re.compile(r">>?[|]?(&\d|&-)?").match(self.text, self.at)
        if found:
            self.at = found.end()
            self.target = not found[1]

    def read(self) -> list[Command]:
        while self.at < len(self.text):
            char = self.text[self.at]
            following = self.text[self.at + 1 : self.at + 2]
            if char in (QUOTED, STDIN):
                self._kept_text()
            elif char == "'":
                close = self.text.find("'", self.at + 1)
                close = close if close >= 0 else len(self.text)
                self._add(self.text[self.at + 1 : close])
                self.at = close + 1
            elif char == '"':
                self._quoted()
            elif char == "\\" and following in ("\n", " ", '"', "'", "$", "&", ";", "|", "(", ")", "`"):
                if following != "\n":
                    self._add(following)
                self.at += 2
            elif char == "$":
                self._dollar()
            elif char == "`" and following == "\n":
                self.at += 2
            elif char == "`":
                self._backtick()
            elif char == "#" and self.word is None:
                end = self.text.find("\n", self.at)
                self.at = end if end >= 0 else len(self.text)
            elif char == "&" and following == ">":
                self.at += 1
                self._redirect()
            elif char == ">":
                self._redirect()
            elif char in ";|&\n()":
                self._end_command()
                self.at += 1
            elif char.isspace() or char == "<":
                self._end_word()
                self.at += 1
            else:
                self._add(char)
                self.at += 1
        self._end_command()
        return self.commands


def _unwrap(command: Command) -> Command:
    """Drop what comes before the real program: variables, sudo, uv run and so on."""
    words = command.words
    while words:
        first = words[0].text
        if re.match(r"^\w+=", first):
            command.assigned.append(first)
            words = words[1:]
        elif Command(words).program in WRAPPERS and len(words) > 1:
            words = words[1:]
        elif Command(words).program == "uv" and len(words) > 1 and words[1].text == "run":
            words = words[2:]
            while words and words[0].text.startswith("-"):
                words = words[2 if words[0].text in UV_VALUES else 1 :]
        else:
            break
    command.words = words
    return command


def parse(text: str) -> list[Command]:
    """Every command in the text, including those inside $( ... ) and bash -c "..."."""
    found = []
    for command in map(_unwrap, _Reader(text).read()):
        found.append(command)
        if command.program in SHELLS:
            code = [a for a in command.args if not re.match(r"^[-/]\w+$", a)]
            found += parse(" ".join(code)) if code else []
            found += parse(command.stdin) if command.stdin else []
    return found


def option(words: list[Word], *names: str) -> list[Word]:
    """Every value given for an option, written as `--name value`, `--name=value` or `-nvalue`."""
    values = []
    for at, word in enumerate(words):
        for name in names:
            if word.text == name and at + 1 < len(words):
                values.append(words[at + 1])
            elif word.text.startswith(name + "=") or (len(name) == 2 and re.match(rf"{name}.", word.text)):
                values.append(Word(word.text[len(name) :].removeprefix("="), word.unclear))
    return values


def git_parts(command: Command) -> tuple[str, list[str], str]:
    """The git action, its arguments, and the folder given with -C."""
    args, place = command.args, ""
    while args and args[0].startswith("-"):
        takes_value = args[0] in ("-c", "-C", "--git-dir", "--work-tree", "--namespace")
        place = args[1] if args[0] == "-C" and len(args) > 1 else place
        args = args[2 if takes_value else 1 :]
    return (args[0], args[1:], place) if args else ("", [], place)
