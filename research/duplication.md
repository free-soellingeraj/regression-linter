# `duplication.*`: the research

What the numbers are, why they are counted, the published work for them, the published work against them, what
has been measured, what other tools count, and how each language is read. Every passage quoted here was read on
the page named beside it. A book's passage was read in Google Books' index of the named volume, which shows the
sentence and not the page around it; what could not be read at all is at the end, and is not relied on.

Two things are said first, because the rest depends on them:

- **No study was found that measures what these numbers assume**: that declarations of one kind, spread over many
  files, lead to the same thing being declared twice. The support is a measured neighbour (scattering against
  defects) and what practitioners say.
- **No tool was found that counts the files that declare an enum or a data model.**

## What is counted

A kind `k` is one of two: an enum (a closed set of values) or a data model (a declaration with fields of its own).
Let `D(k)` be the declarations of kind `k` in the files read, and `file(d)` the file a declaration is written in.

    files(k)                     = { file(d) : d in D(k) }
    duplication.enum_files       = | files(enum) |
    duplication.model_files      = | files(model) |

Those two are judged, lower is better. Where the repository names a home `H(k)` for a kind, two more are:

    duplication.enums_outside_home  = | { d in D(enum)  : file(d) not in H(enum)  } |
    duplication.models_outside_home = | { d in D(model) : file(d) not in H(model) } |

Never judged, and there to give the others a scale:

    duplication.enums = | D(enum) |          duplication.enum_folders  = | { folder(f) : f in files(enum) } |
    duplication.models = | D(model) |        duplication.model_folders = | { folder(f) : f in files(model) } |

Each is also given for one language alone (`duplication.python.enum_files`), over that language's files.

This is a known measure, with the concern fixed. Sant'Anna and others' Concern Diffusion over Components (source
2) "counts the number of primary components whose main purpose is to contribute to the implementation of a
concern". Take the concern to be "the declarations of kind `k`" and the component to be a file, and that count is
`files(k)`. Their measure goes on to count the components that use the primary ones; this one does not. It was
arrived at here without theirs, and is named for it because it is the same count.

## Why it is counted

The reasoning, in the part's own words: where the declarations of one kind have no home, each closed set and each
data model is written in the file that first needed it, the next one is written beside the next caller, and a
reader cannot find the one there is. So it is written again.

Three steps, each with what was found for it:

1. **Spread over many places is a named fault.** Kerievsky (source 1): "When code and/or data used to perform a
   responsibility becomes sprawled across numerous classes, Solution Sprawl is in the air." He sets it beside
   Fowler's: "Solution Sprawl and Shotgun Surgery address the same problem, yet are sensed differently. We become
   aware of Solution Sprawl by observing it, while we become aware of Shotgun Surgery by doing it." Fowler (source
   4), of the second: "When the changes are all over the place, they are hard to find, and it's easy to miss an
   important change."
2. **Spread has been measured against defects.** Eaddy and others (source 3) counted, for each concern of three
   Java programs, the classes that hold it, and tested the hypothesis "The more scattered a concern's
   implementation is, the more defects it will have, regardless of the implementation size." See "What has been
   measured".
3. **What is hard to find is written again.** Hunt and Thomas (source 5): "What you're trying to do is foster an
   environment where it's easier to find and reuse existing stuff than to write it yourself. If it isn't easy,
   people won't do it. And if you fail to reuse, you risk duplicating knowledge." LaToza, Venolia and DeLine
   (source 6) found it at Microsoft and gave it a name: "In repeated work clones, multiple developers separately
   and unknowingly reimplement the same functionality."

What these do not say. Kerievsky's smell is one responsibility over many classes, not one kind of declaration over
many files, and his remedy is for the making of objects. Eaddy's concerns are requirements traced by hand to
classes. LaToza and others do not say why the developers did not know. Step 3 is a practitioner's claim and an
observation, not a measurement of this cause.

## The work that argues the other way

There is a good deal of it, and some is from the same authors.

- **One file for a kind is a mistake, said of packages.** The Go blog (source 7): "Don't use a single package for
  all your APIs. Many well-intentioned programmers put all the interfaces exposed by their program into a single
  package named api, types, or interfaces, thinking it makes it easier to find the entry points to their code
  base. This is a mistake." It names the very motive of this metric and rejects it. It is about Go packages, not
  files in one.
- **A type belongs beside what uses it.** The Go wiki's review comments (source 8): "Go interfaces generally belong
  in the package that uses values of the interface type, not the package that implements those values." Dodds
  (source 9): "Place code as close to where it's relevant as possible".
- **Things that are not used together should not be put together.** Martin's Common Reuse Principle (source 10):
  "the CRP tells us more about which classes shouldn't be together than about which classes should be together.
  The CRP says that classes that are not tightly bound to each other should not be in the same component." A file
  of every model of an application groups by kind, not by use.
- **Locality.** Gabriel (source 11): "The primary feature for easy maintenance is locality: Locality is that
  characteristic of source code that enables a programmer to understand that source by looking at only a small
  portion of it."
