# `change_split`: the research

What the numbers are, why they are counted, the published work for them, the published work against them, what has
been measured, what other tools count, and how they are read in each language. Every passage quoted here was read on
the page named beside it; what could not be read is at the end, and is not relied on.

The request was the owner's: "what are the principles of PR breakups that we can apply? It could be a new section of
regression linter that helps the AI to break up the PRs. what does martin fowler et al say about this?" It came after
three pull requests of one private product, each written by a coding agent, were sent back in two days as "shotgun
surgery". Below they are called A, B and C.

`quality/change_spread.py` already measures how far one change spread and what each thing it introduced cost. It
does not say how the change could have been cut. This proposes that part.

## What is counted

Let `F` be the files of source written by hand that a change touches, as `change_spread.Classes` decides them: not
tests, documents, or what a generator writes. Two numbers are proposed.

    change_split.files = | F |

    change_split.mixed = 1 when the change both moves code and changes behaviour, 0 otherwise

**A move** is a definition (a function, a class, a type) that is gone from one place and stands in another with the
same tokens, comments and layout aside. **A change of behaviour** is any other added or removed token in `F` that is
not an import, a comment or a name replaced everywhere by one other name.

Beside them, never judged, is the **suggested split**: an ordered list of pull requests, each with its files (or the
part of a file), the rule that made it, and what it must follow. The rules, in the order they are tried:

1. **Moves first.** Every move is a piece of its own, before anything else.
2. **What is added before what uses it.** A definition the change adds goes in the piece before its first use from
   another file, when an interface between two programs lies between them (a route, a field of an API document).
3. **What is removed goes last.** A definition, a route or a field that the change removes is a piece of its own,
   after the last piece that stops using it.
4. **What is left is cut by what it introduces**: one piece for each new definition with the files that use it, two
   pieces joined when they share a changed function.

A test file goes with the piece whose code it names. A file the rules cannot place is listed as not placed, never
put somewhere by a guess.

**Worked example.** A change moves `area()` from `shapes.py` to `geometry.py`, and gives `invoice.py` a new rule for
discounts. `files` is 3, `mixed` is 1. The split is two pull requests: the move (`shapes.py`, `geometry.py`), then
`invoice.py`. Cut that way, each has `mixed` 0.

`files` is better **lower**. Its `advice`: cut the change by its suggested split; and when a small rule had to change
in many files, bring the rule to one place first, as a change of its own. Its `not_a_fix`: joining files into one
file, or moving code into tests, generated files or documents. `mixed` is better **lower**. Its `advice`: put the
moves in a pull request of their own, first. Its `not_a_fix`: rewriting the moved code so that it no longer reads
as moved.

## Why it is counted

Fowler and Beck name the smell from the side of the code (source 1):

> "You whiff this when, every time you make a change, you have to make a lot of little edits to a lot of different
> classes."

The cures on that page bring what changes together into one place. So a change that spreads is first a question about
the code, and only then about the pull request. That is why `advice` names both.

For keeping structure and behaviour apart, Fowler's rule is (source 2):

> "You can only wear one hat at a time"

> "When refactoring every change you make is a small behavior-preserving change"

Google's guide to its authors says the same of a change under review, and that files count beside lines (source 3):

> "It’s usually best to do refactorings in a separate CL from feature changes or bug fixes."

> "A 200-line change in one file might be okay, but spread across 50 files it would usually be too large."

Rules 2 and 3 are Fowler's "parallel change", for an interface whose users cannot all move at once (source 4):

> "by breaking the change into three distinct phases: expand, migrate, and contract."

## The work that argues the other way

**Splitting did not find more defects.** Di Biase and others gave 28 developers the same change whole and
decomposed (source 5):

> "Change decomposition leads to fewer wrongly reported issues"

> "yet impacts neither understanding the change rationale nor the number of found defects."

So this package may say that a split change is quicker to read and wrongly faulted less. It may not say that splitting
makes code safer, and it is no reason to test less.

**Splitting costs work.** A reader of an essay for stacked changes answers its author (source 6, a comment, not
research):

> "The idea that one can locally make commits that pass CI seems somewhat difficult"

**Size is not the point by itself.** The Google page lets a deletion, or a change made by an automatic refactoring
tool that is trusted, be larger.

What the sides agree on is narrow: one change should do one thing. None gives a number of files with evidence behind
it. This proposal names none either: a limit is for the repository that uses the package.

## What has been measured

**Published.** Barnett and others cut changes by definitions and their uses, over 1000 changes at Microsoft
(source 7):

> "Nearly 42% of all changes contain more than one non-trivial partition."

Twenty developers were then asked about the partitions, and "16 said that our non-trivial partitions were both correct
and complete". Herzig and Zeller combined several signals, and were right less often than a person would
need to follow the answer unread (source 8):

> "our approach is able to untangle tangled changes with a mean success rate of 63--75%"

Dias and others recorded the edits as they were made, and report "an average success rate of 75% and a median one of
91%" (source 9). A pull request no longer has that record.

**Here, a first trial, and it failed.** A script of 50 lines, not this package, was run on A, B and C. It joined two
files when the change gave both the same new name, which is the simplest form of cutting by definitions and uses:

| Change | Source files | New names in more than one file | Groups | The largest group | Files alone |
|---|---|---|---|---|---|
| A | 51 | 73 | 15 | 37 | 14 |
| B | 48 | 32 | 23 | 26 | 22 |
| C | 36 | 27 | 10 | 27 | 9 |

It gives one lump and a scatter of single files: no split anybody could use. Leaving out names shared by more than
five files, the largest groups were 32, 13 and 15. What this shows is that **a shared new name alone does not find
the jobs of a change**. One new idea runs through the server and every client, which is what made these changes
large. That is why rules 1 to 3 come before rule 4, and cut across a name on purpose.

For comparison, people (and an agent, by hand) cut B into about ten pull requests, and A, with four that rest on it,
into about 23 planned ones. C is being cut now. No rule here has yet been run against those splits.

## What other tools count

- ruff, pylint and ESLint read the state of a file, not of a change. No rule of theirs for a change's size was looked
  for beyond that, so this is no survey (see "Could not verify").
- The tools of sources 7 to 9 are research prototypes for C#, Java and Smalltalk, not packages this one could call.
- This package's own `change_spread.py` counts the files and prints; `coupling_metrics.py` counts the coupling the
  tree has. Neither proposes a cut.

## How it is read in each language

| | Python | TypeScript | Swift |
|---|---|---|---|
| A definition | `def`, `async def`, `class` | a function, class, interface, type alias or enum declaration, an exported `const` | a `func`, `class`, `struct`, `enum`, `protocol` or `actor` declaration |
| Its reader | `ast`, by `PythonReader` | the token reader `TypeScriptReader` | the token reader `SwiftReader` |
| Same tokens | the tree without positions and docstrings | the tokens without comments | the tokens without comments |

An interface between two programs is read from a definitions document (OpenAPI), which `change_spread` already reads
for new fields.

## How it will be proven

- **Internal validity.** A table of small changes in each language: a move alone, a move with an edit inside it, a
  rename, a new definition with one use, a removal, an edit of only comments. Each has its two numbers and its split
  worked by hand here.
- **Discriminative power.** A, B and C, rebuilt with made-up names since their code is private, each beside the first
  piece of its split by hand. Each whole must count more than its piece.
- **The split itself**, which is what an agent will follow. For A, B, C and at least ten merged changes of two
  public repositories, a person writes the split first, without seeing the tool's. Two files are a pair when both splits put
  them together or both apart. The share of pairs that agree is reported beside two poor men's answers: one pull
  request for each top folder, and no split at all. **If it does not beat both on the changes held out, the split is not
  built, and only the two numbers are.**
- **Non-exploitability.** Each `not_a_fix` is tried on a case.
- **Monotonicity.** The pieces hold every file of `F`, or name it as not placed.
- **Precision.** Ten changes the package counts `mixed` in, read by hand; fewer than seven right is a finding to fix.

## Limits

- It suggests and gates nothing. With published success at 63 to 75%, a split is a first draft for the agent to
  check, and the output says so.
- It cannot see why a change was made, so two jobs in one function look like one.
- It cannot tell that a piece passes its tests alone, or that it can be deployed alone. The agent has to run it.
- `change_split.files` belongs to a change, not to a tree, so it does not go in `regression-data.json`; it is
  called from Python as `change_spread` is.
- The trial above is three changes from one product, all written by agents of one kind.

## Could not verify

- Beck's *Tidy First?* on keeping structure changes and behaviour changes in separate pull requests: only a summary by
  another author was read, so nothing here rests on it.
- Fowler's page on divergent change, the opposite smell, was not read.
- The full paper of source 5: only its abstract was read.
- Whether any public linter already proposes a split: not surveyed.

## Sources

1. Fowler, with Beck, *Refactoring*, 2nd edition, "Shotgun Surgery", read at
   <https://www.informit.com/articles/article.aspx?p=2952392&seqNum=8>.
2. Fowler, "Workflows of Refactoring", the text of the slides, read at
   <https://martinfowler.com/articles/workflowsOfRefactoring/fallback.html>.
3. Google, "Small CLs", *Engineering Practices*, read at
   <https://google.github.io/eng-practices/review/developer/small-cls.html>.
4. "Parallel Change", martinfowler.com, read at <https://martinfowler.com/bliki/ParallelChange.html>.
5. Di Biase and others, 2018, on change decomposition in code review, abstract read at
   <https://arxiv.org/abs/1805.10978>.
6. "Stacked Diffs Versus Pull Requests", a reader's comment of 2018-10-05, read at
   <https://jg.gg/2018/09/29/stacked-diffs-versus-pull-requests/>.
7. Barnett, Bird, Brunet and Lahiri, "Helping Developers Help Themselves: Automatic Decomposition of Code Review
   Changesets", read at
   <https://www.microsoft.com/en-us/research/wp-content/uploads/2016/02/barnett2015hdh.pdf>.
8. Herzig and Zeller, "Untangling Changes", 2011, a technical report, abstract read at
   <https://www.st.cs.uni-saarland.de/publications/details/herzig-tmp-2011/>, and the list of signals in
   <https://www.st.cs.uni-saarland.de/publications/files/herzig-tmp-2011.pdf>.
9. Dias and others, "Untangling Fine-Grained Code Changes", 2015, read at
   <https://ar5iv.labs.arxiv.org/html/1502.06757>.
