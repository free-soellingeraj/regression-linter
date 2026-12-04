"""THE PROFILE OF ONE CHANGE: what it is made of, and how it moves every count.

Before is each count's record at the change's base, after the count read from its head; it prints and gates nothing.
    [--base REF] [--head REF] [--markdown | --json] | --pull-requests

`--json` prints the profile as JSON: every count's reading at the head (`readings`: each number's total and the
files that hold it), and each number before and after the change, in all and in the files it touched (`moved`).
It is the one output a coding assistant reads.
"""
from __future__ import annotations

import argparse
import subprocess
from collections import Counter
from collections.abc import Iterator, Sequence
from email.utils import parseaddr
from enum import StrEnum

from pydantic import ConfigDict, Field, TypeAdapter, ValidationError

from regression_linter.changes.files import Classes, Commits, Sides, Unknown
from regression_linter.changes.made_of import MadeOf, Part, Row
from regression_linter.config import Changes, RepoPath, Repository
from regression_linter.counts import Moved, Unnamed
from regression_linter.counts.registry import Counts, Readings, Unread
from regression_linter.floors import Frozen
from regression_linter.readers.change_base import NoBase
from regression_linter.readers.repo_tree import RepoTree

#: The description's section: its heading, and the start of its last line (`END`), by which a section written by
#: any version is found.
HEADING = "## Profile"
END_MARK = "<!-- the profile ends here"
END = f"{END_MARK} -->"
#: The rows whose functions and classes are counted.
DECLARING = frozenset({Row.CODE, Row.TESTS})
#: The plain print's widths: a row's name, and each number.
WIDE, NUMBER = 52, 14
WRITES = "write the section into every open pull request into the base branch"
#: The trailer a commit names its model in, what a commit without one is counted as, and a change with no commit.
TRAILER = "Co-Authored-By"
UNNAMED = "no model named"
NO_COMMIT = "no commit yet"
#: What the change column says of a number only the head's tools name: it was never counted, so it has no before.
NEW = "new in this change"
#: What making one pull request's profile can raise: its head's tools fail, their reading does not parse, or git
#: or gh refuses.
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
            value: `A Model 1.0 <noreply@example.com>`.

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
            `Written with: A Model 1.0 (12 commits), no model named (1 commit).`; `no commit yet` for none.
        """
        if not writers:
            return f"Written with: {NO_COMMIT}."
        units = ["commit" if writer.commits == 1 else "commits" for writer in writers]
        named = [f"{writer.name} ({writer.commits} {unit})" for writer, unit in zip(writers, units)]
        return f"Written with: {', '.join(named)}."


class Profile(Frozen):
    """One change: its ends, its models, what it is made of, each number before and after, the counts not
    compared, and every count's reading at its head."""
    base: str
    head: str | None
    written_with: tuple[Writer, ...]
    made_of: MadeOf
    moved: tuple[Moved, ...]
    #: Members of the repository's set of counts.
    unread: tuple[StrEnum, ...]
    #: Every count's reading at the head: each number's total and the files that hold it.
    readings: Readings
    #: The numbers the head's tools report that this version has no name for.
    new: tuple[Unnamed, ...] = ()

    @classmethod
    def of(cls, tree: RepoTree, base: str, head: str | None, counts: Counts, changes: Changes) -> Profile:
        """Profile a change.

        Args:
            tree: The repository.
            base: Its first commit.
            head: Its last; None for the working tree.
            counts: The repository's counts.
            changes: What the reading of a change is told of the repository.

        Returns:
            The profile.
        """
        sides = Sides(tree, base, head)
        spread = Classes(sides, changes).spread(sides.touched())
        made = MadeOf.of(sides, spread)
        touched = [RepoPath(each.path) for each in spread.touched]
        after = counts.here() if head is None else counts.at(tree, head)
        moved, unread = Profile.compared(tree, base, after, frozenset(touched), counts)
        written = Writers.of(tree, base, head)
        new = Profile.added(after, counts)
        return cls(base=base, head=head, written_with=written, made_of=made, moved=moved, unread=unread,
                   readings=after, new=new)

    @staticmethod
    def added(after: Readings, counts: Counts) -> tuple[Unnamed, ...]:
        """Find the numbers the head's tools report that this version has no name for.

        Args:
            after: The readings at the head.
            counts: The repository's counts.

        Returns:
            Each, in the order of the counts and of the head's readings.
        """
        readings = [after.of(count.name) for count in counts.profiled]
        found = [tally for reading in readings if reading is not None for tally in reading.unnamed]
        return tuple(found)

    @staticmethod
    def compared(tree: RepoTree, base: str, after: Readings, touched: frozenset[RepoPath],
                 counts: Counts) -> tuple[tuple[Moved, ...], tuple[StrEnum, ...]]:
        """Compare each profiled count's record at the base with its reading at the head.

        Args:
            tree: The repository.
            base: The base.
            after: The readings at the head.
            touched: The files the change touched.
            counts: The repository's counts.

        Returns:
            Each number, in the order of the repository's set of numbers; and the counts with no record at the base
            or no reading at the head.
        """
        moved: list[Moved] = []
        unread: list[StrEnum] = []
        for count in counts.profiled:
            held, now = tree.read(base, count.record), after.of(count.name)
            if held is None or now is None:
                unread.append(count.name)
                continue
            before = count.held(held.decode("utf-8"))
            moved += count.differ(before, now, touched)
        ordered = sorted(moved, key=counts.ranked)
        return tuple(ordered), tuple(unread)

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
    def section(profile: Profile, branch: str) -> str:
        """Write a profile as the section.

        Args:
            profile: The profile.
            branch: The branch the change's base is on, as the headline names it.

        Returns:
            The section, heading to last line.
        """
        made = profile.made_of
        parts = [Shown.part(part) for part in made.parts if part.files or part.lines]
        moved = [*(Shown.moved(each) for each in profile.shown), *(Shown.new(each) for each in profile.new)]
        counts = Markdown.table(Markdown.COUNTS, moved) if moved else ["No count moved."]
        written = Writers.line(profile.written_with)
        lines = [HEADING, "", Markdown.headline(profile, branch), "", written, "",
                 *Markdown.table(Markdown.MADE_OF, parts), "", *counts, *Markdown.worse(profile),
                 *Markdown.unread(profile), END]
        return "\n".join(lines)

    @staticmethod
    def headline(profile: Profile, branch: str) -> str:
        """Say how big the change is and how much is code a person wrote.

        Args:
            profile: The profile.
            branch: The branch the change's base is on.

        Returns:
            The sentence.
        """
        made = profile.made_of
        code = made.part(Row.CODE)
        lines = Shown.number(made.lines)
        head = "the working tree" if profile.head is None else f"`{profile.head[:12]}`"
        return (f"{lines} changed lines; **{made.share}% are code a person wrote** ({code.functions} functions, "
                f"{code.classes} classes). From `{profile.base[:12]}` on `{branch}` to {head}.")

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
    def lines(profile: Profile, branch: str) -> Iterator[str]:
        """Write the profile.

        Args:
            profile: The profile.
            branch: The branch the change's base is on.

        Returns:
            Its lines.
        """
        yield Markdown.headline(profile, branch)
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
        """Put the section in a description, in place of the one there or at its end. The one there ends at the
        first line after its heading that starts with `END_MARK`, whatever version wrote it.

        Args:
            body: The description.
            section: The section.

        Returns:
            The description, nothing else changed.
        """
        lines = body.split("\n")
        start = lines.index(HEADING) if HEADING in lines else None
        ends = [] if start is None else [at for at in range(start, len(lines)) if lines[at].startswith(END_MARK)]
        if start is None or not ends:
            kept = body.rstrip("\n")
            return f"{kept}\n\n{section}\n"
        replaced = [*lines[:start], section, *lines[ends[0] + 1:]]
        return "\n".join(replaced)


