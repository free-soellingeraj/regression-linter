"""THE PROFILE OF ONE CHANGE: what it is made of, and how it moves every count.

Before is each count's record at the change's base, after the count read from its head; it prints and gates nothing.
    python -m tools.ci.quality.change_profile [--base REF] [--head REF] [--markdown] | --pull-requests
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from collections import Counter
from collections.abc import Iterator, Sequence
from email.utils import parseaddr

from pydantic import ConfigDict, Field, TypeAdapter, ValidationError

from tools.ci.quality.change_spread import Classes, Cli, Sides, Unknown
from tools.ci.quality.counts import Count, CountName, Moved, Number, Unnamed
from tools.ci.quality.counts.registry import COUNTS, Readings, Unread
from tools.ci.quality.floor_record import Frozen
from tools.ci.quality.made_of import MadeOf, Part, Row
from tools.ci.quality.minimum_set import RepoPath
from tools.ci.readers.change_base import BASE_REF, NoBase
from tools.ci.readers.repo_tree import RepoTree
from tools.ci.root import REPO

REPOSITORY = "free-soellingeraj/matterboard-secure"
REMOTE, _, BASE_BRANCH = BASE_REF.partition("/")
#: The counts a profile compares: those whose input a branch carries.
PROFILED: list[Count] = [count for count in COUNTS if count.carried_by_a_branch]
#: The description's section: its heading and its last line.
HEADING = "## Profile"
END = "<!-- the profile ends here: python -m tools.ci.quality.change_profile -->"
ORDER = {number: at for at, number in enumerate(Number)}
#: The rows whose functions and classes are counted.
DECLARING = frozenset({Row.CODE, Row.TESTS})
#: The plain print's widths: a row's name, and each number.
WIDE, NUMBER = 52, 14
WRITES = f"write the section into every open pull request into {BASE_BRANCH}"
#: The trailer a commit names its model in, what a commit without one is counted as, and a change with no commit.
TRAILER = "Co-Authored-By"
UNNAMED = "no model named"
NO_COMMIT = "no commit yet"
#: What the change column says of a number only the head's tools name: it was never counted, so it has no before.
NEW = "new in this change"
#: What profiling one pull request can raise: its head's tools fail, their reading does not parse, git or gh refuses.
UNPROFILED = (Unread, ValidationError, subprocess.CalledProcessError)


class Writer(Frozen):
    """A model a change's commits name, and how many of them name it."""
    name: str
    commits: int


class Writers:
    """The models a change's commits say they were written with."""

    @staticmethod
    def of(tree: RepoTree, base: str, head: str | None) -> tuple[Writer, ...]:
        """Count the models named in each commit of a change, merges left out.

        Args:
            tree: The repository.
            base: The change's first commit.
            head: Its last; None for the working tree, whose commits end at `HEAD`.

        Returns:
            Each model and its commits, the most first; a commit naming none counts as `UNNAMED`.
        """
        last = head or "HEAD"
        commits = tree.trailers(base, last, TRAILER)
        named = [name for values in commits for name in Writers.names(values)]
        unnamed = [UNNAMED for values in commits if not values]
        counted = Counter([*named, *unnamed])
        writers = [Writer(name=name, commits=count) for name, count in sorted(counted.items(), key=Writers.order)]
        return tuple(writers)

    @staticmethod
    def names(values: Sequence[str]) -> list[str]:
        """Name the models one commit names, each once.

        Args:
            values: The commit's trailer values.

        Returns:
            The names, in order.
        """
        found = {Writers.name(value) for value in values}
        return sorted(found)

    @staticmethod
    def name(value: str) -> str:
        """Read a model's name from a trailer's value, its address left off.

        Args:
            value: `Claude Opus 5.5 <noreply@anthropic.com>`.

        Returns:
            The name; the whole value when it has none.
        """
        name, _address = parseaddr(value)
        return name or value

    @staticmethod
    def order(item: tuple[str, int]) -> tuple[int, str]:
        """Order models by their commits, the most first, then by name.

        Args:
            item: A model and its commits.

        Returns:
            The key.
        """
        name, count = item
        return -count, name

    @staticmethod
    def line(writers: Sequence[Writer]) -> str:
        """Say what a change was written with.

        Args:
            writers: The models and their commits.

        Returns:
            `Written with: Claude Opus 5.5 (12 commits), no model named (1 commit).`; `no commit yet` for none.
        """
        if not writers:
            return f"Written with: {NO_COMMIT}."
        units = ["commit" if writer.commits == 1 else "commits" for writer in writers]
        named = [f"{writer.name} ({writer.commits} {unit})" for writer, unit in zip(writers, units)]
        return f"Written with: {', '.join(named)}."


