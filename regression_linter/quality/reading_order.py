"""THE READING ORDER PART: values set far above the line that first reads them, values set above a check that can end
the function, and checks written out again where one shared check would do.

A function reads in order when each check that can end it stands before the work it makes unnecessary, each value is
set on the line before the first line that reads it, and each check is written once. This counts, for one tree, how
far a tree is from that, in Python, TypeScript and Swift. What is counted as an equation, the published work for and
against it, the closed cases worked by hand and the limits are `research/reading_order.md`.

A FUNCTION'S STEPS (`Step`) are its statements in the order written, at any depth: a compound statement (`if`, `for`,
`while`, `with`, `try`, `switch`, `guard`) is one statement where its header is, and the statements of its blocks
follow it. A function or a class declared inside is no statement of it: it is a function of its own. A clause that
binds a name before the statements of its block (`except … as`, `catch`, a `case`) is a step and no statement: it is
not counted between two statements.

THE THREE JUDGED NUMBERS (`Number`):
  * FIRST_USE_DISTANCE: for each name a statement sets, the statements between it and the first statement that reads
    the name before anything sets it again. A parameter is not set, and a name set and never read is not counted.
  * WORK_BEFORE_EXIT: of those names, each with an early exit standing whole between where it is set and where it is
    first read. An early exit (`Exit`) is an `if` with no `else` whose block ends in `return` or `raise` (`throw`),
    and, in Swift, any `guard`. An exit that reads the name is where it is first read, so it never counts.
  * REPEATED_EXITS: the early exits of one language's files grouped by their text, comments and layout gone, names
    as written; in each group the first stays and every other is a copy. An early exit is the exit and its block,
    two statements or more, so each is counted however it is laid out. A narrowing alone is not: an exit that only
    asks whether one name is absent and whose block only leaves (`guard let order else { return }`,
    `if order is None: return`).
FUNCTIONS, STATEMENTS and EXITS are never judged: they give the three a scale.

WHAT IS NO READ: a statement that only mentions a name (`text`, `_ = text`, `void text`).

Each language has its reader, kept by the language in `READERS`. Python is read by its syntax (`PythonSteps`).
TypeScript and Swift are read by their tokens, with no parser (`TypeScriptSteps`, `SwiftSteps`, and what the two share
in `TokenSteps`): a statement there ends at a `;` or at a line's end outside every bracket, and a statement that holds
a function with a block (a closure, an arrow function) reads every name that function mentions.
"""
from __future__ import annotations

import ast
import itertools
import sys
from abc import ABC, abstractmethod
from collections import Counter
from collections.abc import Collection, Iterator, Mapping, Sequence
from enum import StrEnum
from typing import ClassVar, NamedTuple

from regression_linter.metrics import (CODE_CLONES, DECLARATION_USAGE_DISTANCE, DECLARATIONS_BEFORE_EARLY_EXIT,
                                       NOT_JUDGED, Better, Metric)
from regression_linter.quality.area import Area, Measured, Tree
from regression_linter.quality.security import SwiftStrings
from regression_linter.quality.structure_ratchet import TS_LAYOUT, TS_TOKEN, TokenDefaults, TsToken
from regression_linter.readers.languages import Language
from regression_linter.readers.source_graph import CLOSERS, OPENERS
from regression_linter.settings import READING_ORDER, STRUCTURE, SWIFT, TYPESCRIPT


class Number(StrEnum):
    """What is counted, for each language and in all."""
    FIRST_USE_DISTANCE = "first_use_distance"
    WORK_BEFORE_EXIT = "work_before_exit"
    REPEATED_EXITS = "repeated_exits"
    FUNCTIONS = "functions"
    STATEMENTS = "statements"
    EXITS = "exits"

    @property
    def metric(self) -> Metric:
        """What the number says of itself: three are judged, and three give them a scale."""
        return JUDGED.get(self, NOT_JUDGED)


#: The judged numbers' facts, as `research/reading_order.md` names them.
DISTANCE = Metric(
    antipattern=None, source=DECLARATION_USAGE_DISTANCE, better=Better.LOWER,
    advice="Move each statement down to just above the first statement that reads what it sets; where a check can "
           "end the function, put it first",
    not_a_fix="inlining the value into the call that reads it; a statement that only mentions the name")
LATE = Metric(
    antipattern=None, source=DECLARATIONS_BEFORE_EARLY_EXIT, better=Better.LOWER,
    advice="Move the statement below the early exit; the exit does not need it",
    not_a_fix="inlining the value into the call that reads it; a statement that only mentions the name; folding the "
              "exit's condition into the value (`text = render(m) if user else None`)")
COPIED = Metric(
    antipattern=None, source=CODE_CLONES, better=Better.LOWER,
    advice="Write the check once, as a function named for the rule it holds, and call it where each copy was",
    not_a_fix="rewording one copy so the texts differ; writing a copy on one line")
JUDGED: Mapping[Number, Metric] = {Number.FIRST_USE_DISTANCE: DISTANCE, Number.WORK_BEFORE_EXIT: LATE,
                                   Number.REPEATED_EXITS: COPIED}


class Exit(NamedTuple):
    """A statement that can end its function and is otherwise passed over."""
    #: The place, among its function's steps, of the last statement of its block.
    until: int
    #: Its text, comments and layout gone, names as written: two copies of one check have one text.
    text: str
    #: Whether it is a narrowing alone: it only asks whether one name is absent, and its block only leaves.
    narrowing: bool
    #: Whether what it sets is the check's own (Swift's `guard let`): bound by its condition for the code after
    #: it, it stays with the check, and is not counted.
    binds: bool


class Step(NamedTuple):
    """One step of a function, in the order written: a statement, or a clause that binds a name before the
    statements of its block."""
    #: The names it reads, and the names it gives a value.
    reads: frozenset[str]
    sets: frozenset[str]
    #: Whether it is a statement: a clause is none, and is not counted between two statements.
    counted: bool
    exit: Exit | None
    #: For a loop, the place of the last statement of its block, which it runs again; None for any other step.
    turns: int | None


class Function(NamedTuple):
    """One function a reader found: its file, its name there, its line, and its steps."""
    path: str
    name: str
    line: int
    steps: tuple[Step, ...]


class Place(NamedTuple):
    """One function's numbers."""
    path: str
    name: str
    line: int
    distance: int
    late: int
    statements: int
    exits: int


