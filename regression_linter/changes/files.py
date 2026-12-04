"""THE FILES ONE CHANGE TOUCHED, and what each is: the two trees a change is read from, and how far it spread.

Each file the change added, changed or deleted is one `FileClass`, decided in this order, at the side that holds
it: a file a generator writes (`Changes.generated`; GENERATED, counted apart: nobody edits it); code by
`SourceRule`, a TEST where that rule says so and SOURCE written by hand otherwise; prose, a `.md` file or anything
under `docs/` (DOCS); data a check holds the tree to (BOOKKEEPING): a file a Python test or a Python file of a
folder of checks (`Changes.checks`) names by its path, whole or by a tail of two parts or more, read as `Named`
reads the paths a test names, so goldens, hand-kept lists and pins are derived from the checks and never listed
here; and data no check names (UNCHECKED: settings, locks, fixtures, images). A file's area is the first of
`Changes.areas` that holds it, else, under a folder of `Changes.roots`, its first two parts, else its top folder,
or the root; its language is the language whose code it is.

THE BASE is found as `change_base.py` finds it. With no head, the change is the working tree since its fork
point (`ChangeBase.fork_point`). With a head, it starts where that commit's change did (`ChangeBase.of_commit`): a
merge at its first parent, a branch not yet merged at its merge-base with the branch it came from. A branch
already merged has no such base: name it.
"""
from __future__ import annotations

import fnmatch
import functools
import pathlib
from collections.abc import Iterator, Mapping, Sequence
from enum import StrEnum
from types import MappingProxyType
from typing import assert_never

from regression_linter.config import Changes
from regression_linter.floors import Frozen
from regression_linter.metrics import NOT_JUDGED, REFACTORING, Antipattern, Better, Metric
from regression_linter.readers.change_base import ChangeBase
from regression_linter.readers.languages import Language, Named
from regression_linter.readers.repo_tree import ChangeKind, RepoTree
from regression_linter.readers.source_graph import Checkout, Path
from regression_linter.readers.sources import SourceRule

#: The area of a file directly in the repository's root.
ROOT_AREA = "(root)"
#: What makes a file prose.
DOCS_SUFFIX, DOCS_FOLDER = ".md", "docs/"
#: A change over this many files is left out of the yardstick, as too wide to say anything of one change.
WIDEST = 200


class Touch(StrEnum):
    """What the change did to one file."""
    ADDED = "added"
    CHANGED = "changed"
    DELETED = "deleted"


class FileClass(StrEnum):
    """What one file a change touched is, in the order the scorecard shows them; `Classes.kind` decides them in
    the module docstring's order."""
    SOURCE = "source written by hand"
    TEST = "tests"
    GENERATED = "written by a generator"
    BOOKKEEPING = "bookkeeping kept by hand"
    DOCS = "docs"
    UNCHECKED = "data no check names"


#: What each count of files a change touched says of itself (`regression_linter.metrics`).
FILE_METRICS: Mapping[FileClass, Metric] = MappingProxyType({
    FileClass.SOURCE: Metric(
        antipattern=Antipattern.SHOTGUN_SURGERY, source=REFACTORING, better=Better.LOWER,
        advice="Keep what one kind of change touches in one place, so the next change of that kind edits fewer files.",
        not_a_fix="Merging the files a change touched into one, which hides the spread inside a larger file."),
    FileClass.TEST: NOT_JUDGED,
    FileClass.GENERATED: NOT_JUDGED,
    FileClass.BOOKKEEPING: Metric(
        antipattern=Antipattern.SHOTGUN_SURGERY, source=REFACTORING, better=Better.LOWER,
        advice="Derive the list a check holds the tree to from the source it describes, so no change edits it by "
               "hand.",
        not_a_fix="Dropping the check that names the file, which makes it data no check names and keeps the edit."),
    FileClass.DOCS: NOT_JUDGED,
    FileClass.UNCHECKED: NOT_JUDGED,
})


class Touched(Frozen):
    """One file the change touched: what it did to it, what the file is, its area and its language."""
    path: Path
    touch: Touch
    file: FileClass
    area: str
    language: Language | None  # None: a file in none of the three languages


