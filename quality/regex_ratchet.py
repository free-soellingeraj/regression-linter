"""THE REGEX RATCHET — regexes that judge what a person MEANT may only fall.

Aaron, 2026-10-07: "we should get rid of all the regexes. they're almost always going to be
wrong." A regex over human wording is English-only, matches the words and not the meaning, and
fails silently on the next phrasing (`docs/plans/no-regex-for-meaning.md`). The
system already has the right instrument for meaning — a yes/no tag on the single Jev call every
message gets (`matterboard_conversation_record.CoreTag`) or a judge verdict — so a new regex
that decides meaning is a regression, not a shortcut. This file is the mechanism that makes it
one: enumerate every regex site in the shipped tree, hold each to a classification in
`tools/ci/quality/regex_baseline.json`, and fail the build when a MEANING regex appears.

THE POPULATION is derived, never listed (CLAUDE.md, "derive the population from the source"):
the annotation ratchet's population (`tools/annotation_ratchet.population`: every
`tools/**/*.py` outside a `tests/` directory; the homeserver's shipped sources were in it until it
was deleted, minimum E26), plus every connector the Vault bundles — the
names in `prototypes/app/shipped-python-connectors.txt`, their `*.py` minus the
`test_*.py` beside them. `deploy/` is not a package and so not shipped; `brief_eval/`
is `NOT_SHIPPED` there; `bot_eval/` IS a package and IS scanned —
its sites are classified TOOLING by reading, not excluded by name.

A SITE is a call that hands a pattern to a regex engine, found by AST (never by importing —
importing a module executes it):

  * `re.compile/search/match/fullmatch/findall/finditer/sub/subn/split(...)` through any alias
    of the `re` or `regex` module, or a name imported from one (`from re import search`);
  * a SQLAlchemy column `.op("~")`, `.op("~*")`, `.op("!~")`, `.op("!~*")`, `.regexp_match(...)`
    or `.regexp_replace(...)` — a POSIX regex evaluated in Postgres is still a regex, and the
    first cut of this scan (`re` only) would have missed `store/agent_sql.py`'s `_INTRO_RE`,
    which decides whether a message is an introduction.

`re.escape` is not a site: it authors no pattern. A pattern that is a module-level constant is
resolved to its text so the key names the regex, not the variable; a pattern that is a
parameter or a runtime expression is kept as `<expr>` and marked dynamic — the site is still
classified, because what flows into it (a user's grep query, a header name) is the decision.

THE KEY of a site is `path::qualname::func::pattern` (long patterns are cut to 60 characters
plus an 8-hex digest), never a line number: lines rot with every edit above them. A changed
pattern is a new key, and so a new site to classify — correct, since the old classification
was of the old regex.

THE CATEGORIES are a closed set (`Category`). Exactly one per site, by READING the site:

  MEANING   judges what a person meant in human-written text — intent, a nudge, urgency,
            scam/automated/spam, whether something is billing, sentiment, a name, "is this a
            question". These go: a Jev tag, a judge verdict, or deletion replaces each.
  FORMAT    parses a defined format or protocol — email headers, MIME, URLs, phone and email
            identifiers, a date in a fixed layout, a file format, our own CLI or log output,
            SQL/identifier validation, a user-supplied pattern passed through. These stay.
  SECURITY  injection and egress scanning (`matterboard_injection_scan`, `matterboard_open_url`
            and the like): defence in depth. Each carries a keep-or-replace verdict in its note.
  TOOLING   offline scoring and operator tooling (`bot_eval`, `tools/casa`, …), never on a
            customer's path.
  UNCLASSIFIED is what `--write` stamps on a site it has not seen; the gate refuses it, so a new
            regex is classified by a person, in the baseline, with the diff in review.

THE FLOOR (`floor` in the baseline) is the MEANING count per module and may only fall. The gate
fails when a module's MEANING count rises above its floor, when a module the floor does not
know has any MEANING site, when any site is UNCLASSIFIED or absent from the baseline, when the
baseline names a site that no longer exists, when a MEANING or SECURITY site has no note, and
also when a count FALLS — so the floor is never looser than the tree. After a change run

    prototypes/server/.venv/bin/python -m tools.ci.quality.regex_ratchet --write

which carries every known site's classification forward, adds new sites as UNCLASSIFIED for a
person to classify, drops sites that are gone, lowers the floor, and REFUSES to write if any
module's MEANING count would go up (CLAUDE.md, "Regenerating a ratchet floor is where a bar
quietly drops under cover of housekeeping"). It also regenerates the generated section of the
plan (`--doc`), which `tools/ci/tests/test_regex_ratchet.py` byte-compares, so the table in the
plan is never typed and never stale.
"""
from __future__ import annotations