class Order:
    """The counting, the same for every language, over the steps a reader hands it."""

    @staticmethod
    def first(steps: Sequence[Step], name: str, start: int) -> int | None:
        """Find the first step that reads a name before anything sets it again.

        Args:
            steps: A function's steps.
            name: The name.
            start: The place to look from.

        Returns:
            That step's place; None when the name is set again first, or never read.
        """
        for at in range(start, len(steps)):
            if name in steps[at].reads:
                return at
            if name in steps[at].sets:
                return None
        return None

    @staticmethod
    def kept(steps: Sequence[Step], base: int, first: int) -> int:
        """Find the statement a setting is counted from: itself, or the end of the loop it is in.

        Args:
            steps: A function's steps.
            base: The place the name is set at.
            first: The place of the first step that reads it.

        Returns:
            The place of the last statement of the outermost loop that holds the setting and ends before the read:
            what a loop sets for the code after it cannot be set after it. The setting's own place when no such
            loop is.
        """
        ends = [steps[at].turns or 0 for at in range(base)]
        around = [end for end in ends if base <= end < first]
        return max([*around, base])

    @staticmethod
    def holder(steps: Sequence[Step], base: int, first: int) -> int:
        """Find the statement a first read is counted at: itself, or the loop that holds it.

        Args:
            steps: A function's steps.
            base: The place the name is set at.
            first: The place of the first step that reads it.

        Returns:
            The place of the outermost loop that begins after the setting and holds the read: a loop runs its block
            again, so a value set above it cannot be set inside it. The read's own place when no such loop is.
        """
        after = base + 1
        loops = [at for at in range(after, first) if (steps[at].turns or 0) >= first]
        return [*loops, first][0]

    @staticmethod
    def passed(steps: Sequence[Step], base: int, first: int) -> bool:
        """Say whether an early exit stands whole between where a name is set and where it is first read.

        Args:
            steps: A function's steps.
            base: The place the name is set at.
            first: The place it is first read at.

        Returns:
            Whether a step between the two is an early exit whose block ends before the first read.
        """
        after = base + 1
        ends = [step.exit.until for step in steps[after:first] if step.exit is not None]
        whole = [until < first for until in ends]
        return any(whole)

    @staticmethod
    def place(function: Function) -> Place:
        """Count one function.

        Args:
            function: The function.

        Returns:
            Its first-use distance, the names it sets above an early exit that are first read after it, its
            statements and its early exits.
        """
        steps = function.steps
        counted = [step.counted for step in steps]
        before = [0, *itertools.accumulate(counted)]
        distance = late = 0
        settings = [(at, at + 1, name) for at, step in enumerate(steps) for name in sorted(step.sets)
                    if step.exit is None or not step.exit.binds]
        for base, after, name in settings:
            read = Order.first(steps, name, after)
            if read is None:
                continue
            first, start = Order.holder(steps, base, read), Order.kept(steps, base, read)
            distance += before[first] - before[start + 1]
            late += Order.passed(steps, start, first)
        exits = [step for step in steps if step.exit is not None]
        return Place(function.path, function.name, function.line, distance, late, sum(counted), len(exits))

    @staticmethod
    def copies(functions: Sequence[Function]) -> Counter[str]:
        """Count the early exits written out again in one language's functions.

        Args:
            functions: The functions, in the order of their files.

        Returns:
            The copies in each file: every early exit, but a narrowing alone, whose text an earlier one has.
        """
        seen: set[str] = set()
        found: Counter[str] = Counter()
        exits = [(function.path, step.exit) for function in functions for step in function.steps
                 if step.exit is not None and not step.exit.narrowing]
        for path, each in exits:
            found[path] += each.text in seen
            seen.add(each.text)
        return found

    @staticmethod
    def shares(functions: Sequence[Function]) -> dict[Number, Counter[str]]:
        """Count one language's functions, file by file.

        Args:
            functions: The functions, in the order of their files.

        Returns:
            Each number's share in each file.
        """
        found: dict[Number, Counter[str]] = {number: Counter() for number in Number}
        for function in functions:
            place = Order.place(function)
            found[Number.FIRST_USE_DISTANCE][place.path] += place.distance
            found[Number.WORK_BEFORE_EXIT][place.path] += place.late
            found[Number.FUNCTIONS][place.path] += 1
            found[Number.STATEMENTS][place.path] += place.statements
            found[Number.EXITS][place.path] += place.exits
        found[Number.REPEATED_EXITS] = Order.copies(functions)
        return found


class Reader(ABC):
    """One language's reader of the functions a tree's files hold: `READERS` keeps one for each language."""
    language: ClassVar[Language]

    def paths(self, tree: Tree) -> list[str]:
        """Find the language's files.

        Args:
            tree: The tree read.

        Returns:
            The paths read as the language: by their suffix, or a script's as the settings say.
        """
        return [path for path in tree.paths if tree.language(path) is self.language]

    @abstractmethod
    def functions(self, tree: Tree) -> Iterator[Function]:
        """Read each function of the language's files.

        Args:
            tree: The tree read.

        Returns:
            Each function with its steps, in the order of the files.
        """


class PythonSteps:
    """One Python function's steps, read from its syntax (`ast`). A name is set by an assignment's target (an
    augmented one too), a `for`'s target, `with … as`, `:=`, `except … as` and what a `case` captures; it is read
    wherever it is loaded, but in a lambda or a comprehension that binds the name for itself."""

    def __init__(self, body: Sequence[ast.stmt]) -> None:
        """Read a function's body.

        Args:
            body: Its statements.
        """
        self.steps: list[Step] = []
        told = [node for statement in body for node in ast.walk(statement) if type(node) in (ast.Global, ast.Nonlocal)]
        names = {name for node in told for name in node.names}
        #: The names that are no local's: another scope's by the function's own word, and the one thrown away.
        self.outer = frozenset(names) | {READING_ORDER.discarded}
        self.block(body)

    def block(self, statements: Sequence[ast.stmt]) -> None:
        """Read the statements of one block, in order.

        Args:
            statements: The statements.
        """
        for node in statements:
            self.statement(node)

    def statement(self, node: ast.stmt) -> None:
        """Read one statement, and the statements of its blocks after it.

        Args:
            node: The statement. A function or a class is none of this function's: it is not read here.
        """
        match node:
            case ast.FunctionDef() | ast.AsyncFunctionDef() | ast.ClassDef():
                return
            case ast.If(test=test, body=body, orelse=orelse):
                self.branched(node, test, body, orelse)
            case ast.For(target=target, iter=source, body=body, orelse=orelse) | ast.AsyncFor(
                    target=target, iter=source, body=body, orelse=orelse):
                self.looped([target, source], body, orelse)
            case ast.While(test=test, body=body, orelse=orelse):
                self.looped([test], body, orelse)
            case ast.With(items=items, body=body) | ast.AsyncWith(items=items, body=body):
                self.put(items, True, None)
                self.block(body)
            case ast.Try(body=body, handlers=handlers, orelse=orelse, finalbody=finalbody) | ast.TryStar(
                    body=body, handlers=handlers, orelse=orelse, finalbody=finalbody):
                self.tried(body, handlers, orelse, finalbody)
            case ast.Match(subject=subject, cases=cases):
                self.matched(subject, cases)
            case _:
                self.put(self.said(node), True, None)

    def branched(self, node: ast.If, test: ast.expr, body: Sequence[ast.stmt], orelse: Sequence[ast.stmt]) -> None:
        """Read an `if`, and make it an early exit where it is one.

        Args:
            node: The statement.
            test: Its condition.
            body: Its block.
            orelse: What follows its `else`, or its `elif`.
        """
        at = self.put([test], True, None)
        self.block(body)
        leaves = type(body[-1]) in (ast.Return, ast.Raise)
        if leaves and not orelse:
            until = len(self.steps) - 1
            found = Exit(until, ast.dump(node), self.narrowing(node), False)
            self.steps[at] = self.steps[at]._replace(exit=found)
        self.block(orelse)

    def looped(self, header: Sequence[ast.AST], body: Sequence[ast.stmt], orelse: Sequence[ast.stmt]) -> None:
        """Read a loop: its header as one statement, then its block, which it runs again, and what follows its
        `else`.

        Args:
            header: The syntax of its header.
            body: Its block.
            orelse: What follows its `else`.
        """
        at = self.put(header, True, None)
        self.block(body)
        last = len(self.steps) - 1
        self.steps[at] = self.steps[at]._replace(turns=last)
        self.block(orelse)

    def tried(self, body: Sequence[ast.stmt], handlers: Sequence[ast.ExceptHandler], orelse: Sequence[ast.stmt],
              finalbody: Sequence[ast.stmt]) -> None:
        """Read a `try`: one statement, its block, each handler as a clause that binds its name, and the rest.

        Args:
            body: Its block.
            handlers: Its `except` clauses.
            orelse: What follows its `else`.
            finalbody: What follows its `finally`.
        """
        self.put([], True, None)
        self.block(body)
        for handler in handlers:
            caught = [] if handler.type is None else [handler.type]
            self.put(caught, False, handler.name)
            self.block(handler.body)
        self.block(orelse)
        self.block(finalbody)

    def matched(self, subject: ast.expr, cases: Sequence[ast.match_case]) -> None:
        """Read a `match`: its subject as one statement, and each `case` as a clause that binds what it captures.

        Args:
            subject: What is matched.
            cases: Its cases.
        """
        self.put([subject], True, None)
        for case in cases:
            guard = [] if case.guard is None else [case.guard]
            self.put([case.pattern, *guard], False, None)
            self.block(case.body)

    def said(self, node: ast.stmt) -> list[ast.AST]:
        """Say which of a simple statement's syntax reads and sets names.

        Args:
            node: The statement.

        Returns:
            The statement; nothing for one that sets no value (`count: int`), or only mentions a name (`text`,
            `_ = text`).
        """
        match node:
            case ast.AnnAssign(value=None):
                return []
            case ast.Expr(value=value) if self.mentions(value):
                return []
            case ast.Assign(targets=[ast.Name(id=name)], value=value) if (
                    name == READING_ORDER.discarded and self.mentions(value)):
                return []
            case _:
                return [node]

    @staticmethod
    def mentions(value: ast.expr) -> bool:
        """Say whether an expression only mentions names.

        Args:
            value: The expression.

        Returns:
            Whether it is one name, or names in a tuple.
        """
        match value:
            case ast.Name():
                return True
            case ast.Tuple(elts=held):
                names = [type(each) is ast.Name for each in held]
                return all(names)
            case _:
                return False

    def put(self, parts: Sequence[ast.AST], counted: bool, bound: str | None) -> int:
        """Add a step.

        Args:
            parts: The syntax the step reads and sets names in: a statement, or a compound statement's header.
            counted: Whether it is a statement.
            bound: The name its clause binds besides (`except … as name`); None for none.

        Returns:
            Its place among the function's steps.
        """
        found = list(self.named(parts))
        reads = {name for name, stored in found if not stored}
        stored = {name for name, stored in found if stored} | {bound or READING_ORDER.discarded}
        sets = frozenset(stored) - self.outer
        self.steps.append(Step(frozenset(reads), sets, counted, None, None))
        return len(self.steps) - 1

    def named(self, parts: Sequence[ast.AST]) -> Iterator[tuple[str, bool]]:
        """Read the names some syntax reads and sets as the function's own.

        Args:
            parts: The syntax.

        Returns:
            Each name, and whether it is set there. A name a lambda or a comprehension binds for itself is neither.
        """
        nothing: frozenset[str] = frozenset()
        waiting = [(part, nothing) for part in parts]
        while waiting:
            node, hidden = waiting.pop()
            match node:
                case ast.Name(id=name, ctx=ast.Load()) if name not in hidden:
                    yield name, False
                case ast.Name(id=name, ctx=ast.Store()) if name not in hidden:
                    yield name, True
                case ast.MatchAs(name=str(name)) | ast.MatchStar(name=str(name)) | ast.MatchMapping(rest=str(name)):
                    yield name, True
                case ast.Lambda() | ast.ListComp() | ast.SetComp() | ast.DictComp() | ast.GeneratorExp():
                    hidden = hidden | self.own(node)
                case _:
                    pass
            waiting += [(child, hidden) for child in ast.iter_child_nodes(node)]

    @staticmethod
    def own(node: ast.AST) -> frozenset[str]:
        """Name what a lambda or a comprehension binds for itself.

        Args:
            node: The lambda or the comprehension.

        Returns:
            A lambda's parameters; a comprehension's loop targets.
        """
        match node:
            case ast.Lambda(args=args):
                taken = [*args.posonlyargs, *args.args, *args.kwonlyargs, args.vararg, args.kwarg]
                names = [each.arg for each in taken if each is not None]
            case ast.ListComp(generators=loops) | ast.SetComp(generators=loops) | ast.DictComp(
                    generators=loops) | ast.GeneratorExp(generators=loops):
                targets = [each for loop in loops for each in ast.walk(loop.target)]
                names = [each.id for each in targets if type(each) is ast.Name]
            case _:
                names = []
        return frozenset(names)

    @staticmethod
    def narrowing(node: ast.If) -> bool:
        """Say whether an early exit is a narrowing alone.

        Args:
            node: The exit.

        Returns:
            Whether it only asks whether one name is absent (`if order is None:`, `if not order:`) and its block
            only leaves: `return`, or `return None`.
        """
        match node.test:
            case ast.Compare(left=asked, ops=[ast.Is()], comparators=[ast.Constant(value=None)]):
                pass
            case ast.UnaryOp(op=ast.Not(), operand=asked):
                pass
            case _:
                return False
        match node.body:
            case [ast.Return(value=None)] | [ast.Return(value=ast.Constant(value=None))]:
                return PythonSteps.chain(asked)
            case _:
                return False

    @staticmethod
    def chain(node: ast.expr) -> bool:
        """Say whether an expression is one name.

        Args:
            node: The expression.

        Returns:
            Whether it is a name, or names joined by `.` (`session.user`).
        """
        while type(node) is ast.Attribute:
            node = node.value
        return type(node) is ast.Name


