# `compatibility.*`: the research

A proposal (CLAUDE.md, "A new metric"): research only, no code. What the numbers are, why they are counted, the
published work for and against them, what has been measured, what other tools count, how each language will be read,
and how each will be proven. Every passage quoted here was read on the page named beside it. What could not be read is
at the end, and is not relied on.

The request was the owner's, about a product not yet launched:

> "there should be no backward compatibility code in the repo at all … we should measure the extent to which there is
> backward compatibility … do we need backward compatibility code? That's … a code quality metric we could put in
> regression linter."

Compatibility code is code kept so that something older still works: an older caller, an older stored shape, an
older version of a protocol or an API. It is sometimes needed after a launch. Before one there is nothing older to
serve, and every line of it is cost with no user.

Two things come first, because the rest depends on them:

- **No study was found that counts compatibility code from the code.** The nearest measures it from comments
  (source 1) or from flags whose rollout is over (source 2). This proposal counts both what the language marks and
  what the authors admit in comments, and says plainly what neither can see.
- **What can be counted from syntax alone is what is declared.** Code that quietly handles an old shape, without a
  marker or a comment, is not visible to a reader of syntax, and is under "Limits".

## What is counted

Two judged numbers, lower is better, each over the files of each language.

**Declared.** A declaration marked deprecated by the language's own mark, and a call that raises a deprecation warning:

    compatibility.declared = | { d : d carries its language's deprecation mark } |
                           + | { c : c is a call that warns of a deprecation } |

| Language | The mark | The call |
|---|---|---|
| Python | a `@deprecated(...)` decorator, from `warnings` or `typing_extensions` | `warnings.warn(..., DeprecationWarning)` or `PendingDeprecationWarning` |
| TypeScript | `@deprecated` in a declaration's JSDoc comment | none |
| Swift | `@available(...)` with `deprecated`, `obsoleted` or `renamed` | none |

**Admitted.** A comment that says the code beside it is kept for something older: an older caller, version, revision,
shape or client, legacy support, backward compatibility, or a removal deferred until some later time. Its vocabulary
starts from source 1's category "Legacy & Backwards Compatibility" and the words this repository's own target trees
use for it ("an earlier revision", "before the revision", "older shape"). The exact list is settled by the precision
check (proof 5), and the research file is changed to say what it became.

    compatibility.admitted = | { comment k : k says the code it documents serves something older } |

One comment is one site, however many lines it runs to.

Never judged, and there to give the two a scale: `compatibility.declarations`, the declarations read.

**Worked cases.**

- Python, one site of each: `@deprecated("use read_v2")` on `def read_v1`, and
  `warnings.warn("old shape", DeprecationWarning)` inside it. `declared` = **2**. Deleting `read_v1` and its callers
  gives **0**.
- A field documented "None only for an envelope a node took before revision 17" (a real field in the repository the
  request came from) is one admitted site. With the field required and the old envelopes' path deleted: **0**.
- TypeScript: `/** @deprecated use statement() */ export function endLease(…)` is one declared site.
- Swift: `@available(*, deprecated, renamed: "statement")` on `func endLease` is one declared site.

**Not counted:** a version check with no mark and no comment (it reads like any other branch); a test, which may
exercise old shapes on purpose; a vendored copy of someone else's code.

## Why it is counted

- **Leftover paths are debt.** Uber's Piranha (source 2) deletes the code of feature flags whose rollout is over,
  because stale flags "represent technical debt, making it difficult for developers to work on the codebase". Per the
  same article, they make developers reason about obsolete control flow and unreachable code, keep tests alive for
  paths that no longer matter, and slow builds. Uber removed about 2,000 such flags. Compatibility code is the same
  shape: a branch kept for a state the system has left, or never had.
- **Library maintainers count the cost.** Brito, Xavier, Hora and Valente (source 3) asked developers why they broke
  APIs instead of deprecating them. The most common reason was the effort: "deprecated elements increase the effort to
  maintain the project". One maintainer of a small library: "deprecation will only add complexity and maintenance
  issues in the long run."
- **Service teams count it too.** Lercher, Glock, Macho and Pinzger (source 4) interviewed 17 practitioners on API
  evolution. "Many participants (10/17) mentioned the overhead of maintaining old API versions", one calling it "a
  huge pain for us", and another saying it "holds you back if you want to change some other implementation". The same
  study reports that favouring compatibility degrades a design over time, with duplicate workflows and unused fields
  piling up.
- **Authors name it themselves.** Sridharan, Mäntylä and Rantala (source 1), over more than 9,000 Java projects,
  classify comments that admit "aging debt", "the increased maintenance efforts and costs needed to keep software
  updated". "Legacy & Backwards Compatibility" is one of their types. About a fifth of the projects (21.52% in their
  hand-checked set) carry such comments. That is the basis of `admitted`.

