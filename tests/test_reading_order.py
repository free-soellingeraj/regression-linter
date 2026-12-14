"""The reading order part, proven as `CLAUDE.md` asks of a new metric, in Python, TypeScript and Swift: a made-up
shop's desk. Each case's count is worked by hand in `research/reading_order.md` before it is held here.

  1. It counts what it says: the three closed cases and a small case for each rule of the count.
  2. The anti-pattern raises it, and the advice lowers it: each closed case beside the same code rewritten.
  3. It cannot be lowered by what it names as no fix; a dodge it cannot stop is held as one, by name.
  4. Its parts add up: each file's share and each language's sum to the whole.
  5. It finds the anti-pattern in real code: it is run over this repository's own.
"""
from __future__ import annotations

import pathlib
import subprocess

import pytest

from regression_linter.data import build
from regression_linter.metrics import (CODE_CLONES, DECLARATION_USAGE_DISTANCE, DECLARATIONS_BEFORE_EARLY_EXIT,
                                       NOT_JUDGED, Better)
from regression_linter.quality.area import Tree
from regression_linter.quality.reading_order import COPIED, DISTANCE, LATE, READERS, Number, Order
from regression_linter.readers.languages import Language

#: This repository's root: the real code the part is run over.
PROJECT = pathlib.Path(__file__).resolve().parents[1]
#: Each language's file, by the name a case's file is given.
SUFFIX = {Language.PYTHON: "py", Language.TYPESCRIPT: "ts", Language.SWIFT: "swift"}
#: A count: first-use distance, work before an exit, repeated exits, functions, statements, exits.
Count = tuple[int, int, int, int, int, int]

