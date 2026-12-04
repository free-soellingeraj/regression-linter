# regression-linter

The regression linter is a CI tool that helps solve shotgun surgery and concept duplication.  The approach produces a set of metrics drawn from code quality and engineering literature that are related to specific antipatterns.  AI coding systems are better at regressing variables than they are at following if/then statements.  This library solves the problem of AI slop by providing a set of quantitative metrics the AI can use to attack anti-patterns in a more direct manner versus traditional linters and CI.

## Install

The package is installed from this repository by commit; it is not on PyPI.

    pip install "regression_linter @ git+<this repository's address>@<commit>"

A repository that uses it pins that one line in a requirements file of its own, and refuses any other installed
commit: `regression_linter.pin.Pin.enforce(<that file>)` raises `StaleEngine`, naming both commits and the command
that installs the pinned one.

## The package hands back text; the repository writes it

The package reads nothing of a repository from a constant and writes no file of it. A repository describes itself
once, in a settings module of its own, from the models of `regression_linter.config` and of each tool. Each command
line answers with an `Answer`: what it said, its exit code, and the files (`Written`) the repository's own script
writes.

## The coupling gate: shotgun surgery, as a state of the tree

`regression_linter.coupling.metrics` reads each component (Python, TypeScript or Swift) into a graph of which file
depends on which, and keeps its numbers in a record the repository holds: propagation cost, cycles, imports across
a boundary, every file that names a table or a closed set, and every place that lists a set's members.

    import sys

    from regression_linter.coupling.metrics import Cli

    from settings import COUPLING, REPOSITORY, SURVEYED   # the repository's own Keeping, Repository and Surveyed

    answer = Cli.main(sys.argv[1:], REPOSITORY, SURVEYED, COUPLING, "floors/coupling.schema.json")
    for written in answer.writes:
        (REPOSITORY.root / written.path).write_text(written.text, encoding="utf-8")
    sys.exit(answer.shown())

| Flag | Does |
|---|---|
| `--write` | hands back the record and its schema, to be written |
| `--check` | exit 1 when either file is not what the tree makes |
| `--base [REF]` | compares the working tree with REF, or with where HEAD's change started; exit 1 when a gated number got worse |
| `--sites [NAME]` | the tables and closed sets with the most edit sites, or the one named NAME, with their files |

Each number carries its rule on its field (which way is better; whether a worse value fails the change or is only
reported) and its `Metric` beside its model: the antipattern it is evidence of, with the work that names it
(`NAMED_BY`); the published work the measure is drawn from, which may be another; how to drive it down; and what is
no fix (`regression_linter.metrics`).

## The scorecard of one change: shotgun surgery, of a change

`regression_linter.changes.spread` reads one change, the tree it started from against its head, and prints how far
it spread (the files it touched, by what each is, and their areas and languages), what it introduced (tables,
columns, closed sets, members, fields of a definitions document, modules), what each costs at the head, and every
registration: a place the change edited only because a thing was added. It gates nothing. The repository says what
its trees declare by implementing `Declared` (its tables, their columns, its closed sets' members, its definitions
document's fields) and describes itself once more in `regression_linter.config.Changes`.

    from regression_linter.changes.spread import Cli

    sys.exit(Cli.main(sys.argv[1:], REPOSITORY, CHANGES, SURVEYED, MyDeclared))

| Flag | Does |
|---|---|
| (none) | the working tree's change, since where it was cut from the base branch |
| `--head REF [--base REF]` | a commit's change |
| `--json` | the same scorecard, as JSON |
| `--history N` | beside each number, its median over the last N merges into the base branch (0: none) |

## The representation count: concept duplication

`regression_linter.duplication.representations` counts, for each table, the hand-written declarations in Python,
TypeScript and Swift that repeat its columns, and the sets of declarations of one language that declare the same
fields. Both may only fall. Columns renamed on the way are caught through `Duplication.aliases` and through the
mapping code that copies a column into another name, read from the tree on every run. How many declarations each
language has, and the mapping sites that copy a column, are measures: shown as they move, never refused.

    from regression_linter.duplication.representations import Cli

    answer = Cli.main(sys.argv[1:], REPOSITORY, CHANGES, SURVEYED, DUPLICATION, MyDeclared, REPRESENTATIONS)
    for written in answer.writes:
        (REPOSITORY.root / written.path).write_text(written.text, encoding="utf-8")
    sys.exit(answer.shown())

| Flag | Does |
|---|---|
| (none) | holds the tree to the record: exit 1 on a rise, a fall not yet written, or a record that is not the tree's |
| `--write` | hands the record back to be written, and refuses a rise |
| `--init` | hands the record back where there is none |
| `--report [--at SHA]` | every table and its representations, the same fields, and the aliases the mapping code shows |

## The profile of one change: what it is made of, and how it moves every count

`regression_linter.changes.profile` reads one change and says what it is made of (code a person wrote, its
boilerplate, tests, generated files and documents, with the functions and classes of each), which models wrote its
commits, and how it moves every count the repository keeps a record of: each number at the change's base, at its
head, and in the files the change touched. It gates nothing. The repository names its counts once, as a
`regression_linter.counts.registry.Counts`: each `Count`, its closed sets of counts and of numbers, and the module
whose `python -m` prints every count's reading of the tree it runs in. A commit is read by its own tools, in a
scratch checkout; a number those tools report that this version has no name for is shown as new.

    from regression_linter.changes.profile import ChangeProfile

    from settings import CHANGES, COUNTS, REPOSITORY   # the repository's own Changes, Counts and Repository

    sys.exit(ChangeProfile.main(sys.argv[1:], REPOSITORY, CHANGES, COUNTS))

| Flag | Does |
|---|---|
| (none) | the working tree's change, since where it was cut from the base branch, every number shown |
| `--head REF [--base REF]` | a commit's change |
| `--markdown` | the section a pull request's description carries: the numbers that moved, and what got worse |
| `--json` | the profile as JSON: every count's reading at the head (`readings`: each number's total and the files that hold it) and each number before and after (`moved`); the one output a coding assistant reads |
| `--pull-requests` | writes the section into every open pull request into the base branch, through `gh`, on the repository's `Repository.github` |
