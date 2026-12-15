# `reading_order.*`: the research

Written as a proposal (CLAUDE.md, "A new metric"), before any code: what the three numbers are, why they are
counted, the published work for and against them, what has been measured, what other tools count, how each language
will be read, and how each will be proven. Every passage quoted here was read on the page named beside it. What
could not be read is at the end, and is not relied on.

The code is `regression_linter/quality/reading_order.py`, and its proofs are `tests/test_reading_order.py`. What
building it settled, and what its proofs found, is under "What the proofs found"; where the count was made more
exact than the proposal had it, the paragraph says so.

The request was the owner's, made while reading a function a coding agent wrote:

> "I don't understand the ordering of this function … it's basically interlacing … I want these functions checking
> and exiting first."

That function is the first closed case below. Two numbers were proposed for the two halves of the complaint, and the
owner added a third:

> "the early exits … should be put in repeated functions … if it's 1 line, we can leave it, but if it's 2 lines, we
> should put it into its own function … it's not just security functions, it's like all early exits … early exit
> checks that should be standardized across classes or functions in the code base."

- **`reading_order.first_use_distance`**: a value set well above the line that first reads it (the interlacing).
- **`reading_order.work_before_exit`**: a value set above a check that can end the function, though only the code
  after the check reads it (checking and exiting first).
- **`reading_order.repeated_exits`**: an early exit of two statements or more, written out again in another place
  in the same language's code, where one shared check would do.