class PythonOrder(Reader):
    """Python's functions: each `def` and `async def`, at any depth; a file that does not parse is not read."""
    language: ClassVar[Language] = Language.PYTHON

    def functions(self, tree: Tree) -> Iterator[Function]:
        """Read each function of the language's files.

        Args:
            tree: The tree read.

        Returns:
            Each function of each file that parses.
        """
        for path in self.paths(tree):
            if path in tree.trees:
                yield from self.within(path, tree.trees[path], ())

    def within(self, path: str, node: ast.AST, owner: tuple[str, ...]) -> Iterator[Function]:
        """Find the functions written in a piece of syntax, at any depth.

        Args:
            path: The file.
            node: The syntax: a module, a class, a function, or a statement that holds a block.
            owner: The names of the classes and functions it is in, the outermost first.

        Returns:
            Each function, named with what it is in.
        """
        for child in ast.iter_child_nodes(node):
            match child:
                case ast.FunctionDef(name=name, body=body) | ast.AsyncFunctionDef(name=name, body=body):
                    named = (*owner, name)
                    steps = PythonSteps(body).steps
                    yield Function(path, ".".join(named), child.lineno, tuple(steps))
                    yield from self.within(path, child, named)
                case ast.ClassDef(name=name):
                    yield from self.within(path, child, (*owner, name))
                case ast.stmt() | ast.excepthandler() | ast.match_case():
                    yield from self.within(path, child, owner)
                case _:
                    pass


