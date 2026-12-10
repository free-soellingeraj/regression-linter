"""THE COMMAND: `rlint [ROOT] [PART]`, or `python -m regression_linter [ROOT] [PART]`.

It builds the regression data of ROOT (default: the root of the repository the current folder is in; a folder in it
measures only the files under it), for PART (default: all; any area's name, in any case), and prints it to standard
output as JSON: keys sorted, one value to a line, nothing else. What is said to a person, how many files were read and
any that did not parse, goes to standard error. A caller that wants a file redirects the output. It gates nothing: the
exit code is 0 when the data was built. Each area also runs alone, as `python -m regression_linter.quality.<area>`.
"""
from __future__ import annotations

import argparse
import pathlib
import sys
from collections.abc import Sequence

from regression_linter.data import UnknownPart, build, parts
from regression_linter.quality.area import Area, Unreadable, text
from regression_linter.quality.table import BadSettings


def main(argv: Sequence[str]) -> int:
    """Answer the command line.

    Args:
        argv: The arguments.

    Returns:
        The exit code: 0 when the data was built; 2, with the reason on standard error, when ROOT cannot be read as
        a git repository's folder, its settings are refused, or PART names no area.
    """
    ap = argparse.ArgumentParser(prog="rlint", description=(__doc__ or "").split("\n")[0])
    ap.add_argument("root", nargs="?", type=pathlib.Path,
                    help="the folder measured (default: the root of the repository the current folder is in)")
    ap.add_argument("part", nargs="?", type=str.lower,
                    help=f"the part of the data: {', '.join(parts())} (default: all)")
    args = ap.parse_args(argv)
    # The part named, when one is: `build` holds the default.
    named = [] if args.part is None else [args.part]
    try:
        data = build(Area.root(args.root), *named)
    except (Unreadable, BadSettings, UnknownPart) as refused:
        print(f"rlint: {refused}", file=sys.stderr)
        return 2
    print(*Area.said(data, "rlint"), sep="\n", file=sys.stderr)
    sys.stdout.write(text(data))
    return 0


def run() -> None:
    """The console script: the command line, and its exit code."""
    sys.exit(main(sys.argv[1:]))


if __name__ == "__main__":
    run()
