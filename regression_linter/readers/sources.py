"""WHAT A SOURCE FILE IS: code, by its suffix or its name, or a script by its shebang; never a test, prose or
configuration. The suffixes of code and the names of tests are conventions, the package's own."""
from __future__ import annotations

import pathlib

from regression_linter.config import RepoPath


class SourceRule:
    """What a source file is: code, by suffix or name, or a script by its
    shebang; never a test, prose or configuration."""
    #: Code by suffix. Prose (`.md`, `.txt`) and configuration (`.json`, `.toml`, `.yaml`,
    #: `.hcl`, `.conf`) are not source.
    SUFFIXES = frozenset({".py", ".ts", ".tsx", ".js", ".mjs", ".cjs", ".mts", ".swift", ".sh",
                          ".tf", ".tftpl", ".sql", ".css", ".html", ".mako"})
    #: A Dockerfile, by its name or as `<name>.Dockerfile`.
    DOCKERFILE = "Dockerfile"
    #: A file in a directory of one of these names is a test.
    TEST_DIRS = frozenset({"tests", "Tests", "__tests__"})
    #: A file whose name starts or ends so is a test.
    TEST_PREFIXES = ("test_",)
    TEST_ENDINGS = ("_test.py", "_test.sh", ".test.ts", ".test.tsx", ".test.mjs", ".spec.ts",
                    "Tests.swift")
    TEST_NAMES = frozenset({"conftest.py"})
    SHEBANG = b"#!"

    def __init__(self, root: pathlib.Path) -> None:
        self.root = root

    def is_test(self, path: RepoPath) -> bool:
        p = pathlib.PurePosixPath(path)
        return (bool(self.TEST_DIRS & set(p.parts[:-1])) or p.name in self.TEST_NAMES
                or p.name.startswith(self.TEST_PREFIXES) or p.name.endswith(self.TEST_ENDINGS))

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
