# Regression Linter

[![Python](https://img.shields.io/badge/Python-3776AB?logo=python&logoColor=white)](#languages)
[![TypeScript](https://img.shields.io/badge/TypeScript-3178C6?logo=typescript&logoColor=white)](#languages)
[![Swift](https://img.shields.io/badge/Swift-F05138?logo=swift&logoColor=white)](#languages)

Tracking and solving AI coding agents' biggest anti-patterns the chill way.  Traditional linters and CI tools operate by listing out problems which causes AIs to go crazy fixing problems.  Also, linters are lagging state of the art research in how to write clean code, especially how to write clean code with AI.  This library works backwards from anti-patterns identified using Claude Code Fable 5.2 for coding on a large project.  It keeps track of anti-patterns and attempts to quantify metrics so now each pull request is described by a statistical profile designed to clean up code.  

So what you should see is your code begins to slowly evolve, in a "clean as you go manner".

The approach produces a set of metrics drawn from code quality and engineering literature that are related to specific antipatterns.  AI coding systems are better at regressing variables than they are at following if/then statements.  This library solves the problem of AI slop by providing a set of quantitative metrics the AI can use to attack anti-patterns in a more direct manner versus traditional linters and CI.

## Examples
### Gating PRs on Regression Metrics
<img width="894" height="419" alt="A coding assistant's prompt in a terminal, titled Count rises. It lists the quality counts that five pull requests raised and could not bring back down, and asks how to handle them: accept the new counts (recommended), change the checks, or rewrite the code." src="https://github.com/user-attachments/assets/c86b700f-35f0-44e1-9d0e-2c4f43c906f9" />

### Analysis of PR impact using Regression Metrics
<img width="438" height="491" alt="A table of eleven quality counts before and after a stack of four pull requests. Ten fell and one rose: 46 up and 359 down, a net fall of 313, from 27,803 to 27,490 across all counts." src="https://github.com/user-attachments/assets/c85bc193-3a5b-4a1b-adb3-4f8c02221620" />

### Automatically solving a case of concept duplication 
<img width="896" height="252" alt="A coding assistant's prompt in a terminal. After a merge, the duplicate count reports that two new classes repeat two that already exist, and the prompt asks how to settle it: hold the pairs (recommended) or remove the two classes." src="https://github.com/user-attachments/assets/d3299213-0343-4da8-a4fe-df9e5a7cc13f" />


## Install

From PyPI:

    pip install regression-linter

or from this repository by commit:

    pip install "regression_linter @ git+<this repository's address>@<commit>"

It needs Python 3.11 or newer and git. Each version that reaches `main` is published to PyPI by
`.github/workflows/publish.yml`, by PyPI's trusted publishing: the repository keeps no token. The same workflow
builds the distributions on every pull request, installs the wheel alone and runs it over a made-up repository in
the three languages.

## Use

One command, `rlint [ROOT] [PART]`, run in a repository as you would run `ruff check` or `flake8`:

    rlint                    # the whole repository the current folder is in, every part
    rlint src                # only the files under one folder
    rlint . structure        # one part of the data, and only that part is computed
    rlint > data.json        # keep it in a file of your choosing

It prints the data as JSON on standard output and nothing else there; how many files it read, and any it could
not parse, go to standard error. The parts are `all` (the default), `structure`, `annotations`, `dictionaries`,
`loggers`, `regexes`, `type_variables`, `duplication`, `security`, `coupling`, `privacy` and `reading_order`, in any
case.
`python -m regression_linter`
takes the same arguments. It gates nothing: the exit code is 0 when the data was built.

Each part is one file of `regression_linter/quality/` with the same small interface
(`regression_linter/quality/area.py`), and runs alone too: `python -m regression_linter.quality.structure_ratchet
[ROOT]` prints what `rlint ROOT structure` prints.

What the file is called and where it is kept are the caller's to say. This repository's workflow
(`.github/workflows/quality.yml`) names its files in its own `env:` and compares a pull request with its base:

    rlint . > "$DATA_FILE"
    git worktree add --detach "$BASE_TREE" "${{ github.event.pull_request.base.sha }}"
    rlint "$BASE_TREE" > "$BASE_DATA_FILE"

and then puts `diff -u "$BASE_DATA_FILE" "$DATA_FILE"` in the job's summary and keeps both files as an artifact.

## In your own repository

`rlint` runs in any git repository. It reads the files git tracks, so a file that is not added yet is not read. A
shallow clone and a linked worktree are read as the repository is.

**Install it apart from your application.** It depends on `pydantic` 2.13 or newer. In an environment of its own
(a virtual environment, `pipx`, `uvx`) that never meets what your application pins. It installs one name,
`regression_linter`, and the command `rlint`. The privacy part reads a TypeScript project with the project's own
compiler: where the settings name one, `node` must be installed, and `typescript` in the project's `node_modules`.

**Settings** are read from the `pyproject.toml` at the repository's root. A repository that has none, because its
root is not Python's, adds one that holds only the `[tool.regression-linter]` table. From Python the settings can
be handed over as a value in place of the file: `regression_linter.data.build(root, part, settings)`, the settings
being a `regression_linter.quality.table.Settings`.

**When it cannot run** it says why on standard error and the exit code is 2: the folder is in no repository; git
does not trust the repository, as in a container that did not make the checkout, and git's own message names the
`safe.directory` to add; git is not installed; or the settings are refused, with the keys the table does declare.
No number changes the exit code.

**In continuous integration** a pull request is compared with its base by building the data of both trees, as this
repository's workflow does (above). The base commit has to be there: `actions/checkout` fetches one commit unless
`fetch-depth` says more.

**Your own floor.** The command gates nothing: what a rise means is the repository's to decide. A check of your own
reads the data and holds it to a record you keep:

    data = json.loads(subprocess.run(["rlint", "."], capture_output=True, text=True, check=True).stdout)
    totals = {metric["name"]: metric["total"] for metric in data["metrics"]}
    assert totals["annotations.unannotated"] <= record["annotations.unannotated"]

Each metric also has its share in each file, under `files`, so a floor can be kept file by file and a new file held
to zero. A metric whose every instance has a name of its own also writes each file's instances under `sites`, by a
key with no line in it (`regexes.sites`: `path::function::engine::pattern`), so a repository can keep its own word
on each one and hold it against the next run.

## The data

The command reads every file git tracks that is Python, TypeScript or Swift, and each script the settings name,
once, and leaves out, by default, tests and their helpers, migrations, type declaration files (`*.d.ts`) and files
`.gitattributes` marks `linguist-generated`: one list, which every part obeys (`exclude` replaces it,
`extend-exclude` adds to it, as in ruff). `read` takes one of those four kinds back, for every part or for one part
alone, and one part may leave out more files than the others. Each metric in the data has a
name, its total, its share in each file that holds any, and, where it is declared, what it is evidence of, the work
it is drawn from, how to drive it down, and what is no fix. By the first word of their names:

| Metrics | What they count |
|---|---|
| `structure.*` | code shapes per module: lines in functions outside a class, duplicated lines, long functions, functions whose docstring leaves an argument out, calculations written inside a call, text filled with a value, constants outside a settings file, fixed values declared twice, names given the same default in more than one place, in any of the three languages (a parameter, a field, a read by its key, a command's option, a schema's field; what stands after `??`), dictionaries keyed by text, values read by a text key, names bound to a literal alone, in any of the three languages (`= "pyproject.toml"`; the whole, and split into text, numbers and collections), methods of a data model that nothing runs for the model, in any of the three languages (a pydantic model, a class a validation or storage library decorates in TypeScript, a `Codable` type in Swift, given behaviour; the whole, and split into methods, properties, classmethods and staticmethods), annotations and declarations that write out a union of two or more types, in any of the three languages (`list[A | B]`, `type Either = A | B`, a Swift enumeration whose cases carry values; not `A | None`, and not a union of values alone; the whole, and split into parameters, results, variables and declarations), dataclasses, imports below the top or of another form, and (with settings) models outside the domains file and raises of an error not in the errors file |
| `annotations.*` | functions, and those not fully annotated |
| `dictionaries.*` | parameters typed as a dictionary: with no shape, keyed by text, keyed by an id |
| `regexes.*` | calls that hand a pattern to a regex engine |
| `loggers.*` | modules that call the standard library's `logging.getLogger` |
| `type_variables.*` | type variables that tie nothing together |
| `duplication.*` | how far the enums and the data models are spread, in all and for each language (`duplication.python.*`): how many there are, the files that declare at least one (the number judged, lower is better), their folders, and, with homes named in the settings, how many are outside them |
| `security.*` | for each act an outside value must not decide (running a program, evaluating code or loading it from data, writing a file, building a database statement, drawing markup or a link, turning a certificate check off): the sites that do it directly, the functions that hold them (judged: one gate is one), and the outside values the reader follows to what the act is handed, one for each function and kind of origin (judged); `security.flows_from_*` counts the same flows by where they start, and `security.python.*` gives each language's share |
| `coupling.*` | with settings: each component's propagation cost, cycles, reach, and fan-in and fan-out |
| `reading_order.*` | how far each function is from reading in order, in any of the three languages: for each name a statement sets, the statements between it and the first statement that reads it (`first_use_distance`, judged); the names set above an early exit that are first read after it (`work_before_exit`, judged); the early exits written out again, by their text, but a narrowing alone (`repeated_exits`, judged); and the functions, statements and early exits that give the three a scale; `reading_order.python.*` gives each language's share |
| `privacy.*` | with settings: where a person's data can leave each file read, and which of those places a personal value reaches: the files read and those that hold a personal type, every sink call (a request, a program started, a response, a log line, a file, a table's row, an object stored, the browser's storage, the device's stores, a posted message) keyed `path::site::sink`, those a personal value reaches (judged), the personal types each file declares and the types beside them, record fields that are not kept, shared writes it cannot bind and files it cannot read (judged); it judges no place, and holds no list |

The data also says the folder read, how many files it read, and any Python file that did not parse.

From Python, `regression_linter.data.build(root, part)` returns the data and writes nothing, and
`regression_linter.data.write(data, path)` writes its JSON to the file named. The two are separate: writing is the
caller's choice.

## Settings

None are needed. The defaults, and every other fixed value of the code, are in `regression_linter/settings.py`. A
repository may say more in its `pyproject.toml`:

    [tool.regression-linter]
    extend-exclude = ["vendor/", "web/lib/strings.ts"]   # left out besides the defaults
    # exclude = [...]                                    # in place of the defaults
    read = ["migrations"]                                # a kind the defaults leave out, read by every part:
                                                         # tests, migrations, declarations, generated
    scripts = [{path = "bin/release", language = "python"}]   # a file with no suffix, read as a language

    [tool.regression-linter.parts.type_variables]       # what one part reads otherwise
    read = ["tests"]                                     # a kind it reads besides
    extend-exclude = ["tools/"]                          # files it leaves out besides

    [[tool.regression-linter.components]]            # adds the coupling numbers
    name = "shop"
    language = "python"
    folders = ["services/shop/shop"]
    import_roots = ["services/shop"]
    left_out = ["*/tests/*", "*/migrations/*"]      # its own files left out, as glob patterns of the path
    declarations = ["settings.py", "domains/"]      # its declaration files: an import of one that only
                                                    # declares is no path in a change's shared reach

    [tool.regression-linter.coupling]                # what the coupling data reads besides the components
    boundaries = [{name = "admin_to_shop", importer = "admin", imported = "shop"}]
    applications = [{folder = "services/shop/shop", import_root = "services/shop",
                     sets = "services/shop/shop/sets.py"}]
    unopened = [{path = "services/shop/shop/strings.py", reason = "read for its imports alone"}]

    [tool.regression-linter.homes]                   # where enums and data models belong: adds the numbers outside
    enums = ["services/shop/shop/sets.py"]           # a file, a glob, or a folder ending in /
    models = ["services/shop/shop/domains.py"]

    [tool.regression-linter.privacy]                 # adds the privacy data; every key is written
    personal = "services/shop/personal.json"         # the personal models: name, module, personal and kept fields
    sanitizers = ["encrypt"]                            # what makes a value say nothing of a person, besides len, bool...
    wrappers = []                                    # what an annotation is looked through, besides list, Sequence...
    injected = [{module = "shop.web", clients = ["Client"], method = "send"}]   # a client a module is handed
    buckets = [{store = "BlobStore", writes = ["put"]}]                         # an object store and its writes
    transports = ["chatlib"]                         # libraries that open their own connection when imported
    typescript = [{name = "web", root = "web", generated = "web/lib/types.generated.ts", untyped = []}]
    swift = [{name = "app", root = "app", logs = [], personal = [{file = "app/Sources/Kit/Letter.swift", types = ["Letter"]}]}]

    [tool.regression-linter.privacy.tables]          # where tables are declared and written, and where a row goes
    models = ["services/shop/shop/models"]
    repositories = ["services/shop/shop/repositories"]
    bases = [{base = "FileTable", sink = "file"}]
    library_writes = ["add", "upsert", "delete"]     # the repository library's writing methods

    [[tool.regression-linter.privacy.python]]        # a group of Python modules, read on its own
    name = "shop"
    root = "services/shop"                           # where its imports are found from
    folders = ["services/shop/shop"]
    reads = []                                       # other groups its types are read through
    annotations = "trusted"                          # or "untrusted": what an annotation that says nothing means
    kept = ["shop.ids.Ident"]                        # names whose values are never a person's words
    untyped = []
    logs = ["say"]                                   # a typed log line's method
    personal_types = []
    named_by = []
    records = []

    [[tool.regression-linter.structure.applications]]   # tells the structure measures where things live
    name = "shop"
    root = "services/shop"
    errors = "services/shop/shop/errors.py"
    domains = "services/shop/shop/domains.py"
    settings = "services/shop/shop/settings.py"
    other_settings = ["services/shop/shop/services.py"]  # its other settings files: the outside services', say

A migration's revision (a file in a `versions/` folder below `migrations/` or `alembic/`) and a file
`.gitattributes` marks `linguist-generated` are their generator's output: where a repository reads them, the
measures of what a person writes (duplicated lines, long functions, undocumented arguments, text filled with a
value, constants outside a settings file, dictionaries keyed by text, repeated constants, values read by a text key)
do not count them, and a revision may hold free functions as a script does.

With components named, `python -m regression_linter.quality.coupling_data` prints, as JSON, the coupling record of
the tree (each component's numbers, each boundary's crossings, the tables' and closed sets' edit sites, the
enumeration sites), each table's and closed set's edit sites with their files, and each production site with a
silent catch-all; with `--base REF`, what the working tree did since `REF`: each component's reach among the files on
both sides, the dependencies added and the files that joined a cycle group, the dependencies added across each
boundary, every number that moved with which way is better, and the silent catch-alls added. It judges nothing: a
repository holds the data against its own record and decides what fails.

## Languages

Python, TypeScript and Swift. Each has one config, its group in `regression_linter/settings.py` (`PYTHON`,
`TYPESCRIPT`, `SWIFT`): the suffixes of its files, what its tests are called, what of it is left out by default, and
the words its readers look for. What is one language's is written there and nowhere else.

Another language is its name in `Language` and its line in `CONFIGS` (`regression_linter/readers/languages.py`), and
its group in the settings. With those its files are read and counted, its tests are left out, and
`structure.text_key_reads`, which reads tokens alone, reads it. A measure that reads a language's syntax keeps one
reader for each language it reads, by the language: `LEXERS` for `structure.duplicated_lines`, `DEFAULTS` for
`structure.repeated_defaults`, `MODELS` for `structure.model_methods`, `LITERALS` for
`structure.literal_constants`, `UNIONS` for `structure.union_types`, `READERS` for `security.*`, `COMPONENTS` for `coupling.*`, and
`regex_constructors` in each language's group with `OPENERS` for `regexes.sites`, `READINGS` for `privacy.*`, and
`READERS` of `regression_linter.quality.reading_order` for `reading_order.*`. A language is read by
that measure once it has a reader there. The other metrics read Python's syntax tree.

## Research

`research/` holds one file for each metric that has its research written down, under the metric's name
(`research/structure.repeated_defaults.md`, `research/structure.model_methods.md`,
`research/structure.literal_constants.md`, `research/structure.union_types.md`; `research/duplication.md` is for all the `duplication.*` numbers,
`research/security.md` for all the `security.*` ones, `research/privacy.md` for all the `privacy.*` ones, and
`research/reading_order.md` for all the `reading_order.*` ones): what is counted, as an equation; why; the published work it rests on,
with the passages quoted and where each was read; the work that argues the other way; what other tools already
count; how it is read in each language; and what could not be verified.
`research/merged-changes.md` has the same for the merged changes that were not metrics.

## `regression_linter/quality/` and `quality/`

The tooling is from the repository it was written for. Each tool that is changed to run on any tree is its file in
`regression_linter/quality/`, under its own name, and there is no second copy of it:

- the parts `rlint` prints: `structure_ratchet.py`, `annotation_ratchet.py`, `dictionary_arguments.py`,
  `stdlib_logger_ratchet.py`, `regex_ratchet.py`, `type_variables.py`, `coupling_metrics.py`, and `dispersion.py`,
  `security.py` and `reading_order.py`, which are new here; and `privacy.py`, with the script its TypeScript is read by
  (`privacy_facts.mjs`), the tooling's privacy scan, its facts read from the settings and printed as data;
- what reads one change, or needs a repository's own tables, and is called from Python: `change_spread.py`,
  `made_of.py`, `change_profile.py` and `representation_count.py`;
- what those share: `floor_record.py` and `counts/` (its `__init__.py` and `registry.py`).

`regression_linter/` is the whole distribution, and the one name it installs: the command, the settings, the readers of
source files and these tools. `quality/`, at the root, is the rest of the tooling with that repository's records, kept
as it is there: nothing imports it, and it is in no wheel and no source distribution. A tool that is changed to run on
any tree moves into `regression_linter/quality/`.
