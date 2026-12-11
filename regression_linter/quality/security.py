"""THE SECURITY PART: where a program does what an outside value must not decide, and where one does decide it.

A breach by injection needs two things in one program: a place that runs, evaluates, writes, queries or draws what it
is handed, and a value from outside the program that reaches that place. This counts both, for one tree, in Python,
TypeScript and Swift. Why these counts, their sources and their limits are in `research/security.md`.

THE ACTS (`Act`), each read by the words of `SECURITY` for the language:
  * RUN, a program is run; EVALUATE, code is made from data, objects are built from it, or code is looked up by a
    name that is not written out; WRITE, a file is written, moved or deleted; QUERY, a statement that is not written
    out is handed to a database; DRAW, markup is drawn, or a link that is not written out; UNVERIFIED, a certificate
    check is turned off.

THE THREE NUMBERS (`Number`) of each act:
  * SITES, never judged: the calls and assignments that do the act directly.
  * PLACES, judged: the functions that hold at least one such site. The unit is the outermost function or method: a
    function inside it is part of it, and the code of a file outside any function is one place. A function that
    holds `run` and `Popen` is one place, so a gate with two forms of the act is one. With one gate for an act the
    number is 1; what is over that is the act done directly where the gate would do.
  * FLOWS, judged: for each place, the kinds of outside value (`Origin`) the reader follows to what the act is
    handed there. One (place, origin) pair is one flow. UNVERIFIED has none: nothing is handed to it.
`flows_from_<origin>` counts the same flows by where they start, and is never judged.

HOW A VALUE IS FOLLOWED, the same in each language (`Reading`): a reader names the SLOTS of a file (a function's
names, a file's, a class's fields, what a function hands back) and says which slots and origins each is given; the
origins that reach a site's value through any chain of slots are its flows. It is followed within one file, through
assignments, calls of the file's own functions, what they hand back and the fields of its classes, in no order
(a name keeps every value it is ever given). What stops a value: a comparison, a call of `cleans`, and a table read
by its key (`TABLE[key]` carries the table, never the key), so choosing among written-out values by an outside value
is no flow. A call that reads from outside (`urlopen(url)`) carries its origin and nothing of its arguments: they
say where to read, not what is read.

Each language has its reader, kept by the language in `READERS`. Python is read by its syntax (`PythonFile`).
TypeScript and Swift are read by their tokens, with no parser (`TypeScriptFile`, `SwiftFile`, and what the two share
in `TokenFile`): a value there carries every name its expression mentions.
"""
from __future__ import annotations

import ast
import sys
from abc import ABC, abstractmethod
from collections import Counter
from collections.abc import Iterable, Iterator, Mapping, Sequence
from enum import StrEnum
from typing import ClassVar, NamedTuple

from regression_linter.metrics import (ATTACK_SURFACE_METRIC, NOT_JUDGED, TAINTED_OBJECT_PROPAGATION, Antipattern,
                                       Better, Metric)
from regression_linter.quality.area import Area, Measured, Tree
from regression_linter.quality.structure_ratchet import TS_TOKEN, Source, TsToken
from regression_linter.readers.languages import Language
from regression_linter.readers.source_graph import (CLOSERS, OPENERS, Lexeme, ListingReading, PythonReader,
                                                    SurfaceReading, SwiftText, Token, Tokens, TokenWalk)
from regression_linter.settings import SECURITY, SecurityWords

#: What a value carries: the slots it was read from, and the origins (`Origin`) it comes from directly.
Held = frozenset[str]
#: A function of Python's syntax.
Function = ast.FunctionDef | ast.AsyncFunctionDef


class Act(StrEnum):
    """What a site does."""
    RUN = "run"
    EVALUATE = "evaluate"
    WRITE = "write"
    QUERY = "query"
    DRAW = "draw"
    UNVERIFIED = "unverified"


class Origin(StrEnum):
    """Where a value comes into the program from."""
    NETWORK = "network"
    FILE = "file"
    ENVIRONMENT = "environment"
    COMMAND_LINE = "command_line"
    STANDARD_INPUT = "standard_input"
    REQUEST = "request"


class Number(StrEnum):
    """What is counted of each act."""
    SITES = "sites"
    PLACES = "places"
    FLOWS = "flows"

    @property
    def metric(self) -> Metric:
        """What the number says of itself: the places are the surface, the flows are the injections, and the
        sites give both a scale."""
        return {Number.SITES: NOT_JUDGED, Number.PLACES: SURFACE, Number.FLOWS: FLOW}[self]


#: The places' facts: one kind of dangerous act done directly in many functions.
SURFACE = Metric(
    antipattern=Antipattern.SOLUTION_SPRAWL, source=ATTACK_SURFACE_METRIC, better=Better.LOWER,
    advice="give each kind of act one gate: one function or class that does it and holds the check (what may be "
           "run, where a file may be written, how a statement is filled), and have everything else call the gate",
    not_a_fix="a second wrapper beside the first, a helper for each caller, moving the call to another file while "
              "a direct site stays, or reaching the call through getattr or another name for it")
#: The flows' facts: a value from outside the program reaching what is run, evaluated, written, queried or drawn.
FLOW = Metric(
    antipattern=Antipattern.INJECTION, source=TAINTED_OBJECT_PROPAGATION, better=Better.LOWER,
    advice="take what is run, evaluated, written, queried or drawn from values written out in the code; where an "
           "outside value must decide, let it choose among written-out values (a table read by its key, a match), "
           "or hand it over where it cannot change the meaning (a statement's parameter)",
    not_a_fix="passing the value through a helper, a field or another file until the reader loses it, renaming the "
              "call or reaching it by getattr, or wrapping the value in a call the reader takes for a check")


class Site(NamedTuple):
    """One site: a call or an assignment that does an act directly."""
    path: str
    line: int
    #: Where on the line: a column, or a token's index. It tells two sites of one line apart.
    at: int
    act: Act
    #: The function it is in, by its name in the file; empty for the code outside any function.
    place: str


class Flow(NamedTuple):
    """One flow: an origin the reader follows to what an act is handed in one place."""
    path: str
    place: str
    act: Act
    origin: Origin


class Words:
    """One language's words (`SECURITY`), by what each stands for."""

    def __init__(self, language: Language) -> None:
        """Take a language's words.

        Args:
            language: The language.
        """
        told: SecurityWords = {Language.PYTHON: SECURITY.python, Language.TYPESCRIPT: SECURITY.typescript,
                               Language.SWIFT: SECURITY.swift}[language]
        self.told = told
        self.acts = {Act.RUN: told.run, Act.EVALUATE: told.evaluate, Act.WRITE: told.write, Act.QUERY: told.query,
                     Act.DRAW: told.draw, Act.UNVERIFIED: told.unverified}
        self.origins = {Origin.NETWORK: told.network, Origin.FILE: told.file, Origin.ENVIRONMENT: told.environment,
                        Origin.COMMAND_LINE: told.command_line, Origin.STANDARD_INPUT: told.standard_input,
                        Origin.REQUEST: told.request}

    @staticmethod
    def member(name: str) -> str:
        """Spell a member of any object as the words do: `.execute`.

        Args:
            name: The member's name.

        Returns:
            The spelling.
        """
        return f".{name}"

    @staticmethod
    def given(name: str) -> str:
        """Spell a name given a value as the words do: `verify=`, `.innerHTML=`.

        Args:
            name: The name, as it is spelled.

        Returns:
            The spelling.
        """
        return f"{name}="

    def act(self, spelled: Iterable[str]) -> tuple[Act, str] | None:
        """Say what act a call or a name does.

        Args:
            spelled: The ways it may be spelled in the words, the most exact first.

        Returns:
            The act and the word that names it; None when no word does.
        """
        found = [(act, word) for word in spelled for act, words in self.acts.items() if word in words]
        return found[0] if found else None

    def origin(self, spelled: Iterable[str]) -> Origin | None:
        """Say where a call or a name brings a value in from.

        Args:
            spelled: The ways it may be spelled in the words.

        Returns:
            The origin; None when no word names it.
        """
        found = [origin for word in spelled for origin, words in self.origins.items() if word in words]
        return found[0] if found else None


class Reading:
    """What a reader finds in one file: the sites with what each is handed, and what each slot is given."""

    def __init__(self) -> None:
        self.sites: dict[Site, set[str]] = {}
        self.given: dict[str, set[str]] = {}

    def note(self, site: Site, held: Iterable[str]) -> None:
        """Note a site, or more of what a site already noted is handed.

        Args:
            site: The site.
            held: The slots and origins of what the act is handed there.
        """
        self.sites.setdefault(site, set()).update(held)

    def give(self, slot: str, held: Iterable[str]) -> None:
        """Give a slot what a value carries.

        Args:
            slot: The slot.
            held: The slots and origins the value carries.
        """
        self.given.setdefault(slot, set()).update(held)

    @staticmethod
    def local(unit: str, name: str) -> str:
        """Name the slot of a name.

        Args:
            unit: The unit the name is in; empty for a name of the file.
            name: The name.

        Returns:
            The slot.
        """
        return f"{unit}:{name}"

    @staticmethod
    def back(unit: str) -> str:
        """Name the slot of what a unit hands back.

        Args:
            unit: The unit.

        Returns:
            The slot.
        """
        return f"{unit}()"

    @staticmethod
    def member(owner: str, name: str) -> str:
        """Name a member: a type's method, which is a unit, or the slot of a field.

        Args:
            owner: The type; for a field, the type or the objects it is a field of (`made`, `every`).
            name: The member's name.

        Returns:
            The unit's name, or the slot.
        """
        return f"{owner}.{name}"

    @staticmethod
    def made(kind: str, line: int) -> str:
        """Name what one place makes: the objects a call of a class makes there.

        Args:
            kind: The class, or the unit read again for that place.
            line: The line of the call.

        Returns:
            The name.
        """
        return f"{kind}@{line}"

    @staticmethod
    def every(kind: str) -> str:
        """Name every object of a class, wherever it is made.

        Args:
            kind: The class.

        Returns:
            The name.
        """
        return f"{kind}@"

    def reached(self) -> dict[str, set[Origin]]:
        """Follow every origin through the slots, until nothing more is reached.

        Returns:
            The origins that reach each slot.
        """
        reached = {slot: {each for each in held if isinstance(each, Origin)} for slot, held in self.given.items()}
        moved = True
        while moved:
            moved = False
            for slot, held in self.given.items():
                more = set().union(*(reached.get(each, ()) for each in held)) - reached[slot]
                reached[slot] |= more
                moved = moved or bool(more)
        return reached

    def flows(self) -> set[Flow]:
        """Find the file's flows.

        Returns:
            One for each origin that reaches what an act is handed in one place.
        """
        reached = self.reached()
        found: set[Flow] = set()
        for site, held in self.sites.items():
            direct = {each for each in held if isinstance(each, Origin)}
            origins = direct.union(*(reached.get(each, ()) for each in held))
            found |= {Flow(site.path, site.place, site.act, origin) for origin in origins
                      if site.act is not Act.UNVERIFIED}
        return found


