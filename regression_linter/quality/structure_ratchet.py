"""THE STRUCTURE MEASURES: code shapes counted per module.

Each `Measure` is counted by one `Scan` (`SCANS`): lines in functions outside a class, duplicated lines (a window of
`STRUCTURE.window` significant lines found again, its names renamed: `Lexer`), dataclasses, public models outside the
application's domains file, raises of a class not in its errors file, imports below the top block or of another
form, calculations written inside a call (`Calculation`), functions over `LongFunctions.MOST` lines, functions
whose docstring leaves an argument out, text filled with a value (`Filling`), constants outside the application's
settings file, dictionaries keyed by text, fixed values declared twice, values read by a text key, names bound to a
literal alone (`LiteralKind`), names given the same default in more than one place, and methods of a pydantic model
that pydantic does not run (`MethodKind`).

Made to run on any tree: where this file named its home repository's applications and allowances in tables, the
`Population` here is handed a `Structure`, and a repository that says nothing gets one application at its root with
no errors, domains or settings file (`Structure()`). The floor it kept, and its command line, are gone:
`regression_linter.data` reads the findings.

AST and tokens only: nothing here imports the code it measures.
"""
from __future__ import annotations

import ast
import bisect
import builtins
import functools
import itertools
import hashlib
import io
import keyword
import operator
import pathlib
import re
import sys
import tokenize
from abc import ABC, abstractmethod
from collections import Counter
from collections.abc import Callable, Collection, Hashable, Iterable, Iterator, Mapping, Sequence
from enum import StrEnum
from typing import ClassVar, NamedTuple, TypeAlias, assert_never


from regression_linter.metrics import (CLEAN_CODE, GO_STYLE, NO_SOURCE, NOT_JUDGED, PRAGMATIC_PROGRAMMER, REFACTORING,
                                       TYPING_BEST_PRACTICES, Better, Metric)
from regression_linter.quality.area import Area, Measured, Tree
from regression_linter.quality.floor_record import Frozen
from regression_linter.quality.table import Application, ModuleKind, Structure
from regression_linter.readers.languages import Language
from regression_linter.settings import ANNOTATIONS, PYTHON, STRUCTURE, SWIFT, TYPESCRIPT


#: What a literal, or arithmetic of literals, works out to (`RepeatedConstants`), and the arithmetic, by Python's own
#: syntax for it.
Worked: TypeAlias = int | float | complex | str | bytes
UNARY: Mapping[type[ast.unaryop], Callable[[Worked], Worked]] = {
    ast.USub: operator.neg, ast.UAdd: operator.pos, ast.Invert: operator.invert, ast.Not: operator.not_}
BINARY: Mapping[type[ast.operator], Callable[[Worked, Worked], Worked]] = {
    ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv, ast.Mod: operator.mod, ast.Pow: operator.pow, ast.LShift: operator.lshift,
    ast.RShift: operator.rshift, ast.BitOr: operator.or_, ast.BitAnd: operator.and_, ast.BitXor: operator.xor}


class Measure(StrEnum):
    """What the ratchet counts, per module. Each member has exactly one `Scan` in `SCANS`."""
    FREE_FUNCTION_LINES = "free_function_lines"
    DUPLICATED_LINES = "duplicated_lines"
    DATACLASSES = "dataclasses"
    LOOSE_MODELS = "loose_models"
    FOREIGN_RAISES = "foreign_raises"
    LATE_IMPORTS = "late_imports"
    IMPORT_FORM = "import_form"
    CALCULATIONS_IN_CALLS = "calculations_in_calls"
    LONG_FUNCTIONS = "long_functions"
    UNDOCUMENTED_ARGUMENTS = "undocumented_arguments"
    STRING_FORMATS = "string_formats"
    CONSTANTS_OUTSIDE_SETTINGS = "constants_outside_settings"
    TEXT_KEYED_DICTIONARIES = "text_keyed_dictionaries"
    REPEATED_CONSTANTS = "repeated_constants"
    TEXT_KEY_READS = "text_key_reads"
    LITERAL_CONSTANTS = "literal_constants"
    REPEATED_DEFAULTS = "repeated_defaults"
    MODEL_METHODS = "model_methods"
    UNION_TYPES = "union_types"


BUILTIN_NAMES = frozenset(dir(builtins))
#: The builtins that are types: `int`, `str`, `ValueError`.
BUILTIN_TYPES = {name for name, value in vars(builtins).items() if isinstance(value, type)}

#: Python tokens that carry no code: layout, comments, encoding.
PY_SKIPPED = frozenset({tokenize.COMMENT, tokenize.NL, tokenize.NEWLINE, tokenize.INDENT,
                        tokenize.DEDENT, tokenize.ENCODING, tokenize.ENDMARKER})


class TsToken(StrEnum):
    """The groups of `TS_TOKEN`, in its order."""
    COMMENT = "comment"
    STRING = "string"
    NUMBER = "number"
    NAME = "name"
    NEWLINE = "newline"
    SPACE = "space"
    OP = "op"


#: How the TypeScript tokenizer's pattern is read: laid out over lines, and a dot matching a newline.
TS_FLAGS = re.VERBOSE | re.DOTALL
#: The one TypeScript tokenizer (classified TOOLING in `tools/ci/quality/regex_baseline.json`): comments,
#: string and template literals (a template is one literal), numbers, names, operators. Swift is read by it too,
#: so a string is also Swift's two that C's rules do not end: one with extended delimiters (`#"…"#`, as many `#`
#: closing it as open it) and a multiline one (three quotes), each one literal.
TS_TOKEN = re.compile(r"""
    (?P<comment> //[^\n]* | /\*.*?\*/ )
  | (?P<string> (?P<hashes>\#+)".*?"(?P=hashes) | \"{3}(?:\\.|[^\\])*?\"{3}
              | "(?:\\.|[^"\\\n])*" | '(?:\\.|[^'\\\n])*' | `(?:\\.|[^`\\])*` )
  | (?P<number> 0[xXoObB][0-9a-fA-F_]+n? | \d[\d_]*(?:\.\d[\d_]*)?(?:[eE][+-]?\d+)?n? | \.\d[\d_]* )
  | (?P<name> [A-Za-z_$][\w$]* )
  | (?P<newline> \n )
  | (?P<space> [ \t\r\f\v]+ )
  | (?P<op> ===|!==|\*\*=|\?\?=|\.\.\.|=>|==|!=|<=|>=|\+=|-=|\*=|/=|%=|&&|\|\||\?\?|\?\.|\+\+|--|\S )
""", TS_FLAGS)
TS_LAYOUT = frozenset({TsToken.COMMENT, TsToken.NEWLINE, TsToken.SPACE})


class Finding(Frozen):
    """One counted shape: where it is, which measure, and how much it weighs (lines for the two
    line measures, 1 for the rest)."""
    path: str
    line: int
    measure: Measure
    weight: int = 1
    detail: str
    #: Which of its scan's kinds it is (`Scan.kinds`); None for a scan that counts one kind.
    kind: str | None = None

    def describe(self) -> str:
        return f"{self.path}:{self.line} {self.detail}"

    def position(self) -> tuple[str, int]:
        return self.path, self.line


class Bindings(Frozen):
    """What each name of one module refers to, as a qualified name (`pydantic.BaseModel`,
    `node.domains.types.MatterboardModel`): its imports, anywhere in the module, and its own
    module-level classes and functions."""
    names: dict[str, str]

    def qualify(self, expr: ast.expr) -> str | None:
        """The qualified name `expr` refers to, or None when it is not a name we can follow."""
        match expr:
            case ast.Name(id=name):
                if name in self.names:
                    return self.names[name]
                return STRUCTURE.builtin_prefix + name if name in BUILTIN_NAMES else None
            case ast.Attribute(value=value, attr=attr):
                base = self.qualify(value)
                return None if base is None else base + "." + attr
            case ast.Subscript(value=value):
                return self.qualify(value)
        return None

    def class_own(self, annotation: ast.expr) -> bool:
        """Say whether an annotation marks a class body's name as the class's own, not a field of its objects.

        Args:
            annotation: The annotation.

        Returns:
            Whether it is `ClassVar`.
        """
        return self.qualify(annotation) in {"typing.ClassVar", "typing_extensions.ClassVar"}


class Source(Frozen):
    """One module of the population, by its repo-relative path, and the application it is in."""
    path: str
    text: str
    application: Application
    #: The language a script is read as, as the settings say it (`Tree.language`); None for a file its suffix names.
    script: Language | None = None
    #: Whether `.gitattributes` marks it generated (`linguist-generated`): a generator's output.
    generated: bool = False
    #: Whether it is a migration's revision, which its migration tool writes (`StructureArea.revision`).
    revision: bool = False

    @functools.cached_property
    def language(self) -> Language:
        """The language that measures the file: a script's as the settings say, any other's by its suffix; a file no
        language's suffixes name, and no setting, is Python."""
        return self.script or Language.measured(self.path) or Language.PYTHON

    @functools.cached_property
    def tree(self) -> ast.Module:
        """The module's AST. A file that does not parse fails the scan, loudly."""
        return ast.parse(self.text, filename=self.path)

    @functools.cached_property
    def is_package(self) -> bool:
        return pathlib.PurePosixPath(self.path).name == PYTHON.package

    @functools.cached_property
    def dotted(self) -> str:
        """The name the module imports as from its application's root (`store.mirror`,
        `node.domains.types`); a script without `.py` is its file name (`mb`)."""
        root = self.application.import_root
        rel = pathlib.PurePosixPath(self.path)
        rel = rel if root in (".", "") else rel.relative_to(root)
        parts = rel.with_suffix("").parts if rel.suffix == PYTHON.module else rel.parts
        named = parts[:-1] if self.is_package else parts
        return ".".join(named)

    def absolute(self, module: str | None, level: int) -> str:
        """The absolute module a `from <module> import` names, `level` dots up from here."""
        if not level:
            return module or ""
        package = self.dotted.split(".") if self.is_package else self.dotted.split(".")[:-1]
        base = package[:len(package) - (level - 1)] if level > 1 else package
        return ".".join([*base, *([module] if module else [])])

    @functools.cached_property
    def bindings(self) -> Bindings:
        names: dict[str, str] = {}
        for node in ast.walk(self.tree):
            match node:
                case ast.Import(names=aliases):
                    for a in aliases:
                        names[a.asname or a.name.split(".")[0]] = a.name if a.asname \
                            else a.name.split(".")[0]
                case ast.ImportFrom(module=module, names=aliases, level=level):
                    base = self.absolute(module, level)
                    for a in aliases:
                        names[a.asname or a.name] = f"{base}.{a.name}" if base else a.name
        for qualified, node in self.module_classes:
            names[node.name] = qualified
        for fn in self.free_functions:
            names[fn.name] = self.dotted + "." + fn.name
        return Bindings(names=names)

    @functools.cached_property
    def free_functions(self) -> tuple[ast.FunctionDef | ast.AsyncFunctionDef, ...]:
        """Every `def` not inside a class body or another `def`, in source order: module level,
        including inside a module-level `if`, `try` or `with`. A nested `def`'s lines are its
        outer one's."""
        return tuple(self._free_functions(self.tree))

    def _free_functions(self, node: ast.AST) -> Iterator[ast.FunctionDef | ast.AsyncFunctionDef]:
        for child in ast.iter_child_nodes(node):
            match child:
                case ast.FunctionDef() | ast.AsyncFunctionDef():
                    yield child
                case ast.ClassDef() | ast.Lambda():
                    pass
                case _:
                    yield from self._free_functions(child)

    @functools.cached_property
    def module_classes(self) -> tuple[tuple[str, ast.ClassDef], ...]:
        """`(qualified name, class)` for every class outside any function, in source order:
        module level, inside module-level blocks, and nested in another such class
        (`Outer.Inner`)."""
        return tuple(self._module_classes(self.tree, self.dotted))

    def _module_classes(self, node: ast.AST, prefix: str) -> Iterator[tuple[str, ast.ClassDef]]:
        for child in ast.iter_child_nodes(node):
            match child:
                case ast.ClassDef(name=name):
                    qualified = prefix + "." + name
                    yield qualified, child
                    yield from self._module_classes(child, qualified)
                case ast.FunctionDef() | ast.AsyncFunctionDef() | ast.Lambda():
                    pass
                case _:
                    yield from self._module_classes(child, prefix)

    @functools.cached_property
    def route_handlers(self) -> frozenset[int]:
        """The `id`s of the FastAPI route handlers in this module: a `def` decorated
        `<anything>.<verb>(…)` with the verb in the annotation ratchet's `ANNOTATIONS.route_verbs`."""
        handlers = [id(fn) for fn in ast.walk(self.tree)
                    if isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)) and Source.routed(fn)]
        return frozenset(handlers)

    @staticmethod
    def routed(fn: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
        """Say whether a function is a route handler.

        Args:
            fn: The function.

        Returns:
            Whether a decorator of it is `<anything>.<verb>(…)`, the verb one of `ANNOTATIONS.route_verbs`.
        """
        verbs = [isinstance(d, ast.Call) and isinstance(d.func, ast.Attribute)
                 and d.func.attr in ANNOTATIONS.route_verbs for d in fn.decorator_list]
        return any(verbs)


class SignificantLine(NamedTuple):
    """One source line that survives plan §6.3's drops, its literals already `S` and `N`."""
    number: int
    tokens: tuple[str, ...]
    names: tuple[bool, ...]      # which tokens are identifiers, renamed per window
    logic: bool                  # whether the line carries a logic token


class Token(NamedTuple):
    """One kept token, before it is grouped into its line."""
    row: int
    text: str
    name: bool
    logic: bool


class Lexer(ABC):
    """Turns a module into its significant lines (plan §6.3). Both languages:

    1. drop comments, blank lines and imports; in Python also docstrings and every bare constant
       expression (`pass`, `...`, a lone string), class-body field declarations (an `Assign` or
       `AnnAssign` directly in a class body) and module-level assignments; in TypeScript also
       `export const NAME = "…"` data lines;
    2. tokenize: Python with `tokenize` (3.11 reads an f-string as one token), TypeScript with
       `TS_TOKEN`;
    3. every string, f-string or template literal becomes `S`, every number `N`;
    4. identifiers are marked, so `DuplicatedLines` renames them by first occurrence in each
       window; keywords and operators are kept.
    """
    language: ClassVar[Language]

    @abstractmethod
    def lines(self, source: Source) -> list[SignificantLine]:
        """The module's significant lines, in order."""

    @staticmethod
    def grouped(tokens: Iterable[Token]) -> list[SignificantLine]:
        """The kept tokens, gathered into one `SignificantLine` per source row."""
        out: list[SignificantLine] = []
        row: list[Token] = []
        for tok in tokens:
            if row and tok.row != row[0].row:
                out.append(Lexer._line(row))
                row = []
            row.append(tok)
        if row:
            out.append(Lexer._line(row))
        return out

    @staticmethod
    def _line(row: Sequence[Token]) -> SignificantLine:
        texts = [t.text for t in row]
        names = [t.name for t in row]
        logic = [t.logic for t in row]
        return SignificantLine(number=row[0].row, tokens=tuple(texts), names=tuple(names), logic=any(logic))

    @staticmethod
    def word(row: int, text: str, is_keyword: bool) -> Token:
        """Keep a name: an identifier, or a keyword, which is logic when it is one of `STRUCTURE.logic_words`.

        Args:
            row: Its line.
            text: The name.
            is_keyword: Whether the language reads it as a keyword there.

        Returns:
            The kept token.
        """
        name, logic = not is_keyword, is_keyword and text in STRUCTURE.logic_words
        return Token(row, text, name, logic)

    @staticmethod
    def operator(row: int, text: str, depth: int,
                 brackets: tuple[tuple[str, ...], tuple[str, ...]]) -> tuple[Token, int]:
        """Keep an operator: logic when it is one of `STRUCTURE.logic_operators`, or `=` outside every bracket.

        Args:
            row: Its line.
            text: The operator.
            depth: How deep in brackets it stands, before it.
            brackets: The language's opening brackets, and its closing ones.

        Returns:
            The kept token, and the depth after it.
        """
        openers, closers = brackets
        if text in openers:
            depth += 1
        elif text in closers:
            depth = max(depth, 1) - 1
        logic = text in STRUCTURE.logic_operators or (text == STRUCTURE.assignment and depth == 0)
        return Token(row, text, False, logic), depth


class PythonLexer(Lexer):
    language = Language.PYTHON

    def lines(self, source: Source) -> list[SignificantLine]:
        soft_rows = self._soft_keyword_rows(source.tree)
        kept: list[Token] = []
        depth = 0
        for tok in self._code(source):
            row = tok.start[0]
            soft = (not kept or kept[-1].row != row) and row in soft_rows
            token, depth = self._token(tok, row, soft, depth)
            kept.append(token)
        return self.grouped(kept)

    def _code(self, source: Source) -> Iterator[tokenize.TokenInfo]:
        """Read the module's tokens that carry code, outside every statement step 1 drops.

        Args:
            source: The module.

        Returns:
            Those tokens, in order.
        """
        spans = self._dropped(source)
        at = 0
        for tok in tokenize.generate_tokens(io.StringIO(source.text).readline):
            if tok.type in PY_SKIPPED:
                continue
            while at < len(spans) and spans[at][1] <= tok.start:
                at += 1
            if at < len(spans) and spans[at][0] <= tok.start:
                continue
            yield tok

    @staticmethod
    def _token(tok: tokenize.TokenInfo, row: int, soft: bool, depth: int) -> tuple[Token, int]:
        """Keep one token: a string as `S`, a number as `N`, a name or an operator as it is.

        Args:
            tok: The token.
            row: Its line.
            soft: Whether it begins its line on a row where `match` or `case` begins a statement.
            depth: How deep in brackets it stands, before it.

        Returns:
            The kept token, and the depth after it.
        """
        match tok.type:
            case tokenize.STRING:
                return Token(row, STRUCTURE.string_token, False, False), depth
            case tokenize.NUMBER:
                return Token(row, STRUCTURE.number_token, False, False), depth
            case tokenize.NAME:
                # Python's soft keywords that are statements only where the AST says so.
                is_keyword = keyword.iskeyword(tok.string) or (tok.string in {"match", "case"} and soft)
                return Lexer.word(row, tok.string, is_keyword), depth
            case _:
                return Lexer.operator(row, tok.string, depth, (("(", "[", "{"), (")", "]", "}")))

    @staticmethod
    def _soft_keyword_rows(tree: ast.Module) -> frozenset[int]:
        """The rows where `match` or `case` begins a statement, not a name."""
        rows: set[int] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Match):
                cases = [c.pattern.lineno for c in node.cases]
                rows.add(node.lineno)
                rows.update(cases)
        return frozenset(rows)

    @staticmethod
    def _dropped(source: Source) -> list[tuple[tuple[int, int], tuple[int, int]]]:
        """The `(start, end)` positions (row, character) of every statement step 1 drops, sorted.
        AST columns are UTF-8 bytes and token columns characters; a line with non-ASCII text is
        converted so the two agree."""
        text_lines = source.text.splitlines(keepends=True)

        def position(row: int, byte_col: int) -> tuple[int, int]:
            line = text_lines[row - 1] if row - 1 < len(text_lines) else ""
            if line.isascii():
                return row, byte_col
            return row, len(line.encode("utf-8")[:byte_col].decode("utf-8", errors="ignore"))

        statements: list[ast.stmt] = []
        headers: list[tuple[tuple[int, int], tuple[int, int]]] = []
        for node in ast.walk(source.tree):
            match node:
                case ast.Import() | ast.ImportFrom() | ast.Pass() | ast.Expr(value=ast.Constant()):
                    statements.append(node)
                case ast.Module(body=body) | ast.ClassDef(body=body):
                    fields = [st for st in body if isinstance(st, (ast.Assign, ast.AnnAssign))]
                    statements.extend(fields)
                    if isinstance(node, ast.ClassDef) and PythonLexer._only_declares(node):
                        headers.append((position(node.lineno, node.col_offset),
                                        position(node.body[0].lineno, node.body[0].col_offset)))
        ends = [(st.end_lineno or st.lineno, st.end_col_offset or 0) for st in statements]
        spans = [(position(st.lineno, st.col_offset), position(*end)) for st, end in zip(statements, ends)]
        return sorted([*spans, *headers])

    @staticmethod
    def _only_declares(node: ast.ClassDef) -> bool:
        """Whether a class is nothing but what step 1 drops: a docstring, fields, members, constants. A closed
        set of literals, a model of fields, a bodiless exception. Its header is dropped with its body: left
        alone it was the class's one significant line, so six such classes in a row read as a copy of any
        other six, whatever they declared (found when a file's enums were put together: the
        owner's order of a file). What two such classes declare is compared where it can be: a closed set
        declared twice by `minimum_shape`'s ONE_WAY, which reads the members."""
        declared = [isinstance(st, (ast.Assign, ast.AnnAssign, ast.Pass))
                    or (isinstance(st, ast.Expr) and isinstance(st.value, ast.Constant)) for st in node.body]
        return not node.decorator_list and all(declared)


class TypeScriptLexer(Lexer):
    language = Language.TYPESCRIPT

    def lines(self, source: Source) -> list[SignificantLine]:
        statements = list(self._statements(self._raw(source)))
        kept: list[Token] = []
        depth = 0
        for at in range(len(statements)):
            token, depth = self._token(statements, at, depth)
            kept.append(token)
        return self.grouped(kept)

    @staticmethod
    def _raw(source: Source) -> list[tuple[int, TsToken, str]]:
        """Read a module's tokens, its layout (comments, line breaks and spaces) left out.

        Args:
            source: The module.

        Returns:
            Each token's line, kind and text, in order.
        """
        return TypeScriptLexer.tokens(source.text)

    @staticmethod
    def tokens(text: str) -> list[tuple[int, TsToken, str]]:
        """Read a text's tokens, its layout (comments, line breaks and spaces) left out.

        Args:
            text: A TypeScript or Swift file's text.

        Returns:
            Each token's line, kind and text, in order.
        """
        raw: list[tuple[int, TsToken, str]] = []
        row = 1
        for m in TS_TOKEN.finditer(text):
            kind = TsToken(m.lastgroup)
            if kind not in TS_LAYOUT:
                raw.append((row, kind, m.group()))
            row += m.group().count("\n")
        return raw

    @staticmethod
    def _token(statements: Sequence[tuple[int, TsToken, str]], at: int, depth: int) -> tuple[Token, int]:
        """Keep one token: a string as `S`, a number as `N`, a name or an operator as it is. A member's name is
        an identifier even when it is spelled like a keyword: `p.from`, `{ from: 1 }`, `type?: string`.

        Args:
            statements: The module's tokens, imports and data lines gone.
            at: The token's place among them.
            depth: How deep in brackets it stands, before it.

        Returns:
            The kept token, and the depth after it.
        """
        row, kind, text = statements[at]
        match kind:
            case TsToken.STRING:
                return Token(row, STRUCTURE.string_token, False, False), depth
            case TsToken.NUMBER:
                return Token(row, STRUCTURE.number_token, False, False), depth
            case TsToken.NAME:
                before = statements[at - 1][2] if at else ""
                after = statements[at + 1][2] if at + 1 < len(statements) else ""
                # A keyword, but not where it is a member's name: after an access or before a key's colon (or `?:`).
                is_keyword = (text in TYPESCRIPT.keywords
                              and before not in {".", "?."} and after not in {":", "?"})
                return Lexer.word(row, text, is_keyword), depth
            case _:
                # TypeScript's braces open blocks as well as objects, so only these count as brackets for `=`.
                return Lexer.operator(row, text, depth, (("(", "["), (")", "]")))

    @staticmethod
    def _statements(raw: list[tuple[int, TsToken, str]]) -> Iterator[tuple[int, TsToken, str]]:
        """The tokens, without import declarations (`import` first on its line, through its
        module specifier and `;`) and without `export const NAME = "…"` data lines."""
        rows: dict[int, list[tuple[TsToken, str]]] = {}
        for row, kind, text in raw:
            rows.setdefault(row, []).append((kind, text))
        data_rows = {row for row, toks in rows.items()
                     if len(toks) in (5, 6) and (toks[0][1], toks[1][1]) == ("export", "const")
                     and toks[2][0] is TsToken.NAME and toks[3][1] == STRUCTURE.assignment
                     and toks[4][0] is TsToken.STRING
                     and (len(toks) == 5 or toks[5][1] == TYPESCRIPT.statement_end)}
        at = 0
        while at < len(raw):
            row, kind, text = raw[at]
            starts_line = at == 0 or raw[at - 1][0] != row
            follower = raw[at + 1][2] if at + 1 < len(raw) else ""
            if (kind is TsToken.NAME and text == "import" and starts_line
                    and follower not in {"(", "."}):
                while at < len(raw) and raw[at][1] is not TsToken.STRING \
                        and raw[at][2] != TYPESCRIPT.statement_end:
                    at += 1
                at += 1
                if at < len(raw) and raw[at][2] == TYPESCRIPT.statement_end:
                    at += 1
                continue
            if row not in data_rows:
                yield row, kind, text
            at += 1


