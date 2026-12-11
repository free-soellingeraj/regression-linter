"""COUPLING AS DATA: what the coupling numbers read of a tree, and what a change did to it, printed as JSON.

    python -m regression_linter.quality.coupling_data [ROOT]              the tree
    python -m regression_linter.quality.coupling_data [ROOT] --base REF   the working tree against REF

Everything is read from the repository's settings (`[tool.regression-linter]`: `components`, and the `coupling`
table, `CouplingSettings`), and nothing is judged: the data says what each number is, which way is better, and
what moved, and a repository holds it against its own record, with its own tolerances, and decides what fails.

THE TREE. The coupling record (`Coupling`: each component's numbers, each boundary's crossings, the tables' and the
closed sets' edit sites, the enumeration sites), each table's and closed set's edit sites with the files that name
it, and each production site with a silent catch-all, named as two trees are compared by: its file, its set, its
kind and what it lists, never its line.

A CHANGE. For each component on both sides: how many files are on both, the reach among them before and after, the
dependencies the change added (with whether each is inside a cycle group), and the files that joined a cycle group;
for each boundary, the dependencies the change added across it; every number of the record that moved, before and
after, with which way is better; and the silent catch-alls the change added.

THE DECLARATION FILES. A component names its declaration files (`declarations`, patterns as `extend-exclude`'s): the
files that only declare what other files use (settings, enums, shapes). In the reach among the files on both sides,
an import of one that reaches only declaration files is no path, and the dependencies added leave such imports out;
one that reaches a file that does work is counted as any other, and is named with the first such file it reaches.
Every other number, the cycles and the boundaries are read on every import.

The files are those git tracks, less what the repository leaves out itself (`exclude`, `extend-exclude`); each
component then takes the files of its folders and leaves out its own.
"""
from __future__ import annotations

import argparse
import functools
import json
import pathlib
import sys
from collections.abc import Iterator, Sequence
from enum import StrEnum

from pydantic import JsonValue

from regression_linter.metrics import Better
from regression_linter.quality.area import Area, Tree
from regression_linter.quality.coupling_metrics import (Application, Boundary, Component, CouplingArea, Graph, Moved,
                                                        NothingRead, NotDefined, SharedReach, Survey, Surveyed,
                                                        Tables)
from regression_linter.quality.floor_record import Frozen
from regression_linter.quality.table import BadSettings, CoupledApplication, CouplingSettings, Exclusion, Settings
from regression_linter.readers.change_base import NoBase
from regression_linter.readers.repo_tree import RepoTree
from regression_linter.readers.source_graph import Checkout, Path


class Listed(Checkout):
    """A tree's files less those the repository leaves out itself: a file it names there is never opened."""

    def __init__(self, tree: RepoTree, sha: str | None, own: Exclusion) -> None:
        """Read one side.

        Args:
            tree: The repository.
            sha: The commit read; None for the working tree.
            own: What the repository leaves out itself.
        """
        super().__init__(tree, sha)
        self.own = own

    @functools.cached_property
    def files(self) -> tuple[str, ...]:
        kept = [path for path in super().files if not self.own.leaves_out(path)]
        return tuple(kept)


class Dependency(Frozen):
    """One file depending on another."""
    importer: Path
    imported: Path
    #: Whether both files are in one cycle group, on the side it is read on.
    inside_cycle: bool = False


class Joined(Frozen):
    """A cycle group a change made or grew: its files before and after, and those that joined it."""
    before: int
    after: int
    joined: tuple[Path, ...]


class Working(Frozen):
    """A file named as a declaration file that reaches a file that does work: counted as any other."""
    path: Path
    reaches: Path


class ComponentChange(Frozen):
    """What a change did to one component present on both sides of it."""
    name: str
    files_on_both_sides: int
    #: The reach among the files on both sides, before and after; an import of a declaration file that only
    #: declares is no path.
    reach_before: int
    reach_after: int
    added: tuple[Dependency, ...]
    joined: tuple[Joined, ...]
    working: tuple[Working, ...]


class BoundaryChange(Frozen):
    """What a change added across one boundary present on both sides of it."""
    name: str
    added: tuple[Dependency, ...]


