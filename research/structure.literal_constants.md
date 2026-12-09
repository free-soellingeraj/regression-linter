# `structure.literal_constants`: the research

What the number is, why it is counted, the published work for it, the published work against it (the older and the
better known), what has been measured, what other tools count, and how it is read in each language. Every passage
quoted here was read on the page named beside it. A book's passage was read in Google Books' index of the named
volume, which shows the sentence and not the page around it; what could not be read at all is at the end, and is
not relied on.

## What is counted

A binding is a statement that gives a name a value, at the top of a module or directly in the body of a class or a
type. A value is a literal alone when it is one text, one number, or a collection written out from texts and
numbers, with nothing worked out.

Let `B` be the bindings in the files read, and for a binding `b` let `value(b)` be what it gives its name.

    literal(b) = value(b) is a text, a number other than 0 and 1, or a collection written out from texts and numbers
    structure.literal_constants = | { b in B : literal(b) } |

A file's share is the bindings written in it. Beside the whole, never judged, is the split by what the value is:

    structure.literal_constants = .text + .number + .collection

Not in `B`, in any language: an enum's members, and a name bound inside a function. Never a literal alone: a truth
value, nothing (`None`, `null`, `nil`), text with a value written into it, a dictionary, an empty collection,
arithmetic, and a call other than a builtin that makes a collection of the one written-out collection it is handed.

## Why it is counted

A name for a literal earns its place when it says something the literal does not: what the value is for, that it
is a choice, that several places must agree on it. A name that only restates its value (`TIMEOUT_KEY = "timeout"`,
`JSON_SUFFIX = ".json"`) adds a second place to read and says nothing new. The number counts every name bound to a
literal alone, so that a change which adds such names shows as a rise, and the rise is read against the advice:

- a literal that one place reads is written where it is read;
- a key is a typed model's field, and a closed set is an enum;
- a name is kept for a real choice, a threshold, or a value several places read.

Each of the three has published work behind it:

1. **A name that says no more than its value is not needed.** Google's Go style (source 1): "Name constants based
   on their role, not their values. If a constant does not have a role apart from its value, then it is unnecessary
   to define it as a constant." Error Prone, the Java checker, has a rule for it (source 2): "If the name of the
   constant doesn't convey any information that isn't clear from the value, consider inlining it." Beck (source 3):
   "It doesn't help to tidy to: ONE = 1". Martin, in the same heuristic that tells the reader to name magic numbers
   (source 6): "Some constants are so easy to recognize that they don't always need a named constant to hide
   behind so long as they are used in conjunction with very self-explanatory code."
2. **A closed set of texts or numbers is a type, not a row of constants.** Bloch (source 4), under the item "Use
   enums instead of int constants": the pattern of one named constant for each member is poor, and with texts it
   "is even less desirable. While it does provide printable strings for its constants, it can lead naive users to
   hard-code string constants into client code instead of using field names." And: "Strings are poor substitutes
   for enum types." Fowler (source 5) names the wider habit, Primitive Obsession: programmers are "curiously
   reluctant to create their own fundamental types which are useful for their domain".
3. **A name is kept where it carries a meaning or is read in several places.** This is the classic rule itself
   (sources 6 to 9), and it is why the advice keeps such names and the number is not a count to drive to nothing.

## The work that argues the other way

The rule every programmer is taught is the opposite of "lower is better" read plainly: give every literal a name.

- Kernighan and Pike (source 7): "Give names to magic numbers. As a guideline, any number other than 0 or 1 is
  likely to be magic and should have a name of its own. A raw number in program source gives no indication of its
  importance or derivation".
- McConnell (source 8): "A good rule of thumb is that the only literals that should occur in the body of a program
  are 0 and 1. Any other literals should be replaced with something more descriptive."
- Martin (source 6): "Replace Magic Numbers with Named Constants This is probably one of the oldest
  rules in software development."
