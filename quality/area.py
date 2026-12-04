"""A QUALITY AREA: what every part of the regression data is, written once.

Each area is one file of `quality/` with one class that extends `Area`: its `name` (the part's name on the command
line) and `measure(tree)`, which reads the files of a tree and returns the area's metrics, writing nothing. What
every area does alike is here: the reader of a tree (`Tree`: one `git ls-files`, each file read once and each Python
file parsed once, and the repository's settings), the data's shape and text (`RegressionData`, `text`), and the
command line (`Area.main`): `python -m quality.<area> [ROOT]` prints the area's data as JSON on standard output,
ROOT being the folder measured (default: the root of the repository the current folder is in). `rlint` runs one area,
or every area of `Area.registry()` over one shared `Tree`.

WHAT IS READ. The files git tracks under the folder that are Python, TypeScript or Swift, less what is left out, in
one place, as ruff leaves files out (`Exclusion`): by default (`DEFAULT_EXCLUSION`) tests and their helpers,
migrations, type declaration files, and the files `.gitattributes` marks `linguist-generated`. No area leaves out
anything else. A Python file that does not parse is named in `unparsed` and read by no area.

SETTINGS. None are needed. A repository may say more in its `pyproject.toml`, under `[tool.regression-linter]`:
`exclude`, which replaces the default list; `extend-exclude`, which adds to it; and any other key is an area's own,
read by that area (`Settings.table`).
"""
from __future__ import annotations

import argparse
import ast
import fnmatch
import importlib
import json
import pathlib
import subprocess
import sys
import tomllib
from abc import ABC, abstractmethod
from collections.abc import Iterator, Mapping, Sequence
from typing import ClassVar

from pydantic import Field

from regression_linter.floors import Frozen
from regression_linter.metrics import Metric
from regression_linter.readers.languages import Language

#: The files read, by suffix.
SUFFIXES: Mapping[str, Language] = {".py": Language.PYTHON, ".ts": Language.TYPESCRIPT,
                                    ".tsx": Language.TYPESCRIPT, ".swift": Language.SWIFT}
#: The table of `pyproject.toml` a repository's settings are in.
TABLE = "regression-linter"
PYPROJECT = "pyproject.toml"
#: The keys of that table that say what is left out, as ruff names them.
EXCLUDE = "exclude"
EXTEND_EXCLUDE = "extend-exclude"
#: The attribute `.gitattributes` marks a generated file with.
GENERATED = "linguist-generated"
#: The name every area's class extends, as the registry reads it in a file's syntax.
BASE = "Area"


class Exclusion(Frozen):
    """What every area leaves out: paths that match a pattern, and, where `generated` holds, the files
    `.gitattributes` marks `linguist-generated`. A pattern ending in `/` is a folder: one of that name at any depth,
    or the path from the root it spells when it holds a `/` of its own. Any other pattern is a glob of the file's
    name, or of its whole path when it holds a `/`."""
    patterns: tuple[str, ...]
    generated: bool

    def leaves_out(self, path: str) -> bool:
        """Say whether a file is left out by a pattern.

        Args:
            path: The file, from the repository's root.

        Returns:
            True when a pattern matches it.
        """
        return any(Exclusion.matches(pattern, path) for pattern in self.patterns)

    @staticmethod
    def matches(pattern: str, path: str) -> bool:
        """Say whether one pattern matches a file.

        Args:
            pattern: The pattern.
            path: The file, from the repository's root.

        Returns:
            Whether it matches, by the class's rule.
        """
        parts = pathlib.PurePosixPath(path).parts
        folder = pattern.removesuffix("/")
        if pattern.endswith("/"):
            return path.startswith(pattern) if "/" in folder else folder in parts[:-1]
        return fnmatch.fnmatchcase(path if "/" in pattern else parts[-1], pattern)


#: What the numbers leave out by default, as ruff's `exclude` is: tests and their helpers, migrations, type
#: declaration files, and generated files. A repository's `exclude` replaces it; its `extend-exclude` adds to it.
#: What git ignores is never read: the tree is the files git tracks.
DEFAULT_EXCLUSION = Exclusion(
    patterns=("tests/", "test/", "__tests__/", "Tests/", "testing/", "test_*.py", "*_test.py", "conftest.py",
              "*.test.ts", "*.test.tsx", "*.spec.ts", "*.spec.tsx", "*Tests.swift", "migrations/", "*.d.ts"),
    generated=True)