LEXERS: Mapping[Language, Lexer] = {lexer.language: lexer
                                     for lexer in (PythonLexer(), TypeScriptLexer())}


class Population(Frozen):
    """The modules the ratchet holds, and what is derived from all of them at once: the
    first-party names, the module index, and which classes are models."""
    sources: tuple[Source, ...]
    #: What the repository says of its applications and allowances.
    structure: Structure = Structure()
    #: The repository's folder, which every path is written from: first-party names are found under it.
    root: pathlib.Path = pathlib.Path(".")

    def kind(self, source: Source) -> ModuleKind | None:
        """Say whether a module may hold free functions.

        Args:
            source: The module.

        Returns:
            SCRIPT or HELPERS as `Structure.free_functions` lists it, SCRIPT for a migration's revision (a script its
            tool writes); else None.
        """
        revision = ModuleKind.SCRIPT if source.revision else None
        return self.structure.kinds.get(source.path, revision)

    @functools.cached_property
    def paths(self) -> frozenset[str]:
        paths = [s.path for s in self.sources]
        return frozenset(paths)

    @functools.cached_property
    def lexed(self) -> Mapping[Language, Mapping[str, list[SignificantLine]]]:
        """Every module's significant lines, by language and path: lexed once, read by both
        duplicate counts. Swift has no lexer here, so its duplicates are not counted."""
        out: dict[Language, dict[str, list[SignificantLine]]] = {lang: {} for lang in Language}
        lexed = [s for s in self.sources if s.language in LEXERS]
        for s in lexed:
            out[s.language][s.path] = LEXERS[s.language].lines(s)
        return out

    @functools.cached_property
    def python(self) -> tuple[Source, ...]:
        python = [s for s in self.sources if s.language is Language.PYTHON]
        return tuple(python)

    @functools.cached_property
    def by_path(self) -> Mapping[str, Source]:
        return {s.path: s for s in self.sources}

    @functools.cached_property
    def modules(self) -> Mapping[str, Source]:
        """Every Python module by the name it imports as. Where two applications define the same
        name, the first in path order is kept; `module` prefers the asking application's."""
        out: dict[str, Source] = {}
        for s in self.python:
            out.setdefault(s.dotted, s)
        return out

    @functools.cached_property
    def first_party(self) -> frozenset[str]:
        """The top-level names the applications' roots define on disk: each root's `*.py` files
        and its packages (a directory holding `__init__.py`), shipped or not. Never a
        standard-library name."""
        names: set[str] = set()
        for app in self.structure.applications:
            root = self.root / app.import_root
            held = sorted(root.iterdir()) if root.is_dir() else []
            names |= {p.stem for p in held if p.suffix == PYTHON.module}
            names |= {p.name for p in held if (p / PYTHON.package).is_file()}
        ours = names - sys.stdlib_module_names
        return frozenset(ours)

    def is_first_party(self, module: str) -> bool:
        return module.split(".")[0] in self.first_party

    def is_module(self, dotted: str) -> bool:
        """Whether `dotted` names a module or package: one in the population, or a file at
        `<root>/pkg/name.py` or `<root>/pkg/name/__init__.py` under any application root."""
        if dotted in self.modules:
            return True
        rel = pathlib.Path(*dotted.split("."))
        found = [(self.root / app.import_root / rel).with_suffix(PYTHON.module).is_file()
                 or (self.root / app.import_root / rel / PYTHON.package).is_file()
                 for app in self.structure.applications]
        return any(found)

    @functools.cached_property
    def classes(self) -> Mapping[str, tuple[Source, ast.ClassDef]]:
        return {q: (s, node) for s in self.python for q, node in s.module_classes}

    def resolve(self, qualified: str) -> str:
        """`qualified` followed through re-exports (`from .types import MatterboardModel` in a package's
        `__init__.py`) to the class's own module, at most a few hops."""
        for _ in range(5):
            if qualified in self.classes:
                return qualified
            module, _, attr = qualified.rpartition(".")
            source = self.modules.get(module)
            target = source.bindings.names.get(attr) if source is not None else None
            if target is None or target == qualified:
                return qualified
            qualified = target
        return qualified

    def is_dataclass(self, source: Source, node: ast.ClassDef) -> bool:
        decorators = Scan.decorators(node)
        # The decorators that make a dataclass.
        dataclass = [source.bindings.qualify(d) in {"dataclasses.dataclass", "pydantic.dataclasses.dataclass"}
                     for d in decorators]
        return any(dataclass)

    @functools.cached_property
    def models(self) -> frozenset[str]:
        """The qualified names of every model class: a dataclass, or a class descending from
        `STRUCTURE.model_roots` through any number of first-party classes."""
        dataclasses = [q for q, (source, node) in self.classes.items() if self.is_dataclass(source, node)]
        return self.descendants(STRUCTURE.model_roots, frozenset(dataclasses))

    @functools.cached_property
    def enums(self) -> frozenset[str]:
        """The qualified names of every enum: a class descending from `STRUCTURE.enum_roots`."""
        return self.descendants(STRUCTURE.enum_roots, frozenset())

    def descendants(self, roots: frozenset[str], seeds: frozenset[str]) -> frozenset[str]:
        """Find every class that descends from some roots through any number of first-party classes.

        Args:
            roots: The qualified names descended from.
            seeds: Classes that are found whatever they descend from.

        Returns:
            The seeds and every class descending from a root or a seed.
        """
        found = set(seeds)
        known = roots | seeds
        changed = True
        while changed:
            changed = False
            for qualified, (source, node) in self.classes.items():
                bases = (source.bindings.qualify(b) for b in node.bases)
                if qualified not in found and self.derives(bases, known):
                    found.add(qualified)
                    known = known | {qualified}
                    changed = True
        return frozenset(found)

    def derives(self, bases: Iterable[str | None], known: frozenset[str]) -> bool:
        """Say whether a class derives one of the known models.

        Args:
            bases: Its bases' qualified names, None for one that is no name we can follow.
            known: The models found so far, and the roots they descend from.

        Returns:
            Whether a base, followed through re-exports, is one of them.
        """
        models = [b is not None and self.resolve(b) in known for b in bases]
        return any(models)

    def errors_classes(self, app: Application) -> frozenset[str] | None:
        """The qualified names of the classes in `app`'s `errors.py`; empty while the file does
        not exist yet; None when the application has none (FOREIGN_RAISES does not apply)."""
        if app.errors is None:
            return None
        source = self.by_path.get(app.errors)
        classes = [] if source is None else [q for q, _ in source.module_classes]
        return frozenset(classes)


#: The measures of what a person writes: a migration's revision and a generated file are their generator's output,
#: and are not counted there (`Scan.kept`).
WRITTEN_ONLY: frozenset[Measure] = frozenset({
    Measure.DUPLICATED_LINES, Measure.LONG_FUNCTIONS, Measure.UNDOCUMENTED_ARGUMENTS, Measure.STRING_FORMATS,
    Measure.CONSTANTS_OUTSIDE_SETTINGS, Measure.TEXT_KEYED_DICTIONARIES, Measure.REPEATED_CONSTANTS,
    Measure.TEXT_KEY_READS})

class Scan(ABC):
    """One measure. `run` returns every finding of its measure over the population."""
    measure: ClassVar[Measure]
    advice: ClassVar[str]
    #: The published work its rule is drawn from (`regression_linter.metrics`), or `NO_SOURCE`.
    source: ClassVar[str]
    #: How the number falls without the code getting better: printed beside the fix.
    not_a_fix: ClassVar[str]
    #: The kinds its count is split by, each reported beside the whole; none for a scan that counts one kind.
    kinds: ClassVar[tuple[str, ...]] = ()
    @abstractmethod
    def run(self, population: Population) -> list[Finding]: ...

    def kept(self, sources: Sequence[Source]) -> list[Source]:
        """The modules of some that it counts.

        Args:
            sources: The modules.

        Returns:
            Each of them; for a measure of what a person writes (`WRITTEN_ONLY`), those that are neither a
            migration's revision nor a generated file.
        """
        everything = self.measure not in WRITTEN_ONLY
        return [s for s in sources if everything or not (s.generated or s.revision)]

    def quoted(self, source: Source, picked: Callable[[ast.AST, Bindings], bool], said: str) -> Iterator[Finding]:
        """Find each node of a Python module that a test picks out, and quote it.

        Args:
            source: The module read.
            picked: The test, given a node and what the module's names refer to.
            said: What a finding says after the quote.

        Returns:
            One finding for each node picked.
        """
        for node in ast.walk(source.tree):
            if picked(node, source.bindings):
                written = ast.unparse(node)[:STRUCTURE.quoted]
                detail = f"`{written}`{said}"
                yield Finding(path=source.path, line=node.lineno, measure=self.measure, detail=detail)

    @staticmethod
    def decorators(node: ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef) -> list[ast.expr]:
        """Read what decorates a class or a function.

        Args:
            node: The class or the function.

        Returns:
            Each decorator; one that is called (`@field_validator("id")`) by what is called.
        """
        return [d.func if type(d) is ast.Call else d for d in node.decorator_list]

    @staticmethod
    def registry(*scans: Scan) -> Mapping[Measure, Scan]:
        """`SCANS`: refuses a measure with two scans or with none."""
        out: dict[Measure, Scan] = {}
        for scan in scans:
            if scan.measure in out:
                twice = f"two scans for {scan.measure}"
                raise ValueError(twice)
            out[scan.measure] = scan
        missing = set(Measure) - set(out)
        if missing:
            none = f"no scan for {sorted(missing)}"
            raise ValueError(none)
        return out


class ModuleScan(Scan):
    """A measure decided one Python module at a time."""

    def run(self, population: Population) -> list[Finding]:
        return [f for s in self.kept(population.python) for f in self.findings(s, population)]

    @abstractmethod
    def findings(self, source: Source, population: Population) -> Iterator[Finding]: ...


class FreeFunctionLines(ModuleScan):
    measure = Measure.FREE_FUNCTION_LINES
    advice = ("a function whose first parameter is one of our objects is that class's method "
              "(plan §3); a module of pure helpers or a script is listed in FUNCTION_MODULES "
              "with its reason")
    source = NO_SOURCE
    not_a_fix = ("wrapping the loose functions in a class of static methods that holds no state, or listing the "
                 "module in FUNCTION_MODULES")

    def findings(self, source: Source, population: Population) -> Iterator[Finding]:
        if population.kind(source) is not None:
            return
        yield from self.all_findings(source)

    def all_findings(self, source: Source) -> Iterator[Finding]:
        """The findings with no module exemption: what a FUNCTION_MODULES entry exempts."""
        for fn in source.free_functions:
            if id(fn) not in source.route_handlers:
                lines = (fn.end_lineno or fn.lineno) - fn.lineno + 1
                detail = f"def {fn.name}: {lines} lines outside a class"
                yield Finding(path=source.path, line=fn.lineno, measure=self.measure, weight=lines, detail=detail)


class Dataclasses(ModuleScan):
    measure = Measure.DATACLASSES
    advice = "a frozen pydantic model, in the application's domains file (CLAUDE.md, Code layout)"
    source = NO_SOURCE
    not_a_fix = ("turning it into a plain class, a NamedTuple or a dict instead of a frozen pydantic model in the "
                 "domains file")

    def findings(self, source: Source, population: Population) -> Iterator[Finding]:
        if source.path in population.structure.stdlib_only_paths:
            return
        for node in ast.walk(source.tree):
            if isinstance(node, ast.ClassDef) and population.is_dataclass(source, node):
                detail = f"@dataclass class {node.name}"
                yield Finding(path=source.path, line=node.lineno, measure=self.measure, detail=detail)


class LooseModels(ModuleScan):
    measure = Measure.LOOSE_MODELS
    advice = ("a public model lives in the application's domains file (D3); a group of settings, in its settings "
              "file, which holds its groups")
    source = NO_SOURCE
    not_a_fix = ("renaming the model private (`_Name`), listing its module in MODEL_HOMES, or moving a model that is "
                 "not a group of settings into the settings file")

    def findings(self, source: Source, population: Population) -> Iterator[Finding]:
        layout, allowed = source.application, population.structure
        if layout.domains is None or source.path in (layout.domains, layout.settings, *layout.other_settings) \
                or source.path in allowed.stdlib_only_paths or source.path in allowed.model_home_paths:
            return
        yield from self.all_findings(source, population)

    def all_findings(self, source: Source, population: Population) -> Iterator[Finding]:
        """Public models outside any function, except request bodies of this module's routes."""
        bodies = self._route_bodies(source)
        module = source.dotted + "."
        for qualified, node in source.module_classes:
            hidden = [part.startswith("_") for part in qualified.removeprefix(module).split(".")]
            if qualified in population.models and not any(hidden) and node.name not in bodies:
                detail = f"model {node.name} outside the domains file"
                yield Finding(path=source.path, line=node.lineno, measure=self.measure, detail=detail)

    @staticmethod
    def _route_bodies(source: Source) -> frozenset[str]:
        """The names in the parameter annotations of this module's route handlers."""
        names: set[str] = set()
        for fn in ast.walk(source.tree):
            if isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)) \
                    and id(fn) in source.route_handlers:
                for arg in (*fn.args.posonlyargs, *fn.args.args, *fn.args.kwonlyargs):
                    if arg.annotation is not None:
                        names |= {n.id for n in ast.walk(arg.annotation) if isinstance(n, ast.Name)}
        return frozenset(names)


class RaiseKind(StrEnum):
    """What a counted raise raises, for the report."""
    BUILT_IN = "built-in"
    OURS = "ours, outside errors.py"
    THIRD_PARTY = "third-party"
    UNRESOLVED = "not a class name"


class ForeignRaises(ModuleScan):
    measure = Measure.FOREIGN_RAISES
    advice = "raise a class from the application's errors.py (R3); D5 lists the exemptions"
    source = NO_SOURCE
    not_a_fix = ("an errors.py class that only renames the built-in error it replaces, or raising it again from an "
                 "`except … as` name")

    def findings(self, source: Source, population: Population) -> Iterator[Finding]:
        errors = population.errors_classes(source.application)
        if errors is None:
            return
        validators = self._validator_functions(source)
        yield from self._walk(source, population, errors, validators, source.tree, None, None,
                              frozenset())

    def _walk(self, source: Source, population: Population, errors: frozenset[str],
              validators: frozenset[str], node: ast.AST,
              fn: ast.FunctionDef | ast.AsyncFunctionDef | None, owner: ast.ClassDef | None,
              handlers: frozenset[str]) -> Iterator[Finding]:
        """Every counted raise under `node`. `fn` is the innermost function, `owner` the class
        whose body defines it, `handlers` the names enclosing `except … as` clauses bound."""
        for child in ast.iter_child_nodes(node):
            inner_fn, inner_owner, inner_handlers = fn, owner, handlers
            match child:
                case ast.FunctionDef() | ast.AsyncFunctionDef():
                    inner_fn = child
                    inner_owner = node if isinstance(node, ast.ClassDef) else None
                    inner_handlers = frozenset()
                case ast.ExceptHandler(name=str() as name):
                    inner_handlers = handlers | {name}
                case ast.Raise(exc=ast.expr() as exc):
                    finding = self._judge(source, population, errors, validators, child, exc,
                                          fn, owner, handlers)
                    if finding is not None:
                        yield finding
            yield from self._walk(source, population, errors, validators, child, inner_fn,
                                  inner_owner, inner_handlers)

    def _judge(self, source: Source, population: Population, errors: frozenset[str],
               validators: frozenset[str], node: ast.Raise, exc: ast.expr,
               fn: ast.FunctionDef | ast.AsyncFunctionDef | None, owner: ast.ClassDef | None,
               handlers: frozenset[str]) -> Finding | None:
        target = exc.func if isinstance(exc, ast.Call) else exc
        if isinstance(target, ast.Name) and target.id in handlers:
            return None
        qualified = source.bindings.qualify(target)
        if qualified is not None and population.resolve(qualified) in errors:
            return None
        if fn is not None and self._exempt(source, qualified, fn, owner, validators):
            return None
        if qualified is None:
            kind = RaiseKind.UNRESOLVED
        elif qualified.startswith(STRUCTURE.builtin_prefix):
            kind = RaiseKind.BUILT_IN
        elif population.is_first_party(qualified):
            kind = RaiseKind.OURS
        else:
            kind = RaiseKind.THIRD_PARTY
        detail = f"raise {ast.unparse(target)} ({kind})"
        return Finding(path=source.path, line=node.lineno, measure=self.measure, detail=detail)

    @staticmethod
    def _exempt(source: Source, qualified: str | None,
                fn: ast.FunctionDef | ast.AsyncFunctionDef, owner: ast.ClassDef | None,
                validators: frozenset[str]) -> bool:
        """D5: the built-ins a library's protocol requires."""
        called = [d.func if isinstance(d, ast.Call) else d for d in fn.decorator_list]
        decorators = {source.bindings.qualify(d) for d in called}
        # D5: the built-ins pydantic's validator protocol requires, and pydantic's own refusal AT A FIELD, raised
        # from a validator. A `ValueError` from a model validator is reported at the model as a whole with a
        # "Value error," prefix; this is how a validator names the argument it is about instead
        # (`domains.ToolInput.needs_met`). Each is exempt only inside a pydantic validator.
        if qualified in {"builtins.ValueError", "builtins.AssertionError",
                         "pydantic.ValidationError.from_exception_data"}:
            # Pydantic's validator decorators.
            validating = [d is not None and d.split(".")[0] == "pydantic"
                          and d.rpartition(".")[2] in {"field_validator", "model_validator"} for d in decorators]
            return fn.name in validators or any(validating)
        if qualified == "builtins.TypeError":
            metaclass_bases = {"builtins.type", "abc.ABCMeta", "enum.EnumMeta", "enum.EnumType"}
            metaclass = [] if owner is None else [source.bindings.qualify(b) in metaclass_bases for b in owner.bases]
            return fn.name in {"__init_subclass__", "__class_getitem__"} or any(metaclass)
        if qualified == "builtins.NotImplementedError":
            return "abc.abstractmethod" in decorators
        return False

    @staticmethod
    def _validator_functions(source: Source) -> frozenset[str]:
        """The functions this module passes to pydantic's `AfterValidator`, `BeforeValidator` or
        `PlainValidator`."""
        names: set[str] = set()
        for call in ast.walk(source.tree):
            if not isinstance(call, ast.Call):
                continue
            wrapper = source.bindings.qualify(call.func)
            # Pydantic's wrappers a validator function is passed to.
            if wrapper is not None and wrapper.split(".")[0] == "pydantic" \
                    and wrapper.rpartition(".")[2] in {"AfterValidator", "BeforeValidator", "PlainValidator"}:
                names |= {a.id for a in call.args if isinstance(a, ast.Name)}
        return frozenset(names)


class LateImports(ModuleScan):
    measure = Measure.LATE_IMPORTS
    advice = ("every import in the module's top block (R4); a late import that keeps a box "
              "bootable is replaced by an injected factory")
    source = NO_SOURCE
    not_a_fix = "loading the module inside the function with `importlib.import_module` instead of an import statement"

    def findings(self, source: Source, population: Population) -> Iterator[Finding]:
        body = source.tree.body
        start = 1 if body and isinstance(body[0], ast.Expr) \
            and isinstance(body[0].value, ast.Constant) else 0
        top: set[int] = set()
        for st in body[start:]:
            if not isinstance(st, (ast.Import, ast.ImportFrom)):
                break
            top.add(id(st))
        yield from self._walk(source, source.tree, None, top)

    def _walk(self, source: Source, node: ast.AST, fn: str | None,
              top: set[int]) -> Iterator[Finding]:
        for child in ast.iter_child_nodes(node):
            match child:
                case ast.Import() | ast.ImportFrom() if id(child) not in top:
                    where = f"inside def {fn}" if fn else "after the module's top block"
                    detail = f"`{ast.unparse(child)}` {where}"
                    yield Finding(path=source.path, line=child.lineno, measure=self.measure, detail=detail)
                case ast.FunctionDef(name=name) | ast.AsyncFunctionDef(name=name):
                    yield from self._walk(source, child, name, top)
                case _:
                    yield from self._walk(source, child, fn, top)


class ImportForm(ModuleScan):
    measure = Measure.IMPORT_FORM
    advice = "import our own names as `from <module> import <function or class>`, unaliased (R4)"
    source = NO_SOURCE
    not_a_fix = ("reaching the module through `importlib` or `sys.modules`, or renaming the name where it is "
                 "defined only so the import needs no `as`")

    def findings(self, source: Source, population: Population) -> Iterator[Finding]:
        for node in ast.walk(source.tree):
            match node:
                case ast.Import(names=aliases):
                    for a in aliases:
                        if population.is_first_party(a.name):
                            yield self._finding(source, node, a, "imports a module")
                case ast.ImportFrom(level=level, names=aliases) if level:
                    for a in aliases:
                        yield self._finding(source, node, a, "is relative")
                case ast.ImportFrom(module=str() as module, names=aliases) \
                        if population.is_first_party(module):
                    for a in aliases:
                        dotted = module + "." + a.name
                        if a.asname:
                            yield self._finding(source, node, a, "renames a first-party name")
                        elif a.name != "*" and population.is_module(dotted):
                            yield self._finding(source, node, a, "imports a module")

    def _finding(self, source: Source, node: ast.Import | ast.ImportFrom, alias: ast.alias,
                 why: str) -> Finding:
        named = alias.name + (f" as {alias.asname}" if alias.asname else "")
        detail = f"`{named}` {why}"
        return Finding(path=source.path, line=node.lineno, measure=self.measure, detail=detail)


