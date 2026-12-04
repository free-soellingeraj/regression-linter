# regression-linter

The regression linter is a CI tool that helps solve shotgun surgery and concept duplication.  The approach produces a set of metrics drawn from code quality and engineering literature that are related to specific antipatterns.  AI coding systems are better at regressing variables than they are at following if/then statements.  This library solves the problem of AI slop by providing a set of quantitative metrics the AI can use to attack anti-patterns in a more direct manner versus traditional linters and CI.

## Install

The package is installed from this repository by commit; it is not on PyPI. It needs Python 3.11 or newer and git.

    pip install "regression_linter @ git+<this repository's address>@<commit>"

## Use

Run it in a repository, as you would run `ruff check` or `flake8`:

    regression-linter                      # the repository the current folder is in
    regression-linter services/shop        # only the files under one folder
    regression-linter --json               # the whole of the data, as JSON
    regression-linter --write              # also save it as JSON files in regression/ at the repository's root
    regression-linter --write out          # ... or in another folder

`python -m regression_linter` is the same command. It gates nothing: it prints the numbers, and exits 0.

## The data

The command reads every file git tracks that is Python, TypeScript or Swift, once, and leaves out tests (by the
usual names and folders) and files `.gitattributes` marks `linguist-generated`. Each metric in the data has a
name, its total, its share in each file that holds any, and, where it is declared, what it is evidence of, the work
it is drawn from, how to drive it down, and what is no fix. The families:

| File | What it counts |
|---|---|
| `structure.json` | code shapes per module: lines in functions outside a class, duplicated lines, long functions, functions whose docstring leaves an argument out, calculations written inside a call, text filled with a value, constants outside a settings file, fixed values declared twice, dictionaries keyed by text, values read by a text key, dataclasses, imports below the top or of another form, and (with settings) models outside the domains file and raises of an error not in the errors file |
| `annotations.json` | functions, and those not fully annotated |
| `dictionaries.json` | parameters typed as a dictionary: with no shape, keyed by text, keyed by an id |
| `regexes.json` | calls that hand a pattern to a regex engine |
| `loggers.json` | modules that call the standard library's `logging.getLogger` |
| `type_variables.json` | type variables that tie nothing together |
| `coupling.json` | with settings: each component's propagation cost, cycles, reach and fan-in and fan-out |
| `files.json` | the folder read, how many files, and any Python file that did not parse |

From Python, `regression_linter.data.build(path)` returns the data and writes nothing, and
`regression_linter.data.write(data, folder)` saves the files. The two are separate: saving is the caller's choice.

## Keep the files in the repository

Commit `regression/` and run `regression-linter --write` before each commit. Then every pull request's diff shows
which numbers it moved, file by file. To compare two trees without committing anything, save each to its own folder
and run `git diff --no-index first/ second/`. This repository does both: `.github/workflows/quality.yml` runs the
tests and fails a pull request whose `regression/` is not what its tree makes.

## Settings

None are needed. A repository may say more in its `pyproject.toml`:

    [tool.regression-linter]
    exclude = ["vendor/", "web/lib/strings.ts"]      # files and folders left out

    [[tool.regression-linter.components]]            # adds coupling.json
    name = "shop"
    language = "python"
    folders = ["services/shop/shop"]
    import_roots = ["services/shop"]

    [[tool.regression-linter.structure.applications]]   # tells the structure measures where things live
    name = "shop"
    root = "services/shop"
    errors = "services/shop/shop/errors.py"
    domains = "services/shop/shop/domains.py"
    settings = "services/shop/shop/settings.py"

## `quality/`

`quality/` is the original tooling, as it runs in the repository it was written for, with that repository's records.
It is kept as it is; the measures in `regression_linter/measures/` are its scanning code, made to run on any tree.
