"""The profile of one change, and what it is made of: read from made-up files written the way a later author writes
them; the section a pull request carries and its place in a description, where nothing else may change; the JSON a
coding assistant reads; and a head read by its own tools, a later or an older version of them."""
from __future__ import annotations

import json
import pathlib
import subprocess
from collections.abc import Iterator
from enum import StrEnum
from typing import ClassVar

import pytest

from regression_linter.config import Changes, RepoPath, Repository
from regression_linter.quality.change_profile import (END, ChangeProfile, Description, Markdown, Profile, PullRequest,
                                                      PullRequests, Writer, Writers)
from regression_linter.quality.change_spread import FileClass, Touch, Touched
from regression_linter.quality.counts import Count, Moved, Reading, Tally, Unnamed
from regression_linter.quality.counts.registry import Counts
from regression_linter.quality.made_of import Diff, Kind, PythonLines, Row, SwiftLines, Tallying, TypeScriptLines
from regression_linter.readers.languages import Language
from regression_linter.readers.repo_tree import RepoTree
from regression_linter.settings import PROFILE

PYTHON = '''"""A module."""
from __future__ import annotations

import json


class Store:
    """Rows."""

    def put(self, row: str) -> None:
        # a comment
        self.rows.append(row)

        def inner() -> None:
            return None


def free() -> int:
    return json.loads("1")
'''

SWIFT = '''import Foundation

// a comment
struct Ask {
    let id: String

    func send(to: String) -> Bool {
        /* a block */
        return true
    }
}

protocol Door {
    func open()
}

class Safe {
    class func shared() -> Safe { Safe() }
    class var count: Int { 0 }
    init(name: String) {
        super.init()
    }
}
'''

TYPESCRIPT = '''import { a,
  b } from "./ab";

// a comment
export function load(id: string): Promise<{ rows: number }> {
  if (id) {
    return fetch(id).then((r) => {
      return r.json();
    });
  }
}

export const Panel = async (props: Props): Promise<void> => {
  items.map((x) => { return x; });
};

class Store {
  put(row: string) {
    return row;
  }
}
'''


def test_python_boilerplate_and_declarations() -> None:
    lines = PythonLines.of(PYTHON)
    assert lines.plain == {1, 2, 3, 4, 5, 6, 8, 9, 11, 13, 16, 17}
    assert lines.enclosing(12, Kind.FUNCTION) == "Store.put"
    assert lines.enclosing(15, Kind.FUNCTION) == "Store.put.inner"
    assert lines.enclosing(15, Kind.CLASS) == "Store"
    assert lines.enclosing(19, Kind.FUNCTION) == "free" and lines.enclosing(19, Kind.CLASS) is None


def test_a_python_file_that_does_not_parse_is_read_for_its_blank_lines() -> None:
    lines = PythonLines.of("def broken(:\n\n    pass\n")
    assert lines.plain == {2} and lines.spans == ()


def test_swift_boilerplate_and_declarations() -> None:
    lines = SwiftLines(SWIFT).read()
    assert {1, 2, 3, 6, 8} <= lines.plain and not {4, 9} & lines.plain
    assert lines.enclosing(9, Kind.FUNCTION) == "Ask.send"
    assert lines.enclosing(5, Kind.CLASS) == "Ask" and lines.enclosing(5, Kind.FUNCTION) is None
    assert lines.enclosing(14, Kind.FUNCTION) is None, "a requirement with no body is no function"
    assert lines.enclosing(18, Kind.FUNCTION) == "Safe.shared", "`class func` is a function, not a type"
    assert lines.enclosing(19, Kind.CLASS) == "Safe", "`class var` is a property, not a type"
    assert lines.enclosing(21, Kind.FUNCTION) == "Safe.init", "`super.init()` declares nothing"