class DuplicatedLines(Scan):
    measure = Measure.DUPLICATED_LINES
    advice = ("the block is written once and called; a family behind one interface (CLAUDE.md, "
              "'When N things do one job'). The finding names where the other copy is")
    source = REFACTORING
    not_a_fix = ("reordering, reflowing or splitting a copy into pieces under six lines so its lines stop matching "
                 "while both copies stay")


    def run(self, population: Population) -> list[Finding]:
        return self.duplicates(population, renamed=True)

    def duplicates(self, population: Population, *, renamed: bool) -> list[Finding]:
        """One finding per run of duplicated significant lines, weighing its length. `renamed`
        is the gated count; without it, names are kept (the exact count, D9)."""
        counted = {s.path for s in self.kept(population.sources)}
        out: list[Finding] = []
        for lexed in population.lexed.values():
            kept = {path: lines for path, lines in lexed.items() if path in counted}
            out += self._findings(kept, renamed)
        return out

    def _findings(self, lexed: Mapping[str, list[SignificantLine]],
                  renamed: bool) -> list[Finding]:
        places = self._places(lexed, renamed)
        partners = self._partners(places)
        return [found for path, marked in sorted(partners.items()) for found in self._blocks(path, lexed, marked)]

    def _places(self, lexed: Mapping[str, list[SignificantLine]],
                renamed: bool) -> dict[bytes, list[tuple[str, int]]]:
        """Find where each window of significant lines begins.

        Args:
            lexed: Each module's significant lines.
            renamed: Whether a window's names are renamed by first occurrence before it is compared.

        Returns:
            Each window's digest, and the module and the line each copy of it begins at; a window that is data has
            none.
        """
        places: dict[bytes, list[tuple[str, int]]] = {}
        for path, lines in lexed.items():
            starts = len(lines) - STRUCTURE.window + 1
            for start in range(starts):
                key = self._key(lines[start:start + STRUCTURE.window], renamed)
                if key is not None:
                    places.setdefault(key, []).append((path, start))
        return places

    @staticmethod
    def _partners(places: Mapping[bytes, list[tuple[str, int]]]
                  ) -> dict[str, dict[int, set[tuple[str, int]]]]:
        """Mark every line of every window found more than once with where its other copies begin.

        Args:
            places: Each window's digest, and where each copy of it begins.

        Returns:
            Each module, each of its marked lines, and the copies elsewhere that line is part of.
        """
        partners: dict[str, dict[int, set[tuple[str, int]]]] = {}
        for found in places.values():
            if len(found) < 2:
                continue
            for path, start in found:
                # Enough other places to name in a report; a window seen hundreds of times
                # needs no more than that.
                others = {(p, s) for p, s in found[:2 * STRUCTURE.partners + 1] if (p, s) != (path, start)}
                marked = partners.setdefault(path, {})
                end = start + STRUCTURE.window
                for at in range(start, end):
                    marked.setdefault(at, set()).update(others)
        return partners

    def _blocks(self, path: str, lexed: Mapping[str, list[SignificantLine]],
                marked: Mapping[int, set[tuple[str, int]]]) -> Iterator[Finding]:
        """Gather a module's marked lines into runs, each one finding.

        Args:
            path: The module.
            lexed: Each module's significant lines.
            marked: The module's marked lines, and where their other copies begin.

        Returns:
            One finding for each run of consecutive marked lines, in order.
        """
        run: list[int] = []
        for at in sorted(marked):
            if run and at != run[-1] + 1:
                yield self._block(path, lexed, run, marked)
                run = []
            run.append(at)
        yield self._block(path, lexed, run, marked)

    def _block(self, path: str, lexed: Mapping[str, list[SignificantLine]], run: list[int],
               marked: Mapping[int, set[tuple[str, int]]]) -> Finding:
        """One run of duplicated lines, naming where the other copies begin: overlapping
        windows of one copy are one place."""
        places: list[tuple[str, int]] = []
        previous: tuple[str, int] | None = None
        copies = [marked[at] for at in run]
        for p, s in sorted(set().union(*copies)):
            if previous is None or previous[0] != p or s - previous[1] >= STRUCTURE.window:
                places.append((p, s))
            previous = p, s
        named = [f"{p}:{lexed[p][s].number}" for p, s in places[:STRUCTURE.partners]]
        shown = ", ".join(named)
        more = " and elsewhere" if len(places) > STRUCTURE.partners else ""
        lines = lexed[path]
        detail = f"{len(run)} significant lines through line {lines[run[-1]].number}, also at {shown}{more}"
        return Finding(path=path, line=lines[run[0]].number, measure=self.measure, weight=len(run), detail=detail)

    @staticmethod
    def _key(window: Sequence[SignificantLine], renamed: bool) -> bytes | None:
        """The window's digest, or None when it is data (too few tokens, or no logic token)."""
        sizes = [len(line.tokens) for line in window]
        logic = [line.logic for line in window]
        if sum(sizes) < STRUCTURE.min_tokens or not any(logic):
            return None
        names: dict[str, str] = {}
        parts: list[str] = []
        for line in window:
            for tok, is_name in zip(line.tokens, line.names):
                part = names.setdefault(tok, str(len(names))) if renamed and is_name else tok
                parts.append(part)
            parts.append("\n")
        return hashlib.blake2b("\x1f".join(parts).encode("utf-8"), digest_size=16).digest()


DUPLICATES = DuplicatedLines()
FREE_FUNCTIONS = FreeFunctionLines()
LOOSE = LooseModels()
class Calculation(StrEnum):
    """What kind of calculation a call's argument is, as a finding says it (`CalculationsInCalls`)."""
    OPERATION = "an operation"                 # a + b, a - b, root / name, a | b, -a
    CONDITION = "a condition"                  # a == b, a in b, a and b, a or b, not a
    CHOICE = "a choice"                        # x if c else y
    COMPREHENSION = "a comprehension"          # [f(y) for y in ys], and a generator
    LAMBDA = "a lambda"
    FORMATTED = "a formatted string"           # f"{a} of {b}"
    ASSIGNMENT = "an assignment"               # (x := f())


class CalculationsInCalls(ModuleScan):
    measure = Measure.CALCULATIONS_IN_CALLS
    advice = "work it out on the line before the call, under a name, and pass the name"
    source = NO_SOURCE
    not_a_fix = ("moving the calculation into a one-use helper, a lambda, or a variable whose name says nothing "
                 "(`tmp`, `value`)")

    def findings(self, source: Source, population: Population) -> Iterator[Finding]:
        """Find each calculation written as a call's argument in a module.

        Args:
            source: The module read.
            population: Every module; not read by this measure.

        Returns:
            One finding for each such argument, quoting it and naming its kind.
        """
        calls = (node for node in ast.walk(source.tree) if type(node) is ast.Call)
        for call in calls:
            for argument in (*call.args, *(keyword.value for keyword in call.keywords)):
                kind = self.kind(argument)
                if kind is not None:
                    written = ast.unparse(argument)[:STRUCTURE.quoted]
                    detail = f"`{written}`: {kind.value} written inside a call"
                    yield Finding(path=source.path, line=argument.lineno, measure=self.measure, detail=detail)

    @staticmethod
    def kind(argument: ast.expr) -> Calculation | None:
        """Say which calculation an argument is.

        Args:
            argument: One argument of a call, as written.

        Returns:
            Its kind, or None for what is none: Python's own syntax, so every other kind of expression is the last
            case (a name, a constant, a call, an index, a literal).
        """
        match argument:
            case ast.UnaryOp(op=ast.Not()) | ast.BoolOp() | ast.Compare():
                return Calculation.CONDITION
            case ast.UnaryOp(operand=ast.Constant()):
                return None                                   # a negative number is a constant
            case ast.BinOp() | ast.UnaryOp():
                return Calculation.OPERATION
            case ast.IfExp():
                return Calculation.CHOICE
            case ast.ListComp() | ast.SetComp() | ast.DictComp() | ast.GeneratorExp():
                return Calculation.COMPREHENSION
            case ast.Lambda():
                return Calculation.LAMBDA
            case ast.JoinedStr():
                return Calculation.FORMATTED if StringFormats.filled(argument) else None
            case ast.NamedExpr():
                return Calculation.ASSIGNMENT
            case _:
                return None


class LongFunctions(ModuleScan):
    measure = Measure.LONG_FUNCTIONS
    advice = ("break it into the steps it does, each a method with a name and its own words, and leave "
              "the list of them")
    source = REFACTORING
    not_a_fix = ("cutting it into pieces named for their order (`_first_half`, `_step2`) rather than for what each "
                 "does, or packing statements onto fewer, longer lines")
    #: The most lines a function's body runs to before it is long.
    MOST: ClassVar[int] = STRUCTURE.long_functions_most
    #: The histogram's bins, each by the most lines it holds; a last bin holds every longer function.
    BINS: ClassVar[tuple[int, ...]] = STRUCTURE.long_functions_bins

    def findings(self, source: Source, population: Population) -> Iterator[Finding]:
        """Find each function of a module whose body is long.

        Args:
            source: The module read.
            population: Every module read.

        Returns:
            One finding for each function over `MOST` lines, saying how many.
        """
        for function, lines in self.lengths(source, population):
            if lines > self.MOST:
                detail = f"def {function.name}: {lines} lines"
                yield Finding(path=source.path, line=function.lineno, measure=self.measure, detail=detail)

    @classmethod
    def lengths(cls, source: Source, population: Population
                ) -> Iterator[tuple[ast.FunctionDef | ast.AsyncFunctionDef, int]]:
        """Measure every function and method of a module, at any depth.

        Args:
            source: The module read.
            population: Every module read.

        Returns:
            Each function with how many lines its body runs to.
        """
        for node in ast.walk(source.tree):
            match node:
                case ast.FunctionDef() | ast.AsyncFunctionDef():
                    yield node, cls.lines(node)
                case _:
                    pass

    @staticmethod
    def lines(function: ast.FunctionDef | ast.AsyncFunctionDef) -> int:
        """Count the lines a function's body runs to.

        Args:
            function: The function measured.

        Returns:
            The lines from the body's first statement to its last, the docstring left out.
        """
        documented = ast.get_docstring(function, clean=False) is not None
        body = function.body[1:] if documented else function.body
        if not body:
            return 0
        last = body[-1].end_lineno or body[-1].lineno
        first = body[0].lineno
        return last - first + 1

    @classmethod
    def histogram(cls, population: Population) -> Mapping[str, int]:
        """Count the functions of the tree by how long they are.

        Args:
            population: Every module read.

        Returns:
            Each bin, by its words and in order, with how many functions fall in it.
        """
        edges = (0, *cls.BINS)
        longest = f"over {cls.BINS[-1]}"
        names = [*(f"{low + 1}-{high}" for low, high in zip(edges, cls.BINS)), longest]
        counted = dict.fromkeys(names, 0)
        for source in population.python:
            for _function, lines in cls.lengths(source, population):
                at_least_one = max(lines, 1)
                counted[names[bisect.bisect_left(cls.BINS, at_least_one)]] += 1
        return counted


class UndocumentedArguments(ModuleScan):
    measure = Measure.UNDOCUMENTED_ARGUMENTS
    advice = ("say what each argument is in the docstring: one sentence, a blank line, then `Args:` with an "
              "entry for every parameter but `self` and `cls`")
    source = NO_SOURCE
    not_a_fix = "an `Args:` entry that only repeats the parameter's name (`row: The row.`)"
    #: What a method's first parameter is named: the class says what it is, so no entry is asked for it.
    OWN: ClassVar[frozenset[str]] = frozenset({"self", "cls"})

    def findings(self, source: Source, population: Population) -> Iterator[Finding]:
        """Find each function of a module whose docstring leaves an argument out.

        Args:
            source: The module read.
            population: Every module read.

        Returns:
            One finding for each such function, naming the arguments with no entry.
        """
        methods = self.methods(source.tree)
        for node in ast.walk(source.tree):
            match node:
                case ast.FunctionDef() | ast.AsyncFunctionDef():
                    described = self.described(node)
                    is_method = node in methods
                    missing = [name for name in self.taken(node, is_method) if name not in described]
                    if missing:
                        detail = f"def {node.name}: no entry under `Args:` for {', '.join(missing)}"
                        yield Finding(path=source.path, line=node.lineno, measure=self.measure, detail=detail)
                case _:
                    pass

    @staticmethod
    def methods(tree: ast.Module) -> frozenset[ast.FunctionDef | ast.AsyncFunctionDef]:
        """Find the functions written directly in a class's body.

        Args:
            tree: The module's syntax tree.

        Returns:
            Those functions: the ones whose first parameter may be `self` or `cls`.
        """
        classes = [node for node in ast.walk(tree) if type(node) is ast.ClassDef]
        members = {member for found in classes for member in found.body
                   if type(member) in (ast.FunctionDef, ast.AsyncFunctionDef)}
        return frozenset(members)

    @classmethod
    def taken(cls, function: ast.FunctionDef | ast.AsyncFunctionDef, is_method: bool) -> tuple[str, ...]:
        """Name what a function takes, in the order it takes it.

        Args:
            function: The function read.
            is_method: Whether it is written directly in a class's body.

        Returns:
            Every parameter's name, `*rows` and `**options` by their bare names, without a method's `self` or `cls`.
        """
        takes = function.args
        named = [each.arg for each in (*takes.posonlyargs, *takes.args, *takes.kwonlyargs)]
        if is_method and named and named[0] in cls.OWN:
            named = named[1:]
        gathered = [each.arg for each in (takes.vararg, takes.kwarg) if each is not None]
        return (*named, *gathered)

    @classmethod
    def described(cls, function: ast.FunctionDef | ast.AsyncFunctionDef) -> frozenset[str]:
        """Read the names a docstring's `Args:` section enters.

        Args:
            function: The function whose docstring is read.

        Returns:
            Each name entered: a line at the section's own indent that begins `name:` or `name (type):`. None
            where there is no docstring or no such section.
        """
        lines = (ast.get_docstring(function) or "").splitlines()
        # The line a docstring's list of arguments begins with.
        headings = [at for at, line in enumerate(lines) if line.strip() == "Args:"]
        if not headings:
            return frozenset()
        section = list(itertools.takewhile(str.strip, lines[headings[0] + 1:]))
        indents = [len(line) - len(line.lstrip()) for line in section]
        entries = [line.strip() for line, indent in zip(section, indents) if indent == indents[0]]
        names = {entry.partition(":")[0].partition("(")[0].strip().lstrip("*") for entry in entries}
        return frozenset(names)


class Filling(StrEnum):
    """How text is filled with a value, as a finding says it (`StringFormats`)."""
    FORMATTED = "an f-string"                  # f"{a} of {b}"
    FORMAT_METHOD = "a .format call"           # template.format(name=name)
    PERCENT = "a % on text"                    # "%s of %s" % (a, b)
    JOINED = "a + on text"                     # "Dear " + name, and text += "."
    TEMPLATE = "a template literal"            # TypeScript: `${a} of ${b}`


class StringFormats(ModuleScan):
    """One finding per place text is filled with a value (`Filling`). A `.format(…)` call counts whatever it is
    called on: the syntax cannot tell a template held by a name from another `format`. A `+` chain counts once.
    Not counted:
      text with nothing filled in, a docstring, an annotation: nothing is filled;
      `"".join(…)` and logging's own `%s` arguments: no format of the syntax;
      a `%` with a name on its left: the syntax cannot tell it from a remainder."""
    measure = Measure.STRING_FORMATS
    advice = ('a log line\'s values are keyword fields on the logger (CLAUDE.md, "How to log"); an error\'s words '
              'live in its exception class in errors.py (CLAUDE.md, "Code layout", rule 3)')
    source = NO_SOURCE
    not_a_fix = ('swapping one way of filling for another: a + for an f-string, "".join, or str() then '
                 'concatenation')

    def run(self, population: Population) -> list[Finding]:
        """Find every place text is filled: Python by its syntax, the web app's TypeScript by its tokens.

        Args:
            population: Every module read.

        Returns:
            The findings, Python's first.
        """
        written = [s for s in self.kept(population.sources) if s.language is Language.TYPESCRIPT]
        templates = [f for s in written for f in self.templates(s)]
        return [*super().run(population), *templates]

    def findings(self, source: Source, population: Population) -> Iterator[Finding]:
        """Find each place a Python module fills text with a value.

        Args:
            source: The module read.
            population: Every module read.

        Returns:
            One finding for each, quoting it and naming how it fills.
        """
        nodes = list(ast.walk(source.tree))
        inner = self.inner(nodes)
        for node in nodes:
            filling = None if id(node) in inner else self.filling(node)
            if filling is not None:
                written = ast.unparse(node)[:STRUCTURE.quoted]
                detail = f"`{written}`: {filling.value}"
                yield Finding(path=source.path, line=node.lineno, measure=self.measure, detail=detail)

    def templates(self, source: Source) -> Iterator[Finding]:
        """Find each template literal of a TypeScript module that fills a value.

        Args:
            source: The module read.

        Returns:
            One finding for each, quoting it.
        """
        for row, kind, text in TypeScriptLexer._raw(source):
            # a template literal that fills in a value
            if kind is TsToken.STRING and text.startswith("`") and STRUCTURE.template_fill in text:
                written = text[:STRUCTURE.quoted]
                detail = f"{written}: {Filling.TEMPLATE.value}"
                yield Finding(path=source.path, line=row, measure=self.measure, detail=detail)

    @classmethod
    def filling(cls, node: ast.AST) -> Filling | None:
        """Say how a piece of syntax fills text, if it does.

        Args:
            node: Any node of a module, but a format spec or a link below the top of a `+` chain (`inner`).

        Returns:
            How it fills; None for what fills nothing: Python's own syntax, so every other node is the last case.
        """
        match node:
            case ast.JoinedStr() if cls.filled(node):
                return Filling.FORMATTED
            # `str.format` fills a text template
            case ast.Call(func=ast.Attribute(attr=method)) if method == "format":
                return Filling.FORMAT_METHOD
            case ast.BinOp(op=ast.Mod(), left=ast.Constant(value=str())):
                return Filling.PERCENT
            case ast.BinOp(op=ast.Add()) if cls.joins(cls.links(node)):
                return Filling.JOINED
            case ast.AugAssign(op=ast.Add(), value=value) if cls.texts(cls.links(value)):
                return Filling.JOINED
            case _:
                return None

    @staticmethod
    def filled(node: ast.JoinedStr) -> bool:
        """Say whether an f-string holds a value.

        Args:
            node: The f-string.

        Returns:
            Whether any part of it is a value filled in.
        """
        values = [part for part in node.values if type(part) is ast.FormattedValue]
        return bool(values)

    @staticmethod
    def text(node: ast.expr) -> bool:
        """Say whether an expression is text written out.

        Args:
            node: The expression.

        Returns:
            Whether it is a string or an f-string.
        """
        return type(node) is ast.JoinedStr or (type(node) is ast.Constant and type(node.value) is str)

    @classmethod
    def texts(cls, links: Sequence[ast.expr]) -> bool:
        """Say whether any link of a `+` chain is text written out.

        Args:
            links: The chain's links.

        Returns:
            Whether one is.
        """
        written = [cls.text(link) for link in links]
        return any(written)

    @classmethod
    def joins(cls, links: Sequence[ast.expr]) -> bool:
        """Say whether a `+` chain joins text written out to something that is not.

        Args:
            links: The chain's links.

        Returns:
            Whether some link is text written out and some is not.
        """
        written = [cls.text(link) for link in links]
        return any(written) and not all(written)

    @classmethod
    def links(cls, node: ast.expr) -> list[ast.expr]:
        """Read the links of a `+` chain, in order.

        Args:
            node: The chain's top, or any expression (a chain of one link).

        Returns:
            Each operand that is not itself a `+`.
        """
        match node:
            case ast.BinOp(op=ast.Add(), left=left, right=right):
                return [*cls.links(left), *cls.links(right)]
            case _:
                return [node]

    @classmethod
    def inner(cls, nodes: Iterable[ast.AST]) -> frozenset[int]:
        """Find the nodes counted as part of another: a format spec, and a `+` below the top of its chain.

        Args:
            nodes: Every node of a module.

        Returns:
            Their ids.
        """
        found: set[int] = set()
        for node in nodes:
            match node:
                case ast.FormattedValue(format_spec=ast.JoinedStr() as spec):
                    found.add(id(spec))
                case ast.BinOp(op=ast.Add(), left=left, right=right):
                    found |= cls.chained(left, right)
                case ast.AugAssign(op=ast.Add(), value=value):
                    found |= cls.chained(value)
                case _:
                    pass
        return frozenset(found)

    @staticmethod
    def chained(*sides: ast.expr) -> set[int]:
        """Find which sides of a `+` are themselves a `+`.

        Args:
            sides: The sides.

        Returns:
            Their ids.
        """
        added = {id(side) for side in sides if type(side) is ast.BinOp and type(side.op) is ast.Add}
        return added