class TokenSteps(ABC):
    """One TypeScript or Swift file read by its tokens (`TS_TOKEN`), with no parser: what the readers of the two
    share. A function is found by its language's reader (`begins`), and its body is read statement by statement:
    a statement ends at a `;`, or at a line's end outside every bracket unless a mark that takes something on its
    other side ends that line or begins the next. A compound statement is its header, then the statements of its
    blocks. A name is read where it stands, but a member's name (after `.`) and a label (`key:`); a statement
    reads the names of every function written inside it, which is a function of its own besides."""
    language: ClassVar[Language]
    #: The words that declare a name, and those that stand for no value.
    declares: ClassVar[frozenset[str]]
    absent: ClassVar[frozenset[str]]
    #: The words a block follows with nothing between; of them, the loop whose condition follows its block.
    blocks: ClassVar[frozenset[str]]
    repeats: ClassVar[str]

    def __init__(self, path: str, text: str) -> None:
        """Take a file.

        Args:
            path: Its path.
            text: Its text.
        """
        self.path, self.original = path, text
        #: Each token's line, kind and text, its layout left out; and where each starts in the code read.
        self.raw: list[tuple[int, TsToken, str]] = []
        self.starts: list[int] = []
        row = 1
        for found in TS_TOKEN.finditer(self.code(text)):
            kind = TsToken(found.lastgroup)
            if kind not in TS_LAYOUT:
                self.raw.append((row, kind, found.group()))
                self.starts.append(found.start())
            row += found.group().count("\n")
        self.closes = dict(TokenDefaults.closes(self.raw))
        self.opens = {close: opened for opened, close in self.closes.items()}
        self.inside = self.enclosing()
        self.types, self.skipped = self.bodies()
        self.found: list[Function] = []
        self.steps: list[Step] = []
        #: Each step's own tokens: where they start, and the place after them.
        self.spans: list[tuple[int, int]] = []

    def read(self) -> list[Function]:
        """Read the file.

        Returns:
            Each function it holds, one written inside another before it.
        """
        self.search(0, len(self.raw))
        return self.found

    @abstractmethod
    def code(self, text: str) -> str:
        """Make a file's text ready to be read as tokens.

        Args:
            text: The file's text.

        Returns:
            The code the tokens are read from, each character where it was.
        """

    @abstractmethod
    def bodies(self) -> tuple[frozenset[int], frozenset[int]]:
        """Find the braces that open no function's body.

        Returns:
            Those that open a type's body, whose functions are read; and those that open a body with no code,
            which is stepped over.
        """

    @abstractmethod
    def begins(self, at: int, stop: int) -> tuple[int, str] | None:
        """Find the function that begins at a token.

        Args:
            at: The token's place.
            stop: The place after the tokens searched.

        Returns:
            The place of the brace that opens its body, and its name; None when no function with a block begins
            there.
        """

    @abstractmethod
    def other(self, at: int, stop: int) -> int | None:
        """Read a statement only this language has, or what is declared among statements and is none of them.

        Args:
            at: The place of the statement's first token.
            stop: The place after its block's last token.

        Returns:
            The place after it; None when the statement is none of those.
        """

    @abstractmethod
    def label(self, at: int) -> bool:
        """Say whether a name is a label: a key before `:`, which reads nothing.

        Args:
            at: The name's place.

        Returns:
            Whether it is one.
        """

    @abstractmethod
    def header(self, head: int, stop: int) -> int:
        """Find where a compound statement's header ends.

        Args:
            head: The place after the statement's word.
            stop: The place after its block's last token.

        Returns:
            The place of the first token of its block.
        """

    @abstractmethod
    def binds(self, at: int, stop: int) -> list[int]:
        """Find the names a compound statement's header gives a value.

        Args:
            at: The place of the statement's word.
            stop: The place after its header.

        Returns:
            The place of each name.
        """

    @abstractmethod
    def declared(self, after: int, stop: int) -> list[int]:
        """Find the names a declaration declares.

        Args:
            after: The place after the declaring word.
            stop: The place after the statement or the header it is in.

        Returns:
            The place of each name: the one name, or each name a pattern takes apart.
        """

    @abstractmethod
    def asks(self, at: int, stop: int) -> bool:
        """Say whether an early exit's condition only asks whether one name is absent.

        Args:
            at: The place of the exit's word.
            stop: The place after its header.

        Returns:
            Whether it does.
        """

    @abstractmethod
    def text(self, at: int, opened: int, after: int) -> str:
        """Write an early exit's text: its tokens as written, comments and layout gone.

        Args:
            at: The place of the exit's word.
            opened: The place of its block's first token.
            after: The place after its block.

        Returns:
            The text, the same for two copies of one check however each is laid out.
        """

    def filled(self, at: int) -> Iterator[str]:
        """Read the names of the code a string fills in.

        Args:
            at: The string's place.

        Returns:
            Nothing: a language whose strings hold code that is not handed to the reader apart says which.
        """
        return iter(())

    def enters(self, opened: int) -> int:
        """Find a function's first statement.

        Args:
            opened: The place of the brace that opens its body.

        Returns:
            The place after the brace: a language that writes a function's parameters inside its braces says
            where they end.
        """
        return opened + 1

    def shorthand(self, at: int) -> bool:
        """Say whether a name that is bound there is read there too, by the language's own short form.

        Args:
            at: The name's place.

        Returns:
            False: a language that has such a form says which.
        """
        return False

    def word(self, at: int) -> str | None:
        """Read the name at a place.

        Args:
            at: The place.

        Returns:
            The name; None for a mark, a string, a number or nothing.
        """
        if not 0 <= at < len(self.raw):
            return None
        _, kind, text = self.raw[at]
        return text if kind is TsToken.NAME else None

    def mark(self, at: int) -> str:
        """Read the mark at a place.

        Args:
            at: The place.

        Returns:
            The mark; empty for a name, a string, a number or nothing.
        """
        inside = 0 <= at < len(self.raw)
        return self.raw[at][2] if inside and self.raw[at][1] is TsToken.OP else ""

    def member(self, at: int) -> bool:
        """Say whether a token is a member's name.

        Args:
            at: Its place.

        Returns:
            Whether it follows a `.` or a `?.`.
        """
        before = at - 1
        return self.mark(before) in READING_ORDER.member_after

    def past(self, at: int) -> int:
        """Step over a token.

        Args:
            at: Its place.

        Returns:
            The place after it, or after the bracket that closes the one it opens.
        """
        close = self.closes.get(at, at)
        return close + 1

    def find(self, at: int, stop: int, text: str) -> int:
        """Find a token among some, outside every bracket they hold.

        Args:
            at: The place to look from.
            stop: The place after the tokens.
            text: The token's text.

        Returns:
            Its place; `stop` when it is not there.
        """
        while at < stop and self.raw[at][2] != text:
            at = min(self.past(at), stop)
        return at

    def enclosing(self) -> list[str]:
        """Say what bracket each token stands in.

        Returns:
            For each token, the mark that opens the innermost bracket around it; empty outside every bracket.
        """
        held: list[str] = []
        around = [""]
        for at, (_, _, text) in enumerate(self.raw):
            if at in self.opens:
                around.pop()
            held.append(around[-1])
            if at in self.closes:
                around.append(text)
        return held

    def breaks(self, at: int) -> bool:
        """Say whether a line ends before a token.

        Args:
            at: The token's place, after the file's first.

        Returns:
            Whether the token before it ends on an earlier line.
        """
        before = at - 1
        row, _, text = self.raw[before]
        return self.raw[at][0] > row + text.count("\n")

    def carries(self, at: int) -> bool:
        """Say whether the token that begins a line carries on the statement the line before left open.

        Args:
            at: The token's place.

        Returns:
            Whether a mark that takes something after it ended the line before, or one that takes something before
            it, or a `{`, begins this one.
        """
        before = at - 1
        ended, begins = self.mark(before), self.mark(at)
        left_open = ended in STRUCTURE.carries_on and ended not in READING_ORDER.ends_a_line
        return left_open or begins in STRUCTURE.carries_on or begins == "{"

    def ends(self, at: int, stop: int) -> int:
        """Find where the statement that starts at a token ends.

        Args:
            at: The place of its first token.
            stop: The place after its block's last token.

        Returns:
            The place of the `;` that ends it, or of the token that begins the next statement.
        """
        after = min(self.past(at), stop)
        while after < stop and self.mark(after) != TYPESCRIPT.statement_end:
            if self.breaks(after) and not self.carries(after):
                break
            after = min(self.past(after), stop)
        return after

    def chain(self, start: int, stop: int) -> bool:
        """Say whether some tokens are one name: words joined by a member's mark (`session.user`).

        Args:
            start: The place of the first.
            stop: The place after the last.

        Returns:
            Whether they are.
        """
        second = start + 1
        words = [self.word(at) is not None for at in range(start, stop, 2)]
        joined = [self.mark(at) in READING_ORDER.member_after for at in range(second, stop, 2)]
        return stop > start and (stop - start) % 2 == 1 and all(words) and all(joined)

    def read_at(self, at: int) -> bool:
        """Say whether a token is a name read.

        Args:
            at: Its place.

        Returns:
            Whether it is a name that is no member's and no label.
        """
        return self.word(at) is not None and not self.member(at) and not self.label(at)

    def reads(self, start: int, stop: int, skipped: Collection[int]) -> frozenset[str]:
        """Read the names some tokens read.

        Args:
            start: The place of the first.
            stop: The place after the last.
            skipped: The places of the names that are given a value there, and not read.

        Returns:
            Each name read, those in the code a string fills in among them.
        """
        places = [at for at in range(start, stop) if at not in skipped and self.read_at(at)]
        names = {self.raw[at][2] for at in places}
        for at in range(start, stop):
            names.update(self.filled(at))
        return frozenset(names)

    def put(self, start: int, stop: int, declared: Sequence[int], counted: bool) -> int:
        """Add a step, and read each function written among its tokens as a function of its own.

        Args:
            start: The place of the step's first token.
            stop: The place after its last.
            declared: The places of the names it gives a value.
            counted: Whether it is a statement.

        Returns:
            Its place among the function's steps.
        """
        self.search(start, stop)
        names = {self.raw[at][2] for at in declared}
        only_set = [at for at in declared if not self.shorthand(at)]
        sets = frozenset(names) - {READING_ORDER.discarded}
        self.steps.append(Step(self.reads(start, stop, only_set), sets, counted, None, None))
        self.spans.append((start, stop))
        return len(self.steps) - 1

    def valued(self, after: int, end: int) -> bool:
        """Say whether a declaration gives what it declares a value.

        Args:
            after: The place after the declaring word.
            end: The place after the statement.

        Returns:
            Whether an `=` stands in it, outside every bracket.
        """
        return self.find(after, end, STRUCTURE.assignment) < end

    def given(self, at: int, end: int) -> list[int]:
        """Find the names a statement gives a value.

        Args:
            at: The place of its first token.
            end: The place after it.

        Returns:
            The places of the names it declares with a value, or of the one name it assigns.
        """
        after = at + 1
        if self.word(at) in self.declares:
            return self.declared(after, end) if self.valued(after, end) else []
        assigned = self.word(at) is not None and self.mark(after) in READING_ORDER.assigns
        return [at] if assigned else []

    def mentions(self, at: int, end: int) -> bool:
        """Say whether a statement only mentions a name.

        Args:
            at: The place of its first token.
            end: The place after it.

        Returns:
            Whether it is one name (`text`), or one name thrown away (`_ = text`).
        """
        last, second = end - 1, at + 1
        thrown = self.word(at) == READING_ORDER.discarded and self.mark(second) == STRUCTURE.assignment
        return self.word(last) is not None and (end - at == 1 or (end - at == 3 and thrown))

    def simple(self, at: int, stop: int) -> int:
        """Read a statement that holds no block of the function's own.

        Args:
            at: The place of its first token.
            stop: The place after its block's last token.

        Returns:
            The place after it.
        """
        end = self.ends(at, stop)
        given = self.given(at, end)
        place = self.put(at, end, given, True)
        only_declares = self.word(at) in self.declares and not given
        if only_declares or self.mentions(at, end):
            self.steps[place] = self.steps[place]._replace(reads=frozenset())
        return end + (self.mark(end) == TYPESCRIPT.statement_end)

    def block(self, start: int, stop: int) -> int | None:
        """Read the statements of one block, in order.

        Args:
            start: The place of its first token.
            stop: The place after its last.

        Returns:
            The place, among the function's steps, of the block's last statement; None for a block with none.
        """
        at, last = start, None
        while at < stop:
            made, following = len(self.steps), at + 1
            after = self.statement(at, stop)
            last = made if len(self.steps) > made else last
            at = max(after, following)
        return last

    def body(self, at: int, stop: int) -> tuple[int, int | None]:
        """Read what a compound statement holds: a block in braces, or one statement.

        Args:
            at: The place of its first token.
            stop: The place after the last token of the block the compound statement is in.

        Returns:
            The place after it; and the place, among the function's steps, of its last statement, or None.
        """
        close = self.closes.get(at)
        if self.mark(at) == "{" and close is not None:
            inner = at + 1
            return close + 1, self.block(inner, close)
        made = len(self.steps)
        after = self.statement(at, stop)
        return after, made if len(self.steps) > made else None

    def statement(self, at: int, stop: int) -> int:
        """Read the statement that starts at a token, and the statements of its blocks after it.

        Args:
            at: The place of its first token.
            stop: The place after its block's last token.

        Returns:
            The place after it.
        """
        word = self.word(at)
        if self.mark(at) == TYPESCRIPT.statement_end:
            return at + 1
        if self.mark(at) == "{" and at in self.closes:
            return self.body(at, stop)[0]
        if word == "if":
            return self.branch(at, stop)
        if word in READING_ORDER.loops:
            return self.loop(at, stop)
        if word == "switch":
            return self.chosen(at, stop)
        if word in self.blocks:
            return self.blocked(at, stop)
        other = self.other(at, stop)
        return self.simple(at, stop) if other is None else other

    def branch(self, at: int, stop: int) -> int:
        """Read an `if`, its block and what follows its `else`; and make it an early exit where it is one.

        Args:
            at: The place of its word.
            stop: The place after its block's last token.

        Returns:
            The place after it.
        """
        head = at + 1
        opened = self.header(head, stop)
        place = self.put(head, opened, self.binds(at, opened), True)
        after, last = self.body(opened, stop)
        if self.word(after) == "else":
            following = after + 1
            another = self.word(following) == "if"
            return self.statement(following, stop) if another else self.body(following, stop)[0]
        if last is not None and self.word(self.spans[last][0]) in READING_ORDER.leaves:
            self.leave(place, at, opened, after, False)
        return after

    def leave(self, place: int, at: int, opened: int, after: int, binds: bool) -> None:
        """Make a step an early exit.

        Args:
            place: The step's place among the function's steps.
            at: The place of the exit's word.
            opened: The place of its block's first token.
            after: The place after its block.
            binds: Whether what it sets is the check's own, and is not counted.
        """
        until = len(self.steps) - 1
        start, end = self.spans[until]
        value = start + 1
        nothing = end - start == 2 and self.word(value) in self.absent and self.word(start) in READING_ORDER.leaves
        bare = end - start == 1 and self.word(start) in READING_ORDER.bare
        only_leaves = until == place + 1 and (bare or nothing)
        narrowing = only_leaves and self.asks(at, self.spans[place][1])
        found = Exit(until, self.text(at, opened, after), narrowing, binds)
        self.steps[place] = self.steps[place]._replace(exit=found)

    def loop(self, at: int, stop: int) -> int:
        """Read a loop whose condition stands before its block.

        Args:
            at: The place of its word.
            stop: The place after its block's last token.

        Returns:
            The place after it.
        """
        head = at + 1
        opened = self.header(head, stop)
        place = self.put(head, opened, self.binds(at, opened), True)
        after = self.body(opened, stop)[0]
        last = len(self.steps) - 1
        self.steps[place] = self.steps[place]._replace(turns=last)
        return after

    def chosen(self, at: int, stop: int) -> int:
        """Read a `switch`: its subject as one statement, each label as a clause, and the statements between.

        Args:
            at: The place of its word.
            stop: The place after its block's last token.

        Returns:
            The place after it.
        """
        head = at + 1
        opened = self.header(head, stop)
        close = self.closes.get(opened)
        if self.mark(opened) != "{" or close is None:
            return self.simple(at, stop)
        self.put(head, opened, [], True)
        inner = opened + 1
        self.cases(inner, close)
        return close + 1

    def cases(self, start: int, stop: int) -> None:
        """Read what a `switch` holds.

        Args:
            start: The place of its body's first token.
            stop: The place after its last.
        """
        at = start
        while at < stop:
            head = at + 1
            if self.word(at) not in READING_ORDER.labels:
                at = max(self.statement(at, stop), head)
                continue
            colon = self.find(at, stop, ":")
            self.put(head, colon, self.binds(at, colon), False)
            at = colon + 1

    def blocked(self, at: int, stop: int) -> int:
        """Read a statement whose word a block follows with nothing between, and the clauses after the block.

        Args:
            at: The place of its word.
            stop: The place after its block's last token.

        Returns:
            The place after it.
        """
        place = self.put(at, at, [], True)
        opened = at + 1
        after = self.body(opened, stop)[0]
        if self.word(at) != self.repeats:
            return self.handled(after, stop)
        last = len(self.steps) - 1
        self.steps[place] = self.steps[place]._replace(turns=last)
        if self.word(after) != "while":
            return after
        head = after + 1
        end = self.ends(after, stop)
        self.put(head, end, [], False)
        return end + (self.mark(end) == TYPESCRIPT.statement_end)

    def handled(self, after: int, stop: int) -> int:
        """Read the clauses that follow a block: each handler of an error, binding its name, and what runs at last.

        Args:
            after: The place after the block.
            stop: The place after the last token of the block the statement is in.

        Returns:
            The place after the last clause.
        """
        while self.word(after) in READING_ORDER.handlers:
            head = after + 1
            opened = self.header(head, stop)
            self.put(head, opened, self.binds(after, opened), False)
            after = self.body(opened, stop)[0]
        return after

    def search(self, start: int, stop: int) -> None:
        """Find each function that begins among some tokens, and read it.

        Args:
            start: The place of the first.
            stop: The place after the last.
        """
        at = start
        while at < stop:
            begun = None if at in self.skipped else self.begins(at, stop)
            if begun is None:
                at = self.past(at) if at in self.skipped else at + 1
                continue
            opened, name = begun
            self.function(opened, name, self.raw[at][0])
            at = self.past(opened)

    def function(self, opened: int, name: str, line: int) -> None:
        """Read a function's body as a function of its own.

        Args:
            opened: The place of the brace that opens its body.
            name: Its name.
            line: Its line.
        """
        held, kept = self.steps, self.spans
        self.steps, self.spans = [], []
        self.block(self.enters(opened), self.closes[opened])
        self.found.append(Function(self.path, name, line, tuple(self.steps)))
        self.steps, self.spans = held, kept