## The work that argues the other way

- **After a launch, compatibility is often a promise.** Source 4's practitioners keep old versions because their
  consumers need them: "you have to keep the old version compatible", and "we have to keep the last three versions
  running, not more". A number that only says "lower" would push a launched product to break its users. So the
  `advice` says to delete compatibility code when its last user is gone, not before. A launched repository can choose
  to hold the number at a floor rather than drive it to zero.
- **Declaring a deprecation is the honest way to break something.** The three languages give deprecation a mark
  (sources 5, 6, 7) so that callers are warned before a removal. A count that penalises the mark could teach an agent
  to remove the mark and keep the code, which hides exactly what the count is for. That is why removing the mark
  alone is a `not_a_fix`, and why `admitted` counts the comment form beside it.

What the sides agree on: compatibility code has a cost, and it is worth paying only while something older still
uses it.

## What has been measured

- How common admitted aging debt is: in about a fifth of open-source Java projects (source 1). Its share of all
  self-admitted debt is not given on the page read.
- What stale paths cost at one company: about 2,000 flags removed by tool (source 2). No count of lines or of time
  saved is given.
- What practitioners say it costs: 10 of 17 interviewed name the overhead (source 4).

Nothing measured was found for either number as defined here against defects, effort or comprehension.

## What other tools count

| Tool | What it does | Why it is not used |
|---|---|---|
| Piranha (source 2) | deletes the code of a stale feature flag, given its name | it acts on flags named by a flag system, and needs to be told which; it counts nothing |
| Type checkers and editors | warn at each use of a declaration marked deprecated (sources 5, 6, 7) | they report the uses, one by one, not how much deprecated code a tree still carries |

## How it is read in each language

| | Python | TypeScript | Swift |
|---|---|---|---|
| The mark | a decorator named `deprecated`, imported from `warnings` or `typing_extensions`, read by `ast` | `@deprecated` in the JSDoc comment directly before a declaration, read by the token reader | `@available(` with an argument `deprecated`, `obsoleted` or `renamed`, read by the token reader |
| The call | `warnings.warn` whose category argument is `DeprecationWarning` or `PendingDeprecationWarning`, by `ast` | — | — |
| A comment | `#` comments, and docstrings | `//` and `/* */` comments | `//` and `/* */` comments |

What each language's reference calls the mark:

- Python, PEP 702 (source 5): "This PEP adds an `@warnings.deprecated()` decorator that marks a class or function as
  deprecated, enabling static checkers to warn when it is used." "By default, this decorator will also raise a runtime
  `DeprecationWarning`."
- TypeScript, the JSDoc Reference (source 6): "When a function, method, or property is deprecated" it can be marked
  "with a `/** @deprecated */` JSDoc comment", and "That information is surfaced in completion lists and as a
  suggestion diagnostic that editors can handle specially."
- Swift, NSHipster on `@available` (source 7): "A `deprecated` *version*, denoting the first version when using the
  API generates a compiler warning"; "An `obsoleted` *version*, denoting the first version when using the API
  generates a compiler error"; "`renamed` with a keypath to another API".

## How it will be proven

The five proofs of `CLAUDE.md`, each a test in each language:

1. **It counts what it says.** The worked cases above, and one each for: a `@deprecated` imported under another name;
   a `warnings.warn` with another category (not counted); a Swift `@available` that only names a platform version
   (not counted); a TypeScript `@deprecated` in a comment that is not a declaration's JSDoc (not counted); a comment
   about an old bug fix, not an old caller (not counted).
2. **The anti-pattern raises it, and the advice lowers it.** The closed set: each worked case beside its deletion,
   in all three languages, and the real field that names "before revision 17", with the old path removed.
3. **It cannot be lowered by its `not_a_fix`.** Removing the mark but keeping the code: `declared` falls, so the test
   checks that `admitted` counts the comment the agent must then write or the code it keeps. Where neither is left,
   the dodge succeeds, and that is written under "Limits". Rewording an admitting comment so that it no longer names
   the old thing: tried against the vocabulary, and its success recorded under "Limits".
4. **Its parts add up.** Each file's share, and each language's, sums to the total.
5. **It finds the anti-pattern in real code.** Run over this repository and the repository the request came from (its
   Python server and storage server, its web app, its desktop app). The ten places each number counts most are read by
   hand and listed here. For `admitted`, the vocabulary is changed until seven of the ten are compatibility code, or
   the number is withdrawn.

No published data set of people reading code bears on this, so no link to understanding is claimed.

| | `declared` | `admitted` |
|---|---|---|
| `better` | `lower` | `lower` |
| `advice` | When nothing older uses it, delete the deprecated declaration and its callers in one change. Before a launch, nothing does | Delete the code the comment says is kept for something older, and the comment with it, once nothing older uses it |
| `not_a_fix` | removing the mark and keeping the code | rewording the comment so it no longer says so; deleting the comment and keeping the code |
| `source` | the languages' own marks (sources 5, 6, 7) | Sridharan, Mäntylä and Rantala's "Legacy & Backwards Compatibility" (source 1) |

## Limits

- **Silent compatibility is invisible.** A branch that handles an old shape with no mark and no comment counts 0.
  Both numbers measure what is declared or admitted. A repository can drive them to 0 by deleting comments, and
  `not_a_fix` names that, but no test can catch every case.
- **`admitted` reads words.** It is the weakest kind of count: a lexical test of free text. It is kept only if the
  precision check passes, and the words it reads are listed in the research file.
- **It cannot say who still needs the code.** Whether anything older still calls a path is a fact about users, not
  syntax. Before a launch the answer is no one. After one, the number is a floor to hold, not a target of 0.

## Could not verify

- What share of self-admitted technical debt is aging debt: not on the part of source 1 read.
- A study that counts compatibility code from the code itself, or relates it to defects or effort: none was found.
- The Swift Programming Language's own reference on `@available`: read through NSHipster (source 7), not the book.

## Sources

| # | Work | Read at | Cited for |
|---|---|---|---|
| 1 | Sridharan, Mäntylä and Rantala, "Detection, Classification and Prevalence of Self-Admitted Aging Debt" | <https://arxiv.org/pdf/2504.17428> | admitted aging debt, its "Legacy & Backwards Compatibility" type, how common it is; the `source` of `admitted` |
| 2 | Uber Engineering, "Introducing Piranha: An Open Source Tool to Automatically Delete Stale Code" | <https://www.uber.com/blog/piranha/> | leftover paths as debt; what they cost |
| 3 | Brito, Xavier, Hora and Valente, "Why and How Java Developers Break APIs" | <https://arxiv.org/pdf/1801.05198> | the effort of keeping deprecated elements |
| 4 | Lercher, Glock, Macho and Pinzger, "Microservice API Evolution in Practice: A Study on Strategies and Challenges" | <https://arxiv.org/pdf/2311.08175> | the overhead of old versions; why launched products keep them |
| 5 | PEP 702, "Marking deprecations using the type system" | <https://peps.python.org/pep-0702/> | Python's mark |
| 6 | TypeScript Handbook, "JSDoc Reference" | <https://typescriptlang.org/docs/handbook/jsdoc-supported-types.html> | TypeScript's mark |
| 7 | NSHipster, "Swift API Availability" | <https://nshipster.com/available/> | Swift's mark |