class PythonFile:
    """One Python file, read by its syntax. A unit is a function of the module or a method of one of its classes
    (`name`, `Class.name`); its slots are `unit:name` for a name in it, `unit()` for what it hands back and `:name`
    for a name of the module. A call is followed into the file's own functions where the reader can tell which one
    runs: by its name, or by the class of what it is called on (`self`, a parameter's annotation, a name or a field
    given `Class(...)`, what a function says it returns). Where it cannot tell, the call's value carries what it is
    made on and its arguments; and a call made for its effect that no word names (`parts.append(name)`, never
    `path.write_text(text)`) gives its arguments to what it is made on.

    A FIELD belongs to the objects made at one place: its slot is the field's name after `Class@12` for those
    `Class(...)` on line 12 makes, and after `Class@` for what the class's own code gives every object (its body,
    its methods). Where an object is
    made, its `__init__` is read again for that place, its parameters given that call's arguments, so two objects
    of one class made from different values stay apart. A method reads `self.name` as any object's; a name known to
    hold the object of one place reads that place's."""

    def __init__(self, path: str, module: ast.Module, reader: PythonReader) -> None:
        """Take a file.

        Args:
            path: Its path.
            module: Its syntax.
            reader: The reader that says what a name is through the file's imports.
        """
        self.path, self.module, self.reader = path, module, reader
        self.words = Words(Language.PYTHON)
        self.found = Reading()
        self.unit, self.owner, self.back = "", "", ""
        #: The place a site is counted in, and the object `self` is while an `__init__` is read for one place.
        self.place, self.alone = "", ""
        self.classes = {node.name: node for node in module.body if isinstance(node, ast.ClassDef)}
        self.units: dict[str, Function] = {
            node.name: node for node in module.body if isinstance(node, Function)}
        for name, node in self.classes.items():
            self.units |= {Reading.member(name, each.name): each for each in node.body if isinstance(each, Function)}
        #: The module's own names: those given a value outside any function or class, or declared `global`.
        loose = [node for node in module.body if not isinstance(node, (ast.ClassDef, *Function.__args__))]
        stored = [each.id for node in loose for each in ast.walk(node)
                  if isinstance(each, ast.Name) and isinstance(each.ctx, ast.Store)]
        declared = [name for each in ast.walk(module) if isinstance(each, ast.Global) for name in each.names]
        self.shared = {*stored, *declared}
        #: The objects a slot's value may be (`Class@12`, or `Class@` for any of the class), the places each class's
        #: objects are made, the slots bound to something to read from, and the parameters of each function inside
        #: a function: learnt on a first reading, used on the second.
        self.kinds: dict[str, set[str]] = {}
        self.made_at: dict[str, set[str]] = {}
        self.read_for: set[str] = set()
        self.handles: dict[str, Origin] = {}
        self.inner: dict[str, list[str]] = {}

    def read(self) -> Reading:
        """Read the file twice: once to learn what each name is, once to follow the values with that known.

        Returns:
            What the second reading finds.
        """
        self.block(self.module.body)
        self.found, self.read_for = Reading(), set()
        self.block(self.module.body)
        return self.found

    def block(self, statements: Sequence[ast.stmt]) -> None:
        """Read statements.

        Args:
            statements: The statements, in order.
        """
        for statement in statements:
            self.statement(statement)

    def statement(self, node: ast.stmt) -> None:
        """Read one statement: what it binds is given what the value carries, and the rest is read for its calls.

        Args:
            node: The statement.
        """
        match node:
            case ast.FunctionDef() | ast.AsyncFunctionDef():
                self.function(node)
            case ast.ClassDef(name=name, body=body):
                self.classed(name, body)
            case ast.Return(value=value) if value is not None:
                self.found.give(self.back, self.carried(value))
            case ast.Assign() | ast.AnnAssign() | ast.AugAssign():
                self.assigned(node)
            case ast.For(target=target, iter=source) | ast.AsyncFor(target=target, iter=source):
                self.bind(target, self.carried(source), None)
                self.block([*node.body, *node.orelse])
            case ast.With(items=items, body=body) | ast.AsyncWith(items=items, body=body):
                self.managed(items, body)
            case ast.Match(subject=subject, cases=cases):
                self.matched(subject, cases)
            case ast.Expr(value=ast.Call(func=ast.Attribute() as func) as call):
                self.effect(call, func)
            case _:
                self.rest(node)

    def classed(self, name: str, body: Sequence[ast.stmt]) -> None:
        """Read a class: its methods are units of the class; one inside a unit, or inside another class, is not.

        Args:
            name: The class's name.
            body: Its statements.
        """
        outer = self.owner
        self.owner = outer if self.unit or outer else name
        self.block(body)
        self.owner = outer

    def assigned(self, node: ast.Assign | ast.AnnAssign | ast.AugAssign) -> None:
        """Read an assignment: what is assigned to is given what the value carries, and its annotation says what
        kind of object it holds.

        Args:
            node: The assignment.
        """
        match node:
            case ast.Assign(targets=targets, value=value):
                held = self.carried(value)
                for target in targets:
                    self.bind(target, held, value)
            case ast.AnnAssign(target=target, annotation=annotation, value=value):
                self.typed(self.slots(target), annotation)
                self.bind(target, self.carried(value), value)
            case ast.AugAssign(target=target, value=value):
                self.bind(target, self.carried(value), None)

    def managed(self, items: Sequence[ast.withitem], body: Sequence[ast.stmt]) -> None:
        """Read a `with`: the name after `as` is given what the value before it carries.

        Args:
            items: What the `with` opens.
            body: Its statements.
        """
        for item in items:
            held = self.carried(item.context_expr)
            if item.optional_vars is not None:
                self.bind(item.optional_vars, held, item.context_expr)
        self.block(body)

    def matched(self, subject: ast.expr, cases: Sequence[ast.match_case]) -> None:
        """Read a `match`: each name a pattern captures is given what the matched value carries.

        Args:
            subject: The matched value.
            cases: Its cases.
        """
        held = self.carried(subject)
        for case in cases:
            for part in ast.walk(case.pattern):
                self.captured(part, held)
            self.carried(case.guard)
            self.block(case.body)

    def effect(self, call: ast.Call, func: ast.Attribute) -> None:
        """Read a call made on something for its effect (`parts.append(name)`): what it is made on is given what
        the arguments carry, unless a word names the call or it runs one of the file's own functions.

        Args:
            call: The call, a statement of its own.
            func: What is called.
        """
        values = [*call.args, *(keyword.value for keyword in call.keywords)]
        added = [self.carried(each) for each in values]
        spelled = self.spelled(func)
        named = self.words.act(spelled) is not None or self.words.origin(spelled) is not None
        for slot in self.slots(func.value) if not named and not self.targets(func) else []:
            self.found.give(slot, frozenset().union(*added))
        self.carried(call)

    def captured(self, part: ast.AST, held: Held) -> None:
        """Give a name that a `match` pattern captures what the matched value carries.

        Args:
            part: One node of the pattern.
            held: What the matched value carries.
        """
        match part:
            case ast.MatchAs(name=str(name)) | ast.MatchStar(name=str(name)) | ast.MatchMapping(rest=str(name)):
                self.found.give(self.local(name), held)

    def rest(self, node: ast.AST) -> None:
        """Read what a node holds, when it binds no name itself.

        Args:
            node: The node.
        """
        for child in ast.iter_child_nodes(node):
            if isinstance(child, ast.stmt):
                self.statement(child)
            elif isinstance(child, ast.expr):
                self.carried(child)
            else:
                self.rest(child)

    @staticmethod
    def parameters(node: Function) -> list[ast.arg]:
        """List a function's parameters.

        Args:
            node: The function.

        Returns:
            Every parameter, the positional ones first.
        """
        told = node.args
        return [*told.posonlyargs, *told.args, *told.kwonlyargs, *filter(None, [told.vararg, told.kwarg])]

    def function(self, node: Function) -> None:
        """Read a function. One of the module or of a class is a unit; one inside a unit is part of it, its
        parameters names of the unit, and what it hands back is what its own name carries.

        Args:
            node: The function.
        """
        for each in [*node.args.defaults, *node.args.kw_defaults, *node.decorator_list]:
            self.carried(each)
        if self.unit:
            mine = Reading.local(self.unit, node.name)
            self.inner[mine] = [Reading.local(self.unit, each.arg) for each in self.parameters(node)]
            outer, self.back = self.back, mine
            self.block(node.body)
            self.back = outer
            return
        self.unit = self.place = Reading.member(self.owner, node.name) if self.owner else node.name
        self.back = Reading.back(self.unit)
        handed = self.handed(node)
        for each in self.parameters(node):
            slot = Reading.local(self.unit, each.arg)
            origin = handed or self.annotated(each.annotation)
            origins = [origin] if origin is not None else []
            self.found.give(slot, origins)
            self.typed([slot], each.annotation)
        self.typed([self.back], node.returns)
        self.block(node.body)
        self.unit = self.place = self.back = ""

    def handed(self, node: Function) -> Origin | None:
        """Say where every parameter of a function comes from, when its decorators say.

        Args:
            node: The function.

        Returns:
            REQUEST for a route's handler, COMMAND_LINE for a command line's command; None for any other.
        """
        if Source.routed(node):
            return Origin.REQUEST
        commands = [each for each in node.decorator_list if self.last(each) in SECURITY.command_decorators]
        return Origin.COMMAND_LINE if commands else None

    def annotated(self, annotation: ast.expr | None) -> Origin | None:
        """Say where a parameter comes from, when its annotation says.

        Args:
            annotation: The annotation; None when there is none.

        Returns:
            COMMAND_LINE for a parsed command line, REQUEST for a request; None for any other.
        """
        named = self.reader.dotted(self.path, annotation) if annotation is not None else None
        if named in SECURITY.command_line_types:
            return Origin.COMMAND_LINE
        return Origin.REQUEST if named in SECURITY.request_types else None

    def typed(self, slots: Iterable[str], annotation: ast.expr | None) -> None:
        """Note the classes of the file an annotation names, for each slot it annotates.

        Args:
            slots: The slots.
            annotation: The annotation; None when there is none.
        """
        match annotation:
            case ast.Name(id=name) | ast.Constant(value=str(name)) if name in self.classes:
                for slot in slots:
                    self.kinds.setdefault(slot, set()).add(Reading.every(name))
            case ast.BinOp(left=left, right=right):
                self.typed(slots, left)
                self.typed(slots, right)

    def local(self, name: str) -> str:
        """Name the slot a name is bound to where the reader stands.

        Args:
            name: The name.

        Returns:
            The unit's slot for it; outside any unit, the class's field or the module's name.
        """
        if self.unit:
            return Reading.local(self.unit, name)
        return Reading.member(Reading.every(self.owner), name) if self.owner else Reading.local("", name)

    def mine(self) -> str:
        """Name the object `self` is where the reader stands.

        Returns:
            The object of one place while its `__init__` is read for that place; else any object of the class.
        """
        return self.alone or Reading.every(self.owner)

    def fields(self, kind: str, attr: str) -> list[str]:
        """Name the slots a field of an object may be read from.

        Args:
            kind: The object: `Class@12` for those made at one place, `Class@` for any of the class.
            attr: The field.

        Returns:
            The field of that place's objects, or of every place's for any object; and what the class's own code,
            and that of each class it derives from, gives every object.
        """
        name, _, line = kind.partition("@")
        places = [kind] if line else sorted(self.made_at.get(name, ()))
        every = [Reading.every(each) for each in self.lineage(name)]
        return [Reading.member(each, attr) for each in [*places, *every]]

    def own(self, node: ast.expr) -> bool:
        """Say whether an expression is the object a method is called on.

        Args:
            node: The expression.

        Returns:
            Whether it is `self` or `cls`, inside a class.
        """
        return isinstance(node, ast.Name) and node.id in SECURITY.own and bool(self.owner)

    def above(self, node: ast.expr) -> bool:
        """Say whether an expression is the method's own object, taken as the classes its class derives from.

        Args:
            node: The expression.

        Returns:
            Whether it is `super()`, inside a class.
        """
        return isinstance(node, ast.Call) and self.last(node) == super.__name__ and bool(self.owner)

    def lineage(self, name: str) -> list[str]:
        """List a class and the classes of the file it derives from.

        Args:
            name: The class.

        Returns:
            Their names, the class first.
        """
        found = [name]
        for each in found:
            bases = self.classes[each].bases if each in self.classes else []
            found += [base.id for base in bases if isinstance(base, ast.Name) and base.id not in found]
        return found

    def slots(self, node: ast.expr) -> list[str]:
        """Name the slots an expression may stand for: what is given a value when it is assigned to, or added to.

        Args:
            node: The expression.

        Returns:
            For a name, its slot here, and the module's where the module gives that name a value; for the method's
            own object, nothing; for a field of it, the field of the object `self` is; for any other field or
            item, the slots of its object.
        """
        match node:
            case ast.Name(id=name) if self.own(node):
                return []
            case ast.Name(id=name):
                inside = (self.unit or self.owner) and name in self.shared
                return [self.local(name), Reading.local("", name)] if inside else [self.local(name)]
            case ast.Attribute(value=base, attr=attr) if self.own(base):
                return [Reading.member(self.mine(), attr)]
            case ast.Attribute(value=base) | ast.Subscript(value=base) | ast.Starred(value=base):
                return self.slots(base)
        return []

    def kinds_of(self, node: ast.expr) -> set[str]:
        """Say which objects of the file's classes an expression's value may be.

        Args:
            node: The expression.

        Returns:
            `Class@12` for the objects made at one place, `Class@` for any of the class; empty when the reader
            cannot tell.
        """
        match node:
            case ast.Name() if self.own(node):
                return {self.mine()}
            case ast.Name(id=name) if name in self.classes:
                return {Reading.every(name)}
            case ast.Name():
                return set().union(*(self.kinds.get(slot, set()) for slot in self.slots(node)))
            case ast.Attribute(value=base, attr=attr):
                fields = [field for kind in self.kinds_of(base) for field in self.fields(kind, attr)]
                return set().union(*(self.kinds.get(field, set()) for field in fields))
            case ast.Call(func=ast.Name(id=name)) if name in self.classes:
                return {Reading.made(name, node.lineno)}
            case ast.Call() if self.above(node):
                return {Reading.every(each) for each in self.lineage(self.owner)[1:]}
            case ast.Call(func=func):
                return set().union(*(self.kinds.get(Reading.back(unit), set()) for unit in self.targets(func)))
        return set()

    def targets(self, func: ast.expr) -> list[str]:
        """Say which units of the file a call runs, where the reader can tell.

        Args:
            func: What is called.

        Returns:
            A function of the module by its name; a class's `__init__`; a method by the class of what it is called
            on, looked for in that class and then in those it derives from. Empty when it cannot tell.
        """
        match func:
            case ast.Name(id=name) if name in self.classes:
                return self.inherited(name, "__init__")
            case ast.Name(id=name) if name in self.units and self.reader.dotted(self.path, func) is None:
                return [name]
            case ast.Attribute(value=base, attr=attr):
                classes = {kind.partition("@")[0] for kind in self.kinds_of(base)}
                found: list[str] = []
                for name in sorted(classes):
                    found += self.inherited(name, attr)
                return found
        return []

    def inherited(self, name: str, attr: str) -> list[str]:
        """Find the method a class runs for a name.

        Args:
            name: The class.
            attr: The method's name.

        Returns:
            The class's own, or the first of those it derives from, as a list of one unit; empty when none has it.
        """
        named = [Reading.member(each, attr) for each in self.lineage(name)]
        return [unit for unit in named if unit in self.units][:1]

    def bind(self, target: ast.expr, held: Held, value: ast.expr | None) -> None:
        """Give what a value carries to what it is assigned to. A name or a field of the method's own object is
        given it; an object whose field or item is assigned takes it in.

        Args:
            target: What is assigned to.
            held: What the value carries.
            value: The value, when the target is given all of it; None when it is given a part.
        """
        match target:
            case ast.Tuple(elts=parts) | ast.List(elts=parts):
                for part in parts:
                    self.bind(part, held, None)
                return
            case ast.Name(id=name):
                slots = [self.local(name)]
            case _:
                slots = self.slots(target)
        for slot in slots:
            self.found.give(slot, held)
        named = isinstance(target, ast.Name) or (isinstance(target, ast.Attribute) and self.own(target.value))
        if isinstance(target, ast.Attribute):
            for kind in self.kinds_of(target.value):
                self.found.give(Reading.member(kind, target.attr), held)
            if Words.given(target.attr) in self.words.told.unverified and value is not None and self.off(value):
                self.site(Act.UNVERIFIED, target, frozenset())
        if named and isinstance(value, ast.Call):
            spelled = self.spelled(value.func)
            origin = self.words.origin(spelled)
            for slot in slots:
                self.kinds.setdefault(slot, set()).update(self.kinds_of(value))
                if origin is not None and self.words.told.handles.intersection(spelled):
                    self.handles[slot] = origin

    def spelled(self, func: ast.expr) -> list[str]:
        """Spell what is called as the words may name it.

        Args:
            func: What is called.

        Returns:
            Its name through the file's imports (`subprocess.run`); for a name no import binds and the file does
            not define, the name alone (`eval`); for a call made on something, `.` and its last name too.
        """
        dotted = self.reader.dotted(self.path, func)
        match func:
            case ast.Attribute(attr=attr):
                return [*filter(None, [dotted]), Words.member(attr)]
            case ast.Name(id=name) if dotted is not None or name not in {*self.units, *self.classes}:
                return [dotted or name]
        return []

    @staticmethod
    def last(node: ast.expr) -> str | None:
        """Give the last name of an expression.

        Args:
            node: The expression.

        Returns:
            A name's own, a field's, or those of what a call calls; None for anything else.
        """
        match node:
            case ast.Name(id=name) | ast.Attribute(attr=name):
                return name
            case ast.Call(func=func):
                return PythonFile.last(func)
        return None

    def off(self, node: ast.expr) -> bool:
        """Say whether a value turns a check off.

        Args:
            node: The value.

        Returns:
            Whether it is one of the language's `off` values, written out or by its last name.
        """
        spelled = str(node.value) if isinstance(node, ast.Constant) else self.last(node)
        return spelled in self.words.told.off

    @staticmethod
    def written(node: ast.expr) -> bool:
        """Say whether a value is written out in the code.

        Args:
            node: The value.

        Returns:
            Whether it is a constant, a text that fills nothing in, or a list or tuple of those.
        """
        match node:
            case ast.Constant():
                return True
            case ast.JoinedStr(values=parts) | ast.List(elts=parts) | ast.Tuple(elts=parts):
                plain = [PythonFile.written(part) for part in parts]
                return all(plain)
        return False

    @staticmethod
    def writes(node: ast.Call) -> bool:
        """Say whether a call that opens a file opens it to write.

        Args:
            node: The call.

        Returns:
            Whether its mode, the second argument or `mode=`, is written out with a letter of `SECURITY.writing`.
        """
        modes = [*node.args[1:2], *(keyword.value for keyword in node.keywords if keyword.arg == "mode")]
        said = [str(mode.value) for mode in modes if isinstance(mode, ast.Constant)]
        writing = [each for each in said if SECURITY.writing.intersection(each)]
        return bool(writing)

    def site(self, act: Act, node: ast.expr, held: Held) -> None:
        """Note a site.

        Args:
            act: What it does.
            node: The call or the assignment's target.
            held: What the act is handed.
        """
        self.found.note(Site(self.path, node.lineno, node.col_offset, act, self.place), held)

    def carried(self, node: ast.expr | None) -> Held:
        """Say what an expression's value carries, and read the calls in it.

        Args:
            node: The expression; None for none.

        Returns:
            The slots and origins: nothing for a constant or a comparison; for an item (`table[key]`), what the
            table carries; for a call, what `called` says; for anything else, what its parts carry.
        """
        match node:
            case None:
                return frozenset()
            case ast.Compare():
                self.rest(node)
                return frozenset()
            case ast.Name() | ast.Attribute():
                return self.named(node)
            case ast.Subscript(value=base, slice=index):
                self.carried(index)
                return self.carried(base)
            case ast.Call():
                return self.called(node)
            case ast.IfExp(test=test, body=body, orelse=orelse):
                self.carried(test)
                return self.carried(body) | self.carried(orelse)
            case ast.NamedExpr(value=value) | ast.Yield(value=value) | ast.YieldFrom(value=value):
                return self.passed(node, self.carried(value))
            case ast.ListComp(generators=loops) | ast.SetComp(generators=loops) | ast.GeneratorExp(
                    generators=loops) | ast.DictComp(generators=loops):
                self.looped(loops)
        parts = [child for child in ast.iter_child_nodes(node) if isinstance(child, ast.expr)]
        held = [self.carried(part) for part in parts]
        return frozenset().union(*held)

    def named(self, node: ast.Name | ast.Attribute) -> Held:
        """Say what a name or a field carries.

        Args:
            node: The name, or the field of something.

        Returns:
            The origin, where the words name it as one through the file's imports (`sys.argv`); else a name's
            slots; and for a field, what its object carries with the field's own slots.
        """
        dotted = self.reader.dotted(self.path, node)
        origin = self.words.origin(filter(None, [dotted]))
        if origin is not None:
            return frozenset({origin})
        if isinstance(node, ast.Name):
            return frozenset(self.slots(node))
        fields = [field for kind in self.kinds_of(node.value) for field in self.fields(kind, node.attr)]
        return self.carried(node.value) | frozenset(fields)

    def passed(self, node: ast.NamedExpr | ast.Yield | ast.YieldFrom, held: Held) -> Held:
        """Read an expression that passes its value on as well as having it: `(name := value)` gives it to the
        name, `yield value` to what the unit hands back.

        Args:
            node: The expression.
            held: What its value carries.

        Returns:
            What its value carries.
        """
        if isinstance(node, ast.NamedExpr):
            self.bind(node.target, held, node.value)
        else:
            self.found.give(self.back, held)
        return held

    def looped(self, loops: Sequence[ast.comprehension]) -> None:
        """Read the loops of a comprehension: each loop's names are given what it goes over carries.

        Args:
            loops: The loops.
        """
        for loop in loops:
            self.bind(loop.target, self.carried(loop.iter), None)
            for test in loop.ifs:
                self.carried(test)

    def called(self, node: ast.Call) -> Held:
        """Read a call: a site when it does an act, and what its value carries.

        Args:
            node: The call.

        Returns:
            For a call that reads from outside, or a call on something bound to one that does, its origin alone;
            for a call of `cleans`, nothing; for one of `chooses`, what it is made on; for a call of the file's own
            function the reader can tell, what that hands back (its parameters given the arguments); for any
            other, what it is made on and its arguments carry.
        """
        func, told = node.func, self.words.told
        given = [self.carried(each) for each in node.args]
        named = {keyword.arg: self.carried(keyword.value) for keyword in node.keywords}
        everything: Held = frozenset().union(*given, *named.values())
        on = self.carried(func.value) if isinstance(func, ast.Attribute) else frozenset()
        spelled = self.spelled(func)
        turned_off = [keyword for keyword in node.keywords
                      if Words.given(keyword.arg) in told.unverified and self.off(keyword.value)]
        if turned_off:
            self.site(Act.UNVERIFIED, node, frozenset())
        act, origin = self.words.act(spelled), self.words.origin(spelled)
        if act is not None and (origin is None or self.writes(node)):
            self.sink(node, act, given, everything, on)
            return everything | on
        if origin is not None:
            return frozenset({origin})
        if told.cleans.intersection(spelled):
            return frozenset()
        if told.chooses.intersection(spelled):
            return on.union(*given[1:])
        if isinstance(func, ast.Name) and func.id in self.classes:
            self.made(func.id, node, given, named)
            return everything
        held = everything | on
        return self.followed(node, given, named, held)

    def followed(self, node: ast.Call, given: Sequence[Held], named: dict[str | None, Held], held: Held) -> Held:
        """Follow a call that no word names into the file's own functions, where the reader can tell which run.

        Args:
            node: The call.
            given: What each positional argument carries.
            named: What each named argument carries.
            held: What its arguments and what it is made on carry.

        Returns:
            What the functions it runs hand back, their parameters given the arguments. Where the reader cannot
            tell: for a call on a name bound to a handle that reads from outside, the handle's origin; for a call
            of a function written inside the unit, or of anything else, what its arguments and what is called
            carry.
        """
        func = node.func
        units = self.targets(func)
        for unit in units:
            self.hand(unit, unit, node, given, named)
        if units:
            back = [Reading.back(unit) for unit in units]
            return frozenset(back)
        if isinstance(func, ast.Attribute):
            read_from = [self.handles[slot] for slot in self.slots(func.value) if slot in self.handles]
            return frozenset(read_from[:1]) if read_from else held
        inner = Reading.local(self.unit, self.last(func))
        for slot in self.inner.get(inner, []):
            self.found.give(slot, held)
        return held | self.carried(func)

    def sink(self, node: ast.Call, found: tuple[Act, str], given: Sequence[Held], everything: Held,
             on: Held) -> None:
        """Note the site of a call that does an act, unless what it is handed is written out and its word counts
        only what is not, or it names a loader that builds plain data.

        Args:
            node: The call.
            found: The act, and the word that names the call.
            given: What each positional argument carries.
            everything: What all its arguments carry.
            on: What the call is made on carries.
        """
        act, word = found
        told = self.words.told
        spoken: Sequence[ast.expr] = node.args[:1]
        handed = given[0] if given else everything
        if word in told.receiver:
            spoken, handed = [], on
        elif word in told.every:
            spoken, handed = node.args, everything
        elif word in told.second:
            spoken, handed = node.args[1:2], frozenset().union(*given[1:2])
        plain = [each for each in [*node.args, *(keyword.value for keyword in node.keywords)]
                 if self.last(each) in SECURITY.plain_loaders]
        written = [self.written(each) for each in spoken]
        unbuilt = word in told.unless_written_out and all(written)
        if not plain and not unbuilt:
            self.site(act, node, handed)

    def made(self, name: str, node: ast.Call, given: Sequence[Held], named: dict[str | None, Held]) -> None:
        """Read the making of an object of one of the file's classes, for the place it is made at: its `__init__`
        is read again with its parameters given this call's arguments, the fields it sets being this place's; or,
        where the class has none of its own, its annotated fields are given the arguments, in their order.

        Args:
            name: The class.
            node: The call.
            given: What each positional argument carries.
            named: What each named argument carries.
        """
        made = Reading.made(name, node.lineno)
        self.made_at.setdefault(name, set()).add(made)
        units = self.targets(node.func)
        if not units:
            fields = [each.target.id for each in self.classes[name].body
                      if isinstance(each, ast.AnnAssign) and isinstance(each.target, ast.Name)]
            for field, held in [*zip(fields, given), *named.items()]:
                self.found.give(Reading.member(made, field), held)
        elif made not in self.read_for:
            self.read_for.add(made)
            outer = (self.unit, self.owner, self.back, self.place, self.alone)
            self.unit, self.owner, self.alone = Reading.made(units[0], node.lineno), units[0].rpartition(".")[0], made
            self.place, self.back = units[0], Reading.back(self.unit)
            self.hand(units[0], self.unit, node, given, named)
            self.block(self.units[units[0]].body)
            self.unit, self.owner, self.back, self.place, self.alone = outer

    def hand(self, unit: str, into: str, node: ast.Call, given: Sequence[Held],
             named: dict[str | None, Held]) -> None:
        """Give a unit's parameters what a call's arguments carry: by position and by name, and all of them to
        every parameter where the call spreads a list or a dictionary.

        Args:
            unit: The unit called.
            into: The unit whose slots the parameters are: the unit itself, or its reading for one place.
            node: The call.
            given: What each positional argument carries.
            named: What each named argument carries.
        """
        told = self.units[unit].args
        static = [each for each in self.units[unit].decorator_list if self.last(each) == staticmethod.__name__]
        names = [each.arg for each in [*told.posonlyargs, *told.args]]
        names = names[1:] if "." in unit and not static else names
        extra = told.vararg.arg if told.vararg is not None else None
        for at, held in enumerate(given):
            name = names[at] if at < len(names) else extra
            self.found.give(Reading.local(into, name), held)
        for name, held in named.items():
            self.found.give(Reading.local(into, name), held)
        spread = [each for each in node.args if isinstance(each, ast.Starred)]
        if None in named or spread:
            for each in self.parameters(self.units[unit]):
                self.found.give(Reading.local(into, each.arg), frozenset().union(*given, *named.values()))


