# `structure.partials`: the research

What the number is, why it is counted, the published work for it, the published work against it, what has been
measured, what other tools count, and how it is read in each language. Every passage quoted here was read on the
page named beside it; what could not be read is at the end, and is not relied on.

The request was Aaron's, on a call on 2026-12-25: "we should count the usages of partial in general because I
feel like it makes the code a lot more complicated." It came out of a review of a pull request (matterboard-secure
#802) where a security scan that finds a method's callers by their call sites missed one: the method was handed to
a retry helper through `functools.partial`, and the scan does not look through a partial, so the call site was
hidden from it. That is the anti-pattern this number is for — an argument-prebound callable with **no name**,
which hides a call site from a reader and from a static scan. The word the languages' references use for binding
some of a function's arguments ahead of the call is *partial application*, so the number is named for it.

## What is counted

A **prebinding site** is a place that builds a new callable by fixing some of another callable's arguments ahead
of the call, and gives the result **no name of its own** (it is anonymous — passed as an argument, returned, or
assigned to a name that is used once as a callable). Let `P` be the prebinding sites in the files read.

    structure.partials = | P |

A site is in `P` when it is one of these, and the fixed callable is named at the site (not computed at run time):

- a call to `functools.partial` or `functools.partialmethod` (Python);
- a `lambda`/arrow/closure whose body is a **single call** that forwards the closure's own parameters, together
  with one or more values captured from the enclosing scope, to another named callable — i.e. a closure that adds
  nothing but prebound arguments;
- a `.bind(...)` on a function value that supplies at least one bound argument beyond the receiver (TypeScript).

A file's share is the sites written in it. Beside the whole, never judged, is the split by the form it took:

    structure.partials = .functools + .forwarding_closure + .bind

**Worked example.** `functools.partial(remove, mirror_id)` is one (`.functools`). `lambda env: begin(account,
env)`, whose body only forwards `env` and the captured `account` to `begin`, is one (`.forwarding_closure`).
`handler.bind(this, account)` is one (`.bind`). A closure that does real work — `lambda x: x.id if x else None` —
is **not** one: it is not a bare forwarder. A `def begin_for(env): return begin(account, env)` written at module
or class scope is **not** one: it has a name, a signature and a place a scan and a reader can find — which is
exactly the fix, so it must score zero.

