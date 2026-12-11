"""A QUALITY AREA: what every part of the regression data is, written once.

Each area is one file of `regression_linter/quality/` with one class that extends `Area`: its `name` (the part's name on
the command line) and `measure(tree)`, which reads the files of a tree and returns the area's metrics, writing nothing.
What every area does alike is here: the reader of a tree (`Tree`: one `git ls-files`, each file read once and each
Python file parsed once, and the repository's settings), the data's shape and text (`RegressionData`, `text`), and the
command line (`Area.main`): `python -m regression_linter.quality.<area> [ROOT]` prints the area's data as JSON on
standard output, ROOT being the folder measured (default: the root of the repository the current folder is in). `rlint`
runs one area, or every area of `Area.registry()` over one shared `Tree`.

WHAT IS READ. The files git tracks under the folder that a language measures (`Language.measured`: a file whose suffix
is in a language's config), and the scripts the settings name with their language, less what is left out, in one
place, as ruff leaves files out (`regression_linter.quality.reading`): by default tests and their helpers, migrations,
each language's files of declarations alone, and the files `.gitattributes` marks `linguist-generated`. A repository
takes a kind of those back (`read`), for every part or for one part, and adds to what is left out
(`extend-exclude`). Each area reads its own part of the tree (`Tree.part`), and no area leaves out anything else. A
Python file that does not parse is named in `unparsed` and read by no area.

SETTINGS. None are needed. A repository may say more in its `pyproject.toml`, under `[tool.regression-linter]`, read
once into `regression_linter.quality.table.Settings`.
"""
from __future__ import annotations

import argparse
import collections
import ast
import copy
import importlib
import json
import operator
import pathlib
import subprocess
import sys
from abc import ABC, abstractmethod
from collections.abc import Iterator, Mapping, Sequence
from typing import ClassVar

from pydantic import Field

from regression_linter.metrics import Metric
from regression_linter.quality.floor_record import Frozen
from regression_linter.quality.reading import Reading
from regression_linter.quality.table import BadSettings, LeftOut, Settings
from regression_linter.readers.languages import Language
from regression_linter.settings import PYTHON


class Measured(Frozen):
    """One metric of a tree: its name, its value, its share in each file that holds any, what it says of itself
    where it says it, and, for a metric whose every instance has a name of its own, each file's instances by that
    name (`sites`)."""
    name: str
    total: int | float
    files: dict[str, int | float] = Field(default_factory=dict)
    metric: Metric | None = None
    #: Each file's instances, each by a key that names it and no line, so that it holds while the lines above it
    #: move and a repository can keep a record of each one; written only for a metric that names its instances.
    sites: dict[str, tuple[str, ...]] = Field(default_factory=dict, exclude_if=operator.not_)

    def named(self) -> str:
        """Its name: what the data's metrics are ordered by."""
        return self.name


class Instance(Frozen):
    """One instance of a metric that names its instances (`Measured.sites`): the file it is in, and its key."""
    path: str
    key: str


class RegressionData(Frozen):
    """The metrics of one tree: the folder read (from the repository's root), the part computed, how many files
    were read, the Python files that did not parse, and the metrics, by name."""
    scope: str
    part: str
    files: int
    unparsed: tuple[str, ...]
    metrics: tuple[Measured, ...]


class Unreadable(Exception):
    """The folder asked for cannot be read as a git repository's: it is no folder, git reads no repository there (it
    is in none, or in one git does not trust), or git was not found."""


