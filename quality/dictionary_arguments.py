"""DICTIONARY ARGUMENTS: every parameter typed as a dictionary, counted, and the ones with no shape held.

The owner, 2026-12-02: "any argument type definition that's a dictionary should be flagged, we should be counting
those up because those tend to be bad". A dictionary handed to a function is a domain model with no name: nothing
says which keys it has, nothing checks them, and `tools/ci/quality/representation_count.py` cannot see it (its own header: "a
shape with no name").

A PARAMETER IS COUNTED when its annotation names a dictionary type anywhere in it (`DICTIONARIES`): alone, beside
`None`, or inside a list, a tuple or an iterable. Every `def` and `async def` of a module counts, at any depth.
`*args` and `**kwargs` are not parameters here: what they pass on is CLAUDE.md's rule on `**kwargs`, another one.

EACH IS ONE OF THREE KINDS (`Kind`), by the outermost dictionary its annotation names:
  * NO SHAPE: no key or value is said (`dict`, `Iterable[dict]`), or its keys are text and its values are loose
    (`LOOSE`: text, numbers, `Any`, `object`, and lists and dictionaries of them). This is the one that stands in
    for a model.
  * BY TEXT: its keys are text and each value is a type of ours (`dict[str, HandleRow]`): rows found by a text.
  * BY KEY: it is keyed by an id, a closed set or a tuple (`Mapping[NodeId, Operations]`): a look-up.

THE POPULATION is the annotation ratchet's own (`tools/ci/quality/annotation_ratchet.py`): every Python file under `tools/`
but its tests, and every code file of the minimum's manifest. Derived, never listed.

THE RECORD, `tools/ci/quality/dictionary_arguments.json`, holds each module that has any and its count of each kind.
  * NO SHAPE may only fall, module by module: a rise is red, a module the record does not hold starts at none,
    and `--write` refuses to raise it. Say the shape instead: the table's model
    (`prototypes/node/node/domains/tables.py`), or a model of the application's `domains.py`.
  * BY TEXT and BY KEY are measures: held to the tree and written again as they move, never refused.
`tools/ci/tests/test_dictionary_arguments.py` holds the tree to the record; `python -m tools.ci.generators.regen --write` writes it with
every other bookkeeping file:

    prototypes/server/.venv/bin/python -m tools.ci.quality.dictionary_arguments                 # held against the record
    prototypes/server/.venv/bin/python -m tools.ci.generators.regen --write                        # lowers it; refuses a rise
    prototypes/server/.venv/bin/python -m tools.ci.quality.dictionary_arguments --report        # every one, by file and line

WHAT IT CANNOT SEE: a dictionary a function RETURNS (282 on the day this was written, against 231 taken); a
parameter with no annotation (the annotation ratchet's); a dictionary under another name (`Json = dict[str, object]`
used as `payload: Json`); and TypeScript's and Swift's (`Record<string, …>`, `[String: Any]`).

AST only. Nothing here imports the application.
"""
from __future__ import annotations

import ast
import pathlib
import sys
from collections import Counter
from collections.abc import Iterator, Sequence
from enum import StrEnum

from tools.ci.quality.annotation_ratchet import population
from tools.ci.quality.floor_record import Finding, Floor, Frozen, Kept, Standing
from tools.ci.quality.minimum_set import Manifest
from tools.ci.generators.regen import VENV_PYTHON
from tools.ci.root import ON_A_FALL, REPO

RECORD = "tools/ci/quality/dictionary_arguments.json"
#: The one command that writes the record again, with every other bookkeeping file.
LOCK_IN = f"{VENV_PYTHON} -m tools.ci.generators.regen --write"
FALLEN = ON_A_FALL.format(command=LOCK_IN)
#: The names a dictionary type is written under.
DICTIONARIES = frozenset({"dict", "Dict", "Mapping", "MutableMapping", "OrderedDict", "defaultdict",
                          "MappingProxyType"})
#: What a value is when it says no shape of ours: text, numbers, anything at all, and containers of them.
LOOSE = frozenset({"Any", "object", "str", "int", "float", "bool", "bytes", "None", "list", "List", "tuple",
                   "Tuple", "set", "frozenset", "Sequence", "Iterable", *DICTIONARIES})
#: The type a text key is written as.
TEXT = "str"


class Kind(StrEnum):
    """What a dictionary parameter is, by its keys and values (the header's three)."""
    NO_SHAPE = "no_shape"
    BY_TEXT = "by_text"
    BY_KEY = "by_key"


