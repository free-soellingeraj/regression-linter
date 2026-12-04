"""WHAT A CHANGE IS MADE OF: its changed lines, by what each file is, and the functions and classes they sit in.

In code a person wrote, a blank line, a comment, a docstring's line or an import is boilerplate. Declarations are read
from Python's syntax tree, and from Swift's and TypeScript's tokens; not seen there: a TypeScript function given no
name, a type alias, a re-export.
"""
from __future__ import annotations

import ast
import difflib
import io
import tokenize
from abc import ABC, abstractmethod
from collections import Counter
from collections.abc import Iterator, Sequence
from enum import StrEnum
from typing import ClassVar, assert_never

from regression_linter.changes.files import FileClass, Sides, Spread, Touched
from regression_linter.floors import Frozen
from regression_linter.readers.languages import Language
from regression_linter.readers.source_graph import Comments, Lexeme, Token, Tokens, TokenWalk

#: Python's tokens that are no code.
NO_CODE = frozenset({tokenize.COMMENT, tokenize.NL, tokenize.NEWLINE, tokenize.INDENT, tokenize.DEDENT,
                     tokenize.ENCODING, tokenize.ENDMARKER})
IMPORT = "import"
#: Swift's words for a function (only `func` is followed by a name) and a type; after `class`, the words that make it
#: a modifier.
SWIFT_FUNCTIONS = frozenset({"func", "init", "deinit", "subscript"})
SWIFT_NAMED = "func"
SWIFT_TYPES = frozenset({"class", "struct", "enum", "actor", "extension", "protocol"})
SWIFT_NOT_A_TYPE = frozenset({"var", "let", "static", "final", "override"})
#: TypeScript's words for a type; before a parameter list, the words that make it no function's; the words that bind
#: a name; and the words no function's head holds.
TS_TYPES = frozenset({"class", "interface", "enum"})
TS_CONTROL = frozenset({"if", "for", "while", "switch", "catch", "with", "function", "return"})
TS_BINDING = frozenset({"const", "let", "var"})
TS_STATEMENTS = frozenset({"return", "case", "default", "else", "do", "try", "finally", "await", "yield", "new",
                           "throw", "export", "import", "const", "let", "var", "type", "interface", "class"})
DOT = "."
#: difflib's steps that remove lines, and that add them.
REMOVING = frozenset({"replace", "delete"})
ADDING = frozenset({"replace", "insert"})
#: The files whose lines are read for boilerplate and declarations.
READ = frozenset({FileClass.SOURCE, FileClass.TEST})


class Mark(StrEnum):
    """The punctuation the Swift and TypeScript readings turn on."""
    OPEN_BRACE = "{"
    CLOSE_BRACE = "}"
    OPEN = "("
    CLOSE = ")"
    COLON = ":"
    EQUALS = "="
    GREATER = ">"
    SEMICOLON = ";"
    COMMA = ","
    DOT = "."


#: Where reading back for a function's head stops, for an arrow's name stops, and where a bodiless declaration ends.
HEAD_STOPS = frozenset({Mark.SEMICOLON, Mark.OPEN_BRACE, Mark.OPEN, Mark.EQUALS, Mark.COMMA})
ARROW_STOPS = frozenset({Mark.SEMICOLON, Mark.OPEN_BRACE, Mark.CLOSE_BRACE, Mark.OPEN, Mark.COMMA})
NO_BODY = frozenset({Mark.SEMICOLON, Mark.CLOSE_BRACE})


class Row(StrEnum):
    """What a changed line is, in the profile's order."""
    CODE = "code a person wrote"
    BOILERPLATE = "boilerplate in that code"
    TESTS = "tests"
    GENERATED = "generated"
    DOCUMENTS = "documents"
    LISTS = "lists a check holds"
    OTHER = "other data"

    @staticmethod
    def of(file: FileClass) -> Row:
        """Find a file's row.

        Args:
            file: What the file is.

        Returns:
            The row.
        """
        match file:
            case FileClass.SOURCE:
                return Row.CODE
            case FileClass.TEST:
                return Row.TESTS
            case FileClass.GENERATED:
                return Row.GENERATED
            case FileClass.DOCS:
                return Row.DOCUMENTS
            case FileClass.BOOKKEEPING:
                return Row.LISTS
            case FileClass.UNCHECKED:
                return Row.OTHER
            case _:
                assert_never(file)


class Side(StrEnum):
    """A change's side."""
    ADDED = "added"
    REMOVED = "removed"


class Kind(StrEnum):
    """A declaration's kind."""
    FUNCTION = "function"
    CLASS = "class"


