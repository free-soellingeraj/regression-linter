"""WHAT EACH SOURCE FILE DEPENDS ON, read from its text and never by running it.

Three readers, one per language, each turning a set of files (path to text, at any commit) into the
files each one depends on, by path:

  * Python (`PythonReader`): every `import` and `from … import` in the syntax tree, resolved
    against import roots (the folders a program puts on its path), a relative import against its
    package, and a script folder's own files first for a file outside any package;
  * TypeScript (`TypeScriptReader`): every import, export-from and dynamic import line, relative
    or under `@/` (the web's one path alias), resolved to a file by TypeScript's own suffixes;
  * Swift (`SwiftReader`): one Swift module sees all of its files without importing them, so a
    file depends on another when it names a type the other declares at its top level, or uses a
    function or constant the other declares at file scope; what it cannot resolve without a type
    checker it leaves out and counts, and its description names what it cannot see.

The text they read comes from `Checkout`: one tree's files, a commit's or the working tree's,
through `repo_tree.py`. A tool may read which tests cover a change with them, and the coupling gate
measures the graph they make. No regular
expressions: each reader walks the text itself, skipping comments and string literals where the
language has them (Swift's by `SwiftText`: nested block comments, raw and multi-line strings, and
interpolations, which are code).

Each reader also says which NAMES a file uses, for the coupling gate's edit sites: Python
through the names its imports bind (`PythonReader.referenced`, followed through re-exports by
`origin`), Swift through the types it names and the aliases they are (`SwiftReader.aliases`,
`raw_values`), TypeScript through what each file imports and declares at its top level
(`TypeScriptReader.surface`, followed through re-exports by `origin`). A name in a comment or a
string literal is never a use. Python says too where each use stands (`PythonReader.uses`, each
with the syntax it sits in, `ancestry`) and what a callee is through the file's imports, ours or
another package's (`dotted`: `select` is `sqlalchemy.select` after `from sqlalchemy import select`).
"""
from __future__ import annotations

import ast
import functools
import pathlib
import warnings
from abc import ABC, abstractmethod
from collections.abc import Iterator, Mapping, MutableMapping, Sequence
from enum import StrEnum
from typing import ClassVar, NamedTuple

from regression_linter.readers.repo_tree import RepoTree

#: A file's path from the repository root, with `/` between parts.
Path = str
PY, INIT = ".py", "__init__.py"
#: The suffixes a TypeScript specifier may leave off, in TypeScript's order, then an index file.
TS_SUFFIXES = (".ts", ".tsx", ".d.ts", ".mts", ".js", ".mjs")
TS_INDEX = ("/index.ts", "/index.tsx")
#: The web's one path alias (`tsconfig.json` `paths`), and what it stands for.
TS_ALIAS = "@/"
TS_KEYWORDS = ("from", "import", "require")
QUOTES = "\"'`"
SWIFT_BLOCK_STRING = '"""'
#: The keywords that open a Swift type declaration, followed by its name.
SWIFT_DECLARING = frozenset({"class", "struct", "enum", "protocol", "actor", "typealias"})
#: The words that may stand before a Swift declaration's keyword, besides its attributes.
SWIFT_MODIFIERS = frozenset({"public", "package", "internal", "open", "private", "fileprivate", "final",
                             "nonisolated", "static", "lazy", "dynamic", "override", "mutating", "nonmutating",
                             "indirect", "convenience", "required", "weak", "unowned", "optional"})
#: The modifiers that keep a declaration at file scope to its own file.
SWIFT_FILE_PRIVATE = frozenset({"private", "fileprivate"})
#: The marks a Swift closure's parameter follows: its opening, a comma, a capture list.
SWIFT_LIST_STARTS = frozenset({"(", ",", "{", "]"})
#: The brackets that open and close a nesting, the same in Swift and TypeScript.
OPENERS, CLOSERS = frozenset("([{"), frozenset(")]}")
#: How many tokens a `for` loop's pattern, or a closure's signature before its `in`, is read over.
SWIFT_SIGNATURE_REACH = 64
#: The keywords that open a TypeScript top-level statement: where one declaration's text ends at the
#: latest, when it has no semicolon.
TS_STATEMENTS = frozenset({"export", "import", "type", "const", "let", "var", "function", "interface",
                           "class", "enum", "declare", "async"})
#: The TypeScript declarations whose text can hold a closed set's members.
TS_HOLDING = frozenset({"type", "const", "let", "var", "enum"})
#: How many texts `Comments.strip_c` keeps its answer for: every TypeScript and Swift file of two
#: trees (a change's base and its head), each read with its strings and without.
STRIPPED_KEPT = 2048
#: Every ASCII character that cannot be part of a C-family identifier, as a space: `Tokens.words`.
WORD_GAPS = str.maketrans({c: " " for c in map(chr, range(128)) if not (c.isalnum() or c in "_$")})
#: The words after which a `[` opens a literal: after any other word it subscripts what the word names.
LITERAL_AFTER = frozenset({"return", "in", "of", "case", "await", "yield", "throw", "try", "else", "where", "is"})
#: The marks after which a `[` subscripts or types what stands before it (`x[0]`, `f()[0]`, `x?[0]`).
SUBSCRIPT_AFTER = frozenset({")", "]", "?", "!", "."})
#: The words that make a Swift `case` a pattern in a condition, not a switch's label (`if case .a = x`).
SWIFT_CONDITIONS = frozenset({"if", "guard", "while", "for"})
#: The marks a subject of a comparison is written with, between its words (`self.kind`, `a?.b`).
SUBJECT_MARKS = frozenset({".", "?", "!"})
#: The marks a Swift `switch`'s subject may hold before its body's `{`: a subject's, and brackets.
SWITCH_SUBJECT = SUBJECT_MARKS | frozenset("([")
#: The marks that may stand before `==` without making it another operator (`!=`, `<=`, `>=`, `===`).
NOT_EQUALITY = frozenset({"=", "!", "<", ">"})
#: The functions a Python catch-all raises through by name (`CatchAll.LOUD`): `typing.assert_never`. A
#: `raise` statement is read from the syntax tree; any other function that raises is not known.
PYTHON_RAISING = frozenset({"assert_never"})
#: The words a Swift catch-all raises with (`CatchAll.LOUD`): `throw`, and the two traps a release build
#: keeps. `assertionFailure` is none: a release build drops it and falls through.
SWIFT_RAISING = frozenset({"throw", "fatalError", "preconditionFailure"})
#: The word a TypeScript catch-all raises with (`CatchAll.LOUD`); a `never` check that does not throw is
#: no raise, and a call to a function that throws is not read into.
TS_RAISING = frozenset({"throw"})
#: The words that leave a Swift or TypeScript arm other than by raising: one anywhere in an arm makes
#: it silent, even inside a closure or a loop of its own.
ESCAPING = frozenset({"return", "break", "continue", "fallthrough"})


class Lexeme(StrEnum):
    """What one token of C-family source is."""
    WORD = "word"  # an identifier or a keyword
    TEXT = "text"  # a string literal's contents, or a Swift name written in backticks
    MARK = "mark"  # one character of punctuation


class SwiftWord(StrEnum):
    """The Swift keywords `ScopeReading` acts on: each declares a name, or opens a list of
    parameters or of a pattern's bindings. Swift's own vocabulary, closed here so the reader's
    dispatch is one `match`."""
    FUNC = "func"
    LET = "let"
    VAR = "var"
    INIT = "init"
    SUBSCRIPT = "subscript"
    CASE = "case"
    FOR = "for"
    IN = "in"


#: One token: what it is, its text, and the brace depth it sits at (a brace sits outside itself).
Token = tuple[Lexeme, str, int]
#: A first-party Python module, or a name in one: (its file, None) or (its file, the name).
Binding = tuple[Path, str | None]
#: Where a Python expression stands: the syntax node it is a child of, and that node's field it is in.
Place = tuple[ast.AST, str]


class Use(NamedTuple):
    """One use, in a Python file's code, of a name in a module of the reader's set: a `Name` an
    import bound to it, or an `Attribute` on a module (`PythonReader.uses`)."""
    #: The module and the name there, as the file's imports bind it; `PythonReader.origin` follows it
    #: to where the name is defined.
    named: tuple[Path, str]
    #: The expression that names it.
    node: ast.expr


class Tokens:
    """C-family source (TypeScript, Swift) as tokens, its comments dropped: enough to read import
    lists and declarations, never a parser."""

    @staticmethod
    def of(text: str) -> list[Token]:
        return Tokens.lex(Comments.strip_c(text, keep_strings=True))

    @staticmethod
    def of_swift(text: str) -> list[Token]:
        """Swift source as tokens, its comments and the text of its strings gone (`SwiftText`)."""
        return Tokens.lex(Comments.strip_swift(text))

    @staticmethod
    def lex(code: str) -> list[Token]:
        """`code`, its comments already gone, as tokens."""
        return Tokens.located(code)[0]

    @staticmethod
    def located(code: str) -> tuple[list[Token], list[int]]:
        """`code`, its comments already gone (their newlines kept), as tokens, and the line each one
        starts on, counted from 1."""
        out: list[Token] = []
        lines: list[int] = []
        depth, at, n, line = 0, 0, len(code), 1
        while at < n:
            ch = code[at]
            if ch.isalpha() or ch in "_$" or ch.isdigit():
                end = at + 1
                while end < n and (code[end].isalnum() or code[end] in "_$"):
                    end += 1
                if not ch.isdigit():
                    out.append((Lexeme.WORD, code[at:end], depth))
                    lines.append(line)
                at = end
            elif ch in QUOTES:
                end = Comments.string_end(code, at)
                quotes = len(SWIFT_BLOCK_STRING) if code.startswith(SWIFT_BLOCK_STRING, at) else 1
                out.append((Lexeme.TEXT, code[at + quotes:max(at + quotes, end - quotes)], depth))
                lines.append(line)
                line += code.count("\n", at, end)
                at = end
            elif ch.isspace():
                line += ch == "\n"
                at += 1
            else:
                if ch == "}":
                    depth = max(0, depth - 1)
                out.append((Lexeme.MARK, ch, depth))
                lines.append(line)
                if ch == "{":
                    depth += 1
                at += 1
        return out, lines

    @staticmethod
    def words(text: str) -> frozenset[str]:
        """Every identifier-shaped word of `text`, comments and strings included: a cheap superset,
        to tell whether a file can name something at all before it is read closely."""
        return frozenset(text.translate(WORD_GAPS).split())

    @staticmethod
    def texts(tokens: Sequence[Token]) -> frozenset[str]:
        return frozenset(text for kind, text, _ in tokens if kind is Lexeme.TEXT)