def test_typescript_boilerplate_and_declarations() -> None:
    lines = TypeScriptLines(TYPESCRIPT).read()
    assert {1, 2, 3, 4} <= lines.plain and not {5, 6} & lines.plain
    assert lines.enclosing(8, Kind.FUNCTION) == "load", "a callback is no function of its own"
    assert lines.enclosing(14, Kind.FUNCTION) == "Panel", "an arrow bound to a name, its return type passed over"
    assert lines.enclosing(19, Kind.FUNCTION) == "Store.put" and lines.enclosing(19, Kind.CLASS) == "Store"
    assert lines.enclosing(6, Kind.FUNCTION) == "load", "an `if` is no function"


def test_a_comparison_finds_the_lines_removed_and_added() -> None:
    assert Diff.changed("a\nb\nc\n", "a\nB\nc\nd\n") == ((2,), (2, 4))
    assert Diff.changed("", "x\n") == ((), (1,))


def test_boilerplate_is_counted_apart_in_code_a_person_wrote_and_not_in_tests() -> None:
    tallying = Tallying()
    for path, file in (("lib/a.py", FileClass.SOURCE), ("lib/tests/test_a.py", FileClass.TEST)):
        touched = Touched(path=path, touch=Touch.ADDED, file=file, area="lib", language=Language.PYTHON)
        tallying.file(touched, "", PYTHON)
    made = tallying.made()
    code, boilerplate, tests = made.part(Row.CODE), made.part(Row.BOILERPLATE), made.part(Row.TESTS)
    assert (code.added, boilerplate.added, tests.added) == (7, 12, 19)
    assert (code.functions, code.classes, tests.functions, tests.classes) == (3, 1, 3, 1)
    assert (made.files, made.lines, made.share) == (2, 38, 18)


# --- a made-up repository's counts -------------------------------------------------------------------------------------

class Name(StrEnum):
    """A made-up repository's counts."""
    STRUCTURE = "structure"
    SHAPE = "shape"
    OUTSIDE = "outside the list"


class Number(StrEnum):
    """Its numbers, in the order a profile shows them."""
    LONG_FUNCTIONS = "functions over 25 lines"
    STRING_FORMATS = "places text is filled with a value"
    DATACLASSES = "dataclasses"
    HOPS = "mapping sites that copy a column"
    OUTSIDE = "files outside the list"


class StructureCount(Count[dict[str, dict[str, float]]]):
    """A made-up count: its record is each file's numbers."""
    name: ClassVar[Name] = Name.STRUCTURE
    record: ClassVar[RepoPath] = RepoPath("floors/structure.json")
    numbers: ClassVar[tuple[Number, ...]] = (Number.LONG_FUNCTIONS, Number.STRING_FORMATS, Number.DATACLASSES)

    def made(self) -> dict[str, dict[str, float]]:
        return {}

    def parsed(self, text: str) -> dict[str, dict[str, float]]:
        return json.loads(text)

    def tallies(self, record: dict[str, dict[str, float]]) -> Iterator[Tally[Number]]:
        for number in self.numbers:
            yield Tally.of_files(number, [(RepoPath(path), float(held.get(number.value, 0)))
                                          for path, held in record.items()])


class OutsideCount(StructureCount):
    """A made-up count of what a branch does not carry: no profile compares it."""
    name: ClassVar[Name] = Name.OUTSIDE
    record: ClassVar[RepoPath] = RepoPath("floors/outside.json")
    numbers: ClassVar[tuple[Number, ...]] = (Number.OUTSIDE,)
    carried_by_a_branch: ClassVar[bool] = False


STRUCTURE = StructureCount()
#: The module a head's tools print their readings with.
MODULE = "lint.counts"
COUNTS = Counts((STRUCTURE, OutsideCount()), Name, Number, MODULE)
CHANGES = Changes()


def profile(*moved: Moved) -> Profile:
    written = (Writer(name="A Model 1.0", commits=3),)
    return Profile(base="a" * 40, head="b" * 40, written_with=written, made_of=Tallying().made(), moved=moved,
                   unread=(Name.SHAPE,), readings=COUNTS.readings(readings=()))


