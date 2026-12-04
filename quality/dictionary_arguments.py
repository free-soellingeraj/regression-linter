"""DICTIONARY ARGUMENTS: every parameter typed as a dictionary.

A dictionary handed to a function is a domain model with no name: nothing says which keys it has, and nothing checks
them. A parameter is counted when its annotation names a dictionary type anywhere in it (`DICTIONARIES`): alone,
beside `None`, or inside a list, a tuple or an iterable. Every `def` and `async def` of a module counts, at any
depth; `*args` and `**kwargs` are not parameters here.

Each is one of three kinds (`Kind`), by the outermost dictionary its annotation names:
  * NO SHAPE: no key or value is said (`dict`, `Iterable[dict]`), or its keys are text and its values are loose
    (`LOOSE`: text, numbers, `Any`, `object`, and lists and dictionaries of them). This is the one that stands in
    for a model.
  * BY TEXT: its keys are text and each value is a type of ours (`dict[str, OrderRow]`): rows found by a text.
  * BY KEY: it is keyed by an id, a closed set or a tuple (`Mapping[OrderId, Total]`): a look-up.

Made to run on any tree, it is handed a parsed module; its record and command line are gone. AST only.
"""
from __future__ import annotations

import ast
import sys
from collections import Counter, defaultdict
from collections.abc import Iterator
from enum import StrEnum
from typing import ClassVar

from quality.area import Area, Measured, Tree
from regression_linter.floors import Frozen
from regression_linter.metrics import NO_SOURCE, NOT_JUDGED, Better, Metric

#: What the count of parameters typed as a dictionary with no shape says of itself.
NO_SHAPE = Metric(
    antipattern=None, source=NO_SOURCE, better=Better.LOWER,
    advice="say the shape: a model with named, typed fields in place of the dictionary",
    not_a_fix="a type alias for the same dictionary, or `Mapping[str, Any]` in place of `dict`")

#: The names a dictionary type is written under.
DICTIONARIES = frozenset({"dict", "Dict", "Mapping", "MutableMapping", "OrderedDict", "defaultdict",
                          "MappingProxyType"})
#: What a value is when it says no shape of ours: text, numbers, anything at all, and containers of them.
LOOSE = frozenset({"Any", "object", "str", "int", "float", "bool", "bytes", "None", "list", "List", "tuple",
                   "Tuple", "set", "frozenset", "Sequence", "Iterable", *DICTIONARIES})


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
                # The type a text key is written as.
                if cls.name(key) != "str":
                    return Kind.BY_KEY
                return Kind.NO_SHAPE if cls.names(value) <= LOOSE else Kind.BY_TEXT
            case _:
                return Kind.NO_SHAPE                                 # no key and value said




def read(tree: ast.Module, path: str) -> Iterator[Taken]:
    """Find every parameter of one parsed module typed as a dictionary.

    Args:
        tree: The module's syntax tree.
        path: The module's path, as findings name it.

    Returns:
        Each such parameter, in the order of the module's lines.
    """
    functions = [node for node in ast.walk(tree) if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))]
    for function in sorted(functions, key=lambda each: each.lineno):
        for parameter in (*function.args.posonlyargs, *function.args.args, *function.args.kwonlyargs):
            found = None if parameter.annotation is None else Annotation.dictionary(parameter.annotation)
            if parameter.annotation is not None and found is not None:
                yield Taken(path=path, line=function.lineno, function=function.name, parameter=parameter.arg,
                            annotation=ast.unparse(parameter.annotation), kind=Annotation.kind(found))


class DictionariesArea(Area):
    """The parameters of each Python module typed as a dictionary, by kind."""
    name: ClassVar[str] = "dictionaries"

    def measure(self, tree: Tree) -> list[Measured]:
        """Count each module's parameters typed as a dictionary, by kind.

        Args:
            tree: The tree read.

        Returns:
            The metrics: no shape (judged), keyed by text and keyed by an id (context).
        """
        taken: dict[Kind, Counter[str]] = defaultdict(Counter)
        for path, parsed in tree.trees.items():
            for each in read(parsed, path):
                taken[each.kind][each.path] += 1
        return [Area.measured(f"{self.name}.no_shape", taken[Kind.NO_SHAPE], NO_SHAPE),
                Area.measured(f"{self.name}.by_text", taken[Kind.BY_TEXT], NOT_JUDGED),
                Area.measured(f"{self.name}.by_key", taken[Kind.BY_KEY], NOT_JUDGED)]


if __name__ == "__main__":
    sys.exit(DictionariesArea().main(sys.argv[1:]))