- **A second copy can be the cheaper thing.** Metz (source 12): "duplication is far cheaper than the wrong
  abstraction". Kapser and Godfrey (source 13) measured it for copied code in two C programs: "as many as 71% of
  the clones could be considered to have a positive impact on the maintainability of the software system."
- **The test is whether it can be found, not where it is.** Google's Go practices (source 14): "There is no \"one
  type, one file\" convention as in some other languages. As a rule of thumb, files should be focused enough that a
  maintainer can tell which file contains something".

What follows for the number. It is judged `lower` on the reasoning above, against published advice that goes both
ways. It counts files and does not know which declarations are read by one module alone, where the other side's
case is strongest. The advice asks for one home for each application, not one for the repository, which is the
form the other side objects to least.

## What has been measured

Eaddy, Zimmermann, Sherwood, Garg, Murphy, Nagappan and Aho (source 3), on three open-source Java programs. They describe the concern diffusion counts as measuring "scattering in absolute terms (e.g., number
of classes that contribute to the implementation of the concern)". What they found:

- For the first program, "the concern diffusion metrics (CDC and CDO) are strongly correlated (0.57 and 0.61)"
  with the number of bugs. For the second, "All scattering metrics (DOSC, DOSM, CDC, and CDO) have substantial
  correlation coefficients—ranging from 0.65 to 0.74—indicating a strong association with bug count."
- The plain count did as well as the measure of how evenly the code is spread: "By and large, CDC and CDO were
  more strongly correlated with defects than DOSC and DOSM", and "our results indicate that simply knowing the
  number of classes and methods involved in the implementation of a concern is sufficient." This is why a count
  of files is used here and not a measure of evenness.
- Their own limits: "A correlation by itself does not imply causality". Size correlated as strongly or more
  (they give 0.77, 0.90 and 0.53 for the three programs), and "a refactoring that reduces scattering but increases
  concern size might actually increase defects."

It bears here as the nearest thing measured: a count of the places that hold one concern, against defects. It is
not this count. Nothing measured was found for declarations of one kind, for files, or for duplicates as the
outcome.

## Sources

| # | Work | Read at | Cited for |
|---|---|---|---|
| 1 | Kerievsky, "Refactoring to Patterns" (2004), chapter 4, "Code Smells": Solution Sprawl | Google Books, volume `Oxm8R1dY3RwC`; the chapter's list of smells on the publisher's page, <https://www.informit.com/store/refactoring-to-patterns-9780321213358> | the fault's name; the metrics' antipattern |
| 2 | Sant'Anna, Garcia, Chavez, Lucena and von Staa, "On the Reuse and Maintenance of Aspect-Oriented Software: An Assessment Framework", SBES 2003, pages 15 to 30, <https://doi.org/10.5753/sbes.2003.23850> | the publisher's library, <https://sol.sbc.org.br/index.php/sbes/article/download/23850/23678/> | the count this is; the metrics' `source` |
| 3 | Eaddy, Zimmermann, Sherwood, Garg, Murphy, Nagappan and Aho, "Do Crosscutting Concerns Cause Defects?", IEEE Transactions on Software Engineering 34(4) (2008), pages 497 to 515, <https://doi.org/10.1109/TSE.2008.36> | a co-author's page, <https://thomas-zimmermann.com/publications/files/eaddy-tse-2008.pdf> | what has been measured |
| 4 | Fowler, "Refactoring", 2nd edition (2018), chapter 3, "Shotgun Surgery" | the publisher's sample chapter, <https://www.informit.com/articles/article.aspx?p=2952392&seqNum=8> | scattered changes are hard to find |
| 5 | Hunt and Thomas, "The Pragmatic Programmer" (1999), "Make It Easy to Reuse" | Google Books, volume `5wBQEp6ruIAC` | hard to find, so written again |
| 6 | LaToza, Venolia and DeLine, "Maintaining Mental Models: A Study of Developer Work Habits", ICSE 2006, pages 492 to 501, <https://doi.org/10.1145/1134285.1134355> | the authors' employer's copy, <https://www.microsoft.com/en-us/research/wp-content/uploads/2016/02/p492-latoza.pdf> | the same thing written twice, unknowingly |
| 7 | Ajmani, "Package names", The Go Blog (2015) | <https://go.dev/blog/package-names> | against one place for a kind |
| 8 | Go Wiki, "Go Code Review Comments", "Interfaces" | <https://go.dev/wiki/CodeReviewComments> | a type beside its user |
| 9 | Dodds, "Colocation" (2019) | <https://kentcdodds.com/blog/colocation> | the same |
| 10 | Martin, "Clean Architecture" (2017), chapter 13, "Component Cohesion": the Common Reuse Principle | Google Books, volume `uGE1DwAAQBAJ` | what is not used together is not put together |
| 11 | Gabriel, "Patterns of Software" (1996), "Reuse Versus Compression" | the author's copy, <https://www.dreamsongs.com/Files/PatternsOfSoftware.pdf> | locality |
| 12 | Metz, "The Wrong Abstraction" (2016) | <https://sandimetz.com/blog/2016/1/20/the-wrong-abstraction> | a copy can be cheaper |
| 13 | Kapser and Godfrey, "'Cloning considered harmful' considered harmful: patterns of cloning in software", Empirical Software Engineering 13(6) (2008), pages 645 to 692, <https://doi.org/10.1007/s10664-008-9076-6> | an author's copy, <https://plg.uwaterloo.ca/~migod/papers/2008/emse08-ClonePatterns.pdf> | copies measured as often useful |
| 14 | Google, "Go Style Best Practices", "Package size" | <https://google.github.io/styleguide/go/best-practices> | findability is the test |