class NumberMoved(Frozen):
    """One number of the record a change moved: where, which, before and after, and which way is better."""
    where: str
    number: str
    before: float
    after: float
    better: Better


class Change(Frozen):
    """What a change did, from the commit it started from to the working tree."""
    base: str
    components: tuple[ComponentChange, ...]
    boundaries: tuple[BoundaryChange, ...]
    moved: tuple[NumberMoved, ...]
    #: Each production site with a silent catch-all only the working tree has: path, set, kind and values.
    catch_alls_added: tuple[tuple[Path, str, str, tuple[str, ...]], ...]
    #: The components and tables present on one side only, and so not compared.
    skipped: tuple[str, ...]


class EditSite(Frozen):
    """A table or a closed set: the module that declares it, its name, and each file that names it."""
    module: Path
    name: str
    files: tuple[Path, ...]


class TreeData(Frozen):
    """What the coupling numbers read of one tree."""
    #: The coupling record (`Coupling`), as JSON.
    record: JsonValue
    #: Each table and closed set, and the files that name it.
    edit_sites: tuple[EditSite, ...]
    #: Each production site with a silent catch-all: path, set, kind and values.
    catch_alls: tuple[tuple[Path, str, str, tuple[str, ...]], ...]


class Told:
    """What the coupling numbers are told of a repository, read from its settings."""

    @staticmethod
    def surveyed(settings: Settings) -> Surveyed:
        """Read the components, boundaries, applications, unopened files and tests the settings name.

        Args:
            settings: The repository's settings.

        Returns:
            What the survey reads of it.

        Raises:
            BadSettings: When it names no component, or a boundary names a component it does not.
        """
        if not settings.components:
            raise BadSettings("the settings name no component: `components` in [tool.regression-linter]")
        told = settings.coupling or CouplingSettings()
        components = Told.components(settings)
        by_name = {str(each.name): each for each in components}
        named = {name for b in told.boundaries for name in (b.importer, b.imported)}
        missing = named - by_name.keys()
        if missing:
            said = f"a boundary names no component: {', '.join(sorted(missing))}"
            raise BadSettings(said)
        boundary_names = [(b.name, b.name) for b in told.boundaries]
        table_names = [(a.tables.name, a.tables.name) for a in told.applications if a.tables is not None]
        boundaries = StrEnum("Boundaries", boundary_names)
        tables = StrEnum("Tables", table_names)
        crossed = [Boundary(name=boundaries(b.name), importer=by_name[b.importer], imported=by_name[b.imported])
                   for b in told.boundaries]
        applications = [Told.application(each, tables) for each in told.applications]
        return Surveyed(components=tuple(components), boundaries=tuple(crossed), applications=tuple(applications),
                        generated=told.generated, unopened=told.unopened, tests=told.tests)

    @staticmethod
    def components(settings: Settings) -> list[Component]:
        """Make each component the settings name, of its language's kind.

        Args:
            settings: The repository's settings.

        Returns:
            Each component, named from one set of names.
        """
        pairs = [(each.name, each.name) for each in settings.components]
        names = StrEnum("Components", pairs)
        return [CouplingArea.component(each, names(each.name)) for each in settings.components]

    @staticmethod
    def application(given: CoupledApplication, tables: type[StrEnum]) -> Application:
        """Make one application whose tables and closed sets are counted.

        Args:
            given: The setting.
            tables: The set the tables' names are members of.

        Returns:
            The application, with its tables where it has any.
        """
        held = None
        if given.tables is not None:
            held = Tables(name=tables(given.tables.name), models=given.tables.models,
                          repositories=given.tables.repositories)
        return Application(folder=given.folder, import_root=given.import_root, sets=given.sets, tables=held)