class SwiftStrings(SwiftText):
    """A Swift file's text with its comments blanked and each string literal left as an empty one (`""`) where it
    opens, the code it fills in kept after it, in its brackets: what `TokenFile` reads a Swift file from."""

    def string(self, at: int) -> int:
        """Blank a string literal, and leave an empty one where it opens.

        Args:
            at: The index the literal opens at.

        Returns:
            The index after it.
        """
        end = super().string(at)
        if end > at + 1 and self.out[at + 1] != "\n":
            self.out[at:at + 2] = '""'
        return end


class Unit(NamedTuple):
    """One function of a TypeScript or Swift file, found in its tokens."""
    #: Its name in the file: `name`, `Type.name`, or `@` and a token's index for one with no name.
    name: str
    #: The type whose body it is in; empty for none.
    owner: str
    #: Its parameters' names, by position: more than one where a parameter is taken apart.
    names: tuple[tuple[str, ...], ...]
    #: Its parameters' labels, by position (Swift).
    labels: tuple[str, ...]
    #: Its first token, its body's first token, and the index after its body.
    start: int
    opened: int
    stop: int
    #: The index of its `=>`; -1 for a function that has none.
    arrow: int


class TokenFile(TokenWalk, ABC):
    """One file read by its tokens (`TS_TOKEN`), with no parser: what the readers of TypeScript and of Swift share.
    A unit is the outermost function, found by its language's reader (`place`). Its slots are those of `PythonFile`.
    A value carries every name its expression mentions, but a key (`table[key]`), a label, a member's name, and the
    arguments of a call that reads from outside, cleans, chooses, or is one of the file's own functions (whose
    parameters are given them). A function handed to a call takes, for its parameters, what the call it is handed
    to carries."""
    language: ClassVar[Language]

    def __init__(self, path: str, text: str) -> None:
        """Take a file.

        Args:
            path: Its path.
            text: Its text.
        """
        self.path, self.words = path, Words(self.language)
        lexed = list(self.lexed(self.code(text), 1))
        tokens = [token for token, _ in lexed]
        super().__init__(tokens)
        self.lines = [line for _, line in lexed]
        self.partner = ListingReading.pairs(self.tokens)
        self.found = Reading()
        self.unit, self.owner = "", ""
        self.bound = self.imports(text)
        #: Each type's body, by the indexes of its braces, and its name.
        self.types = self.bodies()
        #: The file's functions, each the outermost.
        self.units = self.outermost()
        #: The names of the file's own functions that are in no type.
        self.plain = {unit.name for unit in self.units if not unit.owner}

    def bodies(self) -> list[tuple[int, int, str]]:
        """Find each type the file declares.

        Returns:
            Each type's body, by the indexes of its braces, and its name.
        """
        found: list[tuple[int, int, str]] = []
        for at in range(len(self.tokens)):
            after, second = at + 1, at + 2
            name = self.word(after)
            if self.word(at) in SECURITY.type_words and not self.member(at) and name not in {None, *SECURITY.not_names}:
                opened = self.body(second)
                found += [(opened, self.partner[opened], name or "")] if opened is not None else []
        return found

    def outermost(self) -> list[Unit]:
        """Find the file's functions, each the outermost: one inside another is part of it.

        Returns:
            The units, in the file's order.
        """
        found: list[Unit] = []
        at = 0
        while at < len(self.tokens):
            unit = self.place(at)
            found += [unit] if unit is not None else []
            after = at + 1
            at = after if unit is None else max(unit.stop, after)
        return found

    @abstractmethod
    def code(self, text: str) -> str:
        """Make a file's text ready to be read as tokens.

        Args:
            text: The file's text.

        Returns:
            The code the tokens are read from.
        """

    @abstractmethod
    def imports(self, text: str) -> dict[str, str]:
        """Say what each name the file imports stands for.

        Args:
            text: The file's text.

        Returns:
            Each imported name, and the module's name for it that the words are written with.
        """

    @abstractmethod
    def label(self, at: int) -> str:
        """Read the label an argument is written with.

        Args:
            at: The index of the argument's first token.

        Returns:
            The label; empty for an argument with none.
        """

    @abstractmethod
    def place(self, at: int) -> Unit | None:
        """Find the function that starts at a token.

        Args:
            at: The token's index, outside any unit.

        Returns:
            The unit; None when no function with a body starts there.
        """

    @abstractmethod
    def marked(self, at: int) -> None:
        """Read a mark that only this language writes a function or a declaration with.

        Args:
            at: The mark's index.
        """

    def follows(self, at: int) -> bool:
        """Say whether a function handed to a call is written after that call, not in its brackets.

        Args:
            at: The index of the function's first token.

        Returns:
            Whether a call's closing bracket is right before it.
        """
        before = at - 1
        return self.mark(before) == ")"

    def lexed(self, code: str, row: int) -> Iterator[tuple[Token, int]]:
        """Read code as tokens: a name, a mark (an operator of more than one character is one mark), or a text
        (a string with its quotes, or a number). The code a string fills in follows the string, in brackets: so
        `SwiftStrings` leaves Swift's, and so TypeScript's is put here.

        Args:
            code: The code.
            row: The line it starts on.

        Returns:
            Each token and its line.
        """
        for found in TS_TOKEN.finditer(code):
            text = found.group()
            match TsToken(found.lastgroup):
                case TsToken.NAME:
                    yield (Lexeme.WORD, text, 0), row
                case TsToken.OP:
                    yield (Lexeme.MARK, text, 0), row
                case TsToken.STRING | TsToken.NUMBER:
                    yield (Lexeme.TEXT, text, 0), row
                    for inner in self.filled(text):
                        yield (Lexeme.MARK, "(", 0), row
                        yield from ((token, row) for token, _ in self.lexed(inner, row))
                        yield (Lexeme.MARK, ")", 0), row
            row += text.count("\n")

    def filled(self, text: str) -> Iterator[str]:
        """Find the code a string fills in.

        Args:
            text: The string.

        Returns:
            Each piece of code between the language's `opens_code` and the `closes_code` that pairs with it.
        """
        opens, closes = self.words.told.opens_code, self.words.told.closes_code
        at = text.find(opens)
        while opens and at != -1:
            depth, end = 1, at + len(opens)
            while end < len(text) and depth:
                depth += (text[end] == opens[-1]) - (text[end] == closes)
                end += 1
            yield text[at + len(opens):end - 1]
            at = text.find(opens, end)

    def member(self, at: int) -> bool:
        """Say whether a token is a member's name.

        Args:
            at: Its index.

        Returns:
            Whether it follows a `.` or a `?.`.
        """
        before = at - 1
        return self.mark(before) in (".", "?.")

    def starts(self, at: int) -> bool:
        """Say whether a chain of names starts at a token.

        Args:
            at: Its index.

        Returns:
            Whether it is a name that is no member, or a member of what is no name: a text, or what a call or an
            item gives (`"done".write(…)`, `asked(url).then(…)`).
        """
        earlier = at - 2
        apart = self.text(earlier) is not None or self.mark(earlier) in CLOSERS
        return self.word(at) is not None and (not self.member(at) or apart)

    def past(self, at: int) -> int:
        """Step over a token.

        Args:
            at: Its index.

        Returns:
            The index after it, or after the bracket that closes the one it opens.
        """
        return self.partner[at] + 1 if self.mark(at) in OPENERS and at in self.partner else at + 1

    def body(self, at: int) -> int | None:
        """Find the `{` that opens the body of a declaration.

        Args:
            at: An index in the declaration's head, after its name or its parameters.

        Returns:
            The index of the `{`; None when the declaration ends, or another begins, before one.
        """
        while at < len(self.tokens):
            mark = self.mark(at)
            if mark == "{":
                return at if at in self.partner else None
            if mark in (";", "=", "}") or self.word(at) in SECURITY.declares:
                return None
            at = self.past(at)
        return None

    def home(self, at: int) -> str:
        """Name the type a token is in.

        Args:
            at: Its index.

        Returns:
            The unit's type inside a unit; else the innermost type whose body holds the token; empty for none.
        """
        if self.unit:
            return self.owner
        held = [name for opened, closed, name in self.types if opened < at < closed]
        return held[-1] if held else ""

    def chain(self, at: int) -> tuple[list[str], int]:
        """Read the names joined by `.` that start at a name: `process.env.HOME`.

        Args:
            at: The index of the first name.

        Returns:
            The names, and the index after the last. A member of what is no name has an empty name before it.
        """
        names, after = [*([""] if self.member(at) else []), self.word(at) or ""], at + 1
        while True:
            following = after + 1
            dot = after + (self.mark(after) in ("!", "?") and self.mark(following) == ".")
            named = dot + 1
            name = self.word(named)
            if self.mark(dot) not in (".", "?.") or name is None:
                return names, after
            names.append(name)
            after = dot + 2

    def start(self, at: int) -> int:
        """Find where the expression that ends at a token starts, going back over members, calls and items.

        Args:
            at: The index of its last token: a name, or a closing bracket.

        Returns:
            The index of its first token.
        """
        while at > 0:
            if self.mark(at) in CLOSERS and at in self.partner:
                at = self.partner[at]
                before = at - 1
                if self.word(before) is None and self.mark(before) not in CLOSERS:
                    return at
                at -= 1
            elif self.word(at) is not None and self.member(at):
                earlier = at - 2
                at -= 2 + (self.mark(earlier) in ("!", "?"))
            else:
                return at if self.word(at) is not None else at + 1
        return 0

    def pieces(self, start: int, stop: int) -> list[tuple[int, int]]:
        """Cut a list at its commas.

        Args:
            start: The index after the bracket that opens it.
            stop: The index of the bracket that closes it.

        Returns:
            Each piece's first index, and the index after it.
        """
        found: list[tuple[int, int]] = []
        first, at = start, start
        while at <= stop:
            if at == stop or self.mark(at) == ",":
                found += [(first, at)] if at > first else []
                first = at + 1
            at = self.past(at) if at < stop else at + 1
        return found

    def arguments(self, opened: int) -> list[tuple[str, int, int]]:
        """Read a call's arguments.

        Args:
            opened: The index of the `(` that opens them.

        Returns:
            Each argument's label (Swift's `label: value`; empty for none), the first index of its value, and the
            index after it.
        """
        after_opened = opened + 1
        found: list[tuple[str, int, int]] = []
        for first, end in self.pieces(after_opened, self.partner[opened]):
            label = self.label(first)
            found.append((label, first + 2 * bool(label), end))
        return found

    def parameters(self, opened: int) -> tuple[tuple[tuple[str, ...], ...], tuple[str, ...]]:
        """Read a function's parameters.

        Args:
            opened: The index of the `(` that opens them.

        Returns:
            Each parameter's names (its own; every name of one that is taken apart), and each one's label: in
            Swift the name a caller writes, in TypeScript the name itself.
        """
        after_opened = opened + 1
        names: list[tuple[str, ...]] = []
        labels: list[str] = []
        for first, end in self.pieces(after_opened, self.partner[opened]):
            first += self.mark(first) == "..."
            apart = self.mark(first) in OPENERS and first in self.partner
            marks = [at for at in range(first, end) if self.mark(at) in (":", "=")]
            until = self.partner[first] if apart else [*marks, end][0]
            words = [word for at in range(first, until) for word in [self.word(at)]
                     if word is not None and word not in SECURITY.not_names]
            taken = words if apart else words[-1:]
            label = "" if apart or not words else words[0]
            names.append(tuple(taken))
            labels.append(label)
        return tuple(names), tuple(labels)

    def headed(self, name: str, at: int, keyword: bool) -> Unit | None:
        """Read a function from its head: its parameters in brackets, then its body.

        Args:
            name: Its name; empty for none.
            at: The index of its first token.
            keyword: Whether a keyword says it is a function; one found by its shape alone (a name and brackets)
                is a function only where a body, or a type and a body, follow the brackets.

        Returns:
            The unit; None when it has no parameters in brackets, or no body.
        """
        after_at, reach = at + 1, at + 16
        marks = [each for each in range(after_at, reach) if self.mark(each) in ("(", "{", ";", "=")]
        opened = marks[0] if marks else None
        if opened is None or self.mark(opened) != "(" or opened not in self.partner:
            return None
        after = self.partner[opened] + 1
        body = self.body(after) if keyword or self.mark(after) in ("{", ":") else None
        return self.unit_of(name, at, opened, body)

    def unit_of(self, name: str, at: int, opened: int | None, body: int | None) -> Unit | None:
        """Make the unit of a function found by its keyword or its shape.

        Args:
            name: Its name; empty for none.
            at: The index of its first token.
            opened: The index of the `(` that opens its parameters; None for a computed property.
            body: The index of the `{` that opens its body; None when it has none.

        Returns:
            The unit; None when it has no body.
        """
        if body is None:
            return None
        owner = self.home(at)
        names, labels = self.parameters(opened) if opened is not None else ((), ())
        name = name or f"@{at}"
        named, inside = Reading.member(owner, name) if owner else name, body + 1
        return Unit(named, owner, names, labels, at, inside, self.partner[body], -1)

    def read(self) -> Reading:
        """Read the file: the code outside any function as one place, and each unit as its own.

        Returns:
            What was found.
        """
        at = 0
        for unit in self.units:
            self.span(at, unit.start)
            self.unit, self.owner = unit.name, unit.owner
            if unit.arrow >= 0:
                self.marked(unit.arrow)
            self.span(unit.opened, unit.stop)
            returns = [each for each in range(unit.opened, unit.stop) if self.word(each) == "return"]
            if not returns:
                self.found.give(Reading.back(unit.name), self.carried(unit.opened, unit.stop))
            self.unit = self.owner = ""
            at = max(at, unit.stop)
        self.span(at, len(self.tokens))
        return self.found

    def span(self, start: int, stop: int) -> None:
        """Read the tokens of one place.

        Args:
            start: The first index.
            stop: The index after the last.
        """
        for at in range(start, stop):
            mark, word = self.mark(at), self.word(at)
            before = at - 1
            if mark in ("=", "+=", "??="):
                self.gives(at, stop)
            elif mark == ":" and self.turned_off(at, Words.given(self.word(before))):
                self.site(Act.UNVERIFIED, at, frozenset())
            elif mark:
                self.marked(at)
            elif word == "return":
                after = at + 1
                self.found.give(Reading.back(self.unit), self.carried(after, self.end(after, stop, False)))
            elif word == "for":
                self.loop(at, stop)
            elif self.starts(at):
                self.calls(at)

    def local(self, name: str, at: int) -> str:
        """Name the slot a name is declared as.

        Args:
            name: The name.
            at: Where it is declared.

        Returns:
            The unit's slot for it; outside any unit, the field of the type it is in, or the file's name.
        """
        if self.unit:
            return Reading.local(self.unit, name)
        home = self.home(at)
        return Reading.member(home, name) if home else Reading.local("", name)

    def subject(self, names: Sequence[str], at: int) -> set[str]:
        """Name the slots a chain of names may stand for.

        Args:
            names: The names joined by `.`.
            at: Where they are.

        Returns:
            For `this.name` or `self.name`, the field of the type; for a word that is no name, nothing; for any
            other, the first name's slot in the unit, in the file, and as a field of the type.
        """
        first, home = names[0], self.home(at)
        if first in SECURITY.own:
            return {Reading.member(home, name) for name in names[1:2]}
        if not first or first in SECURITY.not_names:
            return set()
        return {Reading.local(self.unit, first), Reading.local("", first), Reading.member(home, first)}

    def end(self, start: int, stop: int, braces: bool) -> int:
        """Find where an expression ends.

        Args:
            start: The index of its first token.
            stop: The index it cannot pass.
            braces: Whether a `{` ends it: a condition's value (`if let x = y {`).

        Returns:
            The index of the `;`, the `,` or the closing bracket that ends it, of the `{` where one does, or of the
            token that starts another expression: a name or a text right after a name, a text or a closing bracket.
        """
        at = start
        while at < stop:
            mark = self.mark(at)
            if mark in (";", ",") or mark in CLOSERS or (braces and mark == "{"):
                return at
            before_at = at - 1
            before, here = self.at(before_at), self.at(at)
            ended = before[0] is Lexeme.TEXT or before[1] in CLOSERS or (
                before[0] is Lexeme.WORD and before[1] not in SECURITY.not_names)
            begins = here[0] is Lexeme.TEXT or (here[0] is Lexeme.WORD and here[1] not in (
                "as", "is", "in", "of", "instanceof"))
            if at > start and ended and (begins or (mark in OPENERS and self.lines[at] > self.lines[at - 1])):
                return at
            at = self.past(at)
        return stop

    def written(self, start: int, stop: int) -> bool:
        """Say whether a value is written out in the code.

        Args:
            start: The index of its first token.
            stop: The index after its last.

        Returns:
            Whether it is texts that fill nothing in (none is followed by the brackets of the code it fills in),
            alone or in a list.
        """
        for at in range(start, stop):
            after = at + 1
            fills_nothing = self.text(at) is not None and self.mark(after) != "("
            if not fills_nothing and self.mark(at) not in ("[", "]", ","):
                return False
        return True

    def spelled(self, names: Sequence[str], opened: int) -> list[str]:
        """Spell a chain of names as the words may name it.

        Args:
            names: The names joined by `.`.
            opened: The index of the `(` that follows them; -1 when none does.

        Returns:
            The whole chain through the file's imports, then as it is written, then `.` and its last name where it
            has more than one; each first with the label of the call's first argument (`Data(contentsOf:`), where
            it has one. Nothing for one name the file gives a function of its own.
        """
        after_opened = opened + 1
        whole = ".".join([self.bound.get(names[0], names[0]), *names[1:]])
        own = len(names) == 1 and names[0] not in self.bound and names[0] in self.plain
        found = [] if own else [whole, ".".join(names)]
        found += [Words.member(names[-1])] if len(names) > 1 else []
        label = self.label(after_opened) if opened >= 0 else ""
        return [*(f"{each}({label}:" for each in found if label), *found]

    def targets(self, names: Sequence[str], at: int) -> tuple[list[Unit], bool]:
        """Say which units of the file a call runs.

        Args:
            names: The names joined by `.` that are called.
            at: Where they are.

        Returns:
            The units, and whether what they hand back is all the call's value carries: a function by its name, or
            a method of the type named (`this`, `self`, the type). For a call of a type, its `constructor` or
            `init`, the object made carrying the arguments too. None for a call on anything else.
        """
        last, home = names[-1], self.home(at)
        if len(names) == 1:
            made = [unit for unit in self.units
                    if unit.owner == last and unit.name.rpartition(".")[2] in ("constructor", "init")]
            plain = [unit for unit in self.units if unit.name in (last, Reading.member(home, last))]
            return (made, False) if made else (plain, bool(plain))
        owner = home if names[0] in SECURITY.own else names[0]
        exact = [unit for unit in self.units if unit.name == Reading.member(owner, last) and len(names) == 2]
        return exact, bool(exact)

    def carried(self, start: int, stop: int) -> Held:
        """Say what an expression's value carries.

        Args:
            start: The index of its first token.
            stop: The index after its last.

        Returns:
            What each chain of names in it carries (`reference`); a key in brackets after a value, a label and a
            member's name carry nothing.
        """
        found: set[str] = set()
        at = start
        while at < stop:
            last, after = at - 1, at + 1
            before = self.word(last)
            keyed = self.mark(last) in (")", "]") or (before is not None and before not in SECURITY.not_names)
            if self.mark(at) == "[" and at > start and keyed and at in self.partner:
                at = self.partner[at] + 1
            elif not self.starts(at) or (self.mark(after) == ":" and self.mark(last) in ("(", ",", "{", "[")):
                at += 1
            else:
                more, at = self.reference(at)
                found |= more
        return frozenset(found)

    def reference(self, at: int) -> tuple[set[str], int]:
        """Say what a chain of names carries, with the call that follows it.

        Args:
            at: The index of its first name.

        Returns:
            What it carries, and the index to read on from. For a call or a name that reads from outside, the
            origin, its arguments passed over; for a call of `cleans`, nothing; of `chooses`, or of a function of
            the file the reader is sure of, what it is made on or what the function hands back, the arguments
            passed over; for any other, the names' slots, the arguments read on.
        """
        names, after = self.chain(at)
        called = self.mark(after) == "(" and after in self.partner
        past = self.partner[after] + 1 if called else after
        opened = after if called else -1
        spelled, told = self.spelled(names, opened), self.words.told
        mapped = [self.bound.get(names[0], names[0]), *names[1:]]
        parts = [".".join(each[:count]) for each in (mapped, names) for count in range(2, len(names))]
        parts += [Words.member(name) for name in names[1:]]
        said = [*spelled, *parts] if called or len(mapped) > 1 or "." in mapped[0] else []
        origin = self.words.origin(said)
        if origin is not None:
            return {origin}, past
        if called and told.cleans.intersection(spelled):
            return set(), past
        if called and told.chooses.intersection(spelled):
            return self.subject(names, at), past
        units, sure = self.targets(names, at) if called else ([], False)
        back = {Reading.back(unit.name) for unit in units}
        return (back, past) if sure else (back | self.subject(names, at), after)

    def calls(self, at: int) -> None:
        """Read a call: a site when it does an act, and the parameters of the file's functions it runs.

        Args:
            at: The index of the first name of what may be called.
        """
        names, after = self.chain(at)
        if self.mark(after) != "(" or after not in self.partner:
            return
        pieces, told = self.arguments(after), self.words.told
        found = self.words.act(self.spelled(names, after))
        if found is not None:
            act, word = found
            handed = pieces if word in told.every else pieces[1:2] if word in told.second else pieces[:1]
            written = [self.written(start, stop) for _, start, stop in handed]
            held = [self.carried(start, stop) for _, start, stop in handed]
            if not (word in told.unless_written_out and all(written)):
                self.site(act, at, frozenset().union(*held))
        for unit in self.targets(names, at)[0]:
            for count, (label, start, stop) in enumerate(pieces):
                where = unit.labels.index(label) if label and label in unit.labels else count
                for name in unit.names[where] if where < len(unit.names) else ():
                    self.found.give(Reading.local(unit.name, name), self.carried(start, stop))

    def gives(self, at: int, stop: int) -> None:
        """Read an assignment: what is assigned to is given what the value carries, and a name that does an act
        when given a value (`innerHTML`, `href`, `executableURL`) is a site. The value of a markup attribute is the
        braces or the one text after its `=`.

        Args:
            at: The index of the `=`.
            stop: The index the value cannot pass.
        """
        after, before, earlier = at + 1, at - 1, at - 2
        slots, condition = self.target(at)
        name, member = self.word(before), self.member(before)
        spelled = Words.given(Words.member(name)) if member else Words.given(name)
        said = [spelled] if self.word(earlier) not in ("const", "let", "var") else []
        found = self.words.act(said)
        braced = self.mark(after) == "{" and after in self.partner
        end = self.partner[after] + 1 if braced else self.end(after, stop, condition)
        if found is not None and not member and not braced and self.text(after) is not None:
            end = at + 2
        held = self.carried(after, end)
        for slot in slots:
            self.found.give(slot, held)
        if self.turned_off(at, spelled):
            self.site(Act.UNVERIFIED, at, frozenset())
        elif found is not None and found[0] is not Act.UNVERIFIED and not (
                spelled in self.words.told.unless_written_out and self.written(after, end)):
            self.site(found[0], at, held)

    def turned_off(self, at: int, spelled: str) -> bool:
        """Say whether a name is given a value that turns a certificate check off.

        Args:
            at: The index of the `=` or the `:` after the name.
            spelled: The name as the words may name it.

        Returns:
            Whether the name is one of `unverified` and the value one of `off`.
        """
        after = at + 1
        value = self.word(after) or (self.text(after) or "").strip("\"'`")
        return spelled in self.words.told.unverified and value in self.words.told.off

    def target(self, at: int) -> tuple[list[str], bool]:
        """Say what an assignment gives a value to.

        Args:
            at: The index of the `=`.

        Returns:
            The slots, and whether the assignment is a condition's (`if let`, `guard let`, `while let`). After
            `let`, `const` or `var`, the names declared; with none, the name assigned, or the object whose member
            or item is.
        """
        before = at - 1
        back, row = before, self.lines[at]
        while back >= 0 and at - back < 24:
            if self.mark(back) in CLOSERS and back in self.partner:
                back = self.partner[back]
                row = self.lines[back]
            elif self.word(back) in ("let", "const", "var"):
                declared_at, ahead = back + 1, back - 1
                apart = self.mark(declared_at) in OPENERS and declared_at in self.partner
                until = self.partner[declared_at] if apart else back + 2
                names = [self.word(each) for each in range(declared_at, until)]
                condition = self.word(ahead) in ("if", "guard", "while") or self.mark(ahead) == ","
                declared = [name for name in names if name is not None and name not in SECURITY.not_names]
                return [self.local(name, at) for name in declared], condition
            elif self.mark(back) in (";", "{", "(", "=", ",", "=>") or self.lines[back] < row:
                break
            back -= 1
        first = self.start(before)
        names = self.chain(first)[0] if self.word(first) is not None else []
        return sorted(self.subject(names, at)) if names else [], False

    def handed(self, at: int, names: Sequence[str]) -> None:
        """Give a function's parameters what the call it is handed to carries: the call it follows (`follows`), or
        the one whose brackets it is in.

        Args:
            at: The index of the function's first token.
            names: Its parameters.
        """
        back = at - 1
        if self.follows(at):
            held = self.carried(self.start(back), at)
        else:
            while back >= 0 and self.mark(back) != "(":
                if self.mark(back) in (";", "{", "=", "=>"):
                    return
                back = self.partner[back] - 1 if self.mark(back) in CLOSERS and back in self.partner else back - 1
            before_back = back - 1
            held = self.carried(self.start(before_back), back) if back > 0 else frozenset()
        for name in names:
            self.found.give(Reading.local(self.unit, name), held)

    def loop(self, at: int, stop: int) -> None:
        """Read a `for` over values: the names it declares are given what it goes over.

        Args:
            at: The index of the `for`.
            stop: The index the loop's head cannot pass.
        """
        after = at + 1
        bracketed = self.mark(after) == "(" and after in self.partner
        braces = [each for each in range(after, stop) if self.mark(each) == "{"]
        end = self.partner[after] if bracketed else [*braces, stop][0]
        cuts = [each for each in range(after, end) if self.word(each) in ("of", "in")]
        for cut in cuts[:1]:
            over = cut + 1
            names = [self.word(each) for each in range(after, cut)]
            for name in names:
                if name is not None and name not in SECURITY.not_names:
                    self.found.give(self.local(name, at), self.carried(over, end))

    def site(self, act: Act, at: int, held: Held) -> None:
        """Note a site.

        Args:
            act: What it does.
            at: The index of its first token.
            held: What the act is handed.
        """
        self.found.note(Site(self.path, self.lines[at], at, act, self.unit), held)