#: Case 1, the function that prompted the metric, under made-up names, statement for statement: seven statements,
#: no exit; `unheld` 1, `taken` 0, `fields` 1, `unasked` 1, `ungiven` 2, `sent` 0, `answered` 0.
ANSWERED = {
    Language.PYTHON: '''class Desk:
    async def answered(self, clerk, order, asked, slip):
        unheld = frozenset(Shelf) - clerk.badge.shelves
        taken, fields = SHELF_ARGUMENTS.get(order.kind, {}), SHELF_FIELDS.get(order.kind, {})
        unasked = [path for shelf in unheld for path in taken.get(shelf, ())]
        ungiven = [path for shelf in unheld for path in fields.get(shelf, ())]
        sent = self.withheld(asked, unasked)
        answered = await order.answer(clerk, sent, slip, self.kit)
        return self.withheld(answered, ungiven)
''',
    Language.TYPESCRIPT: '''class Desk {
  async answered(clerk: Clerk, order: Order, asked: Asked, slip: Slip): Promise<Answer> {
    const unheld = difference(SHELVES, clerk.badge.shelves);
    const [taken, fields] = [SHELF_ARGUMENTS.get(order.kind) ?? {}, SHELF_FIELDS.get(order.kind) ?? {}];
    const unasked = [...unheld].flatMap((shelf) => taken[shelf] ?? []);
    const ungiven = [...unheld].flatMap((shelf) => fields[shelf] ?? []);
    const sent = this.withheld(asked, unasked);
    const answered = await order.answer(clerk, sent, slip, this.kit);
    return this.withheld(answered, ungiven);
  }
}
''',
    Language.SWIFT: '''struct Desk {
    func answered(clerk: Clerk, order: Order, asked: Asked, slip: Slip) async -> Answer {
        let unheld = Shelf.all.subtracting(clerk.badge.shelves)
        let (taken, fields) = (shelfArguments[order.kind] ?? [:], shelfFields[order.kind] ?? [:])
        let unasked = taken.paths(of: unheld)
        let ungiven = fields.paths(of: unheld)
        let sent = withheld(asked, unasked)
        let answered = await order.answer(clerk, sent, slip, kit)
        return withheld(answered, ungiven)
    }
}
''',
}
#: Case 1 as its advice rewrites it: the two checks first, and each value read by the next statement.
ANSWERED_GUARD_FIRST = {
    Language.PYTHON: '''class Desk:
    async def answered(self, clerk, order, asked, slip):
        withheld = WITHHELD.get(order.kind)
        if withheld is None:
            return await order.answer(clerk, asked, slip, self.kit)
        unheld = withheld.shelves() - clerk.badge.shelves
        if not unheld:
            return await order.answer(clerk, asked, slip, self.kit)
        sent = self.withheld(asked, withheld.arguments(unheld))
        answered = await order.answer(clerk, sent, slip, self.kit)
        return self.withheld(answered, withheld.fields(unheld))
''',
    Language.TYPESCRIPT: '''class Desk {
  async answered(clerk: Clerk, order: Order, asked: Asked, slip: Slip): Promise<Answer> {
    const withheld = WITHHELD.get(order.kind);
    if (withheld === undefined) {
      return await order.answer(clerk, asked, slip, this.kit);
    }
    const unheld = difference(withheld.shelves(), clerk.badge.shelves);
    if (unheld.size === 0) {
      return await order.answer(clerk, asked, slip, this.kit);
    }
    const sent = this.withheld(asked, withheld.arguments(unheld));
    const answered = await order.answer(clerk, sent, slip, this.kit);
    return this.withheld(answered, withheld.fields(unheld));
  }
}
''',
    Language.SWIFT: '''struct Desk {
    func answered(clerk: Clerk, order: Order, asked: Asked, slip: Slip) async -> Answer {
        guard let withheld = withheldByKind[order.kind] else {
            return await order.answer(clerk, asked, slip, kit)
        }
        let unheld = withheld.shelves.subtracting(clerk.badge.shelves)
        guard !unheld.isEmpty else {
            return await order.answer(clerk, asked, slip, kit)
        }
        let sent = withheld(asked, withheld.arguments(unheld))
        let answered = await order.answer(clerk, sent, slip, kit)
        return withheld(answered, withheld.fields(unheld))
    }
}
''',
}
#: Case 2, work before the check: `text` 3 and late, `stamp` 2 and late.
NOTIFY = {
    Language.PYTHON: '''def notify(user, message):
    text = render(message)
    stamp = now()
    if user is None:
        return
    send(user, text, stamp)
''',
    Language.TYPESCRIPT: '''function notify(user: User | null, message: Message): void {
  const text = render(message);
  const stamp = now();
  if (user === null) {
    return;
  }
  send(user, text, stamp);
}
''',
    Language.SWIFT: '''func notify(user: User?, message: Message) {
    let text = render(message)
    let stamp = now()
    guard let user else { return }
    send(user, text, stamp)
}
''',
}
#: Case 2 with the check first: `text` 1, `stamp` 0, and nothing above the exit.
NOTIFY_CHECK_FIRST = {
    Language.PYTHON: '''def notify(user, message):
    if user is None:
        return
    text = render(message)
    stamp = now()
    send(user, text, stamp)
''',
    Language.TYPESCRIPT: '''function notify(user: User | null, message: Message): void {
  if (user === null) {
    return;
  }
  const text = render(message);
  const stamp = now();
  send(user, text, stamp);
}
''',
    Language.SWIFT: '''func notify(user: User?, message: Message) {
    guard let user else { return }
    let text = render(message)
    let stamp = now()
    send(user, text, stamp)
}
''',
}
#: Case 3: one check, written in three handlers.
HANDLERS = {
    Language.PYTHON: '''def parcels(session):
    if session.user is None:
        raise NotSignedIn()
    return session.user.parcels


def orders(session):
    if session.user is None:
        raise NotSignedIn()
    return session.user.orders


def returns(session):
    if session.user is None:
        raise NotSignedIn()
    return session.user.returns
''',
    Language.TYPESCRIPT: '''function parcels(session: Session): Parcel[] {
  if (session.user === null) {
    throw new NotSignedIn();
  }
  return session.user.parcels;
}

function orders(session: Session): Order[] {
  if (session.user === null) {
    throw new NotSignedIn();
  }
  return session.user.orders;
}

function returns(session: Session): Return[] {
  if (session.user === null) {
    throw new NotSignedIn();
  }
  return session.user.returns;
}
''',
    Language.SWIFT: '''func parcels(session: Session) throws -> [Parcel] {
    guard session.user != nil else {
        throw NotSignedIn()
    }
    return session.user.parcels
}

func orders(session: Session) throws -> [Order] {
    guard session.user != nil else {
        throw NotSignedIn()
    }
    return session.user.orders
}

func returns(session: Session) throws -> [Return] {
    guard session.user != nil else {
        throw NotSignedIn()
    }
    return session.user.returns
}
''',
}
#: Case 3 with the check written once, and each handler calling it.
HANDLERS_ONE_CHECK = {
    Language.PYTHON: '''def require_user(session):
    if session.user is None:
        raise NotSignedIn()


def parcels(session):
    require_user(session)
    return session.user.parcels


def orders(session):
    require_user(session)
    return session.user.orders


def returns(session):
    require_user(session)
    return session.user.returns
''',
    Language.TYPESCRIPT: '''function requireUser(session: Session): void {
  if (session.user === null) {
    throw new NotSignedIn();
  }
}

function parcels(session: Session): Parcel[] {
  requireUser(session);
  return session.user.parcels;
}

function orders(session: Session): Order[] {
  requireUser(session);
  return session.user.orders;
}

function returns(session: Session): Return[] {
  requireUser(session);
  return session.user.returns;
}
''',
    Language.SWIFT: '''func requireUser(_ session: Session) throws {
    guard session.user != nil else {
        throw NotSignedIn()
    }
}

func parcels(session: Session) throws -> [Parcel] {
    try requireUser(session)
    return session.user.parcels
}

func orders(session: Session) throws -> [Order] {
    try requireUser(session)
    return session.user.orders
}

func returns(session: Session) throws -> [Return] {
    try requireUser(session)
    return session.user.returns
}
''',
}
#: Case 3 with the second copy written on one line: the statements are the same, and so is the count.
HANDLERS_ONE_LINE = {
    Language.PYTHON: HANDLERS[Language.PYTHON].replace(
        "def orders(session):\n    if session.user is None:\n        raise NotSignedIn()",
        "def orders(session):\n    if session.user is None: raise NotSignedIn()"),
    Language.TYPESCRIPT: HANDLERS[Language.TYPESCRIPT].replace(
        "function orders(session: Session): Order[] {\n  if (session.user === null) {\n    throw new NotSignedIn();\n"
        "  }", "function orders(session: Session): Order[] {\n  if (session.user === null) throw new NotSignedIn()"),
    Language.SWIFT: HANDLERS[Language.SWIFT].replace(
        "func orders(session: Session) throws -> [Order] {\n    guard session.user != nil else {\n"
        "        throw NotSignedIn()\n    }",
        "func orders(session: Session) throws -> [Order] {\n    guard session.user != nil else { throw NotSignedIn(); }"),
}
#: Case 3 with the second copy reworded: its text differs, so it is no copy any more. The number cannot stop it.
HANDLERS_REWORDED = {
    Language.PYTHON: HANDLERS[Language.PYTHON].replace(
        "def orders(session):\n    if session.user is None:", "def orders(session):\n    if None is session.user:"),
    Language.TYPESCRIPT: HANDLERS[Language.TYPESCRIPT].replace(
        "function orders(session: Session): Order[] {\n  if (session.user === null) {",
        "function orders(session: Session): Order[] {\n  if (null === session.user) {"),
    Language.SWIFT: HANDLERS[Language.SWIFT].replace(
        "func orders(session: Session) throws -> [Order] {\n    guard session.user != nil else {",
        "func orders(session: Session) throws -> [Order] {\n    guard nil != session.user else {"),
}
#: A name set twice: the first value is never read, `stamp` is 1, and the second `price` is 1.
SET_TWICE = {
    Language.PYTHON: '''def priced(order):
    price = listed(order)
    stamp = now()
    price = discounted(order)
    log(stamp)
    return price
''',
    Language.TYPESCRIPT: '''function priced(order: Order): number {
  let price = listed(order);
  const stamp = now();
  price = discounted(order);
  log(stamp);
  return price;
}
''',
    Language.SWIFT: '''func priced(order: Order) -> Int {
    var price = listed(order)
    let stamp = now()
    price = discounted(order)
    log(stamp)
    return price
}
''',
}
#: A name set and never read is not counted; and a declaration with no value sets nothing.
NEVER_READ = {
    Language.PYTHON: '''def packed(order):
    label = printed(order)
    grams: int
    weigh(order)
    return order
''',
    Language.TYPESCRIPT: '''function packed(order: Order): Order {
  const label = printed(order);
  let grams: number;
  weigh(order);
  return order;
}
''',
    Language.SWIFT: '''func packed(order: Order) -> Order {
    let label = printed(order)
    var grams: Int
    weigh(order)
    return order
}
''',
}
#: A function declared inside another is a function of its own: `depot` is 1 in the outer, `km` 1 in the inner.
NESTED = {
    Language.PYTHON: '''def routed(order):
    depot = nearest(order)
    def by_distance(stop):
        km = distance(stop)
        check(stop)
        return km
    stops = sorted(order.stops, key=by_distance)
    return plan(depot, stops)
''',
    Language.TYPESCRIPT: '''function routed(order: Order): Plan {
  const depot = nearest(order);
  function byDistance(stop: Stop): number {
    const km = distance(stop);
    check(stop);
    return km;
  }
  const stops = sorted(order.stops, byDistance);
  return plan(depot, stops);
}
''',
    Language.SWIFT: '''func routed(order: Order) -> Plan {
    let depot = nearest(order)
    func byDistance(_ stop: Stop) -> Double {
        let km = distance(stop)
        check(stop)
        return km
    }
    let stops = sorted(order.stops, by: byDistance)
    return plan(depot, stops)
}
''',
}
#: A loop: its target is set where its header is (`parcel` 1); a value read first inside a loop that begins after
#: it is counted at the loop (`kept` 1, the one statement between it and the loop); and a value the loop sets for
#: the code after it is counted from the loop's end (`last` 1).
LOOPED = {
    Language.PYTHON: '''def weighed(parcels, scale):
    kept = []
    scale.zero()
    for parcel in parcels:
        scale.settle()
        kept.append(scale.weigh(parcel))
        last = parcel
    scale.rest()
    return kept, last
''',
    Language.TYPESCRIPT: '''function weighed(parcels: Parcel[], scale: Scale): Weighed {
  const kept = [];
  scale.zero();
  for (const parcel of parcels) {
    scale.settle();
    kept.push(scale.weigh(parcel));
    last = parcel;
  }
  scale.rest();
  return [kept, last];
}
''',
    Language.SWIFT: '''func weighed(parcels: [Parcel], scale: Scale) -> Weighed {
    var kept = [Int]()
    scale.zero()
    for parcel in parcels {
        scale.settle()
        kept.append(scale.weigh(parcel))
        last = parcel
    }
    scale.rest()
    return (kept, last)
}
''',
}
#: A clause that binds a name is no statement: `problem` is 1, the one statement between the clause and its read.
CAUGHT = {
    Language.PYTHON: '''def sent(parcel):
    try:
        post(parcel)
    except Lost as problem:
        count()
        note(problem)
''',
    Language.TYPESCRIPT: '''function sent(parcel: Parcel): void {
  try {
    post(parcel);
  } catch (problem) {
    count();
    note(problem);
  }
}
''',
    Language.SWIFT: '''func sent(parcel: Parcel) {
    do {
        try post(parcel)
    } catch let problem {
        count()
        note(problem)
    }
}
''',
}
#: A narrowing alone, written ten times: ten early exits, and no copy.
NARROWINGS = {
    Language.PYTHON: "".join(f"def step_{at}(parcel):\n    if parcel is None:\n        return\n    send(parcel)\n\n\n"
                             for at in range(10)),
    Language.TYPESCRIPT: "".join(f"function step{at}(parcel: Parcel | null): void {{\n  if (parcel === null) return;\n"
                                 f"  send(parcel);\n}}\n\n" for at in range(10)),
    Language.SWIFT: "".join(f"func step{at}(parcel: Parcel?) {{\n    guard let parcel else {{ return }}\n"
                            f"    send(parcel)\n}}\n\n" for at in range(10)),
}
#: Two checks alike but for one name: two texts, so no copy.
ALIKE = {
    Language.PYTHON: '''def open_order(order):
    if order.owner is None:
        raise NotOwned()
    return order.owner


def open_parcel(parcel):
    if parcel.owner is None:
        raise NotOwned()
    return parcel.owner
''',
    Language.TYPESCRIPT: '''function openOrder(order: Order): Owner {
  if (order.owner === null) throw new NotOwned();
  return order.owner;
}

function openParcel(parcel: Parcel): Owner {
  if (parcel.owner === null) throw new NotOwned();
  return parcel.owner;
}
''',
    Language.SWIFT: '''func openOrder(order: Order) throws -> Owner {
    guard order.owner != nil else { throw NotOwned() }
    return order.owner
}

func openParcel(parcel: Parcel) throws -> Owner {
    guard parcel.owner != nil else { throw NotOwned() }
    return parcel.owner
}
''',
}
#: Each small case's count, by hand: distance, late, copies, functions, statements, exits.
COUNTS: dict[str, tuple[dict[Language, str], Count]] = {
    "case 1, the function that prompted it": (ANSWERED, (5, 0, 0, 1, 7, 0)),
    "case 2, work before the check": (NOTIFY, (5, 2, 0, 1, 5, 1)),
    "case 3, one check in three places": (HANDLERS, (0, 0, 2, 3, 9, 3)),
    "a name set twice": (SET_TWICE, (2, 0, 0, 1, 5, 0)),
    "a name set and never read": (NEVER_READ, (0, 0, 0, 1, 4, 0)),
    "a nested function": (NESTED, (2, 0, 0, 2, 6, 0)),
    "a loop": (LOOPED, (3, 0, 0, 1, 8, 0)),
    "a clause that binds a name": (CAUGHT, (1, 0, 0, 1, 4, 0)),
    "a narrowing alone, ten times": (NARROWINGS, (0, 0, 0, 10, 30, 10)),
    "two checks alike but for one name": (ALIKE, (0, 0, 0, 2, 6, 2)),
}
#: Each closed case beside its rewrite, with the rewrite's count. Swift's first rewrite is a statement shorter: its
#: `guard let` binds what the other two set on a line of their own.
CLOSED = {
    "case 1": (ANSWERED, ANSWERED_GUARD_FIRST, {Language.PYTHON: (0, 0, 0, 1, 9, 2),
                                                Language.TYPESCRIPT: (0, 0, 0, 1, 9, 2),
                                                Language.SWIFT: (0, 0, 0, 1, 8, 2)}),
    "case 2": (NOTIFY, NOTIFY_CHECK_FIRST, dict.fromkeys(Language, (1, 0, 0, 1, 5, 1))),
    "case 3": (HANDLERS, HANDLERS_ONE_CHECK, dict.fromkeys(Language, (0, 0, 0, 4, 8, 1))),
}