class Span(Frozen):
    """One declaration and its lines."""
    kind: Kind
    name: str
    first: int
    last: int

    def holds(self, line: int) -> bool:
        """Say whether a line is in it.

        Args:
            line: The line.

        Returns:
            Whether it is.
        """
        return self.first <= line <= self.last


class Lines(Frozen):
    """One side of one file: its boilerplate lines and its declarations."""
    plain: frozenset[int]
    spans: tuple[Span, ...]

    def enclosing(self, line: int, kind: Kind) -> str | None:
        """Name the innermost declaration of a kind around a line, with those around it.

        Args:
            line: The line.
            kind: The kind.

        Returns:
            The dotted name; None when there is none.
        """
        around = [span for span in self.spans if span.holds(line)]
        firsts = [span.first for span in around if span.kind is kind]
        if not firsts:
            return None
        last = max(firsts)
        names = [span.name for span in sorted(around, key=Lines.order) if span.first <= last]
        return DOT.join(names)

    @staticmethod
    def order(span: Span) -> int:
        """Order declarations outermost first.

        Args:
            span: A declaration.

        Returns:
            Its first line.
        """
        return span.first


class PythonLines:
    """A Python file's boilerplate and declarations."""

    @staticmethod
    def of(text: str) -> Lines:
        """Read one side of a Python file; one that does not parse, for its blank lines alone.

        Args:
            text: The text.

        Returns:
            Its lines.
        """
        blank = LineNumbers.blank(text)
        try:
            tree = ast.parse(text)
            comments = PythonLines.comments(text)
        except (SyntaxError, tokenize.TokenError):
            return Lines(plain=blank, spans=())
        said = [line for node in ast.walk(tree) for line in PythonLines.said(node)]
        spans = [span for node in ast.walk(tree) for span in PythonLines.declared(node)]
        plain = blank | comments | frozenset(said)
        return Lines(plain=plain, spans=tuple(spans))

    @staticmethod
    def comments(text: str) -> frozenset[int]:
        """Find the lines with a comment and no code.

        Args:
            text: The text.

        Returns:
            The lines.
        """
        tokens = list(tokenize.generate_tokens(io.StringIO(text).readline))
        commented = {token.start[0] for token in tokens if token.type == tokenize.COMMENT}
        code = {line for token in tokens if token.type not in NO_CODE
                for line in LineNumbers.between(token.start[0], token.end[0])}
        only = commented - code
        return frozenset(only)

    @staticmethod
    def said(node: ast.AST) -> Iterator[int]:
        """Find an import's lines, or the lines of a docstring a node opens with.

        Args:
            node: A node.

        Returns:
            The lines.
        """
        match node:
            case ast.Import() | ast.ImportFrom():
                yield from LineNumbers.between(node.lineno, node.end_lineno)
            case ast.Module(body=body) | ast.ClassDef(body=body) | ast.FunctionDef(body=body) | \
                    ast.AsyncFunctionDef(body=body):
                yield from PythonLines.docstring(body)

    @staticmethod
    def docstring(body: Sequence[ast.stmt]) -> Iterator[int]:
        """Find the lines of the docstring a body opens with.

        Args:
            body: The body.

        Returns:
            The lines; none without a docstring.
        """
        match body:
            case [ast.Expr(value=ast.Constant(value=str())) as first, *_]:
                yield from LineNumbers.between(first.lineno, first.end_lineno)

    @staticmethod
    def declared(node: ast.AST) -> Iterator[Span]:
        """Find the function or class a node is.

        Args:
            node: A node.

        Returns:
            The declaration; none for any other node.
        """
        match node:
            case ast.FunctionDef(name=name, lineno=first, end_lineno=last) | \
                    ast.AsyncFunctionDef(name=name, lineno=first, end_lineno=last):
                yield Span(kind=Kind.FUNCTION, name=name, first=first, last=last)
            case ast.ClassDef(name=name, lineno=first, end_lineno=last):
                yield Span(kind=Kind.CLASS, name=name, first=first, last=last)


class LineNumbers:
    """Line numbers, from 1."""

    @staticmethod
    def blank(text: str) -> frozenset[int]:
        """Find a text's blank lines.

        Args:
            text: The text.

        Returns:
            The lines.
        """
        found = [number for number, line in enumerate(text.splitlines(), start=1) if not line.strip()]
        return frozenset(found)

    @staticmethod
    def between(first: int, last: int | None) -> range:
        """Name the lines from one to another.

        Args:
            first: The first.
            last: The last; None for the first alone.

        Returns:
            The lines.
        """
        end = (last or first) + 1
        return range(first, end)