class TypeScriptFile(TokenFile):
    """One TypeScript file (`.ts`, `.tsx`). A unit is a `function`, a method (a name, brackets and a body), or an
    arrow function, each the outermost. A string's `${…}` is read as code. A name stands for what the file imports
    it as, so `exec` counts where it is `child_process`'s."""
    language: ClassVar[Language] = Language.TYPESCRIPT

    def code(self, text: str) -> str:
        """Make a file's text ready to be read as tokens.

        Args:
            text: The file's text.

        Returns:
            The text itself: `TS_TOKEN` steps over TypeScript's comments, and `lexed` reads what a string fills in.
        """
        return text

    def imports(self, text: str) -> dict[str, str]:
        """Say what each imported name stands for, so `exec` counts where it is `child_process`'s.

        Args:
            text: The file's text.

        Returns:
            Each name bound by a named import (`module.name`), by `* as`, by a default import or by `require`
            (`module`), the `node:` before a module's name left out.
        """
        surface = SurfaceReading(Tokens.of(text)).surface()
        bound = {local: f"{self.module(spec)}.{name}" for local, (spec, name) in surface.imports.items()}
        bound |= {local: self.module(spec) for local, spec in surface.namespaces.items()}
        for at in range(len(self.tokens)):
            earlier, before, after, second, third = at - 2, at - 1, at + 1, at + 2, at + 3
            name, spec = self.word(after), self.text(third)
            if self.word(at) == "import" and name and self.word(second) == "from" and spec:
                bound[name] = self.module(spec)
            name, spec = self.word(earlier), self.text(second)
            if self.word(at) == "require" and self.mark(before) == "=" and spec:
                opened = self.partner.get(earlier, earlier)
                taken = {self.word(each): f"{self.module(spec)}.{self.word(each)}" for each in range(opened, earlier)}
                bound |= {name: self.module(spec)} if name else {local: to for local, to in taken.items() if local}
        return bound

    @staticmethod
    def module(spec: str) -> str:
        """Name the module a specifier stands for.

        Args:
            spec: The specifier, with or without its quotes.

        Returns:
            The specifier without quotes, and without the `node:` Node's own modules may be written with.
        """
        return spec.strip("\"'`").removeprefix("node:")

    def label(self, at: int) -> str:
        """Read the label an argument is written with.

        Args:
            at: The index of the argument's first token.

        Returns:
            Nothing: TypeScript writes an argument with no label.
        """
        return ""

    def place(self, at: int) -> Unit | None:
        """Find the function that starts at a token, or whose `=>` it is.

        Args:
            at: The token's index, outside any unit.

        Returns:
            The unit; None when no function with a body starts there.
        """
        after, before = at + 1, at - 1
        word = self.word(at)
        if self.mark(at) == "=>":
            return self.arrow(at)
        if word is None or self.member(at):
            return None
        keyword = word == "function"
        shaped = self.mark(after) == "(" and word not in SECURITY.not_names and self.word(before) not in (
            "new", "function")
        if not keyword and not shaped:
            return None
        named_at = after + (self.mark(after) == "*")
        named = word if shaped else self.word(named_at)
        name = named or self.assigned(at)
        return self.headed(name, at, keyword)

    def arrow(self, at: int) -> Unit | None:
        """Read the arrow function whose `=>` is at a token.

        Args:
            at: The index of the `=>`.

        Returns:
            The unit: its body the braces after the `=>`, or the expression after it.
        """
        after = at + 1
        first = self.opens(at)
        braced = self.mark(after) == "{" and after in self.partner
        stop = self.partner[after] if braced else self.end(after, len(self.tokens), False)
        names = self.parameters(first)[0] if self.mark(first) == "(" else ((self.word(first) or "",),)
        owner = self.home(first)
        name = self.assigned(first) or f"@{at}"
        named, inside = Reading.member(owner, name) if owner else name, after + braced
        return Unit(named, owner, names, (), first, inside, stop, at)

    def opens(self, arrow: int) -> int:
        """Find where the parameters of an arrow function start.

        Args:
            arrow: The index of its `=>`.

        Returns:
            The index of the `(` that opens them, of the one name there is without brackets, or of the `=>` itself.
        """
        before, earlier, third = arrow - 1, arrow - 2, arrow - 3
        if self.mark(before) == ")" and before in self.partner:
            return self.partner[before]
        typed = self.word(before) is not None and self.mark(earlier) == ":" and self.mark(third) == ")"
        if typed and third in self.partner:
            return self.partner[third]
        return before if self.word(before) is not None else arrow

    def assigned(self, at: int) -> str:
        """Name a function by what it is assigned to.

        Args:
            at: The index of the function's first token.

        Returns:
            The name declared in front of it (`const run = (…) =>`, `const run: Handler = …`), or the name before
            the `=` or the `:` in front of it (`run: function`); empty when there is none.
        """
        last = at - 1
        before = last - (self.word(last) == "async")
        if self.mark(before) not in ("=", ":"):
            return ""
        named, furthest = before - 1, before - 12
        each = named
        while each > max(furthest, 0) and self.mark(each) not in (";", "{", "}", ")", "="):
            declares = each - 1
            if self.word(declares) in ("const", "let", "var"):
                return self.word(each) or ""
            each -= 1
        return self.word(named) or ""

    def marked(self, at: int) -> None:
        """Read a `=>`: the parameters of an arrow function handed to a call are given what that call carries.

        Args:
            at: The mark's index.
        """
        if self.mark(at) == "=>":
            first = self.opens(at)
            names = self.parameters(first)[0] if self.mark(first) == "(" else ((self.word(first) or "",),)
            before = first - 1
            start = first - (self.word(before) == "async")
            flat = [name for group in names for name in group]
            self.handed(start, flat)


