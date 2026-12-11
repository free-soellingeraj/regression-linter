"""REGEX SITES: every call that hands a pattern to a regex engine, counted in each file and named by its key.

A site of a Python module is a call that hands a pattern to a regex engine, found by AST (never by importing):

  * `re.compile/search/match/fullmatch/findall/finditer/sub/subn/split(...)` through any alias of the `re` or
    `regex` module, or a name imported from one (`from re import search`);
  * a SQLAlchemy column `.op("~")`, `.op("~*")`, `.op("!~")`, `.op("!~*")`, `.regexp_match(...)` or
    `.regexp_replace(...)`: a POSIX regex evaluated in the database is still a regex.

`re.escape` is not a site: it authors no pattern. A pattern bound at module level, or in the enclosing function, is
read as its text, and so is a constant imported from another module of the tree, followed `resolve_depth` imports
deep; anything else is kept as its source and marked dynamic.

A site of a TypeScript or Swift file is a call of one of the language's regex constructors (`regex_constructors`:
`RegExp`, `Regex`, `NSRegularExpression`), read from its tokens, its first argument the pattern. A regex literal
(`/…/` in either language, `#/…/#` in Swift) is not counted: telling one from a division needs the token before it,
which the one tokenizer does not weigh (research/regexes.sites.md).

Each site has a key, `path::qualname::func::pattern` (`key_of`), which names it without a line, so that it holds
while the lines above it move. The data writes each file's keys (`Measured.sites`); a repository keeps whatever it
says of each site (a classification, a note) in a record of its own, held against them.
"""
from __future__ import annotations

import ast
import dataclasses
import hashlib
import pathlib
import sys
from collections.abc import Mapping, Sequence
from typing import ClassVar, assert_never

from regression_linter.metrics import NO_SOURCE, Better, Metric
from regression_linter.quality.area import Area, Instance, Measured, Tree
from regression_linter.quality.structure_ratchet import TsToken, TypeScriptLexer
from regression_linter.readers.languages import Language
from regression_linter.settings import PYTHON, REGEXES, SWIFT, TYPESCRIPT

#: A site's line, qualname, function, pattern, whether the pattern is dynamic, and the constant it was read through.
Found = tuple[int, str, str, str, bool, str]

#: What the count of regex sites says of itself.
SITES = Metric(
    antipattern=None, source=NO_SOURCE, better=Better.LOWER,
    advice="parse a defined format with its parser, and judge what a person meant with something that reads "
           "meaning; keep a pattern only where the format is the pattern",
    not_a_fix="building the pattern at run time, or matching by hand with string methods")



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
    """`path::qualname::func::pattern`, the pattern cut to `REGEXES.key_pattern_chars` plus a digest."""
    flat = pattern.replace("\n", "\\n")
    if len(flat) > REGEXES.key_pattern_chars:
        digest = hashlib.sha1(pattern.encode("utf-8")).hexdigest()[:8]
        flat = f"{flat[:REGEXES.key_pattern_chars]}…{digest}"
    return f"{path}::{qualname}::{func}::{flat}"


class _Scope:
    """What a name resolves to while walking one module: module-level constants, the regex
    module aliases, names imported straight from one, and where every other imported name
    comes from."""

    def __init__(self, tree: ast.Module, path: str | None = None) -> None:
        self.path = path
        self.re_aliases: set[str] = set()
        self.re_funcs: dict[str, str] = {}      # local name -> re function name
        self.constants: dict[str, ast.expr] = {}
        self.imported: dict[str, tuple[str, str, int]] = {}   # local -> (module, name, level)
        for node in tree.body:
            if isinstance(node, ast.Import):
                for a in node.names:
                    if a.name in REGEXES.re_modules:
                        self.re_aliases.add(a.asname or a.name)
            elif isinstance(node, ast.ImportFrom):
                if node.module in REGEXES.re_modules:
                    for a in node.names:
                        if a.name in REGEXES.re_funcs:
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
            and f.value.id in scope.re_aliases and f.attr in REGEXES.re_funcs:
        return f"{f.value.id}.{f.attr}", _first_arg(call, "pattern")
    if isinstance(f, ast.Name) and f.id in scope.re_funcs:
        return f"re.{scope.re_funcs[f.id]}", _first_arg(call, "pattern")
    # SQLAlchemy column methods whose first argument is a regex.
    if isinstance(f, ast.Attribute) and f.attr in {"regexp_match", "regexp_replace"}:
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
        # SQLAlchemy `.op(...)` operators that hand their right-hand side to Postgres as a POSIX regex.
        return (expr.value,) if expr.value in {"~", "~*", "!~", "!~*"} else ()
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


