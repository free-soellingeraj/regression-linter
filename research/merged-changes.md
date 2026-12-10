# The merged changes that were not metrics: the research

Pull requests 1, 2, 3, 4 (with 8 and 10), 7, 9, 11, 12 and 13 were merged before every pull request was asked for
its research, its citations and every language. This is theirs. The two merged metrics have files of their own
(`research/structure.literal_constants.md` for 5, `research/duplication.md` for 6).

For each: what was decided, the published work it rests on with the passage and where it was read, the work that
argues the other way, and what it does in each language. Every passage was read on the page named beside it.

## 1. Run the tests on every pull request and every push to `main`

**Decided.** One workflow, `.github/workflows/quality.yml`, runs the tests on each pull request and each push to
`main`.

**Rests on.** Fowler, "Continuous Integration", <https://martinfowler.com/articles/continuousIntegration.html>,
under "Every Push to Mainline Should Trigger a Build": "We thus need to ensure that every commit is verified in a
reference environment." And: "By ensuring we have a build with every push, should we get a failure, we know that
the fault lies in that latest push". GitHub's documentation of the event the workflow uses,
<https://docs.github.com/en/actions/writing-workflows/choosing-when-your-workflow-runs/events-that-trigger-workflows>:
"Runs your workflow when activity on a pull request in the workflow's repository occurs."

**The other way.** The same article: "While it may be useful to use CI service to do an automated build for
different branches, that's not the same as Continuous Integration". A green run on a branch says nothing of the
branch joined to the others. Here the owner merges, one pull request at a time, and the run on `main` after each
merge is the one Fowler means.

**Languages.** The tests the workflow runs hold each language's readers' tests: Python's, TypeScript's and
Swift's fixtures are in the same suite, and none is left out of the run.

## 2 and 9. One command, `rlint [ROOT] [PART]`, that prints JSON and takes no flags

**Decided.** One command with two positional arguments. It prints the data as JSON on standard output, writes no
file, and never fails a build for a number. (9 brought 2 and 3 into `main` and decided nothing of its own.)

**Rests on.** The Command Line Interface Guidelines, <https://clig.dev/>: "Have machine-readable output where it
does not impact usability." It quotes McIlroy for the reason: "Expect the output of every program to become the
input to another, as yet unknown, program."

**The other way.** The same guidelines, twice. "Prefer flags to args. It's a bit more typing, but it makes it much
clearer what is going on. It also makes it easier to make changes to how you accept input in the future." And JSON
there is asked for, not the default: "Display output as formatted JSON if --json is passed." The command goes
against both. It has two arguments and one output so that the same line gives the same data on every machine, with
nothing to remember; the cost the guidelines name is real, and a third argument would be the point to turn to
flags.

**Languages.** The command reads a tree's Python, TypeScript and Swift files by their suffixes, in one run, and
the JSON gives each language's numbers where a part counts by language.

## 3. Every fixed value in one grouped file

**Decided.** `regression_linter/settings.py` holds the package's thresholds and words, in frozen groups. What a
repository may change is read from its own `pyproject.toml`.

**Rests on.** The Twelve-Factor App, "Config", <https://12factor.net/config>. It separates two things. What
varies between deployments is kept out of the code: twelve-factor "requires strict separation of config from
code". What does not vary stays in: "this definition of \"config\" does not include internal application config
... This type of config does not vary between deploys, and so is best done in the code." The settings file is the
second kind; a repository's own table in `pyproject.toml` is the first.

**The other way.** `research/structure.literal_constants.md` has it at length: a name for a value that one place
reads, kept in another file, is a second place to look. The settings file is counted by that metric like any
other file.

**Languages.** One group for each: `PYTHON`, `TYPESCRIPT`, `SWIFT`, with `STRUCTURE` and the other parts' groups
for what is no one language's.

## 4, 8 and 10. One config for each language, and room for another

**Decided.** A language is a member of `Language` and a line in `CONFIGS`
(`regression_linter/readers/languages.py`): its suffixes, what its tests are called, what is left out. (8 took 4
back out and 10 put it in again.)

**Rests on.** How GitHub's own language detector is built. Linguist, "How Linguist works",
<https://github.com/github-linguist/linguist/blob/main/docs/how-linguist-works.md>: "Linguist takes the list of
languages it knows from `languages.yml`". Its guide for contributors,
<https://github.com/github-linguist/linguist/blob/main/CONTRIBUTING.md>: "To add support for a new extension:
1. Add your extension to the language entry in `languages.yml`." A language is data in one place, and adding one
is adding an entry.