class Tree:
    """One walk of a repository's tracked source under a folder: each file read once, each Python file parsed once,
    and the repository's settings. Every area of one run is handed the same tree, and reads its own part of it
    (`part`)."""

    def __init__(self, path: pathlib.Path, settings: Settings | None = None, parts: Sequence[str] = ()) -> None:
        """Read the tree: every file that one of the parts reads.

        Args:
            path: The folder measured: a repository's root, or a folder in it.
            settings: What the repository says of itself; None reads its `pyproject.toml`.
            parts: The parts the tree is read for, by name; none, and it is read for every part.

        Raises:
            Unreadable: When the folder is no folder of a git repository.
            BadSettings: When the settings name a part no area is, or a script git does not track.
        """
        if not path.is_dir():
            raise Unreadable(f"{path} is no folder")
        self.root = Tree.toplevel(path)
        self.settings = Settings.of(self.root) if settings is None else settings
        Tree.named(self.settings)
        #: What the settings say each part reads.
        self.reading = Reading(self.settings)
        scope = path.resolve().relative_to(self.root).as_posix()
        self.scope = "." if scope == "." else scope
        listed = subprocess.run(["git", "-C", str(self.root), "ls-files", "-z"], capture_output=True, text=True,
                                check=True)
        tracked = [p for p in listed.stdout.split("\0") if p]
        missing = self.reading.scripts.keys() - set(tracked)
        if missing:
            said = f"no script {', '.join(sorted(missing))}: git tracks no such file"
            raise BadSettings(said)
        inside = [p for p in tracked if self.scope == "." or p.startswith(self.scope + "/")]
        #: Each file's language: by its suffix, or a script's by the settings.
        self.languages: dict[str, Language] = {}
        for p in inside:
            language = self.reading.language(p)
            if language is not None:
                self.languages[p] = language
        own = self.reading.own
        kept = [p for p in self.languages if not own.leaves_out(p) and (self.root / p).is_file()]
        #: Each file's kinds of the default list: a part reads it when it reads every one of them.
        self.kinds = {p: self.reading.kinds(p) for p in kept}
        if self.reading.default:
            for p in Tree.generated(self.root, kept):
                self.kinds[p] = self.kinds[p] | {LeftOut.GENERATED}
        named = tuple(parts) or tuple(Area.registry())
        read = [p for p, kinds in self.kinds.items() if any(self.reading.takes(part, p, kinds) for part in named)]
        self.paths = tuple(sorted(read))
        self.texts = {p: (self.root / p).read_text(encoding="utf-8", errors="replace") for p in self.paths}
        self.trees: dict[str, ast.Module] = {}
        unparsed: list[str] = []
        for p in self.paths:
            if self.languages[p] is not Language.PYTHON:
                continue
            try:
                self.trees[p] = ast.parse(self.texts[p], filename=p)
            except (SyntaxError, ValueError):
                unparsed.append(p)
        self.unparsed = tuple(unparsed)

    @staticmethod
    def named(settings: Settings) -> None:
        """Refuse settings for a part no area is.

        Args:
            settings: The repository's settings.

        Raises:
            BadSettings: When `parts` names a part no area is, naming the parts there are.
        """
        if not settings.parts:
            return
        areas = Area.registry()
        unknown = settings.parts.keys() - areas.keys()
        if unknown:
            said = f"no part {', '.join(sorted(unknown))}; the parts are {', '.join(areas)}"
            raise BadSettings(said)

    def part(self, name: str) -> Tree:
        """The tree as one part reads it: the files whose every kind of the default list it reads, but those it leaves
        out itself.

        Args:
            name: The part, by name.

        Returns:
            A tree holding those files alone, their texts and their syntax trees; the rest is this tree's.
        """
        held = [p for p in self.paths if self.reading.takes(name, p, self.kinds[p])]
        unparsed = [p for p in self.unparsed if p in held]
        mine = copy.copy(self)
        mine.paths, mine.unparsed = tuple(held), tuple(unparsed)
        mine.texts = {p: text for p, text in self.texts.items() if p in held}
        mine.trees = {p: parsed for p, parsed in self.trees.items() if p in held}
        return mine

    def language(self, path: str) -> Language:
        """The language a file of the tree is read as.

        Args:
            path: The file.

        Returns:
            The language its suffix says, or a script's language as the settings say it.
        """
        return self.languages[path]

    @staticmethod
    def toplevel(path: pathlib.Path) -> pathlib.Path:
        """Find the repository a folder is in.

        Args:
            path: The folder.

        Returns:
            The repository's root.

        Raises:
            Unreadable: When git is not there to ask, or will not read the folder as a repository's: it is in none,
                or in one git does not trust. What git said is in the message.
        """
        try:
            done = subprocess.run(["git", "-C", str(path), "rev-parse", "--show-toplevel"], capture_output=True,
                                  text=True, check=False)
        except FileNotFoundError as missing:
            raise Unreadable("git was not found: the files read are the ones git tracks, so git is needed") from missing
        if done.returncode != 0:
            raise Unreadable(f"git reads no repository at {path}: {done.stderr.strip()}")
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
        done = subprocess.run(["git", "-C", str(root), "check-attr", "-z", "--stdin", "linguist-generated"],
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
        files = [pathlib.PurePosixPath(p) for p in self.trees]
        packages = {str(file.parent) for file in files if file.name == PYTHON.package and file.parent.parts}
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
    ordered = data.model_copy(update={"metrics": tuple(sorted(data.metrics, key=Measured.named)),
                                      "unparsed": tuple(sorted(data.unparsed))})
    return json.dumps(ordered.model_dump(mode="json"), indent=1, sort_keys=True, ensure_ascii=False) + "\n"


class Area(ABC):
    """One part of the regression data: its name, and how it measures a tree. `main` is every area's command line,
    `read` hands each area its own part of a tree, and no area overrides either."""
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

    def read(self, tree: Tree) -> list[Measured]:
        """Measure the part of a tree that this area reads (`Tree.part`).

        Args:
            tree: The tree read.

        Returns:
            The area's metrics.
        """
        return self.measure(tree.part(self.name))

    @staticmethod
    def measured(name: str, shares: Mapping[str, int | float], metric: Metric | None,
                 instances: Sequence[Instance] = ()) -> Measured:
        """One metric, from its share in each file.

        Args:
            name: Its name.
            shares: Its value in each file; a file with none may be left out.
            metric: What it says of itself.
            instances: Each instance, in its file's order, for a metric that names them; none for one that does
                not.

        Returns:
            The metric, its total the sum of the shares, the files with none left out.
        """
        files = {path: share for path, share in sorted(shares.items()) if share}
        held: dict[str, list[str]] = collections.defaultdict(list)
        for each in instances:
            held[each.path].append(each.key)
        sites = {path: tuple(keys) for path, keys in sorted(held.items())}
        return Measured(name=name, total=sum(files.values()), files=files, metric=metric, sites=sites)

    def data(self, tree: Tree) -> RegressionData:
        """Measure a tree as the area's part of the data.

        Args:
            tree: The tree read.

        Returns:
            The data, its part the area's name.
        """
        mine = tree.part(self.name)
        found = sorted(self.measure(mine), key=Measured.named)
        return RegressionData(scope=mine.scope, part=self.name, files=len(mine.paths), unparsed=mine.unparsed,
                              metrics=tuple(found))

    def main(self, argv: Sequence[str]) -> int:
        """The area's command line: `python -m regression_linter.quality.<area> [ROOT]`.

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
            tree = Tree(Area.root(args.root), parts=(self.name,))
        except (Unreadable, BadSettings) as refused:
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
        """Every area, by its name: each class extending `Area` in a file of `regression_linter/quality/`, found in the
        files' syntax and imported (a file of `regression_linter/quality/` that defines none is never imported), and any
        other already imported. An area's file run as a program (`python -m`) defines its class a second time, under
        `__main__`, beside the one imported here: that copy is not counted.

        Returns:
            One instance of each, by name, sorted.

        Raises:
            ValueError: When two areas have one name.
        """
        folder = pathlib.Path(__file__).parent
        for path in sorted(folder.glob("*.py")):
            classes = [node for node in ast.parse(path.read_text(encoding="utf-8")).body
                       if isinstance(node, ast.ClassDef)
                       and any(isinstance(base, ast.Name) and base.id == Area.__name__ for base in node.bases)]
            if classes and path.stem != pathlib.Path(__file__).stem:
                importlib.import_module(f"{__package__}.{path.stem}")
        found: dict[str, Area] = {}
        for each in Area.__subclasses__():
            if each.__module__ == "__main__":
                continue
            if each.name in found:
                raise ValueError(f"two areas are named {each.name}")
            found[each.name] = each()
        return dict(sorted(found.items()))