- Fowler's first edition (source 9): "Magic numbers are one of oldest ills in computing. They are numbers with
  special values that usually are not obvious. Magic numbers are really nasty when you need to reference the same
  logical number in more than one place." The second edition keeps the refactoring as Replace Magic Literal
  (source 10).
- The linters that ship count the opposite of this number: a literal with no name (see "What other tools count").

What reconciles them. None of these works says a name is good whatever it says. McConnell, who would have only 0
and 1 as literals, is as firm on the name (source 8): "FIVE is a bad name for a constant (regardless of whether the
value it represents is 5.0). CYCLES_NEEDED is a good name." Martin, under his own rule (source 6): "that
formula reads so nicely with the 8 in it that I would be reluctant to add 17 extra characters to the readers'
burden." The disagreement is over the literal read once, in a place that already says what it is. There the older
books say name it, and Go's style, Error Prone and Martin's own exception say leave it.

So the direction is contested, and the published weight is on the other side. The number is judged `lower` in the
sense the advice gives: a rise is looked at, and what it added is kept where the name carries a meaning. It is a
count of all such names, the needed and the needless together, and it cannot tell them apart.

## What has been measured

One study, of literals and not of names for them. Anquetil and others (source 11) studied seven Smalltalk systems
and then had "26 programmers who analyzed about 24,000 literals, to understand which ones they consider magic".
Their results: "(1) literals still exist and are relatively frequent (found in close to 50% of the methods
considered); (2) they are more frequent in test methods (in 80% of test methods); (3) to a large extent, they were
considered acceptable (only 25% considered magic)". They also say how little is known: "Relatively little
literature can be found on the subject beyond the usual (and very old) recommendation of avoiding literals and
preferring named constants."

It bears here because three literals in four were judged fine as they stood, by programmers, against a rule that
would name them all. It does not say that naming them does harm, and it is about Smalltalk.

No study was found that measures the number of named constants against defects, effort or anything else.

## Sources

| # | Work | Read at | Cited for |
|---|---|---|---|
| 1 | Google, "Go Style Decisions", section "Constant names" | <https://google.github.io/styleguide/go/decisions.html> | a constant with no role apart from its value need not be one; the metric's `source` |
| 2 | Error Prone, bug pattern `InlineTrivialConstant` | <https://errorprone.info/bugpattern/InlineTrivialConstant> | a shipped rule that points the same way |
| 3 | Beck, "Tidy First? A Personal Exercise in Empirical Software Design" (2023), "Explaining Constants" | Google Books, volume `-WndEAAAQBAJ` | a constant named for its value does not help |
| 4 | Bloch, "Effective Java", 3rd edition (2017), item 34, "Use enums instead of int constants", and the passage on strings in place of other types | Google Books, volume `BIpDDwAAQBAJ` | a closed set is an enum |
| 5 | Fowler, "Refactoring", 2nd edition (2018), chapter 3, "Primitive Obsession" | the publisher's sample chapter, <https://www.informit.com/articles/article.aspx?p=2952392&seqNum=11> | a domain's values have types of their own |
| 6 | Martin, "Clean Code" (2008), the heuristic "Replace Magic Numbers with Named Constants", read in "The Robert C. Martin Clean Code Collection" (2011) | Google Books, volume `jbD23Ac8NMUC` | the rule to name them, and its author's exceptions |
| 7 | Kernighan and Pike, "The Practice of Programming" (1999), "Give names to magic numbers" | Google Books, volume `_KbfCQAAQBAJ` | the rule to name them; 0 and 1 left out |
| 8 | McConnell, "Code Complete", 2nd edition (2004), on literals and on naming constants | Google Books, volumes `LpVCAwAAQBAJ` and `pDsFCAAAQBAJ` | the rule to name them; a name must not restate the value |
| 9 | Fowler, "Refactoring" (1999), "Replace Magic Number with Symbolic Constant" | Google Books, volume `HmrDHwgkbPsC` | the rule to name them |
| 10 | Fowler, catalogue of refactorings, "Replace Magic Literal" | <https://refactoring.com/catalog/replaceMagicLiteral.html> | the second edition's name for it |
| 11 | Anquetil, Delplanque, Ducasse, Zaitsev, Fuhrman and Guéhéneuc, "What do developers consider magic literals? A smalltalk perspective", Information and Software Technology 149 (2022), <https://doi.org/10.1016/j.infsof.2022.106942> | the authors' deposit, <https://inria.hal.science/hal-03679130> | what has been measured |

