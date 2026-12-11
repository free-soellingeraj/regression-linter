"""WHICH FILES EACH PART READS: a repository's settings (`regression_linter.quality.table.Settings`), read for the tree
(`regression_linter.quality.area.Tree`).

The default list leaves out four kinds of file (`LeftOut`). A repository reads a kind all the same, for every part
(`read`) or for one (`parts.<name>.read`); leaves out more, for every part (`extend-exclude`) or for one
(`parts.<name>.extend-exclude`); replaces the list (`exclude`); and names the files with no suffix that are read as a
language (`scripts`). `Reading` is handed the settings and answers, file by file, what the tree needs of them:
whether the repository leaves the file out, which kinds it is, whether a part reads it, and which language it is read
as.
"""
from __future__ import annotations

from regression_linter.quality.table import Exclusion, LeftOut, Settings
from regression_linter.readers.languages import Language


class Reading:
    """The files the settings say each part reads."""

    def __init__(self, settings: Settings) -> None:
        """Read the settings once.

        Args:
            settings: The repository's settings.
        """
        self.settings = settings
        #: What the repository leaves out of every part, whatever is read: `exclude` with `extend-exclude`, or
        #: `extend-exclude` alone.
        self.own = Exclusion(patterns=(*(settings.exclude or ()), *settings.extend_exclude), generated=False)
        #: Whether the default list, and so its generated files' rule, is in force: `exclude` has not replaced it.
        self.default = settings.exclude is None
        #: Each script's language, by its path.
        self.scripts = {script.path: script.language for script in settings.scripts}
        #: What each part named leaves out besides, by the part's name.
        self.parts = {name: Exclusion(patterns=part.extend_exclude, generated=False)
                      for name, part in settings.parts.items()}

    def language(self, path: str) -> Language | None:
        """The language a file is read as.

        Args:
            path: The file, from the repository's root.

        Returns:
            The language its suffix says, or a script's as the settings say; None for a file read as none.
        """
        return Language.measured(path) or self.scripts.get(path)

    def kinds(self, path: str) -> frozenset[LeftOut]:
        """Say which kinds of the default list a file is by its path: never `GENERATED`, which is an attribute.

        Args:
            path: The file, from the repository's root.

        Returns:
            Each kind with a pattern that matches it; none when `exclude` has replaced the default list.
        """
        if not self.default:
            return frozenset()
        matched = [kind for kind in LeftOut if Exclusion(patterns=kind.patterns, generated=False).leaves_out(path)]
        return frozenset(matched)

    def reads(self, part: str) -> frozenset[LeftOut]:
        """The kinds of the default list one part reads.

        Args:
            part: The part, by name.

        Returns:
            The kinds every part reads, and those it reads besides.
        """
        told = self.settings.parts.get(part)
        own = () if told is None else told.read
        return frozenset((*self.settings.read, *own))

    def takes(self, part: str, path: str, kinds: frozenset[LeftOut]) -> bool:
        """Say whether one part reads a file the repository does not leave out.

        Args:
            part: The part, by name.
            path: The file, from the repository's root.
            kinds: The kinds of the default list the file is (`kinds`, and `GENERATED` by its attribute).

        Returns:
            True when the part reads every kind the file is and does not leave the file out itself.
        """
        own = self.parts.get(part)
        left = own is not None and own.leaves_out(path)
        return kinds <= self.reads(part) and not left