How well each is supported, before the detail (asked by the owner: "let's try to find research that supports
this"):

| Number | Measured evidence | Practice and tools | What is this proposal's own |
|---|---|---|---|
| `first_use_distance` | indirect: data flow is what the fMRI study found readers' brains track best (source 10); nothing measures the distance itself | Checkstyle, SonarSource (sources 4, 5) | weighing each edge by its distance |
| `work_before_exit` | none found | eslint-plugin-unicorn (source 6); Beck, Fowler (sources 1, 2) | the count, as a number |
| `repeated_exits` | direct, for the fault it causes: inconsistent changes to copied code are frequent, and a share of them are faults (source 17) | OWASP, for access checks (sources 18, 19) | limiting clones to early exits |

The best-known learned model of readability (Buse and Weimer, source 21) uses neither data flow nor early exits
among its features. What makes code readable at this level has been studied less than line length and naming.

Two findings come first, because the rest depends on them:

- **Cognitive Complexity does not measure this, and points the other way on the case that prompted it.** It adds one
  for each `if`, so rewriting the function guard-first raises it (see "The work that argues the other way"). It is
  left to a proposal of its own, for its own anti-pattern, nesting.
- **Three tools already flag the same thing, each as a rule that lists problems in one language** (Java twice,
  JavaScript once): Checkstyle, SonarSource's Java rules, and eslint-plugin-unicorn. None counts it as a number,
  and none reads Python or Swift.

## What is counted

**Statements.** Let `S(f)` be the statements of a function `f` in the order they are written, at any depth: a
compound statement (`if`, `for`, `while`, `with`, `try`, `guard`) is one statement where its header is, and the
statements of its blocks follow it. A function or class declared inside `f` is not in `S(f)`; it is a function of
its own. `pos(s)` is a statement's place in that order.

**Names set and read.** For a statement `d` in `S(f)`, let `set(d)` be the local names it gives a value to:
parameters are not in it, since nothing can move them. Let `first(d, n)` be the first statement after `d` that reads
`n` before anything sets it again. A name set and never read is not counted here.

**First-use distance.** The number of statements between where a value is set and where it is first read:

    distance(d, n)                    = pos(first(d, n)) - pos(d) - 1
    reading_order.first_use_distance  = sum over f, d in S(f), n in set(d) of distance(d, n)

**Early exits.** An early exit `e` is a statement that can end the function and is otherwise passed over:

- an `if` whose block ends in `return` or `raise` (`throw`) and that has no `else`;
- in Swift, any `guard`.

**Work before an exit.** A value is set before an early exit that does not read it, and is first read after it:

    late(d, n)                       = 1 if some early exit e has pos(d) < pos(e) < pos(first(d, n)), else 0
    reading_order.work_before_exit   = sum over f, d in S(f), n in set(d) of late(d, n)

An exit that reads `n`, in its condition or its block, comes after `first(d, n)` by definition, so it never makes
`late` 1: the exit counts only where it stands whole, its block with it, between `d` and `first(d, n)`.

**Loops.** Settled by reading real code (below). A loop runs its block again, so a value cannot be moved across its
edge, and the statements that edge forces between a setting and its read are not counted:

- where `first(d, n)` stands inside a loop that begins after `d`, the loop's header is taken for it: `kept = []`
  on the line above a loop that fills `kept` is 0, however deep in the loop the first `kept.append` is;
- where `d` stands inside a loop that ends before `first(d, n)`, the distance is counted from the loop's last
  statement: what a loop leaves for the code after it cannot be set after it.

**A clause that binds a name** (`except … as`, `catch`, a `case` that captures) is no statement: it has no place of
its own in `S(f)`, and the name's distance is the statements between the clause and the first read.

**A `guard`'s own bindings are not counted.** What Swift's `guard let` binds stays with the check, and the rule is
that checks come first: counting how far below the check its binding is read would count against the rewrite this
metric asks for. It is still a setting for the names above it: a value set before the `guard` and read by it is
read there.

**Repeated exits.** Let `E` be the early exits in the files of one language, and for an exit `e` let `size(e)` be its
statements: the exit itself and the statements of its block. A call to a shared check is one statement, and so is
never counted. Let `text(e)` be its tokens with comments and layout removed. Names are kept as written, so two
copies of a check match and two checks of different things do not (Juergens and others' "clone", source 17, with no
edit distance allowed; whether to allow one is settled by the precision check). Group the exits of two statements or
more by `text`. In each group of `k`, the first stays and the other `k - 1` are copies:

    counted(E)                    = { e in E : size(e) >= 2, and e is not a narrowing alone }
    reading_order.repeated_exits  = sum over groups G of counted(E) by text of (|G| - 1)

A narrowing alone is an exit whose condition only asks whether one name is absent and whose block is a bare `return`,
`continue` or `break`: Swift's `guard let x else { return }`, Python's `if x is None:` / `return`. It is how each
language makes a value present, it binds a name a shared function could not bind for its caller, and counting it
would bury the checks that encode a rule. A narrowing that raises an error of ours, or returns a value, is counted.
A `return` of the language's word for no value (`return None`, `return nil`, `return null`) returns none, and is
bare. One name is a name, or names joined by `.` (`session.user`).

The text of an exit in TypeScript leaves out the braces of its block and the `;` that end its statements, and in
Swift the `;`: they are layout there, so a copy written on one line has the text of one written on three.

Statements, not lines, decide the size, so writing an exit on one line (`if not s.user: raise NotSignedIn()`) does not
take it out of the count.

Never judged, and there to give the three a scale: `reading_order.functions`, `reading_order.statements` and
`reading_order.exits`.

A file's share is the functions written in it. Each number is also given for one language alone
(`reading_order.python.first_use_distance`).

### The closed cases, worked by hand

**Case 1: the function that prompted it.** `AiDoor._answered`, as written (Python; the statements numbered):

    unheld = frozenset(AiFamily) - caller.connection.families                     # s1
    arguments, fields = FAMILY_ARGUMENTS.get(tool.outside, {}), FAMILY_FIELDS.get(tool.outside, {})  # s2
    unasked = [path for family in unheld for path in arguments.get(family, ())]   # s3
    ungiven = [path for family in unheld for path in fields.get(family, ())]      # s4
    sent_on = self._withheld(args, unasked)                                       # s5
    answered = await tool.answer(caller, sent_on, ask, self._kit)                 # s6
    return self._withheld(answered, ungiven)                                      # s7

| Name | Set | First read | Distance |
|---|---|---|---|
| `unheld` | s1 | s3 | 1 |
| `arguments` | s2 | s3 | 0 |
| `fields` | s2 | s4 | 1 |
| `unasked` | s3 | s5 | 1 |
| `ungiven` | s4 | s7 | 2 |
| `sent_on` | s5 | s6 | 0 |
| `answered` | s6 | s7 | 0 |

`first_use_distance` = **5**. `work_before_exit` = **0**: there is no exit at all. The function's flaw is the
missing guard, which no syntax shows. What shows is its consequence, the interlacing.

The same function guard-first, as its advice would rewrite it (one table instead of two, `WITHHELD`, by the tool):

    withheld = WITHHELD.get(tool.outside)                                         # s1
    if withheld is None:                                                          # s2
        return await tool.answer(caller, args, ask, self._kit)                    # s3
    unheld = withheld.families() - caller.connection.families                     # s4
    if not unheld:                                                                # s5
        return await tool.answer(caller, args, ask, self._kit)                    # s6
    sent_on = self._withheld(args, withheld.arguments(unheld))                    # s7
    answered = await tool.answer(caller, sent_on, ask, self._kit)                 # s8
    return self._withheld(answered, withheld.fields(unheld))                      # s9

Every name is read by the next statement: `first_use_distance` = **0**, `work_before_exit` = **0**. The case
separates on the first number, 5 against 0.

**Case 2: work before the check.** The shape eslint-plugin-unicorn's rule shows (source 6), in Python:

    def notify(user, message):
        text = render(message)            # s1
        stamp = now()                     # s2
        if user is None:                  # s3, an early exit
            return                        # s4
        send(user, text, stamp)           # s5

`text`: distance 3 and late 1. `stamp`: distance 2 and late 1. So `first_use_distance` = **5** and
`work_before_exit` = **2**. With the exit first (s1, s2) and the two lines below it (s3, s4), then `send` (s5),
`text` is 1 and `stamp` 0: **1** and **0**.

The same case in TypeScript counts the same, statement for statement:

    function notify(user: User | null, message: Message): void {
      const text = render(message);
      const stamp = now();
      if (user === null) {
        return;
      }
      send(user, text, stamp);
    }

And in Swift, where the exit is a `guard`, the same:

    func notify(user: User?, message: Message) {
        let text = render(message)
        let stamp = now()
        guard let user else { return }
        send(user, text, stamp)
    }

The Swift `guard let user` sets a name, `user`, which `send` reads at once: distance 0.

`guard let user else { return }` is a narrowing alone, so `repeated_exits` never counts it, however often it is
written.

**Case 3: one check, written in three places.** Three handlers each open with the same check (Python):

    def matters(session):                      def people(session):                       def share(session):
        if session.user is None:                   if session.user is None:                   if session.user is None:
            raise NotSignedIn()                        raise NotSignedIn()                        raise NotSignedIn()
        …                                          …                                          …

Each exit is two statements (the `if` and the `raise`), the three have the same text, and none is a narrowing alone
(it raises). One group of three: `repeated_exits` = **2**. With the check written once, `require_user(session)`,
and each handler calling it, each call is one statement: **0**. Written on one line each
(`if session.user is None: raise NotSignedIn()`) it is still two statements: still **2**.

In TypeScript (`if (session.user === null) { throw new NotSignedIn(); }`) and Swift
(`guard session.user != nil else { throw NotSignedIn() }`) the same three copies count the same 2. Swift's is
counted though it is a `guard`, because it throws an error of ours.

### The cases as the tests hold them

The tests hold the three cases in each language under made-up names, a shop's desk, statement for statement: case 1
is `Desk.answered` there, its seven statements and its table of settings the ones above. In TypeScript its second
statement takes a pair apart (`const [taken, fields] = […]`) and in Swift a tuple (`let (taken, fields) = (…)`).
Rewritten guard-first, case 1 is nine statements and two exits in Python and TypeScript and eight in Swift, where
`guard let withheld = … else { return … }` binds what the other two set on a line of their own: 0 and 0 in all
three. Case 2 rewritten is 1 and 0 in all three: in Swift the `guard let user` now stands two statements above
`send`, and its binding is the check's own.

Each rule of the count has a small case, in each language, with the count the reader must give. The six numbers are
`first_use_distance`, `work_before_exit`, `repeated_exits`, functions, statements, exits.

| Case | What is written | Count, by hand |
|---|---|---|
| A name set twice | `price = listed(order)`, `stamp = now()`, `price = discounted(order)`, `log(stamp)`, `return price` | 2, 0, 0, 1, 5, 0: the first `price` is set again before it is read; `stamp` is 1; the second `price` is 1 |
| A name set and never read | `label = printed(order)`, a declaration with no value, `weigh(order)`, `return order` | 0, 0, 0, 1, 4, 0 |
| A nested function | `depot` set, a function declared (three statements: `km` set, `check(stop)`, `return km`), `stops` set, `return plan(depot, stops)` | 2, 0, 0, 2, 6, 0: `depot` is 1 in the outer function, whose statements are three; `km` is 1 in the inner |
| A loop | `kept = []`, `scale.zero()`, a loop over `parcel` holding `scale.settle()`, `kept.append(scale.weigh(parcel))`, `last = parcel`; then `scale.rest()`, `return kept, last` | 3, 0, 0, 1, 8, 0: `kept` is counted at the loop, 1; the loop's target `parcel` is 1; `last` is counted from the loop's end, 1 |
| A clause that binds a name | `try`, `post(parcel)`, `except Lost as problem`, `count()`, `note(problem)` | 1, 0, 0, 1, 4, 0: the clause is no statement, and one stands between it and the read |
| Swift's `guard let` | `guard let order else { return nil }`, `count()`, `return printed(order)` | 0, 0, 0, 1, 4, 1: the binding is the check's own |
| TypeScript's single-statement `if` | `const stamp = now();`, `if (order === null) return null;`, `return printed(order, stamp);` | 2, 1, 0, 1, 4, 1: the `if` and its `return null` stand between, and the exit does not read `stamp` |
| A narrowing alone, ten times | ten functions, each `if parcel is None: return` and `send(parcel)` | 0, 0, 0, 10, 30, 10 |
| Two checks alike but for one name | `if order.owner is None: raise NotOwned()` in one function, `if parcel.owner is None: raise NotOwned()` in another | 0, 0, 0, 2, 6, 2: two texts |

## Why it is counted

**Checks first.**

- Beck, *Tidy First?*, chapter 1, "Guard Clauses" (source 1), on the rule against more than one return: "The “rule”
  about having a single return for a routine came from the days of FORTRAN". The chapter recommends moving the
  conditions to the top as guard clauses. Only the preview was read, and the passages are quoted from it.
- Fowler, *Refactoring*, 2nd edition, chapter 10 (source 2): the refactoring "Replace Nested Conditional with Guard
  Clauses" is used "to clarify cases where I want to run some pre-checks before my main processing." Only the
  chapter's introduction was read; the refactoring's own section is under "Could not verify".
- The Swift language gives the pattern a statement of its own. NSHipster (source 7) on `guard`: its `else` "must exit
  the current scope", and "Strategic use of `guard` statements allows us to organize our code to read more
  linearly." Microsoft's Swift guide (source 8): "It’s recommended to use `guard ... else` statements and early
  exits on top of a function to validate parameters", because "Using a guard statement to return early prevents
  parentheses nesting and better preserves variable immutability."

**Values set where they are used.**

- SonarSource's Java rule RSPEC-1941 (source 5), "Variables should not be declared before they are relevant": "For
  the sake of clarity, variables should be declared as close to where they're used as possible." Its explanation
  says this matters most in methods with early returns.
- eslint-plugin-unicorn, `no-declarations-before-early-exit` (source 6): "Disallow declarations before conditional
  early exits when they are only used after the exit", with the reasons "Declare variables as close as possible to
  where they are used" and "This avoids unnecessary initialization on the early-exit path and keeps the variable
  scope tighter." That is `work_before_exit`, as a rule.
- Checkstyle's `VariableDeclarationUsageDistance` (source 4) "Checks the distance between declaration of variable and
  its first usage", with a default allowed distance of `3`. That is `first_use_distance`, as a rule.

**Data flow is what readers feel.** Peitek and others (source 10) measured programmers in an fMRI scanner while
they read code. Of the metrics they tested, "The data-flow metric DepDegree showed the strongest correlations to our
observed brain activation." DepDegree (source 9) "measures the amount of data-flow dependencies by counting edges in
the use-def graph". `first_use_distance` reads the same edges, from a value's setting to its first reading, and
weighs each by how far apart its two ends are written. The weighing is this proposal's, not theirs.

**A check written once.**

- Juergens, Deissenboeck, Hummel and Wagner, "Do Code Clones Matter?" (source 17), studied copied code in commercial
  and open-source systems. "About half of the clones (52%) contain inconsistencies"; "over a quarter (28%)" of those
  were unintentional; and "at least 3-23% of the inconsistencies actually presented a fault". Their conclusion: "strong
  evidence that inconsistent clones constitute a major source of faults." A check that ends a function is the copy
  where an inconsistency matters most: one copy that was not updated lets through what the others stop.
- OWASP's Top 10, A01 Broken Access Control (source 18): "Implement access control mechanisms once and reuse them
  throughout the application." OWASP's Authorization Cheat Sheet (source 19): a check should "allow for global,
  application-wide configuration rather than needing to be applied individually to every method", because "an
  attacker only needs to find one way in", and "Even if just a single access control check is 'missed', the
  confidentiality and/or integrity of a resource can be jeopardized."
- This package already counts how many files declare one kind of thing (`research/duplication.md`, from Eaddy and
  others' measurement that scattered concerns go with defects). `repeated_exits` is the same idea for the checks
  that guard a function's work.

## The work that argues the other way

- **Too many guards.** Beck (source 1): "A routine with seven or eight guard clauses (I’ve seen it in the wild) is
  *not* easier to read." Neither number rewards adding exits. `work_before_exit` only counts values set above one.
- **Cognitive Complexity counts every guard.** SonarSource's account of its metric (source 3): "Increment when there
  is a break in the linear (top-to-bottom, left-to-right) flow of the code". Each `if` of a guard is such a break.
  On case 1 the guard-first rewrite adds two, so Cognitive Complexity rises as `first_use_distance` falls from 5 to
  0. The two measure different things, and the guard clause is the case where they disagree. This is why Cognitive
  Complexity is not proposed here.
- **Checkstyle does not count a declaration between.** Its page (source 4): "Any additional variables declared or
  initialized between the declaration and the first usage" are "not counted when calculating the distance." Read
  that way, case 1 scores 0, because every one of its lines sets a value. The owner's complaint was about exactly
  those lines, so here every statement between is counted.

- **Not every copy is worth removing.** Thompson, Li and Schumacher's industrial study of clone removal at Ericsson
  (source 20): "the process of clone elimination cannot be entirely automated, and needs to include the input of
  engineers familiar with the domain in question". In their words, as the work went on "the effort involved in
  identifying and replacing code clones … becomes more than the value of transforming the code in this way". Kapser
  and Godfrey's patterns of useful cloning are quoted in `research/duplication.md`. This is why `repeated_exits` is
  a number to drive down, not a rule that fails a build, and why a narrowing alone is left out.

What the sides agree on: put the checks that end a function before its work, keep the number of checks small, and
write a check that encodes a rule once.

## What has been measured

For `repeated_exits`, the measured fault is copied code changed in one place and not the others (source 17, above).
No study was found of copied early exits as their own population.

Nothing measured was found for the first two numbers as defined here: no study of first-use distance, or of
declarations before an exit, against comprehension or defects. No controlled experiment on guard clauses or early
returns was found either: a search for one turned up only general surveys of comprehension experiments. Buse and
Weimer's readability model (source 21), built from 120 annotators' ratings, used line, identifier, indentation,
keyword, branch, loop and blank-line counts among its features, and none for data flow or early exits. The nearest:

- DepDegree, the data-flow count these numbers weigh, had the strongest link to brain activation of the metrics
  Peitek and others tested (source 10). By the same account, McCabe's cyclomatic complexity showed no link.
- Cognitive Complexity, a code-only metric, was tied to comprehension time across about 24,000 evaluations of 427
  snippets (source 11). It is not these numbers. The study is the model for the correlation step of the proof.

## What other tools count

| Tool and rule | Language | What it does | Why it is not used |
|---|---|---|---|
| Checkstyle `VariableDeclarationUsageDistance` (source 4) | Java | flags a declaration more than `allowedDistance` (default 3) from its first use, not counting other declarations between | Java only; a list of problems over a threshold, not a number; skips the lines case 1 is made of |
| SonarSource RSPEC-1941 (source 5) | Java | flags a variable declared before it is relevant | Java only; a rule |
| eslint-plugin-unicorn `no-declarations-before-early-exit` (source 6) | JavaScript and TypeScript | flags a declaration only used after a conditional early exit | a rule, not a number; no Python or Swift |
| Biome `noExcessiveCognitiveComplexity` (source 12), complexipy (source 13) | TypeScript; Python | Cognitive Complexity, over a threshold (Biome's default 15) | measures nesting, and rises on case 1's rewrite |
| Clone detectors (Juergens and others' own tool, source 17) | many | find copied blocks of any kind above a size | count every copied block, not the checks that end a function; their documentation was not read here beyond the paper |

The package's reason for counting rather than listing is in its README: a list of problems sets an agent fixing
each one, and a number it can see fall is something it can drive down.

## How it is read in each language

One reader for each language, kept by language, as `CLAUDE.md` requires. Python's reader is its syntax tree. The
package has no parser for TypeScript or Swift: their readers here read tokens (`structure_ratchet.TokenDefaults`
reads both by `TS_TOKEN`, and `LEXERS` has a statement lexer for TypeScript only). Swift needs a statement reader
built, and that is the largest part of the code pull request.

| | Python | TypeScript | Swift |
|---|---|---|---|
| A function | `def` and `async def`, read by `ast` | `function`, a method, an arrow function with a block | `func`, `init`, a computed property or an accessor, a closure with statements |
| A statement | each `ast.stmt` in the body, at any depth | a statement ending at `;` or a line's end at the block's depth (as `TypeScriptLexer._statements`) | a line's end at the block's depth, or `;` |
| Sets a name | `Assign`, `AnnAssign` with a value, `AugAssign` targets, a `for` target, `with … as`, `:=`, `except … as`, what a `case` captures | `const`, `let`, `var` with a value, each name a pattern takes apart (`const { a, b: c } = …`), an assignment to a name (`price = …`, `count += 1`), a `for`'s declaration, `catch (e)` | `let`, `var` with a value, each name of a tuple, each `let` and `var` of a condition or a pattern (`if let`, `case .sent(let stamp)`), a `for`'s pattern, an assignment to a name |
| Reads a name | `ast.Name` in `Load` | the identifier, not after `.` and not a key before `:` | the identifier, not after `.` and not a label before `:` |
| An early exit | `if` with no `else` whose block ends in `return` or `raise` | `if` with no `else` whose block, or single statement, is `return` or `throw` | `guard`; an `if` as for TypeScript |
| An exit's text, for `repeated_exits` | the `ast` of the `if` and its block, dumped without positions | its tokens, comments and layout removed | the same |
| A narrowing alone | `if x is None:` or `if not x:` on one name, block a bare `return`, `continue` or `break` | `if (x === null)`, `=== undefined`, `!x`, the same block | `guard let x`, `guard x != nil`, the same block |

As built: an augmented assignment sets its name and is no read of it, in all three, as the row above has it for
Python. A statement that holds a function with a block (an arrow function handed to a call, a closure) reads every
name that function mentions, and the function is read as one of its own besides. A string's filled-in code is read:
a template literal's `${…}`, and Swift's `\(…)`.

What the readers do not read, each held by the reader's own description and, where it changes a count, by a test:

- more than one declaration in a statement (`let a = 1, b = 2` sets `a` alone);
- a name a function written inside another declares for itself: it is read as the outer one of the same name;
- a statement split over lines where no bracket and no mark that takes something on its other side carries it;
- in Swift, the `error` a `catch` binds with no pattern;
- in TypeScript, text inside markup that holds an unpaired `'`, and a regex literal that holds a brace: the tokens
  after it are read wrong until the function ends.

What each language's reference calls them:

- Python (source 14): "return may only occur syntactically nested in a function definition, not within a nested
  class definition."
- TypeScript, the Handbook's "Control flow analysis" (source 15): "`padLeft` returns from within its first `if`
  block. TypeScript was able to analyze this code and see that the rest of the body (`return padding + input;`) is
  *unreachable* in the case where `padding` is a `number`." The compiler's own name for what an early exit does is
  narrowing by control flow.
- Swift, the language book's "Statements" chapter, read in a Chinese translation (source 16): a `guard` statement is
  used to exit the current scope when one or more conditions are not met ("如果一个或者多个条件不成立，可用 `guard`
  语句来退出当前作用域"). It must have an `else` clause that calls a function returning `Never` or exits by `return`,
  `break`, `continue` or `throw`.

## How it will be proven

The five proofs of `CLAUDE.md`, as these numbers will meet them, each a test in each language:

1. **It counts what it says.** Cases 1, 2 and 3 above, and one each for: a name set twice (counted from the second
   setting); a name set and never read (not counted); a nested function (its own function); a `for` target; a
   Swift `guard let`; a TypeScript single-statement `if (…) return;`; a narrowing alone written ten times (not
   counted); two checks alike but for one name (not one group). Every count is worked by hand in this file before
   the test is written.
2. **The anti-pattern raises it, and the advice lowers it.** The closed set is case 1 (5 against 0), case 2 (5 and 2
   against 1 and 0) and case 3 (2 against 0), each in all three languages, plus every case the precision check below
   finds that is truly the anti-pattern. A bad case not flagged blocks the merge.
3. **It cannot be lowered by its `not_a_fix`.** The two dodges an agent would reach for are tried on case 2:
   - inlining the value into the call that reads it, which `structure.calculations_in_calls` counts: the test checks
     that the two numbers together do not fall;
   - a read placed only to be near: `_ = text`, a bare `text`, `void text`. Such a statement is not counted as a
     read, and the test checks the number does not fall. A log line that reads the name cannot be told from a real
     use; it is written under "Limits".

   For `repeated_exits`, tried on case 3: writing each copy on one line (statements decide, so it does not fall);
   renaming the session in one handler so the copies differ by a name (it falls, and that is under "Limits": the
   precision check decides whether names are set aside).
4. **Its parts add up.** Each file's share, and each language's, sums to the total.
5. **It finds the anti-pattern in real code.** It is run over this repository and over one other in each of the
   three languages: the server and storage node (Python), the web app (TypeScript) and the desktop app (Swift) of
   the repository the request came from. The ten places it counts most in each are read by hand and listed here,
   with how many are the anti-pattern. Fewer than seven of ten is fixed before the code merges.

Correlation: the snippets behind source 11 are the nearest published data set of people reading code. If they can
be had, the first two numbers are run over them and the correlation is reported. If not, no link to understanding is
claimed. `repeated_exits` claims none either way: its evidence is about faults, not reading.

The metric's entries, for the code pull request:

| | `first_use_distance` | `work_before_exit` | `repeated_exits` |
|---|---|---|---|
| `better` | `lower` | `lower` | `lower` |
| `advice` | Move each statement down to just above the first statement that reads what it sets; where a check can end the function, put it first | Move the statement below the early exit; the exit does not need it | Write the check once, as a function named for the rule it holds, and call it where each copy was |
| `not_a_fix` | inlining the value into the call that reads it; a statement that only mentions the name | the same; and folding the exit's condition into the value (`text = render(m) if user else None`) | rewording one copy so the texts differ; writing a copy on one line |
| `source` | Checkstyle `VariableDeclarationUsageDistance` (source 4), weighed by distance as here | eslint-plugin-unicorn `no-declarations-before-early-exit` (source 6) | Juergens and others (source 17), for copies limited to early exits |

## What the proofs found

Each proof is a test of `tests/test_reading_order.py`, in each language.

1. **It counts what it says.** The three closed cases and the small cases above give their counts in all three.
2. **The anti-pattern raises it, and the advice lowers it.** Case 1 is 5 against 0, case 2 is 5 and 2 against 1 and
   0, case 3 is 2 against 0, in all three.
3. **It cannot be lowered by its `not_a_fix`.** Tried on case 2 and case 3:
   - a statement that only mentions a name (`text`, `_ = text`, `void text`) is no read: the two statements added
     stand between, and the count rises from 5 to 8;
   - folding the exit's condition into the value (`text = render(m) if user else None`), the exit left where it is,
     leaves both numbers as they were;
   - a copy written on one line is still a copy: 2;
   - **inlining the value into the call that reads it lowers both numbers to 0, and nothing rises in its place.**
     The proposal expected `structure.calculations_in_calls` to count it. It does not: that measure counts an
     operation, a condition or a comprehension written inside a call, not a call, and it reads Python alone. This is
     a dodge the numbers cannot stop, and it is under "Limits";
   - rewording one copy gives it another text: 2 falls to 1. Under "Limits", as the proposal said.
4. **Its parts add up.** Each file's share, and each language's, sums to the whole.
5. **It finds the anti-pattern in real code.** Read by hand: the ten places each number counts most in this
   repository's Python, below, and in a second repository's Python, TypeScript and Swift. The second repository's
   lists name its files and are kept with it, not here. A place is called the anti-pattern where most of its count
   comes from values that can be set nearer their first read (or below the exit) with no other change.

**What the reading settled.** As first built, every statement between a setting and its first read was counted,
at any depth. Three of the first six places read from the top of that list owed most of their count to one shape:
a list or a counter set on the line above a loop and first read deep inside it, or set inside a loop and read after
it. Nothing can be moved there. The two rules under "Loops" are the fix: with them this repository's count fell from
4,029 to 2,296, and the lists below are read with them. Names are kept as written in an exit's text: with them kept, the groups read were copies of one check, and
setting names aside would join checks of different things.

**This repository, `first_use_distance`: 8 of 10.**

| Count | Place | The anti-pattern? |
|---|---|---|
| 51 | `quality/column_audit.py`, `Tables.__init__` | yes: `joins` is set 31 statements above the loop that first fills it |
| 43 | `regression_linter/quality/coupling_data.py`, `Read.component` | yes: three values are each set 10 to 12 statements above their read |
| 33 | `quality/node_image_check.py`, `NodeImageCheck.run` | no: each value is read by the one `return Record(…)` at the end, and none can stand nearer |
| 33 | `regression_linter/quality/security.py`, `SwiftFile.marked` | yes: three places are worked out at the top and read only in the second branch |
| 26 | `quality/column_audit.py`, `Scope.shape` | yes: `index` and `module` are set above four exits and read 7 and 13 statements on |
| 26 | `regression_linter/quality/dispersion.py`, `Dispersion.counted` | no: the six names are one `for`'s targets, each first read some statements into its block |
| 25 | `regression_linter/quality/security.py`, `PythonFile.called` | yes |
| 25 | `regression_linter/quality/security.py`, `PythonFile.sink` | yes: `act` is taken apart 13 statements above its read |
| 25 | `regression_linter/quality/security.py`, `TokenFile.gives` | yes |
| 24 | `quality/node_image_check.py`, `NodeImageCheck.cases` | yes: two values are set 6 statements above the loop that reads them |

**This repository, `work_before_exit`: 9 of 10.** `Scope.shape` (4), `TypeScriptShapes.typed`,
`TypeScriptFile.place`, `SwiftFile.place` and `TypeScriptDefaults.keyed` (3 each), `Scope.of`, `Columns.column`,
`ChangeProfile.main` and `SharedWrites._read` (2 each) set values above an exit that does not read them. `Flow.reaches`
(2) is not one: its statement sets three names, and the exit reads the first.

**This repository, `repeated_exits`: 6 of the 9 there are.** Each is one copy. Six are one check in two methods
that mirror each other (`PythonFile.local` and `TokenFile.local`; `TypeScriptFile.place` and `SwiftFile.place`;
`Scope.of` and `Scope.call`; `ScopeReading.opening` and `closing`; `PythonFile.named` and `called`;
`Gate.component` and `boundary`). Three are two statements that came out alike in unrelated places
(`if hit is not None: return hit`, a table read, `if not paths: return frozenset()`). Nine is too few to hold the
number to seven of ten on this repository alone.

**What the second repository's reading found**, as shapes, with no place named. These are under "Limits", and they
are why the first two numbers are not yet shown to meet seven of ten outside this repository:

- many values first read by one statement at the end (a decoder that reads each field and then builds the record;
  a function that makes every part and then joins them; a component whose last statement returns its markup): each
  value is counted for every statement between, and none can be moved nearer;
- in TypeScript, a component's state and callbacks, which its library requires above any early return;
- a name bound by a `for`, a `case`, an `except` or a `catch`, read some statements into its block: it cannot be
  moved;
- a value read from a clock, or returned by a check that raises, placed first on purpose.

`repeated_exits` met the bar in all three languages there. One thing it showed: where the copies return, the advice
leaves an `if` and a `return` in each caller, with the shared check as its condition, and those are copies still.
Only a check that raises can be called as one statement.

Correlation: the snippets behind source 11 were not looked for. No link to understanding is claimed.

## Limits

- **Many values read by one statement.** `first_use_distance` counts each for every statement between, though
  none can stand nearer: a decoder, a function that builds its parts and joins them, a component that returns its
  markup. The count for `k` values read by one statement is at least `k(k-1)/2`.
- **What a library requires at the top.** In TypeScript, a component's state and callbacks stand above any early
  return by its library's own rule. Both numbers count them.
- **A name its syntax binds.** A `for`'s target, what a `case` captures and what `except … as` or `catch` binds
  cannot be moved, and are counted like any setting.
- **A statement that sets two names.** Where the exit reads one of them, the statement cannot move below it, and
  the other name is counted in `work_before_exit`.
- **Inlining.** Writing a value inside the call that reads it takes the setting away, and both numbers fall. No
  other number of the package rises where the value is a call.
- **A copy that returns.** `repeated_exits` counts it, and its advice does not lower it: a caller of the shared
  check still writes the `if` and the `return`.
- **A missing guard is not visible.** Case 1's real fault, a check that should have ended the function, shows only
  through its consequence. A function that does all its work in order with no early exit and no interlacing scores
  0 even if a guard would make it clearer.
- **Statements are counted, not their weight.** A one-word assignment between counts as much as a ten-line block's
  header.
- **A read that only logs.** A log line placed next to a setting lowers `first_use_distance` and cannot be told from
  a use.
- **TypeScript and Swift are read by tokens.** Destructuring (`const { a, b } = …`), a name shadowed in an inner
  block, and a statement split over lines without a bracket may be misread. The code pull request lists what its
  readers do not handle, with a test showing each.
- **Copies that differ by a name are not one group.** `repeated_exits` compares text, so the same check on
  `session` in one place and `s` in another counts as two different checks. Setting names aside (Juergens and
  others allow an edit distance) would join them, and would also join checks of different things that happen to look
  alike. The precision check decides which, and the research file is changed to say so.
- **A shared check that is wrong is wrong everywhere.** Writing a check once concentrates it. That is the point for
  access checks (sources 18, 19), and the reason a shared check needs its own tests.
- **Values that must be computed early.** A value read from something that changes (a clock, a file) sometimes must
  be read before a check. The number counts it. The advice is still right where the order does not matter, and the
  research does not know which.

## Could not verify

- Fowler, *Refactoring*, the section "Replace Nested Conditional with Guard Clauses" itself: only the chapter's
  introduction was readable (source 2).
- McConnell, *Code Complete*, 2nd edition, section 10.4, "Keep Variables 'Live' for as Short a Time as Possible" and
  "Measuring the Live Time of a Variable": only the table of contents was readable. His span and live time are the
  nearest published measures and are not quoted.
- Campbell, *Cognitive Complexity* (SonarSource's white paper): only SonarSource's blog post about it was read
  (source 3).
- The Swift book's "Statements" chapter in English, on docs.swift.org: it was read in translation (source 16).
- Whether the snippets behind source 11 are published, to run these numbers over.
- A Swift tool that counts these numbers, or Cognitive Complexity: none was looked for beyond the sources listed.
- Visser and others, *Building Maintainable Software*, chapter 4, "Write Code Once": the preview was read, but no
  passage could be quoted from it, so it carries no claim.
- A controlled experiment on guard clauses or early returns against comprehension: none was found.
- The documentation of clone detectors (PMD's CPD, jscpd, SonarQube's duplicated blocks): not read.

## Sources

| # | Work | Read at | Cited for |
|---|---|---|---|
| 1 | Beck, *Tidy First?* (2023), chapter 1, "Guard Clauses" | the publisher's preview, <https://oreilly.com/library/view/tidy-first/9781098151232/ch01.html> | checks first; the single return; too many guards |
| 2 | Fowler, *Refactoring*, 2nd edition, chapter 10, "Simplifying Conditional Logic" | the publisher's preview, <https://www.oreilly.com/library/view/refactoring-improving-the/9780134757681/ch10.xhtml> | pre-checks before the main processing |
| 3 | SonarSource, "Cognitive Complexity, Because Testability != Understandability" | <https://www.sonarsource.com/blog/cognitive-complexity-because-testability-understandability/> | how Cognitive Complexity increments |
| 4 | Checkstyle, `VariableDeclarationUsageDistance` | <https://checkstyle.org/checks/coding/variabledeclarationusagedistance.html> | first-use distance as a rule; the `source` |
| 5 | SonarSource, RSPEC-1941, "Variables should not be declared before they are relevant" | <https://rules.sonarsource.com/java/tag/brain-overload/RSPEC-1941> | declared close to use |
| 6 | eslint-plugin-unicorn, `no-declarations-before-early-exit` | <https://raw.githubusercontent.com/sindresorhus/eslint-plugin-unicorn/HEAD/docs/rules/no-declarations-before-early-exit.md> | work before an exit as a rule; the `source`; case 2 |
| 7 | NSHipster, "guard & defer" | <https://nshipster.com/guard-and-defer/> | Swift's `guard` |
| 8 | Microsoft, Swift guide, "Early Return" | <https://microsoft.github.io/swift-guide/EarlyReturn.html> | guard at the top |
| 9 | Beyer and Fararooy, "A Simple and Effective Measure for Complex Low-Level Dependencies", ICPC 2010 | the authors' group, <https://www.sosy-lab.org/research/pub/2010-ICPC.A_Simple_and_Effective_Measure_for_Complex_Low-Level_Dependencies.pdf> | DepDegree |
| 10 | Peitek and others, "Program Comprehension and Code Complexity Metrics: An fMRI Study", ICSE 2021 | the authors' group, <https://www.se.cs.uni-saarland.de/publications/docs/PAP+21.pdf> | data flow and brain activation |
| 11 | Muñoz Barón, Wyrich and Wagner, "An Empirical Validation of Cognitive Complexity as a Measure of Source Code Understandability", ESEM 2020 | <https://arxiv.org/abs/2007.12520> | what has been measured; the correlation step |
| 12 | Biome, `noExcessiveCognitiveComplexity` | <https://biomejs.dev/linter/rules/no-excessive-cognitive-complexity> | Cognitive Complexity for TypeScript |
| 13 | complexipy | <https://raw.githubusercontent.com/rohaquinlop/complexipy/main/README.md> | Cognitive Complexity for Python |
| 14 | Python Language Reference, "Simple statements" | <https://docs.python.org/3/reference/simple_stmts.html> | Python's `return` |
| 15 | TypeScript Handbook, "Narrowing" | <https://www.typescriptlang.org/docs/handbook/2/narrowing.html> | TypeScript's early return |
| 16 | *The Swift Programming Language*, "Statements", in a Chinese translation | <https://www.runoob.com/manual/gitbook/swift5/source/_book/chapter3/05_Statements.html> | Swift's `guard` |
| 17 | Juergens, Deissenboeck, Hummel and Wagner, "Do Code Clones Matter?", ICSE 2009 | the authors' copy, <https://arxiv.org/pdf/1701.05472> | copies changed inconsistently cause faults; the `source` of `repeated_exits` |
| 18 | OWASP Top 10, A01 Broken Access Control | <https://top10.owasp.org/2025/A01_2025-Broken_Access_Control/index.html> | access control written once |
| 19 | OWASP Cheat Sheet Series, "Authorization Cheat Sheet" | <https://cheatsheetseries.owasp.org/cheatsheets/Authorization_Cheat_Sheet.html> | one check missed is one way in |
| 20 | Thompson, Li and Schumacher, "The pragmatics of clone detection and elimination", *The Art, Science, and Engineering of Programming* | <https://arxiv.org/pdf/1703.10860> | removing every copy is not always worth it |
| 21 | Buse and Weimer, "Learning a Metric for Code Readability", IEEE TSE | an author's preprint, <https://web.eecs.umich.edu/%7Eweimerw/p/weimer-tse2010-readability-preprint.pdf> | what a learned readability model measures |