class ConstantsOutsideSettings(ModuleScan):
    """One finding per name bound to a fixed value (`fixed`) at module level or directly in a class body, in a file
    that is not one of its application's settings files. Not counted:
      a settings file (`Application.settings` and `other_settings`): it is where a fixed value belongs;
      a migration's revision and a generated file: their generator's output (`WRITTEN_ONLY`);
      an enum's members: every name its body binds is one;
      a model's field default: a name annotated, not ClassVar, in a pydantic model, a dataclass or a NamedTuple, but
        in a settings file a class that derives one of `STRUCTURE.model_roots` itself, such as a NamedTuple: a group
        of settings, whose fields are how the file binds its values (`bound` reads them);
      a dunder name, `__all__` among them: Python's own;
      a type alias (`TypeAlias`), and what TypeVar, ParamSpec, TypeVarTuple or NewType makes: a type;
      a name bound to another name, an enum member, or anything holding one: not a fixed value;
      a test: outside the population, as for every measure here."""
    measure = Measure.CONSTANTS_OUTSIDE_SETTINGS
    advice = "name it in the application's settings file and import it"
    source = NO_SOURCE
    not_a_fix = ('moving the value onto a class, an instance attribute or a function default, or into a second '
                 '"constants" module that is not the settings file')

    def findings(self, source: Source, population: Population) -> Iterator[Finding]:
        """Find each name a module binds to a fixed value.

        Args:
            source: The module read.
            population: Every module read, which says which classes are models and which enums.

        Returns:
            One finding for each, quoting it and saying where it is bound.
        """
        own = source.path in (source.application.settings, *source.application.other_settings)
        if own:
            return
        for owner, name, value, line in self.bound(source, population):
            if self.fixed(value, source.bindings):
                written = ast.unparse(value)[:STRUCTURE.quoted]
                # What a finding names as where a name at module level is bound; in a class, it names the class.
                where = "the module" if owner is None else owner
                detail = f"`{name} = {written}` in {where}"
                yield Finding(path=source.path, line=line, measure=self.measure, detail=detail)

    def bound(self, source: Source, population: Population) -> Iterator[tuple[str | None, str, ast.expr, int]]:
        """Read every name a module binds at module level or directly in a class body that is not an enum; in a
        settings file, the fields of a group of settings too: a class that derives one of `STRUCTURE.model_roots`
        itself (a NamedTuple, a TypedDict, a pydantic model), whose fields are how the file binds its values.

        Args:
            source: The module read.
            population: Every module, which says which classes are models and which enums.

        Returns:
            Each binding's class (None at module level, else its name inside the module), name, value and line.
        """
        for statement in self.statements(source.tree):
            yield from self.named(None, statement, source.bindings, False)
        module = source.dotted + "."
        settings = source.path in (source.application.settings, *source.application.other_settings)
        for qualified, node in source.module_classes:
            if qualified not in population.enums:
                owner = qualified.removeprefix(module)
                roots = {source.bindings.qualify(base) for base in node.bases} & STRUCTURE.model_roots
                is_model = qualified in population.models and not (settings and roots)
                for statement in self.statements(node):
                    yield from self.named(owner, statement, source.bindings, is_model)

    @classmethod
    def statements(cls, node: ast.AST) -> Iterator[ast.Assign | ast.AnnAssign]:
        """Find the assignments of one scope, inside its `if`, `try`, `with` and loops but not its functions or classes.

        Args:
            node: The module or the class.

        Returns:
            Each assignment, in order.
        """
        for child in ast.iter_child_nodes(node):
            match child:
                case ast.Assign() | ast.AnnAssign():
                    yield child
                case ast.FunctionDef() | ast.AsyncFunctionDef() | ast.ClassDef():
                    pass
                case ast.stmt() | ast.excepthandler() | ast.match_case():
                    yield from cls.statements(child)
                case _:
                    pass

    @classmethod
    def named(cls, owner: str | None, statement: ast.Assign | ast.AnnAssign, bindings: Bindings,
              is_model: bool) -> Iterator[tuple[str | None, str, ast.expr, int]]:
        """Read the names one assignment binds, but those the class docstring leaves out.

        Args:
            owner: The class it is in, None at module level.
            statement: The assignment.
            bindings: What the module's names refer to.
            is_model: Whether the class is a model, whose annotated names are its fields.

        Returns:
            Each name kept, as `bound` says it.
        """
        match statement:
            case ast.Assign(targets=targets, value=value):
                names = [target.id for target in targets if type(target) is ast.Name]
            case ast.AnnAssign(target=ast.Name(id=name), annotation=annotation, value=ast.expr() as value):
                field = is_model and not bindings.class_own(annotation)
                # What marks an annotated name as a type alias.
                alias = bindings.qualify(annotation) in {"typing.TypeAlias", "typing_extensions.TypeAlias"}
                names = [] if field or alias else [name]
            case _:
                return
        made = cls.called(value.func) if type(value) is ast.Call else None
        # The calls that make a type, by name: what they bind is a type, not a value.
        if made in {"TypeVar", "ParamSpec", "TypeVarTuple", "NewType"}:
            return
        for name in names:
            if not (name.startswith("__") and name.endswith("__")):
                yield owner, name, value, statement.lineno

    @classmethod
    def fixed(cls, value: ast.expr, bindings: Bindings) -> bool:
        """Say whether a value is fixed: written out from literals alone.

        Args:
            value: What a name is bound to.
            bindings: What the module's names refer to.

        Returns:
            Whether it is text, bytes, a number or a truth value; arithmetic of those; a tuple, list, set or
            dictionary of them, not empty; or a class built from them alone (`timedelta(minutes=1)`). None and
            `...` are placeholders. Python's own syntax, so every other expression is the last case.
        """
        match value:
            case ast.Constant(value=held):
                return held is not None and held is not Ellipsis
            case ast.JoinedStr():
                return not StringFormats.filled(value)
            case ast.UnaryOp(operand=operand):
                return cls.fixed(operand, bindings)
            case ast.BinOp(left=left, right=right):
                return cls.fixed(left, bindings) and cls.fixed(right, bindings)
            case ast.Tuple(elts=items) | ast.List(elts=items) | ast.Set(elts=items):
                return cls.all_fixed(items, bindings)
            case ast.Dict(keys=keys, values=items) if None not in keys:
                return cls.all_fixed([*keys, *items], bindings)
            case ast.Call(func=func, args=items, keywords=keywords) if cls.constructs(func, bindings):
                given = [keyword.value for keyword in keywords]
                return cls.all_fixed([*items, *given], bindings)
            case _:
                return False

    @classmethod
    def all_fixed(cls, items: Sequence[ast.expr | None], bindings: Bindings) -> bool:
        """Say whether a display's or a call's items are all fixed, and there is one at least.

        Args:
            items: The items.
            bindings: What the module's names refer to.

        Returns:
            Whether there are some and each is fixed.
        """
        each = [item is not None and cls.fixed(item, bindings) for item in items]
        return bool(each) and all(each)

    @classmethod
    def constructs(cls, func: ast.expr, bindings: Bindings) -> bool:
        """Say whether a call builds an object of a class, by how the callee is named.

        Args:
            func: What is called.
            bindings: What the module's names refer to.

        Returns:
            Whether it is a class in CapWords (PEP 8) or one of `STRUCTURE.lower_case_types`.
        """
        called = cls.called(func) or ""
        return bindings.qualify(func) in STRUCTURE.lower_case_types or called[:1].isupper()

    @staticmethod
    def called(func: ast.expr) -> str | None:
        """Read the last name of what is called.

        Args:
            func: What is called.

        Returns:
            `Path` for `Path` and `pathlib.Path`; None for what is no name.
        """
        match func:
            case ast.Name(id=name) | ast.Attribute(attr=name):
                return name
            case _:
                return None


class TextKeyedDictionaries(ModuleScan):
    """One finding per dictionary made with a key of text: a display (`{…}`) with a key written as text, and a
    `dict(…)` call given keyword arguments, the same thing spelled differently. A dictionary inside another is its
    own. Not counted:
      a dictionary whose keys are all enum members, ids or other names: an enum-keyed registry is allowed (CLAUDE.md,
      "Clean as you go", rule 3);
      an empty `{}`, a set and a comprehension: no key written as text;
      a text key read or stored by subscript (`row["id"]`) or written in an annotation: no dictionary is made."""
    measure = Measure.TEXT_KEYED_DICTIONARIES
    advice = ("a frozen pydantic model in the application's domains.py, or the typed keyword arguments the callee "
              "takes")
    source = NO_SOURCE
    not_a_fix = "`dict(account=account)`, filling an empty `{}` key by key, or lifting the key's text into a constant"

    def findings(self, source: Source, population: Population) -> Iterator[Finding]:
        """Find each dictionary a module makes with a key of text.

        Args:
            source: The module read.
            population: Every module read.

        Returns:
            One finding for each, quoting it.
        """
        yield from self.quoted(source, self.keyed_by_text, ": a dictionary keyed by text")

    @staticmethod
    def keyed_by_text(node: ast.AST, bindings: Bindings) -> bool:
        """Say whether a piece of syntax makes a dictionary with a key of text.

        Args:
            node: Any node of a module.
            bindings: What the module's names refer to.

        Returns:
            Whether it is a display with a key written as text, or `dict` called with keyword arguments: Python's
            own syntax, so every other node is the last case.
        """
        match node:
            case ast.Dict(keys=keys):
                texts = [key is not None and StringFormats.text(key) for key in keys]
                return any(texts)
            case ast.Call(func=func, keywords=keywords) if bindings.qualify(func) == "builtins.dict":
                named = [keyword.arg is not None for keyword in keywords]
                return any(named)
            case _:
                return False


CONSTANTS = ConstantsOutsideSettings()


class LiteralKind(StrEnum):
    """What a name is bound to, where it is bound to a literal alone (`LiteralConstants`)."""
    TEXT = "text"                # PYPROJECT = "pyproject.toml", and bytes
    NUMBER = "number"            # WIDEST = 200
    COLLECTION = "collection"    # SUFFIXES = (".ts", ".tsx"), and frozenset({".ts", ".tsx"})


class Bound(NamedTuple):
    """One name a module binds to a literal alone, as a language's reader finds it (`Literals`)."""
    #: The class or type whose body binds it, by its name inside the module; None at module level.
    owner: str | None
    name: str
    #: The literal as written.
    written: str
    line: int
    kind: LiteralKind


class Literals(ABC):
    """One language's reader of the names a module binds to a literal alone: `LITERALS` keeps one for each
    language."""
    language: ClassVar[Language]

    @abstractmethod
    def bound(self, source: Source, population: Population) -> Iterator[Bound]:
        """Read the names a module binds to a literal alone.

        Args:
            source: The module read.
            population: Every module read.

        Returns:
            Each name bound at module level or directly in a type's body, with its literal and its kind.
        """


class LiteralConstants(Scan):
    """One finding per name bound, at module level or directly in a class's or a type's body, to a literal alone
    (`LiteralKind`): text; a number; or a collection written out from text and numbers. What binds a name, and what
    a literal is, are each language's own (`LITERALS`). A model's field default and a stored property's are
    bindings like any other, and the settings file is read like any other file: a name there is still a name for a
    literal. Not counted in any language: 0, 1, a truth value and nothing (None, `null`, `nil`); an enum's members;
    text filled with a value; a dictionary; an empty collection; a name bound inside a function. The reasoning, the
    works for it and the works against it are `research/structure.literal_constants.md`."""
    measure = Measure.LITERAL_CONSTANTS
    advice = ("write a literal one place reads where it is read; make a key a typed model's field, a name the "
              "code's own (`__name__`) and a closed set an enum; keep a name only for a real choice, a threshold or "
              "a value several places read")
    source = GO_STYLE
    not_a_fix = ("wrapping the literal in a call or building it from parts, or moving it into a function, a "
                 "dictionary or another file under the same name")
    kinds = tuple(LiteralKind)

    def run(self, population: Population) -> list[Finding]:
        """Find each name a module binds to a literal alone, by its language's reader.

        Args:
            population: Every module read.

        Returns:
            One finding for each, quoting it and saying where it is bound and which kind it is.
        """
        found: list[Finding] = []
        for source in population.sources:
            for each in LITERALS[source.language].bound(source, population):
                written = each.written[:STRUCTURE.quoted]
                where = "the module" if each.owner is None else each.owner
                detail = f"`{each.name} = {written}` in {where}: {each.kind.value}"
                found.append(Finding(path=source.path, line=each.line, measure=self.measure, detail=detail,
                                     kind=each.kind))
        return found


class PythonLiterals(Literals):
    """Python, by its syntax. A name is bound by an assignment at module level or directly in a class body, to: text
    or bytes; a number; or a tuple, a list or a set written out from text and numbers, as it is or handed to
    `tuple`, `list`, `set` or `frozenset`. `A, B = "a", "b"` binds two. Not counted, besides what no language counts:
      an enum's members: each is the one place its value is written;
      a dunder name (`__all__`, `__slots__`): Python's own;
      a type alias (`TypeAlias`), and what TypeVar, ParamSpec, TypeVarTuple or NewType makes: a type;
      arithmetic, and any other call (`ConfigDict(…)`): no literal alone."""
    language = Language.PYTHON

    def bound(self, source: Source, population: Population) -> Iterator[Bound]:
        """Read the names a Python module binds to a literal alone.

        Args:
            source: The module read.
            population: Every module read, which says which classes are enums.

        Returns:
            Each one, with its literal as Python writes it again and its kind.
        """
        for owner, name, value, line in self.named(source, population):
            kind = self.kind(value, source.bindings)
            if kind is not None:
                yield Bound(owner, name, ast.unparse(value), line, kind)

    def named(self, source: Source, population: Population) -> Iterator[tuple[str | None, str, ast.expr, int]]:
        """Read every name a module binds at module level or directly in a class body that is not an enum, a model's
        fields among them.

        Args:
            source: The module read.
            population: Every module, which says which classes are enums.

        Returns:
            Each binding's class (None at module level, else its name inside the module), name, value and line.
        """
        module = source.dotted + "."
        classes = [(qualified.removeprefix(module), node) for qualified, node in source.module_classes
                   if qualified not in population.enums]
        for owner, scope in [(None, source.tree), *classes]:
            for statement in CONSTANTS.statements(scope):
                for single in self.singly(statement):
                    yield from CONSTANTS.named(owner, single, source.bindings, False)

    @staticmethod
    def singly(statement: ast.Assign | ast.AnnAssign) -> Iterator[ast.Assign | ast.AnnAssign]:
        """Read an assignment as one for each name it binds by position.

        Args:
            statement: The assignment.

        Returns:
            `A = "a"` and `B = "b"` for `A, B = "a", "b"`; any other assignment as it is.
        """
        match statement:
            case ast.Assign(targets=[ast.Tuple(elts=names)], value=ast.Tuple(elts=values) | ast.List(elts=values)) \
                    if len(names) == len(values):
                for name, value in zip(names, values):
                    yield ast.Assign(targets=[name], value=value, lineno=statement.lineno)
            case _:
                yield statement

    @classmethod
    def kind(cls, value: ast.expr, bindings: Bindings) -> LiteralKind | None:
        """Say which kind of literal a value is, if it is one alone.

        Args:
            value: What a name is bound to.
            bindings: What the module's names refer to.

        Returns:
            TEXT for text or bytes; NUMBER for a number other than 0 and 1; COLLECTION for a tuple, list or set
            written out from text and numbers, or one handed to the builtin that makes a collection of it; None for
            anything else. Python's own syntax, so every other expression is the last case.
        """
        match value:
            case ast.Constant(value=str() | bytes()):
                return LiteralKind.TEXT
            case ast.Tuple(elts=items) | ast.List(elts=items) | ast.Set(elts=items):
                return LiteralKind.COLLECTION if cls.written_out(items, bindings) else None
            case ast.Call(func=func, args=[ast.Tuple() | ast.List() | ast.Set() as display], keywords=[]):
                # The builtins that make a collection of the one display they are handed.
                made = bindings.qualify(func) in {"builtins.frozenset", "builtins.set", "builtins.tuple",
                                                  "builtins.list"}
                return cls.kind(display, bindings) if made else None
            case _:
                held = cls.number(value)
                return None if held is None or held in (0, 1) else LiteralKind.NUMBER

    @classmethod
    def written_out(cls, items: Sequence[ast.expr], bindings: Bindings) -> bool:
        """Say whether a display is written out from text and numbers alone, and holds one at least.

        Args:
            items: The display's items.
            bindings: What the module's names refer to.

        Returns:
            Whether there are some, and each is text, bytes, a number of any value, or such a display itself.
        """
        each = [cls.kind(item, bindings) is not None or cls.number(item) is not None for item in items]
        return bool(each) and all(each)

    @staticmethod
    def number(value: ast.expr) -> int | float | complex | None:
        """Read a number written as a literal, signed or not.

        Args:
            value: An expression.

        Returns:
            The number; None for a truth value and for anything that is no number alone.
        """
        match value:
            case ast.Constant(value=bool()):
                return None
            case ast.Constant(value=int() | float() | complex() as held):
                return held
            case ast.UnaryOp(op=ast.USub(), operand=ast.Constant(value=int() | float() | complex() as held)) \
                    if not isinstance(held, bool):
                return -held
            case _:
                return None


class Repeated(Scan):
    """A measure of what is declared in more than one place: one finding for each of the places."""

    def run(self, population: Population) -> list[Finding]:
        """Find each declaration that another declaration repeats.

        Args:
            population: Every module read.

        Returns:
            One finding for each declaration of what is declared more than once.
        """
        held: dict[Hashable, list[tuple[str, int, str]]] = {}
        for source in self.kept(self.read(population)):
            for compared, place in self.declared(source, population):
                held.setdefault(compared, []).append(place)
        repeated = [places for places in held.values() if len(places) > 1]
        return [self.finding(place, places) for places in repeated for place in places]

    def read(self, population: Population) -> Sequence[Source]:
        """Name the modules read.

        Args:
            population: Every module read.

        Returns:
            The Python ones, unless the measure reads every language's.
        """
        return population.python

    @abstractmethod
    def declared(self, source: Source, population: Population) -> Iterator[tuple[Hashable, tuple[str, int, str]]]:
        """Read a module's declarations.

        Args:
            source: The module read.
            population: Every module read.

        Returns:
            Each one's value as compared, and its place (`place`).
        """

    @staticmethod
    def place(source: Source, line: int, name: str, written: str) -> tuple[str, int, str]:
        """Say where a name is given a value.

        Args:
            source: The module.
            line: The line.
            name: The name.
            written: The value as written.

        Returns:
            The module's path, the line, and the two as a finding quotes them, the value cut to `STRUCTURE.quoted`.
        """
        quoted = written[:STRUCTURE.quoted]
        return source.path, line, f"`{name} = {quoted}`"

    def finding(self, place: tuple[str, int, str], places: Sequence[tuple[str, int, str]]) -> Finding:
        """Make the finding of one declaration of what is declared more than once.

        Args:
            place: The declaration: path, line and how it is written.
            places: Every declaration of the same, it among them.

        Returns:
            The finding, naming at most `STRUCTURE.partners` of the others.
        """
        path, line, written = place
        others = [f"{at}:{row}" for at, row, _ in places if (at, row) != (path, line)]
        shown = ", ".join(others[:STRUCTURE.partners])
        detail = f"{written}: also declared at {shown}"
        return Finding(path=path, line=line, measure=self.measure, detail=detail)

    @classmethod
    def compared(cls, value: ast.expr) -> Hashable:
        """Say what a value is compared as.

        Args:
            value: The value as written.

        Returns:
            What it works out to, when it is a literal or arithmetic of literals; else its syntax as written.
        """
        worked = cls.worked_out(value)
        return ast.dump(value) if worked is None else worked

    @classmethod
    def worked_out(cls, value: ast.expr) -> Worked | None:
        """Work out a literal or arithmetic of literals.

        Args:
            value: The value as written.

        Returns:
            What it is worth; None for anything else: Python's own syntax, so every other expression is the last case.
        """
        match value:
            case ast.Constant(value=str() | bytes() | int() | float() | complex() as held):
                return held
            case ast.UnaryOp(op=op, operand=operand):
                held = cls.worked_out(operand)
                return None if held is None else UNARY[type(op)](held)
            case ast.BinOp(left=left, op=op, right=right):
                first, second = cls.worked_out(left), cls.worked_out(right)
                return None if first is None or second is None else BINARY[type(op)](first, second)
            case _:
                return None


class RepeatedConstants(Repeated):
    """One finding per declaration of a fixed value that another declaration also holds, in its file or another, a
    settings file among them: the declarations `ConstantsOutsideSettings` reads. A literal, or arithmetic of literals,
    is compared by what it works out to (`20 * 1024 * 1024` is `20971520`); any other value by its syntax as written,
    so a class built from literals by its call, a collection by its contents in their order. Not counted:
      a value holding no number of `LARGE` or more and no text of `LONG` characters or more: it repeats by coincidence;
      Swift and TypeScript: not read here."""
    measure = Measure.REPEATED_CONSTANTS
    advice = ("declare it once, in the application's settings file, and import it; a value more than one application "
              "needs is written from one definition, never typed again")
    source = NO_SOURCE
    not_a_fix = ("spelling the same value differently so it no longer compares equal (`20 * 1024 * 1024` as "
                 "`20971520`, a string split in two), or deriving it by arithmetic from an unrelated constant")
    #: The smallest number, and the fewest characters of text, that do not repeat by coincidence.
    LARGE: ClassVar[int] = STRUCTURE.repeated_constants_large
    LONG: ClassVar[int] = STRUCTURE.repeated_constants_long

    def declared(self, source: Source, population: Population) -> Iterator[tuple[Hashable, tuple[str, int, str]]]:
        """Read a module's declarations of a fixed value that does not repeat by coincidence.

        Args:
            source: The module read.
            population: Every module read, which says which classes are models and which enums.

        Returns:
            Each one's value as compared, and its place: path, line and how it is written.
        """
        for _owner, name, value, line in CONSTANTS.bound(source, population):
            if CONSTANTS.fixed(value, source.bindings) and self.telling(value):
                yield self.compared(value), self.place(source, line, name, ast.unparse(value))

    @classmethod
    def telling(cls, value: ast.expr) -> bool:
        """Say whether a fixed value is one that does not repeat by coincidence.

        Args:
            value: The value as written.

        Returns:
            Whether it, worked out, or else a literal written in it, is too large or too long (`tells`).
        """
        worked = cls.worked_out(value)
        literals = [node.value for node in ast.walk(value) if type(node) is ast.Constant]
        held = literals if worked is None else [worked]
        told = [cls.tells(each) for each in held]
        return any(told)

    @classmethod
    def tells(cls, held: Worked) -> bool:
        """Say whether one value is too large or too long to repeat by coincidence.

        Args:
            held: The value.

        Returns:
            Whether it is text of `LONG` characters or more, or a number, not True or False, of `LARGE` or more.
        """
        match held:
            case str() | bytes():
                return len(held) >= cls.LONG
            case bool():
                return False
            case int() | float() | complex():
                return abs(held) >= cls.LARGE
            case _:
                assert_never(held)


class TextKeyReads(Scan):
    """One finding per value read out of a dictionary by a text key written in the code: in Python a subscript by a
    string (`raw["id"]`) and `.get("id")` or `.get("id", default)`; in Swift and TypeScript, read by the tokenizer
    (`TS_TOKEN`), a string between `[` and `]` right after the end of an expression (`STRUCTURE.ends_an_expression`, or
    a word not in `STRUCTURE.opens_a_list_after`). Not counted: a subscript by a name, a number or an enum member; a key
    stored (`raw["id"] = x`) or deleted."""
    measure = Measure.TEXT_KEY_READS
    advice = ("read another company's data once into that company's class (a pydantic model in vendors/<company>.py "
              "or the client's file; a Decodable struct in Swift; a parsed type in TypeScript) and use it by "
              "attribute after that")
    source = NO_SOURCE
    not_a_fix = "a helper function that takes the key, getattr, a key built from parts, or a constant holding its text"

    def run(self, population: Population) -> list[Finding]:
        """Find every value read by a text key: Python by its syntax, Swift and TypeScript by their tokens.

        Args:
            population: Every module read.

        Returns:
            The findings, Python's first.
        """
        read = self.kept(population.sources)
        python = [s for s in read if s.language is Language.PYTHON]
        quoted = [f for s in python for f in self.quoted(s, self.reads_by_text, "")]
        tokens = [f for s in read if s.language is not Language.PYTHON for f in self.tokens(s)]
        return [*quoted, *tokens]

    @staticmethod
    def reads_by_text(node: ast.AST, bindings: Bindings) -> bool:
        """Say whether a piece of Python reads a value by a text key.

        Args:
            node: Any node of a module.
            bindings: What the module's names refer to.

        Returns:
            Whether it is a subscript by a string of anything but a type (`Literal["a"]`, `list["Row"]`), or `.get` by
            a string that is no path or address (`http.get("/me")` is a request): Python's own syntax, so every other
            node is the last case.
        """
        match node:
            case ast.Subscript(value=value, slice=ast.Constant(value=str()), ctx=ast.Load()):
                typed = bindings.qualify(value) or ""
                # What a type subscripted by a string is (`Literal["a"]`, `list["Row"]`): not a dictionary read.
                return (typed.partition(".")[0] not in {"typing", "typing_extensions"}
                        and typed not in {"builtins.list", "builtins.dict", "builtins.tuple", "builtins.set",
                                          "builtins.frozenset", "builtins.type"})
            case ast.Call(func=ast.Attribute(attr=method), args=[ast.Constant(value=str() as key), *_]):
                return method == "get" and TextKeyReads.keyed(key)
            case _:
                return False

    @staticmethod
    def keyed(text: str) -> bool:
        """Say whether a text handed to a read is a key.

        Args:
            text: The text.

        Returns:
            Whether it is no request's path and no address (`http.get("/me")` reads no dictionary).
        """
        return not text.startswith("/") and "://" not in text

    def tokens(self, source: Source) -> Iterator[Finding]:
        """Find each value a Swift or TypeScript module reads by a text key.

        Args:
            source: The module read.

        Returns:
            One finding for each, quoting it.
        """
        raw = TypeScriptLexer._raw(source)
        after = [text for _, _, text in raw[4:]] + [""]
        for (_, kind, before), (row, _, opened), (_, key_kind, key), (_, _, closed), then in zip(
                raw, raw[1:], raw[2:], raw[3:], after):
            subscript = (opened == "[" and closed == "]" and key_kind is TsToken.STRING
                         and STRUCTURE.template_fill not in key)
            if subscript and then != STRUCTURE.assignment and self.ends_a_value(kind, before):
                detail = f"`{before}[{key}]`"
                yield Finding(path=source.path, line=row, measure=self.measure, detail=detail)

    @staticmethod
    def ends_a_value(kind: TsToken, text: str) -> bool:
        """Say whether a Swift or TypeScript token ends an expression that holds a value, so a `[` after it subscripts.

        Args:
            kind: The token's kind.
            text: The token.

        Returns:
            Whether it is `)`, `]`, `?` or `!`, or a name that is no word opening a list and no type: a type is in
            CapWords (`Row["id"]` is a type's field, in TypeScript).
        """
        named = kind is TsToken.NAME and text not in STRUCTURE.opens_a_list_after and not text[:1].isupper()
        return named or text in STRUCTURE.ends_an_expression