class Read:
    """The data, from the survey of one tree or of two."""

    @staticmethod
    def tree(survey: Survey) -> TreeData:
        """Read one tree.

        Args:
            survey: Its survey.

        Returns:
            Its record, its edit sites and its silent catch-alls.
        """
        record = survey.document().model_dump(mode="json", exclude_none=True)
        sites = [EditSite(module=path, name=name, files=tuple(sorted(files)))
                 for (path, name), files in sorted(survey.edit_sites.sites.items())]
        silent = list(Read.silent(survey))
        return TreeData(record=record, edit_sites=tuple(sites), catch_alls=tuple(silent))

    @staticmethod
    def silent(survey: Survey) -> Iterator[tuple[Path, str, str, tuple[str, ...]]]:
        """Name each production site with a silent catch-all as two trees are compared by.

        Args:
            survey: One tree's survey.

        Returns:
            Each one's path, set, kind and values, in order.
        """
        for (_, name), mine in sorted(survey.enumerations.found[0].items()):
            for site in mine:
                if not site.test and site.silent():
                    path, named, kind, values = site.identity(name)
                    yield path, named, str(kind), values

    @staticmethod
    def change(base: Survey, head: Survey, sha: str) -> Change:
        """Read what a change did.

        Args:
            base: The survey of the commit it started from.
            head: The survey of the working tree.
            sha: The commit it started from.

        Returns:
            What it did, nothing judged.
        """
        skipped = [str(c.name) for c in head.components if (c.name in base.present) != (c.name in head.present)]
        both = [c for c in head.components if c.name in base.present and c.name in head.present]
        components = [Read.component(c, base.graphs[c.name], head.graphs[c.name]) for c in both]
        crossed = [b for b in head.boundaries if b.name in base.crossed and b.name in head.crossed]
        boundaries = [Read.boundary(str(b.name), base.crossings[b.name], head.crossings[b.name]) for b in crossed]
        moved = [*Read.moved(base, head, both, crossed)]
        was = set(Read.silent(base))
        added = [site for site in Read.silent(head) if site not in was]
        return Change(base=sha, components=tuple(components), boundaries=tuple(boundaries), moved=tuple(moved),
                      catch_alls_added=tuple(added), skipped=tuple(skipped))

    @staticmethod
    def moved(base: Survey, head: Survey, both: Sequence[Component], crossed: Sequence[Boundary]) -> Iterator[NumberMoved]:
        """Every number of the record that moved, in the components and boundaries on both sides, and in the
        tables' and closed sets' counts where both sides have them.

        Args:
            base: The survey of the commit the change started from.
            head: The survey of the working tree.
            both: The components on both sides.
            crossed: The boundaries on both sides.

        Returns:
            Each one, with which way is better.
        """
        pairs = [*((c.name, base.numbers[c.name], head.numbers[c.name]) for c in both),
                 *((b.name, base.crossed[b.name], head.crossed[b.name]) for b in crossed)]
        before, after = base.edit_sites, head.edit_sites
        common = before.table_numbers.keys() & after.table_numbers.keys()
        pairs += [(name, before.table_numbers[name], after.table_numbers[name]) for name in sorted(common)]
        for where, was, now in pairs:
            for each in Moved.between(where, was, now):
                yield NumberMoved(where=str(where), number=each.title, before=each.base, after=each.head,
                                  better=each.rule.better)

    @staticmethod
    def component(component: Component, before: Graph, after: Graph) -> ComponentChange:
        """What a change did to one component.

        Args:
            component: The component, as the working tree has it.
            before: Its graph at the base.
            after: Its graph in the working tree.

        Returns:
            Its reach among the files on both sides, and what the change added to it.
        """
        common = frozenset(before.edges) & frozenset(after.edges)
        uncounted = Read.declaring(component, after)
        counted_before = before.without(Read.declaring(component, before))
        counted_after = after.without(uncounted)
        group_of = {f: g for g in after.cycle_groups for f in g}
        changed = after.dependencies - before.dependencies
        counted = [d for d in changed if d[1] not in uncounted]
        added = []
        for a, b in sorted(counted):
            inside = a in group_of and group_of[a] == group_of.get(b)
            added.append(Dependency(importer=a, imported=b, inside_cycle=inside))
        joined = list(Read.joined(before, after))
        working = list(Read.working(component, after, uncounted))
        reach_before = SharedReach(reach=counted_before.reach_among(common)).reach
        reach_after = SharedReach(reach=counted_after.reach_among(common)).reach
        return ComponentChange(name=str(component.name), files_on_both_sides=len(common), reach_before=reach_before,
                               reach_after=reach_after, added=tuple(added), joined=tuple(joined),
                               working=tuple(working))

    @staticmethod
    def joined(before: Graph, after: Graph) -> Iterator[Joined]:
        """Each cycle group a change made or grew.

        Args:
            before: A component's graph at the base.
            after: Its graph in the working tree.

        Returns:
            Each one, with the files that joined it.
        """
        for group in after.cycle_groups:
            overlapping = [g for g in before.cycle_groups if set(g) & set(group)]
            was = max(overlapping, key=len, default=())
            fresh = sorted(set(group).difference(was))
            if fresh:
                yield Joined(before=len(was), after=len(group), joined=tuple(fresh))

    @staticmethod
    def working(component: Component, graph: Graph, uncounted: frozenset[Path]) -> Iterator[Working]:
        """Each file named as a declaration file that reaches a file that does work.

        Args:
            component: The component.
            graph: Its graph on one side.
            uncounted: Its declaration files there that only declare.

        Returns:
            Each one, with the first file that does work it reaches.
        """
        named = Read.named(component, graph)
        for f in sorted(named.difference(uncounted)):
            doing = graph.reach[f].difference(named)
            if doing:
                yield Working(path=f, reaches=min(doing))

    @staticmethod
    def boundary(name: str, before: frozenset[tuple[Path, Path]], after: frozenset[tuple[Path, Path]]) -> BoundaryChange:
        """What a change added across one boundary.

        Args:
            name: The boundary's name.
            before: Its dependencies at the base.
            after: Its dependencies in the working tree.

        Returns:
            The dependencies only the working tree has.
        """
        added = [Dependency(importer=a, imported=b) for a, b in sorted(after.difference(before))]
        return BoundaryChange(name=name, added=tuple(added))

    @staticmethod
    def named(component: Component, graph: Graph) -> frozenset[Path]:
        """The files of one side the component names as declaration files.

        Args:
            component: The component.
            graph: Its graph on that side.

        Returns:
            Those files, whatever they import.
        """
        named = {f for f in graph.edges if Read.declares(component, f)}
        return frozenset(named)

    @staticmethod
    def declares(component: Component, path: Path) -> bool:
        """Say whether a file of a component is named as one of its declaration files.

        Args:
            component: The component.
            path: One of its files.

        Returns:
            Whether a pattern of its `declarations` matches it.
        """
        matched = [Exclusion.matches(pattern, path) for pattern in component.declarations]
        return any(matched)

    @staticmethod
    def declaring(component: Component, graph: Graph) -> frozenset[Path]:
        """The declaration files of one side that only declare: an import of one is no path in the shared reach.

        Args:
            component: The component.
            graph: Its graph on that side.

        Returns:
            Those files.
        """
        return graph.declaring(Read.named(component, graph))