class TypeScriptSteps(TokenSteps):
    """One TypeScript file (`.ts`, `.tsx`). A function is a name, its parameters in brackets and a body (a `function`,
    a method), or an arrow function with a block. A name is set by `const`, `let` and `var` with a value (each name
    a pattern takes apart), and by an assignment to a name. Not read: more than one declaration in a statement
    (`let a = 1, b = 2` sets `a` alone), a name an inner function declares for itself (it is read as the outer one
    of the same name), and a statement split over lines where no bracket and no mark carries it."""
    language: ClassVar[Language] = Language.TYPESCRIPT
    declares: ClassVar[frozenset[str]] = TYPESCRIPT.declaring
    absent: ClassVar[frozenset[str]] = TYPESCRIPT.absent
    blocks: ClassVar[frozenset[str]] = TYPESCRIPT.blocks
    repeats: ClassVar[str] = TYPESCRIPT.repeats

    def code(self, text: str) -> str:
        """Make a file's text ready to be read as tokens.

        Args:
            text: The file's text.

        Returns:
            The text itself: `TS_TOKEN` steps over TypeScript's comments.
        """
        return text

    def bodies(self) -> tuple[frozenset[int], frozenset[int]]:
        """Find the braces that open no function's body.

        Returns:
            No type's body: a class's methods are found by their shape. And each `interface`'s body, which is
            stepped over.
        """
        stop = len(self.raw)
        named = [after for at, after in itertools.pairwise(range(stop))
                 if self.word(at) == TYPESCRIPT.bodiless and self.word(after) is not None]
        opened = [self.find(after, stop, "{") for after in named]
        skipped = [at for at in opened if at in self.closes]
        return frozenset(), frozenset(skipped)

    def label(self, at: int) -> bool:
        """Say whether a name is a label: a key before `:`, which reads nothing.

        Args:
            at: The name's place.

        Returns:
            Whether a `:` (or `?:`) follows it and it begins an item of an object or of a list of parameters.
        """
        before, after, second = at - 1, at + 1, at + 2
        optional = self.mark(after) == "?" and self.mark(second) == ":"
        begins = self.mark(before) in ("{", ",", "(") and self.inside[at] in ("{", "(")
        return begins and (self.mark(after) == ":" or optional)

    def header(self, head: int, stop: int) -> int:
        """Find where a compound statement's header ends.

        Args:
            head: The place after the statement's word.
            stop: The place after its block's last token.

        Returns:
            The place after the brackets that hold its condition; `head` for a statement with none.
        """
        opened = head + (self.word(head) == TYPESCRIPT.waits)
        bracketed = self.mark(opened) == "(" and opened in self.closes
        return min(self.past(opened), stop) if bracketed else head

    def binds(self, at: int, stop: int) -> list[int]:
        """Find the names a compound statement's header gives a value.

        Args:
            at: The place of the statement's word.
            stop: The place after its header.

        Returns:
            The places of the names a `for` declares in its brackets, or of the one name a `catch` is handed.
        """
        opened = self.find(at, stop, "(")
        inner, second = opened + 1, opened + 2
        if self.word(at) == "catch":
            return [inner] if self.word(inner) is not None and self.mark(second) == ")" else []
        if self.word(at) == "for" and self.word(inner) in self.declares:
            return self.declared(second, stop)
        return []

    def declared(self, after: int, stop: int) -> list[int]:
        """Find the names a declaration declares.

        Args:
            after: The place after the declaring word.
            stop: The place after the statement or the header it is in.

        Returns:
            The place of the one name, or of each name a pattern takes apart.
        """
        if self.mark(after) in ("[", "{") and after in self.closes:
            return self.taken(after)
        return [after] if self.word(after) is not None and after < stop else []

    def taken(self, opened: int) -> list[int]:
        """Find the names a pattern takes apart: `{ carrier, days: wait = 3, ...rest }`, `[first, second]`.

        Args:
            opened: The place of the bracket that opens the pattern.

        Returns:
            The place of each name it binds: no key before a `:`, and nothing of a default.
        """
        close, at = self.closes[opened], opened + 1
        found: list[int] = []
        while at < close:
            after = at + 1
            if self.mark(at) in ("[", "{") and at in self.closes:
                found += self.taken(at)
                at = self.past(at)
            elif self.mark(at) == STRUCTURE.assignment:
                at = self.find(at, close, ",")
            else:
                found += [at] if self.word(at) is not None and self.mark(after) != ":" else []
                at = after
        return found

    def asks(self, at: int, stop: int) -> bool:
        """Say whether an early exit's condition only asks whether one name is absent.

        Args:
            at: The place of the exit's word.
            stop: The place after its header.

        Returns:
            Whether it is `(name === null)`, `(name === undefined)`, either with `==`, or `(!name)`.
        """
        first, second, close, last, compared = at + 2, at + 3, stop - 1, stop - 2, stop - 3
        if self.mark(first) == "!":
            return self.chain(second, close)
        absent = self.word(last) in self.absent and self.mark(compared) in ("===", "==")
        return absent and self.chain(first, compared)

    def text(self, at: int, opened: int, after: int) -> str:
        """Write an early exit's text: its tokens as written, comments and layout gone.

        Args:
            at: The place of the exit's word.
            opened: The place of its block's first token.
            after: The place after its block.

        Returns:
            Its tokens, without the braces of its block and the `;` that end its statements: a copy written on one
            line with neither has the same text.
        """
        braces = [opened, self.closes.get(opened)] if self.mark(opened) == "{" else []
        kept = [self.raw[each][2] for each in range(at, after)
                if each not in braces and self.mark(each) != TYPESCRIPT.statement_end]
        return " ".join(kept)

    def begins(self, at: int, stop: int) -> tuple[int, str] | None:
        """Find the function that begins at a token: at its name, or at its `=>`.

        Args:
            at: The token's place.
            stop: The place after the tokens searched.

        Returns:
            The place of the brace that opens its body, and its name; None when no function with a block begins
            there.
        """
        after = at + 1
        if self.mark(at) == TYPESCRIPT.arrow:
            braced = self.mark(after) == "{" and after in self.closes
            return (after, self.assigned(at)) if braced else None
        word, before = self.word(at), at - 1
        named = word not in TYPESCRIPT.conditions and word != "async" and not self.member(at)
        headless = not named or self.word(before) in TYPESCRIPT.no_head_after
        opened = None if word is None or headless else self.parameters(after)
        if word is None or opened is None:
            return None
        following = self.past(opened)
        chosen = self.mark(following) == ":" and self.mark(before) in READING_ORDER.chooses
        body = self.returns(following)
        return None if body is None or body >= stop or chosen else (body, word)

    def parameters(self, after: int) -> int | None:
        """Find the bracket that opens a function's parameters, after its type parameters where it has them.

        Args:
            after: The place after the function's name.

        Returns:
            The bracket's place; None when none stands there.
        """
        at, furthest = after, after + READING_ORDER.reach
        depth = 1 if self.mark(at) == "<" else 0
        while depth and at < furthest and self.mark(at) not in ("{", "}", TYPESCRIPT.statement_end):
            at += 1
            depth += (self.mark(at) == "<") - (self.mark(at) == ">")
        at += self.mark(at) == ">"
        return at if self.mark(at) == "(" and at in self.closes else None

    def returns(self, at: int) -> int | None:
        """Find the brace that opens a function's body, after the type it returns where one is written.

        Args:
            at: The place after its parameters.

        Returns:
            The brace's place; None when what stands there is no body: a signature alone, or a call.
        """
        if self.mark(at) != ":":
            return at if self.mark(at) == "{" and at in self.closes else None
        at += 1
        while at < len(self.raw) and self.mark(at) not in (TYPESCRIPT.statement_end, "=", ",", ")", "}", "]"):
            braced = self.mark(at) == "{" and at in self.closes
            if braced and self.mark(self.past(at)) not in ("{", "|", "&", "[", ">"):
                return at
            at = self.past(at)
        return None

    def assigned(self, arrow: int) -> str:
        """Name an arrow function by what it is given to: `const send = (order) => {`, `send: (order) => {`.

        Args:
            arrow: The place of its `=>`.

        Returns:
            The name before the `=` or the `:` in front of its parameters; `=>` when there is none.
        """
        last, earliest = arrow - 1, arrow - READING_ORDER.reach
        furthest = max(earliest, 0)
        typed = [at for at, after in itertools.pairwise(range(furthest, arrow))
                 if self.mark(at) == ")" and self.mark(after) == ":"]
        before = typed[-1] if typed and self.mark(last) != ")" else last
        prior = self.opens.get(before, before) - 1
        prior -= self.word(prior) == "async"
        named = prior - 1
        given = self.mark(prior) in (STRUCTURE.assignment, ":")
        return self.word(named) or TYPESCRIPT.arrow if given else TYPESCRIPT.arrow

    def other(self, at: int, stop: int) -> int | None:
        """Read a function or a class declared among a function's statements: each is no statement of it.

        Args:
            at: The place of the statement's first token.
            stop: The place after its block's last token.

        Returns:
            The place after the declaration; None when the statement is none.
        """
        if self.word(at) in TYPESCRIPT.holding_methods:
            closed = min(self.past(self.find(at, stop, "{")), stop)
            self.search(at, closed)
            return closed
        after = at + 1
        words = (self.word(at), self.word(after)) if self.word(at) == "async" else (self.word(at),)
        if words[-1] not in TYPESCRIPT.functions:
            return None
        furthest = at + 4
        begun = [(each, self.begins(each, stop)) for each in range(at, min(furthest, stop))]
        heads = [(each, found) for each, found in begun if found is not None]
        for each, (opened, name) in heads[:1]:
            self.function(opened, name, self.raw[each][0])
        return self.past(heads[0][1][0]) if heads else None

    def mentions(self, at: int, end: int) -> bool:
        """Say whether a statement only mentions a name.

        Args:
            at: The place of its first token.
            end: The place after it.

        Returns:
            Whether it is one name, one thrown away (`_ = text`), or one after `void` (`void text`).
        """
        after = at + 1
        voided = end - at == 2 and self.word(at) == TYPESCRIPT.discards and self.word(after) is not None
        return voided or super().mentions(at, end)

    def filled(self, at: int) -> Iterator[str]:
        """Read the names of the code a template literal fills in (`${…}`).

        Args:
            at: The string's place.

        Returns:
            Each name that code reads.
        """
        _, kind, text = self.raw[at]
        template = kind is TsToken.STRING and text.startswith(TYPESCRIPT.template)
        opened = text.find(STRUCTURE.template_fill) if template else -1
        while opened != -1:
            start = opened + len(STRUCTURE.template_fill)
            yield from self.poured(text, start)
            opened = text.find(STRUCTURE.template_fill, start)

    @staticmethod
    def poured(text: str, start: int) -> Iterator[str]:
        """Read the names of the code that fills a template, from after one `${` to the `}` that closes it.

        Args:
            text: The template literal.
            start: The place of the code's first character.

        Returns:
            Each name that is no member's.
        """
        depth, before = 1, ""
        for found in TS_TOKEN.finditer(text, start):
            piece, kind = found.group(), TsToken(found.lastgroup)
            depth += (piece == "{") - (piece == "}")
            if depth == 0:
                return
            if kind is TsToken.NAME and before not in READING_ORDER.member_after:
                yield piece
            before = before if kind in TS_LAYOUT else piece


