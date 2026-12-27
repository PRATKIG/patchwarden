"""Read SEARCH/REPLACE blocks and work out what each file would look like. Nothing is written here."""

from __future__ import annotations

import ast
import difflib
import fnmatch
import json
import re
from dataclasses import dataclass, field
from pathlib import Path

PROTECTED = (".git", ".git/*", ".env*", "*/.env*", "*.pem", "*.key")
HEAD, MIDDLE, TAIL = (re.compile(rf"^{c}{{5,9}}{w}\s*$") for c, w in (("<", " ?SEARCH"), ("=", ""), (">", " ?REPLACE")))


class EditError(ValueError):
    """An edit cannot be applied. The message is written so a model can fix it."""


@dataclass(frozen=True)
class Edit:
    path: str
    search: str
    replace: str
    line: int  # where the block starts in the reply


@dataclass
class Plan:
    before: dict[Path, bytes | None] = field(default_factory=dict)
    after: dict[Path, bytes] = field(default_factory=dict)
    root: Path = Path(".")
    notes: list[str] = field(default_factory=list)

    def diff(self) -> str:
        parts = []
        for path, new in self.after.items():
            name, old = path.relative_to(self.root).as_posix(), self.before[path]
            parts += difflib.unified_diff(
                (old or b"").decode().splitlines(), new.decode().splitlines(),
                f"a/{name}" if old is not None else "/dev/null", f"b/{name}", lineterm="")
        return "\n".join(parts)


def parse(reply: str) -> list[Edit]:
    """Find every edit block in a model's reply. Text around the blocks is ignored."""
    edits, lines, i, path = [], reply.splitlines(), 0, ""
    while i < len(lines):
        if not HEAD.match(lines[i]):
            text = lines[i].strip().strip("`*# ").removesuffix(":").strip("`")
            if text and not lines[i].lstrip().startswith("```"):
                path = text
            i += 1
            continue
        start, sides = i + 1, ([], [])
        for side, end in zip(sides, (MIDDLE, TAIL), strict=True):
            i += 1
            while i < len(lines) and not end.match(lines[i]):
                if HEAD.match(lines[i]):
                    raise EditError(f"line {i + 1}: a new block starts before the one on line {start} is closed")
                side.append(lines[i])
                i += 1
            if i == len(lines):
                raise EditError(f"line {start}: the block is not closed. The reply may have been cut off")
        if not path or " " in path:
            raise EditError(f"line {start}: put the file path alone on the line above the block")
        edits.append(Edit(path, *("".join(f"{t}\n" for t in side) for side in sides), start))
        i += 1
    if not edits:
        raise EditError("there are no SEARCH/REPLACE blocks in this reply")
    return edits


def locate(root: Path, name: str, protected: tuple[str, ...]) -> Path:
    """Turn a path from a model into a real one, and refuse to leave the project."""
    path = (root / name).resolve()  # follows symlinks, so a link cannot lead outside
    if not path.is_relative_to(root) or path == root:
        raise EditError(f"{name} is outside the project")
    relative = path.relative_to(root).as_posix()
    if any(fnmatch.fnmatch(part, pattern) for pattern in protected for part in (relative, relative.split("/")[0])):
        raise EditError(f"{name} is protected")
    return path


def indent_of(lines: list[str]) -> str:
    return min((re.match(r"[ \t]*", text)[0] for text in lines if text.strip()), key=len, default="")


def swap(text: str, edit: Edit) -> tuple[str, str]:
    """Replace the searched lines. They must appear exactly once, or the edit is refused."""
    lines, wanted = text.splitlines(keepends=True), edit.search.splitlines()
    if lines and not lines[-1].endswith("\n"):
        lines[-1] += "\n"
    bare, size = [line.rstrip("\r\n") for line in lines], len(wanted)
    windows = range(len(bare) - size + 1)
    exact = [i for i in windows if bare[i:i + size] == wanted]
    if len(exact) == 1:
        return "".join(lines[:exact[0]]) + edit.replace + "".join(lines[exact[0] + size:]), ""
    if len(exact) > 1:
        where = ", ".join(str(i + 1) for i in exact[:5])
        raise EditError(f"{edit.path}: the SEARCH text appears {len(exact)} times (lines {where}). Add more lines "
                        "around it so that it is unique")

    def loose(part: list[str]) -> list[str]:
        cut = len(indent_of(part))
        return [t[cut:].rstrip() if t.strip() else "" for t in part]

    shifted = [i for i in windows if loose(bare[i:i + size]) == loose(wanted)]
    if len(shifted) == 1:
        at, old, new = shifted[0], indent_of(wanted), indent_of(bare[shifted[0]:shifted[0] + size])
        fixed = [new + t.removeprefix(old) if t.strip() else t for t in edit.replace.splitlines(keepends=True)]
        return ("".join(lines[:at]) + "".join(fixed) + "".join(lines[at + size:]),
                f"{edit.path}: corrected the indentation of the block on line {edit.line}")
    close = max(windows, default=None, key=lambda i: difflib.SequenceMatcher(
        None, "\n".join(bare[i:i + size]), "\n".join(wanted)).ratio())
    message = f"{edit.path}: the SEARCH text is not in the file"
    if close is not None:
        message += f". The closest lines start at line {close + 1}:\n" + "\n".join(bare[close:close + size])
    raise EditError(message)


def check_syntax(name: str, old: bytes | None, new: bytes) -> None:
    """Refuse an edit that breaks a file which was fine before."""
    readers = {".py": ast.parse, ".json": json.loads}
    if not (read := readers.get(Path(name).suffix)):
        return
    try:
        read(new.decode())
    except ValueError as error:  # covers bad JSON and null bytes
        problem = str(error)
    except SyntaxError as error:
        problem = f"line {error.lineno}: {error.msg}"
    else:
        return
    if old is not None:
        try:
            read(old.decode())
        except (ValueError, SyntaxError):
            return  # it was broken already
    raise EditError(f"{name} would no longer be valid. {problem}")


def prepare(reply: str, root: str | Path = ".", protected: tuple[str, ...] = PROTECTED) -> Plan:
    """Work out all edits in memory. One bad edit means that none are applied."""
    root = Path(root).resolve()
    plan, errors = Plan(root=root), []
    for edit in parse(reply):
        try:
            path = locate(root, edit.path, protected)
            if path not in plan.before:
                plan.before[path] = path.read_bytes() if path.exists() else None
            current = plan.after.get(path, plan.before[path])
            if current is None or not edit.search.strip():
                if edit.search.strip():
                    raise EditError(f"{edit.path} does not exist. To create it, leave SEARCH empty")
                if current:
                    raise EditError(f"{edit.path} already has content. Put the lines to change in SEARCH")
                plan.after[path] = edit.replace.encode()
                continue
            text = current.decode()
            windows = "\r\n" in text
            text, note = swap(text.replace("\r\n", "\n"), edit)
            plan.after[path] = (text.replace("\n", "\r\n") if windows else text).encode()
            plan.notes += [note] if note else []
        except (EditError, OSError, UnicodeDecodeError) as error:
            errors.append(str(error) if isinstance(error, EditError) else f"{edit.path}: {error}")
    for path, new in plan.after.items():
        try:
            check_syntax(path.relative_to(root).as_posix(), plan.before[path], new)
        except EditError as error:
            errors.append(str(error))
    if errors:
        raise EditError("\n\n".join(errors))
    return plan