class Checkout:
    """One tree's files and their text: a commit's, read through `RepoTree` across every gitlink;
    or, with no commit, the working tree's: the files git tracks (its index) that are on the disk,
    as they are there. A file git does not track is not in it until it is added."""

    def __init__(self, tree: RepoTree, sha: str | None = None) -> None:
        self.tree, self.sha = tree, sha

    @functools.cached_property
    def files(self) -> tuple[Path, ...]:
        """Every file of the tree, by path from the repository's root."""
        if self.sha is None:
            return tuple(p for p in self.tree.files() if (self.tree.root / p).is_file())
        return self.tree.files(self.sha)

    def texts(self, paths: Sequence[Path]) -> dict[Path, str]:
        """Each path's text, as UTF-8 with anything else replaced; a path the tree does not have is
        absent from the answer."""
        if self.sha is None:
            return {p: (self.tree.root / p).read_text(encoding="utf-8", errors="replace")
                    for p in paths if (self.tree.root / p).is_file()}
        read = self.tree.read_all(self.sha, paths)
        return {p: data.decode("utf-8", errors="replace") for p, data in read.items()}


class PythonReader:
    """Python files, by module name under import roots, and what each one imports."""

    def __init__(self, texts: Mapping[Path, str], roots: Sequence[Path],
                 parsed: MutableMapping[Path, ast.Module | None] | None = None) -> None:
        """`parsed`, when given, is a cache of syntax trees this reader shares with other readers of
        the same tree's files; with none, it keeps its own."""
        self.texts, self.roots = texts, tuple(roots)
        self.parsed: MutableMapping[Path, ast.Module | None] = {} if parsed is None else parsed
        self.passed_on: dict[Path, Mapping[str, Binding]] = {}
        self.used: dict[Path, tuple[Use, ...]] = {}
        self.places: dict[Path, Mapping[ast.AST, Place]] = {}
        self.dotted_names: dict[Path, Mapping[str, str]] = {}
        self.packages = frozenset(str(pathlib.PurePosixPath(p).parent) for p in texts
                                  if pathlib.PurePosixPath(p).name == INIT)
        self.by_name: dict[tuple[Path, str], Path] = {}
        for path in texts:
            for root in self.roots_of(path):
                name = self.name_under(path, root)
                if name is not None:
                    self.by_name.setdefault((root, name), path)

    def roots_of(self, path: Path) -> tuple[Path, ...]:
        """Where `path`'s imports are looked for: its own folder first when it is in no package."""
        folder = str(pathlib.PurePosixPath(path).parent)
        return self.roots if folder in self.packages else (folder, *self.roots)

    @staticmethod
    def name_under(path: Path, root: Path) -> str | None:
        """`path`'s dotted module name under `root`; None when it is not under it."""
        p, r = pathlib.PurePosixPath(path), pathlib.PurePosixPath(root)
        if r not in p.parents:
            return None
        parts = p.relative_to(r).with_suffix("").parts
        return ".".join(parts[:-1] if p.name == INIT else parts) or None

    def package_of(self, path: Path) -> list[str]:
        """The dotted parts of the package `path` is in, under the first root that names it."""
        for root in self.roots:
            name = self.name_under(path, root)
            if name is not None:
                parts = name.split(".")
                return parts if pathlib.PurePosixPath(path).name == INIT else parts[:-1]
        return []

    def candidates(self, path: Path, node: ast.AST) -> Iterator[str]:
        """The dotted names an import statement may mean, longest first."""
        match node:
            case ast.Import(names=names):
                yield from (a.name for a in names)
            case ast.ImportFrom(module=module, names=names, level=level):
                base = self.package_of(path)
                if level:
                    base = base[:len(base) - level + 1]
                full = ".".join([*(base if level else []), *([module] if module else [])])
                yield from (f"{full}.{a.name}" if full else a.name for a in names)
                if full:
                    yield full

    def imports(self, path: Path) -> frozenset[Path]:
        """The files of this set that `path` imports, anywhere in it."""
        tree = self.tree(path)
        if tree is None:
            return frozenset()
        found: set[Path] = set()
        roots = self.roots_of(path)
        for node in ast.walk(tree):
            for name in self.candidates(path, node):
                hit = self.resolve(name, roots)
                if hit is not None and hit != path:
                    found.add(hit)
        return frozenset(found)

    def resolve(self, name: str, roots: Sequence[Path]) -> Path | None:
        """The file a dotted name is, or the nearest package above it, under the first root."""
        while name:
            for root in roots:
                hit = self.by_name.get((root, name))
                if hit is not None:
                    return hit
            name = name.rpartition(".")[0]
        return None

    def graph(self) -> dict[Path, frozenset[Path]]:
        return {p: self.imports(p) for p in self.texts}

    def tree(self, path: Path) -> ast.Module | None:
        """`path`'s syntax tree, parsed once; None when it does not parse. What the compiler warns of
        in the file's text (an invalid escape in a string) is the file's, and is not repeated here."""
        if path not in self.parsed:
            try:
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore", category=DeprecationWarning)
                    warnings.simplefilter("ignore", category=SyntaxWarning)
                    self.parsed[path] = ast.parse(self.texts[path])
            except SyntaxError:
                self.parsed[path] = None
        return self.parsed[path]

    def module(self, path: Path, dotted: str) -> Path | None:
        """The file a dotted module name is, as `path` imports it; None for none of this set."""
        for root in self.roots_of(path):
            hit = self.by_name.get((root, dotted))
            if hit is not None:
                return hit
        return None

    def submodule(self, package: Path, name: str) -> Path | None:
        """The module `name` of the package whose `__init__.py` is `package`; None for a module."""
        p = pathlib.PurePosixPath(package)
        if p.name != INIT:
            return None
        hits = (str(p.parent / f"{name}{PY}"), str(p.parent / name / INIT))
        return next((h for h in hits if h in self.texts), None)

    def bound(self, path: Path, statements: Sequence[ast.AST]) -> dict[str, Binding]:
        """What each name the import statements among `statements` bind stands for, where it is a
        module of this set or a name in one."""
        found: dict[str, Binding] = {}
        for node in statements:
            match node:
                case ast.Import(names=names):
                    for a in names:
                        name = a.asname or a.name.split(".")[0]
                        hit = self.module(path, a.name if a.asname else name)
                        if hit is not None:
                            found[name] = (hit, None)
                case ast.ImportFrom(module=module, names=names, level=level):
                    base = self.package_of(path)
                    full = ".".join([*(base[:len(base) - level + 1] if level else []), *([module] if module else [])])
                    for a in names:
                        sub = self.module(path, f"{full}.{a.name}" if full else a.name)
                        whole = self.module(path, full) if full else None
                        if sub is not None:
                            found[a.asname or a.name] = (sub, None)
                        elif whole is not None and a.name != "*":
                            found[a.asname or a.name] = (whole, a.name)
        return found

    def exported(self, path: Path) -> Mapping[str, Binding]:
        """What the imports at `path`'s top level bind: the names it passes on from other modules."""
        if path not in self.passed_on:
            tree = self.tree(path)
            self.passed_on[path] = self.bound(path, tree.body if tree is not None else [])
        return self.passed_on[path]

    def module_of(self, node: ast.AST, bound: Mapping[str, Binding]) -> Path | None:
        """The module an expression is (`models`, `node.models`); None for anything else."""
        match node:
            case ast.Name(id=name) if name in bound and bound[name][1] is None:
                return bound[name][0]
            case ast.Attribute(value=value, attr=attr):
                outer = self.module_of(value, bound)
                return None if outer is None else self.submodule(outer, attr)
        return None

    def referenced(self, path: Path) -> frozenset[tuple[Path, str]]:
        """Each name in a module of this set that `path`'s code uses: a `Name` an import bound to it,
        or an `Attribute` on a module. A string, a comment or an import alone uses nothing."""
        return frozenset(use.named for use in self.uses(path))

    def uses(self, path: Path) -> tuple[Use, ...]:
        """Each use `referenced` counts, one per expression, in the order the syntax tree is walked;
        read once."""
        if path not in self.used:
            tree = self.tree(path)
            nodes = list(ast.walk(tree)) if tree is not None else []
            bound = self.bound(path, nodes)
            found: list[Use] = []
            for node in nodes:
                match node:
                    case ast.Name(id=name) if name in bound:
                        module, member = bound[name]
                        if member is not None:
                            found.append(Use(named=(module, member), node=node))
                    case ast.Attribute(value=value, attr=attr):
                        module = self.module_of(value, bound)
                        if module is not None and self.submodule(module, attr) is None:
                            found.append(Use(named=(module, attr), node=node))
            self.used[path] = tuple(found)
        return self.used[path]

    def ancestry(self, path: Path, node: ast.AST) -> Iterator[Place]:
        """Each syntax node `node`, an expression of `path`'s tree, stands in, the nearest first, with
        the field of it that holds the one below."""
        if path not in self.places:
            tree = self.tree(path)
            places: dict[ast.AST, Place] = {}
            for parent in ast.walk(tree) if tree is not None else []:
                for field, value in ast.iter_fields(parent):
                    for child in PythonReader.listed(value):
                        match child:
                            case ast.AST():
                                places[child] = (parent, field)
            self.places[path] = places
        place = self.places[path].get(node)
        while place is not None:
            yield place
            place = self.places[path].get(place[0])

    @staticmethod
    def listed(value: object) -> list[object]:
        """A syntax node's field as the items it holds: a list field's, or any other field's one value."""
        match value:
            case list():
                return value
        return [value]

    def dotted(self, path: Path, node: ast.expr) -> str | None:
        """The dotted name an expression of `path` stands for through its imports, of any package:
        `select` after `from sqlalchemy import select` is `sqlalchemy.select`, `sa.select` after
        `import sqlalchemy as sa` is too. None for a name no absolute import binds, or anything else."""
        if path not in self.dotted_names:
            tree = self.tree(path)
            names: dict[str, str] = {}
            for statement in ast.walk(tree) if tree is not None else []:
                match statement:
                    case ast.Import(names=aliases):
                        for a in aliases:
                            top = a.name.split(".")[0]
                            names[a.asname or top] = a.name if a.asname else top
                    case ast.ImportFrom(module=str(module), names=aliases, level=0):
                        names |= {a.asname or a.name: f"{module}.{a.name}" for a in aliases if a.name != "*"}
            self.dotted_names[path] = names
        match node:
            case ast.Name(id=name):
                return self.dotted_names[path].get(name)
            case ast.Attribute(value=value, attr=attr):
                outer = self.dotted(path, value)
                return None if outer is None else f"{outer}.{attr}"
        return None

    def origin(self, module: Path, name: str) -> tuple[Path, str]:
        """Where `name` of `module` is defined: followed through every module that only imports it
        and passes it on."""
        seen: set[tuple[Path, str]] = set()
        while (module, name) not in seen:
            seen.add((module, name))
            passed = self.exported(module).get(name)
            if passed is None or passed[1] is None:
                break
            module, name = passed[0], passed[1]
        return module, name