def repository(root: pathlib.Path, files: dict[str, str]) -> pathlib.Path:
    """A made-up repository holding some files."""
    for path, body in files.items():
        (root / path).parent.mkdir(parents=True, exist_ok=True)
        (root / path).write_text(body, encoding="utf-8")
    subprocess.run(["git", "init", "-q", str(root)], check=True)
    subprocess.run(["git", "-C", str(root), "add", "-A"], check=True)
    return root


def totals(root: pathlib.Path, part: str = "reading_order") -> dict[str, int | float]:
    return {each.name: each.total for each in build(root, part).metrics}


def counted(tmp_path: pathlib.Path, language: Language, text: str) -> Count:
    """One file's count in one language: the whole's, which is that language's alone."""
    found = totals(repository(tmp_path / f"shop-{len(list(tmp_path.iterdir()))}", {f"shop/desk.{SUFFIX[language]}": text}))
    whole = tuple(int(found[f"reading_order.{number}"]) for number in Number)
    assert whole == tuple(int(found[f"reading_order.{language}.{number}"]) for number in Number)
    return whole  # type: ignore[return-value]


@pytest.mark.parametrize("language", list(Language))
@pytest.mark.parametrize("case", list(COUNTS))
def test_proof_1_it_counts_what_it_says(tmp_path: pathlib.Path, case: str, language: Language) -> None:
    texts, by_hand = COUNTS[case]
    assert counted(tmp_path, language, texts[language]) == by_hand


