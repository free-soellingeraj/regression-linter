"""THE COMMAND: `regression-linter [PATH] [--json] [--write [DIR]]`, or `python -m regression_linter`.

It builds the regression data of the repository the current folder is in, or of PATH (only the files under it), and
prints it: a short table, or with `--json` the whole of it. `--write` also saves it as JSON files in DIR (default:
`regression/` at the repository's root), one for each family of metrics, made to be compared between pull requests.
It gates nothing: the exit code is 0 when the data was built.
"""
from __future__ import annotations

import argparse
import pathlib
import subprocess
import sys
from collections.abc import Sequence

from regression_linter.data import Walk, build, table, text, write

#: Where `--write` with no folder saves the files, from the repository's root.
FOLDER = "regression"
#: What `--write` holds when it is given with no folder.
GIVEN_ALONE = ""


def main(argv: Sequence[str]) -> int:
    """Answer the command line.

    Args:
        argv: The arguments.

    Returns:
        The exit code: 0 when the data was built; 2 when PATH is no folder of a git repository.
    """
    ap = argparse.ArgumentParser(prog="regression-linter", description=(__doc__ or "").split("\n")[0])
    ap.add_argument("path", nargs="?", default=".", type=pathlib.Path,
                    help="the folder measured (default: the repository the current folder is in)")
    ap.add_argument("--json", action="store_true", help="print the whole of the data, as JSON")
    ap.add_argument("--write", nargs="?", const=GIVEN_ALONE, metavar="DIR",
                    help=f"also save the data as JSON files in DIR (default: {FOLDER}/ at the repository's root)")
    args = ap.parse_args(argv)
    if not args.path.is_dir():
        print(f"regression-linter: {args.path} is no folder", file=sys.stderr)
        return 2
    try:
        data = build(args.path)
    except subprocess.CalledProcessError:
        print(f"regression-linter: {args.path} is in no git repository", file=sys.stderr)
        return 2
    print(text(data), end="") if args.json else print(*table(data), sep="\n")
    if args.write is not None:
        folder = Walk.toplevel(args.path) / FOLDER if args.write == GIVEN_ALONE else pathlib.Path(args.write)
        write(data, folder)
    return 0


def run() -> None:
    """The console script: the command line, and its exit code."""
    sys.exit(main(sys.argv[1:]))


if __name__ == "__main__":
    run()