class Taken(Frozen):
    """One parameter typed as a dictionary: where, of which function, and as written."""
    path: str
    line: int
    function: str
    parameter: str
    annotation: str
    kind: Kind

    def said(self) -> str:
        return f"{self.path}:{self.line} {self.function}({self.parameter}: {self.annotation})"


class Annotation:
    """What an annotation's syntax says, as far as this count reads it."""

    @staticmethod
    def name(node: ast.expr) -> str | None:
        """Read the name a type is written under.

        Args:
            node: One piece of an annotation.

        Returns:
            `dict` for `dict`, `Mapping` for `typing.Mapping`; None for what is no name.
        """
        match node:
            case ast.Name(id=name):
                return name
            case ast.Attribute(attr=name):
                return name
            case _:
                return None

    @classmethod
    def names(cls, node: ast.expr) -> frozenset[str]:
        """List every type name written in a piece of an annotation.

        Args:
            node: The piece read, with everything inside it.

        Returns:
            The names, a module's prefix left out, with `None` where it is written.
        """
        found: set[str] = set()
        waiting: list[ast.AST] = [node]
        while waiting:
            match waiting.pop():
                case ast.Attribute(attr=name):
                    found.add(name)                                  # `typing.Any` is `Any`: the prefix is no type
                case ast.Name(id=name):
                    found.add(name)
                case ast.Constant(value=None):
                    found.add("None")
                case other:
                    waiting.extend(ast.iter_child_nodes(other))
        return frozenset(found)

    @classmethod
    def dictionary(cls, node: ast.expr) -> ast.expr | None:
        """Find the outermost dictionary type an annotation names.

        Args:
            node: The whole annotation of a parameter.

        Returns:
            That dictionary type as written, or None when the annotation names none.
        """
        waiting: list[ast.AST] = [node]
        while waiting:
            each = waiting.pop(0)
            match each:
                case ast.Subscript(value=head) if cls.name(head) in DICTIONARIES:
                    return each
                case ast.Name() | ast.Attribute() if cls.name(each) in DICTIONARIES:
                    return each
                case ast.Attribute():
                    continue                                         # a module's prefix names no type
                case _:
                    waiting.extend(ast.iter_child_nodes(each))
        return None

    @classmethod
    def kind(cls, dictionary: ast.expr) -> Kind:
        """Say which of the three kinds a dictionary type is.

        Args:
            dictionary: A dictionary type as an annotation writes it (`Annotation.dictionary`).

        Returns:
            Its kind, by its keys and its values.
        """
        match dictionary:
            case ast.Subscript(slice=ast.Tuple(elts=[key, value])):
                if cls.name(key) != TEXT:
                    return Kind.BY_KEY
                return Kind.NO_SHAPE if cls.names(value) <= LOOSE else Kind.BY_TEXT
            case _:
                return Kind.NO_SHAPE                                 # no key and value said


class Census:
    """One tree's parameters typed as a dictionary."""

    def __init__(self, root: pathlib.Path, paths: Sequence[pathlib.Path]) -> None:
        """Name the files read.

        Args:
            root: The repository's folder, which each path is written from.
            paths: The Python files to read.
        """
        self.root = root
        self.paths = tuple(sorted(paths))

    @classmethod
    def of_tree(cls) -> Census:
        """The annotation ratchet's population, in this checkout."""
        return cls(REPO, [*population(), *Manifest.load().absolute(".py")])

    @staticmethod
    def read(source: str, path: str) -> Iterator[Taken]:
        """Find every parameter of one module typed as a dictionary.

        Args:
            source: The module's text.
            path: The module's path, as findings name it.

        Returns:
            Each such parameter, in the order of the module's lines.
        """
        functions = [node for node in ast.walk(ast.parse(source, filename=path))
                     if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))]
        for function in sorted(functions, key=lambda each: each.lineno):
            for parameter in (*function.args.posonlyargs, *function.args.args, *function.args.kwonlyargs):
                found = None if parameter.annotation is None else Annotation.dictionary(parameter.annotation)
                if parameter.annotation is not None and found is not None:
                    yield Taken(path=path, line=function.lineno, function=function.name, parameter=parameter.arg,
                                annotation=ast.unparse(parameter.annotation), kind=Annotation.kind(found))

    def taken(self) -> tuple[Taken, ...]:
        found: list[Taken] = []
        for path in dict.fromkeys(self.paths):
            key = path.resolve().relative_to(self.root.resolve()).as_posix()
            found.extend(self.read(path.read_text(encoding="utf-8"), key))
        return tuple(found)