class Settings(Frozen):
    """What a repository says of itself, in its `pyproject.toml` under `[tool.regression-linter]`: what every area
    leaves out, and the whole table, each area reading its own key of it."""
    #: The patterns that replace the default ones (`DEFAULT_EXCLUSION`), and with them the generated files' rule;
    #: None keeps the defaults.
    exclude: tuple[str, ...] | None = None
    #: The patterns added to the default ones, or to `exclude`.
    extend_exclude: tuple[str, ...] = ()
    #: The table as the repository wrote it: TOML values, the repository's, validated by the area that reads them.
    table: dict[str, object] = Field(default_factory=dict)

    @classmethod
    def of(cls, root: pathlib.Path) -> Settings:
        """Read a repository's settings.

        Args:
            root: The repository's folder.

        Returns:
            Its settings; the defaults when its `pyproject.toml` has no such table, or there is no such file.
        """
        file = root / PYPROJECT
        held = tomllib.loads(file.read_text(encoding="utf-8")) if file.is_file() else {}
        table = held.get("tool", {}).get(TABLE, {})
        replaced = table.get(EXCLUDE)
        return cls(exclude=None if replaced is None else tuple(replaced),
                   extend_exclude=tuple(table.get(EXTEND_EXCLUDE, ())), table=table)

    @property
    def exclusion(self) -> Exclusion:
        """What every area leaves out: the defaults, or `exclude` in their place, with `extend-exclude` added."""
        if self.exclude is None:
            return DEFAULT_EXCLUSION.model_copy(update={"patterns": (*DEFAULT_EXCLUSION.patterns,
                                                                     *self.extend_exclude)})
        return Exclusion(patterns=(*self.exclude, *self.extend_exclude), generated=False)


class Measured(Frozen):
    """One metric of a tree: its name, its value, its share in each file that holds any, and what it says of
    itself where it says it."""
    name: str
    total: int | float
    files: dict[str, int | float] = Field(default_factory=dict)
    metric: Metric | None = None


class RegressionData(Frozen):
    """The metrics of one tree: the folder read (from the repository's root), the part computed, how many files
    were read, the Python files that did not parse, and the metrics, by name."""
    scope: str
    part: str
    files: int
    unparsed: tuple[str, ...]
    metrics: tuple[Measured, ...]


class Unreadable(Exception):
    """The folder asked for is no folder of a git repository."""


class Tree:
    """One walk of a repository's tracked source under a folder: each file read once, each Python file parsed once,
    and the repository's settings. Every area of one run is handed the same tree."""

    def __init__(self, path: pathlib.Path, settings: Settings | None = None) -> None:
        """Read the tree.

        Args:
            path: The folder measured: a repository's root, or a folder in it.
            settings: What the repository says of itself; None reads its `pyproject.toml`.

        Raises:
            Unreadable: When the folder is no folder of a git repository.
        """
        if not path.is_dir():
            raise Unreadable(f"{path} is no folder")
        self.root = Tree.toplevel(path)
        self.settings = Settings.of(self.root) if settings is None else settings
        scope = path.resolve().relative_to(self.root).as_posix()
        self.scope = "." if scope == "." else scope
        listed = subprocess.run(["git", "-C", str(self.root), "ls-files", "-z"], capture_output=True, text=True,
                                check=True)
        tracked = [p for p in listed.stdout.split("\0") if p]
        inside = [p for p in tracked if self.scope == "." or p.startswith(self.scope + "/")]
        under = [p for p in inside if pathlib.PurePosixPath(p).suffix in SUFFIXES]
        exclusion = self.settings.exclusion
        kept = [p for p in under if not exclusion.leaves_out(p) and (self.root / p).is_file()]
        generated = Tree.generated(self.root, kept) if exclusion.generated else frozenset()
        self.paths = tuple(sorted(p for p in kept if p not in generated))
        self.texts = {p: (self.root / p).read_text(encoding="utf-8", errors="replace") for p in self.paths}
        self.trees: dict[str, ast.Module] = {}
        unparsed: list[str] = []
        for p in self.paths:
            if SUFFIXES[pathlib.PurePosixPath(p).suffix] is not Language.PYTHON:
                continue
            try:
                self.trees[p] = ast.parse(self.texts[p], filename=p)
            except (SyntaxError, ValueError):
                unparsed.append(p)
        self.unparsed = tuple(unparsed)

    @staticmethod
    def toplevel(path: pathlib.Path) -> pathlib.Path:
        """Find the repository a folder is in.

        Args:
            path: The folder.

        Returns:
            The repository's root.

        Raises:
            Unreadable: When the folder is in no git repository.
        """
        done = subprocess.run(["git", "-C", str(path), "rev-parse", "--show-toplevel"], capture_output=True,
                              text=True, check=False)
        if done.returncode != 0:
            raise Unreadable(f"{path} is in no git repository")
        return pathlib.Path(done.stdout.strip()).resolve()

    @staticmethod
    def generated(root: pathlib.Path, paths: Sequence[str]) -> frozenset[str]:
        """Find the files `.gitattributes` marks as generated, in one call of git.

        Args:
            root: The repository's root.
            paths: The files asked about.

        Returns:
            Those marked `linguist-generated` (set, or `true`).
        """
        if not paths:
            return frozenset()
        done = subprocess.run(["git", "-C", str(root), "check-attr", "-z", "--stdin", GENERATED],
                              input="\0".join(paths), capture_output=True, text=True, check=True)
        fields = done.stdout.split("\0")
        marked = [fields[at] for at in range(0, len(fields) - 2, 3) if fields[at + 2] in ("set", "true")]
        return frozenset(marked)

    def import_roots(self) -> tuple[str, ...]:
        """The folders Python imports this tree's packages from: the folder above each top-most package (a folder
        holding `__init__.py`), deepest first.

        Returns:
            Each, as a path from the repository's root.
        """
        packages = {str(pathlib.PurePosixPath(p).parent) for p in self.trees if p.endswith("/__init__.py")}
        roots = set()
        for package in packages:
            top = pathlib.PurePosixPath(package)
            while str(top.parent) in packages:
                top = top.parent
            roots.add(str(top.parent))
        return tuple(sorted(roots - {"."}, key=lambda root: (-len(pathlib.PurePosixPath(root).parts), root)))


