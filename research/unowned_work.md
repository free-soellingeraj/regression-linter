# `unowned_work`: the research

Two numbers, both about background work that outlives whatever started it: a task, a timer or a thread started where
nothing that lasts past it waits for it or cancels it. Asked for after a restart in an application repository left
the old copy of a service running beside the new one: the object that held the old copy's timers was replaced, and
nothing ended them. The question asked was what class of fault that is, by its published name, and how often the
tree holds it. Every passage quoted here was read on the page named beside it; what could not be read is at the end,
and carries no claim.

## What is counted

A **start** is a place a file begins work that runs on after the call that began it returns. For a file `f`:

    spawns(f) = |{ s in starts(f) : not owned(s) }|
    unowned_work.spawns = sum over files f read of spawns(f)

    makers(f) = |{ m in makes(f) : not ended(m) }|            (Python)
    unowned_work.makers = sum over files f read of makers(f)

`starts(f)`, by language:

| Language | A start | Owned when |
|---|---|---|
| Python | `asyncio.create_task`, `asyncio.ensure_future`; a loop's `create_task`, `call_later`, `call_at`, `run_in_executor`; `threading.Thread`, `threading.Timer`; an executor's `submit`; `asyncio.gather` of two or more awaitables without `return_exceptions=True` | made by a task group bound in an enclosing `async with`; awaited at once; ended (cancelled, joined, awaited, waited for whole) in the `finally` of a `try` around it, or after it with nothing that can raise before the end; kept on `self` in a class with a method that reads it and ends it, or in another object's container that some function ends; returned to callers in the tree that own it, or out of the tree |
| TypeScript | `setTimeout(`, `setInterval(` (bare, or on `window`, `globalThis`, `self`) | its handle is kept and the file clears that handle (directly, or through a map it is set in and read back from); it resolves a `new Promise`; it is what a function returns |
| Swift | `Task {`, `Task(…) {`, `Task.detached {`, `Task.detached(…) {` | `await Task { … }.value`; its handle is kept and the file cancels it or reads its `value`/`result`; the handle is returned |

A **hop** is one step on the loop's next turn, and counts as owned: Python's `call_soon` and `call_soon_threadsafe`,
TypeScript's `setTimeout(…, 0)`, and a Swift task whose body awaits nothing (`Task { @MainActor in self.render() }`
from a callback). Each is the language's way to hand one step to the right thread, and nothing in it can outlive
anything.

`makes(f)` is every place a Python file makes an object of a class that **holds work** (keeps a start on `self`, or
keeps such an object on `self`) and has a **whole end**: a method taking nothing but the object that ends everything
it holds, found as a method that loops over what it holds and reaches, through its own calls, a method that ends one
piece. `ended(m)`: used as a context manager; its whole end called on it on every path; kept on `self` in a class with
a method that calls the whole end on it; or returned to callers that do one of those.

A worked example, the Python case of the tests (`tests/test_unowned_work.py`, `LOOSE_PYTHON`), counted by hand:

| Function | Start | Owned? | Counted |
|---|---|---|---|
| `serve` | `taken = create_task(…)` | the `finally` cancels `gone` only, and `asyncio.wait(…, FIRST_COMPLETED)` ends nothing | 1 |
| `serve` | `gone = create_task(…)` | cancelled in the `finally` | 0 |
| `both` | `gather(a(), b())` | a failure in one leaves the other running | 1 |
| `fire` | `create_task(work())` | no handle | 1 |
| `watch` | `threading.Thread(…).start()` | no handle | 1 |
| `Keeper.start` | kept in a set it is discarded from | nothing ends the set | 1 |
| `Worker.start` | returned to `running` | `running` cancels it after a `yield`, which can raise | 1 |
| | | **total** | **6** |

The rewrite of each by the advice (`OWNED_PYTHON`) counts 0. The makers case (`NODE`, `WORLD_BEFORE`) counts 1, at
`World.node`, which makes a `Node` holding timers and hands it to nothing that ends it; `WORLD_AFTER` keeps it and
ends it before making the next, and counts 0.