#: A scratch repository's git: a person committing, signing nothing.
SETUP = ("-c", "user.name=A person", "-c", "user.email=person@example.com", "-c", "commit.gpgsign=false")
FIRST = "Co-Authored-By: A Model 1.0 <noreply@example.com>"
SECOND = "Co-Authored-By: Another Model 2.0 <noreply@example.com>"


class Scratch:
    """A throwaway repository with a base commit, committed to as a later author commits."""

    def __init__(self, root: pathlib.Path) -> None:
        self.root = root
        self.git("init", "-q", "-b", "main")
        self.base = self.commit("base")

    def git(self, *args: str) -> str:
        done = subprocess.run(["git", *SETUP, "-C", str(self.root), *args], capture_output=True, text=True,
                              check=True)
        return done.stdout.strip()

    def commit(self, subject: str, *trailers: str) -> str:
        paragraphs = [arg for trailer in trailers for arg in ("-m", trailer)]
        self.git("commit", "-q", "--allow-empty", "-m", subject, *paragraphs)
        return self.git("rev-parse", "HEAD")

    def written(self, head: str) -> str:
        return Writers.line(Writers.of(RepoTree(self.root), self.base, head))


def test_each_model_is_counted_by_its_commits_and_a_commit_naming_none_too(tmp_path: pathlib.Path) -> None:
    repo = Scratch(tmp_path)
    repo.commit("one", FIRST)
    repo.commit("two", SECOND)
    repo.commit("three", FIRST)
    head = repo.commit("four")
    assert repo.written(head) == ("Written with: A Model 1.0 (2 commits), Another Model 2.0 (1 commit), "
                                  "no model named (1 commit).")


def test_a_merge_commit_is_not_counted(tmp_path: pathlib.Path) -> None:
    repo = Scratch(tmp_path)
    repo.git("checkout", "-q", "-b", "side")
    repo.commit("on the side", FIRST)
    repo.git("checkout", "-q", "main")
    repo.commit("on main", FIRST)
    repo.git("merge", "-q", "--no-ff", "side", "-m", "merge the side", "-m", SECOND)
    head = repo.git("rev-parse", "HEAD")
    assert repo.written(head) == "Written with: A Model 1.0 (2 commits)."


def test_a_change_whose_commits_name_no_model_says_so(tmp_path: pathlib.Path) -> None:
    repo = Scratch(tmp_path)
    repo.commit("one")
    head = repo.commit("two")
    assert repo.written(head) == "Written with: no model named (2 commits)."


def test_the_section_shows_the_counts_that_moved_and_what_got_worse() -> None:
    worse = Moved(number=Number.LONG_FUNCTIONS, before=104, after=106, touched_before=1, touched_after=3)
    still = Moved(number=Number.DATACLASSES, before=17, after=17, touched_before=0, touched_after=0)
    measure = Moved(number=Number.HOPS, before=391, after=380, touched_before=None, touched_after=None, neutral=True)
    section = Markdown.section(profile(worse, still, measure), "main")
    lines = section.split("\n")
    assert lines[0] == PROFILE.heading and lines[-1] == END
    assert "| Functions over 25 lines | 104 | 106 | +2 | 1 → 3 |" in lines
    assert "| Mapping sites that copy a column | 391 | 380 | -11 |  |" in lines
    assert not [line for line in lines if "Dataclasses" in line]
    assert "**Worse:** functions over 25 lines +2." in lines
    assert lines[4] == "Written with: A Model 1.0 (3 commits).", "one line, under the first sentence"
    assert "Not compared (no record at the base, or no such count at the head): shape." in lines
    assert lines[2].endswith("on `main` to `bbbbbbbbbbbb`.")


