"""TYPE VARIABLES THAT TIE NOTHING TOGETHER.

A type variable earns its place in one of three ways, each read from the source:

    def read(reply: bytes, kind: type[T]) -> T: ...             # it ties what a function takes to what it gives
    class Repository(Generic[M]): ...    Repository[Order]      # it is a part of a class others name with a type
    Ordered = Annotated[frozenset[T], ...]    Ordered[Customer]   # the same, for a type that is given a name

One that does none of these stands for its bound and nothing more, and the bound is clearer to read:

    Client = TypeVar("Client")
    def guard(client: Client) -> int: ...        # says `client: object`, by a detour

A class is "named with a type" when something written somewhere subscripts its name with a real type, or with
another class's type variable that itself earns its place. A class naming itself with its own variable is no such
thing. The reading is by name. Made to run on any tree, it is handed
every parsed module at once.
"""
from __future__ import annotations

import ast
import operator
import sys
from collections import Counter
from collections.abc import Iterator, Mapping, Sequence
from enum import StrEnum
from typing import ClassVar, NamedTuple

from quality.area import Area, Measured, Tree
from regression_linter.metrics import NO_SOURCE, Better, Metric
from regression_linter.settings import AREAS, TYPE_VARIABLES

#: What the count of type variables that tie nothing says of itself.
TIE_NOTHING = Metric(
    antipattern=None, source=NO_SOURCE, better=Better.LOWER,
    advice="write the type it stands for (its bound, or `object`) where it is used, and delete it",
    not_a_fix="a second use of the variable in a signature that ties nothing it did not already")



class Earns(StrEnum):
    """How a type variable earns its place."""
    FUNCTION = "ties what a function takes or gives, in two places of one signature"
    CLASS = "a part of a class that is named with a type"
    NAMED_TYPE = "a part of a named type that is used with a type"


class TypeVariable(NamedTuple):
    """One type variable, where it is declared, and every way it earns its place: none, and it is a fault."""
    path: str
    line: int
    name: str
    declared: str
    earns: tuple[Earns, ...]

    @property
    def said(self) -> str:
        return (f"{self.path}:{self.line}: `{self.name} = {self.declared}` ties nothing together: write the "
                "type it stands for (its bound, or `object`) where it is used, and delete it")


class Source(NamedTuple):
    """One Python file, parsed."""
    path: str
    text: str
    tree: ast.Module


class Naming(NamedTuple):
    """One place a name is subscripted: with a real type (`real`), or with nothing but type variables, each by
    the file it is written in and its name (`through`)."""
    real: bool
    through: frozenset[tuple[str, str]]