**The other way.** None was found that argues for a language's facts being spread through the code. The limit is
of another kind: a config gets a language's files read and counted, and no more. Each measure that reads syntax
still needs a reader of that language, and the README says which have one.

**Languages.** Python, TypeScript and Swift each have their config. This is the change that made "each language"
a list that can be read from the code.

## 7. One copy of each tool

**Decided.** Each tool is one file in `regression_linter/quality/`. The second copies that had been made to run on any
tree were folded into the first.

**Rests on.** Thomas and Hunt, *The Pragmatic Programmer*, 20th Anniversary Edition (2019), Topic 9, read in the
publisher's extract, <https://media.pragprog.com/titles/tpp20/dry.pdf>: "Every piece of knowledge must have a
single, unambiguous, authoritative representation within a system."

**The other way.** Metz, "The Wrong Abstraction",
<https://sandimetz.com/blog/2016/1/20/the-wrong-abstraction>: "duplication is far cheaper than the wrong
abstraction". It applies where two copies are meant to drift apart. These were not: the second was the first, made
to run elsewhere, and a fix to one had to be made to the other.

**Languages.** The folded tools are the ones that read each language, so a reader of TypeScript or Swift is also
written once.

## 11. The regression data is committed

**Decided.** `regression-data.json`, what `rlint .` prints for the tree, is in the repository, and each pull
request rewrites it.

**Rests on.** The practice of snapshot tests. Jest's documentation, <https://jestjs.io/docs/snapshot-testing>:
"The snapshot artifact should be committed alongside code changes, and reviewed as part of your code review
process." And, under "Treat snapshots as code": "Commit snapshots and review them as part of your regular code
review process." The data file is the same thing for numbers: its diff in a pull request is the change in the
numbers, read by whoever reviews.

**The other way.** The same page says what such a file needs: "You're responsible for making sure your generated
snapshots do not include platform specific or other non-deterministic data." A data file that came out
differently on two machines would be noise in every diff. For the pull requests open now it was run on Python
3.11 and 3.15 and compared. A second cost, which no page read speaks to: two pull requests open at once both
rewrite the file, and the second to merge must write it again.

**Languages.** The file holds every part's numbers, by language where the part counts by language.

## 12. Say once that a model is frozen

**Decided.** A base class, `Frozen`, carries the configuration, and each model inherits it instead of repeating
it.

**Rests on.** Pydantic's documentation, "Configuration", <https://docs.pydantic.dev/latest/concepts/config/>: "If
you provide configuration to the subclasses, it will be merged with the parent configuration". Configuration on a
base is the library's own way to say it once.

**The other way.** The same page warns of one case: where a model "inherits from multiple bases, Pydantic
currently doesn't follow the MRO". That is the case to look for when a model here takes a second base.

**Languages.** This changed Python code and no reader. Pydantic is Python's; TypeScript and Swift have no
counterpart in this package's own code, which is all Python.

## 13. Every pull request is examined against the regressions

**Decided.** `CLAUDE.md` says that each pull request rewrites the data, reads what moved, brings back down a
judged number that rose or says why it stays, and never lowers a number by what its `not_a_fix` names.

**Rests on.** The ratchet. qntm, "Ratchets in software development", <https://qntm.org/ratchet>: a script "counts
all of these \"pattern\" instances across the codebase. If the script counts too many instances, it raises an
error, explaining why we don't want more of that \"pattern\". If it counts too few, it also raises an error, this
time congratulating you and prompting you to lower the expected number." And: "The expected numbers are
hard-coded in the script itself."

**The other way.** The same article names what a ratchet does not do: "this technique does nothing to actively
encourage the removal of these old \"patterns\"", and "Sometimes, due to extenuating circumstances, we have had to
manually raise the count again." Both hold here. This package also differs in one thing: it fails no build. The
rule is for whoever writes the pull request, and the comparison is put in the job's summary.

**Languages.** The rule is the same for a number of any language.

## Could not verify

- McIlroy's sentence is quoted as the guidelines quote it; the paper it is from was not read.
- No published argument was found against keeping a language's facts in one config (4, 8 and 10), or for the cost
  of two pull requests rewriting one data file (11). Each is said above as this repository's own observation.