class ModuleSurface(NamedTuple):
    """What one TypeScript file takes from others and gives them, read from its top level."""
    #: Each name a named import binds: (the specifier, the name exported there).
    imports: Mapping[str, tuple[str, str]]
    #: Each name an `import * as` binds, and its specifier.
    namespaces: Mapping[str, str]
    #: Each name the file exports: (the specifier it re-exports from, or None for its own binding;
    #: the name there or here).
    exports: Mapping[str, tuple[str | None, str]]
    #: The specifiers of `export * from`.
    everything_from: tuple[str, ...]
    #: Every name the file declares at its top level.
    declared: frozenset[str]
    #: For each `type`, `const` or `enum` it declares, the string literals its declaration holds, a
    #: `typeof` of another of its declarations followed.
    literals: Mapping[str, frozenset[str]]
    #: `(namespace, name)` for each `<namespace>.<name>` its code writes on an `import * as`.
    qualified: frozenset[tuple[str, str]]


class TypeScriptReader:
    """TypeScript files under one app root, and what each one imports."""

    def __init__(self, texts: Mapping[Path, str], app: Path) -> None:
        self.texts, self.app = texts, app
        self.surfaces: dict[Path, ModuleSurface] = {}
        self.lexed: dict[Path, tuple[list[Token], list[int]]] = {}

    def located(self, path: Path) -> tuple[list[Token], list[int]]:
        """`path`'s tokens, its strings kept (`Tokens.of`), and the line of each; read once."""
        if path not in self.lexed:
            self.lexed[path] = Tokens.located(Comments.strip_c(self.texts[path], keep_strings=True))
        return self.lexed[path]

    def surface(self, path: Path) -> ModuleSurface:
        """What `path` imports, exports and declares at its top level, read once."""
        if path not in self.surfaces:
            self.surfaces[path] = SurfaceReading(self.located(path)[0]).surface()
        return self.surfaces[path]

    def origin(self, path: Path, name: str) -> tuple[Path, str] | None:
        """The file that declares what `path` exports as `name`, and its name there, followed through
        every re-export; None when the trail leaves this set of files or ends in nothing."""
        seen: set[tuple[Path, str]] = set()
        todo = [(path, name)]
        while todo:
            at, wanted = todo.pop()
            if (at, wanted) in seen:
                continue
            seen.add((at, wanted))
            surface = self.surface(at)
            spec, there = surface.exports.get(wanted, (None, wanted))
            if spec is None and there in surface.declared:
                return at, there
            if spec is None and there in surface.imports:
                spec, there = surface.imports[there]
            if spec is not None:
                target = self.resolve(at, spec)
                todo += [(target, there)] if target is not None else []
                continue
            for star in surface.everything_from:
                target = self.resolve(at, star)
                todo += [(target, wanted)] if target is not None else []
        return None

    @staticmethod
    def specifiers(text: str) -> Iterator[str]:
        """Every string that follows `from`, `import` or `require` (with an optional parenthesis),
        outside comments."""
        code = Comments.strip_c(text, keep_strings=True)
        for keyword in TS_KEYWORDS:
            at = code.find(keyword)
            while at != -1:
                end = at + len(keyword)
                before_ok = at == 0 or not (code[at - 1].isalnum() or code[at - 1] in "_$.")
                rest = code[end:].lstrip(" \t\n(")
                if before_ok and rest[:1] in QUOTES:
                    close = rest.find(rest[0], 1)
                    if close > 0:
                        yield rest[1:close]
                at = code.find(keyword, end)

    def resolve(self, path: Path, spec: str) -> Path | None:
        if spec.startswith(TS_ALIAS):
            base = pathlib.PurePosixPath(self.app) / spec.removeprefix(TS_ALIAS)
        elif spec.startswith("."):
            base = pathlib.PurePosixPath(path).parent / spec
        else:
            return None
        parts: list[str] = []
        for part in base.parts:
            if part == "..":
                if parts:
                    parts.pop()
            elif part != ".":
                parts.append(part)
        stem = "/".join(parts)
        bare = stem.removesuffix(".js").removesuffix(".mjs")
        for candidate in (stem, *(bare + s for s in TS_SUFFIXES), *(stem + i for i in TS_INDEX)):
            if candidate in self.texts:
                return candidate
        return None

    def imports(self, path: Path) -> frozenset[Path]:
        hits = (self.resolve(path, s) for s in self.specifiers(self.texts[path]))
        return frozenset(h for h in hits if h is not None and h != path)

    def graph(self) -> dict[Path, frozenset[Path]]:
        return {p: self.imports(p) for p in self.texts}