class Given(NamedTuple):
    """One default a module gives a name, as a language's reader finds it (`Defaults`)."""
    name: str
    #: What the default is compared as: text and a number by what they are worth, in any language; anything else by
    #: its syntax as written.
    compared: Hashable
    line: int
    #: The default as a finding quotes it.
    written: str


class Defaults(ABC):
    """One language's reader of the defaults a module gives its names: `DEFAULTS` keeps one for each language."""
    language: ClassVar[Language]

    @abstractmethod
    def given(self, source: Source) -> Iterator[Given]:
        """Read the defaults a module gives its names, but those that say nothing is given.

        Args:
            source: The module read.

        Returns:
            Each default, once.
        """


class PythonDefaults(Defaults):
    """Python, by its syntax. A name is given a default by:
      a parameter of a `def` (`def read(path, encoding="utf-8")`);
      a field: a name a class's body annotates, not ClassVar (`encoding: str = "utf-8"`). Its default is the `default`
        a call hands it (`Field(default="utf-8")`), or what its `default_factory` makes; else the value itself. A call
        of anything but a class that hands it neither (`mapped_column(String)`) gives no default;
      a read by a text key that says what to use when the key is missing: `.get("encoding", "utf-8")`, `.pop`,
        `.setdefault`, `getenv`, and `getattr(raw, "encoding", "utf-8")`;
      a call handed the name as text and a `default` (`add_argument("--encoding", default="utf-8")`): the name is the
        call's longest text, without its leading dashes and with `_` for `-`, as argparse names the value.
    Not read: a lambda's parameter (`lambda row=row: row` keeps a value, it chooses no default). Nothing is given by
    `None`, `...`, empty text, an empty display, or a built-in type called with nothing (`dict()`, a
    `default_factory` of `list`)."""
    language = Language.PYTHON

    def given(self, source: Source) -> Iterator[Given]:
        """Read the defaults a Python module gives its names.

        Args:
            source: The module read.

        Returns:
            Each default that says something. One two readings find (a field whose value is a call handed a text and a
            `default`) is given once.
        """
        seen: set[tuple[int, int]] = set()
        for name, default in self.written(source):
            at = (default.lineno, default.col_offset)
            if at not in seen and not self.says_nothing(default, source.bindings):
                seen.add(at)
                yield Given(name, Repeated.compared(default), default.lineno, ast.unparse(default))

    def written(self, source: Source) -> Iterator[tuple[str, ast.expr]]:
        """Read every default a module gives a name, the empty ones among them.

        Args:
            source: The module read.

        Returns:
            Each name and its default as written: Python's own syntax, so every other node is the last case.
        """
        for node in ast.walk(source.tree):
            match node:
                case ast.FunctionDef(args=args) | ast.AsyncFunctionDef(args=args):
                    yield from self.parameters(args)
                case ast.ClassDef():
                    yield from self.fields(node, source.bindings)
                case ast.Call():
                    yield from self.read(node)
                case _:
                    pass

    @staticmethod
    def parameters(args: ast.arguments) -> Iterator[tuple[str, ast.expr]]:
        """Read the defaults of a function's parameters.

        Args:
            args: The function's parameters.

        Returns:
            Each parameter that has a default, and the default.
        """
        positional = [*args.posonlyargs, *args.args]
        first = len(positional) - len(args.defaults)
        pairs = [*zip(positional[first:], args.defaults), *zip(args.kwonlyargs, args.kw_defaults)]
        for parameter, default in pairs:
            if default is not None:
                yield parameter.arg, default

    @classmethod
    def fields(cls, node: ast.ClassDef, bindings: Bindings) -> Iterator[tuple[str, ast.expr]]:
        """Read the defaults of a class's fields.

        Args:
            node: The class.
            bindings: What the module's names refer to.

        Returns:
            Each name its body annotates and gives a default, and the default: an assignment is Python's own syntax,
            so every other one is the last case.
        """
        for statement in CONSTANTS.statements(node):
            match statement:
                case ast.AnnAssign(target=ast.Name(id=name), annotation=annotation, value=ast.expr() as value):
                    default = None if bindings.class_own(annotation) else cls.handed(value, bindings)
                    if default is not None:
                        yield name, default
                case _:
                    pass

    @staticmethod
    def handed(value: ast.expr, bindings: Bindings) -> ast.expr | None:
        """Read the default a field's value gives it.

        Args:
            value: What the field is bound to.
            bindings: What the module's names refer to.

        Returns:
            The `default` a call hands it, or a call of its `default_factory`; else the value itself; None for a call of
            anything but a class that hands it neither.
        """
        if type(value) is not ast.Call:
            return value
        for argument in value.keywords:
            if argument.arg == "default":
                return argument.value
            if argument.arg == "default_factory":
                made = ast.Call(func=argument.value, args=[], keywords=[])
                return ast.copy_location(made, argument.value)
        return value if CONSTANTS.constructs(value.func, bindings) else None

    @staticmethod
    def read(call: ast.Call) -> Iterator[tuple[str, ast.expr]]:
        """Read the default a call gives a name it is handed as text.

        Args:
            call: The call.

        Returns:
            The name and the default, of a read by a key that says what to use when the key is missing, or of a call
            handed a text and a `default`; nothing for any other call.
        """
        called = CONSTANTS.called(call.func)
        texts = [each.value for each in call.args if type(each) is ast.Constant and type(each.value) is str]
        defaults = [argument.value for argument in call.keywords if argument.arg == "default"]
        match call.args:
            # The reads that take what to use when the key is missing, by name.
            case [ast.Constant(value=str() as key), default] if called in {"get", "getenv", "pop", "setdefault"}:
                if TextKeyReads.keyed(key):
                    yield key, default
            case [_, ast.Constant(value=str() as key), default] if called == "getattr":
                yield key, default
            case _ if texts and defaults:
                yield TokenDefaults.option(max(texts, key=len)), defaults[0]
            case _:
                pass

    @staticmethod
    def says_nothing(default: ast.expr, bindings: Bindings) -> bool:
        """Say whether a default says that nothing is given.

        Args:
            default: The default as written.
            bindings: What the module's names refer to.

        Returns:
            Whether it is None, `...`, empty text, an empty display, or a built-in type called with nothing: Python's
            own syntax, so every other expression is the last case.
        """
        match default:
            case ast.Constant(value=held):
                return held is None or held is Ellipsis or held in ("", b"")
            case ast.Tuple(elts=[]) | ast.List(elts=[]) | ast.Dict(keys=[]):
                return True
            case ast.Call(func=func, args=[], keywords=[]):
                return bindings.qualify(func) in STRUCTURE.lower_case_types
            case _:
                return False


class Bracket(StrEnum):
    """What an open bracket of Swift or TypeScript holds, as `TokenDefaults` reads it."""
    PARAMETERS = "parameters"    # a declaration's parameters: (carrier = "post", days: Int = 30)
    PATTERN = "pattern"          # TypeScript: what a declaration takes apart: const { carrier = "post" } = order
    FIELDS = "fields"            # a type's body: class Order { days = 30 }, struct Order { var days = 30 }
    VALUES = "values"            # TypeScript: an object written out: { days: z.number().default(30) }
    OTHER = "other"              # a block, a call's arguments, a subscript


class Open:
    """One open bracket while a module's tokens are walked: what it holds, and the item being read in it (a
    parameter, a field, a property, a statement), which ends where the bracket's items are told apart."""

    def __init__(self, holds: Bracket, named: str | None) -> None:
        """Open a bracket.

        Args:
            holds: What it holds.
            named: The name a `default` written in it is for, when what stands before it says so: the key of the
                property it is the value of, or the text a call it is an argument of was handed first.
        """
        self.holds = holds
        self.named = named
        self.begin()

    def begin(self) -> None:
        """Start its next item: no word read, no type, no default."""
        #: The item's words before its `:`.
        self.words: list[str] = []
        #: Whether its `:` was read: what follows is a type, or a property's value.
        self.typed = False
        #: How deep in a type's `<` and `>` the item stands, where a `,` ends no item.
        self.angles = 0
        #: Whether its `=` was read, or its parameters were: nothing after is its name.
        self.valued = False
        self.listed = False


class TokenDefaults(Defaults):
    """Swift and TypeScript, by their tokens (`TS_TOKEN`): the module is walked once, each open bracket kept with what
    it holds (`Bracket`), so a `=` is a default only where one can be given. Both languages read:
      a parameter's default, in a declaration's parameters;
      a field's, in a type's body;
      what stands after `??` when a name, or a read by a text key, stands before it (`order.days ?? 30`,
        `env["REGION"] ?? "eu"`, `defaults.string(forKey: "carrier") ?? "post"`): the language's own way to say
        what to use when a value is missing.
    Each language adds its own (`keyed`). A default that is behaviour, not a value, is not one. Never a parser: a
    declaration's header broken over lines before its `{`, and a default's words inside a text of several lines,
    are not read."""
    #: What a default is written as when it says that nothing is given, besides empty text.
    nothing: ClassVar[frozenset[str]]

    def given(self, source: Source) -> Iterator[Given]:
        """Read the defaults a Swift or TypeScript module gives its names.

        Args:
            source: The module read.

        Returns:
            Each default that says something.
        """
        raw = TypeScriptLexer._raw(source)
        closes = self.closes(raw)
        stack = [Open(Bracket.OTHER, None)]
        for at, (row, kind, text) in enumerate(raw):
            top = stack[-1]
            starts = at and row != raw[at - 1][0] and not self.carries_on(raw, at)
            if starts and top.holds in (Bracket.FIELDS, Bracket.OTHER):
                top.begin()
            if kind is TsToken.OP and text in ("(", "[", "{"):
                stack.append(self.opened(raw, at, top, closes))
            elif kind is TsToken.OP and text in (")", "]", "}"):
                self.closed(stack, text)
            else:
                yield from self.token(raw, at, top, closes)

    @staticmethod
    def closes(raw: Sequence[tuple[int, TsToken, str]]) -> Mapping[int, int]:
        """Pair a module's brackets.

        Args:
            raw: The module's tokens.

        Returns:
            Where each opening bracket's closing one is, by where it is.
        """
        pairs: dict[int, int] = {}
        opened: list[int] = []
        for at, (_, kind, text) in enumerate(raw):
            if kind is TsToken.OP and text in ("(", "[", "{"):
                opened.append(at)
            elif kind is TsToken.OP and text in (")", "]", "}") and opened:
                pairs[opened.pop()] = at
        return pairs

    @staticmethod
    def carries_on(raw: Sequence[tuple[int, TsToken, str]], at: int) -> bool:
        """Say whether the token that begins a line carries on what the line before left open.

        Args:
            raw: The module's tokens.
            at: The token that begins a line.

        Returns:
            Whether an operator that takes something after it ended the line before, or one that takes something
            before it, or a `{`, begins this one.
        """
        (_, before, ended), (_, kind, begins) = raw[at - 1], raw[at]
        left_open = before is TsToken.OP and ended in STRUCTURE.carries_on
        return left_open or (kind is TsToken.OP and (begins in STRUCTURE.carries_on or begins == "{"))

    def opened(self, raw: Sequence[tuple[int, TsToken, str]], at: int, top: Open,
               closes: Mapping[int, int]) -> Open:
        """Open the bracket at a token.

        Args:
            raw: The module's tokens.
            at: Where the bracket opens.
            top: The bracket it opens in.
            closes: Where each bracket closes.

        Returns:
            The bracket, with what it holds and the name a `default` in it is for.
        """
        holds = self.holds(raw, at, top, closes)
        top.listed = top.listed or holds is Bracket.PARAMETERS
        _, kind, first = raw[at + 1] if at + 1 < len(raw) else raw[at]
        handed = first[1:-1] if kind is TsToken.STRING else None
        keyed = top.holds is Bracket.VALUES and top.typed and top.words
        keyed_by = top.words[-1] if keyed else top.named
        named = handed if raw[at][2] == "(" else keyed_by
        return Open(holds, named)

    @abstractmethod
    def holds(self, raw: Sequence[tuple[int, TsToken, str]], at: int, top: Open,
              closes: Mapping[int, int]) -> Bracket:
        """Say what the bracket that opens at a token holds.

        Args:
            raw: The module's tokens.
            at: Where the bracket opens.
            top: The bracket it opens in, with the item read so far.
            closes: Where each bracket closes.

        Returns:
            What it holds, by the language's own syntax.
        """

    @staticmethod
    def closed(stack: list[Open], text: str) -> None:
        """Close the innermost bracket; the module itself is never closed.

        Args:
            stack: The open brackets, the innermost last.
            text: The closing bracket.
        """
        if len(stack) > 1:
            stack.pop()
        # A `}` ends what it closed: a member's body in a type, a block among statements.
        if text == "}" and stack[-1].holds in (Bracket.FIELDS, Bracket.OTHER):
            stack[-1].begin()

    def token(self, raw: Sequence[tuple[int, TsToken, str]], at: int, top: Open,
              closes: Mapping[int, int]) -> Iterator[Given]:
        """Read one token that is no bracket.

        Args:
            raw: The module's tokens.
            at: The token.
            top: The bracket it stands in, with the item read so far.
            closes: Where each bracket closes.

        Returns:
            The default it gives a name, if it gives one.
        """
        _, kind, text = raw[at]
        named, after = kind is TsToken.NAME, at + 1
        if text == "??":
            fallen_from = self.key_before(raw, at)
            yield from self.one(fallen_from, raw, after)
        yield from self.keyed(raw, at, top, closes)
        separates = text == "," and top.holds in (Bracket.PARAMETERS, Bracket.PATTERN, Bracket.VALUES)
        if text == TYPESCRIPT.statement_end or (separates and not top.angles):
            top.begin()
        elif top.valued:
            pass
        elif named and not top.typed:
            top.words.append(text)
        elif text == ":" and not top.typed:
            top.typed = True
        elif top.typed and text == "<":
            top.angles += 1
        elif top.typed and text == ">" and top.angles:
            top.angles -= 1
        elif text == STRUCTURE.assignment and top.holds in (Bracket.PARAMETERS, Bracket.PATTERN, Bracket.FIELDS):
            top.valued = True
            declared = self.declared(top)
            yield from self.one(declared, raw, after)

    @abstractmethod
    def declared(self, top: Open) -> str | None:
        """Name what the item being read declares, where a `=` after it is its default.

        Args:
            top: The bracket, with the item read so far.

        Returns:
            The name; None for an item that gives no default of an object's: a type's own member, a case.
        """

    @abstractmethod
    def keyed(self, raw: Sequence[tuple[int, TsToken, str]], at: int, top: Open,
              closes: Mapping[int, int]) -> Iterator[Given]:
        """Read the default a token gives a name in the language's own other ways.

        Args:
            raw: The module's tokens.
            at: The token.
            top: The bracket it stands in, with the item read so far.
            closes: Where each bracket closes.

        Returns:
            The default, if the token gives one.
        """

    @abstractmethod
    def behaviour(self, texts: Sequence[str]) -> bool:
        """Say whether what stands after a `=` is behaviour, not a value.

        Args:
            texts: Its tokens.

        Returns:
            Whether it is a function written out.
        """

    @staticmethod
    def key_before(raw: Sequence[tuple[int, TsToken, str]], at: int) -> str | None:
        """Name what stands before a `??`.

        Args:
            raw: The module's tokens.
            at: The `??`.

        Returns:
            The name before it; or the text key of the read that ends before it, a subscript (`env["REGION"]`) or a
            call handed the key alone or last (`get("page")`, `string(forKey: "carrier")`); else None.
        """
        if at < 1:
            return None
        _, kind, text = raw[at - 1]
        if kind is TsToken.NAME:
            return text
        key = raw[at - 2] if at > 2 else raw[at]
        read = text in (")", "]") and key[1] is TsToken.STRING and raw[at - 3][2] in ("(", "[", ":")
        return key[2][1:-1] if read else None

    @staticmethod
    def option(text: str) -> str:
        """Name the value an option is kept under.

        Args:
            text: The option as a command line writes it (`--page-size`).

        Returns:
            It without its leading dashes and with `_` for `-`, as argparse names the value.
        """
        return text.lstrip("-").replace("-", "_")

    def one(self, name: str | None, raw: Sequence[tuple[int, TsToken, str]], start: int) -> Iterator[Given]:
        """Make the default that begins at a token.

        Args:
            name: The name it is given to; None gives none.
            raw: The module's tokens.
            start: Where the default begins.

        Returns:
            The default, unless it is behaviour or says that nothing is given.
        """
        tokens = raw[start:self.value_end(raw, start)]
        texts = [text for _, _, text in tokens]
        if name is None or not texts or self.behaviour(texts):
            return
        written = "".join(self.spaced(tokens))
        empty = written in self.nothing or (len(tokens) == 1 and tokens[0][1] is TsToken.STRING and len(written) == 2)
        if not empty:
            compared = self.compared(tokens)
            yield Given(name, compared, tokens[0][0], written)

    @staticmethod
    def spaced(tokens: Sequence[tuple[int, TsToken, str]]) -> Iterator[str]:
        """Write a default's tokens out again.

        Args:
            tokens: Its tokens.

        Returns:
            Each token's text, and a space between two that are words, numbers or texts: `new Map()`,
            `z.number().default(30)`.
        """
        after = [*tokens[1:], (0, TsToken.OP, "")]
        for (_, kind, text), (_, following, _) in zip(tokens, after):
            yield text
            if TsToken.OP not in (kind, following):
                yield " "

    @staticmethod
    def value_end(raw: Sequence[tuple[int, TsToken, str]], start: int) -> int:
        """Find where the value that begins at a token ends.

        Args:
            raw: The module's tokens.
            start: Where it begins.

        Returns:
            The first token after it: a `,`, a `;` or a `:` outside every bracket it opens, the bracket that closes
            what it stands in, or a line that carries nothing on.
        """
        depth, at = 0, start
        while at < len(raw):
            row, kind, text = raw[at]
            mark = text if kind is TsToken.OP else ""
            ended = at > start and row != raw[at - 1][0] and not TokenDefaults.carries_on(raw, at)
            if not depth and (mark in (",", ";", ":", ")", "]", "}") or ended):
                break
            depth += (mark in ("(", "[", "{")) - (mark in (")", "]", "}"))
            at += 1
        return at

    @staticmethod
    def compared(tokens: Sequence[tuple[int, TsToken, str]]) -> Hashable:
        """Say what a default is compared as.

        Args:
            tokens: Its tokens.

        Returns:
            A text's contents, a number's worth and a truth value, as Python's reader compares them, so the same
            default in two languages is one; anything else by its tokens.
        """
        texts = [text for _, _, text in tokens]
        match tokens:
            case [(_, TsToken.STRING, text)]:
                # Swift's extended delimiters and its three quotes are no part of what the text says.
                bare = text.strip("#")
                quotes = len(SWIFT.block_string) if bare.startswith(SWIFT.block_string) else 1
                return bare[quotes:-quotes]
            case [(_, TsToken.NUMBER, text)] | [(_, TsToken.OP, "-"), (_, TsToken.NUMBER, text)]:
                try:
                    worth = ast.literal_eval(text.rstrip("n"))
                except (ValueError, SyntaxError):
                    return tuple(texts)
                return -worth if len(tokens) > 1 else worth
            case [(_, TsToken.NAME, "true" | "false" as word)]:
                return word == "true"
            case _:
                return tuple(texts)


class TypeScriptDefaults(TokenDefaults):
    """TypeScript's own, besides what `TokenDefaults` reads in both languages:
      a parameter property (`constructor(private days = 30)`) is a parameter;
      a field is a class's property with an initializer (`days = 30;`), not a `static` one;
      a name a declaration or a parameter takes apart with a default (`const { carrier = "post" } = order`);
      a schema's field default: `.default(…)` on a property of an object written out
        (`days: z.number().default(30)`);
      a `default` key in an object written out, named by the property it is the value of
        (`carrier: { type: String, default: "post" }`) or by the text the call it is handed to was handed first
        (`.option("page-size", { default: 50 })`).
    Nothing is given by `TYPESCRIPT.nothing` or empty text. An arrow function or a `function` after `=` is a method
    written as a property, not a default."""
    language = Language.TYPESCRIPT
    nothing = TYPESCRIPT.nothing

    def holds(self, raw: Sequence[tuple[int, TsToken, str]], at: int, top: Open,
              closes: Mapping[int, int]) -> Bracket:
        """Say what the bracket that opens at a token holds.

        Args:
            raw: The module's tokens.
            at: Where the bracket opens.
            top: The bracket it opens in, with the item read so far.
            closes: Where each bracket closes.

        Returns:
            Parameters for a `(` whose `)` is followed by `=>`, `{` or `:` and that follows no word of a condition; a
            pattern for a bracket after `const`, `let` or `var`, one that begins a parameter, and one inside a
            pattern; fields for the `{` of a class; values for a `{` that follows what a value follows.
        """
        text, before = raw[at][2], raw[at - 1][2] if at else ""
        after = closes.get(at, len(raw)) + 1
        follows = raw[after][2] if after < len(raw) else ""
        fresh = not top.words and not top.typed and not top.valued
        apart = (top.holds is Bracket.PARAMETERS and fresh) or (top.holds is Bracket.PATTERN and not top.valued)
        if text == "(":
            declares = follows in ("=>", "{", ":") and before not in TYPESCRIPT.conditions
            return Bracket.PARAMETERS if declares else Bracket.OTHER
        if before in TYPESCRIPT.declaring or apart:
            return Bracket.PATTERN
        # What a `{` follows when it opens an object written out: an assignment, an argument, a property, a return.
        valued = before in ("=", "(", ",", ":", "[", "return", "?", "??", "||", "&&")
        if text == "[" or not TYPESCRIPT.shapes.isdisjoint(top.words):
            return Bracket.OTHER
        if "class" in top.words:
            return Bracket.FIELDS
        return Bracket.VALUES if valued else Bracket.OTHER

    def declared(self, top: Open) -> str | None:
        """Name what the item being read declares.

        Args:
            top: The bracket, with the item read so far.

        Returns:
            Its last word before its type: the name after its modifiers and its decorators. None for a class's own
            member (`static`), which is no default of its objects.
        """
        own = top.holds is Bracket.FIELDS and "static" in top.words
        return top.words[-1] if top.words and not own else None

    def keyed(self, raw: Sequence[tuple[int, TsToken, str]], at: int, top: Open,
              closes: Mapping[int, int]) -> Iterator[Given]:
        """Read a schema's field default, and a `default` key.

        Args:
            raw: The module's tokens.
            at: The token.
            top: The bracket it stands in, with the item read so far.
            closes: Where each bracket closes.

        Returns:
            The default of `.default(…)` on a property of an object written out, named by the property; or of a
            `default:` key that begins an item of one, named as `Open.named` says.
        """
        before = raw[at - 1][2] if at else ""
        after = raw[at + 1][2] if at + 1 < len(raw) else ""
        value = at + 2
        if raw[at][2] != "default" or top.holds is not Bracket.VALUES:
            return
        if before == "." and after == "(" and top.typed and top.words:
            yield from self.one(top.words[-1], raw, value)
        elif after == ":" and not top.words and not top.typed and top.named:
            named = self.option(top.named)
            yield from self.one(named, raw, value)

    def behaviour(self, texts: Sequence[str]) -> bool:
        """Say whether what stands after a `=` is a function written out.

        Args:
            texts: Its tokens.

        Returns:
            Whether it holds an arrow, or begins with `function` or `async`.
        """
        return "=>" in texts or texts[0] in ("function", "async")