class SwiftFile(TokenFile):
    """One Swift file. A unit is a `func`, an `init`, or a computed property (`var name: Type {`), each the
    outermost. The file is read with its comments blanked and each string left as an empty one, the code it fills
    in (`\\(…)`) kept after it (`SwiftStrings`). A name is spelled as it is written: Swift imports a module, and
    names nothing through it."""
    language: ClassVar[Language] = Language.SWIFT

    def code(self, text: str) -> str:
        """Make a file's text ready to be read as tokens.

        Args:
            text: The file's text.

        Returns:
            The text as `SwiftStrings` leaves it.
        """
        return SwiftStrings(text).stripped()

    def imports(self, text: str) -> dict[str, str]:
        """Say what each name the file imports stands for.

        Args:
            text: The file's text.

        Returns:
            Nothing: `import Foundation` brings a module's names in as they are.
        """
        return {}

    def label(self, at: int) -> str:
        """Read the label an argument is written with: `contentsOf` in `Data(contentsOf: url)`.

        Args:
            at: The index of the argument's first token.

        Returns:
            The name before a `:` there; empty for an argument with none.
        """
        after = at + 1
        return (self.word(at) or "") if self.mark(after) == ":" else ""

    def place(self, at: int) -> Unit | None:
        """Find the function that starts at a token.

        Args:
            at: The token's index, outside any unit.

        Returns:
            The unit of a `func`, an `init` or a computed property; None when none with a body starts there.
        """
        after, second, third = at + 1, at + 2, at + 3
        named = self.word(after) or ""
        word = self.word(at)
        if word is None or self.member(at):
            return None
        if word == "var" and self.mark(second) == ":":
            return self.unit_of(named, at, None, self.body(third))
        if word not in ("func", "init"):
            return None
        name = word if word == "init" else named
        return self.headed(name, at, True)

    def marked(self, at: int) -> None:
        """Read a `{` that opens a closure (`{ data, answer in`): its parameters are given what the call it is
        handed to carries. And an `@` before a property wrapper of a command's arguments: the property it
        declares is a value from the command line.

        Args:
            at: The mark's index.
        """
        after, second, reach = at + 1, at + 2, at + 12
        if self.mark(at) == "{":
            first = at + 1
            first = self.partner[first] + 1 if self.mark(first) == "[" and first in self.partner else first
            reach_first = first + 16
            ends = [each for each in range(first, reach_first) if self.word(each) in ("in", "for") or self.mark(
                each) not in ("", ",", "(", ")", ":", "?", "-", ">", "[", "]", ".")]
            head = [*ends, first][0]
            words = [self.word(each) for each in range(first, head)]
            names = [name for name in words if name is not None and name not in SECURITY.not_names]
            if self.word(head) == "in":
                self.handed(at, names)
        elif self.mark(at) == "@" and self.word(after) in SECURITY.command_line_wrappers:
            declared = [each + 1 for each in range(second, reach) if self.word(each) == "var"]
            names = [self.word(each) for each in declared]
            for name in filter(None, names[:1]):
                self.found.give(self.local(name, at), [Origin.COMMAND_LINE])

    def follows(self, at: int) -> bool:
        """Say whether a function handed to a call is written after that call, not in its brackets.

        Args:
            at: The index of the function's first token.

        Returns:
            Whether a call's closing bracket is right before it, or a name is and it is a closure: Swift's
            trailing closure (`orders.forEach { order in`).
        """
        before = at - 1
        return super().follows(at) or (self.word(before) is not None and self.mark(at) == "{")