class PullRequest(Frozen):
    """One open pull request as `gh` answers: GitHub's data, read leniently."""
    model_config = ConfigDict(frozen=True, extra="ignore", populate_by_name=True)
    number: int
    head: str = Field(alias="headRefOid")
    body: str


class PullRequests:
    """The open pull requests into the base branch, on the repository's GitHub (`Repository.github`)."""
    LISTED: TypeAdapter[list[PullRequest]] = TypeAdapter(list[PullRequest])

    @staticmethod
    def open(repository: Repository) -> list[PullRequest]:
        """List the open pull requests into the base branch.

        Args:
            repository: The repository, its GitHub name and its base branch.

        Returns:
            Each open pull request.
        """
        _, _, branch = repository.base.partition("/")
        args = ["gh", "pr", "list", "-R", str(repository.github), "--base", branch, "--state", "open", "--limit",
                "100", "--json", "number,headRefOid,body"]
        done = subprocess.run(args, capture_output=True, text=True, check=True)
        return PullRequests.LISTED.validate_json(done.stdout)

    @staticmethod
    def write(tree: RepoTree, pull: PullRequest, repository: Repository, counts: Counts, changes: Changes) -> str:
        """Profile one pull request and write its section.

        Args:
            tree: The repository's files.
            pull: The pull request.
            repository: The repository, its remote and base branch (`Repository.base`, `remote/branch`).
            counts: Its counts.
            changes: What the reading of a change is told of it.

        Returns:
            What was done.
        """
        remote, _, branch = repository.base.partition("/")
        subprocess.run(["git", "-C", str(tree.root), "fetch", "-q", remote, pull.head], capture_output=True, check=True)
        base = tree.merge_base(pull.head, repository.base)
        if base is None:
            return f"#{pull.number}: shares no history with {repository.base}"
        section = Markdown.section(Profile.of(tree, base, pull.head, counts, changes), branch)
        body = Description.with_section(pull.body, section)
        if body == pull.body:
            return f"#{pull.number}: its profile is already there"
        PullRequests.edit(pull, body, repository)
        return f"#{pull.number}: wrote its profile"

    @staticmethod
    def edit(pull: PullRequest, body: str, repository: Repository) -> None:
        """Write a pull request's description.

        Args:
            pull: The pull request.
            body: Its new description.
            repository: The repository, its GitHub name.
        """
        args = ["gh", "pr", "edit", str(pull.number), "-R", str(repository.github), "--body-file", "-"]
        subprocess.run(args, input=body, capture_output=True, text=True, check=True)

    @staticmethod
    def write_all(tree: RepoTree, repository: Repository, counts: Counts, changes: Changes) -> int:
        """Profile every open pull request into the base branch and write each section; one that cannot be profiled
        stops none of the others, and the run names it at the end.

        Args:
            tree: The repository's files.
            repository: The repository.
            counts: Its counts.
            changes: What the reading of a change is told of it.

        Returns:
            1 when any could not be profiled, else 0.
        """
        refused: list[str] = []
        for pull in PullRequests.open(repository):
            try:
                said = PullRequests.write(tree, pull, repository, counts, changes)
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
    def main(argv: Sequence[str], repository: Repository, changes: Changes, counts: Counts) -> int:
        """Answer the command line.

        Args:
            argv: The arguments.
            repository: The repository the change is in.
            changes: What the reading of a change is told of it.
            counts: Its counts.

        Returns:
            The exit code: 2 when a commit named is not here, or pull requests are asked of a repository with no
            GitHub name.
        """
        args = ChangeProfile.parser().parse_args(argv)
        tree = RepoTree(repository.root, repository.renames)
        _, _, branch = repository.base.partition("/")
        if args.pull_requests and repository.github is None:
            print("✗ change profile: the repository names no GitHub repository to write to")
            return 2
        if args.pull_requests:
            return PullRequests.write_all(tree, repository, counts, changes)
        try:
            base, head = Commits.sides(tree, args.base, args.head, repository.base)
        except (NoBase, Unknown) as refused:
            said = f"✗ change profile: {refused}"
            print(said)
            return 2
        profile = Profile.of(tree, base, head, counts, changes)
        print(ChangeProfile.shown(profile, branch, args.markdown, args.json))
        return 0

    @staticmethod
    def shown(profile: Profile, branch: str, markdown: bool, as_json: bool) -> str:
        """Write the profile as it was asked for.

        Args:
            profile: The profile.
            branch: The branch the change's base is on.
            markdown: Whether `--markdown` was given: the section a pull request carries.
            as_json: Whether `--json` was given: the profile as JSON.

        Returns:
            The text.
        """
        if as_json:
            return profile.model_dump_json(indent=2)
        return Markdown.section(profile, branch) if markdown else "\n".join(Plain.lines(profile, branch))

    @staticmethod
    def parser() -> argparse.ArgumentParser:
        """Make the parser."""
        ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
        ap.add_argument("--base", help="the commit the change starts from (default: as change_base.py finds it)")
        ap.add_argument("--head", help="the commit the change ends at (default: the working tree)")
        shown = ap.add_mutually_exclusive_group()
        shown.add_argument("--markdown", action="store_true", help="print the section a pull request carries")
        shown.add_argument("--json", action="store_true", help="print the profile as JSON")
        ap.add_argument("--pull-requests", action="store_true", help=WRITES)
        return ap