class SwiftDefaults(TokenDefaults):
    """Swift's own, besides what `TokenDefaults` reads in both languages:
      a parameter is one of a `func`, an `init` or a `subscript`, named by its own name, not its label
        (`func send(to carrier: String = "post")` gives `carrier` a default);
      a field is a stored property declared with `let` or `var` directly in a type's body (`var days = 30`), not a
        `static` or `class` one, and not a case of an enum (`case post = "post"` is a raw value);
      a dictionary read that says what to use when the key is missing: `counts["post", default: 0]`.
    Nothing is given by `SWIFT.nothing` or empty text. A closure after `=` is behaviour, not a default."""
    language = Language.SWIFT
    nothing = SWIFT.nothing

    def holds(self, raw: Sequence[tuple[int, TsToken, str]], at: int, top: Open,
              closes: Mapping[int, int]) -> Bracket:
        """Say what the bracket that opens at a token holds.

        Args:
            raw: The module's tokens.
            at: Where the bracket opens.
            top: The bracket it opens in, with the item read so far.
            closes: Where each bracket closes.

        Returns:
            Parameters for the first `(` of an item that has a word for a function; fields for the `{` of an item
            that has a word for a type and none for a function or a stored property; else neither.
        """
        function, stored = not SWIFT.functions.isdisjoint(top.words), not SWIFT.storing.isdisjoint(top.words)
        if raw[at][2] == "(" and function and not top.listed and not top.valued:
            return Bracket.PARAMETERS
        body = raw[at][2] == "{" and not SWIFT.types.isdisjoint(top.words) and not function and not stored
        return Bracket.FIELDS if body else Bracket.OTHER

    def declared(self, top: Open) -> str | None:
        """Name what the item being read declares.

        Args:
            top: The bracket, with the item read so far.

        Returns:
            Its last word before its type: a parameter's own name, a stored property's. None for an item of a type's
            body that is no stored property of its values: a case, a `static` or `class` member.
        """
        stored = not SWIFT.storing.isdisjoint(top.words) and SWIFT.own.isdisjoint(top.words)
        named = top.words and (top.holds is Bracket.PARAMETERS or stored)
        return top.words[-1] if named else None

    def keyed(self, raw: Sequence[tuple[int, TsToken, str]], at: int, top: Open,
              closes: Mapping[int, int]) -> Iterator[Given]:
        """Read a dictionary read's default.

        Args:
            raw: The module's tokens.
            at: The token.
            top: The bracket it stands in, with the item read so far.
            closes: Where each bracket closes.

        Returns:
            The default of `[<text>, default: …]`, named by the text.
        """
        if at < 3 or at + 1 >= len(raw) or raw[at][2] != "default" or raw[at + 1][2] != ":":
            return
        (_, _, opened), (_, kind, key), (_, _, comma) = raw[at - 3:at]
        value = at + 2
        if (opened, comma) == ("[", ",") and kind is TsToken.STRING:
            yield from self.one(key[1:-1], raw, value)

    def behaviour(self, texts: Sequence[str]) -> bool:
        """Say whether what stands after a `=` is a closure.

        Args:
            texts: Its tokens.

        Returns:
            Whether it begins with `{`: Swift writes no value in braces.
        """
        return texts[0] == "{"


#: Each language's reader of the defaults a module gives its names.
DEFAULTS: Mapping[Language, Defaults] = {
    reader.language: reader for reader in (PythonDefaults(), TypeScriptDefaults(), SwiftDefaults())}


class RepeatedDefaults(Repeated):
    """One finding per place a name is given a default that another place gives the same name, in its file or
    another, in its language or another. What gives a name a default is each language's own (`DEFAULTS`): a
    parameter, a field, a read that says what to use when a value is missing, an option or a schema's field. Two
    defaults are the same when they compare equal as `RepeatedConstants` compares values (`Given.compared`), so two
    places that name one constant give the same default twice, and `30` in Python is `30` in Swift. Not counted: a
    default that says nothing is given (None, `null`, `nil`, empty text, an empty collection). The reasoning, the
    works it rests on and the one that argues against it are `research/structure.repeated_defaults.md`."""
    measure = Measure.REPEATED_DEFAULTS
    advice = ("give the default in one place: the field of the settings model, or the one function that takes the "
              "value from outside (the command, the route); every function below it takes the value as a required "
              "argument")
    source = PRAGMATIC_PROGRAMMER
    not_a_fix = ("naming the value and writing that name as the default in each place; spelling the value differently "
                 "so it no longer compares equal; renaming the parameter in one of the places; or a default of None "
                 "that each body fills in (`limit or 200`)")

    def read(self, population: Population) -> Sequence[Source]:
        """Name the modules read: every language's.

        Args:
            population: Every module read.

        Returns:
            Each module.
        """
        return population.sources

    def declared(self, source: Source, population: Population) -> Iterator[tuple[Hashable, tuple[str, int, str]]]:
        """Read the defaults a module gives its names, by its language's reader.

        Args:
            source: The module read.
            population: Every module read.

        Returns:
            Each name with its default as compared, and its place.
        """
        for given in DEFAULTS[source.language].given(source):
            yield (given.name, given.compared), self.place(source, given.line, given.name, given.written)


class MethodKind(StrEnum):
    """How a method of a model is declared (`ModelMethods`), by the word it is declared with."""
    METHOD = "method"                # def card(self), card(): string { }, func card() -> String
    PROPERTY = "property"            # @property and a property's setter; get card() { }; var card: String { }
    CLASSMETHOD = "classmethod"      # @classmethod def of(cls, row); class func of(_ row: Row)
    STATICMETHOD = "staticmethod"    # @staticmethod def parsed(text); static parsed(text) { }; static func parsed()


class Member(NamedTuple):
    """One member a type's body declares, as a language's outline reads it (`Outline`)."""
    name: str
    line: int
    #: The first name of each decorator on it (TypeScript).
    marks: tuple[str, ...]
    #: What kind of behaviour it is; None for what holds data, and for a signature with no body.
    kind: MethodKind | None


class Declared(NamedTuple):
    """One type a module declares, as a language's outline reads it. A Swift extension declares its type again."""
    name: str
    line: int
    #: The word it is declared with: `class`, `struct`, `extension`.
    word: str
    #: The names it says it descends from or conforms to.
    bases: tuple[str, ...]
    #: The first name of each decorator or attribute on it.
    marks: tuple[str, ...]
    members: tuple[Member, ...]
    #: Where the `{` of its body is among the module's tokens.
    body: int


class Outline(ABC):
    """One Swift or TypeScript module's tokens (`TS_TOKEN`), read for the types it declares and what each one's body
    declares directly. Never a parser: a body is read by its brackets, each member by the words that begin it."""
    #: The words a type is declared with, and those that may stand before one.
    types: ClassVar[frozenset[str]]
    modifiers: ClassVar[frozenset[str]]
    #: The words a type whose body holds a method's body, or binds a name, is declared with: a Swift protocol only
    #: names what its types hold.
    holding: ClassVar[frozenset[str]]
    #: The token after which a type lists what it descends from, and the word after which it no longer does.
    lists: ClassVar[str]
    unlists: ClassVar[str]

    def __init__(self, source: Source) -> None:
        """Read a module's tokens, and pair its brackets.

        Args:
            source: The module.
        """
        self.raw = TypeScriptLexer._raw(source)
        self.closes = TokenDefaults.closes(self.raw)
        self.opens = {close: opened for opened, close in self.closes.items()}

    def text(self, at: int) -> str:
        """Read a token's text.

        Args:
            at: The token's place among the module's tokens.

        Returns:
            Its text; empty text for a place before the first token or after the last.
        """
        return self.raw[at][2] if 0 <= at < len(self.raw) else ""

    def before(self, at: int) -> str:
        """Read the text of the token before one.

        Args:
            at: The place of the token it stands before.

        Returns:
            Its text; empty text before the first token.
        """
        earlier = at - 1
        return self.text(earlier)

    def after(self, at: int) -> str:
        """Read the text of the token after one.

        Args:
            at: The place of the token it stands after.

        Returns:
            Its text; empty text after the last token.
        """
        later = at + 1
        return self.text(later)

    def named(self, at: int) -> bool:
        """Say whether a token is a word.

        Args:
            at: The token's place among the module's tokens.

        Returns:
            Whether it is a name or a keyword, not a text, a number or an operator.
        """
        return 0 <= at < len(self.raw) and self.raw[at][1] is TsToken.NAME

    def row(self, at: int) -> int:
        """Read the line a token is on.

        Args:
            at: The token's place among the module's tokens.

        Returns:
            Its line; the last token's for any place after it.
        """
        last = len(self.raw) - 1
        return self.raw[min(at, last)][0]

    def past(self, at: int) -> int:
        """Step over one token, or over a whole bracket.

        Args:
            at: The place of the token stepped over.

        Returns:
            The place after the bracket that closes the one it opens; the next place for any other token.
        """
        return self.closes.get(at, at) + 1

    def past_angles(self, at: int) -> int:
        """Find where a type's `<…>` ends.

        Args:
            at: Its `<`.

        Returns:
            The place after the `>` that closes it.
        """
        depth = 0
        while at < len(self.raw):
            depth += (self.text(at) == "<") - (self.text(at) == ">")
            at += 1
            if not depth:
                break
        return at

    @abstractmethod
    def kind_of(self, words: Collection[str]) -> MethodKind:
        """Say what kind of method the words before one make it.

        Args:
            words: The words it is declared with.

        Returns:
            Its kind, by the language's own words; a plain method with none of them.
        """

    def bound(self) -> Mapping[str, str]:
        """Read what the module's imports bind by name.

        Returns:
            The module each imported name comes from (`import { A as B } from "m"` binds `B` to `m`). A Swift import
            names a module and binds no name.
        """
        bound: dict[str, str] = {}
        for at, (_, kind, text) in enumerate(self.raw):
            if kind is not TsToken.NAME or text != "import" or self.before(at) == ".":
                continue
            names: list[str] = []
            at += 1
            while at < len(self.raw) and self.raw[at][1] is not TsToken.STRING and self.text(at) not in (";", "("):
                if self.named(at) and self.text(at) not in ("from", "type", "as") and self.after(at) != "as":
                    names.append(self.text(at))
                at += 1
            if at < len(self.raw) and self.raw[at][1] is TsToken.STRING:
                bound.update(dict.fromkeys(names, self.text(at)[1:-1]))
        return bound

    def begins_line(self, at: int) -> bool:
        """Say whether a token begins a line of its own.

        Args:
            at: The token's place among the module's tokens.

        Returns:
            Whether it is the first of its line, and carries nothing on from the line before.
        """
        last = at - 1
        return self.row(at) != self.row(last) and not TokenDefaults.carries_on(self.raw, at)

    def mark_at(self, at: int) -> tuple[str, int]:
        """Read the decorator or attribute that begins at a token.

        Args:
            at: Its `@`.

        Returns:
            Its first name, and the place after it and its arguments.
        """
        name, after = self.after(at), at + 2
        while self.text(after) == ".":
            after += 2
        return name, self.past(after) if self.text(after) == "(" else after

    def marks_before(self, at: int) -> tuple[str, ...]:
        """Read the decorators or attributes that stand before a declaration's word.

        Args:
            at: The word (`class`, `struct`).

        Returns:
            The first name of each, read back over the modifiers between.
        """
        marks: list[str] = []
        at -= 1
        while at >= 0:
            # A mark's last name: before its arguments where it has them.
            last = self.opens.get(at, at) - 1 if self.text(at) == ")" else at
            first = last
            while self.named(first) and self.before(first) == ".":
                first -= 2
            if self.named(first) and self.before(first) == "@":
                marks.append(self.text(first))
                at = first - 2
            elif self.named(at) and self.text(at) in self.modifiers:
                at -= 1
            else:
                break
        return tuple(marks)

    def heading(self, at: int) -> tuple[int | None, tuple[str, ...]]:
        """Read a type's heading.

        Args:
            at: The place after its name.

        Returns:
            Where the `{` of its body is (None where it has none), and the names it lists after `lists`.
        """
        bases: list[str] = []
        listing = False
        while at < len(self.raw) and self.text(at) not in ("{", ";", "}"):
            text = self.text(at)
            if text == "<":
                at = self.past_angles(at)
                continue
            if text in (self.lists, self.unlists):
                listing = text == self.lists
            elif listing and self.named(at) and self.after(at) != ".":
                bases.append(text)
            at = self.past(at)
        return (at if self.text(at) == "{" else None), tuple(bases)

    def declared(self) -> Iterator[Declared]:
        """Read the types the module declares, the nested ones too.

        Returns:
            Each type: its name (the last of a dotted one), line, word, bases, marks and its body's own members.
        """
        for at, (row, kind, text) in enumerate(self.raw):
            name = at + 1
            typed = kind is TsToken.NAME and text in self.types and self.before(at) != "."
            if not typed or not self.named(name) or self.text(name) in {*self.modifiers, self.lists}:
                continue
            # A dotted name (`extension Order.Line`) is read to its last part.
            while self.after(name) == ".":
                name += 2
            heading = name + 1
            body, bases = self.heading(heading)
            if body is not None:
                members, marks = tuple(self.members(body)), self.marks_before(at)
                yield Declared(self.text(name), row, text, bases, marks, members, body)

    def statements(self, start: int, end: int) -> Iterator[tuple[int, int]]:
        """Split a scope's own tokens into its statements.

        Args:
            start: The scope's first token: the module's first, or the one after the `{` of a body.
            end: The place after its last.

        Returns:
            Each statement's first token and the place after its last. One ends at a `;` (left out), after a `{…}`
            (a body, a block), and before a line that carries nothing on.
        """
        first = at = start
        while at < end:
            text = self.text(at)
            if at > first and self.begins_line(at):
                yield first, at
                first = at
            at = self.past(at)
            if text == TYPESCRIPT.statement_end:
                ended = at - 1
                yield first, ended
                first = at
            elif text == "{":
                yield first, at
                first = at
        yield first, end

    @abstractmethod
    def members(self, body: int) -> Iterator[Member]:
        """Read what a type's body declares directly.

        Args:
            body: The `{` of the body.

        Returns:
            Each member, by the language's own syntax.
        """


class TypeScriptOutline(Outline):
    """TypeScript's classes. A member is its decorators, its modifiers, its name, and then either parameters and a
    body (a method, an accessor) or a type and a value (a property)."""
    types = TYPESCRIPT.holding_methods
    holding = TYPESCRIPT.holding_methods
    modifiers = TYPESCRIPT.class_words
    lists = TYPESCRIPT.bases_after
    unlists = TYPESCRIPT.bases_until

    def kind_of(self, words: Collection[str]) -> MethodKind:
        """Say what kind of method the words before one make it.

        Args:
            words: The modifiers it is declared with.

        Returns:
            A property for an accessor (`get`, `set`), a static method for `static`, else a plain method.
        """
        if "get" in words or "set" in words:
            return MethodKind.PROPERTY
        return MethodKind.STATICMETHOD if "static" in words else MethodKind.METHOD

    def members(self, body: int) -> Iterator[Member]:
        """Read a class's members.

        Args:
            body: The `{` of the class.

        Returns:
            Each member: a method with a body as its kind, anything else as data.
        """
        at, end = body + 1, self.closes.get(body, len(self.raw))
        while at < end:
            marks: list[str] = []
            while self.text(at) == "@":
                mark, at = self.mark_at(at)
                marks.append(mark)
            words: set[str] = set()
            # A modifier's word is the member's own name where what ends a name follows it: `get(key) { }`.
            while self.text(at) in TYPESCRIPT.member_words and self.after(at) not in ("(", ":", "=", ";", "?", "!"):
                words.add(self.text(at))
                at += 1
            # A generator's `*` and a private name's `#` stand before the name.
            at += self.text(at) in ("*", "#")
            name, line = self.text(at), self.row(at)
            # A computed name (`[Symbol.iterator]`) and a static block are read past as one bracket.
            at = self.past(at)
            at += self.text(at) in ("?", "!")
            at = self.past_angles(at) if self.text(at) == "<" else at
            kind, at = self.method(at, end, words) if self.text(at) == "(" else (None, self.item_end(at, end))
            if name not in ("{", ";"):
                yield Member(name, line, tuple(marks), kind)

    def method(self, at: int, end: int, words: Collection[str]) -> tuple[MethodKind | None, int]:
        """Read a member that has parameters.

        Args:
            at: The `(` of its parameters.
            end: Where the class's body ends.
            words: The modifiers it is declared with.

        Returns:
            Its kind, None for a signature with no body (an overload, an abstract method); and the place after it.
        """
        at = self.past(at)
        while at < end and self.text(at) != ";" and not self.begins_line(at):
            # A `{` after what a type follows is an object type written out; any other is the body.
            if self.text(at) == "{" and self.before(at) not in (":", "|", "&", "<", ",", "=>"):
                return self.kind_of(words), self.past(at)
            at = self.past(at)
        return None, at + (self.text(at) == ";")

    def item_end(self, at: int, end: int) -> int:
        """Find where a property ends.

        Args:
            at: The place after its name.
            end: Where the class's body ends.

        Returns:
            The place after its `;`, or the first token of a line that carries nothing on.
        """
        while at < end and self.text(at) != ";" and not self.begins_line(at):
            at = self.past(at)
        return at + (self.text(at) == ";")


class SwiftOutline(Outline):
    """Swift's types and extensions. A member that is behaviour is a `func`, or a `var` with a body that is no
    observer's (a computed property); an `init`, a `deinit` and a `subscript` are Swift's own, as a dunder is
    Python's."""
    types = SWIFT.types
    holding = SWIFT.types - {"protocol"}
    #: After `class`, a word for a function or a stored property makes it a modifier (`class func`), not a type.
    modifiers = SWIFT.modifiers | SWIFT.functions | SWIFT.storing
    lists = SWIFT.bases_after
    unlists = SWIFT.bases_until

    def kind_of(self, words: Collection[str]) -> MethodKind:
        """Say what kind of method the words before one make it.

        Args:
            words: The words on its line before `func`.

        Returns:
            A class method for `class func`, a static method for `static func`, else a plain method.
        """
        if "class" in words:
            return MethodKind.CLASSMETHOD
        return MethodKind.STATICMETHOD if "static" in words else MethodKind.METHOD

    def members(self, body: int) -> Iterator[Member]:
        """Read a type's members.

        Args:
            body: The `{` of the type.

        Returns:
            Each `func` as a method (`static func` and `class func` as their kinds), each `var` as a property where it
            is computed and as data where it is stored. An operator's `func` has no name and is not given.
        """
        at, end = body + 1, self.closes.get(body, len(self.raw))
        while at < end:
            text, name = self.text(at), at + 1
            if text == "func" and self.named(name):
                kind = self.kind_of(self.line_before(at, body))
                yield Member(self.text(name), self.row(at), (), kind)
                at = name
            elif text == "var" and self.named(name):
                typed = name + 1
                computed, at = self.computed(typed, end)
                kind = MethodKind.PROPERTY if computed else None
                yield Member(self.text(name), self.row(name), (), kind)
            else:
                at = self.past(at)

    def line_before(self, at: int, body: int) -> set[str]:
        """Read the words that stand before a token on its line.

        Args:
            at: The token.
            body: The `{` of the body it stands in.

        Returns:
            Each token before it on its line, inside the body.
        """
        before: set[str] = set()
        back = at - 1
        while back > body and self.row(back) == self.row(at):
            before.add(self.text(back))
            back -= 1
        return before

    def computed(self, at: int, end: int) -> tuple[bool, int]:
        """Say whether a `var` is computed.

        Args:
            at: The place after its name.
            end: Where the type's body ends.

        Returns:
            Whether a `{` follows its type with no `=` before it and no observer (`didSet`) first in it; and the
            place its reading stopped.
        """
        while at < end and self.text(at) != STRUCTURE.assignment and not self.begins_line(at):
            if self.text(at) == "{":
                return self.after(at) not in SWIFT.observers, self.past(at)
            at = self.past(at)
        return False, at