def test_proof_1_a_guard_let_is_the_checks_own_and_a_single_statement_if_is_an_exit(tmp_path: pathlib.Path) -> None:
    """Swift: what a `guard` binds is not counted, however far its first read. TypeScript: an `if` with one
    statement and no braces is an early exit, and `stamp`, set above it, is 2 and late."""
    guarded = ("func shipped(order: Order?) -> Label? {\n    guard let order else { return nil }\n    count()\n"
               "    return printed(order)\n}\n")
    assert counted(tmp_path, Language.SWIFT, guarded) == (0, 0, 0, 1, 4, 1)
    single = ("function shipped(order: Order | null): Label | null {\n  const stamp = now();\n"
              "  if (order === null) return null;\n  return printed(order, stamp);\n}\n")
    assert counted(tmp_path, Language.TYPESCRIPT, single) == (2, 1, 0, 1, 4, 1)


@pytest.mark.parametrize("language", list(Language))
@pytest.mark.parametrize("case", list(CLOSED))
def test_proof_2_the_anti_pattern_raises_it_and_the_advice_lowers_it(tmp_path: pathlib.Path, case: str,
                                                                    language: Language) -> None:
    bad, rewritten, by_hand = CLOSED[case]
    before, after = counted(tmp_path, language, bad[language]), counted(tmp_path, language, rewritten[language])
    assert after == by_hand[language]
    # Every bad case is flagged: a judged number of it is over none, and over its rewrite's.
    flagged = [number for number in range(3) if before[number] > after[number]]
    assert flagged and sum(before[:3]) > sum(after[:3]) and all(b >= a for b, a in zip(before[:3], after[:3]))