import argparse
import ast
import dataclasses
import hashlib
import importlib.util
import json
import pathlib
import sys
from collections.abc import Iterable, Iterator
from enum import StrEnum
from types import ModuleType

from tools.ci.root import ON_A_FALL, REPO

BASELINE = REPO / "tools" / "ci" / "quality" / "regex_baseline.json"
PLAN = REPO / "docs" / "plans" / "no-regex-for-meaning.md"
ANNOTATION_RATCHET = REPO / "tools" / "ci" / "quality" / "annotation_ratchet.py"
SHIPPED_CONNECTORS = REPO / "prototypes" / "app" / "shipped-python-connectors.txt"
CONNECTORS = REPO / "prototypes" / "connectors"
REGENERATE = "prototypes/server/.venv/bin/python -m tools.ci.quality.regex_ratchet --write"
FALLEN = ON_A_FALL.format(command=REGENERATE)
DOC_BEGIN = "<!-- regex-ratchet:begin — generated by tools/ci/quality/regex_ratchet.py; do not edit -->"
DOC_END = "<!-- regex-ratchet:end -->"

#: The `re`/`regex` functions that take a pattern. `escape` authors nothing; `purge` takes none.
RE_FUNCS: frozenset[str] = frozenset(
    {"compile", "search", "match", "fullmatch", "findall", "finditer", "sub", "subn", "split"})
#: The modules whose functions above are regex engines.
RE_MODULES: frozenset[str] = frozenset({"re", "regex"})
#: SQLAlchemy `.op(...)` operators that hand their right-hand side to Postgres as a POSIX regex.
DB_REGEX_OPS: frozenset[str] = frozenset({"~", "~*", "!~", "!~*"})
#: SQLAlchemy column methods whose first argument is a regex.
DB_REGEX_METHODS: frozenset[str] = frozenset({"regexp_match", "regexp_replace"})
#: A pattern longer than this is cut in the key and suffixed with a digest of the whole.
KEY_PATTERN_CHARS = 60


class Category(StrEnum):
    """Exactly one per site; the docstring says what each means. UNCLASSIFIED never passes."""
    MEANING = "meaning"
    FORMAT = "format"
    SECURITY = "security"
    TOOLING = "tooling"
    UNCLASSIFIED = "unclassified"


#: The categories whose note is REQUIRED: a MEANING site names its replacement, a SECURITY site
#: its keep-or-replace verdict. A FORMAT or TOOLING note is welcome and optional.
NOTE_REQUIRED: frozenset[Category] = frozenset({Category.MEANING, Category.SECURITY})


@dataclasses.dataclass(frozen=True)
class Site:
    """One pattern handed to a regex engine."""

    path: str          # repo-relative, POSIX separators
    line: int
    qualname: str      # enclosing def/class chain, or "<module>"
    func: str          # "re.search", "op(~*)", "regexp_match", …
    pattern: str       # the regex text when resolvable, else "<expr>"
    dynamic: bool      # True when the pattern is not a literal we can read here
    via: str           # the constant's name when resolved through one, else ""
    key: str

    def describe(self) -> str:
        where = f"{self.path}:{self.line} {self.qualname} {self.func}"
        shown = _short(self.pattern, 90)
        return f"{where} {shown}" + (f"  (via {self.via})" if self.via else "")


def _short(text: str, n: int) -> str:
    text = text.replace("\n", "\\n")
    return text if len(text) <= n else text[: n - 1] + "…"


def key_of(path: str, qualname: str, func: str, pattern: str) -> str:
    """`path::qualname::func::pattern`, the pattern cut to `KEY_PATTERN_CHARS` plus a digest."""
    flat = pattern.replace("\n", "\\n")
    if len(flat) > KEY_PATTERN_CHARS:
        digest = hashlib.sha1(pattern.encode("utf-8")).hexdigest()[:8]
        flat = f"{flat[:KEY_PATTERN_CHARS]}…{digest}"
    return f"{path}::{qualname}::{func}::{flat}"


