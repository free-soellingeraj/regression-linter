# `structure.union_types`: the research

What the number is, why it is counted, the published work for it, the published work against it, what has been
measured, what other tools count, and how it is read in each language. Every passage quoted here was read on the
page named beside it; what could not be read is at the end, and is not relied on.

The request was for "composite types": a value annotated as one type or another, such as a list whose items are
`Reading[Date] | Reading[Place]`. The word the three languages' own references use for that is a union, so the
number is named for it.

## What is counted

A type is written out in an annotation (of a parameter, of a function's result, of a variable or a field) and in
the declaration of a type (another name for one; in Swift, an enumeration). Let `T` be those places in the files
read. For a place `t`, let `unions(t)` be the unions written anywhere inside its type, however deep, and for a
union `u` let `members(u)` be what it joins.

    types(u)  = members(u) without what only says the value may be missing (None, null, undefined)
    several(u) = | types(u) | >= 2, and not every one of types(u) is a value written out ("a", 1, true)
    structure.union_types = | { t in T : some u in unions(t) has several(u) } |

A file's share is the places written in it. Beside the whole, never judged, is the split by where the place stands:

    structure.union_types = .parameter + .result + .variable + .declared

So `list[A | B]` is one, `def f(x: A | B, y: A | B)` is two, and `A | None` is none. A union that is given a name
is one, where it is declared, and the annotations that use the name are none: the number cannot be lowered by
naming a union, only by naming one that several places wrote out, and it reaches 0 only when no value is one type
or another.

Not counted, in any language: a type that may only be missing besides; a union of values alone, which is a closed
set and belongs to an enum; and a type that is every one of several at once (TypeScript's `A & B`, Swift's
protocol composition), whose reader never has to ask which it is.

## Why it is counted

A value annotated `A | B` is not yet one thing. Whoever receives it can do with it only what both allow, and
anything more needs a test of which it is, written again in each place that reads it. The type checkers' own
documentation says so, in each of the two languages that have the form:

- mypy (source 1): "Operations are valid for union types only if they are valid for every union item. This is why
  it's often necessary to use an isinstance() check to first narrow down a union type to a non-union type. This
  also means that it's recommended to avoid union types as function return types, since the caller may have to use
  isinstance() before doing anything interesting with the value."
- The TypeScript Handbook (source 2): "TypeScript will only allow an operation if it is valid for every member of
  the union."

And the Python typing documentation makes it a rule (source 3): "Avoid union return types, since they require
isinstance() checks." It is the number's `source`. Its guide for stub files repeats it (source 4), "Avoid union
return types", and adds one for parameters: "Use float instead of int | float for parameter annotations." The
issue that guide points to (source 5) is titled "Document why having a union return type is often a problem".

The count is by where the type is written, and it is split by where that is, because the published rule is about
one of the four: a result. A union in a parameter is the caller's convenience and the function's own test; a
union in a result is every caller's test.

## The work that argues the other way

- **The same documentation recommends them for parameters.** mypy (source 1): "Python functions often accept
  values of two or more different types. You can use overloading to represent this, but union types are often
  more convenient." PEP 604 (source 6) was accepted to make them shorter to write: "This PEP proposes overloading
  the | operator on types to allow writing Union[X, Y] as X | Y".
- **Its own fix for a result is what this number calls no fix.** Source 3 goes on: "Use Any or X | Any if
  necessary." That advice is for stub files, which describe code they cannot change. Here the code can change,
  and widening a type to `Any` hides the question without answering it: it is the number's `not_a_fix`.
- **A union of shapes with a tag is the recommended way to model alternatives.** The TypeScript Handbook
  (source 7): "Discriminated unions are useful for more than just talking about circles and squares. They're good
  for representing any sort of messaging scheme in JavaScript, like when sending messages over the network
  (client/server communication), or encoding mutations in a state management framework." The Swift book
  (source 8) presents the same as a feature of its enumerations: "the value types can be different for each case
  of the enumeration if needed. Enumerations similar to these are known as discriminated unions, tagged unions,
  or variants in other programming languages."
- **Outside the three languages, sum types are advised, not avoided.** King (source 9): "Use sum types
  judiciously to allow your datatypes to reflect and adapt to control flow." Minsky (source 10), under "Make
  illegal states unrepresentable", replaces one record of optional fields with a variant of three records.
- **A linter that could ban them withdrew the rule.** typescript-eslint's `no-type-alias`, which had an option
  for unions, is deprecated (source 11): "TypeScript type aliases are a commonly necessary language feature;
  banning it altogether is oftentimes counterproductive."

What the two sides agree on is where a union belongs: declared once, under a name, with a tag to tell its kinds
apart, and not written out again in each signature. That is the number's advice for a union that has to stay, and
it is why a declared union counts once.

## What has been measured

Nothing was found that measures union annotations against defects, or against the cost of a change. The one
empirical study of Python annotations read for this (source 12) does not report on unions: the word does not
occur in its text.

## Sources

| # | Work | Read at |
|---|---|---|
| 1 | mypy documentation, "Kinds of types", "Union types" | <https://mypy.readthedocs.io/en/stable/kinds_of_types.html> |
| 2 | The TypeScript Handbook, "Everyday Types", "Working with Union Types" | <https://www.typescriptlang.org/docs/handbook/2/everyday-types.html> |
| 3 | Python typing documentation, "Typing Best Practices" | <https://typing.python.org/en/latest/reference/best_practices.html> |
| 4 | Python typing documentation, "Writing and Maintaining Stub Files" | <https://typing.python.org/en/latest/guides/writing_stubs.html> |
| 5 | mypy, issue 1693 (2016) | <https://github.com/python/mypy/issues/1693>, read through GitHub's API |
| 6 | PEP 604, "Allow writing union types as X \| Y" | <https://peps.python.org/pep-0604/> |
| 7 | The TypeScript Handbook, "Narrowing", "Discriminated unions" | <https://www.typescriptlang.org/docs/handbook/2/narrowing.html> |
| 8 | *The Swift Programming Language*, "Enumerations", "Associated Values"; "Types" | the book's source, <https://github.com/swiftlang/swift-book>, files `TSPL.docc/LanguageGuide/Enumerations.md` and `TSPL.docc/ReferenceManual/Types.md` |
| 9 | King, "Parse, don't validate" (2019) | <https://lexi-lambda.github.io/blog/2019/11/05/parse-don-t-validate/> |
| 10 | Minsky, "Effective ML Revisited" | <https://blog.janestreet.com/effective-ml-revisited/> |
| 11 | typescript-eslint, `no-type-alias`, and its list of rules | <https://typescript-eslint.io/rules/no-type-alias/>, <https://typescript-eslint.io/rules/> |
| 12 | Di Grazia and Pradel, "The Evolution of Type Annotations in Python: An Empirical Study" | the authors' copy, <https://software-lab.org/publications/fse2022_type_study.pdf> |
| 13 | SonarJS, rule S4622, its source | <https://github.com/SonarSource/SonarJS>, file `packages/analysis/src/jsts/rules/S4622/rule.ts` |
| 14 | Ruff, its list of rules | <https://docs.astral.sh/ruff/rules/> |
| 15 | The TypeScript Handbook, "Object Types", "Intersection Types" | <https://www.typescriptlang.org/docs/handbook/2/objects.html> |

## What other tools count

| Tool | What it has for unions | What it leaves |
|---|---|---|
| SonarJS S4622 (source 13) | Reports a union with more members than a threshold, 3 by default: "Refactor this union type to have less than {{threshold}} elements." It skips a union that is a `type` statement's. | It is the nearest: it also holds that a union belongs in a declaration. It judges the size of one union, not how many places write one. TypeScript only. |
| typescript-eslint (source 11) | `no-duplicate-type-constituents`: "Disallow duplicate constituents of union or intersection types"; `no-redundant-type-constituents`; `sort-type-constituents`. | They tidy a union. None counts them. |
| Ruff (source 14) | `duplicate-union-member`, `unnecessary-literal-union`, `redundant-numeric-union`, `unnecessary-type-union`, `non-pep604-annotation-union`, `never-union`, `none-not-at-end-of-union`. | The same: each tidies how one union is written. None counts them. |

No tool was found that counts the places a union of types is written, in any of the three languages.

## How it is read in each language

One reader for each language, kept by language in `UNIONS` (`regression_linter/quality/structure_ratchet.py`), each with
its own made-up module and tests in `tests/test_union_types.py`. The words each looks for are its group of the settings
file (`PYTHON`, `TYPESCRIPT`, `SWIFT`).

### Python (`PythonUnions`, by the syntax tree)

| What | How it is read | What Python calls it |
|---|---|---|
| a union | `A \| B`; `Union[A, B]`; `Optional[A]` for `A \| None` | a union type: "writing Union[X, Y] as X \| Y" and "t \| None ... instead of Optional[t]" (source 6) |
| an annotation | of each parameter, of the result, of an annotated assignment; as text too (`"A \| B"`) | "variables, parameters and function returns" (source 6) |
| a declaration | a `type` statement; an assignment marked `TypeAlias`; a plain assignment at module level or in a class body whose whole value is `Union[...]`, `Optional[...]`, or a `\|` between what is spelled as a type is | a type alias |
| not a type | everything inside `Literal[...]`; of `Annotated[...]`, all but the first | |

### TypeScript (`TypeScriptUnions`, by tokens)

| What | How it is read | What TypeScript calls it |
|---|---|---|
| a union | `A \| B`, read back from each `\|` to what its type follows | a union type (source 2) |
| an annotation | the `:` after a parameter, after a parameter list (the result), and after a variable: one declared with `const`, `let` or `var`, or a member of a class, an interface or a type written in braces | a type annotation |
| a declaration | the `=` of a `type` | a type alias |
| missing | `null`, `undefined` | "two primitive values used to signal absent or uninitialized value: null and undefined" (source 2) |
| a value | a text, a number, `true`, `false`: a union of these alone is not counted | a literal type: "by combining literals into unions, you can express a much more useful concept - for example, functions that only accept a certain set of known values" (source 2) |
| not counted | `A & B`: "a new type that has all the members" of both (source 15) | an intersection type |

### Swift (`SwiftUnions`, by tokens)

Swift's grammar of a type (source 8, "Types") lists every form a type can be written in: function, array,
dictionary, type identifier, tuple, optional, implicitly unwrapped optional, protocol composition, opaque, boxed
protocol, metatype, `Any`, `Self`, and a type in parentheses. There is no union among them, so no annotation in
Swift can write one. What Swift has instead is the enumeration whose cases carry values, which its book likens to
"discriminated unions, tagged unions, or variants" (source 8, "Enumerations"). It is always declared and named.

| What | How it is read | What Swift calls it |
|---|---|---|
| a declaration | an `enum` two or more of whose cases have `(` after their name | an enumeration with associated values |
| missing | an enumeration with one such case beside cases that carry nothing: not counted | "The type `Optional<Wrapped>` is an enumeration with two cases, `none` and `some(Wrapped)`" (source 8, "Types") |
| not counted | `A & B`: "a type that conforms to each protocol in a list of specified protocols" (source 8, "Types") | a protocol composition type |

So in Swift the number is the unions declared, and has no parameter, result or variable share. That is the
language's doing: it already makes a union be declared once, which is what the advice asks of the other two.

## Limits

- **Naming is not looked through.** An annotation that uses a declared union's name is not counted, in any
  language; nor is a class hierarchy or a protocol that stands for the same alternatives.
- **Python's plain assignment is read by how its members are spelled.** `Flags = Qt.AlignLeft | Qt.AlignTop`, a
  calculation between names in capitals and small letters, is counted as a declaration; `Both = dict[str, A | B]`,
  a plain assignment whose union is not its whole value, is not. A `type` statement and `TypeAlias` are read
  exactly.
- **Members are not compared.** `Union[A, A]` counts as two types.
- **TypeScript is read by tokens.** Not read: a cast (`as A | B`), a constraint (`extends A | B`), the types of a
  condition (`T extends U ? A | B : C`), the type arguments of a call, and the result of a method marked `?`. A
  function whose result's type is in parentheses and whose body is a calculation with `|`
  (`(a): (A) => a | 1`) is read as a union. A member whose name is a text in quotes is read; a type in braces
  after `=>` is taken for a body.
- **A Swift case behind an attribute** (`@available(...) case old(Int)`) is not read as a case.
- **Where the union stands is not weighed** beyond the split: a result's and a parameter's count the same in the
  whole.

## Could not verify

- No study of union annotations against defects or cost was found; none is cited.
- Source 12's venue and year, and its figures: the paper was read in the authors' copy for the one fact above.
- The Swift book was read in its source files, not on its rendered pages.
- SonarJS's rule was read in its source, not on the vendor's page for it, which did not load as text.
- PEP 484's own words for `Union` and `Optional`: not read; PEP 604's are used.
