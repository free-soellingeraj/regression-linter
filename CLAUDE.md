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

## A new metric: proposed, researched, proven, then built

The owner asked that a new metric have "a standardized way of creating those pull requests … that talks about
doing the research and then … proving that the method actually works." A number that is not shown to measure what
it says is worse than no number, because the agents this package serves will drive it down anyway. So a new metric
comes in three steps, each its own pull request, each meeting the section above.

**1. The proposal: research only, no code.** Its title begins `Research:`. It adds `research/<its name>.md`, with
the sections every research file here has, in this order:

| Section | What it holds |
|---|---|
| title and opening | the number's name, what was asked for and in whose words |
| `## What is counted` | the equation, its terms defined, a worked example, and what is not counted |
| `## Why it is counted` | the anti-pattern, and the published work that names it, quoted |
| `## The work that argues the other way` | quoted, and what the two sides agree on |
| `## What has been measured` | published measurements of the metric or its nearest kin; none is said as none |
| `## What other tools count` | each tool's own documentation, and why it is not used instead |
| `## How it is read in each language` | Python, TypeScript and Swift: what is read, by which reader, named as the language's reference names it |
| `## How it will be proven` | the proof below, as this metric will meet it |
| `## Limits` | what it misses and what it miscounts |
| `## Could not verify` | what was not read, carrying no claim |
| `## Sources` | numbered, each with where it was read |

It also names the `better`, `advice` and `not_a_fix` the metric will carry. The owner merges it, or does not; nothing
is built on a proposal that is not merged.

**2. The proof, written before the number is trusted.** A metric is valid only for a use (Meneely, Smith and
Williams found 47 validation criteria in the literature and say none is agreed for every metric; the criteria are
chosen for the metric's intended use). This package's use is a number an agent drives down, so every metric meets
these five, each with a test in each language:

- **It counts what it says** (internal validity). A table of small cases written for the purpose, in each language,
  each with its count worked by hand in the research file, and a test that the reader gives that count.
- **The anti-pattern raises it, and the advice lowers it** (discriminative power). A closed set of cases, in each
  language: code written the way the research says is bad, the real function that prompted the metric among them
  wherever there is one, each beside the same code rewritten by the metric's `advice`. The test checks that every
  bad case is flagged and counts more than its rewrite, and the research says how much more. A bad case the metric
  does not flag means the metric is wrong, not the case, and it is not merged until it flags it.
- **It cannot be lowered by what it names as no fix** (non-exploitability). Each `not_a_fix` is tried on a case, and
  the test checks that the number did not fall. A dodge it cannot stop is written under `## Limits`.
- **Its parts add up** (monotonicity). Each file's share, and each split, sums to the total.
- **It finds the anti-pattern in real code** (precision). It is run over this repository and at least one other,
  and the ten places it counts most are read by hand. The research file lists them, says how many are the
  anti-pattern, and says why each other one is not. Fewer than seven of ten is a finding to fix before the metric is
  merged, not a footnote.

Where a published data set measured people reading code (comprehension time, ratings), the metric is run over it and
the correlation is reported, with the data set cited. Where there is none, the research says so and claims no
link to understanding.

**3. The code.** Its title begins with the part's name. It builds the reader in each language, the tests of step
2, and the metric's entry, and writes `regression-data.json` again. Its description gives each of the five proofs'
results, verbatim from the test run, under `## Proof`.

## A pull request that only lowers a number

A pull request may do nothing else. It takes one pattern and fixes it wherever it is in the files that run, changes
no behaviour, and says in its description the numbers before and after and why it is a fix. Its title begins
`Regression:`.

A file of `quality/` that still imports `tools.` is as its home repository has it: it is not run, and its share of a
number is not fixed here.

## Pull requests

Every change is a branch and a pull request whose base is `main`. Nothing is pushed to `main`, and the owner merges.
A change built on another that is not merged yet still has `main` as its base, and says which to merge first.