class Files(ABC):
    """One language's reader of a tree's files: `READERS` keeps one for each language."""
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
    def read(self, tree: Tree) -> Iterator[Reading]:
        """Read each file of the language.

        Args:
            tree: The tree read.

        Returns:
            What each file holds: its sites, and what each slot is given.
        """


class PythonFiles(Files):
    """Python's files, each read by its syntax; a file that does not parse is not read."""
    language: ClassVar[Language] = Language.PYTHON

    def read(self, tree: Tree) -> Iterator[Reading]:
        """Read each file of the language.

        Args:
            tree: The tree read.

        Returns:
            What each file that parses holds.
        """
        texts = {path: tree.texts[path] for path in tree.trees}
        reader = PythonReader(texts, (*tree.import_roots(), "."), parsed=dict(tree.trees))
        for path in self.paths(tree):
            if path in tree.trees:
                yield PythonFile(path, tree.trees[path], reader).read()


class TypeScriptFiles(Files):
    """TypeScript's files, each read by its tokens."""
    language: ClassVar[Language] = Language.TYPESCRIPT

    def read(self, tree: Tree) -> Iterator[Reading]:
        """Read each file of the language.

        Args:
            tree: The tree read.

        Returns:
            What each file holds.
        """
        for path in self.paths(tree):
            yield TypeScriptFile(path, tree.texts[path]).read()


