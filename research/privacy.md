# `privacy.*`: the research

What the privacy part prints, why, the published work it rests on, the work that limits it, what another tool does,
how each language is read, and what could not be verified. Every passage quoted here was read on the page named
beside it; what could not be read is at the end, and nothing rests on it.

One thing is said first. The part judges nothing. It prints where a value can leave each file it reads, and which
of those places a personal value reaches, each keyed with no line. Which places a repository allows, which it lists
as faults it is ending, and which it has read by hand, are the repository's own, held against this data in its own
record. The part knows no allowed place, no list and no verdict.

## What is printed

A repository names its personal data (`[tool.regression-linter.privacy]`): a file of its personal models (each with
its module, and its personal and its kept fields), and groups of files, each read on its own, by language. For a
group `g`, let `F(g)` be its files the part reads.

A sink call is a call by which a value can leave a process, of one of the kinds of `Sink`: a request or a connection,
a program started, a response, a log line, a file written, a row of a table kept in a database file or a database
server, an object written to a store, the browser's storage, the device's own stores, a message posted to another
context. For a sink call `c`, `site(c)` is the innermost function or type around it, dotted (`Class.method`), or
`<module>`, and `kind(c)` its sink. For a file `f`, `C(f)` is its sink calls.

A file holds personal data when it declares a personal type, imports one from where it is declared, or names one
(by the type the compiler gives an expression, in TypeScript). `H` is the files that do.

`reaches(c)` holds when a personal value reaches the call (below, by language). Then:

    privacy.files          = Σ_g | F(g) |                                    never judged
    privacy.holders        = | H |                                           never judged
    privacy.sink_calls     = Σ_f | C(f) |                                     never judged
    privacy.carried        = Σ_f | { c in C(f) : reaches(c) } |               judged, lower is better
    privacy.unkept_fields  = | { a field of a record that must carry nothing personal, whose type is not kept } |
                                                                              judged, lower is better
    privacy.unresolved     = | { a write through a shared method the reading cannot bind } |
                                                                              judged, lower is better
    privacy.unreadable     = | { a Swift file or package manifest the reading cannot pair up } |
                                                                              judged, lower is better
    privacy.personal_types = the personal types each file declares            never judged
    privacy.declared_types = every type declared in a file that declares one  never judged

Each instance is keyed with no line: a sink call by `path::site::sink`, a second call of one key in a file by
`#2`, then `#3`; a type by `path::Type`; a field by `path::Record.field`; a shared write by
`path::site::shared::form`; an unreadable file by `path::why`. So a key holds while the lines above it move, and a
repository can keep its own word on each one. `carried` is printed only for the groups whose types are followed:
Python's and TypeScript's. Swift's are not, and its sink calls are all it has.

## Why it is printed, and what it rests on

A person's data leaving a process for a place it should not go is the weakness MITRE catalogues as CWE-359, whose
alternate term is privacy violation (`Antipattern.PRIVACY_VIOLATION`). Its description: "The product does not
properly prevent a person's private, personal information from being accessed by actors who either (1) are not
explicitly authorized to access the information or (2) do not have the implicit consent of the person about whom
the information is collected." Its detection, under Architecture or Design Review: "If the data is written to an
external location - such as the console, file system, or network - a privacy violation may occur." Those external
locations are the sinks the part reads, one kind of each, and its own reading of them is the next passage:
automated static analysis "is done by building a model of data flow and control flow, then searching for
potentially-vulnerable patterns that connect "sources" (origins of input) with "sinks" (destinations where the data
interacts with external components, a lower layer such as the OS, etc.)". Here a source is a value of a personal
type, and a sink is a sink call. (MITRE, CWE-359, https://cwe.mitre.org/data/definitions/359.html, read on the page.)

A log line is a sink of its own because logs are where personal data is most often written by accident. MITRE's
CWE-532, "Insertion of Sensitive Information into Log File": "The product writes sensitive information to a log
file." (https://cwe.mitre.org/data/definitions/532.html, read on the page.) OWASP's Logging Cheat Sheet, under Data
to exclude: "The following should usually not be recorded directly in the logs, but instead should be removed,
masked, sanitized, hashed, or encrypted", among them "Sensitive personal data and some forms of personally
identifiable information (PII)". (https://cheatsheetseries.owasp.org/cheatsheets/Logging_Cheat_Sheet.html, read on
the page.) That is why a sanitiser's result, a hash or a ciphertext the repository names, carries nothing: the
settings' `sanitizers`.

