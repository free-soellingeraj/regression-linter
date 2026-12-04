"""THE MODELS FILES ARE LAID OUT ONE WAY: in each table's class the columns are in one order, and they line up.
Two rules, applied in this order by one program.

THE ORDER (the owner, 2026-11-30: "can we order the attributes", and then the order itself: "Required: PK, FK,
Other. Not required with default. Not required no default"). First what a row cannot be written without, then
what has a default, then what may be left empty; in each of the three, primary keys, then foreign keys, then
the rest. After the columns, what is read with them.

    message_id: Mapped[MessageId]        = mapped_column(MirrorTable.refers_to("messages.id"))   # required, a foreign key
    role:       Mapped[RecipientRole]                                                            # required
    position:   Mapped[int]              = mapped_column(default=0)                              # it has a default
    handle_id:  Mapped[HandleId | None]  = mapped_column(MirrorTable.refers_to("handles.id"))    # may be empty, a foreign key
    name:       Mapped[str | None]                                                               # may be empty
    handle:     Mapped[Handle | None]    = relationship(lazy="joined", viewonly=True)            # read with it

A column is REQUIRED when it has no default and may not be empty; a column with a default is not, whether or not
it may be empty; one with none that may be empty (`Mapped[X | None]`, or `nullable=True`) is left empty by a row
that does not say. A primary key is first whatever else it says. A table's `id` is its base's, so most classes
begin with their required foreign keys. Within a group a column keeps the place it had. A comment written
directly above a column is that column's and moves with it; so does a comment that carries on beside it on the
lines below (set further in than the column). The order of a class's columns is the order of its table's, so a
class this moves is a change to its database's first revision (AGENTS.md §15).

THE ALIGNMENT (the owner, 2026-11-30: "can we make the Mapping and mapped_column definitions justified formatting
so that they all line up and are easier to read?"). Per class: the names are padded to the class's longest, and
the annotations of the columns that have a value to the longest of those. A value that runs over several lines
hangs: its later lines start eight spaces in from the column's name, each keeping its own depth below that.

Each rule proves what it did before anything is written: ordering leaves each class the same statements and the
file the same comments; aligning leaves the file's syntax tree as it was; and applying either again changes
nothing more.

    prototypes/server/.venv/bin/python -m tools.ci.quality.models_layout           # say which files are not laid out
    prototypes/server/.venv/bin/python -m tools.ci.quality.models_layout --write   # lay them out

A column added out of its place, or with a longer name than any before it, moves lines of its class: run
`--write` and commit what it moved with the column. `tools/ci/tests/test_models_ordered.py` and
`tools/ci/tests/test_models_aligned.py` are red until then.
"""
from __future__ import annotations

import argparse
import ast
import pathlib
import sys
from abc import ABC, abstractmethod
from enum import StrEnum
from typing import ClassVar, NamedTuple

from tools.ci.root import REPO


class NotOnlySpaces(Exception):
    """Aligning a file would change more than its spaces, or would not settle in one pass. Nothing is written."""


class Layout(ABC):
    """One rule the models files are written by: which files, which of them keep it, and writing it where one
    does not. A rule says how a text is written by it (`written`), proving it changed nothing else; the rest is
    the same for every rule."""
    #: Every file whose classes declare columns as `name: Mapped[...] = mapped_column(...)`.
    FILES: ClassVar[tuple[str, ...]] = (
        "prototypes/node/node/models/base.py",
        "prototypes/node/node/models/mirror.py",
        "prototypes/node/node/models/directory.py",
        "prototypes/node/node/models/spool.py",
        "prototypes/server/server/models.py",
    )
    @classmethod
    @abstractmethod
    def written(cls, text: str) -> str:
        """`text` as the rule writes it, proved to differ from it in nothing the rule does not move."""

    @classmethod
    def stale(cls, root: pathlib.Path) -> list[str]:
        """The files under `root` the rule would change."""
        return [path for path in cls.FILES
                if cls.written((root / path).read_text(encoding="utf-8")) != (root / path).read_text(encoding="utf-8")]

    @classmethod
    def write(cls, root: pathlib.Path) -> list[str]:
        """Write every file under `root` that does not keep the rule as the rule writes it, and say which were."""
        changed = cls.stale(root)
        for path in changed:
            (root / path).write_text(cls.written((root / path).read_text(encoding="utf-8")), encoding="utf-8")
        return changed