class Spread(Frozen):
    """How far a change spread: every file it touched."""
    touched: tuple[Touched, ...]

    def of(self, file: FileClass) -> list[Touched]:
        return [t for t in self.touched if t.file is file]

    def areas(self, file: FileClass | None = None) -> tuple[str, ...]:
        """The areas of the files of class `file`, or of every file when None."""
        return tuple(sorted({t.area for t in self.touched if file is None or t.file is file}))

    def languages(self, file: FileClass | None = None) -> tuple[Language, ...]:
        """The languages of the files of class `file`, or of every file when None."""
        return tuple(sorted({t.language for t in self.touched if t.language is not None
                             and (file is None or t.file is file)}))

    def counted(self) -> bool:
        """Whether the yardstick counts it: it changes a Python, Swift or TypeScript file, and no more than
        `WIDEST` files."""
        return any(t.language is not None for t in self.touched) and len(self.touched) <= WIDEST


class Unknown(Exception):
    """A base or a head that names no commit here."""


class NamedToday(Checkout):
    """A tree's files under the names they have today. A commit from before a folder was renamed
    (`repo_tree.Renamed`) lists them by the names it kept, and `RepoTree.read_all` reads them there, so a file
    is the same file on both sides of the rename."""

    @functools.cached_property
    def files(self) -> tuple[Path, ...]:
        return tuple(self.tree.renamed.today(p) for p in super().files)


class Sides:
    """The two trees a change is read from: the commit it started at, and its head, a commit or the working
    tree (`head` None)."""

    def __init__(self, tree: RepoTree, base: str, head: str | None) -> None:
        self.tree, self.base, self.head = tree, base, head
        self.before, self.after = NamedToday(tree, base), NamedToday(tree, head)

    def touched(self) -> list[tuple[Path, Touch]]:
        """Every file the change touched, and what it did; a rename is the old path deleted and the new
        added. A file of a folder that was renamed whole is one file, under today's name: changed."""
        if self.head is None:
            done: dict[Path, set[Touch]] = {}
            for path, touch in self.working():
                done.setdefault(self.tree.renamed.today(path), set()).add(touch)
            return sorted((p, Touch.CHANGED if len(did) > 1 else next(iter(did))) for p, did in done.items())
        before, after = frozenset(self.before.files), frozenset(self.after.files)
        return [(p, Sides.touch(p in before, p in after)) for p in self.tree.changed(self.base, self.head, ())]

    @staticmethod
    def touch(before: bool, after: bool) -> Touch:
        if before and after:
            return Touch.CHANGED
        return Touch.ADDED if after else Touch.DELETED

    def working(self) -> Iterator[tuple[Path, Touch]]:
        for change in self.tree.since(self.base):
            match change.kind:
                case ChangeKind.ADDED | ChangeKind.COPIED:
                    yield change.path, Touch.ADDED
                case ChangeKind.DELETED:
                    yield change.path, Touch.DELETED
                case ChangeKind.MODIFIED | ChangeKind.TYPE | ChangeKind.UNMERGED:
                    yield change.path, Touch.CHANGED
                case ChangeKind.RENAMED:
                    yield str(change.was), Touch.DELETED
                    yield change.path, Touch.ADDED
                case _:
                    assert_never(change.kind)

    def holding(self, touch: Touch) -> tuple[Checkout, str | None]:
        """The side that holds a file the change did `touch` to, and its commit (None for the working tree):
        the base for a file it deleted, the head for any other."""
        return (self.before, self.base) if touch is Touch.DELETED else (self.after, self.head)


class Checks:
    """The data files a check holds one side to: those a Python test, or a Python file of a folder of checks,
    names by its path (`Named`). Found by `git grep` for each file's name, then read."""

    def __init__(self, tree: RepoTree, checkout: Checkout, sha: str | None, checks: Sequence[str]) -> None:
        """`checks`: the folders where a Python file is a check, whatever its name."""
        self.tree, self.checkout, self.sha = tree, checkout, sha
        self.checks = tuple(checks)
        self.rule = SourceRule(tree.root)

    def named(self, paths: Sequence[Path]) -> frozenset[Path]:
        """The paths of `paths` a check names."""
        if not paths:
            return frozenset()
        patterns = [part for p in paths for part in ("-e", pathlib.PurePosixPath(p).name)]
        found = self.tree.grep(["-l", "-F", *patterns, *([self.sha] if self.sha else []), "--", "*.py"])
        hits = [line.partition(":")[2] if self.sha else line for line in found.splitlines()]
        checks = [p for p in hits if self.rule.is_test(p) or p.startswith(self.checks)]
        named = frozenset(n for text in self.checkout.texts(checks).values() for n in Named.of(text))
        return frozenset(p for p in paths if Named.names(named, p))