class Cli:
    """`[ROOT] [--base REF]`: the tree's data, or the change's, as JSON."""

    @staticmethod
    def main(argv: Sequence[str]) -> int:
        """Print the data.

        Args:
            argv: The arguments, without the program's name.

        Returns:
            0; 2 when the settings or the commit cannot be read.
        """
        ap = argparse.ArgumentParser(prog="python -m regression_linter.quality.coupling_data",
                                     description=(__doc__ or "").splitlines()[0])
        ap.add_argument("root", nargs="?", type=pathlib.Path, help="a folder of the repository (default: here)")
        ap.add_argument("--base", metavar="REF", help="compare the working tree with REF")
        args = ap.parse_args(argv)
        try:
            root = Tree.toplevel(Area.root(args.root))
            settings = Settings.of(root)
            surveyed = Told.surveyed(settings)
            tree = RepoTree(root)
            own = Exclusion(patterns=(*(settings.exclude or ()), *settings.extend_exclude), generated=False)
            head = Survey(Listed(tree, None, own), surveyed)
            if args.base is None:
                said = Read.tree(head).model_dump(mode="json")
            else:
                sha = tree.resolve(args.base)
                if sha is None:
                    said = f"{args.base} names no commit here"
                    raise NoBase(said)
                said = Read.change(Survey(Listed(tree, sha, own), surveyed), head, sha).model_dump(mode="json")
        except (BadSettings, NoBase, NothingRead, NotDefined) as refused:
            print("coupling:", refused, file=sys.stderr)
            return 2
        print(json.dumps(said, indent=1, sort_keys=True, ensure_ascii=False))
        return 0


if __name__ == "__main__":
    sys.exit(Cli.main(sys.argv[1:]))
