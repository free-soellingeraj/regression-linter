"""THE COMMAND: `rlint [ROOT] [PART]`, or `python -m regression_linter [ROOT] [PART]`.

It builds the regression data of ROOT (default: the root of the repository the current folder is in; a folder in
it measures only the files under it), for PART (default: all; one of `Part`, in any case), and prints it to standard
output as JSON: keys sorted, one value to a line, nothing else. What is said to a person, how many files were read
and any that did not parse, goes to standard error. A caller that wants a file redirects the output. It gates
nothing: the exit code is 0 when the data was built.
"""
from __future__ import annotations

import argparse
import pathlib
import subprocess
import sys
from collections.abc import Sequence

from regression_linter.data import Part, Walk, build, text

#: The parts the command takes, as it lists them.
PARTS = ", ".join(part.value for part in Part)


def main(argv: Sequence[str]) -> int:
    """Answer the command line.

    Args:
        argv: The arguments.

    Returns:
        The exit code: 0 when the data was built; 2 when ROOT is no folder of a git repository, or PART is none of
        the parts.
    """
    ap = argparse.ArgumentParser(prog="rlint", description=(__doc__ or "").split("\n")[0])
    ap.add_argument("root", nargs="?", type=pathlib.Path,
                    help="the folder measured (default: the root of the repository the current folder is in)")
    ap.add_argument("part", nargs="?", default=Part.ALL.value, help=f"the part of the data: {PARTS} (default: all)")
    args = ap.parse_args(argv)
    asked = args.part.lower()
    if asked not in {part.value for part in Part}:
        print(f"rlint: no part {args.part!r}; the parts are {PARTS}", file=sys.stderr)
        return 2
    try:
        root = Walk.toplevel(pathlib.Path.cwd()) if args.root is None else args.root
        if not root.is_dir():
            print(f"rlint: {root} is no folder", file=sys.stderr)
            return 2
        data = build(root, Part(asked))
    except subprocess.CalledProcessError:
        print(f"rlint: {args.root or pathlib.Path.cwd()} is in no git repository", file=sys.stderr)
        return 2
    print(f"rlint: {data.files} files read under {data.scope}, part {data.part}", file=sys.stderr)
    for path in data.unparsed:
        print(f"rlint: {path} does not parse, and was read by no metric", file=sys.stderr)
    sys.stdout.write(text(data))
    return 0


def run() -> None:
    """The console script: the command line, and its exit code."""
    sys.exit(main(sys.argv[1:]))


if __name__ == "__main__":
    run()
