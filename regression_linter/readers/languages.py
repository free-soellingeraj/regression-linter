"""THE LANGUAGES A TREE IS READ IN, each with its config, and the paths a Python test names in its strings.

`Language` is the set of them, and `CONFIGS` gives each its config: its group of `regression_linter.settings`
(`Language.SWIFT.config` is `SWIFT`). The config says the suffixes of the language's files, what its tests are
called and what of it is left out, so `Language` answers, by a file's path alone, which language measures it
(`measured`), which language's code it is (`of`), and whether it is one of the language's tests (`is_test`).

ANOTHER LANGUAGE is a member here, its group in the settings, and its line in `CONFIGS`: its files are then read and
counted, its tests left out, and its files classed where a change is read. A measure that reads a language's syntax has
one reader for each language it reads, kept by language (`regression_linter.quality.structure_ratchet.LEXERS`,
`DEFAULTS` and `MODELS`, `regression_linter.quality.coupling_metrics.COMPONENTS`,
`regression_linter.quality.made_of.BRACED`, `regression_linter.quality.change_spread.READINGS`): a language with no
reader there is not read by that measure.

`Named` reads a Python test's text for the paths it names in its strings, so a test that reads a file by path is
known to cover it.
"""
from __future__ import annotations

import ast
import fnmatch
import pathlib
from collections.abc import Iterator, Mapping
from enum import StrEnum

from regression_linter.settings import PYTHON, SWIFT, TYPESCRIPT, LanguageSettings


class Language(StrEnum):
    PYTHON = "python"
    TYPESCRIPT = "typescript"
    SWIFT = "swift"

    @property
    def config(self) -> LanguageSettings:
        """The language's config: its group of the settings."""
        return CONFIGS[self]

    def is_test(self, path: str) -> bool:
        """Say whether a file under a folder of the language's tests is one of them.

        Args:
            path: The file.

        Returns:
            Whether it is a file of the language that its test runner calls a test: by its name, or any file of the
            language when the runner goes by no name.
        """
        p, config = pathlib.PurePosixPath(path), self.config
        named = [fnmatch.fnmatchcase(p.name, pattern) for pattern in config.tests]
        return p.suffix in config.suffixes and (any(named) or not named)

    def is_code(self, path: str) -> bool:
        return pathlib.PurePosixPath(path).suffix in self.config.code

    @staticmethod
    def measured(path: str) -> Language | None:
        """The language a file is measured as.

        Args:
            path: The file.

        Returns:
            The language whose `suffixes` hold the file's; None for a file no language measures.
        """
        suffix = pathlib.PurePosixPath(path).suffix
        for language in Language:
            if suffix in language.config.suffixes:
                return language
        return None

    @staticmethod
    def of(path: str) -> Language | None:
        """The language a file's code is written in.

        Args:
            path: The file.

        Returns:
            The first language whose code the file is, by its suffix; None for a file in none.
        """
        for language in Language:
            if language.is_code(path):
                return language
        return None


#: Each language's config.
CONFIGS: Mapping[Language, LanguageSettings] = {Language.PYTHON: PYTHON, Language.TYPESCRIPT: TYPESCRIPT,
                                                Language.SWIFT: SWIFT}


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
