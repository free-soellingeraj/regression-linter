"""THE ANNOTATION MEASURE: the functions of a module that are not fully annotated.

A function or method is fully annotated when every parameter carries an annotation (positional-only, ordinary,
keyword-only, `*args` and `**kwargs` alike) except the leading `self`/`cls` of a method defined directly in a class
body (not a `@staticmethod`), and it has a return annotation; `__init__` is written `-> None`. Every `def` and
`async def` counts, at any depth; lambdas cannot carry annotations and are not counted.

The one exemption: a FastAPI route handler (decorated `<anything>.get/post/put/patch/delete/head/options/trace/
api_route(...)`) is exempt from the return annotation only, because FastAPI reads a route's return annotation as its
response model.

Made to run on any tree, it is handed a parsed module; the floor it kept, its home repository's paths and its
command line are gone. AST only: nothing here imports the code it measures.
"""
from __future__ import annotations

import ast
import dataclasses
import sys
from typing import ClassVar

from quality.area import Area, Measured, Tree
from regression_linter.metrics import NO_SOURCE, NOT_JUDGED, Better, Metric

#: What the count of functions not fully annotated says of itself.
UNANNOTATED = Metric(
    antipattern=None, source=NO_SOURCE, better=Better.LOWER,
    advice="annotate every parameter and the return, `-> None` included; a route handler's return is exempt",
    not_a_fix="an annotation of `Any` or `object` where the type is known")
#: Decorator attributes that make a function a FastAPI HTTP route, whose return annotation
#: FastAPI reads as the response model. Websocket routes are deliberately absent.
ROUTE_VERBS: frozenset[str] = frozenset(
    {"get", "post", "put", "patch", "delete", "head", "options", "trace", "api_route"})


@dataclasses.dataclass(frozen=True)
class Signature:
    """One `def` and what it is missing."""

    path: str
    line: int
    qualname: str
    missing_params: tuple[str, ...]
    missing_return: bool
    route: bool

    @property
    def full(self) -> bool:
        return not self.missing_params and not self.missing_return

    def describe(self) -> str:
        bits = []
        if self.missing_params:
            bits.append("params " + ", ".join(self.missing_params))
        if self.missing_return:
            bits.append("return")
        return f"{self.path}:{self.line} {self.qualname} — missing {' and '.join(bits)}"


def _is_route(fn: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
    for dec in fn.decorator_list:
        if (isinstance(dec, ast.Call) and isinstance(dec.func, ast.Attribute)
                and dec.func.attr in ROUTE_VERBS):
            return True
    return False


def _is_staticmethod(fn: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
    return any((isinstance(d, ast.Name) and d.id == "staticmethod")
               or (isinstance(d, ast.Attribute) and d.attr == "staticmethod")
               for d in fn.decorator_list)


def _signature(fn: ast.FunctionDef | ast.AsyncFunctionDef, path: str, qualname: str,
               is_method: bool) -> Signature:
    a = fn.args
    params = [*a.posonlyargs, *a.args]
    if is_method and not _is_staticmethod(fn) and params and params[0].arg in ("self", "cls"):
        params = params[1:]
    params += a.kwonlyargs
    if a.vararg is not None:
        params.append(a.vararg)
    if a.kwarg is not None:
        params.append(a.kwarg)
    route = _is_route(fn)
    return Signature(
        path=path, line=fn.lineno, qualname=qualname,
        missing_params=tuple(p.arg for p in params if p.annotation is None),
        missing_return=fn.returns is None and not route,
        route=route,
    )


def scan_tree(tree: ast.Module, path: str) -> list[Signature]:
    """Every `def` in one parsed module, in source order.

    Args:
        tree: The module's syntax tree.
        path: The module's path, as findings name it.

    Returns:
        Each function's signature and what it is missing.
    """
    out: list[Signature] = []

    def walk(node: ast.AST, prefix: str, in_class: bool) -> None:
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                qual = f"{prefix}{child.name}"
                out.append(_signature(child, path, qual, in_class))
                walk(child, f"{qual}.<locals>.", False)
            elif isinstance(child, ast.ClassDef):
                walk(child, f"{prefix}{child.name}.", True)
            else:
                # if/try/with blocks inside a class body are still the class body.
                walk(child, prefix, in_class)

    walk(tree, "", False)
    out.sort(key=lambda s: s.line)
    return out


def scan_source(source: str, path: str) -> list[Signature]:
    """Every `def` in one module's source, in source order. Raises SyntaxError loudly."""
    return scan_tree(ast.parse(source, filename=path), path)


class AnnotationsArea(Area):
    """Each Python module's functions, and those not fully annotated."""
    name: ClassVar[str] = "annotations"

    def measure(self, tree: Tree) -> list[Measured]:
        """Count each module's functions, and those not fully annotated.

        Args:
            tree: The tree read.

        Returns:
            The two metrics.
        """
        functions: dict[str, int] = {}
        unannotated: dict[str, int] = {}
        for path, parsed in tree.trees.items():
            signatures = scan_tree(parsed, path)
            functions[path] = len(signatures)
            unannotated[path] = sum(not signature.full for signature in signatures)
        return [Area.measured(f"{self.name}.functions", functions, NOT_JUDGED),
                Area.measured(f"{self.name}.unannotated", unannotated, UNANNOTATED)]


if __name__ == "__main__":
    sys.exit(AnnotationsArea().main(sys.argv[1:]))