class SurfaceReading:
    """One TypeScript file's tokens, read at their top level into its `ModuleSurface`: the import
    and export clauses, and the declarations. A statement inside a brace is never read."""

    def __init__(self, tokens: Sequence[Token]) -> None:
        self.tokens = tokens
        self.imports: dict[str, tuple[str, str]] = {}
        self.namespaces: dict[str, str] = {}
        self.exports: dict[str, tuple[str | None, str]] = {}
        self.everything_from: list[str] = []
        self.declared: set[str] = set()
        self.holding: dict[str, list[Token]] = {}

    def at(self, i: int) -> Token:
        """The token at `i`; an empty mark outside the file."""
        return self.tokens[i] if 0 <= i < len(self.tokens) else (Lexeme.MARK, "", 0)

    def starts(self, i: int) -> bool:
        """Whether the token at `i` is a word at the top level that no `.` makes a property."""
        kind, _, depth = self.at(i)
        return kind is Lexeme.WORD and depth == 0 and self.at(i - 1)[1] != "."

    def surface(self) -> ModuleSurface:
        i = 0
        while i < len(self.tokens):
            word = self.tokens[i][1]
            if self.starts(i) and word == "import":
                i = self.import_clause(i + 1)
            elif self.starts(i) and word == "export":
                i = self.export_clause(i + 1)
            elif self.starts(i) and word in TS_STATEMENTS:
                i = self.declaration(i)
            else:
                i += 1
        return ModuleSurface(imports=self.imports, namespaces=self.namespaces, exports=self.exports,
                             everything_from=tuple(self.everything_from), declared=frozenset(self.declared),
                             literals={name: self.literals(name, frozenset()) for name in self.holding},
                             qualified=self.qualified())

    def from_at(self, i: int) -> str | None:
        """The specifier of a `from "<specifier>"` at `i`; None when there is none."""
        return self.at(i + 1)[1] if self.at(i)[1] == "from" and self.at(i + 1)[0] is Lexeme.TEXT else None

    def import_clause(self, i: int) -> int:
        """After `import`: what its clause binds; the index after its specifier."""
        if self.at(i)[0] is Lexeme.MARK and self.at(i)[1] in ("(", "."):
            return i  # a dynamic import, or `import.meta`
        end = i
        while end < len(self.tokens) and self.from_at(end) is None and self.at(end)[0] is not Lexeme.TEXT:
            end += 1
        spec = self.from_at(end)
        if spec is None:
            return end + 1  # `import "<specifier>"`, for its effect alone
        clause = self.tokens[i:end]
        for name, local in self.items(clause):
            self.imports[local] = (spec, name)
        for j in range(len(clause) - 2):
            if clause[j][1] == "*" and clause[j + 1][1] == "as":
                self.namespaces[clause[j + 2][1]] = spec
        return end + 2

    def export_clause(self, i: int) -> int:
        """After `export`: what it passes on, by name or wholesale; the index after it. An exported
        declaration is read as any other."""
        if self.at(i)[1] == "type" and self.at(i + 1)[1] == "{":
            i += 1
        if self.at(i)[1] == "*":
            spec = self.from_at(i + 1)
            self.everything_from += [spec] if spec is not None else []
            return i + 1
        if self.at(i)[1] != "{":
            return i
        close = i
        while close < len(self.tokens) and self.at(close)[1] != "}":
            close += 1
        spec = self.from_at(close + 1)
        for name, exported in self.items(self.tokens[i:close + 1]):
            self.exports[exported] = (spec, name)
        return close + 1

    @staticmethod
    def items(clause: Sequence[Token]) -> list[tuple[str, str]]:
        """The `name` or `name as local` items between the braces of an import or export clause."""
        opened = next((j for j, t in enumerate(clause) if t[:2] == (Lexeme.MARK, "{")), len(clause))
        found: list[tuple[str, str]] = []
        words: list[str] = []
        for kind, word, _ in clause[opened + 1:]:
            if kind is not Lexeme.MARK:
                words.append(word)
                continue
            if len(words) > 1 and words[0] == "type" and words[1] != "as":
                words = words[1:]
            found += [(words[0], words[2] if len(words) > 2 and words[1] == "as" else words[0])] if words else []
            words = []
            if word == "}":
                break
        return found

    def declaration(self, i: int) -> int:
        """At a declaring keyword: the name it declares and, for one that can hold a closed set's
        members, its text to the statement's end; the index after what was read."""
        keyword, (kind, name, _) = self.tokens[i][1], self.at(i + 1)
        if kind is not Lexeme.WORD or keyword in ("declare", "async") or name == "enum":
            return i + 1  # a modifier, `const enum`, or no name: the next word is read on its own
        self.declared.add(name)
        if keyword not in TS_HOLDING:
            return i + 2
        end = self.statement_end(i + 2, braced=keyword == "enum")
        self.holding.setdefault(name, []).extend(self.tokens[i + 2:end])
        return end

    def statement_end(self, i: int, braced: bool) -> int:
        """Where the statement that runs on from `i` ends: after a braced body's closing brace, or at
        the first `;`, or the next statement's keyword, outside every bracket."""
        nesting = 0
        while i < len(self.tokens):
            kind, word, depth = self.tokens[i]
            mark = kind is Lexeme.MARK
            if mark and word in ("(", "["):
                nesting += 1
            elif mark and word in (")", "]"):
                nesting -= 1
            elif braced and mark and word == "}" and depth == 0:
                return i + 1
            ends = (mark and word == ";") or (word in TS_STATEMENTS and self.starts(i))
            if not braced and depth == 0 and nesting <= 0 and ends:
                return i
            i += 1
        return i

    def literals(self, name: str, seen: frozenset[str]) -> frozenset[str]:
        """The string literals of `name`'s declarations, with those of each declaration of this file
        it names by `typeof`."""
        held = self.holding.get(name, [])
        found = set(Tokens.texts(held))
        for (_, word, _), (kind, other, _) in zip(held, held[1:]):
            if word == "typeof" and kind is Lexeme.WORD and other not in seen | {name}:
                found |= self.literals(other, seen | {name})
        return frozenset(found)

    def qualified(self) -> frozenset[tuple[str, str]]:
        """`(namespace, name)` for each `<namespace>.<name>` written on a namespace import."""
        return frozenset((a[1], c[1]) for a, b, c in zip(self.tokens, self.tokens[1:], self.tokens[2:])
                         if a[1] in self.namespaces and a[0] is Lexeme.WORD and b[1] == "." and c[0] is Lexeme.WORD)


class Comments:
    """Source text with its comments, and optionally its string literals, blanked out."""

    @staticmethod
    @functools.lru_cache(maxsize=STRIPPED_KEPT)
    def strip_c(text: str, keep_strings: bool) -> str:
        """`//` and `/* */` comments replaced by spaces (newlines kept); string literals kept, or
        blanked too. A C-family lexer's first pass: enough to read names and imports. Kept for the
        last `STRIPPED_KEPT` texts, which each reader of the same file shares."""
        out: list[str] = []
        at, n = 0, len(text)
        while at < n:
            two = text[at:at + 2]
            ch = text[at]
            if two == "//":
                end = text.find("\n", at)
                end = n if end == -1 else end
                out.append(" " * (end - at))
                at = end
            elif two == "/*":
                end = text.find("*/", at + 2)
                end = n if end == -1 else end + 2
                out.append("".join(c if c == "\n" else " " for c in text[at:end]))
                at = end
            elif ch in QUOTES:
                end = Comments.string_end(text, at)
                piece = text[at:end]
                out.append(piece if keep_strings else "".join(c if c == "\n" else " " for c in piece))
                at = end
            else:
                out.append(ch)
                at += 1
        return "".join(out)

    @staticmethod
    @functools.lru_cache(maxsize=STRIPPED_KEPT)
    def strip_swift(text: str) -> str:
        """Swift source with its comments and the text of its string literals replaced by spaces
        (newlines kept), read by Swift's own rules (`SwiftText`). Kept like `strip_c`."""
        return SwiftText(text).stripped()

    @staticmethod
    def string_end(text: str, at: int) -> int:
        """The index after the string literal that opens at `at`, its escapes honoured; a Swift
        multi-line string (three quotes) runs to its three closing quotes."""
        if text.startswith(SWIFT_BLOCK_STRING, at):
            end = text.find(SWIFT_BLOCK_STRING, at + len(SWIFT_BLOCK_STRING))
            return len(text) if end == -1 else end + len(SWIFT_BLOCK_STRING)
        quote, i = text[at], at + 1
        while i < len(text):
            if text[i] == "\\":
                i += 2
                continue
            if text[i] == quote or (quote != "`" and text[i] == "\n"):
                return i + 1
            i += 1
        return len(text)


class SwiftText:
    """One Swift file's text with its comments and the text of its string literals blanked, by
    Swift's rules rather than C's: a block comment nests (`/* a /* b */ c */` is one comment); a
    string may be raw, its escapes and its end marked with as many `#` as open it (`#"…"#`); it may
    run over lines (`\"\"\"…\"\"\"`); and what it interpolates (`\\(…)`, `\\#(…)` in a raw string)
    is code, which stays, its own strings and comments blanked in turn."""

    def __init__(self, text: str) -> None:
        self.text = text
        self.out = list(text)

    def stripped(self) -> str:
        self.code(0, interpolated=False)
        return "".join(self.out)

    def blank(self, start: int, end: int) -> None:
        """Every character from `start` to `end` a space, but a newline."""
        for i in range(start, end):
            if self.out[i] != "\n":
                self.out[i] = " "

    def hashes(self, at: int) -> int | None:
        """How many `#` open the raw string at `at`; None when no string opens there."""
        end = at
        while end < len(self.text) and self.text[end] == "#":
            end += 1
        return end - at if self.text.startswith('"', end) else None

    def code(self, at: int, interpolated: bool) -> int:
        """Code from `at`, its comments and strings blanked, to the end of the text; or, when
        `interpolated`, to the `)` that closes the interpolation it is in, whose index it returns."""
        text, n, nesting = self.text, len(self.text), 0
        while at < n:
            ch = text[at]
            if ch == "/" and text.startswith("//", at):
                end = text.find("\n", at)
                end = n if end == -1 else end
                self.blank(at, end)
                at = end
            elif ch == "/" and text.startswith("/*", at):
                at = self.block_comment(at)
            elif ch == '"' or (ch == "#" and self.hashes(at) is not None):
                at = self.string(at)
            elif ch == "(":
                nesting, at = nesting + 1, at + 1
            elif ch == ")" and interpolated and nesting == 0:
                return at
            elif ch == ")":
                nesting, at = nesting - 1, at + 1
            else:
                at += 1
        return at

    def block_comment(self, at: int) -> int:
        """Blanks the block comment that opens at `at`, every comment nested in it included; the
        index after it."""
        text, n, depth, i = self.text, len(self.text), 0, at
        while i < n:
            if text.startswith("/*", i):
                depth, i = depth + 1, i + 2
            elif text.startswith("*/", i):
                depth, i = depth - 1, i + 2
                if depth == 0:
                    break
            else:
                i += 1
        self.blank(at, i)
        return i

    def string(self, at: int) -> int:
        """Blanks the string literal that opens at `at`, its interpolations kept as code; the index
        after it. A one-line string left open ends at its line's end."""
        text, n = self.text, len(self.text)
        raw = self.hashes(at) or 0
        multi = text.startswith(SWIFT_BLOCK_STRING, at + raw)
        close = (SWIFT_BLOCK_STRING if multi else '"') + "#" * raw
        escape = "\\" + "#" * raw
        i, start = at + raw + (len(SWIFT_BLOCK_STRING) if multi else 1), at
        while i < n:
            if text.startswith(escape, i) and text.startswith("(", i + len(escape)):
                self.blank(start, i + len(escape))
                i = self.code(i + len(escape) + 1, interpolated=True) + 1
                start = i
            elif text.startswith(escape, i):
                i += len(escape) + 1
            elif text.startswith(close, i):
                self.blank(start, i + len(close))
                return i + len(close)
            elif text[i] == "\n" and not multi:
                break
            else:
                i += 1
        self.blank(start, min(i, n))
        return min(i, n)


class SwiftScope(NamedTuple):
    """What one Swift file declares and uses of the names a module declares at file scope."""
    #: Each `func`, `let` and `var` it declares at file scope: outside every brace and bracket.
    own: frozenset[str]
    #: Those another file of the module can use: declared neither `private` nor `fileprivate`.
    shared: frozenset[str]
    #: Every name it declares anywhere else: a member, a parameter, a local, a pattern's binding, a
    #: case.
    local: frozenset[str]
    #: Every name its code uses: a word in no comment or string's text that declares nothing, follows
    #: no `.` and no `@`, and is no argument label.
    used: frozenset[str]
    #: Every name its code writes under its module's name (`Shop.name`): the file-scope
    #: declaration, whatever else in the file shares the name.
    qualified: frozenset[str]


