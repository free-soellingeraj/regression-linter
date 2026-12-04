"""REGEX SITES: every call that hands a pattern to a regex engine.

A site is a call that hands a pattern to a regex engine, found by AST (never by importing):

  * `re.compile/search/match/fullmatch/findall/finditer/sub/subn/split(...)` through any alias of the `re` or
    `regex` module, or a name imported from one (`from re import search`);
  * a SQLAlchemy column `.op("~")`, `.op("~*")`, `.op("!~")`, `.op("!~*")`, `.regexp_match(...)` or
    `.regexp_replace(...)`: a POSIX regex evaluated in the database is still a regex.

`re.escape` is not a site: it authors no pattern. A pattern bound at module level, or in the enclosing function, is
read as its text; anything else is kept as its source and marked dynamic. This file also followed a
constant into the module it is imported from, and held each site to a person's classification of what it judges;
both need more than one parsed module and a record, and neither is here now: this counts the sites.
"""
from __future__ import annotations

import ast
import dataclasses
import hashlib
import sys
from typing import ClassVar

from quality.area import Area, Measured, Tree
from regression_linter.metrics import NO_SOURCE, Better, Metric

#: What the count of regex sites says of itself.
SITES = Metric(
    antipattern=None, source=NO_SOURCE, better=Better.LOWER,
    advice="parse a defined format with its parser, and judge what a person meant with something that reads "
           "meaning; keep a pattern only where the format is the pattern",
    not_a_fix="building the pattern at run time, or matching by hand with string methods")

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
    comes from."""

    def __init__(self, tree: ast.Module) -> None:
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
            return f"<{expr.id}: imported>", True, expr.id
        return f"<{expr.id}>", True, ""
    return f"<{ast.unparse(expr)}>", True, ""


def scan_tree(tree: ast.Module, path: str) -> list[Site]:
    """Every regex site in one parsed module, in source order.

    Args:
        tree: The module's syntax tree.
        path: The module's path, as findings name it.

    Returns:
        Each site.
    """
    scope = _Scope(tree)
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


class RegexesArea(Area):
    """The calls of each Python module that hand a pattern to a regex engine."""
    name: ClassVar[str] = "regexes"

    def measure(self, tree: Tree) -> list[Measured]:
        """Count each module's regex sites.

        Args:
            tree: The tree read.

        Returns:
            The metric.
        """
        sites = {path: len(scan_tree(parsed, path)) for path, parsed in tree.trees.items()}
        return [Area.measured(f"{self.name}.sites", sites, SITES)]


if __name__ == "__main__":
    sys.exit(RegexesArea().main(sys.argv[1:]))