class Pairs:
    """Which brace or parenthesis closes which, both ways."""

    def __init__(self) -> None:
        """Start with nothing paired."""
        self.found: dict[int, int] = {}
        self.braces: list[int] = []
        self.parentheses: list[int] = []

    @staticmethod
    def of(tokens: Sequence[Token]) -> dict[int, int]:
        """Pair each brace and parenthesis.

        Args:
            tokens: A file's tokens.

        Returns:
            Each half's index to the other's; an unmatched one absent.
        """
        pairs = Pairs()
        for at, (kind, text, _) in enumerate(tokens):
            match (kind, text):
                case (Lexeme.MARK, Mark.OPEN_BRACE):
                    pairs.braces.append(at)
                case (Lexeme.MARK, Mark.OPEN):
                    pairs.parentheses.append(at)
                case (Lexeme.MARK, Mark.CLOSE_BRACE):
                    pairs.close(pairs.braces, at)
                case (Lexeme.MARK, Mark.CLOSE):
                    pairs.close(pairs.parentheses, at)
        return pairs.found

    def close(self, waiting: list[int], at: int) -> None:
        """Pair a closing with the last opening waiting.

        Args:
            waiting: The open ones of its kind.
            at: The closing.
        """
        if waiting:
            opened = waiting.pop()
            self.found[opened] = at
            self.found[at] = opened


class BraceLines(TokenWalk, ABC):
    """A Swift or TypeScript file's boilerplate and declarations, from its tokens."""
    #: The declaring words; a bodiless declaration ends at the next one.
    DECLARING: ClassVar[frozenset[str]]

    def __init__(self, text: str) -> None:
        """Read a file's tokens, its comments gone.

        Args:
            text: The text.
        """
        self.code = Comments.strip_c(text, keep_strings=True)
        tokens, self.lines = Tokens.located(self.code)
        super().__init__(tokens)
        self.pairs = Pairs.of(tokens)

    @abstractmethod
    def declaration(self, at: int) -> Span | None:
        """Find the declaration a token opens.

        Args:
            at: The token.

        Returns:
            The declaration; None when it opens none.
        """

    @abstractmethod
    def import_end(self, at: int) -> int:
        """Find an import's last token.

        Args:
            at: Its `import`.

        Returns:
            The last token.
        """

    def read(self) -> Lines:
        """Read the boilerplate (blank once comments are gone, or an import) and the declarations."""
        everywhere = range(len(self.tokens))
        imports = [line for at in everywhere for line in self.imported(at)]
        found = [self.declaration(at) for at in everywhere]
        spans = [span for span in found if span is not None]
        plain = LineNumbers.blank(self.code) | frozenset(imports)
        return Lines(plain=plain, spans=tuple(spans))

    def imported(self, at: int) -> range:
        """Find the lines of an import starting at a token: `import` at the top level, not a call.

        Args:
            at: The token.

        Returns:
            The lines; none for no import.
        """
        top, ahead = self.at(at)[2] == 0, at + 1
        follows = self.mark(ahead)
        if self.word(at) != IMPORT or not top or follows in (Mark.OPEN, Mark.DOT):
            return range(0)
        end = self.import_end(at)
        return LineNumbers.between(self.lines[at], self.lines[end])

    def span(self, at: int, kind: Kind, name: str) -> Span | None:
        """Make a declaration from its word to the end of its body.

        Args:
            at: Its word.
            kind: Its kind.
            name: Its name.

        Returns:
            The declaration; None without a body.
        """
        body = self.body(at)
        closing = None if body is None else self.pairs.get(body)
        if closing is None:
            return None
        return Span(kind=kind, name=name, first=self.lines[at], last=self.lines[closing])

    def body(self, at: int) -> int | None:
        """Find the brace opening a declaration's body: the first at its depth, before its scope, statement or the next
        declaration ends it.

        Args:
            at: The declaring word.

        Returns:
            The brace; None without a body.
        """
        depth = self.at(at)[2]
        step = at + 1
        while step < len(self.tokens):
            level = self.at(step)[2]
            ended = self.mark(step) in NO_BODY or self.word(step) in self.DECLARING
            if level < depth or (level == depth and ended):
                return None
            if level == depth and self.mark(step) == Mark.OPEN_BRACE:
                return step
            step = self.pairs.get(step, step) + 1 if self.mark(step) == Mark.OPEN else step + 1
        return None