A Google Books passage is found again with the volume and the words:
`https://www.google.com/books/feeds/volumes?q="the words"`.

## What other tools count

None counts this. The tools read either constrain what may import what, or cap what one file may hold, and two of
them push the other way:

| Tool and rule | What it says | Read at |
|---|---|---|
| eslint-plugin-project-structure, `file-composition` | "Prohibit the use of given selectors in a given file. For example, `**/*.consts.ts` files can only contain variables, `**/*.types.ts` files can only contain interfaces and types." The nearest: it says which kinds a file may hold, and does not count. | <https://raw.githubusercontent.com/Igorkowalski94/eslint-plugin-project-structure/main/README.md> |
| SwiftLint `one_declaration_per_file` | "Only a single declaration is allowed in a file"; not enabled by default. It raises the number of files that hold declarations. | <https://realm.github.io/SwiftLint/one_declaration_per_file.html> |
| ESLint `max-classes-per-file` | "Files containing multiple classes can often result in a less navigable and poorly structured codebase." A cap for each file, also away from one file of models. | <https://eslint.org/docs/latest/rules/max-classes-per-file> |

## How it is read in each language

One reader for each language, kept by language in `SIDES` (`regression_linter/quality/representation_count.py`), with
tests of each in `tests/test_dispersion.py`.

| Language | An enum is | A data model is | What the reference calls them |
|---|---|---|---|
| Python | a class deriving from `Enum`, `StrEnum`, `IntEnum`, `Flag` or `IntFlag`, directly or through a base declared in the repository | a class whose body annotates a field: a pydantic model, a dataclass, a `TypedDict`, a `NamedTuple` | "An enumeration: is a set of symbolic names (members) bound to unique values" <https://docs.python.org/3/library/enum.html>; pydantic: "Models are simply classes which inherit from BaseModel and define fields as annotated attributes." <https://docs.pydantic.dev/latest/concepts/models/>; "TypedDict declares a dictionary type that expects all of its instances to have a certain set of keys" <https://docs.python.org/3/library/typing.html> |
| TypeScript | an `enum`, and a `type` that is a union of two or more string literals | an `interface`, or a `type` of an object literal | "Enums allow a developer to define a set of named constants." <https://www.typescriptlang.org/docs/handbook/enums.html>; "by combining literals into unions, you can express a much more useful concept - for example, functions that only accept a certain set of known values"; "An interface declaration is another way to name an object type" <https://www.typescriptlang.org/docs/handbook/2/everyday-types.html> |
| Swift | an `enum` | a `struct` or `class` with stored properties | "An enumeration defines a common type for a group of related values and enables you to work with those values in a type-safe way within your code."; "a stored property is a constant or variable that's stored as part of an instance of a particular class or structure." <https://docs.swift.org/swift-book/documentation/the-swift-programming-language/enumerations/>, <https://docs.swift.org/swift-book/documentation/the-swift-programming-language/properties/> |

None of the three references has "data model" or "closed set" as a term of its own. The nearest are Python's "a
set of symbolic names", TypeScript's "a certain set of known values" and "object type", and pydantic's "models".

## Limits

- **A file count does not know who reads a declaration.** A model one module alone uses is counted like one the
  whole application shares.
- **It rewards one large file.** Every model of an application in one file is the lowest the number goes, and that
  file can become the one that changes for every reason. Fowler names that fault beside Shotgun Surgery, as
  Divergent Change (source 4's chapter). Nothing here counts it.
- **A class with fields and behaviour is a data model here.** The reader counts what annotates or stores a field;
  it does not judge what a class is for.
- **A count for the whole tree.** A repository of several applications has several homes; without
  `[tool.regression-linter.homes]` the number cannot tell a second application's home from a stray file.

## Could not verify

- A study that measures scattered type declarations against duplicate declarations: none was found.
- A tool that counts the files that declare an enum or a model: none was found among those read.
- Kerievsky's text on a publisher's or his own page: read only in Google Books' index. The page of the book it is
  on was not seen.
- Parnas, "On the Criteria To Be Used in Decomposing Systems into Modules", Communications of the ACM 15(12)
  (1972): the publisher's page refused, and the scan found could not be checked as text, so it is not quoted.
- Garcia and others (2005), which Eaddy's Table 1 cites for Concern Diffusion over Components, and the first paper
  on the degree of scattering (Eaddy, Aho and Murphy, 2007): not read; the definitions are quoted from sources 2
  and 3.
- SonarQube's and Checkstyle's rules on what a file may declare: their pages could not be read.
- Eaddy and others' tables: the sentences quoted were checked; the tables (the definitions in Table 1, the
  correlations in Table 4) could not be checked as text and are not quoted.
