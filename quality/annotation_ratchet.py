"""THE ANNOTATION RATCHET — unannotated signatures per module may only fall.

CLAUDE.md ("Every function says what it takes and what it returns") makes annotation a rule
and, until this file, said plainly that nothing mechanical enforced it. This is the mechanism:
count the functions in every module that are not FULLY annotated, hold that count against a
committed floor (`tools/ci/quality/annotation_baseline.json`), and fail the build when any count rises.
`tools/ci/tests/test_annotation_ratchet.py` is the gate; `ci-local.sh` runs it with `tools/tests`.

THE RULE. A function or method is fully annotated when

  * every parameter carries an annotation — positional-only, ordinary, keyword-only, `*args`
    and `**kwargs` alike — EXCEPT the leading `self`/`cls` of a method defined directly in a
    class body (not a `@staticmethod`), whose type the class already states — including a
    class defined inside a function, whose methods are still methods; and
  * it has a return annotation. `__init__` is not exempt: it is written `-> None`.

What counts: every `def` and `async def` in the module, at any depth — methods, nested
closures, functions inside functions inside classes. A closure is still a signature somebody
has to read. Lambdas are not counted: they cannot carry annotations.

THE ONE EXEMPTION, AND WHY. A FastAPI route handler — a function decorated with
`<anything>.get/post/put/patch/delete/head/options/trace/api_route(...)` — is exempt from the
RETURN annotation only. FastAPI reads a route's return annotation as its response model, so
annotating one is a behaviour change, not documentation: on 2026-10-02 an agent annotated a
route `-> dict | JSONResponse` and the app refused to start. Its PARAMETERS are not exempt —
FastAPI already requires those to be typed to parse them, so they are almost always present.
`@x.websocket(...)` and middleware are not exempt: their return value is never a response
model, so `-> None` is safe there.

THE POPULATION is derived, never listed (CLAUDE.md, "derive the population from the source"):

  * every `*.py` under `tools/`, excluding any `tests/` directory (test functions are not the
    contract this rule is about) and `__pycache__` (the homeserver's shipped sources were the
    other half until it was deleted, minimum E26); and,
  * for this ratchet's own count only (`scan`), every CODE Python file of the minimum's
    manifest (`tools/ci/quality/minimum_set.toml`; docs/plans/minimum-e2e.md §7.3), so a
    manifest file's count may only fall to zero and stay there. `population()`, without them,
    is what the structure and regex ratchets build on.

THE FLOOR may only fall. The gate fails when a module's count RISES above its baseline, when a
module the baseline does not know has any unannotated function at all, when the baseline names
a module that no longer exists, and also when a count FALLS — so the floor is never looser than
the tree and the next regression cannot hide in the slack. Regenerate after an improvement with

    prototypes/server/.venv/bin/python -m tools.ci.quality.annotation_ratchet --write

which REFUSES to write if any number would go up (CLAUDE.md, "Regenerating a ratchet floor is
where a bar quietly drops under cover of housekeeping"). It may lower counts, update totals,
add clean modules and drop entries for deleted modules; it cannot raise anything. `--init`
creates the file only when it is absent. Moving an unannotated function to another module is
therefore a raise in the destination: annotate it as you move it.

AST only. Nothing here imports the application: importing a module executes it.
"""
from __future__ import annotations

import argparse
import ast
import dataclasses
import json
import pathlib
import sys
from collections.abc import Iterator

from tools.ci.quality.minimum_set import Manifest
from tools.ci.root import ON_A_FALL, REPO

BASELINE = REPO / "tools" / "ci" / "quality" / "annotation_baseline.json"
REGENERATE = "prototypes/server/.venv/bin/python -m tools.ci.quality.annotation_ratchet --write"
FALLEN = ON_A_FALL.format(command=REGENERATE)

#: Decorator attributes that make a function a FastAPI HTTP route, whose return annotation
#: FastAPI reads as the response model. Websocket routes are deliberately absent.
ROUTE_VERBS: frozenset[str] = frozenset(
    {"get", "post", "put", "patch", "delete", "head", "options", "trace", "api_route"})