class _Scope:
    """What a name resolves to while walking one module: module-level constants, the regex
    module aliases, names imported straight from one, and where every other imported name
    comes from (so a pattern defined in a sibling module is still read as text)."""

    def __init__(self, tree: ast.Module, path: pathlib.Path | None = None) -> None:
        self.path = path
        self.re_aliases: set[str] = set()
        self.re_funcs: dict[str, str] = {}      # local name -> re function name
        self.constants: dict[str, ast.expr] = {}
        self.imported: dict[str, tuple[str, str, int]] = {}   # local -> (module, name, level)
        for node in tree.body:
            if isinstance(node, ast.Import):
                for a in node.names:
                    if a.name in RE_MODULES:
                        self.re_aliases.add(a.asname or a.name)
            elif isinstance(node, ast.ImportFrom):
                if node.module in RE_MODULES:
                    for a in node.names:
                        if a.name in RE_FUNCS:
                            self.re_funcs[a.asname or a.name] = a.name
                else:
                    for a in node.names:
                        self.imported[a.asname or a.name] = (node.module or "", a.name, node.level)
            elif isinstance(node, ast.Assign) and len(node.targets) == 1 \
                    and isinstance(node.targets[0], ast.Name):
                self.constants[node.targets[0].id] = node.value
            elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) \
                    and node.value is not None:
                self.constants[node.target.id] = node.value


#: Parsed sibling modules, by absolute path — a pattern constant is resolved across modules at
#: most `RESOLVE_DEPTH` imports deep, which is one more than the tree needs.
_SCOPES: dict[pathlib.Path, _Scope] = {}
RESOLVE_DEPTH = 3


def _module_file(module: str, level: int, importer: pathlib.Path) -> pathlib.Path | None:
    """The file `from <module> import …` names, as the interpreter would find it from the
    importing file: its own directory and every parent up to the repo root (absolute), or the
    package `level` dots up (relative). None when no such file is in the repo."""
    parts = module.split(".") if module else []
    base = importer.parent
    for _ in range(max(level - 1, 0)):
        base = base.parent
    roots = [base] if level else [base, *base.parents]
    for root in roots:
        if root != REPO and REPO not in root.parents:
            break
        cand = root.joinpath(*parts) if parts else root
        for p in (cand.with_suffix(".py"), cand / "__init__.py"):
            if p.is_file():
                return p
    return None


def _sibling_scope(path: pathlib.Path) -> _Scope:
    if path not in _SCOPES:
        _SCOPES[path] = _Scope(ast.parse(path.read_text(encoding="utf-8"), filename=str(path)),
                               path)
    return _SCOPES[path]


def _regex_call(call: ast.Call, scope: _Scope) -> tuple[str, ast.expr | None] | None:
    """(`func` label, pattern expression) when `call` hands a pattern to a regex engine."""
    f = call.func
    if isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name) \
            and f.value.id in scope.re_aliases and f.attr in RE_FUNCS:
        return f"{f.value.id}.{f.attr}", _first_arg(call, "pattern")
    if isinstance(f, ast.Name) and f.id in scope.re_funcs:
        return f"re.{scope.re_funcs[f.id]}", _first_arg(call, "pattern")
    if isinstance(f, ast.Attribute) and f.attr in DB_REGEX_METHODS:
        return f.attr, _first_arg(call, "pattern")
    if isinstance(f, ast.Call) and isinstance(f.func, ast.Attribute) and f.func.attr == "op" \
            and len(f.args) == 1:
        ops = _db_ops(f.args[0])
        if ops:
            return f"op({'|'.join(ops)})", _first_arg(call, None)
    return None


def _db_ops(expr: ast.expr) -> tuple[str, ...]:
    """The regex operators an `.op(...)` argument can evaluate to: a constant, or a conditional
    between constants (`"~*" if ignore_case else "~"`). Empty when it is not a regex operator."""
    if isinstance(expr, ast.Constant):
        return (expr.value,) if expr.value in DB_REGEX_OPS else ()
    if isinstance(expr, ast.IfExp):
        both = _db_ops(expr.body) + _db_ops(expr.orelse)
        return both if len(both) == 2 else ()
    return ()


def _first_arg(call: ast.Call, keyword: str | None) -> ast.expr | None:
    if call.args:
        return call.args[0]
    for kw in call.keywords:
        if keyword is not None and kw.arg == keyword:
            return kw.value
    return None