def test_the_json_holds_the_readings_and_each_number_before_and_after() -> None:
    """The one output a coding assistant reads: every count's reading at the head, and each number moved."""
    reading = Reading(count=Name.STRUCTURE, tallies=(Tally.of_files(Number.LONG_FUNCTIONS, [(RepoPath("a.py"), 2)]),))
    moved = Moved(number=Number.LONG_FUNCTIONS, before=1, after=2, touched_before=0, touched_after=2)
    shown = profile(moved).model_copy(update={"readings": COUNTS.readings(readings=(reading,))})
    printed = json.loads(ChangeProfile.shown(shown, "main", markdown=False, as_json=True))
    assert printed["readings"]["readings"][0]["tallies"][0] == {"number": "functions over 25 lines", "total": 2.0,
                                                                "files": {"a.py": 2.0}}
    assert printed["moved"][0]["before"] == 1 and printed["moved"][0]["after"] == 2


def test_a_count_a_branch_does_not_carry_is_never_compared() -> None:
    """Its record would hold every file a branch adds until it is written on the base: no profile shows it, and it
    is not said to be unread either."""
    assert COUNTS.profiled == (STRUCTURE,)


def test_this_checkout_is_read_by_every_count_and_a_profile_keeps_the_order_of_the_numbers() -> None:
    read = COUNTS.here()
    assert [reading.count for reading in read.readings] == [Name.STRUCTURE, Name.OUTSIDE]
    assert read.of(Name.SHAPE) is None
    hops = Moved(number=Number.HOPS, before=1, after=1, touched_before=None, touched_after=None, neutral=True)
    first = Moved(number=Number.LONG_FUNCTIONS, before=1, after=1, touched_before=0, touched_after=0)
    assert sorted([hops, first], key=COUNTS.ranked) == [first, hops]


# --- a head read by its own tools -----------------------------------------------------------------------------------

#: A head's own tools in a scratch repository: a package that prints the readings committed beside it, or nothing
#: that parses.
PRINTS_ITS_READING = 'import pathlib\nprint(pathlib.Path("reading.json").read_text())\n'
PRINTS_NO_READING = 'print("not a reading")\n'
#: A number a later version of a count's tool reports, which this version has no name for.
LATER = "places a later tool counts"


def based(root: pathlib.Path, held: str = "{}\n") -> tuple[Scratch, str]:
    """A scratch repository whose base commit holds the structure count's record, every number at none unless held."""
    repo = Scratch(root)
    record = root / STRUCTURE.record
    record.parent.mkdir(parents=True)
    record.write_text(held)
    repo.git("add", "-A")
    return repo, repo.commit("the record")


def readings(*later: Unnamed, counted: tuple[Number, ...] = STRUCTURE.numbers) -> str:
    """What a head's tools print: the structure count's numbers they count at none, and any it names that this does
    not, written as that later version writes them, without this version's types."""
    named = [Tally(number=number, total=0.0, files={}) for number in counted]
    reading = Reading(count=Name.STRUCTURE, tallies=tuple(named))
    printed = json.loads(COUNTS.readings(readings=(reading,)).model_dump_json())
    printed["readings"][0]["tallies"] += [each.model_dump() for each in later]
    return json.dumps(printed)


def head(repo: Scratch, base: str, branch: str, tools: str, printed: str) -> str:
    """Commit a head on a branch of its own from the base, its tools standing in for the counts."""
    repo.git("checkout", "-q", "-b", branch, base)
    package = repo.root / MODULE.replace(".", "/")
    package.mkdir(parents=True, exist_ok=True)
    for folder in (package.parent, package):
        (folder / "__init__.py").write_text("")
    (package / "__main__.py").write_text(tools)
    (repo.root / "reading.json").write_text(printed)
    repo.git("add", "-A")
    return repo.commit("its tools")


def test_a_number_only_the_heads_tools_name_is_new_in_the_change_and_not_worse(tmp_path: pathlib.Path) -> None:
    """A head whose tools report one number more than this version names is profiled: the number is a row of its
    own, its value at the head and no before, new in this change, and not worse."""
    repo, base = based(tmp_path)
    later = Unnamed(number=LATER, total=5.0)
    tip = head(repo, base, "later", PRINTS_ITS_READING, readings(later))
    found = Profile.of(RepoTree(repo.root), base, tip, COUNTS, CHANGES)
    section = Markdown.section(found, "main").split("\n")
    assert "| Places a later tool counts |  | 5 | new in this change |  |" in section
    assert not [line for line in section if line.startswith("**Worse:**")]
    assert found.readings.of(Name.STRUCTURE) is not None