class Classes:
    """What each file a change touched is (`FileClass`), its area and its language."""

    def __init__(self, sides: Sides, changes: Changes) -> None:
        self.sides, self.changes = sides, changes
        self.rule = SourceRule(sides.tree.root)

    def spread(self, touched: Sequence[tuple[Path, Touch]]) -> Spread:
        kinds = {(p, t): self.kind(p, code) for (p, t), code in self.code_without_suffix(touched).items()}
        checked: set[tuple[Path, Touch]] = set()
        for touch in Touch:
            checkout, sha = self.sides.holding(touch)
            data = [p for p, t in touched if t is touch and kinds[(p, t)] is FileClass.BOOKKEEPING]
            checked |= {(p, touch) for p in Checks(self.sides.tree, checkout, sha, self.changes.checks).named(data)}
        return Spread(touched=tuple(
            Touched(path=p, touch=t, area=self.area(p), language=Classes.language(p),
                    file=Classes.settled(kinds[(p, t)], (p, t) in checked)) for p, t in touched))

    def code_without_suffix(self, touched: Sequence[tuple[Path, Touch]]) -> dict[tuple[Path, Touch], bool | None]:
        """For each file whose name does not say whether it is code (no suffix, no Dockerfile), whether its text
        is a script, by its shebang (`SourceRule.is_code`), read at the side that holds it; None for the rest."""
        found: dict[tuple[Path, Touch], bool | None] = {(p, t): None for p, t in touched}
        for touch in Touch:
            unsaid = [p for p, t in touched if t is touch and Classes.unsaid(p)]
            for path, text in self.sides.holding(touch)[0].texts(unsaid).items():
                found[(path, touch)] = text.encode("utf-8").startswith(SourceRule.SHEBANG)
        return found

    @staticmethod
    def unsaid(path: Path) -> bool:
        p = pathlib.PurePosixPath(path)
        return not p.suffix and p.name != SourceRule.DOCKERFILE

    def kind(self, path: Path, code_without_suffix: bool | None) -> FileClass:
        """Every class but UNCHECKED, which a BOOKKEEPING file no check names becomes (`settled`)."""
        if any(fnmatch.fnmatchcase(path, pattern) for pattern in self.changes.generated):
            return FileClass.GENERATED
        if self.rule.is_code(path) if code_without_suffix is None else code_without_suffix:
            return FileClass.TEST if self.rule.is_test(path) else FileClass.SOURCE
        if path.endswith(DOCS_SUFFIX) or path.startswith(DOCS_FOLDER):
            return FileClass.DOCS
        return FileClass.BOOKKEEPING

    @staticmethod
    def settled(file: FileClass, checked: bool) -> FileClass:
        return FileClass.UNCHECKED if file is FileClass.BOOKKEEPING and not checked else file

    def area(self, path: Path) -> str:
        """The first area of `Changes.areas` that holds `path`; else, under a root, its first two parts; else its
        top folder, or the root."""
        area = next((a for a in self.changes.areas if path.startswith(a.folders)), None)
        if area is not None:
            return area.name
        parts = pathlib.PurePosixPath(path).parts
        if parts[0] in self.changes.roots and len(parts) > 2:
            return SourceRule.top_folder(path)
        return parts[0] if len(parts) > 1 else ROOT_AREA

    @staticmethod
    def language(path: Path) -> Language | None:
        return next((language for language in Language if language.is_code(path)), None)


class Commits:
    """The two commits a change is read between, as a command line about a change is given them."""

    @staticmethod
    def sides(tree: RepoTree, base: str | None, head: str | None, ref: str) -> tuple[str, str | None]:
        """The two commits, resolved; the head None for the working tree. `ref`: the branch a change is measured
        from when no base is given."""
        at = Commits.resolved(tree, head) if head is not None else None
        if base is not None:
            return Commits.resolved(tree, base), at
        changes = ChangeBase(tree, ref)
        return (changes.fork_point() if at is None else changes.of_commit(at)), at

    @staticmethod
    def resolved(tree: RepoTree, ref: str) -> str:
        found = tree.resolve(ref)
        if found is None:
            raise Unknown(f"{ref} names no commit here: fetch it")
        return found