class Resolved(NamedTuple):
    """What one Swift file's uses of file-scope names come to."""
    #: The other files it depends on: each the one file that declares a name it uses.
    files: frozenset[Path]
    #: The names it uses that only a type checker could resolve, so are left out of `files`.
    unresolved: frozenset[str]


class TokenWalk:
    """A file's tokens, read by their index: the base of each reader that walks Swift's or
    TypeScript's tokens one by one (`ScopeReading`, `ListingReading`)."""

    def __init__(self, tokens: Sequence[Token]) -> None:
        self.tokens = tokens

    def at(self, i: int) -> Token:
        """The token at `i`; an empty mark outside the file."""
        return self.tokens[i] if 0 <= i < len(self.tokens) else (Lexeme.MARK, "", 0)

    def word(self, i: int) -> str | None:
        """The word at `i`; None for a mark, a string or nothing."""
        kind, text, _ = self.at(i)
        return text if kind is Lexeme.WORD else None

    def mark(self, i: int) -> str:
        """The mark at `i`; empty for a word, a string or nothing."""
        kind, text, _ = self.at(i)
        return text if kind is Lexeme.MARK else ""

    def text(self, i: int) -> str | None:
        """The text of the string literal at `i`; None for anything else."""
        kind, text, _ = self.at(i)
        return text if kind is Lexeme.TEXT else None


class ScopeReading(TokenWalk):
    """One Swift file's tokens, read into its `SwiftScope`: where a name is declared, and where it
    is used. Never a parser; the punctuation it compares is Swift's own syntax."""

    def __init__(self, tokens: Sequence[Token], module: str | None) -> None:
        """`module`: the module's name, which a use may be written under (`Shop.name`)."""
        super().__init__(tokens)
        self.module = module
        self.inside = ScopeReading.brackets(tokens)
        self.declaring: set[int] = set()
        self.own: set[str] = set()
        self.shared: set[str] = set()
        self.local: set[str] = set()

    @staticmethod
    def brackets(tokens: Sequence[Token]) -> list[str]:
        """For each token, the bracket it sits directly in (`(`, `[` or `{`); empty at file scope.
        A bracket sits outside itself."""
        opened: list[str] = []
        found: list[str] = []
        for kind, text, _ in tokens:
            if kind is Lexeme.MARK and text in CLOSERS and opened:
                opened.pop()
            found.append(opened[-1] if opened else "")
            if kind is Lexeme.MARK and text in OPENERS:
                opened.append(text)
        return found

    def scope(self) -> SwiftScope:
        for i in range(len(self.tokens)):
            if self.after_dot(i):
                continue  # `.init(…)`, `x.for`: a member, never a keyword
            match self.word(i):
                case SwiftWord.FUNC:
                    self.declare(i + 1, i)
                    self.parameters(self.signature(i + 2))
                case SwiftWord.LET | SwiftWord.VAR:
                    self.binding(i)
                case SwiftWord.INIT | SwiftWord.SUBSCRIPT:
                    self.parameters(self.signature(i + 1))
                case SwiftWord.CASE:
                    self.cases(i + 1)
                case SwiftWord.FOR:
                    self.loop(i)
                case SwiftWord.IN:
                    self.closure(i)
        uses = [(i, word) for i in range(len(self.tokens)) if (word := self.word(i)) is not None and self.uses(i)]
        return SwiftScope(own=frozenset(self.own), shared=frozenset(self.shared), local=frozenset(self.local),
                          used=frozenset(word for i, word in uses if not self.after_dot(i)),
                          qualified=frozenset(word for i, word in uses if self.after_dot(i)))

    def after_dot(self, i: int) -> bool:
        """Whether the token at `i` is a member: after a `.` that ends no range operator (`...`)."""
        return self.mark(i - 1) == "." and self.mark(i - 2) != "."

    def uses(self, i: int) -> bool:
        """Whether the word at `i` uses a name: it declares nothing, follows no `.` (a member) but its
        module's name's, follows no `@` (an attribute), and is no argument label."""
        member = self.after_dot(i) and not (self.module is not None and self.word(i - 2) == self.module)
        return not (i in self.declaring or member or self.mark(i - 1) == "@" or self.label(i))

    def label(self, i: int) -> bool:
        """Whether the word at `i`, directly in a `(`, is an argument label or a parameter name: before
        a `:`, after the list's opening, a comma or an outer label (`f(name: x)`, `(_ name: T)`); or
        an outer label before its parameter's name (`(label name: T)`)."""
        if self.inside[i] != "(":
            return False
        listed = self.mark(i - 1) in ("(", ",")
        if self.mark(i + 1) == ":":
            return listed or self.word(i - 1) is not None
        return listed and self.word(i + 1) is not None and self.mark(i + 2) == ":"

    def declare(self, i: int, keyword: int) -> None:
        """The word at `i` is the name the `func`, `let` or `var` at `keyword` declares: at file scope
        when the keyword is outside every brace and bracket, kept to the file when it is private."""
        name = self.word(i)
        if name is None:
            return
        if self.inside[keyword]:
            self.bind(i)
            return
        self.declaring.add(i)
        self.own.add(name)
        if not self.modifiers(keyword) & SWIFT_FILE_PRIVATE:
            self.shared.add(name)

    def bind(self, i: int) -> None:
        """The word at `i` declares a name anywhere but at file scope."""
        name = self.word(i)
        if name is not None:
            self.declaring.add(i)
            self.local.add(name)

    def modifiers(self, keyword: int) -> frozenset[str]:
        """The modifiers of the declaration whose keyword is at `keyword`, walked back over its
        attributes (`@MainActor`, `@available(…)`); `private(set)` limits a setter, not the name."""
        found: set[str] = set()
        j = keyword - 1
        while j >= 0:
            if self.mark(j) == ")":
                j = self.opening(j) - 1
                continue
            word = self.word(j)
            if word is not None and self.mark(j - 1) == "@":
                j -= 2
            elif word in SWIFT_MODIFIERS:
                if self.mark(j + 1) != "(":
                    found.add(word)
                j -= 1
            else:
                break
        return frozenset(found)

    def step(self, i: int) -> int:
        """What the token at `i` does to the nesting: 1 for an opening bracket, -1 for a closing one."""
        mark = self.mark(i)
        return 1 if mark in OPENERS else -1 if mark in CLOSERS else 0

    def opening(self, close: int) -> int:
        """The index of the bracket the one at `close` closes; 0 when none does."""
        nesting = 0
        for j in range(close, -1, -1):
            nesting -= self.step(j)
            if nesting == 0:
                return j
        return 0

    def closing(self, open_: int) -> int:
        """The index of the bracket that closes the one at `open_`; the file's end when none does."""
        nesting = 0
        for j in range(open_, len(self.tokens)):
            nesting += self.step(j)
            if nesting == 0:
                return j
        return len(self.tokens)

    def signature(self, i: int) -> int | None:
        """The `(` that opens a declaration's parameters, at or after `i`: past a failable `?` or `!`
        and a generic clause (`<T: P>`); None when none opens there."""
        while self.mark(i) in ("?", "!"):
            i += 1
        nesting = 0
        while self.mark(i) == "<" or nesting > 0:
            nesting += 1 if self.mark(i) == "<" else -1 if self.mark(i) == ">" else 0
            i += 1
            if i >= len(self.tokens):
                return None
        return i if self.mark(i) == "(" else None

    def parameters(self, open_: int | None) -> None:
        """Binds each parameter's name in the list that opens at `open_`: a word at the list's own
        level directly before a `:` (`name: T`, `label name: T`, `_ name: T`)."""
        if open_ is None:
            return
        nesting = 0
        for i in range(open_, len(self.tokens)):
            nesting += self.step(i)
            if nesting == 0:
                return
            if nesting == 1 and self.word(i) is not None and self.mark(i + 1) == ":":
                self.bind(i)

    def binding(self, keyword: int) -> None:
        """The names a `let` or `var` declares: one (`let name`), or each a tuple or an enum case's
        pattern binds (`let (a, b)`, `case let .some(a)`)."""
        i = keyword + 1
        if self.word(i) is not None:
            self.declare(i, keyword)
            return
        if self.mark(i) == "." and self.word(i + 1) is not None:
            i += 2
        if self.mark(i) == "(":
            for j in range(i + 1, self.closing(i)):
                if self.word(j) is not None and not self.after_dot(j) and self.mark(j + 1) not in (":", "(", "."):
                    self.declare(j, keyword)

    def cases(self, i: int) -> None:
        """Binds each name the `case` before `i` lists, in an enum (`case a, b(Int), c = "c"`) or a
        switch (`case name:`); a pattern that opens with `.`, `let` or `(` binds through `binding`."""
        while self.word(i) is not None:
            self.bind(i)
            i += 1
            if self.mark(i) == "(":
                i = self.closing(i) + 1
            if self.mark(i) == "=":
                i += 1
                while self.mark(i) in ("-", "."):
                    i += 1  # a raw value's sign or decimal point: the literal itself is no token
            if self.mark(i) != ",":
                return
            i += 1

    def loop(self, keyword: int) -> None:
        """Binds the names a `for` loop's pattern declares, up to its `in`."""
        depth = self.at(keyword)[2]
        for i in range(keyword + 1, min(keyword + SWIFT_SIGNATURE_REACH, len(self.tokens))):
            if self.at(i)[2] != depth or self.word(i) == SwiftWord.IN:
                return
            if self.word(i) is not None and not self.after_dot(i) and self.mark(i + 1) != "(":
                self.bind(i)

    def closure(self, keyword: int) -> None:
        """Binds the parameters of the closure whose signature the `in` at `keyword` ends (`{ a, b in`,
        `{ (a: A) -> B in`, `{ [weak self] a in`); a `for` loop's `in` binds nothing here."""
        depth, start = self.at(keyword)[2], keyword - 1
        while start >= 0 and keyword - start < SWIFT_SIGNATURE_REACH and self.at(start)[2] >= depth:
            if self.word(start) == SwiftWord.FOR or self.mark(start) in ("}", ";"):
                return
            start -= 1
        if self.mark(start) != "{" or self.at(start)[2] != depth - 1:
            return
        first = self.closing(start + 1) + 1 if self.mark(start + 1) == "[" else start + 1
        for i in range(first, keyword):
            if self.word(i) is not None and self.mark(i - 1) in SWIFT_LIST_STARTS:
                self.bind(i)