A Google Books passage is found again with the volume and the words:
`https://www.google.com/books/feeds/volumes?q="the words"`.

Why 0 and 1 are left out: sources 7 and 8 both leave them out of the rule to name a number, so a name for one of
them is not what either rule asks for, and `lines = 0` is a starting point and not a choice.

## What other tools count

No tool was found that counts names bound to a literal. The shipped rules count the literal that has no name, and
take a named binding as the cure:

| Tool and rule | What it says | Read at |
|---|---|---|
| ESLint `no-magic-numbers` | "'Magic numbers' are numbers that occur multiple times in code without an explicit meaning. They should preferably be replaced by named constants." | <https://eslint.org/docs/latest/rules/no-magic-numbers> |
| detekt `MagicNumber` | "Prefer defining constants with clear names describing what the magic number means." By default it passes over a property's and a constant's declaration (`ignorePropertyDeclaration`, `ignoreConstantDeclaration`: "default: true"). | <https://detekt.dev/docs/rules/style/> |
| Checkstyle `MagicNumber` | "Checks that there are no \"magic number\" where a magic number is a numeric literal that is not defined as a constant. By default, -1, 0, 1, and 2 are not considered to be magic numbers." | <https://checkstyle.sourceforge.io/checks/coding/magicnumber.html> |
| Ruff `magic-value-comparison` (PLR2004) | "Checks for the use of unnamed hard-coded (\"magic\") values in comparisons." | <https://docs.astral.sh/ruff/rules/magic-value-comparison/> |
| SwiftLint `no_magic_numbers` | "Magic numbers should be replaced by named constants"; not enabled by default. | <https://realm.github.io/SwiftLint/no_magic_numbers.html> |

Two rules point this number's way, each for one case:

| Tool and rule | What it says | Read at |
|---|---|---|
| Error Prone `InlineTrivialConstant` | "Constants should be given names that emphasize the semantic meaning of the value." Its example to avoid is `ONE = 1` and `EMPTY_STRING = ""`. | source 2 |
| SwiftLint `redundant_string_enum_value` | "String enum values can be omitted when they are equal to the enumcase name"; enabled by default. | <https://realm.github.io/SwiftLint/redundant_string_enum_value.html> |

## How it is read in each language

One reader for each language, kept by language in `LITERALS`, with a test of each in
`tests/test_literal_constants.py`.

### Python (`PythonLiterals`, by the syntax tree)

| What is read | Example | What the reference calls it |
|---|---|---|
| an assignment at module level | `SUFFIX = ".json"` | "Assignment statements are used to (re)bind names to values" <https://docs.python.org/3/reference/simple_stmts.html>; PEP 8: "Constants are usually defined on a module level and written in all capital letters with underscores separating words." <https://peps.python.org/pep-0008/> |
| an assignment directly in a class body, a model's field default among them | `carrier: str = "post"` | the same statement, in a class definition |
| the value | text or bytes, a number, a tuple, list or set written out, or one handed to `tuple`, `list`, `set`, `frozenset` | "Literals are notations for constant values of some built-in types." <https://docs.python.org/3/reference/lexical_analysis.html> |

Not read: a dunder name, a type alias, what `TypeVar`, `ParamSpec`, `TypeVarTuple` or `NewType` makes, an enum's
members.

### TypeScript (`TypeScriptLiterals`, by tokens)

