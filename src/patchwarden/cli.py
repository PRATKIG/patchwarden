from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import EditError, __version__, apply, prepare
from .edits import PROTECTED


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="patchwarden", description="Apply AI code edits. Keep them only if the tests pass.",
        epilog="Exit codes: 0 kept, 1 undone because the tests failed, 2 refused.")
    parser.add_argument("reply", help="file with SEARCH/REPLACE blocks, or - for standard input")
    parser.add_argument("--root", default=".", help="project folder. Nothing outside it can change")
    parser.add_argument("--test", default="", metavar="COMMAND", help="undo the edits if this command fails")
    parser.add_argument("--timeout", type=float, default=300.0, help="seconds the test command may take")
    parser.add_argument("--protect", action="append", default=[], metavar="PATTERN", help="files that must not change")
    parser.add_argument("--dry-run", action="store_true", help="show the diff and stop")
    parser.add_argument("--version", action="version", version=__version__)
    args = parser.parse_args(argv)
    try:
        reply = sys.stdin.read() if args.reply == "-" else Path(args.reply).read_text()
        plan = prepare(reply, args.root, (*PROTECTED, *args.protect))
        print(plan.diff())
        for note in plan.notes:
            print(f"\nnote: {note}")
        if args.dry_run:
            print("\nDry run. Nothing was written.")
            return 0
        outcome = apply(plan, args.test, args.timeout)
    except (EditError, OSError, UnicodeDecodeError) as error:
        print(f"Refused. Nothing was changed.\n\n{error}", file=sys.stderr)
        return 2
    if outcome.kept:
        print("\nKept." + (" The tests pass." if args.test else " No tests were run."))
        return 0
    print("\nUndone. All files are back to how they were.\n\n" + "\n".join(outcome.output.strip().splitlines()[-15:]))
    return 1