class Profile(Frozen):
    """One change: its ends, its models, what it is made of, each number before and after, and the counts not
    compared."""
    base: str
    head: str | None
    written_with: tuple[Writer, ...]
    made_of: MadeOf
    moved: tuple[Moved, ...]
    unread: tuple[CountName, ...]
    #: The numbers the head's tools report that this version has no name for.
    new: tuple[Unnamed, ...] = ()

    @classmethod
    def of(cls, tree: RepoTree, base: str, head: str | None) -> Profile:
        """Profile a change.

        Args:
            tree: The repository.
            base: Its first commit.
            head: Its last; None for the working tree.

        Returns:
            The profile.
        """
        sides = Sides(tree, base, head)
        spread = Classes(sides).spread(sides.touched())
        made = MadeOf.of(sides, spread)
        touched = [RepoPath(each.path) for each in spread.touched]
        after = Readings.here() if head is None else Readings.at(tree, head)
        moved, unread = Profile.compared(tree, base, after, frozenset(touched))
        written = Writers.of(tree, base, head)
        new = Profile.added(after)
        return cls(base=base, head=head, written_with=written, made_of=made, moved=moved, unread=unread, new=new)

    @staticmethod
    def added(after: Readings) -> tuple[Unnamed, ...]:
        """Find the numbers the head's tools report that this version has no name for.

        Args:
            after: The readings at the head.

        Returns:
            Each, in the order of the counts and of the head's readings.
        """
        readings = [after.of(count.name) for count in PROFILED]
        found = [tally for reading in readings if reading is not None for tally in reading.unnamed]
        return tuple(found)

    @staticmethod
    def compared(tree: RepoTree, base: str, after: Readings,
                 touched: frozenset[RepoPath]) -> tuple[tuple[Moved, ...], tuple[CountName, ...]]:
        """Compare each profiled count's record at the base with its reading at the head.

        Args:
            tree: The repository.
            base: The base.
            after: The readings at the head.
            touched: The files the change touched.

        Returns:
            Each number, in `Number`'s order; and the counts with no record at the base or no reading at the head.
        """
        moved: list[Moved] = []
        unread: list[CountName] = []
        for count in PROFILED:
            held, now = tree.read(base, count.record), after.of(count.name)
            if held is None or now is None:
                unread.append(count.name)
                continue
            before = count.held(held.decode("utf-8"))
            moved += count.differ(before, now, touched)
        ordered = sorted(moved, key=Profile.order)
        return tuple(ordered), tuple(unread)

    @staticmethod
    def order(moved: Moved) -> int:
        """Place a number as the profile shows it.

        Args:
            moved: The number.

        Returns:
            Its place in `Number`.
        """
        return ORDER[moved.number]

    @property
    def shown(self) -> tuple[Moved, ...]:
        """The numbers the change moved."""
        found = [moved for moved in self.moved if moved.moved]
        return tuple(found)

    @property
    def worse(self) -> tuple[Moved, ...]:
        """The numbers the change made worse."""
        found = [moved for moved in self.moved if moved.worse]
        return tuple(found)


class Shown:
    """Numbers as the profile writes them."""

    @staticmethod
    def number(value: float) -> str:
        """Write a number, a whole one with thousands marked, any other to two places.

        Args:
            value: The number.

        Returns:
            Its text.
        """
        whole = float(value).is_integer()
        return f"{int(value):,}" if whole else f"{value:,.2f}"

    @staticmethod
    def change(moved: Moved) -> str:
        """Write how far a number moved, signed.

        Args:
            moved: The number.

        Returns:
            The change; nothing when it did not move.
        """
        change = moved.after - moved.before
        if not change:
            return ""
        sign = "+" if change > 0 else "-"
        size = Shown.number(abs(change))
        return f"{sign}{size}"

    @staticmethod
    def touched(moved: Moved) -> str:
        """Write a number in the touched files, before and after.

        Args:
            moved: The number.

        Returns:
            `before → after`; nothing for a count with no files.
        """
        if moved.touched_before is None or moved.touched_after is None:
            return ""
        before, after = Shown.number(moved.touched_before), Shown.number(moved.touched_after)
        return f"{before} → {after}"

    @staticmethod
    def part(part: Part) -> tuple[str, ...]:
        """Write one row of what a change is made of.

        Args:
            part: The row.

        Returns:
            Its cells.
        """
        declared = part.row in DECLARING
        functions = Shown.number(part.functions) if declared else ""
        classes = Shown.number(part.classes) if declared else ""
        files = Shown.number(part.files) if part.files else ""
        added, removed = Shown.number(part.added), Shown.number(part.removed)
        return Shown.sentence(part.row), files, added, removed, functions, classes

    @staticmethod
    def sentence(words: str) -> str:
        """Capitalise a cell's first letter.

        Args:
            words: The cell.

        Returns:
            The cell.
        """
        rest = words[1:]
        return f"{words[:1].upper()}{rest}"

    @staticmethod
    def moved(moved: Moved) -> tuple[str, ...]:
        """Write one number before and after.

        Args:
            moved: The number.

        Returns:
            Its cells.
        """
        number = Shown.sentence(moved.number)
        return number, Shown.number(moved.before), Shown.number(moved.after), Shown.change(moved), Shown.touched(moved)

    @staticmethod
    def new(new: Unnamed) -> tuple[str, ...]:
        """Write a number only the head's tools name: no before, its value at the head.

        Args:
            new: The number.

        Returns:
            Its cells.
        """
        number = Shown.sentence(new.number)
        return number, "", Shown.number(new.total), NEW, ""