| What is read | Example | What the reference calls it |
|---|---|---|
| a `const`, `let` or `var` at module level, each name of it | `export const SUFFIX = ".json";` | "const declarations are another way of declaring variables." <https://www.typescriptlang.org/docs/handbook/variable-declarations.html> |
| a class's property with an initializer, static or not | `static readonly KIND = "order";`, `days = 30;` | "Fields can also have initializers; these will run automatically when the class is instantiated", and "Classes may have static members." <https://www.typescriptlang.org/docs/handbook/2/classes.html> |
| the value | a string or a template with nothing written into it, a number, an array written out, or one handed to `new Set(…)` | |
| `as const` and `satisfies` after it are not part of it | `[".ts", ".tsx"] as const` | "TypeScript 3.4 introduces a new construct for literal values called const assertions. Its syntax is a type assertion with const in place of the type name (e.g. 123 as const)." <https://www.typescriptlang.org/docs/handbook/release-notes/typescript-3-4.html> |

Not read: an `enum`'s members, a `type`, an object written out, a template with `${…}` in it.

### Swift (`SwiftLiterals`, by tokens)

| What is read | Example | What the reference calls it |
|---|---|---|
| a `let` or `var` at file level, each name of it | `let suffix = ".json"` | "A constant declaration defines an immutable binding between the constant name and the value of the initializer expression"; "Global variables are variables that are defined outside of any function, method, closure, or type context." |
| a stored property with a default, in a type's body or an extension's | `var days = 30` | "You can provide a default value for a stored property as part of its definition" |
| a type property | `static let kind = "order"` | "You define type properties with the static keyword." |
| the value | a string with nothing written into it, a number, an array written out, or one handed to `Set(…)` or `Array(…)` | "A literal is the source code representation of a value of a type, such as a number or string."; "An array literal is an ordered collection of values." |

Not read: an enum's `case`s, whose raw values are the one place each is written ("enumeration cases can come
prepopulated with default values (called raw values)"), a computed property, a dictionary, a protocol's
requirements, a string with `\(…)` in it.

The Swift passages are from *The Swift Programming Language*, the chapters "Declarations", "Properties", "Lexical
Structure", "Expressions" and "Enumerations",
<https://docs.swift.org/swift-book/documentation/the-swift-programming-language/>.

## Limits

- **It counts the names worth having with the ones that are not.** A threshold, a choice and a value several
  places read are each one. The number gives a scale and shows a rise; the advice says which to keep.
- **The settings file is counted like any other.** A name there is still a name for a literal. Moving a constant
  there does not lower the number, and is not meant to.
- **A literal with no name is not counted here.** That is the other rule's count, and no measure of this package
  takes it. A change that deletes a name read in ten places and writes the literal ten times lowers this number and
  is worse; `structure.repeated_constants` rises with it, and the two are read together.
- **TypeScript and Swift are read by tokens, not parsed.** A declaration that takes a value apart
  (`const [a, b] = …`, `let (a, b) = …`) is not read. A TypeScript `namespace`'s body is not read. A type declared
  inside another is named by its own name alone.
- **An instance's default is counted with a constant.** `days = 30` in a TypeScript class, `var days = 30` in a
  Swift struct and `days: int = 30` in a pydantic model are each one, as a module's `DAYS = 30` is.

## Could not verify

- Fowler, "Refactoring", 2nd edition, the passage of "Replace Magic Literal" on constants that add nothing
  (`const ONE = 1`): found only in the index of a translation (Google Books, volume `2EHoDwAAQBAJ`), not in
  English, so it is not quoted and carries no claim.
- Biome's rule `noShoutyConstants`: its page was fetched and the rule's text is not in what was saved, so it is
  not quoted.
- Beck's chapter on the publisher's page (O'Reilly): refused; only the Google Books index was read.
- Source 11 on the publisher's page: not read; the authors' deposit was.
- Smit, Gergel, Hoover and Stroulia, "Code convention adherence in evolving software" (2011): only its record in
  the DOI registry was read, so nothing is cited from it.
- Pylint's `magic-value-comparison` (R2004) and SonarQube's S109 and S1192: the pages saved did not hold the rules'
  text.