class Record(Kept):
    """What `tools/ci/quality/dictionary_arguments.json` holds: each module that has any, and its count of each kind."""
    modules: dict[str, dict[Kind, int]]

    @classmethod
    def of(cls, taken: Sequence[Taken]) -> Record:
        """Count what was found, module by module.

        Args:
            taken: Every parameter typed as a dictionary.

        Returns:
            The record of a tree that holds them.
        """
        counts: dict[str, Counter[Kind]] = {}
        for each in taken:
            counts.setdefault(each.path, Counter())[each.kind] += 1
        return cls(modules={path: {kind: count[kind] for kind in Kind} for path, count in sorted(counts.items())})

    def dump(self, path: pathlib.Path) -> None:
        """Write the record to its file.

        Args:
            path: The record's file.
        """
        path.write_text(self.text(), encoding="utf-8")

    def held(self, path: str, kind: Kind) -> int:
        """Count what the record holds for one module.

        Args:
            path: The module.
            kind: The kind counted.

        Returns:
            How many, and none for a module the record does not hold.
        """
        return self.modules.get(path, {}).get(kind, 0)

    def total(self, kind: Kind) -> int:
        """Count one kind over every module.

        Args:
            kind: The kind counted.

        Returns:
            How many the record holds in all.
        """
        return sum(counts.get(kind, 0) for counts in self.modules.values())


class Verdict(Standing):
    """How the tree stands against the record (`floor_record.Standing`): a module with more parameters of no
    shape than its record is a rise; its look-ups are a measure."""

    @classmethod
    def of(cls, taken: Sequence[Taken], record: Record) -> Verdict:
        """Judge a tree against its record.

        Args:
            taken: Every parameter typed as a dictionary in the tree.
            record: What the record's file holds.

        Returns:
            Each module that does not stand as recorded, with what to say of it.
        """
        now = Record.of(taken)
        found: list[tuple[Finding, str]] = []
        for path in sorted({*now.modules, *record.modules}):
            have, floor = now.held(path, Kind.NO_SHAPE), record.held(path, Kind.NO_SHAPE)
            if have > floor:
                named = [f"    {each.said()}" for each in taken if each.path == path and each.kind is Kind.NO_SHAPE]
                found.append((Finding.ROSE, "\n".join([
                    f"ROSE {path}: {have} parameters are a dictionary with no shape, the record holds {floor}. "
                    "Say the shape: the table's model, or a model of the application's domains.py:", *named])))
            elif have < floor:
                found.append((Finding.FELL, f"FELL {path}: {floor} -> {have} with no shape. {FALLEN}"))
            elif now.modules.get(path) != record.modules.get(path):
                found.append((Finding.COUNTED, f"COUNTED {path}: its look-ups moved; {LOCK_IN}"))
        return cls(findings=tuple(found))


class Cli:
    """`python -m tools.ci.quality.dictionary_arguments [--write | --init | --report]`."""

    @staticmethod
    def report(taken: Sequence[Taken]) -> Iterator[str]:
        """Say what was found, as a person reads it.

        Args:
            taken: Every parameter typed as a dictionary.

        Returns:
            The totals, then each parameter under its kind.
        """
        record = Record.of(taken)
        yield (f"{len(taken)} parameters are typed as a dictionary, in {len(record.modules)} modules: "
               + ", ".join(f"{kind.value} {record.total(kind)}" for kind in Kind))
        for kind in Kind:
            yield f"\n{kind.value} ({record.total(kind)})"
            yield from (f"  {each.said()}" for each in taken if each.kind is kind)

    @staticmethod
    def main(argv: Sequence[str], root: pathlib.Path = REPO, census: Census | None = None) -> int:
        """Run the command line.

        Args:
            argv: The arguments after the program's name.
            root: The folder the record is kept under; a test passes its own.
            census: The files to read; a test passes its own.

        Returns:
            The exit code.
        """
        args = Floor.parser((__doc__ or "").splitlines()[0], "print every one, by its kind").parse_args(argv)
        taken = (census or Census.of_tree()).taken()
        floor = Floor(root / RECORD, RECORD, "Say the shape instead.")
        return floor.answer(report=args.report, init=args.init, write=args.write, lines=Cli.report(taken),
                            now=Record.of(taken),
                            standing=Verdict.of(taken, Record.load(floor.path)) if floor.standing() else None)


if __name__ == "__main__":
    sys.exit(Cli.main(sys.argv[1:]))