class TokenLiterals(Literals):
    """Swift and TypeScript, by each module's outline. A name is bound by a statement of the module itself, or of a
    type's body, that declares it and gives it a value: its name, a type if it has one, `=`, the value. The value is
    a literal alone when it is one text, one number (signed or not), or a `[…]` written out from text and numbers,
    as it is or handed alone to a builtin that makes a collection of it. Never a parser: a declaration that gives
    two names their values, and one that takes a value apart, are not read."""
    #: The language's words after which a value is no longer the literal, and its builtins that make a collection.
    ends: ClassVar[frozenset[str]]
    makers: ClassVar[frozenset[str]]

    def bound(self, source: Source, population: Population) -> Iterator[Bound]:
        """Read the names a Swift or TypeScript module binds to a literal alone.

        Args:
            source: The module read.
            population: Every module read.

        Returns:
            Each one bound by a statement of the module or of a type's body, with its literal and its kind.
        """
        outline = self.outline(source)
        last = len(outline.raw)
        scopes: list[tuple[str | None, int, int]] = [(None, 0, last)]
        for each in outline.declared():
            if each.word in outline.holding:
                opened = each.body + 1
                scopes.append((each.name, opened, outline.closes.get(each.body, last)))
        for owner, start, end in scopes:
            for first, after in outline.statements(start, end):
                yield from self.binding(outline, owner, first, after)

    @abstractmethod
    def outline(self, source: Source) -> Outline:
        """Read a module's outline.

        Args:
            source: The module.

        Returns:
            The language's outline of it.
        """

    @abstractmethod
    def declares(self, outline: Outline, owner: str | None, name: int) -> bool:
        """Say whether a statement that gives a name a value declares the name.

        Args:
            outline: The module's outline.
            owner: The type whose body the statement stands in; None at module level.
            name: The place of the name.

        Returns:
            Whether it is a declaration, by the language's own words, and no assignment to a name declared before.
        """

    @abstractmethod
    def filled(self, text: str) -> bool:
        """Say whether a text is filled with a value.

        Args:
            text: The text's token, with its quotes.

        Returns:
            Whether the language's own mark of a value written into a text is in it.
        """

    def binding(self, outline: Outline, owner: str | None, first: int, after: int) -> Iterator[Bound]:
        """Read one statement for the names it binds to a literal alone.

        Args:
            outline: The module's outline.
            owner: The type whose body the statement stands in; None at module level.
            first: The statement's first token.
            after: The place after its last.

        Returns:
            Each binding, if the statement declares a name and gives it a literal alone: one, or one for each name
            a declaration lists with a value of its own (`let width = 80, height = 24`).
        """
        sides = self.sides(outline, first, after)
        if sides is None or not self.declares(outline, owner, sides[0]):
            return
        ends = self.ends | {","}
        while sides is not None:
            name, value = sides
            stop = listed = self.value_stop(outline, value, after, ends)
            kind = self.kind(outline, value, stop)
            if kind is not None:
                # A text of several lines is quoted on one.
                pieces = "".join(TokenDefaults.spaced(outline.raw[value:stop])).split()
                yield Bound(owner, outline.text(name), " ".join(pieces), outline.row(name), kind)
            if outline.text(stop) != ",":
                listed = self.value_stop(outline, stop, after, {","})
            following = listed + 1
            sides = self.sides(outline, following, after) if listed < after else None

    @staticmethod
    def value_stop(outline: Outline, value: int, after: int, ends: Collection[str]) -> int:
        """Find where a value stops within its statement.

        Args:
            outline: The module's outline.
            value: The value's first token.
            after: The place after the statement's last token.
            ends: The tokens it stops before.

        Returns:
            The place of the first of them outside any bracket, or of a block that follows the value (a stored
            property's observers); the place after the statement's last token where there is none.
        """
        stop = value
        while stop < after and outline.text(stop) not in ends and (stop == value or outline.text(stop) != "{"):
            stop = outline.past(stop)
        return min(stop, after)

    @staticmethod
    def sides(outline: Outline, first: int, after: int) -> tuple[int, int] | None:
        """Find the name a statement gives a value, and where the value begins.

        Args:
            outline: The module's outline.
            first: The statement's first token.
            after: The place after its last.

        Returns:
            The place of the name and of the value's first token, for a statement written as a name, a type if it
            has one, `=`, and a value; None for any other.
        """
        at, name = first, None
        while at < after:
            text = outline.text(at)
            if text in (":", STRUCTURE.assignment) and name is None:
                name = at - 1
                # `name?: string` and `name!: string` are the name still.
                name -= outline.text(name) in ("?", "!")
                if not outline.named(name):
                    return None
            if text == STRUCTURE.assignment:
                return name, at + 1
            at = outline.past_angles(at) if text == "<" and name is not None else outline.past(at)
        return None

    def kind(self, outline: Outline, value: int, stop: int) -> LiteralKind | None:
        """Say which kind of literal a value is, if it is one alone.

        Args:
            outline: The module's outline.
            value: The value's first token.
            stop: The place after its last.

        Returns:
            TEXT for one text not filled with a value; NUMBER for one number other than 0 and 1; COLLECTION for a
            `[…]` written out from text and numbers, or one handed alone to a builtin that makes a collection of it;
            None for anything else.
        """
        tokens = outline.raw[value:stop]
        worth = TokenDefaults.compared(tokens)
        if len(tokens) == 1 and tokens[0][1] is TsToken.STRING:
            return None if self.filled(tokens[0][2]) else LiteralKind.TEXT
        if type(worth) in (int, float):
            return None if worth in (0, 1) else LiteralKind.NUMBER
        display = self.display(outline, value, stop)
        written_out = display is not None and self.written_out(outline, display)
        return LiteralKind.COLLECTION if written_out else None

    def display(self, outline: Outline, value: int, stop: int) -> int | None:
        """Find the display a value is.

        Args:
            outline: The module's outline.
            value: The value's first token.
            stop: The place after its last.

        Returns:
            The place of its `[`: the value's own, or the one handed alone to a builtin that makes a collection
            (`new Set([…])`, `Set<String>([…])`); None for a value that is neither.
        """
        at = value + (outline.text(value) == "new")
        if outline.text(at) not in self.makers:
            return value if outline.text(value) == "[" and outline.past(value) == stop else None
        at = outline.past(at)
        at = outline.past_angles(at) if outline.text(at) == "<" else at
        handed = at + 1
        alone = outline.text(at) == "(" and outline.past(at) == stop and outline.past(handed) == stop - 1
        return handed if alone and outline.text(handed) == "[" else None

    def written_out(self, outline: Outline, display: int) -> bool:
        """Say whether a display is written out from text and numbers alone, and holds one at least.

        Args:
            outline: The module's outline.
            display: The place of the display's `[`.

        Returns:
            Whether there are items, and each is a text not filled with a value, a number of any value, or such a
            display itself. A `:` among them makes it a dictionary, which is none.
        """
        at, close, items = display + 1, outline.closes.get(display, display), 0
        while at < close:
            text, kind = outline.text(at), outline.raw[at][1]
            at += text == "-" and outline.raw[at + 1][1] is TsToken.NUMBER
            plain = kind is TsToken.NUMBER or (kind is TsToken.STRING and not self.filled(text))
            nested = text == "[" and self.written_out(outline, at)
            if text != "," and not plain and not nested and outline.raw[at][1] is not TsToken.NUMBER:
                return False
            items += text != ","
            at = outline.past(at)
        return items > 0


class TypeScriptLiterals(TokenLiterals):
    """TypeScript's own. A name is declared at module level by `const`, `let` or `var`, and in a class's body by a
    property with an initializer (`static readonly NAME = "x"`, `days = 30`). `as const` after the value is not
    part of it. Not counted, besides what no language counts: an `enum`'s members, a `type`, an object written out,
    and a template text with `${…}` in it."""
    language = Language.TYPESCRIPT
    ends = TYPESCRIPT.value_ends
    makers = TYPESCRIPT.collection_makers

    def outline(self, source: Source) -> TypeScriptOutline:
        """Read a TypeScript module's outline.

        Args:
            source: The module, lexed here once for its statements and its classes.

        Returns:
            Its classes and where each one's body is.
        """
        return TypeScriptOutline(source)

    def declares(self, outline: Outline, owner: str | None, name: int) -> bool:
        """Say whether a statement that gives a name a value declares the name.

        Args:
            outline: The module's outline.
            owner: The class whose body the statement stands in; None at module level.
            name: The place of the name.

        Returns:
            Whether it stands in a class's body, where every such statement is a property, or `const`, `let` or
            `var` stands before the name.
        """
        return owner is not None or outline.before(name) in TYPESCRIPT.declaring

    def filled(self, text: str) -> bool:
        """Say whether a text is a template with a value written into it.

        Args:
            text: The text's token, with its quotes.

        Returns:
            Whether it is written in backticks and holds `${`.
        """
        return text.startswith("`") and "${" in text


class SwiftLiterals(TokenLiterals):
    """Swift's own. A name is declared by `let` or `var`, at file level (a global) and in a type's body (a stored
    property, a `static let`). Not counted, besides what no language counts: an enum's `case`s (their raw values
    are the one place each is written), a computed property, a dictionary (`["a": 1]`), and a text with `\\(…)` in
    it."""
    language = Language.SWIFT
    ends = SWIFT.value_ends
    makers = SWIFT.collection_makers

    def outline(self, source: Source) -> SwiftOutline:
        """Read a Swift module's outline.

        Args:
            source: The module, lexed here once for its statements and its types.

        Returns:
            Its types and where each one's body is.
        """
        return SwiftOutline(source)

    def declares(self, outline: Outline, owner: str | None, name: int) -> bool:
        """Say whether a statement that gives a name a value declares the name.

        Args:
            outline: The module's outline.
            owner: The type whose body the statement stands in; None at file level. Swift declares the same way in
                both.
            name: The place of the name.

        Returns:
            Whether `let` or `var` stands before the name.
        """
        return outline.before(name) in SWIFT.storing

    def filled(self, text: str) -> bool:
        """Say whether a text has a value written into it.

        Args:
            text: The text's token, with its quotes.

        Returns:
            Whether it holds `\\(`; in a text with extended delimiters, `\\#(` with as many `#` as open the text.
        """
        hashes = len(text) - len(text.lstrip("#"))
        marks = "#" * hashes
        escaped = text.split("\\")[1:]
        written_in = [after.startswith(marks) and after[hashes:].startswith("(") for after in escaped]
        return any(written_in)


#: Each language's reader of the names a module binds to a literal alone.
LITERALS: Mapping[Language, Literals] = {
    reader.language: reader for reader in (PythonLiterals(), TypeScriptLiterals(), SwiftLiterals())}


class Carried(NamedTuple):
    """One method a data model carries that nothing runs for the model (`Models`)."""
    source: Source
    line: int
    model: str
    method: str
    kind: MethodKind


class Models(ABC):
    """One language's reader of the behaviour its data models carry: `MODELS` keeps one for each language. What a
    data model is, and what its framework or its language runs on one, are each language's own."""
    language: ClassVar[Language]

    @abstractmethod
    def carried(self, sources: Sequence[Source], population: Population) -> Iterator[Carried]:
        """Find the behaviour the language's data models carry.

        Args:
            sources: The language's modules.
            population: Every module read.

        Returns:
            Each method nothing runs for the model.
        """


class PythonModels(Models):
    """Python: a pydantic model, a class that descends from pydantic's `BaseModel` or `RootModel` through any number
    of first-party classes. Not counted:
      a method one of pydantic's decorators is on: a validator (`field_validator`, `model_validator`, which run before
        or after the data is read), a serializer, a computed field;
      `model_post_init`, which pydantic runs after it makes the object;
      a dunder (`__str__`): Python's own;
      a method the model inherits from a class that is no pydantic model: it is not in the model's body;
      a dataclass, a NamedTuple, a TypedDict: not pydantic's."""
    language = Language.PYTHON

    def carried(self, sources: Sequence[Source], population: Population) -> Iterator[Carried]:
        """Find every method of a pydantic model that pydantic does not run.

        Args:
            sources: The Python modules.
            population: Every module read.

        Returns:
            Each one's module, line, name under its model, and kind.
        """
        roots = [root for root in STRUCTURE.model_roots if self.pydantic_own(root)]
        models = population.descendants(frozenset(roots), frozenset())
        for source in sources:
            held = [node for qualified, node in source.module_classes if qualified in models]
            for node in held:
                methods = [each for each in node.body if type(each) in (ast.FunctionDef, ast.AsyncFunctionDef)]
                for method in methods:
                    if not self.pydantic_runs(method, source.bindings):
                        yield Carried(source, method.lineno, node.name, method.name, self.kind(method))

    @staticmethod
    def pydantic_own(qualified: str | None) -> bool:
        """Say whether a qualified name is one of pydantic's.

        Args:
            qualified: The name, None for what is no name we can follow.

        Returns:
            Whether its first part is `pydantic`.
        """
        return qualified is not None and qualified.partition(".")[0] == "pydantic"

    @classmethod
    def pydantic_runs(cls, method: ast.FunctionDef | ast.AsyncFunctionDef, bindings: Bindings) -> bool:
        """Say whether pydantic, or Python, runs a method itself.

        Args:
            method: The method.
            bindings: What the module's names refer to.

        Returns:
            Whether one of pydantic's decorators is on it, or it is `model_post_init` or a dunder.
        """
        marked = [cls.pydantic_own(bindings.qualify(decorator)) for decorator in Scan.decorators(method)]
        dunder = method.name.startswith("__") and method.name.endswith("__")
        return dunder or method.name == "model_post_init" or any(marked)

    @staticmethod
    def kind(method: ast.FunctionDef | ast.AsyncFunctionDef) -> MethodKind:
        """Say how a method is declared.

        Args:
            method: The method.

        Returns:
            Its kind, by the last name of each decorator on it.
        """
        named = {CONSTANTS.called(decorator) for decorator in Scan.decorators(method)}
        # What marks a property besides `property` itself: functools' cached one, and a property's setter and deleter.
        if named & {MethodKind.PROPERTY, "cached_property", "setter", "deleter"}:
            return MethodKind.PROPERTY
        declared = [kind for kind in (MethodKind.CLASSMETHOD, MethodKind.STATICMETHOD) if kind in named]
        return declared[0] if declared else MethodKind.METHOD


class OutlinedModels(Models):
    """Swift and TypeScript, by each module's outline. A type is a data model where the language's own mark of one
    is on it (`seeds`), and where it descends from one, by name, in its module or another."""
    #: The words a type that can hold a method is declared with (`Outline.holding`).
    holding: ClassVar[frozenset[str]]

    def carried(self, sources: Sequence[Source], population: Population) -> Iterator[Carried]:
        """Find every method of a data model that nothing runs for it.

        Args:
            sources: The language's modules.
            population: Every module read.

        Returns:
            Each one's module, line, name under its model, and kind.
        """
        outlines = [(source, self.outline(source)) for source in sources]
        read = [(source, outline, tuple(outline.declared())) for source, outline in outlines]
        models = {each.name for _, outline, declared in read for each in self.seeds(outline, declared)}
        grown = True
        while grown:
            heirs = {each.name for _, _, declared in read for each in declared if models.intersection(each.bases)}
            grown = not heirs <= models
            models |= heirs
        for source, outline, declared in read:
            run = self.runs(outline)
            held = [each for each in declared if each.name in models and each.word in self.holding]
            for model in held:
                for member in model.members:
                    if member.kind is not None and member.name not in run and not run.intersection(member.marks):
                        yield Carried(source, member.line, model.name, member.name, member.kind)

    @abstractmethod
    def outline(self, source: Source) -> Outline:
        """Read a module's outline.

        Args:
            source: The module.

        Returns:
            The language's outline of it.
        """

    @abstractmethod
    def seeds(self, outline: Outline, declared: Sequence[Declared]) -> Iterator[Declared]:
        """Name the types of a module that are data models by the language's own mark.

        Args:
            outline: The module's outline.
            declared: The types it declares.

        Returns:
            Each one that carries the mark.
        """

    @abstractmethod
    def runs(self, outline: Outline) -> frozenset[str]:
        """Name what is run for a model, not by the code that holds one.

        Args:
            outline: The module's outline.

        Returns:
            The names of the methods the language or the framework calls itself, and the first names of the
            decorators that hand a method to the framework.
        """


class TypeScriptModels(OutlinedModels):
    """TypeScript: a class that a library reads from, or writes to, data outside the program: one with a decorator
    of `TYPESCRIPT.model_modules` on it or on a member (class-validator's `@IsInt()`, class-transformer's
    `@Expose()`, TypeORM's `@Entity()` and `@Column()`), and a class that extends one. Not counted:
      a member one of those libraries' decorators is on (TypeORM's `@BeforeInsert()`, class-transformer's
        `@Expose()` on an accessor): the library runs it;
      `TYPESCRIPT.model_runs`: the constructor, and what JavaScript itself calls (`toJSON`, `toString`);
      a signature with no body, and a property that holds a function;
      an interface, an object type and a zod schema: they declare a shape and hold no method's body."""
    language = Language.TYPESCRIPT
    holding = TypeScriptOutline.holding

    def outline(self, source: Source) -> TypeScriptOutline:
        """Read a TypeScript module's outline.

        Args:
            source: The module, lexed here once for its classes and its imports.

        Returns:
            Its classes and what each one's body declares.
        """
        return TypeScriptOutline(source)

    def runs(self, outline: Outline) -> frozenset[str]:
        """Name what JavaScript or a model library runs.

        Args:
            outline: The module's outline, read for what its imports bind.

        Returns:
            `TYPESCRIPT.model_runs`, and each name the module imports from a model library: a decorator of that
            name hands a member to the library.
        """
        libraries = {name for name, module in outline.bound().items() if module in TYPESCRIPT.model_modules}
        return TYPESCRIPT.model_runs | libraries

    def seeds(self, outline: Outline, declared: Sequence[Declared]) -> Iterator[Declared]:
        """Name the classes a model library decorates.

        Args:
            outline: The module's outline, read for the names it imports from a model library.
            declared: The classes the module declares.

        Returns:
            Each class with one of those names as a decorator on it, or on one of its members.
        """
        libraries = self.runs(outline) - TYPESCRIPT.model_runs
        for each in declared:
            marks = {*each.marks, *(mark for member in each.members for mark in member.marks)}
            if libraries & marks:
                yield each


class SwiftModels(OutlinedModels):
    """Swift: a type that says it is read from, or written to, data outside the program: one that conforms to
    `SWIFT.model_roots` (`Codable`, `Decodable`, `Encodable`) or carries `SWIFT.model_marks` (SwiftData's
    `@Model`), a type that descends from one or conforms to a protocol that does, and every extension of one. Not
    counted:
      `init`, `deinit`, `subscript`: Swift's own, as a dunder is Python's;
      `SWIFT.model_runs`: what the coder calls (`encode(to:)`) and what Swift's own protocols call (`hash(into:)`,
        `description`);
      an operator (`static func ==`);
      a protocol's own body, which names what its types must have and holds no method's body."""
    language = Language.SWIFT
    holding = SwiftOutline.holding

    def outline(self, source: Source) -> SwiftOutline:
        """Read a Swift module's outline.

        Args:
            source: The module, lexed here once for its types and its extensions.

        Returns:
            Its types and what each one's body declares.
        """
        return SwiftOutline(source)

    def runs(self, outline: Outline) -> frozenset[str]:
        """Name what Swift or its coder runs.

        Args:
            outline: The module's outline; Swift's list is the same for every module.

        Returns:
            `SWIFT.model_runs`.
        """
        return SWIFT.model_runs

    def seeds(self, outline: Outline, declared: Sequence[Declared]) -> Iterator[Declared]:
        """Name the types that say they are coded or stored.

        Args:
            outline: The module's outline; a Swift type says it in its own heading.
            declared: The types the module declares.

        Returns:
            Each type that conforms to a coding protocol (`SWIFT.model_roots`) or carries a model's attribute
            (`SWIFT.model_marks`).
        """
        for each in declared:
            if SWIFT.model_roots.intersection(each.bases) or SWIFT.model_marks.intersection(each.marks):
                yield each


#: Each language's reader of the behaviour its data models carry.
MODELS: Mapping[Language, Models] = {
    reader.language: reader for reader in (PythonModels(), TypeScriptModels(), SwiftModels())}


class ModelMethods(Scan):
    """One finding per method written on a data model that nothing runs for the model: the model holds data, and
    this is behaviour hung on it. What a data model is, and what is run for one, are each language's own (`MODELS`):
    a pydantic model in Python, a class a validation or storage library decorates in TypeScript, a `Codable` type
    or a SwiftData `@Model` in Swift. Each finding is one of `MethodKind`. The reasoning, the works for it and the
    works against it are `research/structure.model_methods.md`."""
    measure = Measure.MODEL_METHODS
    advice = ("keep the model to its fields and to what its framework runs on them (validators, serializers, "
              "coding); put the method on a class of its own, in a module of its own, that is handed the model")
    source = CLEAN_CODE
    not_a_fix = ("a function at module level beside the model; a mixin or a plain base class the model inherits the "
                 "method from; a framework's decorator on a method that validates and serializes nothing; a dunder "
                 "that does the same work; or turning the model into a dataclass, a NamedTuple or a plain class "
                 "that keeps the method")
    kinds = tuple(MethodKind)

    def run(self, population: Population) -> list[Finding]:
        """Find every method of a data model that nothing runs for the model.

        Args:
            population: Every module read.

        Returns:
            One finding for each, naming the model, the method and its kind.
        """
        found: list[Finding] = []
        for language, reader in MODELS.items():
            sources = [source for source in population.sources if source.language is language]
            for each in reader.carried(sources, population):
                detail = f"`{each.model}.{each.method}`: {each.kind.value}"
                found.append(Finding(path=each.source.path, line=each.line, measure=self.measure, detail=detail,
                                     kind=each.kind))
        return found


class Place(StrEnum):
    """Where a module writes a union of types out (`UnionTypes`)."""
    PARAMETER = "parameter"    # def f(x: A | B)
    RESULT = "result"          # def f() -> A | B
    VARIABLE = "variable"      # x: A | B, and a class's field
    DECLARED = "declared"      # Either = A | B, type Either = A | B, a Swift enum whose cases carry values


class Joined(NamedTuple):
    """One place a module writes a union of two or more types out, as a language's reader finds it (`Unions`)."""
    #: What it is the type of: the parameter, the function for its result, the variable, or the type declared.
    name: str
    #: The type as written; for TypeScript the line it is written on, for Swift the cases that carry a value.
    written: str
    line: int
    place: Place


class Unions(ABC):
    """One language's reader of the unions of types a module writes out: `UNIONS` keeps one for each language."""
    language: ClassVar[Language]

    @abstractmethod
    def joined(self, source: Source) -> Iterator[Joined]:
        """Read the places a module writes a union of two or more types out.

        Args:
            source: The module read.

        Returns:
            One for each annotation, and each declaration of a type, that holds such a union.
        """


class UnionTypes(Scan):
    """One finding per annotation, and per declaration of a type, that writes out a union of two or more types
    (`Place`): a value there is one type or another, and whoever reads it has to ask which. What an annotation is,
    and how a union is written, are each language's own (`UNIONS`). Not counted in any language: a type that may
    only be missing besides (`A | None`, `A | null`, `A?`); a union of values alone (`Literal["a"] | Literal["b"]`,
    `"a" | "b"`), which is a closed set; a type that is every one of several at once (`A & B`). A union given a
    name counts once, where it is declared, and not where the name is used. The reasoning, the works for it and
    the works against it are `research/structure.union_types.md`."""
    measure = Measure.UNION_TYPES
    advice = ("give the value one type: a base or a protocol its kinds share, or a function, a field or a list for "
              "each kind; where the kinds are a closed set that is told apart wherever it is read, declare the set "
              "once under a name and use the name")
    source = TYPING_BEST_PRACTICES
    not_a_fix = ("widening the type to `Any`, `object`, `unknown` or a bare container, leaving the annotation out, "
                 "a cast or an ignored error where it is read, or a second name for the same union")
    kinds = tuple(Place)

    def run(self, population: Population) -> list[Finding]:
        """Find each place a module writes a union of types out, by its language's reader.

        Args:
            population: Every module read.

        Returns:
            One finding for each, quoting it and saying what it is the type of and where it stands.
        """
        found: list[Finding] = []
        for source in population.sources:
            for each in UNIONS[source.language].joined(source):
                written = each.written[:STRUCTURE.quoted]
                detail = f"`{written}`, of {each.name}: {each.place.value}"
                found.append(Finding(path=source.path, line=each.line, measure=self.measure, detail=detail,
                                     kind=each.place))
        return found