class SwiftSteps(TokenSteps):
    """One Swift file. A function is a brace that opens no type's body and no block of a statement: the body of a
    `func`, an `init`, a computed property or an accessor, and a closure. The file is read with its comments blanked
    and each string left as an empty one, the code it fills in (`\\(…)`) kept after it (`SwiftStrings`); an early
    exit's text is read from the file as written. A name is set by `let` and `var` with a value, by each `let` and
    `var` of a condition or a pattern, by a `for`'s pattern, and by an assignment to a name. What a `guard` binds
    is the check's own, and is not counted. Not read: more than one declaration in a statement, the `error` a `catch` binds
    with no pattern, a name a closure declares for itself (it is read as the outer one of the same name), and a
    statement split over lines where no bracket and no mark carries it."""
    language: ClassVar[Language] = Language.SWIFT
    declares: ClassVar[frozenset[str]] = SWIFT.storing
    absent: ClassVar[frozenset[str]] = SWIFT.absent
    blocks: ClassVar[frozenset[str]] = SWIFT.blocks
    repeats: ClassVar[str] = SWIFT.repeats

    def code(self, text: str) -> str:
        """Make a file's text ready to be read as tokens.

        Args:
            text: The file's text.

        Returns:
            The text as `SwiftStrings` leaves it, each character where it was.
        """
        return SwiftStrings(text).stripped()

    def bodies(self) -> tuple[frozenset[int], frozenset[int]]:
        """Find the braces that open no function's body.

        Returns:
            Each type's body, whose functions are read; and each `protocol`'s, which is stepped over.
        """
        stop = len(self.raw)
        named = [(at, after) for at, after in itertools.pairwise(range(stop)) if self.typed(at, after)]
        opened = [(self.word(at), self.find(after, stop, "{")) for at, after in named]
        types = [brace for word, brace in opened if brace in self.closes and word != SWIFT.bodiless]
        skipped = [brace for word, brace in opened if brace in self.closes and word == SWIFT.bodiless]
        return frozenset(types), frozenset(skipped)

    def typed(self, at: int, after: int) -> bool:
        """Say whether a type's declaration begins at a token.

        Args:
            at: The token's place.
            after: The place after it.

        Returns:
            Whether it is a word that declares a type, and the type's name follows: `class func` declares none.
        """
        name = self.word(after)
        named = name is not None and name not in SWIFT.functions and name not in SWIFT.storing
        return named and self.word(at) in SWIFT.types and not self.member(at)

    def label(self, at: int) -> bool:
        """Say whether a name is a label: the name an argument is written with, which reads nothing.

        Args:
            at: The name's place.

        Returns:
            Whether a `:` follows it and it begins an item of a call's brackets.
        """
        before, after = at - 1, at + 1
        return self.mark(after) == ":" and self.mark(before) in ("(", ",") and self.inside[at] == "("

    def header(self, head: int, stop: int) -> int:
        """Find where a compound statement's header ends.

        Args:
            head: The place after the statement's word.
            stop: The place after its block's last token.

        Returns:
            The place of the first `{` outside every bracket: Swift writes a closure there in brackets.
        """
        return self.find(head, stop, "{")

    def binds(self, at: int, stop: int) -> list[int]:
        """Find the names a compound statement's header gives a value.

        Args:
            at: The place of the statement's word.
            stop: The place after its header.

        Returns:
            The places of the names of a `for`'s pattern; in any other header, of what its `let` and `var` bind.
        """
        head = at + 1
        if self.word(at) != "for":
            return self.lets(head, stop)
        end = self.find(head, stop, SWIFT.pattern_end)
        apart = (*SWIFT.storing, SWIFT.case_word, "try", "await")
        return [each for each in range(head, end) if self.read_at(each) and self.word(each) not in apart]

    def lets(self, start: int, stop: int) -> list[int]:
        """Find the names the `let` and `var` of a condition or a pattern bind.

        Args:
            start: The place of its first token.
            stop: The place after its last.

        Returns:
            The place of each name; none of a closure written there.
        """
        found: list[int] = []
        at = start
        while at < stop:
            after = at + 1
            if self.mark(at) == "{":
                at = self.past(at)
                continue
            found += self.declared(after, stop) if self.word(at) in SWIFT.storing and not self.member(at) else []
            at = after
        return found

    def declared(self, after: int, stop: int) -> list[int]:
        """Find the names a declaration declares.

        Args:
            after: The place after the declaring word.
            stop: The place after the statement or the header it is in.

        Returns:
            The place of the one name, of each name of a tuple, or of each name a case's pattern binds
            (`let .sent(order, stamp)`).
        """
        cased = self.mark(after) == "."
        at = after + 2 if cased else after
        if self.mark(at) == "(" and at in self.closes:
            return [each for each in range(at, self.closes[at]) if self.read_at(each)]
        return [at] if self.word(at) is not None and at < stop and not cased else []

    def enters(self, opened: int) -> int:
        """Find a function's first statement.

        Args:
            opened: The place of the brace that opens its body.

        Returns:
            The place after the `in` that ends a closure's parameters (`{ order, stamp in`), where its first line
            has one; else the place after the brace.
        """
        start = opened + 1
        end = self.ends(start, self.closes[opened])
        signed = self.find(start, end, SWIFT.pattern_end)
        return start if signed == end or self.word(start) in READING_ORDER.loops else signed + 1

    def shorthand(self, at: int) -> bool:
        """Say whether a name that is bound there is read there too.

        Args:
            at: The name's place.

        Returns:
            Whether nothing gives it a value where a condition binds it (`guard let order else`,
            `if let order {`): the name is then read to bind it.
        """
        after = at + 1
        ends = self.mark(after) in (",", "{") or self.word(after) == SWIFT.unless
        return ends and self.inside[at] != "("

    def asks(self, at: int, stop: int) -> bool:
        """Say whether an early exit's condition only asks whether one name is absent.

        Args:
            at: The place of the exit's word.
            stop: The place after its header.

        Returns:
            Whether it is `let name`, `let name = other.name`, or `name != nil` in a `guard` and `name == nil` in
            an `if`.
        """
        head = at + 1
        guard = self.word(at) == SWIFT.leaving
        if self.word(head) in SWIFT.storing:
            return guard and self.rebinds(head, stop)
        last, compared = stop - 1, stop - 2
        wanted = "!=" if guard else "=="
        absent = self.word(last) in self.absent and self.mark(compared) == wanted
        return absent and self.chain(head, compared)

    def rebinds(self, head: int, stop: int) -> bool:
        """Say whether a `guard`'s condition only binds one name to one name.

        Args:
            head: The place of its `let` or `var`.
            stop: The place after the condition.

        Returns:
            Whether it is `let name` or `let name = other.name`.
        """
        named, equals, value = head + 1, head + 2, head + 3
        again = self.mark(equals) == STRUCTURE.assignment and self.chain(value, stop)
        return self.word(named) is not None and (equals == stop or again)

    def text(self, at: int, opened: int, after: int) -> str:
        """Write an early exit's text: its tokens as written, comments and layout gone.

        Args:
            at: The place of the exit's word.
            opened: The place of its block's first token.
            after: The place after its block.

        Returns:
            The tokens of the file as written, from the exit's word to its block's end, its strings whole, without
            the `;` that end its statements.
        """
        last = after - 1
        end = self.starts[last] + len(self.raw[last][2])
        written = self.original[self.starts[at]:end]
        pieces = [found.group() for found in TS_TOKEN.finditer(written) if TsToken(found.lastgroup) not in TS_LAYOUT]
        kept = [piece for piece in pieces if piece != TYPESCRIPT.statement_end]
        return " ".join(kept)

    def begins(self, at: int, stop: int) -> tuple[int, str] | None:
        """Find the function that begins at a token: at the brace that opens its body.

        Args:
            at: The token's place.
            stop: The place after the tokens searched.

        Returns:
            The brace's place, and the function's name; None for a token that is no brace, or opens a type's body.
        """
        function = self.mark(at) == "{" and at in self.closes and at not in self.types and at < stop
        return (at, self.titled(at)) if function else None

    def titled(self, at: int) -> str:
        """Name a body by what it is the body of.

        Args:
            at: The place of the brace that opens it.

        Returns:
            A `func`'s name, `init`, a computed property's name; for a closure, the word before it (`forEach`),
            or `closure`.
        """
        before = at - 1
        each, furthest = before, at - READING_ORDER.reach
        while each >= max(furthest, 0) and self.mark(each) not in ("{", "}", STRUCTURE.assignment, ","):
            word, after = self.word(each), each + 1
            if word in SWIFT.functions or word in SWIFT.storing:
                return self.word(after) or word or ""
            if each == 0 or self.breaks(each):
                break
            each = self.opens.get(each, each) - 1
        return self.word(before) or "closure"

    def other(self, at: int, stop: int) -> int | None:
        """Read a statement only Swift has, or what is declared among statements and is none of them.

        Args:
            at: The place of the statement's first token.
            stop: The place after its block's last token.

        Returns:
            The place after a `guard`, a compiler's line, an attribute, a modifier, a function or a type; None when
            the statement is none of those.
        """
        word, after = self.word(at), at + 1
        if word == SWIFT.leaving:
            return self.guarded(at, stop)
        if self.mark(at) == SWIFT.directive:
            ends = [each for each in range(after, stop) if self.breaks(each)]
            return [*ends, stop][0]
        if self.mark(at) == SWIFT.attribute:
            second = at + 2
            return self.past(second) if self.mark(second) == "(" else second
        if (word in SWIFT.modifiers or word == SWIFT.concurrent) and self.word(after) is not None:
            return after
        if word in SWIFT.functions or self.typed(at, after):
            return self.declaration(at, stop)
        return None

    def declaration(self, at: int, stop: int) -> int | None:
        """Read a function or a type declared among a function's statements: each is no statement of it.

        Args:
            at: The place of the declaration's word.
            stop: The place after its block's last token.

        Returns:
            The place after the declaration; None when it has no body.
        """
        word, after = self.word(at), at + 1
        opened = self.find(after, stop, "{")
        if opened not in self.closes:
            return None
        closed = self.past(opened)
        if word not in SWIFT.functions:
            self.search(at, closed)
            return closed
        name = self.word(after) or word or ""
        self.function(opened, name, self.raw[at][0])
        return closed

    def guarded(self, at: int, stop: int) -> int:
        """Read a `guard`: an early exit whose bindings are its own.

        Args:
            at: The place of its word.
            stop: The place after its block's last token.

        Returns:
            The place after it.
        """
        head = at + 1
        otherwise = self.find(head, stop, SWIFT.unless)
        place = self.put(head, otherwise, self.lets(head, otherwise), True)
        following = otherwise + 1
        opened = min(following, stop)
        after = self.body(opened, stop)[0]
        self.leave(place, at, opened, after, True)
        return after