class Models(Layout):
    """The alignment of the files that declare tables."""
    #: How far in from a column's name the later lines of its value start.
    HANG: ClassVar[int] = 8

    @staticmethod
    def columns(cls: ast.ClassDef, text: str) -> list[ast.AnnAssign]:
        """The class's own statements `name: Mapped[...]` or `name: Mapped[...] = value` whose name, annotation
        and value's start are on one line."""
        out = []
        for node in cls.body:
            if not (isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name)):
                continue
            said = ast.get_source_segment(text, node.annotation) or ""
            if not said.startswith("Mapped["):
                continue
            if node.annotation.end_lineno != node.lineno or (node.value is not None and node.value.lineno != node.lineno):
                continue
            out.append(node)
        return out

    @classmethod
    def once(cls, text: str) -> str:
        """`text` with each class's columns lined up."""
        lines = text.split("\n")
        for declared in [node for node in ast.walk(ast.parse(text)) if isinstance(node, ast.ClassDef)]:
            group = cls.columns(declared, text)
            if not group:
                continue
            names = max(len(node.target.id) for node in group if isinstance(node.target, ast.Name)) + 1
            widths = [node.annotation.end_col_offset - node.annotation.col_offset for node in group
                      if node.value is not None and node.annotation.end_col_offset is not None]
            annotations = max(widths, default=0)
            for node in group:
                cls._one(lines, node, names, annotations)
        return "\n".join(lines)

    @classmethod
    def _one(cls, lines: list[str], node: ast.AnnAssign, names: int, annotations: int) -> None:
        """Line up one column's declaration in `lines`, and hang its value's later lines under it."""
        if not isinstance(node.target, ast.Name) or node.end_lineno is None:
            return
        line = lines[node.lineno - 1]
        head = line[:node.target.col_offset] + (node.target.id + ":").ljust(names) + " "
        annotation = line[node.annotation.col_offset:node.annotation.end_col_offset]
        if node.value is None:
            lines[node.lineno - 1] = (head + annotation + line[node.annotation.end_col_offset:]).rstrip()
            return
        lines[node.lineno - 1] = head + annotation.ljust(annotations) + " = " + line[node.value.col_offset:]
        later = [at for at in range(node.lineno, node.end_lineno) if lines[at].strip()]
        depths = {at: len(lines[at]) - len(lines[at].lstrip(" ")) for at in later}
        least = min(depths.values(), default=0)
        for at in later:
            lines[at] = " " * (node.target.col_offset + cls.HANG + depths[at] - least) + lines[at].lstrip(" ")

    @classmethod
    def written(cls, text: str) -> str:
        """`text` aligned, proved to differ from it in spaces alone and to be settled."""
        new = cls.once(text)
        if ast.dump(ast.parse(new)) != ast.dump(ast.parse(text)):
            raise NotOnlySpaces("the syntax tree would change")
        if cls.once(new) != new:
            raise NotOnlySpaces("aligning twice gives a different text")
        return new


class NotOnlyTheOrder(Exception):
    """Ordering a file would change more than the order of its columns, or would not settle in one pass.
    Nothing is written."""


class NotOneBlock(Exception):
    """A class's columns are not one run of lines: something that is no column, and no comment of one, stands
    between two of them. The tool moves nothing in such a class; a person sets the columns together first."""

    def __init__(self, table: str, column: str) -> None:
        super().__init__(f"{table}: something that is not a column stands before `{column}`, among the columns")
        self.table, self.column = table, column


class Need(StrEnum):
    """Whether a row can be written without saying the column."""
    REQUIRED = "required"                        # no default, and it may not be empty
    DEFAULTED = "not required, with a default"   # a row that does not say it takes the default
    MAY_BE_EMPTY = "not required, no default"    # a row that does not say it leaves it empty


class Kind(StrEnum):
    """What a declaration of a table's class is."""
    PRIMARY_KEY = "primary key"          # `mapped_column(primary_key=True)`
    FOREIGN_KEY = "foreign key"          # `mapped_column(<Base>.refers_to(...))` or `mapped_column(ForeignKey(...))`
    OTHER = "other"                      # every other column
    READ_WITH_IT = "relationship"        # `relationship(...)`: no column, written after them