class Modules:
    """The parsed Python modules of a tree, by path: a constant imported from one of them is read as its text."""

    def __init__(self, trees: Mapping[str, ast.Module]) -> None:
        """Hold the modules; each is read for its names once, when a constant is first followed into it.

        Args:
            trees: Each module's syntax tree, by its path from the repository's root.
        """
        self.trees = trees
        self.scopes: dict[str, _Scope] = {}

    def file(self, module: str, level: int, importer: str) -> str | None:
        """Find the module `from <module> import …` names, as the interpreter would from the importing file: the
        package `level` dots up (relative), or the importer's own folder and each folder above it (absolute).

        Args:
            module: The module named, dotted; empty for `from . import …`.
            level: How many dots lead it.
            importer: The importing module's path.

        Returns:
            Its path; None when the tree holds no such module.
        """
        parts = module.split(".") if module else []
        base = pathlib.PurePosixPath(importer).parent
        for _ in range(1, level):
            base = base.parent
        roots = [base] if level else [base, *base.parents]
        for root in roots:
            named = root.joinpath(*parts)
            as_module = [named.with_suffix(PYTHON.module).as_posix()] if parts else []
            package = (named / PYTHON.package).as_posix()
            for candidate in (*as_module, package):
                if candidate in self.trees:
                    return candidate
        return None

    def scope(self, path: str) -> _Scope:
        """The names one module binds.

        Args:
            path: The module's path; one the tree holds.

        Returns:
            Its scope, read once.
        """
        if path not in self.scopes:
            self.scopes[path] = _Scope(self.trees[path], path)
        return self.scopes[path]


def _resolve(expr: ast.expr | None, scope: _Scope, local: dict[str, ast.expr], modules: Modules,
             depth: int = 0) -> tuple[str, bool, str]:
    """(pattern text, dynamic, via). A string constant is its value; a name bound at module
    level, in the enclosing function, or in the module of the tree it was imported from, to a constant is
    that constant; anything else is its source, marked dynamic."""
    if expr is None:
        return "<no pattern argument>", True, ""
    if isinstance(expr, ast.Constant) and isinstance(expr.value, str):
        return expr.value, False, ""
    if isinstance(expr, ast.Name):
        bound = local.get(expr.id, scope.constants.get(expr.id))
        if bound is not None and not (isinstance(bound, ast.Name) and bound.id == expr.id):
            text, dynamic, _ = _resolve(bound, scope, {}, modules, depth)
            return text, dynamic, expr.id
        if expr.id in scope.imported:
            module, name, level = scope.imported[expr.id]
            target = None if scope.path is None else modules.file(module, level, scope.path)
            if target is not None and depth < REGEXES.resolve_depth:
                sibling = modules.scope(target)
                if name in sibling.constants:
                    deeper = depth + 1
                    text, dynamic, _ = _resolve(sibling.constants[name], sibling, {}, modules, deeper)
                    return text, dynamic, expr.id
            return f"<{expr.id}: imported>", True, expr.id
        return f"<{expr.id}>", True, ""
    return f"<{ast.unparse(expr)}>", True, ""


def scan_tree(tree: ast.Module, path: str, modules: Modules | None = None) -> list[Site]:
    """Every regex site in one parsed module, in source order.

    Args:
        tree: The module's syntax tree.
        path: The module's path, as findings name it.
        modules: The tree's modules, a constant imported from one of them read as its text; None, and only this
            module's own constants are.

    Returns:
        Each site.
    """
    known = Modules({path: tree}) if modules is None else modules
    scope = _Scope(tree, path)
    found: list[Found] = []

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
                    text, dynamic, via = _resolve(expr, scope, local, known)
                    found.append((child.lineno, prefix.rstrip(".") or REGEXES.module_scope, func, text,
                                  dynamic, via))
            walk(child, prefix, local)

    walk(tree, "", {})
    return keyed(found, path)


#: The words that open a named block in each language read by its tokens: a function or a type, its name after it
#: (Swift's `init`, `deinit` and `subscript` have none, and are named by the word).
OPENERS: Mapping[Language, frozenset[str]] = {
    Language.TYPESCRIPT: TYPESCRIPT.functions | TYPESCRIPT.types,
    Language.SWIFT: SWIFT.functions | SWIFT.types,
}


class Blocks:
    """The named blocks around a token of a TypeScript or Swift file, read token by token: a function or a type opens
    one at the `{` after its name, and the matching `}` closes it."""

    def __init__(self, language: Language) -> None:
        """Start outside every block.

        Args:
            language: The file's language: TypeScript or Swift.
        """
        self.openers = OPENERS[language]
        #: Each block open, its name and the depth of brackets its `{` opened.
        self.open: list[tuple[str, int]] = []
        self.depth = 0
        #: The name of a block declared whose `{` has not come yet.
        self.pending: str | None = None

    def read(self, kind: TsToken, word: str, following: tuple[int, TsToken, str]) -> None:
        """Read one token.

        Args:
            kind: Its kind.
            word: Its text.
            following: The token after it; a space when there is none.
        """
        if kind is TsToken.NAME and word in self.openers:
            self.pending = following[2] if following[1] is TsToken.NAME else word
        elif (kind, word) == (TsToken.OP, "{"):
            self.depth += 1
            if self.pending is not None:
                self.open.append((self.pending, self.depth))
            self.pending = None
        elif (kind, word) == (TsToken.OP, "}"):
            if self.open and self.open[-1][1] == self.depth:
                self.open.pop()
            self.depth -= 1
        elif (kind, word) == (TsToken.OP, ";"):
            self.pending = None

    @property
    def qualname(self) -> str:
        """The blocks open, outermost first, dotted; the module's scope when none is."""
        names = [name for name, _ in self.open]
        return ".".join(names) or REGEXES.module_scope