class SwiftFiles(Files):
    """Swift's files, each read by its tokens."""
    language: ClassVar[Language] = Language.SWIFT

    def read(self, tree: Tree) -> Iterator[Reading]:
        """Read each file of the language.

        Args:
            tree: The tree read.

        Returns:
            What each file holds.
        """
        for path in self.paths(tree):
            yield SwiftFile(path, tree.texts[path]).read()


#: Each language's reader of the acts a file does and the values that reach them.
READERS: Mapping[Language, Files] = {
    reader.language: reader for reader in (PythonFiles(), TypeScriptFiles(), SwiftFiles())}


class SecurityArea(Area):
    """Where each dangerous act is done directly, in how many functions, and the outside values that reach it."""
    name: ClassVar[str] = "security"

    def measure(self, tree: Tree) -> list[Measured]:
        """Count each act's sites, places and flows.

        Args:
            tree: The tree read.

        Returns:
            The metrics: `security.<act>_<number>` for each act; `security.flows_from_<origin>`, the flows by
            where they start; and `security.<language>.<number>`, each language's share of all the acts.
        """
        sites: list[Site] = []
        flows: list[Flow] = []
        for language in Language:
            for read in READERS[language].read(tree):
                sites += sorted(read.sites)
                flows += sorted(read.flows())
        return [*self.started(flows), *self.grouped(sites, flows, tree.languages)]

    def started(self, flows: Sequence[Flow]) -> list[Measured]:
        """Count the flows by where they start.

        Args:
            flows: Every flow of the tree.

        Returns:
            `security.flows_from_<origin>` for each origin, never judged.
        """
        out: list[Measured] = []
        for origin in Origin:
            name = f"{self.name}.flows_from_{origin}"
            paths = [flow.path for flow in flows if flow.origin is origin]
            out.append(self.measured(name, Counter(paths), NOT_JUDGED))
        return out

    def grouped(self, sites: Sequence[Site], flows: Sequence[Flow],
                languages: Mapping[str, Language]) -> list[Measured]:
        """Count the sites, the places and the flows of each act, and of each language.

        Args:
            sites: Every site of the tree.
            flows: Every flow of the tree.
            languages: The language each file of the tree is read as.

        Returns:
            `security.<act>_<number>` for each act, and `security.<language>.<number>` for each language's share of
            all the acts. An act that is handed nothing has no flows to count.
        """
        placed = {(site.path, site.place, site.act) for site in sites}
        out: list[Measured] = []
        for group, acts in [*((act, [act]) for act in Act), *((language, list(Act)) for language in Language)]:
            whole = isinstance(group, Act)
            spoken = f"{self.name}.{group}_" if whole else f"{self.name}.{group}."
            counted = {
                Number.SITES: [site.path for site in sites if site.act in acts],
                Number.PLACES: [path for path, _, act in sorted(placed) if act in acts],
                Number.FLOWS: [flow.path for flow in flows if flow.act in acts]}
            for number, paths in counted.items():
                name = f"{spoken}{number}"
                mine = [path for path in paths if whole or languages[path] is group]
                if group is not Act.UNVERIFIED or number is not Number.FLOWS:
                    out.append(self.measured(name, Counter(mine), number.metric))
        return out


if __name__ == "__main__":
    sys.exit(SecurityArea().main(sys.argv[1:]))