#: Case 2 with each value mentioned on the line after it is set, by a statement that only mentions it.
MENTIONED = {
    Language.PYTHON: NOTIFY[Language.PYTHON].replace("    stamp = now()\n", "    text\n    stamp = now()\n    _ = stamp\n"),
    Language.TYPESCRIPT: NOTIFY[Language.TYPESCRIPT].replace(
        "  const stamp = now();\n", "  void text;\n  const stamp = now();\n  stamp;\n"),
    Language.SWIFT: NOTIFY[Language.SWIFT].replace(
        "    let stamp = now()\n", "    _ = text\n    let stamp = now()\n    _ = stamp\n"),
}
#: Case 2 with both values written inside the call that reads them.
INLINED = {
    Language.PYTHON: "def notify(user, message):\n    if user is None:\n        return\n"
                     "    send(user, render(message), now())\n",
    Language.TYPESCRIPT: "function notify(user: User | null, message: Message): void {\n  if (user === null) {\n"
                         "    return;\n  }\n  send(user, render(message), now());\n}\n",
    Language.SWIFT: "func notify(user: User?, message: Message) {\n    guard let user else { return }\n"
                    "    send(user, render(message), now())\n}\n",
}
#: Case 2 with the exit's condition folded into each value, the exit left where it was.
FOLDED = {
    Language.PYTHON: NOTIFY[Language.PYTHON].replace("render(message)", "render(message) if user else None").replace(
        "now()", "now() if user else None"),
    Language.TYPESCRIPT: NOTIFY[Language.TYPESCRIPT].replace("render(message)", "user ? render(message) : null").replace(
        "now()", "user ? now() : null"),
    Language.SWIFT: NOTIFY[Language.SWIFT].replace("render(message)", "user != nil ? render(message) : nil").replace(
        "now()", "user != nil ? now() : nil"),
}