class SwiftReader:
    """Swift files of one module, the types each declares at its top level and the functions and
    constants at its file scope, and the files each one depends on by naming or using them.

    A Swift module sees all of its files without importing them, so a file depends on another when
    its code names a type the other declares outside every brace, or uses a `func`, `let` or `var`
    the other declares there and does not keep to itself (`private`, `fileprivate`): a call, a read,
    a default value, the name written under its module's (`Shop.name`). A member (`x.name`),
    an argument label (`name:`), a declaration of the name
    (`func`, `let`, `var`, `case`) and text in a comment or a string (`SwiftText`) use nothing. An
    operator's name is punctuation, and an `@main` entry point is its type's static `main`, so
    neither is a file-scope name.

    A use it cannot resolve without a type checker it leaves out and counts (`left_out`): a name
    declared at file scope in more than one file (an overload), or one the using file also declares
    as a member, a parameter, a local or a case, which may be what the use means.

    What it still cannot see, a sentence each:
      * A member an `extension` in another file adds: a file that uses it names no type or
        file-scope name of that file, so the dependency on the extension's file is missed.
      * A member reached through a value (`x.name`, `.name`): with no type inferred, the dependency
        is drawn to the type's file only where the type is named.
      * A use, inside a type, of a member another file declares under the name of a file-scope
        function or constant: it is drawn to the file-scope declaration, which Swift would not pick.
      * A name written in backticks is not read, and both branches of an `#if` are read as if both
        were compiled.
    """

    def __init__(self, texts: Mapping[Path, str], module: str | None = None,
                 lexed: MutableMapping[Path, tuple[list[Token], list[int]]] | None = None) -> None:
        """`module`: the module's name, under which a file may write a file-scope name in full
        (`ShopOrders.orderID`); None when no use is written so. `lexed`, when given, is a cache
        of tokens this reader shares with other readers of the same tree's files."""
        self.texts, self.module = texts, module
        self.code = {p: Comments.strip_swift(t) for p, t in texts.items()}
        self.listed: dict[Path, list[tuple[str, int]]] = {}
        self.scopes: dict[Path, SwiftScope] = {}
        self.resolved: dict[Path, Resolved] = {}
        self.raw: dict[Path, dict[str, frozenset[str]]] = {}
        self.lexed: MutableMapping[Path, tuple[list[Token], list[int]]] = {} if lexed is None else lexed
        self.declared: dict[str, Path] = {}
        for path in sorted(texts):
            for name in self.declares(path):
                self.declared.setdefault(name, path)

    def located(self, path: Path) -> tuple[list[Token], list[int]]:
        """`path`'s tokens, its comments and strings' text gone (`Tokens.of_swift`), and the line of
        each; read once."""
        if path not in self.lexed:
            self.lexed[path] = Tokens.located(self.code[path])
        return self.lexed[path]

    def listing(self, path: Path) -> list[tuple[str, int]]:
        """`words` of `path`'s code, read once."""
        if path not in self.listed:
            self.listed[path] = list(self.words(self.code[path]))
        return self.listed[path]

    @staticmethod
    def words(code: str) -> Iterator[tuple[str, int]]:
        """Each identifier of `code`, with the brace depth it sits at."""
        depth, at, n = 0, 0, len(code)
        while at < n:
            ch = code[at]
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth = max(0, depth - 1)
            if ch.isalpha() or ch == "_":
                end = at
                while end < n and (code[end].isalnum() or code[end] == "_"):
                    end += 1
                yield code[at:end], depth
                at = end
                continue
            at += 1

    def declares(self, path: Path) -> list[str]:
        """The types `path` declares outside every brace: a nested type is its outer type's."""
        found: list[str] = []
        opened = False
        for word, depth in self.listing(path):
            if opened and depth == 0 and word[:1].isupper():
                found.append(word)
            opened = depth == 0 and word in SWIFT_DECLARING
        return found

    def names(self, path: Path) -> frozenset[str]:
        """The capitalised names `path`'s code uses."""
        return frozenset(w for w, _ in self.listing(path) if w[:1].isupper())

    def imports(self, path: Path) -> frozenset[Path]:
        """The files `path` depends on: each that declares a type it names, or the one file that
        declares a file-scope function or constant it uses."""
        hits = {self.declared.get(name) for name in self.names(path)} | self.values(path).files
        return frozenset(h for h in hits if h is not None and h != path)

    def graph(self) -> dict[Path, frozenset[Path]]:
        return {p: self.imports(p) for p in self.texts}

    def scope(self, path: Path) -> SwiftScope:
        """What `path` declares and uses of file-scope names, read once."""
        if path not in self.scopes:
            self.scopes[path] = ScopeReading(self.located(path)[0], self.module).scope()
        return self.scopes[path]

    @functools.cached_property
    def sharing(self) -> Mapping[str, frozenset[Path]]:
        """Each name declared at file scope where every file can use it, and the files that declare it."""
        found: dict[str, set[Path]] = {}
        for path in sorted(self.texts):
            for name in self.scope(path).shared:
                found.setdefault(name, set()).add(path)
        return {name: frozenset(paths) for name, paths in found.items()}

    def values(self, path: Path) -> Resolved:
        """Where each file-scope name `path` uses is declared: the one other file that does, or left
        out when it is declared at file scope in more than one file (`path` itself counting where
        it declares the name too), or when `path` also declares it anywhere else and does not write
        it under the module's name. A name only `path` declares is its own."""
        if path not in self.resolved:
            mine, files, unresolved = self.scope(path), set[Path](), set[str]()
            for name in mine.used | mine.qualified:
                declaring = self.sharing.get(name, frozenset()) | (frozenset({path}) if name in mine.own else frozenset())
                if declaring <= {path}:
                    continue
                if len(declaring) == 1 and (name in mine.qualified or name not in mine.local):
                    files |= declaring
                else:
                    unresolved.add(name)
            self.resolved[path] = Resolved(files=frozenset(files), unresolved=frozenset(unresolved))
        return self.resolved[path]

    def left_out(self) -> int:
        """The uses `values` leaves out, once per file and name, over every file."""
        return sum(len(self.values(p).unresolved) for p in self.texts)

    def aliases(self, namespace: Sequence[str]) -> dict[str, str]:
        """Each type these files declare at their top level as an alias of a type in `namespace`
        (`typealias Access = Components.Schemas.Access`), and the name it stands for there."""
        width = len(namespace)
        found: dict[str, str] = {}
        for path in sorted(self.texts):
            words = self.listing(path)
            for at in range(len(words) - width - 2):
                target = [w for w, _ in words[at + 2:at + 3 + width]]
                if words[at] == ("typealias", 0) and target[:width] == list(namespace):
                    found.setdefault(words[at + 1][0], target[width])
        return found

    def qualified(self, path: Path, namespace: Sequence[str]) -> frozenset[str]:
        """Each name `path`'s code writes in full under `namespace` (`Components.Schemas.Access`)."""
        words, width = [w for w, _ in self.listing(path)], len(namespace)
        return frozenset(words[at + width] for at in range(len(words) - width)
                         if words[at:at + width] == list(namespace))

    def raw_values(self, path: Path) -> dict[str, frozenset[str]]:
        """Each enum `path` declares at its top level whose raw values are `String`, and those values:
        a case's text where it gives one, its name where it does not. Read once."""
        if path in self.raw:
            return self.raw[path]
        tokens = Tokens.of(self.texts[path])
        found: dict[str, frozenset[str]] = {}
        for at in range(len(tokens) - 3):
            (_, keyword, depth), (kind, name, _), (_, colon, _), (_, raw, _) = tokens[at:at + 4]
            if keyword == "enum" and depth == 0 and kind is Lexeme.WORD and colon == ":" and raw == "String":
                found[name] = SwiftReader.cases(tokens, at + 4)
        self.raw[path] = found
        return found

    @staticmethod
    def cases(tokens: Sequence[Token], at: int) -> frozenset[str]:
        """The raw values of the top-level enum whose body opens at or after `at`: every `case` item
        directly inside it, until its closing brace."""
        return frozenset(SwiftReader.case_values(tokens, at, 0).values())

    @staticmethod
    def case_values(tokens: Sequence[Token], at: int, depth: int) -> dict[str, str]:
        """Each case of the enum declared at brace depth `depth` whose body opens at or after `at`, and
        its raw value: the case's text where it gives one, its name where it does not."""
        while at < len(tokens) and tokens[at][:2] != (Lexeme.MARK, "{"):
            at += 1
        values: dict[str, str] = {}
        at += 1
        while at < len(tokens) and tokens[at][2] > depth:
            kind, word, inside = tokens[at]
            at += 1
            if not (kind is Lexeme.WORD and word == "case" and inside == depth + 1):
                continue
            while at < len(tokens) and tokens[at][0] is not Lexeme.MARK:
                name, at = tokens[at][1], at + 1
                given = tokens[at + 1] if at + 1 < len(tokens) and tokens[at][1] == "=" else None
                values[name] = given[1] if given is not None and given[0] is Lexeme.TEXT else name
                at += 2 if given is not None else 0
                if at >= len(tokens) or tokens[at][1] != ",":
                    break
                at += 1
        return values

    def enums(self, path: Path) -> list[SwiftEnum]:
        """Every enum `path` declares, at any depth (`Components.Schemas.SourceProvider` is one): its
        name, whether its raw values are `String`, and its cases with their raw values."""
        if "enum" not in Tokens.words(self.texts[path]):
            return []
        tokens = Tokens.of(self.texts[path])
        found: list[SwiftEnum] = []
        for at in range(len(tokens) - 1):
            (kind, keyword, depth), (named, name, _) = tokens[at], tokens[at + 1]
            if kind is Lexeme.WORD and keyword == "enum" and named is Lexeme.WORD and (at == 0 or tokens[at - 1][1] != "."):
                raw = [t[1] for t in tokens[at + 2:at + 4]] == [":", "String"]
                found.append(SwiftEnum(name=name, strings=raw, cases=SwiftReader.case_values(tokens, at + 2, depth)))
        return found