def text(data: RegressionData) -> str:
    """Write the data as JSON: keys sorted, one value to a line, a newline at the end.

    Args:
        data: The data.

    Returns:
        The text: the same for the same metrics, in whatever order they and their files were found.
    """
    held = data.model_dump(mode="json")
    held["metrics"] = sorted(held["metrics"], key=lambda each: each["name"])
    held["unparsed"] = sorted(held["unparsed"])
    return json.dumps(held, indent=1, sort_keys=True, ensure_ascii=False) + "\n"


class Area(ABC):
    """One part of the regression data: its name, and how it measures a tree. `main` is every area's command line,
    and no area overrides it."""
    #: The part's name on the command line.
    name: ClassVar[str]

    @abstractmethod
    def measure(self, tree: Tree) -> list[Measured]:
        """Measure a tree, writing nothing.

        Args:
            tree: The tree read.

        Returns:
            The area's metrics.
        """

    @staticmethod
    def measured(name: str, shares: Mapping[str, int | float], metric: Metric | None) -> Measured:
        """One metric, from its share in each file.

        Args:
            name: Its name.
            shares: Its value in each file; a file with none may be left out.
            metric: What it says of itself.

        Returns:
            The metric, its total the sum of the shares, the files with none left out.
        """
        files = {path: share for path, share in sorted(shares.items()) if share}
        return Measured(name=name, total=sum(files.values()), files=files, metric=metric)

    def data(self, tree: Tree) -> RegressionData:
        """Measure a tree as the area's part of the data.

        Args:
            tree: The tree read.

        Returns:
            The data, its part the area's name.
        """
        found = sorted(self.measure(tree), key=lambda each: each.name)
        return RegressionData(scope=tree.scope, part=self.name, files=len(tree.paths), unparsed=tree.unparsed,
                              metrics=tuple(found))

    def main(self, argv: Sequence[str]) -> int:
        """The area's command line: `python -m quality.<area> [ROOT]`.

        Args:
            argv: The arguments.

        Returns:
            The exit code: 0 when the data was built; 2 when ROOT is no folder of a git repository.
        """
        ap = argparse.ArgumentParser(prog=f"python -m {type(self).__module__}",
                                     description=f"Print the {self.name} part of the regression data as JSON.")
        ap.add_argument("root", nargs="?", type=pathlib.Path,
                        help="the folder measured (default: the root of the repository the current folder is in)")
        args = ap.parse_args(argv)
        try:
            tree = Tree(Area.root(args.root))
        except Unreadable as refused:
            print(f"{self.name}: {refused}", file=sys.stderr)
            return 2
        data = self.data(tree)
        print(*Area.said(data, self.name), sep="\n", file=sys.stderr)
        sys.stdout.write(text(data))
        return 0

    @staticmethod
    def root(given: pathlib.Path | None) -> pathlib.Path:
        """The folder a command line measures.

        Args:
            given: The folder named on it; None when none was.

        Returns:
            That folder, or the root of the repository the current folder is in.

        Raises:
            Unreadable: When no folder was named and the current one is in no git repository.
        """
        return Tree.toplevel(pathlib.Path.cwd()) if given is None else given

    @staticmethod
    def said(data: RegressionData, prog: str) -> Iterator[str]:
        """What a command line says to a person on standard error.

        Args:
            data: The data built.
            prog: The command's name.

        Returns:
            How many files were read, and each that did not parse.
        """
        yield f"{prog}: {data.files} files read under {data.scope}, part {data.part}"
        yield from (f"{prog}: {path} does not parse, and was read by no metric" for path in data.unparsed)

    @staticmethod
    def registry() -> dict[str, Area]:
        """Every area, by its name: each class extending `Area` in a file of `quality/`, found in the files' syntax
        and imported (a file of `quality/` that defines none is never imported), and any other already imported.

        Returns:
            One instance of each, by name, sorted.

        Raises:
            ValueError: When two areas have one name.
        """
        folder = pathlib.Path(__file__).parent
        for path in sorted(folder.glob("*.py")):
            classes = [node for node in ast.parse(path.read_text(encoding="utf-8")).body
                       if isinstance(node, ast.ClassDef)
                       and any(isinstance(base, ast.Name) and base.id == BASE for base in node.bases)]
            if classes and path.stem != pathlib.Path(__file__).stem:
                importlib.import_module(f"{__package__}.{path.stem}")
        found: dict[str, Area] = {}
        for each in Area.__subclasses__():
            if each.name in found:
                raise ValueError(f"two areas are named {each.name}")
            found[each.name] = each()
        return dict(sorted(found.items()))
