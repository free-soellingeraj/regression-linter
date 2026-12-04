"""THE STDLIB LOGGER RATCHET — no file of the minimum calls `logging.getLogger`.

structlog is the one logging pipeline (2026-10-16; CLAUDE.md, "How to log"): a module logs through
its application's structlog logger (`server.logsetup.Logging.logger`, the node's
`log.get_logger`), an event name plus keyword fields. The homeserver's ~110 modules that still bound
`logging.getLogger` were the baseline this ratchet let only fall; they left with its code (minimum
E26), so the floor is zero.

THE POPULATION is every CODE Python file of the minimum's manifest (`tools/ci/quality/minimum_set.toml`;
docs/plans/minimum-e2e.md §7.3), none of which may start. A SITE is a call to `getLogger`
through any alias of the `logging` module or a name imported from it, found by AST, never by
importing. `EXEMPT` names the one module allowed to name stdlib loggers because it IS the
configuration: none of the minimum's does.

THE BASELINE (`tools/ci/quality/stdlib_logger_baseline.json`) is the sorted list of modules that still call
it. The gate fails when a module outside the list calls it, and when a listed module no longer
does — so the list is never looser than the tree. After converting a module, run

    prototypes/server/.venv/bin/python -m tools.ci.quality.stdlib_logger_ratchet --write

which drops the converted modules and REFUSES to add one (CLAUDE.md, "Regenerating a ratchet
floor is where a bar quietly drops under cover of housekeeping").
"""
from __future__ import annotations

import argparse
import ast
import json
import pathlib
import sys

from tools.ci.quality.minimum_set import Manifest
from tools.ci.root import REPO

BASELINE = REPO / "tools" / "ci" / "quality" / "stdlib_logger_baseline.json"
REGENERATE = "prototypes/server/.venv/bin/python -m tools.ci.quality.stdlib_logger_ratchet --write"
#: The modules allowed to name stdlib loggers because they configure them: none of the minimum's
#: does (`server/logsetup.py` and the node's `log.py` say so in their headers).
EXEMPT: frozenset[str] = frozenset()


def calls_get_logger(source: str) -> bool:
    """Does this module call `logging.getLogger`, through an alias or a `from` import?"""
    tree = ast.parse(source)
    modules = {a.asname or a.name for n in ast.walk(tree) if isinstance(n, ast.Import)
               for a in n.names if a.name == "logging"}
    names = {a.asname or a.name for n in ast.walk(tree)
             if isinstance(n, ast.ImportFrom) and n.module == "logging"
             for a in n.names if a.name == "getLogger"}
    for n in ast.walk(tree):
        if not isinstance(n, ast.Call):
            continue
        f = n.func
        if (isinstance(f, ast.Attribute) and f.attr == "getLogger"
                and isinstance(f.value, ast.Name) and f.value.id in modules):
            return True
        if isinstance(f, ast.Name) and f.id in names:
            return True
    return False


def population() -> list[pathlib.Path]:
    """The manifest's CODE Python files, absolute, sorted."""
    return sorted(p.resolve() for p in Manifest.load().absolute(".py"))


def scan(paths: list[pathlib.Path] | None = None) -> list[str]:
    """The repo-relative modules (exemptions aside) that call `logging.getLogger`, sorted."""
    out = []
    for p in population() if paths is None else paths:
        rel = p.relative_to(REPO).as_posix()
        if rel not in EXEMPT and calls_get_logger(p.read_text(encoding="utf-8")):
            out.append(rel)
    return sorted(out)


def load_baseline(path: pathlib.Path = BASELINE) -> list[str]:
    return list(json.loads(path.read_text(encoding="utf-8")))


def compare(found: list[str], baseline: list[str]) -> list[str]:
    """Every way the tree and the baseline disagree, as sentences; empty when they agree."""
    new, gone = sorted(set(found) - set(baseline)), sorted(set(baseline) - set(found))
    problems = [f"{m} calls logging.getLogger and is not in the baseline: log through its "
                f'application\'s structlog logger (CLAUDE.md, "How to log")'
                for m in new]
    problems += [f"{m} no longer calls logging.getLogger: lock it in with `{REGENERATE}`"
                 for m in gone]
    return problems


def write(path: pathlib.Path = BASELINE) -> tuple[bool, str]:
    """Rewrite the baseline to the tree, refusing if that would add a module."""
    found, baseline = scan(), load_baseline(path)
    added = sorted(set(found) - set(baseline))
    if added:
        return False, "refusing to add modules to the baseline: " + ", ".join(added)
    path.write_text(json.dumps(found, indent=1) + "\n", encoding="utf-8")
    return True, f"{len(found)} modules still call logging.getLogger (was {len(baseline)})"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--write", action="store_true", help="lock in conversions")
    args = parser.parse_args(argv)
    if args.write:
        ok, message = write()
        print(message)
        return 0 if ok else 1
    problems = compare(scan(), load_baseline())
    print("\n".join(problems) or "stdlib logger ratchet: the tree matches the baseline")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