class Markdown:
    """The section a pull request's description carries."""
    MADE_OF = ("What it is made of", "Files", "Lines added", "Lines removed", "Functions", "Classes")
    COUNTS = ("Count", "Before", "After", "Change", "In the files it touches")

    @staticmethod
    def section(profile: Profile) -> str:
        """Write a profile as the section.

        Args:
            profile: The profile.

        Returns:
            The section, heading to last line.
        """
        made = profile.made_of
        parts = [Shown.part(part) for part in made.parts if part.files or part.lines]
        moved = [*(Shown.moved(each) for each in profile.shown), *(Shown.new(each) for each in profile.new)]
        counts = Markdown.table(Markdown.COUNTS, moved) if moved else ["No count moved."]
        written = Writers.line(profile.written_with)
        lines = [HEADING, "", Markdown.headline(profile), "", written, "", *Markdown.table(Markdown.MADE_OF, parts), "",
                 *counts, *Markdown.worse(profile), *Markdown.unread(profile), END]
        return "\n".join(lines)

    @staticmethod
    def headline(profile: Profile) -> str:
        """Say how big the change is and how much is code a person wrote.

        Args:
            profile: The profile.

        Returns:
            The sentence.
        """
        made = profile.made_of
        code = made.part(Row.CODE)
        lines = Shown.number(made.lines)
        head = "the working tree" if profile.head is None else f"`{profile.head[:12]}`"
        return (f"{lines} changed lines; **{made.share}% are code a person wrote** ({code.functions} functions, "
                f"{code.classes} classes). From `{profile.base[:12]}` on `{BASE_BRANCH}` to {head}.")

    @staticmethod
    def table(heads: tuple[str, ...], rows: Sequence[tuple[str, ...]]) -> list[str]:
        """Write a table, numbers to the right.

        Args:
            heads: Its heads.
            rows: Its rows.

        Returns:
            Its lines.
        """
        rule = ["---", *(["---:"] * (len(heads) - 1))]
        written = [heads, tuple(rule), *rows]
        return [f"| {' | '.join(cells)} |" for cells in written]

    @staticmethod
    def worse(profile: Profile) -> list[str]:
        """Say what got worse, if anything.

        Args:
            profile: The profile.

        Returns:
            A blank line and the line; none when nothing got worse.
        """
        named = [f"{moved.number.value} {Shown.change(moved)}" for moved in profile.worse]
        return ["", f"**Worse:** {'; '.join(named)}."] if named else []

    @staticmethod
    def unread(profile: Profile) -> list[str]:
        """Name the counts not compared.

        Args:
            profile: The profile.

        Returns:
            A blank line and the line; none when every count was compared.
        """
        named = [name.value for name in profile.unread]
        return ["", f"Not compared (no record at the base, or no such count at the head): {', '.join(named)}."] \
            if named else []


class Plain:
    """The profile in a terminal: every number, moved or not."""

    @staticmethod
    def lines(profile: Profile) -> Iterator[str]:
        """Write the profile.

        Args:
            profile: The profile.

        Returns:
            Its lines.
        """
        yield Markdown.headline(profile)
        yield Writers.line(profile.written_with)
        yield ""
        yield from (Plain.row(Shown.part(part)) for part in profile.made_of.parts)
        yield ""
        yield from (Plain.row(Shown.moved(moved)) for moved in profile.moved)
        yield from (Plain.row(Shown.new(new)) for new in profile.new)
        yield from Markdown.worse(profile)
        yield from Markdown.unread(profile)

    @staticmethod
    def row(cells: tuple[str, ...]) -> str:
        """Write a row in columns.

        Args:
            cells: Its cells, its name first.

        Returns:
            The line.
        """
        numbers = [f"{cell:>{NUMBER}}" for cell in cells[1:]]
        right = "".join(numbers)
        return f"  {cells[0]:<{WIDE}}{right}"


