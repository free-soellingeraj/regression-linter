# Working on this repository

This repository measures itself. `regression-data.json`, at the root, is what `rlint .` prints for the tree it is
committed with: every metric, its share in each file, and what each metric says of itself.

    python -m pip install -e . pytest     # Python 3.11 or newer, and git
    python -m pytest -q tests
    rlint . > regression-data.json

## Every pull request is examined against the regressions

Before a pull request is opened, and again after every push to it:

1. Write the data again, `rlint . > regression-data.json`, and commit it with the change.
2. Read what moved: `git diff origin/main -- regression-data.json`. The workflow puts the same comparison in the
   job's summary.
3. For each total that moved, read that metric's own entry in the file. `better` says which way is better: `lower`
   is judged, `neither` only gives the others a scale. `advice` says how to drive it down, `not_a_fix` how it falls
   with no gain, and `files` where it sits.
4. A judged number that rose is brought back down in the same pull request, by its `advice`. Where the rise is what
   the change needs (a new part has a name, a new source is cited), it stays, and the description says which
   number and why.
5. No number is lowered by what its `not_a_fix` names.
6. The description says what moved: each judged number that changed, before and after.

## Every pull request has its research, its citations and every language

Every pull request, whatever it changes: a metric, a fix, a refactor, a document, the workflow. None is left out,
and none is too small.

1. **Research, documented.** What was looked into before the change, and what was found: the problem and how it
   was established, what others do about it, the ways considered and why this one, the limits. For a metric it is a
   file, `research/<its name>.md`, which also has what is counted, written as an equation; a change to how a metric
   counts changes its file in the same pull request. For any other change it is in the description.
2. **Citations, and why.** Each claim the reasoning rests on names the published work (a paper, a book, a
   standard, a tool's own documentation), quotes the passage, the equation or the table it is cited for, and says
   where it was read and why it bears on the change. A work that argues the other way is cited the same. Nothing
   is cited from memory: what could not be read on a publisher's or an author's page goes under "Could not
   verify" and carries no claim. A metric's `source` names the work its measure is drawn from, or says there is
   none.
3. **Every supported language.** What the change makes the package read, count or check, it does in each language
   of `Language` (Python, TypeScript, Swift), each by a reader of that language's own syntax, kept by language,
   with a test in each. A fault fixed in one language's reader is looked for in the others' and fixed there in the
   same pull request. The research says, for each language, what is read and what that language's own reference
   calls it.

The description has one heading for the three, `## Research, citations, every language`, and says under it what
was done for each. A pull request already open that lacks them gets them before it is merged; what is already
merged gets them in a pull request of its own.

## A pull request that only lowers a number

A pull request may do nothing else. It takes one pattern and fixes it wherever it is in the files that run, changes
no behaviour, and says in its description the numbers before and after and why it is a fix. Its title begins
`Regression:`.

A file of `quality/` that still imports `tools.` is as its home repository has it: it is not run, and its share of a
number is not fixed here.

## Pull requests

Every change is a branch and a pull request whose base is `main`. Nothing is pushed to `main`, and the owner merges.
A change built on another that is not merged yet still has `main` as its base, and says which to merge first.
