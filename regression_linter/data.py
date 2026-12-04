"""THE REGRESSION DATA OF A TREE: every quality area's part, and its text.

Two functions, kept apart:

  * `build(root, part)` reads a tree once (`quality.area.Tree`) and hands it to one area, or to each area of
    `Area.registry()` for `all`; the areas say what they measure. It writes nothing.
  * `write(data, path)` writes the data's one JSON text (`quality.area.text`) to exactly the path its caller gives.
    What the file is called and where it is kept are the caller's to say.

The coupling numbers are the one area not in `quality/` yet: `CouplingArea`, here, reads the package's coupling gate
for the components a repository names under `[tool.regression-linter]`, and none when it names none.
"""
from __future__ import annotations

import pathlib
import sys
from collections.abc import Mapping, Sequence
from enum import StrEnum
from typing import ClassVar

from pydantic import TypeAdapter

from quality.area import Area, Measured, RegressionData, Settings, Tree, text
from regression_linter.coupling.metrics import (Component, Numbers, PythonComponent, Survey, Surveyed, SwiftComponent,
                                                TypeScriptComponent)
from regression_linter.floors import Frozen
from regression_linter.readers.languages import Language
from regression_linter.readers.source_graph import Checkout

#: The part that is every area.
ALL = "all"
#: The key of `[tool.regression-linter]` that names the coupling components.
COMPONENTS = "components"


class UnknownPart(ValueError):
    """A part no area is named."""


class ComponentSetting(Frozen):
    """One component the coupling numbers are read for: its name, its language, the folders that hold it, and for
    Python the folders its imports are found under, for TypeScript the folder `@/` stands for."""
    name: str
    language: Language
    folders: tuple[str, ...]
    import_roots: tuple[str, ...] = ()
    app: str = ""


#: The components as a repository's table writes them.
SETTINGS: TypeAdapter[tuple[ComponentSetting, ...]] = TypeAdapter(tuple[ComponentSetting, ...])


class Read(Checkout):
    """The files the tree read, handed to the coupling numbers as their checkout: they read no file again."""

    def __init__(self, texts: Mapping[str, str]) -> None:
        """Hold what was read.

        Args:
            texts: Each file's text, by its path from the repository's root.
        """
        self.read = texts
        self.files = tuple(sorted(texts))

    def texts(self, paths: Sequence[str]) -> dict[str, str]:
        return {path: self.read[path] for path in paths if path in self.read}


class CouplingArea(Area):
    """The coupling numbers of each component the repository names; none when it names none."""
    name: ClassVar[str] = "coupling"

    def measure(self, tree: Tree) -> list[Measured]:
        """Read each named component's dependency graph.

        Args:
            tree: The tree read.

        Returns:
            Each number of each component whose folders hold a file read.
        """
        given = SETTINGS.validate_python(tree.settings.table.get(COMPONENTS, ()))
        if not given:
            return []
        names = StrEnum("Components", [(each.name, each.name) for each in given])
        components = [CouplingArea.component(each, names(each.name)) for each in given]
        survey = Survey(Read(tree.texts), Surveyed(components=tuple(components)))
        survey.parsed.update(tree.trees)
        out = []
        for name, numbers in survey.numbers.items():
            held = numbers.model_dump(exclude={"language"}, exclude_none=True)
            out += [Measured(name=f"{self.name}.{name}.{field}", total=value, metric=Numbers.metrics.get(field))
                    for field, value in held.items() if isinstance(value, (int, float))]
        return out

    @staticmethod
    def component(given: ComponentSetting, name: StrEnum) -> Component:
        """Make a component of the coupling numbers from the repository's setting.

        Args:
            given: The setting.
            name: Its name, as a member of the repository's set of components.

        Returns:
            The component.
        """
        match given.language:
            case Language.PYTHON:
                return PythonComponent(name=name, folders=given.folders, import_roots=given.import_roots)
            case Language.TYPESCRIPT:
                return TypeScriptComponent(name=name, folders=given.folders, app=given.app)
            case Language.SWIFT:
                return SwiftComponent(name=name, folders=given.folders)


def parts() -> tuple[str, ...]:
    """Name every part a command line takes.

    Returns:
        `all`, then each area's name.
    """
    return (ALL, *Area.registry())


def build(root: pathlib.Path, part: str = ALL, settings: Settings | None = None) -> RegressionData:
    """Build the regression data of a repository's tree, or of a folder in it. Nothing is written.

    Args:
        root: A repository's root, or a folder in one: only the files under it are measured.
        part: The area to run, by its name; `all` runs every area.
        settings: What the repository says of itself; None reads `[tool.regression-linter]` of its
            `pyproject.toml`, and a repository with none gets the defaults.

    Returns:
        The part's metrics, by name.

    Raises:
        UnknownPart: When no area has the part's name.
    """
    areas = Area.registry()
    if part != ALL and part not in areas:
        raise UnknownPart(f"no part {part!r}; the parts are {', '.join(parts())}")
    tree = Tree(root, settings)
    chosen = list(areas.values()) if part == ALL else [areas[part]]
    found = sorted((each for area in chosen for each in area.measure(tree)), key=lambda each: each.name)
    return RegressionData(scope=tree.scope, part=part, files=len(tree.paths), unparsed=tree.unparsed,
                          metrics=tuple(found))


def write(data: RegressionData, path: pathlib.Path) -> None:
    """Write the data's text (`text`) to exactly the file its caller names, and nothing else.

    Args:
        data: The data.
        path: The file; its name and its folder are the caller's choice.
    """
    path.write_text(text(data), encoding="utf-8")


if __name__ == "__main__":
    sys.exit(CouplingArea().main(sys.argv[1:]))