class PythonUnions(Unions):
    """Python, by its syntax. A type is written in a parameter's, a result's or a variable's annotation (a class's
    field is a variable), as text there too (`"A | B"`); and in a type's other name: a `type` statement, an
    assignment marked `TypeAlias`, and an assignment at module level or in a class body whose value is
    `Union[…]`, `Optional[…]` or a `|` between what is spelled as a type is (`None`, a subscript, a builtin type, a
    name in capitals and small letters). A union is `A | B`, `Union[A, B]`, and `Optional[A]` for `A | None`,
    wherever it stands in the type. Inside `Literal[…]` nothing is a type, and of `Annotated[…]` only the first."""
    language = Language.PYTHON

    def joined(self, source: Source) -> Iterator[Joined]:
        """Read a Python module's unions of types.

        Args:
            source: The module read.

        Returns:
            One for each type, of those `typed` reads, that holds a union of two types or more.
        """
        for node in ast.walk(source.tree):
            for name, written, place in self.typed(node):
                held = [members for members in self.unions(written) if self.several(members)]
                if held:
                    yield Joined(name, ast.unparse(written), written.lineno, place)

    def typed(self, node: ast.AST) -> Iterator[tuple[str, ast.expr, Place]]:
        """Read the types a node writes.

        Args:
            node: A node of the module's syntax tree.

        Returns:
            Each type, with what it is the type of and where it stands.
        """
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            given = node.args
            every = [*given.posonlyargs, *given.args, given.vararg, *given.kwonlyargs, given.kwarg]
            yield from ((each.arg, each.annotation, Place.PARAMETER) for each in every if each and each.annotation)
            if node.returns:
                yield node.name, node.returns, Place.RESULT
        elif isinstance(node, ast.AnnAssign):
            name = ast.unparse(node.target)
            renames = self.last(node.annotation) == PYTHON.alias_mark and node.value is not None
            yield (name, node.value, Place.DECLARED) if renames else (name, node.annotation, Place.VARIABLE)
        elif type(node).__name__ == PYTHON.alias_mark:
            yield node.name.id, node.value, Place.DECLARED
        elif isinstance(node, (ast.Module, ast.ClassDef)):
            yield from self.renamed(node.body)

    def renamed(self, body: Sequence[ast.stmt]) -> Iterator[tuple[str, ast.expr, Place]]:
        """Read the unions a body gives a name by a plain assignment.

        Args:
            body: The statements of a module or of a class.

        Returns:
            Each: the name, the union, and that it is declared. `FLAGS = re.I | re.M` is a calculation and is none.
        """
        for each in body:
            target = each.targets[0] if isinstance(each, ast.Assign) and len(each.targets) == 1 else None
            if isinstance(target, ast.Name) and self.spelled(each.value):
                yield target.id, each.value, Place.DECLARED

    def spelled(self, value: ast.expr) -> bool:
        """Say whether an assignment's value is a union of types, not a calculation.

        Args:
            value: The value.

        Returns:
            Whether it is `Union[…]` or `Optional[…]`, or a `|` between members each spelled as a type is.
        """
        members = self.members(value)
        made = isinstance(value, ast.Subscript)
        like = [self.type_like(each) for each in members or ()]
        return members is not None and (made or all(like))

    def type_like(self, node: ast.expr) -> bool:
        """Say whether an expression is spelled as a type is.

        Args:
            node: A member of a `|`.

        Returns:
            Whether it is `None`, a subscript, a builtin type, or a name in capitals and small letters.
        """
        name = self.last(node)
        nothing = isinstance(node, ast.Constant) and node.value is None
        classed = name[:1].isupper() and not name.isupper()
        return nothing or isinstance(node, ast.Subscript) or name in BUILTIN_TYPES or classed

    @staticmethod
    def last(node: ast.expr) -> str:
        """Read the last name of a dotted name.

        Args:
            node: An expression.

        Returns:
            `Union` for `typing.Union`; empty text for what is no name.
        """
        if isinstance(node, ast.Attribute):
            return node.attr
        return node.id if isinstance(node, ast.Name) else ""

    @staticmethod
    def read(node: ast.expr) -> ast.expr:
        """Read a type written as text as the type it names.

        Args:
            node: A type, or a part of one.

        Returns:
            The expression the text holds (`"A | B"`, a forward reference); the node itself for anything else.
        """
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            try:
                return ast.parse(node.value, mode="eval").body
            except SyntaxError:
                return node
        return node

    def members(self, node: ast.expr) -> list[ast.expr] | None:
        """Read the members of a union.

        Args:
            node: A type, or a part of one.

        Returns:
            Its members, those of a union among them in their place; None for what is no union.
        """
        node = self.read(node)
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.BitOr):
            return [*self.flat(node.left), *self.flat(node.right)]
        if not isinstance(node, ast.Subscript):
            return None
        maker = self.last(node.value)
        given = node.slice.elts if isinstance(node.slice, ast.Tuple) else [node.slice]
        if maker in PYTHON.union_makers:
            return [member for each in given for member in self.flat(each)]
        nothing = ast.Constant(value=None)
        return [*self.flat(node.slice), nothing] if maker in PYTHON.optional_makers else None

    def flat(self, node: ast.expr) -> list[ast.expr]:
        """Read a member of a union as the members it stands for.

        Args:
            node: The member.

        Returns:
            Its own members where it is a union itself; the member alone otherwise.
        """
        inner = self.members(node)
        return [self.read(node)] if inner is None else inner

    def unions(self, node: ast.expr) -> Iterator[list[ast.expr]]:
        """Find each union a type holds, however deep.

        Args:
            node: The type.

        Returns:
            The members of each.
        """
        node = self.read(node)
        found = self.members(node)
        parts: Sequence[ast.expr] = found or ()
        if found is not None:
            yield found
        elif isinstance(node, ast.Subscript) and self.last(node.value) not in PYTHON.value_types:
            given = node.slice.elts if isinstance(node.slice, ast.Tuple) else [node.slice]
            parts = given[:1] if self.last(node.value) in PYTHON.noted_types else given
        elif isinstance(node, (ast.List, ast.Tuple)):
            parts = node.elts
        for each in parts:
            yield from self.unions(each)

    def several(self, members: Sequence[ast.expr]) -> bool:
        """Say whether a union's members are two types or more.

        Args:
            members: Its members.

        Returns:
            Whether two at least are left without `None`, and not every one of them is a `Literal[…]`.
        """
        types = [each for each in members if not (isinstance(each, ast.Constant) and each.value is None)]
        valued = [each for each in types
                  if isinstance(each, ast.Subscript) and self.last(each.value) in PYTHON.value_types]
        return len(types) >= 2 and len(valued) < len(types)


class TypeScriptTypes:
    """One TypeScript module's tokens (`TS_TOKEN`), read for where a `|` joins types and what the type it stands in
    is the type of. Never a parser: a `|` is read back from, over the brackets closed before it, to the `:` of an
    annotation or the `=` of a `type`; met any other way, it is a value's."""

    def __init__(self, outline: Outline) -> None:
        """Take a module's outline, and find the bracket each token stands in.

        Args:
            outline: The module's outline.
        """
        self.outline = outline
        self.shapes = self.bodies()
        self.holder = self.holders()

    def bodies(self) -> set[int]:
        """Find the body of each type the module declares.

        Returns:
            The place of the `{` of each class's, interface's and enumeration's body.
        """
        found: set[int] = set()
        for at in range(len(self.outline.raw)):
            name, heading = at + 1, at + 2
            worded = self.outline.named(at) and self.outline.text(at) in TYPESCRIPT.types
            declares = worded and self.outline.before(at) != "." and self.outline.named(name)
            body = self.outline.heading(heading)[0] if declares else None
            found |= set() if body is None else {body}
        return found

    def holders(self) -> list[int]:
        """Find the bracket each token stands in.

        Returns:
            For each token, the place of the innermost `(`, `[` or `{` open around it; -1 outside them all.
        """
        held: list[int] = []
        opened: list[int] = []
        for at in range(len(self.outline.raw)):
            if at in self.outline.opens and opened:
                opened.pop()
            around = opened[-1] if opened else -1
            held.append(around)
            if at in self.outline.closes:
                opened.append(at)
        return held

    def marks(self, at: int) -> bool:
        """Say whether a token is an operator.

        Args:
            at: The token's place.

        Returns:
            Whether it is neither a word, a text nor a number.
        """
        return 0 <= at < len(self.outline.raw) and self.outline.raw[at][1] is TsToken.OP

    def starts(self, at: int) -> bool:
        """Say whether a statement begins at a token.

        Args:
            at: The token's place.

        Returns:
            Whether it begins a line that carries nothing on, and is not the first inside a bracket or a `<`.
        """
        earlier = at - 1
        inside = earlier in self.outline.closes or self.outline.text(earlier) == "<"
        return self.outline.begins_line(at) and not inside

    def back(self, at: int) -> Iterator[int]:
        """Walk back from a token to where its statement begins.

        Args:
            at: The token's place.

        Returns:
            The place of each token before it, the nearest first. A bracket closed before it, and a `<…>`, are
            stepped over whole; the bracket it stands in is met, and then what is before that.
        """
        while at > 0 and not self.starts(at):
            at -= 1
            if at in self.outline.opens:
                at = self.outline.opens[at]
            elif self.marks(at) and self.outline.text(at) == ">":
                at = self.angled(at)
            else:
                yield at

    def angled(self, at: int) -> int:
        """Find the `<` that a `>` closes.

        Args:
            at: The place of the `>`.

        Returns:
            Its place; 0, where a walk back ends, when none opens it before its statement begins.
        """
        depth = 0
        while at > 0:
            text = self.outline.text(at)
            depth += (text == ">") - (text == "<")
            if not depth:
                return at
            if text == TYPESCRIPT.statement_end or at in self.outline.closes or self.starts(at):
                return 0
            at = self.outline.opens.get(at, at) - 1
        return 0

    def introducer(self, at: int) -> tuple[int, Place] | None:
        """Find what the type a token stands in is the type of.

        Args:
            at: The place of a `|`, or of the `{` of a type written in braces.

        Returns:
            The place of the `:` or the `=` that the type follows, and where that stands; None where the token is
            in a value: a calculation, a cast, a condition, a constraint.
        """
        for met in self.back(at):
            text = self.outline.text(met)
            worded = text in TYPESCRIPT.keywords and text not in TYPESCRIPT.type_words
            valued = self.outline.named(met) and worded and self.outline.before(met) != "."
            # A function's `=>` after its result's type: what follows is its body, a value.
            bodied = self.marks(met) and text == TYPESCRIPT.arrow and self.outline.before(met) != ")"
            if self.marks(met) and text == ":":
                return self.annotated(met)
            if self.marks(met) and text == STRUCTURE.assignment:
                return self.aliased(met)
            if valued or bodied or (self.marks(met) and text not in TYPESCRIPT.type_marks):
                return None
        return None

    def annotated(self, colon: int) -> tuple[int, Place] | None:
        """Say what a `:` gives a type to.

        Args:
            colon: The place of the `:`.

        Returns:
            Its place, and whether it follows a parameter, a parameter list (a result) or a variable: one declared
            with `const`, `let` or `var`, or a member of a shape. None for the `:` of a condition, of an object's
            key and of a `case`.
        """
        named = colon - 1
        named -= self.outline.text(named) in TYPESCRIPT.name_marks
        first, holder = self.outline.opens.get(named, named), self.holder[colon]
        told = not self.marks(named) or named in self.outline.opens
        if self.chosen(first) or not told:
            return None
        if self.outline.text(named) == ")":
            return colon, Place.RESULT
        if holder >= 0 and self.outline.text(holder) == "(":
            return colon, Place.PARAMETER
        declared = self.outline.before(first) in TYPESCRIPT.declaring
        return (colon, Place.VARIABLE) if declared or self.shaped(holder) else None

    def chosen(self, at: int) -> bool:
        """Say whether what stands before a `:` is what a condition chooses: `a ? b : c`.

        Args:
            at: The first token of what stands before the `:`.

        Returns:
            Whether a `?` that is no name's mark (`a?: A`) stands before it in the same list.
        """
        for met in self.back(at):
            text = self.outline.text(met)
            if met in self.outline.closes or text in TYPESCRIPT.choice_ends:
                return False
            if self.marks(met) and text == "?" and self.outline.after(met) != ":":
                return True
        return False

    def shaped(self, brace: int) -> bool:
        """Say whether a `{` opens a shape, whose members a `:` gives a type to.

        Args:
            brace: The place of the `{`; -1 for none.

        Returns:
            Whether it is a class's or an interface's body, or a type written in braces: one that follows a token
            a type may follow, in a type.
        """
        before = brace - 1
        after_mark = self.marks(before) and self.outline.text(before) in TYPESCRIPT.shape_after
        return brace in self.shapes or (brace >= 0 and after_mark and self.introducer(brace) is not None)

    def aliased(self, equals: int) -> tuple[int, Place] | None:
        """Say whether a `=` gives a type another name.

        Args:
            equals: The place of the `=`.

        Returns:
            Its place, and that a type is declared there (`type Either<T> = A | B`); None for any other `=`.
        """
        named = equals - 1
        named = self.angled(named) - 1 if self.outline.text(named) == ">" else named
        word = named - 1
        renames = self.outline.text(word) == TYPESCRIPT.alias_word and self.outline.before(word) != "."
        return (equals, Place.DECLARED) if renames and self.outline.named(named) else None

    def previous(self, at: int) -> int | None:
        """Find the `|` before one in the same union.

        Args:
            at: The place of a `|`.

        Returns:
            The place of the `|` that one member stands between it and; None for a union's first.
        """
        for met in self.back(at):
            text = self.outline.text(met)
            if self.marks(met) and text == "|":
                return met
            if self.marks(met) and text not in TYPESCRIPT.member_marks:
                return None
        return None

    def unions(self) -> list[list[int]]:
        """Group the module's `|` by the union each is in.

        Returns:
            For each union, the place of each of its `|`, in order.
        """
        first: dict[int, int] = {}
        unions: dict[int, list[int]] = {}
        for at in range(len(self.outline.raw)):
            if self.marks(at) and self.outline.text(at) == "|":
                before = self.previous(at)
                first[at] = at if before is None else first[before]
                unions.setdefault(first[at], []).append(at)
        return list(unions.values())

    def several(self, pipes: Sequence[int]) -> bool:
        """Say whether a union's members are two types or more.

        Args:
            pipes: The place of each of its `|`.

        Returns:
            Whether two at least are left without `null` and `undefined`, and not every one of them is a value: a
            text, a number or a truth value.
        """
        before = pipes[0] - 1
        leads = self.marks(before) and before not in self.outline.opens and self.outline.text(before) != ">"
        first = [] if leads else [before]
        after = [pipe + 1 for pipe in pipes]
        types = [at for at in (*first, *after) if self.outline.text(at) not in TYPESCRIPT.absent]
        valued = [at for at in types if self.valued(at)]
        return len(types) >= 2 and len(valued) < len(types)

    def valued(self, at: int) -> bool:
        """Say whether a member of a union is a value.

        Args:
            at: The member's first token, or the last of the first member.

        Returns:
            Whether it is a text, a number (signed or not) or a truth value.
        """
        of = at + (self.outline.text(at) == "-")
        written = 0 <= of < len(self.outline.raw) and self.outline.raw[of][1] in (TsToken.STRING, TsToken.NUMBER)
        return written or self.outline.text(at) in TYPESCRIPT.truths

    def name(self, at: int) -> str:
        """Read what a type is the type of.

        Args:
            at: The place of the `:` or the `=` the type follows.

        Returns:
            The parameter's or the variable's name, the function's for its result, the type's for its other name;
            the first name inside for a key in brackets or a value taken apart (`[key: string]`, `{ a, b }`); empty
            text for the result of a function with no name.
        """
        named = at - 1
        named -= self.outline.text(named) in TYPESCRIPT.name_marks
        named = self.angled(named) - 1 if self.outline.text(named) == ">" else named
        first = self.outline.opens.get(named, named)
        before, inside = first - 1, first + 1
        listed = before if self.outline.text(named) == ")" else inside
        held = named if first == named else listed
        return self.outline.text(held) if not self.marks(held) else ""


class TypeScriptUnions(Unions):
    """TypeScript, by its tokens (`TypeScriptTypes`). A type is written after the `:` of a parameter, of a
    parameter list (a function's result) and of a variable (one declared with `const`, `let` or `var`, or a member
    of a class, an interface or a type written in braces), and after the `=` of a `type`. A union is `A | B`.
    `null` and `undefined` are no types of their own, and a union of texts, numbers and truth values alone is a
    closed set. Not read: a cast (`as A | B`), a constraint (`extends A | B`), a condition's types."""
    language = Language.TYPESCRIPT

    def joined(self, source: Source) -> Iterator[Joined]:
        """Read a TypeScript module's unions of types.

        Args:
            source: The module read.

        Returns:
            One for each `:` and each `=` of a `type` that a union of two types or more follows, with its line.
        """
        types = TypeScriptTypes(TypeScriptOutline(source))
        lines = source.text.splitlines()
        found: dict[int, Place] = {}
        for pipes in types.unions():
            given = types.introducer(pipes[0]) if types.several(pipes) else None
            if given is not None:
                found.setdefault(*given)
        for at in sorted(found):
            row = types.outline.row(at)
            written = lines[row - 1].strip()
            yield Joined(types.name(at), written, row, found[at])


class SwiftUnions(Unions):
    """Swift, by its tokens. Swift's grammar of a type has no union: an annotation there cannot write one. Its
    union is an enumeration whose cases carry values, which its own book likens to a discriminated union. So one
    is read where it is declared: an `enum` two or more of whose cases carry a value. One case that carries a
    value beside cases that carry none is a value that may be missing, as `Optional` is, and is none."""
    language = Language.SWIFT

    def joined(self, source: Source) -> Iterator[Joined]:
        """Read a Swift module's unions of types.

        Args:
            source: The module read.

        Returns:
            One for each enumeration two or more of whose cases carry a value, with those cases' names.
        """
        outline = SwiftOutline(source)
        for each in outline.declared():
            carrying = list(self.carrying(outline, each.body)) if each.word == SWIFT.set_keyword else []
            if len(carrying) >= 2:
                written = ", ".join(carrying)
                yield Joined(each.name, written, each.line, Place.DECLARED)

    @staticmethod
    def carrying(outline: Outline, body: int) -> Iterator[str]:
        """Read the cases of an enumeration that carry a value.

        Args:
            outline: The module's outline.
            body: The `{` of the enumeration's body.

        Returns:
            The name of each case its body declares directly with `(` after it: `case circle(Double)`.
        """
        inside, end = body + 1, outline.closes.get(body, body)
        for first, after in outline.statements(inside, end):
            at = first
            while at < after and outline.text(at) in SWIFT.modifiers:
                at += 1
            cases = outline.text(at) == SWIFT.case_word
            while cases and at < after:
                listed = outline.before(at) in (SWIFT.case_word, ",")
                if outline.named(at) and listed and outline.after(at) == "(":
                    yield outline.text(at)
                at = outline.past(at)


UNIONS: Mapping[Language, Unions] = {
    reader.language: reader for reader in (PythonUnions(), TypeScriptUnions(), SwiftUnions())}


SCANS: Mapping[Measure, Scan] = Scan.registry(
    FREE_FUNCTIONS, DUPLICATES, Dataclasses(), LOOSE, ForeignRaises(), LateImports(),
    ImportForm(), CalculationsInCalls(), LongFunctions(), UndocumentedArguments(), StringFormats(),
    CONSTANTS, TextKeyedDictionaries(), RepeatedConstants(), TextKeyReads(), LiteralConstants(),
    RepeatedDefaults(), ModelMethods(), UnionTypes())



def findings(population: Population) -> Mapping[Measure, tuple[Finding, ...]]:
    """Run every scan over a population.

    Args:
        population: The modules read.

    Returns:
        Each measure's findings.
    """
    return {measure: tuple(scan.run(population)) for measure, scan in SCANS.items()}


class StructureArea(Area):
    """The structure measures as a part of the regression data: one metric for each `Measure`, each file's share
    its findings' weight, and one beside it for each kind a scan splits its count by (`Scan.kinds`)."""
    name: ClassVar[str] = "structure"

    def measure(self, tree: Tree) -> list[Measured]:
        """Run every scan over a tree's files.

        Args:
            tree: The tree read.

        Returns:
            One metric for each measure, and one for each of its scan's kinds, named after it and never judged.
        """
        told = StructureArea.structure(tree)
        sources = StructureArea.sources(tree, told)
        population = Population(sources=sources, structure=told, root=tree.root)
        found = findings(population)
        out = []
        for measure, scan in SCANS.items():
            shares: Counter[str] = Counter()
            split: dict[str, Counter[str]] = {kind: Counter() for kind in scan.kinds}
            for finding in found[measure]:
                shares[finding.path] += finding.weight
                if finding.kind is not None:
                    split[finding.kind][finding.path] += finding.weight
            metric = Metric(antipattern=None, source=scan.source, better=Better.LOWER, advice=scan.advice,
                            not_a_fix=scan.not_a_fix)
            out.append(Area.measured(f"{self.name}.{measure}", shares, metric))
            out += [Area.measured(f"{self.name}.{measure}.{kind}", held, NOT_JUDGED) for kind, held in split.items()]
        return out

    @staticmethod
    def sources(tree: Tree, told: Structure) -> tuple[Source, ...]:
        """Read each module of a tree that parses, with what is known of it: its application, the language a script
        is read as, whether a generator writes it, and whether it is a migration's revision.

        Args:
            tree: The tree read.
            told: What the measures are told of its applications.

        Returns:
            Each module, in the tree's order.
        """
        generated = Tree.generated(tree.root, tree.paths)
        sources = []
        for path in tree.paths:
            if path in tree.unparsed:
                continue
            marked = path in generated
            source = Source(path=path, text=tree.texts[path], application=told.application(path),
                            script=tree.reading.scripts.get(path), generated=marked,
                            revision=StructureArea.revision(path))
            if path in tree.trees:
                source.__dict__["tree"] = tree.trees[path]
            sources.append(source)
        return tuple(sources)

    @staticmethod
    def revision(path: str) -> bool:
        """Say whether a file is a migration's revision, which its migration tool writes: in a `versions/` folder
        below a `migrations/` or `alembic/` one (`STRUCTURE.migration_folders`), however deep.

        Args:
            path: The file, from the repository's root.

        Returns:
            Whether it is one.
        """
        folders = pathlib.PurePosixPath(path).parent.parts
        migrations = [at for at, folder in enumerate(folders) if folder in STRUCTURE.migration_folders]
        versions = [at for at, folder in enumerate(folders) if folder == STRUCTURE.migration_versions]
        below = bool(migrations) and bool(versions) and versions[-1] > migrations[0]
        return below

    @staticmethod
    def structure(tree: Tree) -> Structure:
        """What the measures are told: the repository's `structure` setting, or one application for each folder its
        packages import from, and one at the root for every other file.

        Args:
            tree: The tree read.

        Returns:
            The structure.
        """
        given = tree.settings.structure
        if given is not None:
            whole = any(app.root in (".", "") for app in given.applications)
            last = () if whole else (Application(name=".", root="."),)
            return given.model_copy(update={"applications": (*given.applications, *last)})
        found = [Application(name=root, root=root) for root in tree.import_roots()]
        return Structure(applications=(*found, Application(name=".", root=".")))


if __name__ == "__main__":
    sys.exit(StructureArea().main(sys.argv[1:]))