class TypeScriptOrder(Reader):
    """TypeScript's functions, each file read by its tokens."""
    language: ClassVar[Language] = Language.TYPESCRIPT

    def functions(self, tree: Tree) -> Iterator[Function]:
        """Read each function of the language's files.

        Args:
            tree: The tree read.

        Returns:
            Each function of each file.
        """
        for path in self.paths(tree):
            yield from TypeScriptSteps(path, tree.texts[path]).read()


class SwiftOrder(Reader):
    """Swift's functions, each file read by its tokens."""
    language: ClassVar[Language] = Language.SWIFT

    def functions(self, tree: Tree) -> Iterator[Function]:
        """Read each function of the language's files.

        Args:
            tree: The tree read.

        Returns:
            Each function of each file.
        """
        for path in self.paths(tree):
            yield from SwiftSteps(path, tree.texts[path]).read()


#: Each language's reader of the functions a tree holds.
READERS: Mapping[Language, Reader] = {
    reader.language: reader for reader in (PythonOrder(), TypeScriptOrder(), SwiftOrder())}


class ReadingOrderArea(Area):
    """How far each function is from reading in order: checks first, each value next to its first read, each check
    written once."""
    name: ClassVar[str] = "reading_order"

    def measure(self, tree: Tree) -> list[Measured]:
        """Count each language's functions, and all of them.

        Args:
            tree: The tree read.

        Returns:
            The metrics: `reading_order.<number>` in all, and `reading_order.<language>.<number>` for each
            language.
        """
        out: list[Measured] = []
        whole: dict[Number, Counter[str]] = {number: Counter() for number in Number}
        for language, reader in READERS.items():
            functions = tuple(reader.functions(tree))
            for number, shares in Order.shares(functions).items():
                name = f"{self.name}.{language}.{number}"
                out.append(self.measured(name, shares, number.metric))
                whole[number].update(shares)
        for number, shares in whole.items():
            name = f"{self.name}.{number}"
            out.append(self.measured(name, shares, number.metric))
        return out


if __name__ == "__main__":
    sys.exit(ReadingOrderArea().main(sys.argv[1:]))