@pytest.mark.parametrize("language", list(Language))
def test_proof_3_a_statement_that_only_mentions_a_name_lowers_neither_number(tmp_path: pathlib.Path,
                                                                            language: Language) -> None:
    """`text`, `_ = text`, `void text`: no read, so each value's first read stays where it was, two statements
    further off."""
    assert counted(tmp_path, language, NOTIFY[language])[:2] == (5, 2)
    assert counted(tmp_path, language, MENTIONED[language])[:2] == (8, 2)


@pytest.mark.parametrize("language", list(Language))
def test_proof_3_folding_the_exits_condition_into_the_value_does_not_lower_work_before_exit(
        tmp_path: pathlib.Path, language: Language) -> None:
    assert counted(tmp_path, language, FOLDED[language])[:2] == (5, 2)


@pytest.mark.parametrize("language", list(Language))
def test_proof_3_a_copy_written_on_one_line_is_still_a_copy(tmp_path: pathlib.Path, language: Language) -> None:
    assert counted(tmp_path, language, HANDLERS_ONE_LINE[language]) == COUNTS["case 3, one check in three places"][1]


@pytest.mark.parametrize("language", list(Language))
def test_proof_3_the_dodges_the_numbers_cannot_stop_are_held_by_name(tmp_path: pathlib.Path,
                                                                    language: Language) -> None:
    """Both are under "Limits" in the research. Inlining a value into the call that reads it takes the value away,
    and both numbers with it: `structure.calculations_in_calls` counts an operation written inside a call, not a
    call, and reads Python alone, so nothing rises in its place. And a copy reworded has another text."""
    assert counted(tmp_path, language, INLINED[language])[:2] == (0, 0)
    inlined = repository(tmp_path / "inlined", {f"shop/desk.{SUFFIX[language]}": INLINED[language]})
    assert totals(inlined, "structure")["structure.calculations_in_calls"] == 0
    assert counted(tmp_path, language, HANDLERS_REWORDED[language])[2] == 1


