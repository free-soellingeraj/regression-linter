"""WHAT A SOURCE FILE IS: code, by its suffix or its name, or a script by its shebang; never a test, prose or
configuration. The suffixes of each language's code and the names of its tests are its config's
(`regression_linter.readers.languages`); those of code and tests in no language the linter reads are conventions, the
package's own (`SOURCES`)."""
from __future__ import annotations

import pathlib

from regression_linter.config import RepoPath
from regression_linter.quality.table import Exclusion
from regression_linter.readers.languages import Language
from regression_linter.settings import SOURCES


class SourceRule:
    """What a source file is: code, by suffix or name, or a script by its
    shebang; never a test, prose or configuration."""
    #: Code by suffix: each language's, and the code in no language the linter reads. Prose (`.md`, `.txt`) and
    #: configuration (`.json`, `.toml`, `.yaml`, `.hcl`, `.conf`) are not source.
    SUFFIXES = SOURCES.source_rule_suffixes | {suffix for language in Language for suffix in language.config.code}
    #: A Dockerfile, by its name or as `<name>.Dockerfile`.
    DOCKERFILE = "Dockerfile"
    #: A test, as patterns (`Exclusion.matches`): a test in any language, and each language's own and their helpers.
    TESTS = (*SOURCES.source_rule_tests,
             *(pattern for language in Language for pattern in language.config.every_test))
    SHEBANG = b"#!"

    def __init__(self, root: pathlib.Path) -> None:
        self.root = root

    def is_test(self, path: RepoPath) -> bool:
        return any(Exclusion.matches(pattern, path) for pattern in self.TESTS)

    def is_code(self, path: RepoPath) -> bool:
        p = pathlib.PurePosixPath(path)
        if p.suffix in self.SUFFIXES or p.name == self.DOCKERFILE \
                or p.suffix == "." + self.DOCKERFILE:
            return True
        if p.suffix:
            return False
        with (self.root / path).open("rb") as f:
            return f.read(len(self.SHEBANG)) == self.SHEBANG

    def is_source(self, path: RepoPath) -> bool:
        return not self.is_test(path) and self.is_code(path)

    @staticmethod
    def top_folder(path: RepoPath) -> RepoPath:
        """`<root>/<folder>`, or the root itself for a file directly in it."""
        parts = pathlib.PurePosixPath(path).parts
        return RepoPath("/".join(parts[:2]) if len(parts) > 2 else parts[0])