@dataclasses.dataclass(frozen=True)
class Signature:
    """One `def` and what it is missing."""

    path: str
    line: int
    qualname: str
    missing_params: tuple[str, ...]
    missing_return: bool
    route: bool

    @property
    def full(self) -> bool:
        return not self.missing_params and not self.missing_return

    def describe(self) -> str:
        bits = []
        if self.missing_params:
            bits.append("params " + ", ".join(self.missing_params))
        if self.missing_return:
            bits.append("return")
        return f"{self.path}:{self.line} {self.qualname} — missing {' and '.join(bits)}"


def _is_route(fn: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
    for dec in fn.decorator_list:
        if (isinstance(dec, ast.Call) and isinstance(dec.func, ast.Attribute)
                and dec.func.attr in ROUTE_VERBS):
            return True
    return False


def _is_staticmethod(fn: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
    return any((isinstance(d, ast.Name) and d.id == "staticmethod")
               or (isinstance(d, ast.Attribute) and d.attr == "staticmethod")
               for d in fn.decorator_list)


def _signature(fn: ast.FunctionDef | ast.AsyncFunctionDef, path: str, qualname: str,
               is_method: bool) -> Signature:
    a = fn.args
    params = [*a.posonlyargs, *a.args]
    if is_method and not _is_staticmethod(fn) and params and params[0].arg in ("self", "cls"):
        params = params[1:]
    params += a.kwonlyargs
    if a.vararg is not None:
        params.append(a.vararg)
    if a.kwarg is not None:
        params.append(a.kwarg)
    route = _is_route(fn)
    return Signature(
        path=path, line=fn.lineno, qualname=qualname,
        missing_params=tuple(p.arg for p in params if p.annotation is None),
        missing_return=fn.returns is None and not route,
        route=route,
    )


def scan_source(source: str, path: str) -> list[Signature]:
    """Every `def` in one module's source, in source order. Raises SyntaxError loudly."""
    tree = ast.parse(source, filename=path)
    out: list[Signature] = []

    def walk(node: ast.AST, prefix: str, in_class: bool) -> None:
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                qual = f"{prefix}{child.name}"
                out.append(_signature(child, path, qual, in_class))
                walk(child, f"{qual}.<locals>.", False)
            elif isinstance(child, ast.ClassDef):
                walk(child, f"{prefix}{child.name}.", True)
            else:
                # if/try/with blocks inside a class body are still the class body.
                walk(child, prefix, in_class)

    walk(tree, "", False)
    out.sort(key=lambda s: s.line)
    return out


def _tools_sources() -> list[pathlib.Path]:
    root = REPO / "tools"
    return sorted(p for p in root.rglob("*.py")
                  if not {"tests", "__pycache__", ".venv"} & set(p.relative_to(root).parts))


def population() -> list[pathlib.Path]:
    """Every module the ratchet holds, as absolute paths, sorted and de-duplicated."""
    return sorted({p.resolve() for p in _tools_sources()})


def scan(paths: list[pathlib.Path] | None = None) -> dict[str, list[Signature]]:
    """`{repo-relative path: signatures}` for the population (or the paths given)."""
    out: dict[str, list[Signature]] = {}
    for p in population() + Manifest.load().absolute(".py") if paths is None else paths:
        key = p.resolve().relative_to(REPO).as_posix()
        out[key] = scan_source(p.read_text(encoding="utf-8"), key)
    return out


def counts(scanned: dict[str, list[Signature]]) -> dict[str, dict[str, int]]:
    """The baseline shape: `{path: {"functions": n, "unannotated": m}}`, sorted by path."""
    return {path: {"functions": len(sigs), "unannotated": sum(not s.full for s in sigs)}
            for path, sigs in sorted(scanned.items())}


def load_baseline(path: pathlib.Path = BASELINE) -> dict[str, dict[str, int]]:
    return json.loads(path.read_text(encoding="utf-8"))


def dump_baseline(data: dict[str, dict[str, int]], path: pathlib.Path = BASELINE) -> None:
    path.write_text(json.dumps(dict(sorted(data.items())), indent=1, sort_keys=True) + "\n",
                    encoding="utf-8")


@dataclasses.dataclass
class Verdict:
    """The comparison of a scan against the floor. Empty lists everywhere means green."""

    rose: list[str] = dataclasses.field(default_factory=list)
    new_dirty: list[str] = dataclasses.field(default_factory=list)
    stale: list[str] = dataclasses.field(default_factory=list)
    fell: list[str] = dataclasses.field(default_factory=list)

    @property
    def raises(self) -> bool:
        return bool(self.rose or self.new_dirty)

    @property
    def ok(self) -> bool:
        return not (self.rose or self.new_dirty or self.stale or self.fell)


def compare(scanned: dict[str, list[Signature]],
            baseline: dict[str, dict[str, int]]) -> tuple[Verdict, str]:
    """Judge a scan against the floor. Returns the verdict and a report naming every offender."""
    now = counts(scanned)
    v = Verdict()
    lines: list[str] = []
    for path, c in now.items():
        floor = baseline.get(path)
        bad = [s for s in scanned[path] if not s.full]
        if floor is None:
            if c["unannotated"]:
                v.new_dirty.append(path)
                lines.append(f"NEW module {path} has {c['unannotated']} unannotated "
                             "function(s); a new module starts fully annotated:")
                lines += [f"    {s.describe()}" for s in bad]
        elif c["unannotated"] > floor["unannotated"]:
            v.rose.append(path)
            lines.append(f"ROSE {path}: {c['unannotated']} unannotated, floor is "
                         f"{floor['unannotated']}. Annotate what you added (CLAUDE.md, "
                         "'annotate the signature'). Unannotated in this module:")
            lines += [f"    {s.describe()}" for s in bad]
        elif c["unannotated"] < floor["unannotated"]:
            v.fell.append(path)
            lines.append(f"FELL {path}: {floor['unannotated']} -> {c['unannotated']}. {FALLEN}")
    for path in sorted(set(baseline) - set(now)):
        v.stale.append(path)
        lines.append(f"STALE baseline entry {path}: the module is no longer in the population; "
                     f"regenerate: {REGENERATE}")
    return v, "\n".join(lines)


def write(baseline_path: pathlib.Path = BASELINE) -> tuple[bool, str]:
    """Regenerate the floor. Refuses — writes nothing — if any number would go up."""
    if not baseline_path.exists():
        return False, f"{baseline_path} is absent; --write only lowers an existing floor (see --init)"
    scanned = scan()
    verdict, report = compare(scanned, load_baseline(baseline_path))
    if verdict.raises:
        return False, ("REFUSED: regenerating would raise the floor. Annotate instead.\n" + report)
    dump_baseline(counts(scanned), baseline_path)
    return True, report or "baseline already matches the tree"


def init(baseline_path: pathlib.Path = BASELINE) -> tuple[bool, str]:
    """Create the floor from the tree. Only when no baseline exists."""
    if baseline_path.exists():
        return False, f"{baseline_path} exists; use --write, which can only lower it"
    dump_baseline(counts(scan()), baseline_path)
    return True, f"wrote {baseline_path}"


def _iter_summary(scanned: dict[str, list[Signature]]) -> Iterator[str]:
    c = counts(scanned)
    yield (f"modules={len(c)} functions={sum(x['functions'] for x in c.values())} "
           f"unannotated={sum(x['unannotated'] for x in c.values())} "
           f"route_return_exempt={sum(s.route for sigs in scanned.values() for s in sigs)}")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--write", action="store_true", help="lower the floor to the tree; refuses raises")
    g.add_argument("--init", action="store_true", help="create the floor when it is absent")
    args = ap.parse_args(argv)
    if args.write or args.init:
        ok, msg = write() if args.write else init()
        print(msg)
        return 0 if ok else 1
    scanned = scan()
    verdict, report = compare(scanned, load_baseline())
    print(*_iter_summary(scanned), sep="\n")
    if report:
        print(report)
    return 0 if verdict.ok else 1


if __name__ == "__main__":
    sys.exit(main())