class Place(NamedTuple):
    """Where one declaration belongs among the others of its class: a column's need and its kind, or a
    relationship, which has no need and is written after every column."""
    need: Need | None
    kind: Kind


class Order(Layout):
    """The order of each class's columns."""
    #: The order the needs are written in, and within each the kinds.
    NEEDS: ClassVar[tuple[Need, ...]] = (Need.REQUIRED, Need.DEFAULTED, Need.MAY_BE_EMPTY)
    KINDS: ClassVar[tuple[Kind, ...]] = (Kind.PRIMARY_KEY, Kind.FOREIGN_KEY, Kind.OTHER, Kind.READ_WITH_IT)
    #: The functions whose call, as an argument of `mapped_column`, makes the column a foreign key.
    REFERS: ClassVar[frozenset[str]] = frozenset({"refers_to", "ForeignKey"})
    #: The arguments of `mapped_column` that give a column a default.
    DEFAULTS: ClassVar[frozenset[str]] = frozenset({"default", "default_factory", "insert_default", "server_default"})

    @staticmethod
    def _called(call: ast.expr) -> str | None:
        """The name a call calls (`mapped_column`, `refers_to`), or None for what is no call by a name."""
        if not isinstance(call, ast.Call):
            return None
        if isinstance(call.func, ast.Attribute):
            return call.func.attr
        return call.func.id if isinstance(call.func, ast.Name) else None

    @staticmethod
    def _said(call: ast.Call | None, name: str) -> object:
        """What a call's keyword `name` is set to, when it is a plain value (`True`, `None`); else `...`."""
        for word in ([] if call is None else call.keywords):
            if word.arg == name and isinstance(word.value, ast.Constant):
                return word.value.value
        return ...

    @classmethod
    def _may_be_empty(cls, node: ast.AnnAssign, call: ast.Call | None) -> bool:
        """Whether the column may hold nothing: `nullable=` where the column says it, else its type's `| None`."""
        said = cls._said(call, "nullable")
        if said is True or said is False:
            return said
        held = node.annotation.slice if isinstance(node.annotation, ast.Subscript) else node.annotation
        parts: list[ast.expr] = [held]
        while parts:                                     # `X | None`, however many alternatives it names
            part = parts.pop()
            if isinstance(part, ast.BinOp) and isinstance(part.op, ast.BitOr):
                parts += [part.left, part.right]
            elif isinstance(part, ast.Constant) and part.value is None:
                return True
        return False

    @classmethod
    def place(cls, node: ast.AnnAssign) -> Place:
        """Where one declaration belongs, read from its type and its value."""
        call = node.value if isinstance(node.value, ast.Call) else None
        if call is not None and cls._called(call) == "relationship":
            return Place(None, Kind.READ_WITH_IT)
        if cls._said(call, "primary_key") is True:
            return Place(Need.REQUIRED, Kind.PRIMARY_KEY)
        kind = (Kind.FOREIGN_KEY if call is not None and any(cls._called(argument) in cls.REFERS for argument in call.args)
                else Kind.OTHER)
        if call is not None and any(word.arg in cls.DEFAULTS for word in call.keywords):
            return Place(Need.DEFAULTED, kind)
        return Place(Need.MAY_BE_EMPTY if cls._may_be_empty(node, call) else Need.REQUIRED, kind)

    @classmethod
    def rank(cls, place: Place) -> tuple[int, int]:
        """A place as a number to sort by: its need, then its kind; a relationship after every column."""
        return (len(cls.NEEDS) if place.need is None else cls.NEEDS.index(place.need), cls.KINDS.index(place.kind))

    @staticmethod
    def declared(cls: ast.ClassDef, text: str) -> list[ast.AnnAssign]:
        """The class's own `name: Mapped[...]` statements, columns and relationships, in the order written."""
        return [node for node in cls.body
                if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name)
                and (ast.get_source_segment(text, node.annotation) or "").startswith("Mapped[")]

    @classmethod
    def places(cls, text: str) -> dict[str, list[Place]]:
        """Each class of `text` that declares any, with the place of each of its declarations as written."""
        found = {declared.name: [cls.place(node) for node in cls.declared(declared, text)]
                 for declared in ast.walk(ast.parse(text)) if isinstance(declared, ast.ClassDef)}
        return {name: places for name, places in found.items() if places}

    @classmethod
    def in_order(cls, places: list[Place]) -> bool:
        """Whether declarations in these places are written in the one order."""
        return places == sorted(places, key=cls.rank)

    @staticmethod
    def _comment(line: str) -> bool:
        """Whether a line is a comment and nothing else, and no heading of a part of the class."""
        said = line.strip()
        return said.startswith("#") and not said.startswith("# ──")

    @staticmethod
    def _depth(line: str) -> int:
        return len(line) - len(line.lstrip(" "))

    @classmethod
    def once(cls, text: str) -> str:
        """`text` with each class's columns in order. Raises `NotOneBlock`."""
        lines = text.split("\n")
        classes = [node for node in ast.walk(ast.parse(text)) if isinstance(node, ast.ClassDef)]
        for declared in sorted(classes, key=lambda each: -each.lineno):     # from the bottom: lines above stay put
            columns = [node for node in cls.declared(declared, text) if cls.place(node).kind is not Kind.READ_WITH_IT]
            if cls.in_order([cls.place(node) for node in columns]):
                continue
            units: list[tuple[Place, list[str]]] = []
            first, floor = 0, 0
            for node in columns:
                if not isinstance(node.target, ast.Name) or node.end_lineno is None:
                    continue
                start = node.lineno
                while start - 1 > floor and cls._comment(lines[start - 2]) and cls._depth(lines[start - 2]) == node.col_offset:
                    start -= 1                           # the comment directly above it, at its own depth, is its own
                if floor and start != floor + 1:
                    raise NotOneBlock(declared.name, node.target.id)
                first = first or start
                end = node.end_lineno
                while end < len(lines) and cls._comment(lines[end]) and cls._depth(lines[end]) > node.col_offset:
                    end += 1                             # a comment carried on beside it, set further in, is its own
                units.append((cls.place(node), lines[start - 1:end]))
                floor = end
            ordered = sorted(units, key=lambda unit: cls.rank(unit[0]))
            lines[first - 1:floor] = [line for _place, unit in ordered for line in unit]
        return "\n".join(lines)

    @staticmethod
    def _statements(text: str) -> list[list[str]]:
        """Each class's statements, as the parser reads them and sorted: what a change of order alone leaves."""
        return [sorted(ast.dump(node) for node in declared.body)
                for declared in ast.walk(ast.parse(text)) if isinstance(declared, ast.ClassDef)]

    @staticmethod
    def _comments(text: str) -> list[str]:
        """Every comment line of `text`, sorted: none is lost and none is made by a change of order."""
        return sorted(line.strip() for line in text.split("\n") if line.strip().startswith("#"))

    @classmethod
    def written(cls, text: str) -> str:
        """`text` in order, proved to hold the same statements in each class, the same comments, and to be
        settled."""
        new = cls.once(text)
        if cls._statements(new) != cls._statements(text) or cls._comments(new) != cls._comments(text):
            raise NotOnlyTheOrder("a class would hold other statements, or the file other comments, than it did")
        if cls.once(new) != new or not all(cls.in_order(places) for places in cls.places(new).values()):
            raise NotOnlyTheOrder("ordering twice gives a different text, or leaves a class out of order")
        return new


class Laid(Layout):
    """Both rules, as a file is written by them: its columns in order, then lined up."""

    @classmethod
    def written(cls, text: str) -> str:
        return Models.written(Order.written(text))


class Main:
    """The command line."""

    @staticmethod
    def run(argv: list[str]) -> int:
        parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
        parser.add_argument("--write", action="store_true", help="lay the files out; without it, only say which are not")
        args = parser.parse_args(argv)
        if args.write:
            for path in Laid.write(REPO):
                print("laid out " + path)
            return 0
        stale = Laid.stale(REPO)
        for path in stale:
            print("not laid out: " + path + " (run python -m tools.ci.quality.models_layout --write)")
        return 1 if stale else 0


if __name__ == "__main__":
    sys.exit(Main.run(sys.argv[1:]))
