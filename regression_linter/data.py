"""THE REGRESSION DATA OF A TREE: every quality area's part, and its text.

Two functions, kept apart:

  * `build(root, part)` reads a tree once (`regression_linter.quality.area.Tree`) and hands it to one area, or to each
    area of `Area.registry()` for `all`, each reading its own part of it; the areas say what they measure. It writes
    nothing.
  * `write(data, path)` writes the data's one JSON text (`regression_linter.quality.area.text`) to exactly the path its
    caller gives. What the file is called and where it is kept are the caller's to say.

Every area is a file of `regression_linter/quality/`; nothing here measures.
"""
from __future__ import annotations

import pathlib

from regression_linter.quality.area import Area, Measured, RegressionData, Tree, text
from regression_linter.quality.table import Settings


class UnknownPart(ValueError):
    """A part no area is named."""


def parts() -> tuple[str, ...]:
    """Name every part a command line takes.

    Returns:
        `all`, then each area's name.
    """
    return ("all", *Area.registry())


def build(root: pathlib.Path, part: str = "all", settings: Settings | None = None) -> RegressionData:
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
    if part != "all" and part not in areas:
        raise UnknownPart(f"no part {part!r}; the parts are {', '.join(parts())}")
    chosen = list(areas.values()) if part == "all" else [areas[part]]
    names = [area.name for area in chosen]
    tree = Tree(root, settings, names)
    found = sorted((each for area in chosen for each in area.read(tree)), key=Measured.named)
    return RegressionData(scope=tree.scope, part=part, files=len(tree.paths), unparsed=tree.unparsed,
                          metrics=tuple(found))


def write(data: RegressionData, path: pathlib.Path) -> None:
    """Write the data's text (`text`) to exactly the file its caller names, and nothing else.

    Args:
        data: The data.
        path: The file; its name and its folder are the caller's choice.
    """
    path.write_text(text(data), encoding="utf-8")