class TypeVariables:
    """Every type variable the repository declares, and whether each earns its place."""
    #: What declares one.
    MAKERS: ClassVar[frozenset[str]] = TYPE_VARIABLES.type_variables_makers

    def __init__(self, sources: Sequence[Source]) -> None:
        self.sources = sources
        self.declared = {(source.path, name): (line, how) for source in sources for name, line, how in self._declared(source)}
        #: Every type variable's name, whichever file declares it: a slot that holds only these names no real type.
        self.variable_names = frozenset(name for _path, name in self.declared)
        self.namings = self._namings()

    def _namings(self) -> Mapping[str, list[Naming]]:
        """Each name something subscripts, with every such naming: whether its slot holds a real type, and
        otherwise which type variables of the file it is written in stand there. A class naming itself is left
        out (the module's note)."""
        found: dict[str, list[Naming]] = {}
        for source in self.sources:
            spans = [(node.name, node.lineno, node.end_lineno or node.lineno)
                     for node in ast.walk(source.tree) if isinstance(node, ast.ClassDef)]
            for node in ast.walk(source.tree):
                name = self._called(node.value) if isinstance(node, ast.Subscript) else None
                if name is None or not isinstance(node, ast.Subscript):
                    continue                     # no subscript, or one of a call or of another subscript: no class
                if any(name == cls_name and first <= node.lineno <= last for cls_name, first, last in spans):
                    continue
                slot = self._names(node.slice)
                real = any(each not in self.variable_names for each in slot)
                found.setdefault(name, []).append(Naming(
                    real=real, through=frozenset() if real else frozenset((source.path, each) for each in slot)))
        return found

    @staticmethod
    def _called(node: ast.expr) -> str | None:
        """The name `node` is, plain or after a dot (`Repository`, `base.Repository`); None for anything else."""
        if isinstance(node, ast.Name):
            return node.id
        return node.attr if isinstance(node, ast.Attribute) else None

    @staticmethod
    def _names(node: ast.AST | None) -> list[str]:
        """Every name written under `node`, a name written as text in an annotation included."""
        if node is None:
            return []
        found = []
        for each in ast.walk(node):
            if isinstance(each, ast.Name):
                found.append(each.id)
            elif isinstance(each, ast.Constant) and isinstance(each.value, str) and each.value.isidentifier():
                found.append(each.value)
        return found

    @classmethod
    def _signature(cls, function: ast.FunctionDef | ast.AsyncFunctionDef) -> list[ast.expr | None]:
        """Each place of a function's signature that says a type: every argument's, and what it gives back."""
        args = function.args
        every = [*args.posonlyargs, *args.args, *args.kwonlyargs, *(a for a in (args.vararg, args.kwarg) if a is not None)]
        return [*(each.annotation for each in every), function.returns]

    def _declared(self, source: Source) -> Iterator[tuple[str, int, str]]:
        """Each type variable `source` declares at its top: its name, its line, and how it is declared."""
        for node in source.tree.body:
            if not (isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name)
                    and isinstance(node.value, ast.Call)):
                continue
            maker = self._called(node.value.func)
            if maker in self.MAKERS:
                yield node.targets[0].id, node.lineno, ast.get_source_segment(source.text, node.value) or str(maker)

    def _classes(self, source: Source, name: str) -> list[ast.ClassDef]:
        """The classes of `source` that `name` is a part of: each whose bases say it."""
        return [node for node in ast.walk(source.tree) if isinstance(node, ast.ClassDef)
                and any(name in self._names(base) for base in node.bases)]

    def _by_itself(self, source: Source, name: str) -> set[Earns]:
        """The ways `name`, declared in `source`, earns its place that need no other variable to have earned
        its own: a function it ties, a named type it is part of, a class named with a real type."""
        classes = self._classes(source, name)
        inside = [(each.lineno, each.end_lineno or each.lineno) for each in classes]
        earns = set()
        if any(naming.real for each in classes for naming in self.namings.get(each.name, [])):
            earns.add(Earns.CLASS)
        for node in ast.walk(source.tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                places = sum(1 for place in self._signature(node) if name in self._names(place))
                if places >= 2 and not any(first <= node.lineno <= last for first, last in inside):
                    earns.add(Earns.FUNCTION)
        for node in source.tree.body:
            if (isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name)
                    and isinstance(node.value, ast.Subscript) and name in self._names(node.value)
                    and any(naming.real for naming in self.namings.get(node.targets[0].id, []))):
                earns.add(Earns.NAMED_TYPE)
        return earns

    def all(self) -> list[TypeVariable]:
        """Every type variable declared, in the order of its file and line, with every way it earns its
        place. A class named only with another's variable counts once that variable has earned its own, so
        the reading goes round until a round adds nothing."""
        by_path = {source.path: source for source in self.sources}
        earned = {key: self._by_itself(by_path[key[0]], key[1]) for key in self.declared}
        added = True
        while added:
            added = False
            for (path, name), earns in earned.items():
                if Earns.CLASS in earns:
                    continue
                through = [naming.through for each in self._classes(by_path[path], name)
                           for naming in self.namings.get(each.name, [])]
                if any(any(earned.get(other) for other in variables) for variables in through):
                    earns.add(Earns.CLASS)
                    added = True
        return sorted((TypeVariable(path=path, line=line, name=name, declared=how, earns=tuple(sorted(earned[path, name])))
                       for (path, name), (line, how) in self.declared.items()), key=operator.attrgetter("path", "line"))

    def faults(self) -> list[TypeVariable]:
        """Each that ties nothing together."""
        return [each for each in self.all() if not each.earns]

    def by_way(self) -> Mapping[Earns, int]:
        """How many earn their place each way: what a check that reads nothing would show as zeros."""
        return {way: sum(1 for each in self.all() if way in each.earns) for way in Earns}



class TypeVariablesArea(Area):
    """The type variables that tie nothing together, read from every Python module at once."""
    name: ClassVar[str] = AREAS.type_variables

    def measure(self, tree: Tree) -> list[Measured]:
        """Find each type variable that ties nothing.

        Args:
            tree: The tree read.

        Returns:
            The metric, each file's share the number it declares.
        """
        typed = TypeVariables([Source(path=path, text=tree.texts[path], tree=parsed)
                               for path, parsed in tree.trees.items()])
        faults = Counter(fault.path for fault in typed.faults())
        return [Area.measured(f"{self.name}.tie_nothing", faults, TIE_NOTHING)]


if __name__ == "__main__":
    sys.exit(TypeVariablesArea().main(sys.argv[1:]))