class SwiftLines(BraceLines):
    """A Swift file."""
    DECLARING = SWIFT_FUNCTIONS | SWIFT_TYPES

    def declaration(self, at: int) -> Span | None:
        """Find the function or type a word declares.

        Args:
            at: The word.

        Returns:
            The declaration; None for any other token, or a word after a dot (`super.init`).
        """
        ahead, behind = at + 1, at - 1
        word, follows = self.word(at), self.word(ahead)
        if word is None or self.mark(behind) == Mark.DOT:
            return None
        if word in SWIFT_FUNCTIONS:
            name = follows if word == SWIFT_NAMED and follows is not None else word
            return self.span(at, Kind.FUNCTION, name)
        if word in SWIFT_TYPES and follows is not None and follows not in SWIFT_NOT_A_TYPE:
            return self.span(at, Kind.CLASS, follows)
        return None

    def import_end(self, at: int) -> int:
        """Find a Swift import's end: its own line.

        Args:
            at: Its `import`.

        Returns:
            The same token.
        """
        return at


class TypeScriptLines(BraceLines):
    """A TypeScript file: a function is a brace after a named parameter list, or after an arrow bound to a name."""
    DECLARING = TS_TYPES

    def declaration(self, at: int) -> Span | None:
        """Find the type a word declares, or the function a brace opens.

        Args:
            at: The token.

        Returns:
            The declaration; None for any other token.
        """
        ahead, behind = at + 1, at - 1
        word, follows = self.word(at), self.word(ahead)
        if word in TS_TYPES and follows is not None and self.mark(behind) != Mark.DOT:
            return self.span(at, Kind.CLASS, follows)
        if self.mark(at) == Mark.OPEN_BRACE:
            return self.function(at)
        return None

    def import_end(self, at: int) -> int:
        """Find a TypeScript import's end: the module's name, the first string after it.

        Args:
            at: Its `import`.

        Returns:
            That string; the last token when none follows.
        """
        step, last = at + 1, len(self.tokens) - 1
        while step < last and self.text(step) is None:
            step += 1
        return min(step, last)

    def function(self, brace: int) -> Span | None:
        """Find the function a brace opens.

        Args:
            brace: The brace.

        Returns:
            The function; None for no named function.
        """
        end = self.head_end(brace)
        if end is None:
            return None
        named = self.arrow_name(end) if self.arrow(end) else self.method_name(end)
        closing = self.pairs.get(brace)
        if named is None or closing is None:
            return None
        name, at = named
        return Span(kind=Kind.FUNCTION, name=name, first=self.lines[at], last=self.lines[closing])

    def head_end(self, brace: int) -> int | None:
        """Read back from a brace to its head's `)` or arrow's `>`, past a return type.

        Args:
            brace: The brace.

        Returns:
            That token; None when no function's head is there.
        """
        step = brace - 1
        while step >= 0:
            mark, ahead = self.mark(step), step + 1
            right_before = ahead == brace
            typed = self.mark(ahead) == Mark.COLON
            if (mark == Mark.CLOSE and (right_before or typed)) or (right_before and self.arrow(step)):
                return step
            if mark in HEAD_STOPS or self.word(step) in TS_STATEMENTS:
                return None
            step = self.pairs.get(step, step) - 1
        return None

    def arrow(self, at: int) -> bool:
        """Say whether a token is an arrow's `>`.

        Args:
            at: The token.

        Returns:
            Whether it is.
        """
        behind = at - 1
        return self.mark(at) == Mark.GREATER and self.mark(behind) == Mark.EQUALS

    def method_name(self, close: int) -> tuple[str, int] | None:
        """Name the function whose parameters a `)` closes.

        Args:
            close: The `)`.

        Returns:
            The word before them and its token; None for none, or a control word.
        """
        before = self.pairs.get(close, 0) - 1
        name = self.word(before)
        if name is None or name in TS_CONTROL:
            return None
        return name, before

    def arrow_name(self, arrow: int) -> tuple[str, int] | None:
        """Name the arrow function by the `const`, `let` or `var` that binds it.

        Args:
            arrow: Its `>`.

        Returns:
            The name and its token; None for a callback.
        """
        step = arrow - 2
        while step >= 0:
            ahead = step + 1
            name = self.word(ahead)
            if self.word(step) in TS_BINDING and name is not None:
                return name, ahead
            if self.mark(step) in ARROW_STOPS:
                return None
            step = self.pairs.get(step, step) - 1 if self.mark(step) == Mark.CLOSE else step - 1
        return None


class Readers:
    """Which reading a file takes."""

    @staticmethod
    def of(touched: Touched, text: str) -> Lines | None:
        """Read one side of a touched file.

        Args:
            touched: The file.
            text: Its text.

        Returns:
            Its lines; None for a file that is no code or test, or in no reader's language.
        """
        if touched.file not in READ or touched.language is None:
            return None
        match touched.language:
            case Language.PYTHON:
                return PythonLines.of(text)
            case Language.SWIFT:
                return SwiftLines(text).read()
            case Language.TYPESCRIPT:
                return TypeScriptLines(text).read()
            case _:
                assert_never(touched.language)