def _resolve(expr: ast.expr | None, scope: _Scope, local: dict[str, ast.expr],
             depth: int = 0) -> tuple[str, bool, str]:
    """(pattern text, dynamic, via). A string constant is its value; a name bound at module
    level, in the enclosing function, or in the module it was imported from, to a constant is
    that constant; anything else is its source, marked dynamic."""
    if expr is None:
        return "<no pattern argument>", True, ""
    if isinstance(expr, ast.Constant) and isinstance(expr.value, str):
        return expr.value, False, ""
    if isinstance(expr, ast.Name):
        bound = local.get(expr.id, scope.constants.get(expr.id))
        if bound is not None and not (isinstance(bound, ast.Name) and bound.id == expr.id):
            text, dynamic, _ = _resolve(bound, scope, {}, depth)
            return text, dynamic, expr.id
        if expr.id in scope.imported:
            module, name, level = scope.imported[expr.id]
            target = _module_file(module, level, scope.path) if scope.path else None
            if target is not None and depth < RESOLVE_DEPTH:
                sibling = _sibling_scope(target)
                if name in sibling.constants:
                    text, dynamic, _ = _resolve(sibling.constants[name], sibling, {}, depth + 1)
                    return text, dynamic, expr.id
            return f"<{expr.id}: imported>", True, expr.id
        return f"<{expr.id}>", True, ""
    return f"<{ast.unparse(expr)}>", True, ""


def scan_source(source: str, path: str) -> list[Site]:
    """Every regex site in one module's source, in source order. Raises SyntaxError loudly.
    `path` is repo-relative; when it names a real file, constants imported from sibling
    modules are resolved through it."""
    tree = ast.parse(source, filename=path)
    abs_path = REPO / path
    scope = _Scope(tree, abs_path if abs_path.is_file() else None)
    found: list[tuple[int, str, str, str, bool, str]] = []

    def walk(node: ast.AST, prefix: str, local: dict[str, ast.expr]) -> None:
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                inner = {n.targets[0].id: n.value for n in ast.walk(child)
                         if isinstance(n, ast.Assign) and len(n.targets) == 1
                         and isinstance(n.targets[0], ast.Name)}
                walk(child, f"{prefix}{child.name}.", inner)
                continue
            if isinstance(child, ast.ClassDef):
                walk(child, f"{prefix}{child.name}.", local)
                continue
            if isinstance(child, ast.Call):
                hit = _regex_call(child, scope)
                if hit is not None:
                    func, expr = hit
                    text, dynamic, via = _resolve(expr, scope, local)
                    found.append((child.lineno, prefix.rstrip(".") or "<module>", func, text,
                                  dynamic, via))
            walk(child, prefix, local)

    walk(tree, "", {})
    found.sort(key=lambda t: t[0])
    seen: dict[str, int] = {}
    out: list[Site] = []
    for line, qual, func, text, dynamic, via in found:
        key = key_of(path, qual, func, text)
        n = seen.get(key, 0) + 1
        seen[key] = n
        if n > 1:
            key = f"{key}#{n}"
        out.append(Site(path=path, line=line, qualname=qual, func=func, pattern=text,
                        dynamic=dynamic, via=via, key=key))
    return out


