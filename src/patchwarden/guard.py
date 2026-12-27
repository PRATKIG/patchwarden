"""Write the files, run the tests, and put everything back if they fail."""

from __future__ import annotations

import os
import signal
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

from .edits import Plan


@dataclass(frozen=True)
class Outcome:
    kept: bool
    output: str = ""


def write(path: Path, data: bytes) -> None:
    """Replace a file in one step, keeping its permissions, so nobody ever sees half of it."""
    path.parent.mkdir(parents=True, exist_ok=True)
    mode = path.stat().st_mode if path.exists() else 0o644
    handle, name = tempfile.mkstemp(dir=path.parent)
    with os.fdopen(handle, "wb") as file:
        file.write(data)
    os.chmod(name, mode)
    os.replace(name, path)


def run_tests(command: str, root: Path, timeout: float) -> tuple[bool, str]:
    process = subprocess.Popen(command, shell=True, cwd=root, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                               text=True, start_new_session=True)
    try:
        output, _ = process.communicate(timeout=timeout)
        return process.returncode == 0, output
    except subprocess.TimeoutExpired:
        os.killpg(process.pid, signal.SIGKILL)  # the shell and everything it started
        output, _ = process.communicate()
        return False, f"{output}\nstopped after {timeout:g} seconds"
    except BaseException:
        os.killpg(process.pid, signal.SIGKILL)
        process.communicate()
        raise


def apply(plan: Plan, test: str = "", timeout: float = 300.0) -> Outcome:
    """Write the plan. If the test command fails, times out or is interrupted, restore every file."""
    folders = [f for path in plan.after for f in path.parents if plan.root in f.parents and not f.exists()]
    for path in plan.after:
        if (path.read_bytes() if path.exists() else None) != plan.before[path]:
            return Outcome(False, f"{path.relative_to(plan.root)} changed while the edit was being prepared")
    kept, output = False, ""
    try:
        for path, data in plan.after.items():
            write(path, data)
        kept, output = run_tests(test, plan.root, timeout) if test else (True, "")
        return Outcome(kept, output)
    finally:
        if not kept:
            for path, data in plan.before.items():
                if data is None:
                    path.unlink(missing_ok=True)
                elif path.read_bytes() != data:
                    write(path, data)
            for folder in sorted(set(folders), key=lambda f: -len(f.parts)):
                if folder.exists() and not any(folder.iterdir()):
                    folder.rmdir()