What is not counted: tests and their helpers (the package's default reading); a start only named or declared; a
server (`asyncio.start_server`, an HTTP server object) or a child process; a subclass of `Thread`; Swift's `Timer`,
`DispatchQueue.asyncAfter` and notification observers; TypeScript's `requestAnimationFrame` and event listeners.

## Why it is counted

The anti-pattern is **unstructured concurrency**: a start whose lifetime is bound to nothing. Smith named it after
the `go` statement and argued for the alternative, a block that holds every task started in it, so that a nursery
"doesn't exit until all the tasks inside it have exited" [1]. The consequence he draws is the one the fault showed:
when a function can start work that outlives it, the caller cannot tell from the call whether anything is still
running, and an object that is replaced cannot be known to have stopped. Python's `TaskGroup` [2] and Swift's task
groups [3] are that block in the two languages; Swift's book names the other kind directly: an unstructured task
"doesn't have a parent task" [3].

The second number exists because the fault that prompted it was not at a start. The timers were owned by the object
that started them (its methods cancelled each one); the object itself was made, used, and replaced without its end
being called. A start-only count reads that tree as clean, and it did (below).

## The work that argues the other way

The Python documentation itself recommends a pattern this metric counts: keep a task in a set, and let a done
callback discard it. "For reliable “fire-and-forget” background tasks, gather them in a collection" [2]. Its concern
is different and real: the loop keeps only a weak reference to a task, so a task nobody references may be collected
before it finishes. The set fixes that, and only that: nothing in it ends the tasks when their owner is replaced.
Both sides agree that a task must be referenced; they differ on whether being referenced is being owned. This metric
counts the pattern, and names it under `not_a_fix`.

Swift's book offers unstructured tasks as a deliberate tool, not a mistake: they leave the program complete
flexibility in how it manages them, and leave the programmer wholly responsible for their correctness [3]. It gives
no rule for when to choose one over a group. In the user-interface code read here (a button's action, a delegate's
callback), most such tasks do one short thing and end, and the count of them is large (below); that is this
research's reading of one repository, not the book's claim. The metric still counts them; it says what they are, and
the hand reading below says how few do harm.

## What has been measured

Luo, Hariri, Eloussi and Marinov classified 161 fixes of flaky tests in 51 open-source projects; the largest
category, Async Wait, was 74 of them (45%): a test that "does not properly wait for the result of the call" [4].
That is the same fault seen from a test: work still running when its caller has moved on. Fowler lists resource
leaks among the causes of non-deterministic tests, a resource being "any resource that the application has to manage
by acquiring and releasing" [5]; a running task is one. No published measurement of a count of unowned starts was
found.

Measured here, on a private application repository (Python, TypeScript, Swift) and on public libraries:

| Tree | Read | Starts | Counted (spawns) | Counted (makers) |
|---|---|---|---|---|
| the application repository, Python | 407 files | 20 | 13 | 0 |
| the application repository, TypeScript | | 55 | 2 | |
| the application repository, Swift | | 76 | 37 | |
| this repository | | 0 | 0 | 0 |
| uvicorn 0.39.0 | | 14 | 2 | 0 |
| websockets 15.0.1 | | 18 | 4 | 0 |
| psycopg 3.2.13 | | 4 | 1 | 0 |
| anyio 4.14.2 | | 18 | 0 | 0 |
| starlette 1.6.0 | | 4 | 0 | 0 |
| CPython 3.11.18: `asyncio`, `concurrent`, `multiprocessing`, `socketserver`, `threading`, `sched`, `logging/handlers`, `http/server` | | 86 | 10 | 0 |
| pip's vendored libraries (pip 25, `pip/_vendor`) | | 2 | 2 | 0 |

The replay of the fault that prompted it: on the application repository's commit before its fix, `makers` counts
1, the place a service's object was made and handed back to callers that never ended it; on the fix's commit it
counts 0. `spawns` counts the same before and after: it does not see that fault, which is why `makers` exists.

## What other tools count

- **ruff, RUF006 `asyncio-dangling-task`** [6] reports `asyncio.create_task` and `asyncio.ensure_future` calls that
  "do not store a reference to the returned result". It is the weak-reference concern of [2]: a task kept in a
  variable, an attribute or a set passes, ended or not (the page says nothing of awaiting or cancelling). Of the 13 Python starts counted on the application
  repository, it would report the ones with no handle at all, and none of those kept on `self`.
- **typescript-eslint, `no-floating-promises`** [7] reports a promise that is not awaited, returned, handled or
  voided; it "requires type information to run". It says nothing of timers, and a `void`ed promise passes.
- **Swift.** No linter was found that counts unstructured tasks; the compiler's strict concurrency checking is about
  data races, not lifetimes.

None counts the second number, and none reads all three languages, which is why neither is used instead.

## How it is read in each language

- **Python**, by its own syntax tree (`ast`). A start is a `Call` whose callee is one of the spellings above; a task
  group is the name an `async with` (or `with`) binds; ownership is read from the statements after the start in
  their running order (a `try`'s body, `else` and `finally` entered in turn), the methods of the class the handle is
  kept in, and the functions of the tree that call the one that returns it. A function of the tree that ends what it
  is handed (psycopg's `agather`) counts as an end. The language reference calls a task group's block an asynchronous
  context manager, and a start's handle a `Task`, a `TimerHandle`, a `Future` or a `Thread`.
- **TypeScript**, by its tokens (`TypeScriptLexer`, the package's TypeScript reader). A start is the name
  `setTimeout` or `setInterval` before `(`; its handle is the name assigned from it, or the map it is `set` into;
  an end is `clearTimeout`/`clearInterval` with that name in its brackets. The HTML standard calls these timers.
- **Swift**, by the same tokens (Swift's lexical grammar shares what is read here). A start is the name `Task` (or
  `Task.detached`), its optional argument list, and a `{`: the closure the book calls an unstructured task [3]. An
  end is `<handle>.cancel()`, `<handle>.value` or `<handle>.result`.

## How it will be proven

- **It counts what it says.** The table above, and its TypeScript and Swift cases, each with its count worked by
  hand, are `tests/test_unowned_work.py`; the reader gives each.
- **The anti-pattern raises it, the advice lowers it.** Each bad case beside its rewrite: Python 6 against 0,
  TypeScript 2 against 0, Swift 2 against 0, and the makers case 1 against 0. The real shapes that prompted it are
  among them: a feed's server that ends one of its two tasks (`serve`), and the object made and handed to nothing
  that ends it (`World.node`). Owning one start lowers the count by exactly one (a test).
- **It cannot be lowered by its `not_a_fix`.** A set with a discard callback, a cancel on the normal path alone, and
  an `asyncio.wait` that returns at the first done are each tried, and each is still counted; in TypeScript a kept
  handle never cleared, and in Swift a kept task never cancelled, are counted.
- **Its parts add up.** The total is the sum of the files, and of the named sites (a test).
- **It finds the anti-pattern in real code.** Read by hand, below. The number is held to two readings: is it the
  anti-pattern by the definition (nothing owns it), and does it do harm (it can run on beside its replacement, or
  past a failure).

| Tree | Read by hand | The anti-pattern | Doing harm |
|---|---|---|---|
| the application repository, Python | all 13 | 13 | 6, of which 2 proven by a test that runs the code |
| the application repository, TypeScript | both | 2 | 0 (a retry timer after unmount; a timer removing listeners) |
| the application repository, Swift | 10 of 37, every fourth | 10 | 0 (button actions and one-shot refreshes) |
| uvicorn | both | 2 (a lifespan task; a daemon ping thread) | 0 |
| websockets | all 4 | 4 (two close tasks; a keepalive thread; per-connection threads its own comment says it cannot track) | 0 known |
| psycopg | the one | 1 (`agather`'s gather) | 0 |
| CPython | all 10 | 5 | 0 known |
| pip's vendored libraries | both | 2 (distlib's reader threads, joined after a `wait` that can raise, with no `finally`) | 0 |

**These figures were tuned on the same trees, and the held-out figure is lower.** Before any change made on
reading them, the first run over websockets and psycopg counted 10 starts, of which 5 were the anti-pattern; the
first run over CPython counted 15, of which 5 were. The five false flags of the first came from three readings,
fixed: an end through a function of the tree (`agather(self._worker)`), a wait guarded by the list being non-empty
(`if tasks: await asyncio.wait(tasks)`), and an end through another object's attribute
(`asyncio.wait([ws.handler_task for ws in …])`). Of CPython's, two readings were fixed (a handle kept on `self` and
also returned counts as kept; a start returned to no caller in the tree is handed out of it), and five remain
false: `run_until_complete` is not read as an end, a task owned through a closure's list is not seen, `len(fs)` is
taken as able to raise, a thread joined through `Finalize`, and a start returned twice over. pip's vendored code
was read once, after the fixes, with none made on it: 2 of 2, too few to prove anything.

So the bar of seven in ten is met by definition on this repository's runs as tuned, and was not met held out
(10 of 25 before tuning). The proof step should run the built part on a repository it has not been tuned on, with
at least ten starts counted, and read them, before the number is trusted.

The `better`, `advice` and `not_a_fix` it will carry:

- `better`: `lower`.
- `advice` (`spawns`): give each start one owner that ends it on every path: a task group for work inside one
  function; for work that outlives the call, an object whose end cancels or awaits what it started, called in a
  `finally` or by its own owner's end.
- `not_a_fix` (`spawns`): keeping the handle where nothing ends it (a set it is discarded from, an attribute
  nothing cancels), a done-callback that only logs, an `asyncio.wait` that returns at the first done, or a cancel on
  the normal path alone.
- `advice` (`makers`): end what you make: use it as a context manager, call its whole end in a `finally`, or keep it
  where your own end calls its end before anything replaces it.
- `not_a_fix` (`makers`): keeping it in a dictionary or attribute that nothing ends, or ending it on the normal path
  alone.

## Limits

- **A thread is never stopped by cancelling the task that waits for it.** `asyncio.to_thread` and an awaited
  `run_in_executor` count as owned, and the thread runs on after the await is cancelled. Not counted.
- **A cancel without an await** counts as an end, though the task may still be running when its owner returns.
- **Servers, child processes and `Thread` subclasses** start work and are not counted (rich's `_RefreshThread` was
  seen, and missed).
- **A class ended only piece by piece** (it has a method that ends one start, none that ends all) is not judged by
  `makers`, and its start is owned for `spawns`.
- **An object handed into another call** counts as owned by what it is handed to, which is not read.
- **Callers are found by name** (a name borne by one function, or a receiver whose class a parameter's annotation
  names), one level deep; a start returned twice over is judged at the first caller only.
- **An end through another object's attribute** is matched by the attribute's name alone: a `.tasks` ended anywhere
  in the tree owns every `.tasks`.
- **Any call is taken as able to raise**, so a start followed by `len(xs)` before its `try` is counted.
- **TypeScript and Swift read a file, not a path**: a handle cleared or cancelled anywhere in the file is owned,
  whether or not that line runs when its owner goes. A hop is judged by its delay (`0`) or by its body having no
  `await`, not by what it does.
- **A dodge it cannot stop**: wrapping a start in a function of the tree whose body cancels its argument on one
  branch makes it a wrapper, and every start handed to it owned.

## Could not verify

- No published measurement of a count of unowned starts, nor of the cost of unstructured tasks in user-interface
  code, was found; none is claimed.
- No data set of people reading code that bears on this number was found; no link to understanding is claimed.
- Swift's WWDC sessions on structured concurrency were not read; nothing is cited from them.

## Sources

1. N. J. Smith, "Notes on structured concurrency, or: Go statement considered harmful", 2018. Read at
   https://vorpus.org/blog/notes-on-structured-concurrency-or-go-statement-considered-harmful/.
2. Python 3.11 documentation, "Coroutines and Tasks" (`create_task`, `TaskGroup`, `gather`). Read at
   https://docs.python.org/3.11/library/asyncio-task.html.
3. The Swift Programming Language, "Concurrency". Read in its source,
   https://raw.githubusercontent.com/swiftlang/swift-book/main/TSPL.docc/LanguageGuide/Concurrency.md (the rendered
   page at docs.swift.org draws its text with a script and could not be read).
4. Q. Luo, F. Hariri, L. Eloussi and D. Marinov, "An Empirical Analysis of Flaky Tests", FSE 2014, Table 2 and
   §3.1.1. Read in the authors' PDF, http://mir.cs.illinois.edu/lamyaa/publications/fse14.pdf.
5. M. Fowler, "Eradicating Non-Determinism in Tests", 2011. Read at
   https://martinfowler.com/articles/nonDeterminism.html.
6. ruff, rule RUF006 `asyncio-dangling-task`. Read at https://docs.astral.sh/ruff/rules/asyncio-dangling-task/.
7. typescript-eslint, rule `no-floating-promises`. Read at https://typescript-eslint.io/rules/no-floating-promises/.