**Not counted:** a named function or method, however small (it is the advice's endpoint); a closure that computes
rather than only forwards; a callable chosen at run time (`partial(registry[k], …)`), which no static reader can
resolve and which `## Limits` records; a decorator written with `functools.wraps`/`partial` inside the standard
decorator form (it names the wrapped function); and `functools.reduce`/`functools.cache` and the rest of
`functools`, which do not prebind arguments.

The number's `better` is **lower**. Its `advice`: give the prebound callable a name — replace the `partial`, the
forwarding closure or the `.bind` with a module- or class-level `def`/function that makes the call, so the call
site carries a name, a signature and a docstring and is found by eye and by scan. Its `not_a_fix`: swapping one
anonymous form for another — a `functools.partial` rewritten as a `lambda`, a `lambda` as a `.bind`, or the
reverse — because the call site stays nameless and hidden; the count must not fall for it (this is what `P`'s three
forms, counted alike, secure, and what the non-exploitability proof below tries).

## Why it is counted

A prebound anonymous callable moves a call away from where it is written and strips the name off it. A reader who
greps for a function's callers, and a static scan that finds them the same way, both miss the call that happens
inside the partial or the closure. That is not a hypothetical: it is the defect that prompted the request
(matterboard-secure #802), where `begin_deletion` was handed to a retry through `functools.partial` and a security
scan that enumerates every writer's call sites could not see who called it.

That partial application is **opaque to static analysis** is attested by the tools that must cope with it. The
`returns` library ships a typed wrapper over `functools.partial` whose own docstring says the plain form cannot be
analysed (source 3):

> "Typed partial application. It is just a ``functools.partial`` wrapper with better typing support. We use a
> custom ``mypy`` plugin to make sure types are correct. Otherwise, it is currently impossible to properly type
> this function."

mypy and pyright both special-case `functools.partial` rather than analyse it generally, and the record of that
work says how hard it is (source 4):

> "The __get__ method is currently handled internally by type checkers, and a MyPy plugin for partial has proved
> to be very difficult."
> "Pyright already has very complete support for functools.partial. Mypy also has support for this, although …
> it is incomplete in some areas … MyPy doesn't keep track of the parameters after application."

A tool that must build a dedicated plugin to see through a construct is evidence that an ordinary reader, and an
ordinary scan, do not see through it either. The number counts how many such places a change leaves behind.

## The work that argues the other way

Partial application is a deliberate, long-standing language feature, introduced because it is often clearer than
the alternative. PEP 309, which added `functools.partial`, makes the case (source 1):

> "function currying is a way of implementing multi-argument functions in terms of single-argument functions"
> "Expressing a function in terms of partial application of arguments to another function can be both elegant and
> powerful"

and it was offered partly because the named alternative of the day, `lambda`, is itself disliked (source 1):

> "However, lambda syntax is not to everyone's taste, so say the least."

So the honest reading is that partial application replaces *a lambda*, not a named `def`; against a lambda it is a
readability gain, and this number counts both, which the PEP's own authors would read as counting two forms of the
same thing. The functools documentation presents `partial` and `partialmethod` as ordinary, supported tools
(source 2):

> "Return a new partial object which when called will behave like func called with the positional arguments args
> and keyword arguments keywords. If more arguments are supplied to the call, they are appended to args. If
> additional keyword arguments are supplied, they extend and override keywords."

What the two sides agree on is narrower than "partial is bad": they agree the thing a reader needs is a **name** at
the call site. PEP 309 even warns that the cleverer uses are where it turns murky (source 1):

> "Partially applying arguments from the right, or inserting arguments at arbitrary positions creates its own
> problems"

This number takes no side on partial application as a technique; it counts only the **anonymous** sites, and
scores the named rewrite — the point both sides agree is clearest — at zero.

## What has been measured

No published study was found that measures `functools.partial` (or partial application in any language) against how
long people take to read code or how they rate it. None is claimed here. The nearest measured idea is
*understandability* as a whole: SonarSource's Cognitive Complexity, which sets out to (source 5):

> "produce a measurement that more accurately reflects the relative difficulty of understanding"

by, among other rules,

> "Increment (add one) for each break in the linear flow of the code"

and which deliberately parts from cyclomatic complexity:

> "This is why Cognitive Complexity abandons the use of mathematical models for assessing control flow"

Cognitive Complexity does not single out partial application, so it is kin, not the same number. Where a published
comprehension data set exists, the proof below (precision) requires this metric be run over it and the correlation
reported; none being known, the research claims no link to reading time and says so here.

## What other tools count

No linter was found whose documentation counts or forbids `functools.partial` usage as such: ruff, pylint and
flake8 carry no rule named for it (a claim this proposal marks "Could not verify" as an exhaustive survey). The
type checkers **mypy** and **pyright** do not *count* partial — they *special-case* it so that its result type can
be inferred at all (source 4), which is the opposite activity: paying a cost to see through a construct, not
flagging it. SonarSource's Cognitive Complexity (source 5) measures understandability across a function and is the
closest published tool, but it does not read partial application in particular. Because no existing tool produces
the number asked for, this package counts it directly rather than reusing one.

## How it is read in each language

The repository's `Language` is Python, TypeScript and Swift, each read by a reader of its own syntax.

- **Python** (`functools.partial`, `functools.partialmethod`, PEP 309, source 1; source 2). The reader finds a
  `Call` whose function resolves to `functools.partial`/`partialmethod` (imported as the name or as `functools.…`);
  and a `Lambda` whose body is a single `Call` whose arguments are only the lambda's own parameters and names bound
  in an enclosing scope. Python's reference calls the first "partial application" and the `partial` object's stored
  arguments `args`/`keywords` (source 2).
- **TypeScript**. The reader finds `Function.prototype.bind` calls that pass at least one argument after the
  receiver, and arrow functions whose body is a single forwarding call, as above. TypeScript inherits `bind` from
  JavaScript; what MDN and the language call the result is a "bound function". (The exact MDN wording is marked
  "Could not verify" — not read for this proposal.)
- **Swift**. Swift has no standard-library `partial`; partial application appears as a closure that captures values
  and forwards them to another call, and as an unapplied method value. The reader counts a closure whose body is a
  single forwarding call. Swift's own reference historically discusses "partial application" of methods (the
  precise clause is marked "Could not verify"). Swift is the language where the construct is least crisply named,
  and the proof's per-language case table is where that definition is pinned down; if the owner judges Swift's
  reading too loose, the metric can ship Python- and TypeScript-only, with Swift counted as zero until defined.

## How it will be proven

This package's use is a number an agent drives down, so the metric must meet the five criteria, each with a test
in each language (the proof PR, step 2, written before the number is trusted):

- **It counts what it says** (internal validity). A table of small cases per language — a `functools.partial`, a
  forwarding `lambda`, a `.bind` with a bound argument, a computing closure (zero), a named `def` (zero) — each
  with its count worked by hand in this file, and a test that the reader gives that count.
- **The anti-pattern raises it, and the advice lowers it** (discriminative power). A closed set per language: the
  anonymous prebinding (including the real matterboard-secure #802 `begin_deletion` partial as the case that
  prompted the metric), each beside the named-`def` rewrite the advice prescribes; the test checks each anonymous
  case is counted and counts more than its rewrite, which scores zero. A case the reader fails to flag means the
  reader is wrong, and it is fixed before merge.
- **It cannot be lowered by what it names as no fix** (non-exploitability). Each `not_a_fix` is tried — a
  `partial` rewritten as a `lambda`, a `lambda` as a `.bind` — and the test checks the count did not fall. A dodge
  the reader cannot stop (a forwarder built at run time) is written under `## Limits`.
- **Its parts add up** (monotonicity). Each file's share, and the split `.functools + .forwarding_closure +
  .bind`, sum to the total.
- **It finds the anti-pattern in real code** (precision). Run over this repository and over matterboard-secure;
  the ten sites it counts most are read by hand, listed here, with how many are the anonymous-hidden-call-site
  anti-pattern and why each other is not. Fewer than seven of ten is a finding to fix before merge.

No comprehension data set being known (above), no correlation with reading time is claimed.

## Limits

- A prebound callable whose target is chosen at run time (`partial(registry[key], …)`) cannot be read statically
  and is not counted; it is the hardest-to-read case and the metric misses it.
- A forwarder given a name (`def`/named function) is not counted, by design — but a name used **once**, purely to
  pass as a callable, is nearly as opaque as an anonymous one; the metric counts the anonymous forms and lets the
  named-once case go, which may undercount.
- The forwarding-closure reader distinguishes "forwards only" from "computes" syntactically; a closure that does a
  trivial computation and a forward (`lambda e: begin(account, e.strip())`) sits on the boundary and the case
  table must rule on it.
- Swift's definition is the least settled (above); the metric may ship without it.
- Counting `.bind` as partial application treats JavaScript's receiver-binding idiom (`fn.bind(this)` with no
  further argument) as **not** a prebinding — only bound arguments beyond the receiver count — which may diverge
  from how some readers think of `bind`.

## Could not verify

- An exhaustive survey of linters (ruff, pylint, flake8, Biome, SwiftLint, ESLint) for a rule that counts or
  forbids partial application: not performed; the claim "no tool counts it" is believed but not established.
- MDN's exact wording for `Function.prototype.bind` and the "bound function" term: not read for this proposal.
- The Swift reference's exact clause on partial application of methods: not read for this proposal.
- PEP 309's Abstract and Rationale beyond the fragments quoted (the fetched copy truncated them): the fuller text
  was not read, and no claim rests on the unread part.

## Sources

1. PEP 309, "Partial Function Application" — https://peps.python.org/pep-0309/ — read 2026-12-25 (fetched copy;
   some passages truncated, see Could not verify).
2. `functools` — Higher-order functions and operations on callable objects, Python documentation —
   https://docs.python.org/3/library/functools.html — read 2026-12-25.
3. dry-python/`returns`, `returns/curry.py` (`partial`'s docstring) — read 2026-12-25 at
   https://sources.debian.org/data/main/p/python-returns/0.25.0-1/returns/curry.py .
4. python/typing issue #1372, "Fully typed functools.partial" (discussion incl. pyright/mypy maintainers) — read
   2026-12-25 as the search excerpt of https://github.com/python/typing/issues/1372 .
5. G. Ann Campbell (SonarSource), "Cognitive Complexity: A new way of measuring understandability" —
   https://www.sonarsource.com/docs/CognitiveComplexity.pdf — read 2026-12-25.
