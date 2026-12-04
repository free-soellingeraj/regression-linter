"""THE LANGUAGES A TREE IS READ IN, and the paths a Python test names in its strings.

`Language` says, by a file's path, whether it is code of the language and whether it is one of its tests. `Named`
reads a Python test's text for the paths it names in its strings, so a test that reads a file by path is known to
cover it.
"""
from __future__ import annotations

import ast
import pathlib
from collections.abc import Iterator
from enum import StrEnum


class Language(StrEnum):
    PYTHON = "python"
    TYPESCRIPT = "typescript"
    SWIFT = "swift"

    def is_test(self, path: str) -> bool:
        p = pathlib.PurePosixPath(path)
        match self:
            case Language.PYTHON:
                return p.suffix == ".py" and p.name.startswith("test_")
            case Language.TYPESCRIPT:
                return p.name.endswith((".test.ts", ".test.tsx"))
            case Language.SWIFT:
                return p.suffix == ".swift"

    def is_code(self, path: str) -> bool:
        suffix = pathlib.PurePosixPath(path).suffix
        match self:
            case Language.PYTHON:
                return suffix == ".py"
            case Language.TYPESCRIPT:
                return suffix in {".ts", ".tsx", ".mjs", ".js"}
            case Language.SWIFT:
                return suffix == ".swift"


class Named:
    """The paths a Python test names in its strings: each string, and each `/` chain of strings
    (`ROOT / "tools" / "x.py"`) joined."""

    @staticmethod
    def of(text: str) -> frozenset[str]:
        try:
            tree = ast.parse(text)
        except SyntaxError:
            return frozenset()
        found: set[str] = set()
        for node in ast.walk(tree):
            match node:
                case ast.Constant(value=str(value)) if "/" in value or "." in value:
                    found.add(value.strip("/"))
                case ast.BinOp(op=ast.Div()):
                    parts = list(Named.chain(node))
                    if len(parts) > 1:
                        found.add("/".join(parts))
        return frozenset(found)

    @staticmethod
    def chain(node: ast.expr) -> Iterator[str]:
        """The string parts of a `/` chain, left to right; whatever is not a string is skipped."""
        match node:
            case ast.BinOp(left=left, op=ast.Div(), right=right):
                yield from Named.chain(left)
                yield from Named.chain(right)
            case ast.Constant(value=str(value)):
                yield value.strip("/")

    @staticmethod
    def names(named: frozenset[str], path: str) -> bool:
        """Whether a test that names `named` names `path`: whole, or by a tail of two parts or more."""
        return any(n == path or ("/" in n and path.endswith("/" + n)) for n in named)