The measure is drawn from the tainted object propagation of Livshits and Lam ("Finding Security Vulnerabilities in
Java Applications with Static Analysis", USENIX Security 2005, the source the security part already names): sources,
derivations and sinks. Its abstract: "We propose a static analysis approach based on a scalable and precise
points-to analysis. In our system, user-provided specifications of vulnerabilities are automatically translated into
static analyzers." The repository's settings are that specification here: its personal models, its sanitisers, its
tables. (https://www.usenix.org/conference/14th-usenix-security-symposium/finding-security-vulnerabilities-java-applications-static,
the abstract read on the page.)

## The work that limits it, and argues the other way

The same entry of MITRE's says how far a scan goes: automated static analysis "can find some instances of this
weakness", and it lists Architecture or Design Review beside it. A scan does not replace a reading by a person. That
is why the part prints data and judges nothing: a repository that has read a call by hand and found it carries
nothing keeps that word in its own record, against the call's key and its count, and a new call of the same key is a
call no one has read.

Livshits and Lam's own abstract: "Results of our static analysis are presented to the user for assessment". The
analysis they describe over-reports by design and leaves the verdict to a person. So does this one, where an
annotation says nothing: a group whose annotations are not trusted (`Annotations.UNTRUSTED`) reads every parameter of
text, every parameter with no annotation and every exception caught as personal.

## What another tool does, and why it is not used

CodeQL's data flow analysis, "About data flow analysis": "Data flow analysis is used to compute the possible values
that a variable can hold at various points in a program, determining how those values propagate through the program
and where they are used", and its queries help "understand if data is used in an insecure way, whether dangerous
arguments are passed to functions, or whether sensitive data can leak". Its taint tracking: "Taint tracking
introduces additional edges into the data flow graph that do not precisely correspond to the flow of values, but
model whether some value at runtime may be derived from another, for instance through a string manipulating
operation." (https://codeql.github.com/docs/writing-codeql-queries/about-data-flow-analysis/, read on the page.) The
part's flow is that kind of taint, within one function, by declared types: anything built from a personal value is
personal. It is not used because the part reads a tree with no build of its own, and prints keys a record holds; an
engine that follows values across a whole program answers a wider question, and a repository can run one beside it.

## The closed sets

Every word the reading decides by is a member of a closed set (`StrEnum`), named for what it holds and declared once,
with the library or language whose word it is said in the set's docstring: SQLAlchemy's statements and session
writes, Starlette's responses, `subprocess`'s functions, Apple's network types, the browser's storages. Python's
documentation, `enum.StrEnum`: "StrEnum is the same as Enum, but its members are also strings and can be used in
most of the same places that a string can be used." (https://docs.python.org/3/library/enum.html, read on the page.)
The same page, under `EnumType.__contains__`: "Changed in version 3.12: Before Python 3.12, a TypeError is raised if
a non-Enum-member is used in a containment check." The package runs on 3.11, so a text is asked of a set by its
members' values (`Member.of`), never by `text in Set`. The TypeScript words are handed to the compiler's script from
these sets, so no word is written twice.

## How it is read in each language

### Python (by the syntax tree)

The sink calls are found by the syntax tree, never by importing what is read. Whether a personal value reaches one is
read one function at a time, by declared types: a parameter declared as a personal model, or what a call returns when
its callee declares one; a personal field of a personal value; anything built from a personal value; an instance
attribute a method assigns one. A statement that writes a table's rows handed no row object, `insert(Row)` or
`update(Row)`, writes rows of the table it names: SQLAlchemy's DML documentation, "insert (table) Construct an Insert
object", "update (table) Construct an Update object", with the example `stmt = insert(user_table).values(name=
"username", fullname="Full Username")`. (https://docs.sqlalchemy.org/en/20/core/dml.html, read on the page.) A
response is a Starlette response a function returns: "Starlette includes a few response classes that handle sending
back the appropriate ASGI messages on the send channel." (https://www.starlette.dev/responses/, read on the page.)

A write through a method repositories share, written over a type variable, is the calling repository's: the type
variable is read as the class the caller binds. PEP 484, "Generics": "Generic[T] as a base class defines that the
class LoggedVar takes a single type parameter T. This also makes T valid as a type within the class body."
(https://peps.python.org/pep-0484/, read on the page.) A caller that binds no class, or two, is printed unresolved.

### TypeScript (by the project's own compiler)

A file holds personal data when an expression in it has a personal type, as the compiler's checker gives it, and a
value reaches a sink when its type is personal. Tokens cannot say what type an expression has, so the part runs the
project's own TypeScript compiler, with `node`, over the group's files (`privacy_facts.mjs`). TypeScript's "Using the
Compiler API": "Programs contain a `TypeChecker` object that provides methods for retrieving and reasoning about the
types of syntax tree nodes", and "The type checker can be retrieved like `program.getTypeChecker()`", among its
calls "`getTypeAtLocation(node)`: retrieves the `Type` associated with an AST node". The same page shows a program
made over a compiler host of one's own (`createCompilerHost`), which is how a file the repository leaves out is never
opened: the host answers that it does not exist.
(https://github.com/microsoft/TypeScript/wiki/Using-the-Compiler-API, read on the page.)

### Swift (by tokens)

Each token is placed in the innermost type, extension, function or computed property around it, by the one tokenizer
TypeScript and Swift are read by. A package's files are its shipped targets: Swift Package Manager's manifest
declares `static func executableTarget(name: String, dependencies: [Target.Dependency] = [], path: String? = nil, …)`
and `static func testTarget(name: String, dependencies: [Target.Dependency] = [], path: String? = nil, …)`; each
executable target is read, and every target it depends on, and a test target is not.
(https://docs.swift.org/package-manager/PackageDescription/PackageDescription.html, read on the page.) A file holds
personal data when it names a personal type the settings declare, or one Apple's OpenAPI generator declares for a
personal model under `Components.Schemas`. Swift has no flow: what a call carries is not read, and a repository that
narrows its Swift calls does so by hand, in its own record.

## Limits

- The flow is within one function. A value passed through a module-level variable, or to a callback called later
  with what it was registered with, is not seen; both are held by tests that predict they are not.
- A file is named a holder only by a type: a module that handles a person's data in untyped dictionaries is no holder
  by type, and a repository declares it one in its own record.
- In Swift no flow is followed, and a call's site is placed by tokens; a file whose braces or multi-line strings do
  not pair is printed unreadable and nothing else of it is read.
- TypeScript needs `node` and the project's own `typescript` installed in the group's folder; the part refuses,
  naming what is missing, when either is not there.
- The writing methods of a repository library are named in the settings, because the package is installed apart
  from the repository's libraries and cannot import them to read their methods.

## Could not verify

- The General Data Protection Regulation's text, whose Article 25 (data protection by design) would bear on why a
  repository keeps such a record: the page tried (https://eur-lex.europa.eu/legal-content/EN/TXT/HTML/?uri=CELEX:32016R0679)
  answered nothing. No claim rests on it.
- FlowDroid (Arzt et al.), a taint analysis of privacy leaks on Android, was not read. No claim rests on it.
- Apple's reference pages for `URLSession`, `Process`, `Logger`, `FileHandle`, `UserDefaults` and the keychain calls
  were not read; the Swift sinks are named from the types' and calls' names, and no claim rests on those pages.
- The full text of Livshits and Lam's paper was not read for this change: only its abstract, on USENIX's page.