def test_a_number_the_heads_tools_do_not_count_is_not_compared(tmp_path: pathlib.Path) -> None:
    """A base that records a number and a head whose tools, older than it, do not count it: the profile is made, and
    has no row for it."""
    held = json.dumps({"lib/probe.py": {Number.STRING_FORMATS.value: 7}})
    repo, base = based(tmp_path, held)
    older = tuple(number for number in STRUCTURE.numbers if number is not Number.STRING_FORMATS)
    tip = head(repo, base, "older", PRINTS_ITS_READING, readings(counted=older))
    section = Markdown.section(Profile.of(RepoTree(repo.root), base, tip, COUNTS, CHANGES), "main").split("\n")
    assert "No count moved." in section


def test_a_pull_request_that_cannot_be_profiled_stops_none_of_the_others(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    """Two open pull requests, the first one's head printing no reading: the second is still written, and the run
    names the first, with why, at its end and exits 1."""
    repo, base = based(tmp_path)
    unreadable = head(repo, base, "unreadable", PRINTS_NO_READING, "")
    readable = head(repo, base, "readable", PRINTS_ITS_READING, readings())
    repository = Repository(root=repo.root, base="origin/main", github="example/shop")
    repo.git("remote", "add", "origin", str(repo.root))
    repo.git("update-ref", "refs/remotes/origin/main", base)
    pulls = [PullRequest(number=1, head=unreadable, body="One."), PullRequest(number=2, head=readable, body="Two.")]
    written: dict[int, str] = {}

    def listed(asked: Repository) -> list[PullRequest]:
        return pulls

    def edited(pull: PullRequest, body: str, asked: Repository) -> None:
        written[pull.number] = body

    monkeypatch.setattr(PullRequests, "open", staticmethod(listed))
    monkeypatch.setattr(PullRequests, "edit", staticmethod(edited))
    code = PullRequests.write_all(RepoTree(repo.root), repository, COUNTS, CHANGES)
    said = capsys.readouterr().out.split("\n")
    assert code == 1 and list(written) == [2] and PROFILE.heading in written[2]
    assert said[:3] == ["#1: not written", "#2: wrote its profile", "Not profiled:"]
    assert said[3].startswith("#1: ") and "validation error for Readings" in said[3]


def test_no_pull_request_is_written_for_a_repository_with_no_github_name(
        tmp_path: pathlib.Path, capsys: pytest.CaptureFixture[str]) -> None:
    repo = Scratch(tmp_path)
    code = ChangeProfile.main(["--pull-requests"], Repository(root=repo.root, base="origin/main"), CHANGES, COUNTS)
    assert code == 2 and "names no GitHub repository" in capsys.readouterr().out


def test_the_section_takes_the_place_of_the_one_there_and_changes_nothing_else() -> None:
    body = "Intro.\n\n## Profile\n\nold\n" + END + "\n\n## After\n\nkept\n"
    section = f"{PROFILE.heading}\n\nnew\n{END}"
    replaced = Description.with_section(body, section)
    assert replaced == "Intro.\n\n## Profile\n\nnew\n" + END + "\n\n## After\n\nkept\n"
    assert Description.with_section(replaced, section) == replaced
    assert Description.with_section("Intro.\n", section) == f"Intro.\n\n{section}\n"


def test_a_section_an_older_version_ended_another_way_is_still_replaced() -> None:
    """Its last line starts as every version's does; what follows the mark is that version's own."""
    older = f"{PROFILE.end_mark}: written by an older tool -->"
    body = "Intro.\n\n## Profile\n\nold\n" + older + "\n\n## After\n\nkept\n"
    replaced = Description.with_section(body, f"{PROFILE.heading}\n\nnew\n{END}")
    assert replaced == "Intro.\n\n## Profile\n\nnew\n" + END + "\n\n## After\n\nkept\n"