class TokenSites:
    """The regex sites of a TypeScript or Swift file, read from its tokens: each call of one of the language's regex
    constructors, its first argument the pattern, named by the blocks (functions, types) around it."""

    def __init__(self, language: Language) -> None:
        """Read the language's constructors.

        Args:
            language: The files' language: TypeScript or Swift.
        """
        self.language = language
        self.constructors = frozenset(language.config.regex_constructors)

    def scan(self, text: str, path: str) -> list[Site]:
        """Find every regex site of one file, in source order.

        Args:
            text: The file's text.
            path: The file's path, as findings name it.

        Returns:
            Each site.
        """
        tokens = TypeScriptLexer.tokens(text)
        blocks = Blocks(self.language)
        found: list[Found] = []
        for at, (row, kind, word) in enumerate(tokens):
            following = tokens[at + 1] if at + 1 < len(tokens) else (row, TsToken.SPACE, "")
            blocks.read(kind, word, following)
            if kind is TsToken.NAME and word in self.constructors and following[1:] == (TsToken.OP, "("):
                pattern, dynamic = self.argument(tokens[at + 2:])
                found.append((row, blocks.qualname, word, pattern, dynamic, ""))
        return keyed(found, path)

    @classmethod
    def argument(cls, tokens: Sequence[tuple[int, TsToken, str]]) -> tuple[str, bool]:
        """Read a call's first argument from the tokens after its opening bracket: a Swift label (`pattern:`) is
        passed over, and a text written whole, with nothing filled into it, is its text.

        Args:
            tokens: The tokens after the call's `(`, layout left out.

        Returns:
            The pattern's text and False when the argument is one plain text; its tokens, joined, and True otherwise.
        """
        labelled = len(tokens) > 1 and tokens[0][1] is TsToken.NAME and tokens[1][1:] == (TsToken.OP, ":")
        words: list[tuple[TsToken, str]] = []
        nesting = 0
        for _, kind, word in tokens[2:] if labelled else tokens:
            bracket = kind is TsToken.OP and word in REGEXES.brackets
            if (bracket or word == REGEXES.separator) and nesting == 0 and word not in REGEXES.opening:
                break
            if bracket:
                nesting += 1 if word in REGEXES.opening else -1
            words.append((kind, word))
        if len(words) == 1 and words[0][0] is TsToken.STRING:
            return cls.text(words[0][1])
        spoken = [word for _, word in words]
        joined = " ".join(spoken)
        return f"<{joined}>", True

    @staticmethod
    def text(literal: str) -> tuple[str, bool]:
        """Read a text literal of TypeScript or Swift as written between its delimiters.

        Args:
            literal: The literal's token: quoted, in backticks, in three quotes, or Swift's `#"…"#`.

        Returns:
            Its text and False; the literal itself, delimiters and all, and True when a value is filled into it
            (`${…}`, `\\(…)`).
        """
        hashes = len(literal) - len(literal.lstrip("#"))
        bare = literal[hashes:len(literal) - hashes]
        quotes = 3 if bare.startswith('"""') else 1
        body = bare[quotes:len(bare) - quotes]
        filling = "${" if bare.startswith("`") else "\\" + "#" * hashes + "("
        return (literal, True) if filling in body else (body, False)


def keyed(found: list[Found], path: str) -> list[Site]:
    """Key each site of one file, in source order: a second site with the same key is told apart by `#2`, a third
    by `#3`.

    Args:
        found: Each site's line, qualname, function, pattern, whether it is dynamic, and the constant it was read
            through.
        path: The file's path.

    Returns:
        Each site.
    """
    found.sort(key=_line)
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


def _line(site: Found) -> int:
    """A site's line: what one file's sites are ordered by.

    Args:
        site: The site, as found.

    Returns:
        Its line.
    """
    return site[0]


class RegexesArea(Area):
    """The calls of each file that hand a pattern to a regex engine, in Python, TypeScript and Swift."""
    name: ClassVar[str] = "regexes"

    def measure(self, tree: Tree) -> list[Measured]:
        """Count each file's regex sites, and name each by its key.

        Args:
            tree: The tree read.

        Returns:
            The metric, with each file's sites.
        """
        modules = Modules(tree.trees)
        found: dict[str, list[Site]] = {}
        for path in tree.paths:
            language = Language.measured(path)
            match language:
                case Language.PYTHON if path in tree.trees:
                    found[path] = scan_tree(tree.trees[path], path, modules)
                case Language.TYPESCRIPT | Language.SWIFT:
                    found[path] = TokenSites(language).scan(tree.texts[path], path)
                case Language.PYTHON | None:
                    continue
                case _:
                    assert_never(language)
        counts = {path: len(sites) for path, sites in found.items()}
        named = [Instance(path=path, key=site.key) for path, sites in found.items() for site in sites]
        return [Area.measured(f"{self.name}.sites", counts, SITES, named)]


if __name__ == "__main__":
    sys.exit(RegexesArea().main(sys.argv[1:]))