def _load_by_path(name: str, path: pathlib.Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def shipped_connector_sources() -> list[pathlib.Path]:
    """Every `*.py` of each connector the Vault bundles, minus the `test_*.py` beside it."""
    names = [ln.strip() for ln in SHIPPED_CONNECTORS.read_text(encoding="utf-8").splitlines()
             if ln.strip() and not ln.startswith("#")]
    out: list[pathlib.Path] = []
    for name in names:
        d = CONNECTORS / name
        if not d.is_dir():
            raise RuntimeError(f"{SHIPPED_CONNECTORS} names {name}, which is not under {CONNECTORS}")
        out += [p for p in d.rglob("*.py")
                if not p.name.startswith("test_") and "__pycache__" not in p.parts]
    return sorted(out)


def population() -> list[pathlib.Path]:
    """The annotation ratchet's population plus the shipped connectors, absolute, sorted."""
    annotation = _load_by_path("_matterboard_annotation_ratchet_for_regex", ANNOTATION_RATCHET)
    return sorted({p.resolve() for p in (*annotation.population(), *shipped_connector_sources())})


def scan(paths: Iterable[pathlib.Path] | None = None) -> dict[str, list[Site]]:
    """`{repo-relative path: sites}` for every module in the population, sites or not."""
    out: dict[str, list[Site]] = {}
    for p in (population() if paths is None else paths):
        rel = p.resolve().relative_to(REPO).as_posix()
        out[rel] = scan_source(p.read_text(encoding="utf-8"), rel)
    return out


# --- the baseline ---------------------------------------------------------------------------

Entry = dict[str, str]           # {"category": Category value, "note": str}
Baseline = dict[str, object]     # {"floor": {path: int}, "sites": {key: Entry}}


def load_baseline(path: pathlib.Path = BASELINE) -> Baseline:
    return json.loads(path.read_text(encoding="utf-8"))


def dump_baseline(data: Baseline, path: pathlib.Path = BASELINE) -> None:
    floor = dict(sorted(data["floor"].items()))  # type: ignore[union-attr]
    sites = {k: {"category": v["category"], "note": v.get("note", "")}
             for k, v in sorted(data["sites"].items())}  # type: ignore[union-attr]
    path.write_text(json.dumps({"floor": floor, "sites": sites}, indent=1, ensure_ascii=False)
                    + "\n", encoding="utf-8")


def meaning_counts(scanned: dict[str, list[Site]], sites: dict[str, Entry]) -> dict[str, int]:
    """MEANING sites per module, only modules with at least one."""
    out: dict[str, int] = {}
    for path, found in scanned.items():
        n = sum(sites.get(s.key, {}).get("category") == Category.MEANING for s in found)
        if n:
            out[path] = n
    return out


@dataclasses.dataclass
class Verdict:
    """The comparison of a scan against the baseline. Empty lists everywhere means green."""

    unclassified: list[str] = dataclasses.field(default_factory=list)   # site keys
    rose: list[str] = dataclasses.field(default_factory=list)           # module paths
    new_meaning: list[str] = dataclasses.field(default_factory=list)    # module paths
    stale: list[str] = dataclasses.field(default_factory=list)          # site keys / floor paths
    fell: list[str] = dataclasses.field(default_factory=list)           # module paths
    noteless: list[str] = dataclasses.field(default_factory=list)       # site keys
    bad_category: list[str] = dataclasses.field(default_factory=list)   # site keys

    @property
    def raises(self) -> bool:
        return bool(self.rose or self.new_meaning)

    @property
    def ok(self) -> bool:
        return not any(dataclasses.astuple(self))


def compare(scanned: dict[str, list[Site]], baseline: Baseline) -> tuple[Verdict, str]:
    """Judge a scan against the baseline. Returns the verdict and a report naming every
    offender and what to do about it."""
    sites: dict[str, Entry] = baseline["sites"]  # type: ignore[assignment]
    floor: dict[str, int] = baseline["floor"]    # type: ignore[assignment]
    v = Verdict()
    lines: list[str] = []
    live_keys: set[str] = set()
    for path, found in scanned.items():
        for s in found:
            live_keys.add(s.key)
            entry = sites.get(s.key)
            if entry is None:
                v.unclassified.append(s.key)
                lines.append(f"UNLISTED regex site {s.describe()}\n    run {REGENERATE}, then "
                             "classify it in tools/ci/quality/regex_baseline.json (MEANING is refused: "
                             "use a Jev tag or a judge — docs/plans/no-regex-for-meaning.md)")
                continue
            cat = entry.get("category")
            if cat not in set(Category) or cat == Category.UNCLASSIFIED:
                (v.bad_category if cat not in set(Category) else v.unclassified).append(s.key)
                lines.append(f"UNCLASSIFIED {s.describe()}\n    set category to one of "
                             f"{[c.value for c in Category if c is not Category.UNCLASSIFIED]} "
                             "in tools/ci/quality/regex_baseline.json")
            elif cat in NOTE_REQUIRED and not entry.get("note", "").strip():
                v.noteless.append(s.key)
                lines.append(f"NOTE REQUIRED on {cat} site {s.describe()}\n    a MEANING note "
                             "names the replacement; a SECURITY note the keep-or-replace verdict")
    now = meaning_counts(scanned, sites)
    for path in sorted(set(now) | set(floor)):
        n, had = now.get(path, 0), floor.get(path)
        if had is None:
            v.new_meaning.append(path)
            lines.append(f"NEW MEANING regex in {path} ({n}); none is allowed (Aaron, 2026-10-07):")
        elif n > had:
            v.rose.append(path)
            lines.append(f"ROSE {path}: {n} MEANING regexes, floor is {had}. Replace it with a "
                         "Jev tag or a judge verdict (docs/plans/no-regex-for-meaning.md):")
        elif n < had:
            v.fell.append(path)
            lines.append(f"FELL {path}: {had} -> {n}. {FALLEN}")
            continue
        else:
            continue
        lines += [f"    {s.describe()}" for s in scanned.get(path, ())
                  if sites.get(s.key, {}).get("category") == Category.MEANING]
    for key in sorted(set(sites) - live_keys):
        v.stale.append(key)
        lines.append(f"STALE baseline site {key}: not in the tree; regenerate: {REGENERATE}")
    return v, "\n".join(lines)


def regenerate(scanned: dict[str, list[Site]], old: Baseline | None) -> Baseline:
    """The baseline the tree deserves: known sites keep their entry, new ones are UNCLASSIFIED,
    gone ones are dropped, and the floor is the live MEANING count per module."""
    known: dict[str, Entry] = dict(old["sites"]) if old else {}  # type: ignore[arg-type]
    sites: dict[str, Entry] = {}
    for found in scanned.values():
        for s in found:
            sites[s.key] = known.get(s.key, {"category": Category.UNCLASSIFIED.value, "note": ""})
    return {"floor": meaning_counts(scanned, sites), "sites": sites}


def write(baseline_path: pathlib.Path = BASELINE, plan_path: pathlib.Path = PLAN) -> \
        tuple[bool, str]:
    """Regenerate the baseline (and the plan's generated section). Refuses — writes nothing —
    if any module's MEANING count would go up."""
    if not baseline_path.exists():
        return False, f"{baseline_path} is absent; --write only lowers an existing floor (see --init)"
    scanned = scan()
    old = load_baseline(baseline_path)
    verdict, report = compare(scanned, old)
    if verdict.raises:
        return False, ("REFUSED: regenerating would raise a MEANING floor. Replace the regex "
                       "instead.\n" + report)
    new = regenerate(scanned, old)
    dump_baseline(new, baseline_path)
    doc_msg = ""
    if plan_path.exists():
        doc_msg = "\n" + write_doc(load_baseline(baseline_path), plan_path)
    fresh = [k for k, e in new["sites"].items()  # type: ignore[union-attr]
             if e["category"] == Category.UNCLASSIFIED]
    if fresh:
        report += ("\n" if report else "") + f"{len(fresh)} UNCLASSIFIED site(s) to classify:\n" \
            + "\n".join(f"    {k}" for k in fresh)
    return True, (report or "baseline already matches the tree") + doc_msg


def init(baseline_path: pathlib.Path = BASELINE) -> tuple[bool, str]:
    """Create the baseline from the tree, every site UNCLASSIFIED. Only when none exists."""
    if baseline_path.exists():
        return False, f"{baseline_path} exists; use --write, which can only lower it"
    dump_baseline(regenerate(scan(), None), baseline_path)
    return True, f"wrote {baseline_path}; every site is UNCLASSIFIED until a person classifies it"


# --- the plan's generated section -----------------------------------------------------------

def _split_key(key: str) -> tuple[str, str, str, str]:
    path, qual, func, pattern = key.split("::", 3)
    return path, qual, func, pattern


def _cell(text: str) -> str:
    return "`" + text.replace("|", "\\|").replace("`", "'") + "`" if text else ""


def render(baseline: Baseline) -> str:
    """The markdown tables the plan carries, from the baseline alone (no line numbers, so an
    unrelated edit never stales the plan)."""
    sites: dict[str, Entry] = baseline["sites"]  # type: ignore[assignment]
    floor: dict[str, int] = baseline["floor"]    # type: ignore[assignment]
    by_cat: dict[str, list[str]] = {c.value: [] for c in Category}
    for key, e in sorted(sites.items()):
        by_cat[e["category"]].append(key)
    out: list[str] = [DOC_BEGIN, ""]
    out.append("Counts by category: " + ", ".join(
        f"**{c.value}** {len(by_cat[c.value])}" for c in Category
        if c is not Category.UNCLASSIFIED or by_cat[c.value]) + f"; **total** {len(sites)}.")
    out.append("")
    out.append("MEANING floor per module (the ratchet; may only fall):")
    out.append("")
    out.append("| module | MEANING sites |")
    out.append("|---|---|")
    out += [f"| `{p}` | {n} |" for p, n in sorted(floor.items(), key=lambda kv: (-kv[1], kv[0]))]
    out.append("")
    titles = {
        Category.MEANING: ("MEANING sites — each goes; the note is its replacement", "replacement"),
        Category.SECURITY: ("SECURITY sites — defence in depth; the note is the verdict", "verdict"),
        Category.FORMAT: ("FORMAT sites — a defined format or protocol; these stay", "format"),
        Category.TOOLING: ("TOOLING sites — offline scoring and operator tooling", "note"),
        Category.UNCLASSIFIED: ("UNCLASSIFIED sites — the gate refuses these", "note"),
    }
    for cat in (Category.MEANING, Category.SECURITY, Category.FORMAT, Category.TOOLING,
                Category.UNCLASSIFIED):
        keys = by_cat[cat.value]
        if not keys and cat is Category.UNCLASSIFIED:
            continue
        title, note_col = titles[cat]
        out.append(f"### {title} ({len(keys)})")
        out.append("")
        out.append(f"| module | function | call | pattern | {note_col} |")
        out.append("|---|---|---|---|---|")
        for key in keys:
            path, qual, func, pattern = _split_key(key)
            out.append(f"| `{path}` | `{qual}` | `{func}` | {_cell(pattern)} | "
                       f"{sites[key].get('note', '')} |")
        out.append("")
    out.append(DOC_END)
    return "\n".join(out) + "\n"


def doc_section(text: str) -> str | None:
    """The generated section of the plan, markers included, or None when the markers are absent."""
    start = text.find(DOC_BEGIN)
    end = text.find(DOC_END)
    if start < 0 or end < 0 or end < start:
        return None
    return text[start:end + len(DOC_END)] + "\n"


def write_doc(baseline: Baseline, plan_path: pathlib.Path = PLAN) -> str:
    """Replace the plan's generated section with `render(baseline)`."""
    text = plan_path.read_text(encoding="utf-8")
    current = doc_section(text)
    if current is None:
        return f"{plan_path} has no {DOC_BEGIN!r}…{DOC_END!r} section; nothing regenerated"
    fresh = render(baseline)
    if current == fresh:
        return f"{plan_path.name}: generated section already current"
    plan_path.write_text(text.replace(current, fresh, 1), encoding="utf-8")
    return f"{plan_path.name}: generated section regenerated"


# --- CLI --------------------------------------------------------------------------------------

def _iter_summary(scanned: dict[str, list[Site]], baseline: Baseline | None) -> Iterator[str]:
    total = sum(len(s) for s in scanned.values())
    with_sites = sum(1 for s in scanned.values() if s)
    yield f"modules={len(scanned)} modules_with_sites={with_sites} sites={total}"
    if baseline is not None:
        sites: dict[str, Entry] = baseline["sites"]  # type: ignore[assignment]
        counts = {c.value: 0 for c in Category}
        for found in scanned.values():
            for s in found:
                counts[sites.get(s.key, {}).get("category", Category.UNCLASSIFIED.value)] += 1
        yield " ".join(f"{k}={n}" for k, n in counts.items())


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--write", action="store_true",
                   help="regenerate the baseline and the plan section; refuses to raise a floor")
    g.add_argument("--init", action="store_true", help="create the baseline when it is absent")
    g.add_argument("--doc", action="store_true", help="regenerate only the plan's section")
    g.add_argument("--show", action="store_true",
                   help="list every site with its line, category and note")
    args = ap.parse_args(argv)
    if args.write or args.init:
        ok, msg = write() if args.write else init()
        print(msg)
        return 0 if ok else 1
    if args.doc:
        print(write_doc(load_baseline()))
        return 0
    scanned = scan()
    baseline = load_baseline() if BASELINE.exists() else None
    if args.show:
        sites: dict[str, Entry] = baseline["sites"] if baseline else {}  # type: ignore[assignment]
        for found in scanned.values():
            for s in found:
                e = sites.get(s.key, {})
                print(f"[{e.get('category', '?'):12}] {s.describe()}"
                      + (f"\n      note: {e['note']}" if e.get("note") else ""))
    print(*_iter_summary(scanned, baseline), sep="\n")
    if baseline is None:
        print(f"no baseline at {BASELINE}; create it with --init")
        return 1
    verdict, report = compare(scanned, baseline)
    if report:
        print(report)
    return 0 if verdict.ok else 1


if __name__ == "__main__":
    sys.exit(main())