class Description:
    """A pull request's description and its profile section."""

    @staticmethod
    def with_section(body: str, section: str) -> str:
        """Put the section in a description, in place of the one there or at its end.

        Args:
            body: The description.
            section: The section.

        Returns:
            The description, nothing else changed.
        """
        lines = body.split("\n")
        start = lines.index(HEADING) if HEADING in lines else None
        end = lines.index(END, start) if start is not None and END in lines[start:] else None
        if start is None or end is None:
            kept = body.rstrip("\n")
            return f"{kept}\n\n{section}\n"
        replaced = [*lines[:start], section, *lines[end + 1:]]
        return "\n".join(replaced)


class PullRequest(Frozen):
    """One open pull request as `gh` answers: GitHub's data, read leniently."""
    model_config = ConfigDict(frozen=True, extra="ignore", populate_by_name=True)
    number: int
    head: str = Field(alias="headRefOid")
    body: str


class PullRequests:
    """The open pull requests into the base branch."""
    LISTED: TypeAdapter[list[PullRequest]] = TypeAdapter(list[PullRequest])

    @staticmethod
    def open() -> list[PullRequest]:
        """List the open pull requests into the base branch."""
        args = ["gh", "pr", "list", "-R", REPOSITORY, "--base", BASE_BRANCH, "--state", "open", "--limit", "100",
                "--json", "number,headRefOid,body"]
        done = subprocess.run(args, capture_output=True, text=True, check=True)
        return PullRequests.LISTED.validate_json(done.stdout)

    @staticmethod
    def write(tree: RepoTree, pull: PullRequest) -> str:
        """Profile one pull request and write its section.

        Args:
            tree: The repository.
            pull: The pull request.

        Returns:
            What was done.
        """
        subprocess.run(["git", "-C", str(tree.root), "fetch", "-q", REMOTE, pull.head], capture_output=True, check=True)
        base = tree.merge_base(pull.head, BASE_REF)
        if base is None:
            return f"#{pull.number}: shares no history with {BASE_REF}"
        section = Markdown.section(Profile.of(tree, base, pull.head))
        body = Description.with_section(pull.body, section)
        if body == pull.body:
            return f"#{pull.number}: its profile is already there"
        PullRequests.edit(pull, body)
        return f"#{pull.number}: wrote its profile"

    @staticmethod
    def edit(pull: PullRequest, body: str) -> None:
        """Write a pull request's description.

        Args:
            pull: The pull request.
            body: Its new description.
        """
        args = ["gh", "pr", "edit", str(pull.number), "-R", REPOSITORY, "--body-file", "-"]
        subprocess.run(args, input=body, capture_output=True, text=True, check=True)

    @staticmethod
    def write_all(tree: RepoTree) -> int:
        """Profile every open pull request into the base branch and write each section; one that cannot be profiled
        stops none of the others, and the run names it at the end.

        Args:
            tree: The repository.

        Returns:
            1 when any could not be profiled, else 0.
        """
        refused: list[str] = []
        for pull in PullRequests.open():
            try:
                said = PullRequests.write(tree, pull)
            except UNPROFILED as error:
                said = f"#{pull.number}: not written"
                why = f"#{pull.number}: {error}"
                refused.append(why)
            print(said, flush=True)
        if refused:
            print("Not profiled:", *refused, sep="\n", flush=True)
        return 1 if refused else 0


class ChangeProfile:
    """The command line."""

    @staticmethod
    def main(argv: Sequence[str]) -> int:
        """Answer the command line.

        Args:
            argv: The arguments.

        Returns:
            The exit code.
        """
        args = ChangeProfile.parser().parse_args(argv)
        tree = RepoTree(REPO)
        if args.pull_requests:
            return PullRequests.write_all(tree)
        try:
            base, head = Cli.sides(tree, args.base, args.head)
        except (NoBase, Unknown) as refused:
            said = f"✗ change profile: {refused}"
            print(said)
            return 2
        profile = Profile.of(tree, base, head)
        text = Markdown.section(profile) if args.markdown else "\n".join(Plain.lines(profile))
        print(text)
        return 0

    @staticmethod
    def parser() -> argparse.ArgumentParser:
        """Make the parser."""
        ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
        ap.add_argument("--base", help="the commit the change starts from (default: as change_spread.py finds it)")
        ap.add_argument("--head", help="the commit the change ends at (default: the working tree)")
        ap.add_argument("--markdown", action="store_true", help="print the section a pull request carries")
        ap.add_argument("--pull-requests", action="store_true", help=WRITES)
        return ap


if __name__ == "__main__":
    sys.exit(ChangeProfile.main(sys.argv[1:]))