class SwiftEnum(NamedTuple):
    """One enum a Swift file declares (`SwiftReader.enums`)."""
    name: str
    #: Whether its raw values are `String`: a closed set's shape.
    strings: bool
    #: Each case's name, and its raw value (its name where it gives none).
    cases: Mapping[str, str]


class ListingKind(StrEnum):
    """What kind of place lists the members of a closed set, so that adding a member may need an edit
    there: the kinds the coupling gate's enumeration sites are filed under. `ListingReading`
    finds the first three in Swift and TypeScript; a declaration is read apart."""
    BRANCH = "branch"            # a `match` or `switch` whose cases are members
    TABLE = "table"              # a literal holding two or more: elements, or a dictionary's or object's keys
    LADDER = "ladder"            # one subject compared with two or more: an `if` chain, or a literal's membership test
    DECLARATION = "declaration"  # the members written again by hand: an enum, a type, a class of another module


class CatchAll(StrEnum):
    """What a place's catch-all (`default`, `case _`, a last `else`) does with a value it does not list,
    read from the syntax of its arm. A catch-all that raises refuses the value, loudly; any other takes
    it, and a new member falls into it with nothing said: that silent arm is the catch-all, and a
    raising one is not."""
    SILENT = "silent"  # it returns, assigns, does nothing or falls through: a catch-all
    LOUD = "loud"      # it raises: `raise`, `assert_never(x)`, `throw`, `fatalError(…)`, `preconditionFailure(…)`


class Listing(NamedTuple):
    """One place in Swift or TypeScript code that lists values (`ListingReading`)."""
    kind: ListingKind
    #: The line it starts on: its `switch`, its chain's first `if`, its opening bracket.
    line: int
    #: Each value it lists, in order: a Swift case as written (`apple`, `SourceProvider.apple`), a
    #: TypeScript string literal's text, a TypeScript object's key.
    values: tuple[str, ...]
    #: What takes every value it does not list (`default`, `case _`, a last `else`), silent or loud;
    #: None when nothing does.
    caught: CatchAll | None


class Pattern(StrEnum):
    """What one item of a `case` label is (`ListingReading.pattern`)."""
    VALUE = "value"    # one value: `.apple`, `"apple"`
    CATCH = "catch"    # every value: `_`, `let x`
    ABSENT = "absent"  # no value of the set: `nil`, `null`, `undefined`, a guarded `_`
    OTHER = "other"    # anything else (`.some(x)`, `let x as T`): the switch lists no set's values


class CWord(StrEnum):
    """The keywords `ListingReading` acts on, Swift's and TypeScript's alike: their own vocabulary,
    closed here so its dispatch is one `match`."""
    SWITCH = "switch"
    CASE = "case"
    DEFAULT = "default"
    IF = "if"
    ELSE = "else"
    WHERE = "where"
    LET = "let"
    VAR = "var"
    NIL = "nil"
    NULL = "null"
    UNDEFINED = "undefined"