class Diff:
    """The lines a change removed and added."""

    @staticmethod
    def changed(before: str, after: str) -> tuple[tuple[int, ...], tuple[int, ...]]:
        """Compare two texts line by line.

        Args:
            before: Before.
            after: After.

        Returns:
            The lines removed from `before`, and those added to `after`.
        """
        old, new = before.splitlines(), after.splitlines()
        steps = difflib.SequenceMatcher(None, old, new, autojunk=False).get_opcodes()
        removed = [number + 1 for tag, first, last, _, _ in steps if tag in REMOVING for number in range(first, last)]
        added = [number + 1 for tag, _, _, first, last in steps if tag in ADDING for number in range(first, last)]
        return tuple(removed), tuple(added)


class Part(Frozen):
    """One row: its files, lines added and removed, and functions and classes touched."""
    row: Row
    files: int
    added: int
    removed: int
    functions: int
    classes: int

    @property
    def lines(self) -> int:
        """Its lines added and removed."""
        return self.added + self.removed


class MadeOf(Frozen):
    """What one change is made of, row by row, and its files and lines in all."""
    parts: tuple[Part, ...]
    files: int
    lines: int

    @classmethod
    def of(cls, sides: Sides, spread: Spread) -> MadeOf:
        """Count a change.

        Args:
            sides: Its two trees.
            spread: Its files (`change_spread.Classes`).

        Returns:
            The rows.
        """
        paths = [touched.path for touched in spread.touched]
        before, after = sides.before.texts(paths), sides.after.texts(paths)
        tallying = Tallying()
        for touched in spread.touched:
            tallying.file(touched, before.get(touched.path, ""), after.get(touched.path, ""))
        return tallying.made()

    def part(self, row: Row) -> Part:
        """Find one row.

        Args:
            row: The row.

        Returns:
            Its counts.
        """
        found = [part for part in self.parts if part.row is row]
        return found[0]

    @property
    def share(self) -> int:
        """The percent of its lines that are code a person wrote."""
        if not self.lines:
            return 0
        hundredths = 100 * self.part(Row.CODE).lines / self.lines
        return round(hundredths)


class Tallying:
    """A change's counts, as its files are read."""

    def __init__(self) -> None:
        """Start with nothing counted."""
        self.files: Counter[Row] = Counter()
        self.lines: Counter[tuple[Row, Side]] = Counter()
        self.declared: dict[tuple[Row, Kind], set[str]] = {}

    def file(self, touched: Touched, before: str, after: str) -> None:
        """Count one file.

        Args:
            touched: The file.
            before: Its text before; nothing when added.
            after: Its text after; nothing when deleted.
        """
        row = Row.of(touched.file)
        self.files[row] += 1
        removed, added = Diff.changed(before, after)
        for side, text, numbers in ((Side.REMOVED, before, removed), (Side.ADDED, after, added)):
            lines = Readers.of(touched, text)
            for number in numbers:
                self.line(touched, row, side, lines, number)

    def line(self, touched: Touched, row: Row, side: Side, lines: Lines | None, number: int) -> None:
        """Count one changed line, and what it sits in.

        Args:
            touched: Its file.
            row: Its file's row.
            side: Its side.
            lines: Its file's lines; None where not read.
            number: The line.
        """
        plain = lines is not None and number in lines.plain
        counted = Row.BOILERPLATE if plain and touched.file is FileClass.SOURCE else row
        self.lines[(counted, side)] += 1
        if lines is None or plain:
            return
        for kind in Kind:
            name = lines.enclosing(number, kind)
            key = f"{touched.path}:{name}"
            if name is not None:
                self.declared.setdefault((row, kind), set()).add(key)

    def made(self) -> MadeOf:
        """Say what was counted."""
        parts = [Part(row=row, files=self.files[row], added=self.lines[(row, Side.ADDED)],
                      removed=self.lines[(row, Side.REMOVED)], functions=self.touched(row, Kind.FUNCTION),
                      classes=self.touched(row, Kind.CLASS)) for row in Row]
        files, lines = self.files.total(), self.lines.total()
        return MadeOf(parts=tuple(parts), files=files, lines=lines)

    def touched(self, row: Row, kind: Kind) -> int:
        """Count the declarations a row's lines sit in.

        Args:
            row: The row.
            kind: The kind.

        Returns:
            How many.
        """
        return len(self.declared.get((row, kind), ()))