def test_proof_4_each_files_share_and_each_languages_sum_to_the_whole(tmp_path: pathlib.Path) -> None:
    files = {f"shop/{name}.{SUFFIX[language]}": text[language] for language in Language
             for name, text in (("notify", NOTIFY), ("handlers", HANDLERS), ("answered", ANSWERED), ("more", HANDLERS))}
    data = build(repository(tmp_path, files), "reading_order")
    by_name = {each.name: each for each in data.metrics}
    assert len(by_name) == len(Number) * (1 + len(Language))
    for number in Number:
        whole = by_name[f"reading_order.{number}"]
        mine = [by_name[f"reading_order.{language}.{number}"] for language in Language]
        assert whole.total == sum(whole.files.values()) == sum(each.total for each in mine)
        assert all(each.total == sum(each.files.values()) for each in mine)
        # A language's share is its own files': a file of another language holds none of it.
        assert all(path.endswith(SUFFIX[language]) for language, each in zip(Language, mine) for path in each.files)
    # In each language: case 1 and case 2 are 5 each; case 2 sets two values above its exit; and of the six
    # copies of the one check, in two files, the first stays and five are copies, three of them in the second file.
    assert by_name["reading_order.first_use_distance"].total == 3 * (5 + 5)
    assert by_name["reading_order.work_before_exit"].total == 3 * 2
    assert by_name["reading_order.repeated_exits"].total == 3 * 5
    assert by_name["reading_order.repeated_exits"].files == {
        f"shop/{name}.{SUFFIX[language]}": copies for language in Language
        for name, copies in (("handlers", 2), ("more", 3))}


def test_proof_5_it_is_run_over_this_repositorys_own_code() -> None:
    """The real code read by hand for the research's precision check: this repository's Python. Every place the
    part counts is a function of a file git tracks, the places add up to the data, and the lists the research
    reads have ten places to read. This repository holds no TypeScript and no Swift for the part to read: those
    two languages' real code is the second repository's."""
    tree = Tree(PROJECT, parts=("reading_order",)).part("reading_order")
    found = totals(PROJECT)
    for language in Language:
        functions = tuple(READERS[language].functions(tree))
        places = [Order.place(function) for function in functions]
        assert all((PROJECT / place.path).is_file() and place.line >= 1 for place in places)
        assert sum(place.distance for place in places) == found[f"reading_order.{language}.first_use_distance"]
        assert sum(place.late for place in places) == found[f"reading_order.{language}.work_before_exit"]
        assert sum(Order.copies(functions).values()) == found[f"reading_order.{language}.repeated_exits"]
        assert len(places) == found[f"reading_order.{language}.functions"]
    python = [Order.place(function) for function in READERS[Language.PYTHON].functions(tree)]
    assert len([place for place in python if place.distance]) >= 10
    assert len([place for place in python if place.late]) >= 10
    assert found["reading_order.typescript.functions"] == found["reading_order.swift.functions"] == 0


def test_the_three_judged_numbers_say_what_the_research_names_and_the_rest_give_a_scale() -> None:
    judged = {number: number.metric for number in Number if number.metric.better is Better.LOWER}
    assert judged == {Number.FIRST_USE_DISTANCE: DISTANCE, Number.WORK_BEFORE_EXIT: LATE,
                      Number.REPEATED_EXITS: COPIED}
    assert {number.metric for number in Number} - set(judged.values()) == {NOT_JUDGED}
    assert (DISTANCE.source, LATE.source, COPIED.source) == (
        DECLARATION_USAGE_DISTANCE, DECLARATIONS_BEFORE_EARLY_EXIT, CODE_CLONES)
    assert "`text = render(m) if user else None`" in LATE.not_a_fix and "one line" in COPIED.not_a_fix