class ListingReading(TokenWalk, ABC):
    """One Swift or TypeScript file's tokens, read for the places that list values (`Listing`). Never a
    parser: the brackets are matched, and each language says what a value, a case's pattern, an `if`'s
    condition and an object's key look like. What it reads, the same in both:

      * BRANCH: a `switch` whose every case pattern is a value, a catch-all (`_`, `let x`) or no value
        (`nil`, `null`); `default:` is a catch-all. One pattern of any other shape (`.some(x)`,
        `let e as T`, a tuple) and the switch lists no values.
      * TABLE: an array or Swift dictionary literal whose every element or key is a value, or a
        TypeScript object (or object type) whose every item is `key: …`, two or more. A `[` after a
        word other than `LITERAL_AFTER`'s, or after `SUBSCRIPT_AFTER`'s marks, is a subscript.
      * LADDER: an `if`/`else if` chain whose conditions compare one subject with two values or more
        (`x == .a`, `x === "a"`, either way round, joined by anything), its last `else` a catch-all;
        or a literal of values whose `contains`/`includes` is called (`[.a, .b].contains(x)`).

    A catch-all's arm (`default:`'s or `case _:`'s statements to the next label, a last `else`'s body)
    is LOUD (`CatchAll`) when one of the language's raising words (`raising`) stands at its own level,
    or inside the one block that is its whole body, and no word of `ESCAPING` stands anywhere in it;
    SILENT otherwise.

    What it cannot see, a sentence each: a comparison outside an `if` chain's condition (a ternary, a
    `return a == .x || a == .y`), and a `guard` or `if case`; a switch over a value bound to a name
    first is read, but a switch whose cases are values held in names is not; a literal built in
    pieces (a spread, `+`); and in Swift, both branches of an `#if` are read. Of a catch-all's arm: a
    raise nested deeper than its own level (in an `if`) is not read, so an arm that raises on every
    path through an `if` is silent; a `return` anywhere in the arm, even in a closure, makes it silent;
    and a call to a function that raises (`assertNever(x)`) is no raise."""

    #: The method a membership test calls on a literal of values.
    member_test: ClassVar[str]
    #: The words a catch-all's arm raises with.
    raising: ClassVar[frozenset[str]]

    def __init__(self, tokens: Sequence[Token], lines: Sequence[int]) -> None:
        super().__init__(tokens)
        self.lines = lines
        self.partner = ListingReading.pairs(tokens)

    @staticmethod
    def pairs(tokens: Sequence[Token]) -> dict[int, int]:
        """Each bracket's index and its partner's: the bracket that closes or opens it."""
        found: dict[int, int] = {}
        opened: list[int] = []
        for i, (kind, text, _) in enumerate(tokens):
            if kind is Lexeme.MARK and text in OPENERS:
                opened.append(i)
            elif kind is Lexeme.MARK and text in CLOSERS and opened:
                j = opened.pop()
                found[i], found[j] = j, i
        return found

    def after_dot(self, i: int) -> bool:
        """Whether the token at `i` follows a `.`: a member, never a keyword."""
        return self.mark(i - 1) == "."

    def past(self, i: int) -> int:
        """The index after the token at `i`, or after the bracket it opens is closed."""
        return self.partner[i] + 1 if self.mark(i) in OPENERS and i in self.partner else i + 1

    def listings(self) -> list[Listing]:
        """Every place the file lists values, in the order they open."""
        found: list[Listing] = []
        for i in range(len(self.tokens)):
            if self.after_dot(i):
                continue
            match self.word(i), self.mark(i):
                case (CWord.SWITCH, _):
                    found += self.branch(i)
                case (CWord.IF, _) if self.word(i - 1) != CWord.ELSE and self.mark(i - 1) != "#":
                    found += self.ladders(i)
                case (None, "["):
                    found += self.literal(i)
                case (None, "{"):
                    found += self.record(i)
        return found

    def items(self, start: int, end: int, separators: frozenset[str]) -> list[tuple[int, int]]:
        """The tokens from `start` to `end` cut at each of `separators` at their own level, each piece
        as (its first index, the index after it); an empty piece left out."""
        found: list[tuple[int, int]] = []
        i = first = start
        while i < end:
            if self.mark(i) in separators:
                found += [(first, i)] if i > first else []
                i = first = i + 1
                continue
            i = self.past(i)
        found += [(first, end)] if end > first else []
        return found

    def find(self, start: int, end: int, mark: str) -> int | None:
        """The first `mark` from `start` to `end` at their own level; None when there is none."""
        i = start
        while i < end:
            if self.mark(i) == mark:
                return i
            i = self.past(i)
        return None

    def branch(self, at: int) -> list[Listing]:
        """The `switch` at `at`, when every case of it is a value, a catch-all or no value."""
        body = self.body(at)
        close = self.partner.get(body, -1) if body is not None else -1
        values: list[str] = []
        #: Each label: where it stands, where its arm starts, and whether it catches every value.
        labels: list[tuple[int, int, bool]] = []
        i = (body or 0) + 1
        while i < close:
            if self.word(i) == CWord.CASE and self.labels(i):
                colon = self.find(i + 1, close, ":")
                if colon is None:
                    return []
                catches = False
                for start, end in self.items(i + 1, colon, frozenset(",")):
                    pattern, value = self.pattern(start, end)
                    match pattern:
                        case Pattern.VALUE:
                            values.append(value)
                        case Pattern.CATCH:
                            catches = True
                        case Pattern.OTHER:
                            return []
                labels.append((i, colon + 1, catches))
                i = colon + 1
            elif self.word(i) == CWord.DEFAULT and self.mark(i + 1) == ":":
                labels.append((i, i + 2, True))
                i += 2
            else:
                i = self.past(i)
        ends = [label for label, _, _ in labels[1:]] + [close]
        caught = next((self.arm(start, end) for (_, start, catches), end in zip(labels, ends) if catches), None)
        return [Listing(ListingKind.BRANCH, self.lines[at], tuple(values), caught)] if values else []

    def arm(self, start: int, end: int) -> CatchAll:
        """What the catch-all arm from `start` to `end` does: LOUD when a word of `raising` stands at its
        own level, or inside the one block that is its whole body, and no word of `ESCAPING` stands
        anywhere in it; SILENT otherwise."""
        if self.mark(start) == "{" and self.partner.get(start) == end - 1:
            start, end = start + 1, end - 1
        own: list[int] = []
        i = start
        while i < end:
            own.append(i)
            i = self.past(i)
        raises = any(self.word(i) in self.raising for i in own)
        escapes = any(self.word(i) in ESCAPING for i in range(start, end))
        return CatchAll.LOUD if raises and not escapes else CatchAll.SILENT

    def labels(self, i: int) -> bool:
        """Whether the `case` at `i` labels a switch's clause, not a pattern in a condition."""
        return self.word(i - 1) not in SWIFT_CONDITIONS and self.mark(i - 1) != ","

    def pattern(self, start: int, end: int) -> tuple[Pattern, str]:
        """What the case item from `start` to `end` is, and its value when it is one. A guard
        (`where …`) leaves its value a value, and makes a catch-all catch only some."""
        cut = next((i for i in range(start, end) if self.word(i) == CWord.WHERE), end)
        guarded = cut < end
        match [self.word(i) for i in range(start, cut)]:
            case ["_"] | [CWord.LET | CWord.VAR, _]:
                return (Pattern.ABSENT if guarded else Pattern.CATCH), ""
            case [CWord.NIL | CWord.NULL | CWord.UNDEFINED]:
                return Pattern.ABSENT, ""
        value = self.value(start, cut)
        return (Pattern.OTHER, "") if value is None else (Pattern.VALUE, value)

    def value(self, start: int, end: int) -> str | None:
        """The value the tokens from `start` to `end` are, all of them; None for anything else."""
        found = self.value_at(start)
        return found[0] if found is not None and found[1] == end else None

    @abstractmethod
    def value_at(self, i: int) -> tuple[str, int] | None:
        """The value written at `i`, and the index after it; None when none is."""

    @abstractmethod
    def body(self, at: int) -> int | None:
        """The `{` that opens the body of the `switch` at `at`; None when none does."""

    @abstractmethod
    def condition(self, at: int) -> tuple[int, int, int] | None:
        """For the `if` at `at`: where its condition starts and ends, and the index after its body."""

    def record(self, at: int) -> list[Listing]:
        """The object literal or object type opening at `at`, when it is a table: none but in
        TypeScript."""
        return []

    def literal(self, at: int) -> list[Listing]:
        """The array or dictionary literal opening at `at`, when every element or key is a value."""
        before = self.word(at - 1)
        close = self.partner.get(at)
        if close is None or (before is not None and before not in LITERAL_AFTER) or self.mark(at - 1) in SUBSCRIPT_AFTER:
            return []
        values: list[str] = []
        for start, end in self.items(at + 1, close, frozenset(",")):
            colon = self.find(start, end, ":")
            value = self.value(start, end if colon is None else colon)
            if value is None:
                return []
            values.append(value)
        tested = self.mark(close + 1) == "." and self.word(close + 2) == self.member_test
        kind = ListingKind.LADDER if tested else ListingKind.TABLE
        return [Listing(kind, self.lines[at], tuple(values), None)] if len(values) > 1 else []

    def ladders(self, at: int) -> list[Listing]:
        """The `if` chain that starts at `at`: one ladder for each subject its conditions compare with
        two values or more."""
        rungs: dict[str, list[str]] = {}
        caught: CatchAll | None = None
        i = at
        while (span := self.condition(i)) is not None:
            start, end, after = span
            for subject, value in self.rungs(start, end):
                rungs.setdefault(subject, []).append(value)
            if self.word(after) != CWord.ELSE:
                break
            if self.word(after + 1) != CWord.IF:
                caught = self.arm(*self.otherwise(after + 1))
                break
            i = after + 1
        return [Listing(ListingKind.LADDER, self.lines[at], tuple(dict.fromkeys(values)), caught)
                for values in rungs.values() if len(set(values)) > 1]

    def otherwise(self, at: int) -> tuple[int, int]:
        """Where the body of a chain's last `else`, starting at `at`, starts and ends: a block, or in
        TypeScript one statement, to its `;`."""
        if self.mark(at) == "{" and at in self.partner:
            return at, self.partner[at] + 1
        end = self.find(at, len(self.tokens), ";")
        return at, len(self.tokens) if end is None else end + 1

    def rungs(self, start: int, end: int) -> Iterator[tuple[str, str]]:
        """Each (subject, value) the condition from `start` to `end` compares for equality, either way
        round: `x == .a`, `"a" === x`."""
        i = start
        while i < end:
            if not (self.mark(i) == "=" and self.mark(i + 1) == "=" and self.mark(i - 1) not in NOT_EQUALITY):
                i += 1
                continue
            after = i + 2 + (self.mark(i + 2) == "=")
            right = self.value_at(after)
            if right is not None and self.mark(right[1]) not in ("(", ".", "["):
                subject = self.subject(i - 1, -1)
                yield from [(subject, right[0])] if subject else []
            elif right is None and (left := self.value_before(i)) is not None:
                subject = self.subject(after, 1)
                yield from [(subject, left)] if subject else []
            i = after

    def value_before(self, op: int) -> str | None:
        """The value that ends just before the operator at `op`, and is no member read off what stands
        before it (`x.a == y`); None when none does."""
        for start in range(max(0, op - 8), op):
            found = self.value_at(start)
            read_off = self.mark(start) == "." and (self.word(start - 1) is not None
                                                    or self.mark(start - 1) in SUBSCRIPT_AFTER)
            if found is not None and found[1] == op and not read_off:
                return found[0]
        return None

    def subject(self, i: int, step: int) -> str:
        """The subject compared, read from `i` away from the operator: words with marks between them
        (`self.kind`, `a?.b`), and no two words in a row (`if x`); empty when no word stands there."""
        parts: list[str] = []
        last_word = False
        while True:
            word = self.word(i)
            if word is not None and not last_word:
                parts.append(word)
            elif word is None and self.mark(i) in SUBJECT_MARKS:
                parts.append(self.mark(i))
            else:
                break
            last_word, i = word is not None, i + step
        return "".join(reversed(parts) if step < 0 else parts).strip("".join(sorted(SUBJECT_MARKS)))


class SwiftListings(ListingReading):
    """`ListingReading` for Swift: a value is a case, `.apple` or written under a type,
    `SourceProvider.apple`, either one optional (`.apple?`); a switch's body is the first `{` after
    its subject; an `if`'s condition runs to its body's `{`."""

    member_test: ClassVar[str] = "contains"
    raising: ClassVar[frozenset[str]] = SWIFT_RAISING

    def value_at(self, i: int) -> tuple[str, int] | None:
        if self.mark(i) == "." and (name := self.word(i + 1)) is not None:
            end = i + 2
            return name, end + (self.mark(end) == "?")
        first = self.word(i)
        if first is None or not first[:1].isupper():
            return None
        parts, j = [first], i
        while self.mark(j + 1) == "." and (name := self.word(j + 2)) is not None:
            parts.append(name)
            j += 2
        return (".".join(parts), j + 1 + (self.mark(j + 1) == "?")) if len(parts) > 1 else None

    def body(self, at: int) -> int | None:
        i = at + 1
        while i < len(self.tokens) and (self.word(i) is not None or self.mark(i) in SWITCH_SUBJECT):
            i = self.past(i)
        return i if self.mark(i) == "{" else None

    def condition(self, at: int) -> tuple[int, int, int] | None:
        i = at + 1
        while i < len(self.tokens) and self.mark(i) not in CLOSERS:
            if self.mark(i) == "{":
                return at + 1, i, self.past(i)
            i = self.past(i)
        return None


class TypeScriptListings(ListingReading):
    """`ListingReading` for TypeScript: a value is a string literal; a switch's subject and an `if`'s
    condition are in parentheses, the `if`'s body a block or one statement; an object literal or object
    type whose every item is `key: …` or `key?: …` (separated by `,` or `;`) is a table of its keys."""

    member_test: ClassVar[str] = "includes"
    raising: ClassVar[frozenset[str]] = TS_RAISING

    def value_at(self, i: int) -> tuple[str, int] | None:
        text = self.text(i)
        return None if text is None else (text, i + 1)

    def body(self, at: int) -> int | None:
        if self.mark(at + 1) != "(":
            return None
        after = self.past(at + 1)
        return after if self.mark(after) == "{" else None

    def condition(self, at: int) -> tuple[int, int, int] | None:
        if self.mark(at + 1) != "(" or at + 1 not in self.partner:
            return None
        close = self.partner[at + 1]
        if self.mark(close + 1) == "{":
            return at + 2, close, self.past(close + 1)
        end = self.find(close + 1, len(self.tokens), ";")
        return None if end is None else (at + 2, close, end + 1)

    def record(self, at: int) -> list[Listing]:
        close = self.partner.get(at)
        if close is None:
            return []
        keys: list[str] = []
        for start, end in self.items(at + 1, close, frozenset(",;")):
            key = self.word(start) if self.word(start) is not None else self.text(start)
            colon = start + 1 + (self.mark(start + 1) == "?")
            if key is None or self.mark(colon) != ":":
                return []
            keys.append(key)
        return [Listing(ListingKind.TABLE, self.lines[at], tuple(keys), None)] if len(keys) > 1 else []
