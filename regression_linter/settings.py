"""THE SETTINGS: the thresholds and choices of the code this distribution ships, and the values more than one place
reads, grouped by what reads them. A value one place reads is written in that place.

Each group is a frozen model with a default for each field, and one instance of it, read by name
(`from regression_linter.settings import STRUCTURE`, then `STRUCTURE.window`). What a repository may change is
which files are read (`[tool.regression-linter]` `exclude`, `extend-exclude`, `read` and `scripts`, over the default
list); the rest are the tool's own.

A LANGUAGE HAS ONE GROUP: `PYTHON`, `TYPESCRIPT`, `SWIFT`, each a `LanguageSettings`. What is one language's is in
its group and nowhere else: the suffixes of its files, what its tests are called, what of it is left out, and the
words its readers look for. `regression_linter.readers.languages` pairs each `Language` with its group, and the
code that is no one language's (the tree's reader, the default exclusion, what a source file is) reads every
group through that pairing. Another language is another group there.
"""
from __future__ import annotations

from regression_linter.quality.floor_record import Closed


class SettingsGroup(Closed):
    """One group of settings: frozen, and refusing a field it does not declare."""


class AnnotationsSettings(SettingsGroup):
    """The annotation measure."""
    #: Decorator attributes that make a function a FastAPI HTTP route, whose return annotation
    #: FastAPI reads as the response model. Websocket routes are deliberately absent.
    route_verbs: frozenset[str] = frozenset(
        {"get", "post", "put", "patch", "delete", "head", "options", "trace", "api_route"})


class ChangeFilesSettings(SettingsGroup):
    """How a change's files are classed."""
    #: A change over this many files is left out of the yardstick, as too wide to say anything of one change.
    widest: int = 200


class CouplingSettings(SettingsGroup):
    """The coupling gate."""
    #: How many of a cause's dependencies or files are named before the rest are counted.
    named: int = 12
    #: How many tables and how many closed sets `--sites` names, the most sites first.
    shown_sites: int = 10


class DictionariesSettings(SettingsGroup):
    """The dictionary-argument measure."""
    #: The names a dictionary type is written under.
    dictionaries: frozenset[str] = frozenset({"dict", "Dict", "Mapping", "MutableMapping", "OrderedDict", "defaultdict",
        "MappingProxyType"})


class ProfileSettings(SettingsGroup):
    """The profile of one change."""
    #: The description's section: its heading, and the start of its last line (`END`), by which a section written by
    #: any version is found.
    heading: str = "## Profile"
    end_mark: str = "<!-- the profile ends here"
    unnamed: str = "no model named"


class ReadingOrderSettings(SettingsGroup):
    """The reading order part: what its readers of every language share."""
    #: The name a value is given to be thrown away: giving it a value sets no name, and reads none.
    discarded: str = "_"
    #: The words a statement leaves its function with: an `if` whose block ends in one is an early exit.
    leaves: frozenset[str] = frozenset({"return", "throw"})
    #: The words that are, alone, the whole block of a narrowing.
    bare: frozenset[str] = frozenset({"return", "continue", "break"})
    #: The marks that give a value to a name already declared. Each but the plain one reads the name first.
    assigns: frozenset[str] = frozenset({"=", "+=", "-=", "*=", "/=", "%=", "**=", "??="})
    #: The marks a member's name follows.
    member_after: frozenset[str] = frozenset({".", "?."})
    #: Of the marks that carry a statement over a line break (`STRUCTURE.carries_on`), those that do not when they
    #: end a line: there they end a type (`var found: Item?`) or a label (`case .sent:`).
    ends_a_line: frozenset[str] = frozenset({"?", ":"})
    #: The words a loop begins with whose condition stands before its block.
    loops: frozenset[str] = frozenset({"for", "while"})
    #: The words that label the statements of a `switch`.
    labels: frozenset[str] = frozenset({"case", "default"})
    #: The words that open a clause after a block: what handles an error, and what runs whatever happens.
    handlers: frozenset[str] = frozenset({"catch", "finally"})
    #: The marks before which a name with brackets and a type after it is a value, not a function's head: the
    #: choice a condition makes (`ready ? sent(order) : {}`).
    chooses: frozenset[str] = frozenset({"?"})
    #: How many tokens a function's type parameters, or the words before a Swift body, are read over.
    reach: int = 64


class ReadingSettings(SettingsGroup):
    """How a tree is read, and what every area leaves out."""
    #: What the numbers leave out by default that is no one language's, as ruff's `exclude` is, by kind
    #: (`regression_linter.quality.table.LeftOut`): the folders of tests, and the folders of migrations. Each language
    #: adds its own tests and its files of declarations alone (`LanguageSettings`), and the files `.gitattributes`
    #: marks generated are left out too. A repository's `read` takes a kind back, for every part or for one; its
    #: `exclude` replaces all of it; its `extend-exclude` adds to it. What git ignores is never read: the tree is the
    #: files git tracks.
    tests_default: tuple[str, ...] = ("tests/", "test/", "testing/")
    migrations_default: tuple[str, ...] = ("migrations/",)


class RegexesSettings(SettingsGroup):
    """The regex-site measure."""
    #: The `re`/`regex` functions that take a pattern. `escape` authors nothing; `purge` takes none.
    re_funcs: frozenset[str] = frozenset(
        {"compile", "search", "match", "fullmatch", "findall", "finditer", "sub", "subn", "split"})
    #: The modules whose functions above are regex engines.
    re_modules: frozenset[str] = frozenset({"re", "regex"})
    #: A pattern longer than this is cut in the key and suffixed with a digest of the whole.
    key_pattern_chars: int = 60
    #: How many imports deep a constant handed to a regex engine is followed to the text it is bound to.
    resolve_depth: int = 3
    #: What a site with no named block around it is placed in.
    module_scope: str = "<module>"
    #: The brackets a call's argument may hold, and those of them that open one; a closing one, or the separator,
    #: outside every bracket ends the argument.
    brackets: frozenset[str] = frozenset("()[]{}")
    opening: frozenset[str] = frozenset("([{")
    separator: str = ","


class RepresentationsSettings(SettingsGroup):
    """The representation count."""
    #: A declaration represents a table when it shares at least this many of its columns...
    at_least: int = 3
    #: ...and the fields that meet one are at least this part of its own.
    share: float = 0.6
    #: Declarations of one language have the same fields when they declare the same set of this many or more: two
    #: fields are too often a common pair (`name` and `version`) to say two types are one.
    same_at_least: int = 3
    #: The names a Python tuple type is written under: `tuple[X, ...]` yields `X`, and `tuple[A, B]` is unpacked by
    #: position.
    tuples: frozenset[str] = frozenset({"tuple", "Tuple"})


class SecurityWords(SettingsGroup):
    """What one language's reader of the security part looks for. A name is written as the reader meets it:
    `subprocess.run`, a call by the name the file's imports give it; `eval`, a call the language gives every file;
    `.execute`, a call by its last name alone, whatever it is called on; `.write(to:`, a call whose first argument
    has that label (Swift); and `verify=`, a keyword, a property or a member given a value."""
    #: What runs a program. The command is the call's first argument, or the value given.
    run: frozenset[str] = frozenset()
    #: What makes code from data, builds objects from it, or looks code up by a name (an import, an attribute, a
    #: class). The data or the name is the first argument.
    evaluate: frozenset[str] = frozenset()
    #: What writes, moves or deletes a file. The path is the first argument.
    write: frozenset[str] = frozenset()
    #: What hands a statement to a database. The statement is the first argument.
    query: frozenset[str] = frozenset()
    #: What draws markup, or opens a link. The markup or the link is the first argument, or the value given.
    draw: frozenset[str] = frozenset()
    #: Of all those, what counts only where the value is not written out in the call: a statement, a link's
    #: address, a name that code is looked up by.
    unless_written_out: frozenset[str] = frozenset()
    #: What turns a certificate check off: a call, or a name given one of `off`.
    unverified: frozenset[str] = frozenset()
    off: frozenset[str] = frozenset()
    #: Where the value stands when it is not the first argument: the second; every argument; what the call is
    #: made on.
    second: frozenset[str] = frozenset()
    every: frozenset[str] = frozenset()
    receiver: frozenset[str] = frozenset()
    #: What brings a value in from outside the program, by where it comes from: a call, or a name read.
    network: frozenset[str] = frozenset()
    file: frozenset[str] = frozenset()
    environment: frozenset[str] = frozenset()
    command_line: frozenset[str] = frozenset()
    standard_input: frozenset[str] = frozenset()
    request: frozenset[str] = frozenset()
    #: Of those, the calls that hand back something to read from (a connection, an open file): a call made on a
    #: name bound to one reads from outside, and carries nothing of its own arguments.
    handles: frozenset[str] = frozenset()
    #: The calls whose result carries nothing of their arguments: a number, a truth value, a quoted text.
    cleans: frozenset[str] = frozenset()
    #: The calls that pick one of what they are made on by their first argument: the result carries what they are
    #: made on, never the key.
    chooses: frozenset[str] = frozenset()
    #: What opens and closes code inside a string of the language; empty where its reader is handed the code apart
    #: (Python's syntax, Swift's stripped text).
    opens_code: str = ""
    closes_code: str = ""


class SecuritySettings(SettingsGroup):
    """The security part: each language's words, and what its readers share."""
    #: The letters of a mode that open a file to write it (`open(path, "w")`).
    writing: frozenset[str] = frozenset("wax+")
    #: The loaders that make `yaml.load` build plain data only: a call that names one evaluates nothing.
    plain_loaders: frozenset[str] = frozenset({"SafeLoader", "CSafeLoader", "BaseLoader", "CBaseLoader"})
    #: The Python types a parameter is annotated with when it is the command line, or a request.
    command_line_types: frozenset[str] = frozenset({"argparse.Namespace"})
    request_types: frozenset[str] = frozenset({
        "fastapi.Request", "starlette.requests.Request", "flask.Request", "django.http.HttpRequest",
        "aiohttp.web.Request"})
    #: Swift's property wrappers for a command line's arguments (swift-argument-parser).
    command_line_wrappers: frozenset[str] = frozenset({"Argument", "Option", "Flag"})
    #: The words a token reader never takes for a name that carries a value.
    not_names: frozenset[str] = frozenset({
        "true", "false", "null", "nil", "undefined", "new", "await", "async", "try", "typeof", "void", "as", "is",
        "in", "of", "let", "var", "const", "return", "throw", "throws", "rethrows", "if", "else", "guard", "for",
        "while", "switch", "case", "default", "function", "func", "self", "this", "super", "inout", "some", "any",
        "instanceof", "delete", "yield", "where", "do", "catch", "defer", "static", "private", "public",
        "protected", "readonly", "export", "import", "class", "struct", "enum", "extension", "init"})
    #: The names a method's own object goes by.
    own: frozenset[str] = frozenset({"self", "cls", "this"})
    #: The words that open a type's body, and those that open another declaration before a body was found.
    type_words: frozenset[str] = frozenset({
        "class", "struct", "enum", "actor", "extension", "interface", "protocol", "namespace"})
    declares: frozenset[str] = frozenset({"func", "var", "let", "init", "case", "typealias", "import"})
    #: The decorator that makes a Python function a command of a command line (click, typer): `<anything>.command`.
    command_decorators: frozenset[str] = frozenset({"command"})
    python: SecurityWords = SecurityWords(
        run=frozenset({
            "subprocess.run", "subprocess.call", "subprocess.check_call", "subprocess.check_output",
            "subprocess.Popen", "subprocess.getoutput", "subprocess.getstatusoutput", "os.system", "os.popen",
            "os.execv", "os.execve", "os.execvp", "os.execvpe", "os.execl", "os.execle", "os.execlp", "os.execlpe",
            "os.spawnv", "os.spawnve", "os.spawnvp", "os.spawnvpe", "os.spawnl", "os.spawnle", "os.spawnlp",
            "os.spawnlpe", "os.posix_spawn", "os.posix_spawnp", "os.startfile", "pty.spawn",
            "asyncio.create_subprocess_exec", "asyncio.create_subprocess_shell"}),
        evaluate=frozenset({
            "eval", "exec", "compile", "pickle.load", "pickle.loads", "pickle.Unpickler", "marshal.load",
            "marshal.loads", "shelve.open", "dill.load", "dill.loads", "jsonpickle.decode", "yaml.load",
            "yaml.load_all", "yaml.unsafe_load", "yaml.full_load", "runpy.run_path", "runpy.run_module", "getattr",
            "__import__", "importlib.import_module"}),
        write=frozenset({
            "open", "io.open", ".write_text", ".write_bytes", ".unlink", ".rmdir", ".mkdir", "os.remove",
            "os.unlink", "os.rmdir", "os.mkdir", "os.makedirs", "os.removedirs", "os.rename", "os.replace",
            "shutil.rmtree", "shutil.copy", "shutil.copy2", "shutil.copyfile", "shutil.copytree", "shutil.move"}),
        query=frozenset({".execute", ".executemany", ".executescript", "sqlalchemy.text"}),
        draw=frozenset({
            "markupsafe.Markup", "flask.Markup", "jinja2.Markup", "django.utils.safestring.mark_safe",
            "django.utils.html.format_html", "flask.render_template_string", "webbrowser.open"}),
        unless_written_out=frozenset({
            "getattr", "__import__", "importlib.import_module", ".execute", ".executemany", ".executescript",
            "sqlalchemy.text", "webbrowser.open"}),
        unverified=frozenset({
            "ssl._create_unverified_context", "verify=", "check_hostname=", "verify_mode=", "verify_ssl=",
            "cert_reqs="}),
        off=frozenset({"False", "CERT_NONE"}),
        second=frozenset({"getattr"}),
        every=frozenset({
            "os.execv", "os.execve", "os.execvp", "os.execvpe", "os.execl", "os.execle", "os.execlp", "os.execlpe",
            "os.spawnv", "os.spawnve", "os.spawnvp", "os.spawnvpe", "os.spawnl", "os.spawnle", "os.spawnlp",
            "os.spawnlpe", "os.posix_spawn", "os.posix_spawnp", "asyncio.create_subprocess_exec", "os.rename",
            "os.replace", "shutil.copy", "shutil.copy2", "shutil.copyfile", "shutil.copytree", "shutil.move"}),
        receiver=frozenset({".write_text", ".write_bytes", ".unlink", ".rmdir", ".mkdir"}),
        network=frozenset({
            "urllib.request.urlopen", "urllib.request.build_opener", "urllib.request.urlretrieve",
            "http.client.HTTPConnection", "http.client.HTTPSConnection", "socket.socket",
            "socket.create_connection", "requests.get", "requests.post", "requests.put", "requests.patch",
            "requests.delete", "requests.head", "requests.request", "requests.Session", "httpx.get", "httpx.post",
            "httpx.put", "httpx.patch", "httpx.delete", "httpx.request", "httpx.Client", "httpx.AsyncClient",
            "aiohttp.ClientSession", "urllib3.PoolManager", "websockets.connect", ".recv", ".recvfrom"}),
        file=frozenset({"open", "io.open", ".read_text", ".read_bytes", "fileinput.input"}),
        environment=frozenset({"os.environ", "os.environb", "os.getenv", "os.getenvb"}),
        command_line=frozenset({
            "sys.argv", ".parse_args", ".parse_known_args", ".parse_intermixed_args", "click.get_current_context"}),
        standard_input=frozenset({"input", "sys.stdin", "getpass.getpass"}),
        request=frozenset({"flask.request"}),
        handles=frozenset({
            "open", "io.open", "urllib.request.urlopen", "urllib.request.build_opener",
            "http.client.HTTPConnection", "http.client.HTTPSConnection", "socket.socket",
            "socket.create_connection", "requests.Session", "httpx.Client", "httpx.AsyncClient",
            "aiohttp.ClientSession", "urllib3.PoolManager", "websockets.connect"}),
        cleans=frozenset({
            "int", "float", "bool", "len", "isinstance", "hash", "shlex.quote", "urllib.parse.quote",
            "urllib.parse.quote_plus", "html.escape", "markupsafe.escape", "uuid.UUID", "ipaddress.ip_address"}),
        chooses=frozenset({".get", ".pop", ".setdefault"}))
    typescript: SecurityWords = SecurityWords(
        run=frozenset({
            "child_process.exec", "child_process.execSync", "child_process.spawn", "child_process.spawnSync",
            "child_process.execFile", "child_process.execFileSync", "child_process.fork", "execa.execa",
            "execa.execaSync", "execa.execaCommand", "shelljs.exec", "Bun.spawn", "Bun.spawnSync", "Deno.run",
            "Deno.Command"}),
        evaluate=frozenset({
            "eval", "Function", "vm.runInNewContext", "vm.runInThisContext", "vm.runInContext", "vm.Script",
            "vm.compileFunction", "require", "import"}),
        write=frozenset({
            "fs.writeFile", "fs.writeFileSync", "fs.appendFile", "fs.appendFileSync", "fs.createWriteStream",
            "fs.rm", "fs.rmSync", "fs.unlink", "fs.unlinkSync", "fs.rmdir", "fs.rmdirSync", "fs.mkdir",
            "fs.mkdirSync", "fs.rename", "fs.renameSync", "fs.copyFile", "fs.copyFileSync", "fs.cp", "fs.cpSync",
            "fs/promises.writeFile", "fs/promises.appendFile", "fs/promises.rm", "fs/promises.unlink",
            "fs/promises.rmdir", "fs/promises.mkdir", "fs/promises.rename", "fs/promises.copyFile",
            "fs/promises.cp", "Deno.writeTextFile", "Deno.writeFile", "Deno.remove", "Bun.write"}),
        query=frozenset({".query", ".execute", ".$queryRawUnsafe", ".$executeRawUnsafe"}),
        draw=frozenset({
            "dangerouslySetInnerHTML=", ".innerHTML=", ".outerHTML=", "document.write", "document.writeln",
            ".insertAdjacentHTML", "href=", ".href=", "window.open", "location.assign", "location.replace"}),
        unless_written_out=frozenset({
            "require", "import", ".query", ".execute", ".$queryRawUnsafe", ".$executeRawUnsafe", "href=", ".href=",
            "window.open", "location.assign", "location.replace"}),
        unverified=frozenset({"rejectUnauthorized=", "strictSSL=", ".NODE_TLS_REJECT_UNAUTHORIZED="}),
        off=frozenset({"false", "0"}),
        second=frozenset({".insertAdjacentHTML"}),
        every=frozenset({
            "child_process.spawn", "child_process.spawnSync", "child_process.execFile",
            "child_process.execFileSync", "child_process.fork", "execa.execa", "execa.execaSync", "Bun.spawn",
            "Bun.spawnSync", "Deno.Command", "fs.rename", "fs.renameSync", "fs.copyFile", "fs.copyFileSync",
            "fs.cp", "fs.cpSync", "fs/promises.rename", "fs/promises.copyFile", "fs/promises.cp"}),
        network=frozenset({
            "fetch", "axios", "axios.get", "axios.post", "axios.put", "axios.patch", "axios.delete",
            "axios.request", "http.get", "http.request", "https.get", "https.request", "XMLHttpRequest",
            "WebSocket", "EventSource", "got", "ky"}),
        file=frozenset({
            "fs.readFile", "fs.readFileSync", "fs.createReadStream", "fs/promises.readFile", "Deno.readTextFile",
            "Deno.readFile", "Bun.file"}),
        environment=frozenset({"process.env", "Deno.env", "Bun.env", "import.meta.env"}),
        command_line=frozenset({"process.argv", "Deno.args", "Bun.argv", "util.parseArgs", ".opts"}),
        standard_input=frozenset({"process.stdin", "prompt", "readline.createInterface"}),
        request=frozenset({
            "req.body", "req.query", "req.params", "req.headers", "req.cookies", "req.url", "request.body",
            "request.query", "request.params", "request.headers", "request.cookies", "request.url",
            "request.json", "request.text", "request.formData", "location.search", "location.hash",
            "location.href", "window.location", "document.location", "document.URL", "document.referrer",
            "document.cookie", "useSearchParams", "useParams"}),
        cleans=frozenset({
            "Number", "parseInt", "parseFloat", "Boolean", "encodeURIComponent", "DOMPurify.sanitize"}),
        chooses=frozenset({".get", ".at"}),
        opens_code="${", closes_code="}")
    swift: SecurityWords = SecurityWords(
        run=frozenset({
            ".executableURL=", ".launchPath=", ".arguments=", "Process.run", "Process.launchedProcess",
            "NSTask.launchedTask", "system", "popen", "posix_spawn", "posix_spawnp", "execv", "execvp", "execve"}),
        evaluate=frozenset({
            "NSExpression(format:", "NSPredicate(format:", "NSAppleScript(source:", ".evaluateJavaScript",
            ".evaluateScript", "NSKeyedUnarchiver.unarchiveObject", "NSKeyedUnarchiver.unarchiveObject(with:",
            "NSKeyedUnarchiver.unarchiveObject(withFile:", "NSKeyedUnarchiver.unarchiveTopLevelObjectWithData",
            "dlopen", "NSClassFromString", "NSSelectorFromString", "dlsym"}),
        write=frozenset({
            ".write(to:", ".write(toFile:", ".createFile(atPath:", ".removeItem(at:", ".removeItem(atPath:",
            ".moveItem(at:", ".moveItem(atPath:", ".copyItem(at:", ".copyItem(atPath:", ".createDirectory(at:",
            ".createDirectory(atPath:", ".replaceItemAt"}),
        query=frozenset({
            "sqlite3_exec", "sqlite3_prepare", "sqlite3_prepare_v2", "sqlite3_prepare_v3", ".execute(sql:",
            ".executeQuery", ".executeUpdate"}),
        draw=frozenset({
            ".loadHTMLString", "NSWorkspace.shared.open", "UIApplication.shared.open", "openURL",
            "Link(destination:"}),
        unless_written_out=frozenset({
            "dlopen", "NSClassFromString", "NSSelectorFromString", "dlsym", "sqlite3_exec", "sqlite3_prepare",
            "sqlite3_prepare_v2", "sqlite3_prepare_v3", ".execute(sql:", ".executeQuery", ".executeUpdate",
            "NSWorkspace.shared.open", "UIApplication.shared.open", "openURL", "Link(destination:"}),
        unverified=frozenset({
            "URLCredential(trust:", "SecTrustSetExceptions", "DisabledTrustEvaluator", ".validatesDomainName=",
            ".validatesCertificateChain="}),
        off=frozenset({"false"}),
        second=frozenset({
            "sqlite3_exec", "sqlite3_prepare", "sqlite3_prepare_v2", "sqlite3_prepare_v3", "posix_spawn",
            "posix_spawnp", "dlsym"}),
        every=frozenset({
            "Process.run", "Process.launchedProcess", "NSTask.launchedTask", "execv", "execvp", "execve",
            ".moveItem(at:", ".moveItem(atPath:", ".copyItem(at:", ".copyItem(atPath:"}),
        network=frozenset({
            "URLSession.shared", "URLSession", ".dataTask", ".downloadTask", ".webSocketTask", "NWConnection"}),
        file=frozenset({
            "String(contentsOfFile:", "String(contentsOf:", "Data(contentsOf:", ".contents(atPath:",
            "NSDictionary(contentsOfFile:", "NSArray(contentsOfFile:", "FileHandle(forReadingAtPath:",
            "FileHandle(forReadingFrom:"}),
        environment=frozenset({"ProcessInfo.processInfo.environment", "getenv"}),
        command_line=frozenset({"CommandLine.arguments", "ProcessInfo.processInfo.arguments"}),
        standard_input=frozenset({"readLine", "FileHandle.standardInput"}),
        request=frozenset({".queryItems"}),
        cleans=frozenset({"Int", "Double", "Bool", "UUID"}))


class SourcesSettings(SettingsGroup):
    """What a source file is, besides the code and the tests of each language (`LanguageSettings`)."""
    #: Code by suffix, in no language the linter reads. Prose (`.md`, `.txt`) and configuration (`.json`, `.toml`,
    #: `.yaml`, `.hcl`, `.conf`) are not source.
    source_rule_suffixes: frozenset[str] = frozenset({".cjs", ".mts", ".sh", ".tf", ".tftpl", ".sql", ".css", ".html",
        ".mako"})
    #: A test in any language, as patterns (`regression_linter.quality.table.Exclusion`): a file in a folder of tests,
    #: or named so.
    source_rule_tests: tuple[str, ...] = ("tests/", "test_*", "*_test.sh", "*.test.mjs")


class SourceGraphSettings(SettingsGroup):
    """The readers of source files."""
    quotes: str = "\"'`"
    #: How many texts `Comments.strip_c` keeps its answer for: every TypeScript and Swift file of two
    #: trees (a change's base and its head), each read with its strings and without.
    stripped_kept: int = 2048
    #: The words after which a `[` opens a literal: after any other word it subscripts what the word names.
    literal_after: frozenset[str] = frozenset({"return", "in", "of", "case", "await", "yield", "throw", "try", "else",
        "where", "is"})
    #: The marks after which a `[` subscripts or types what stands before it (`x[0]`, `f()[0]`, `x?[0]`).
    subscript_after: frozenset[str] = frozenset({")", "]", "?", "!", "."})
    #: The marks a subject of a comparison is written with, between its words (`self.kind`, `a?.b`).
    subject_marks: frozenset[str] = frozenset({".", "?", "!"})
    #: The words that leave a Swift or TypeScript arm other than by raising: one anywhere in an arm makes
    #: it silent, even inside a closure or a loop of its own.
    escaping: frozenset[str] = frozenset({"return", "break", "continue", "fallthrough"})


class SpreadSettings(SettingsGroup):
    """The scorecard of one change."""
    #: How many recent merges the yardstick reads, and how many processes read them.
    history: int = 200
    workers: int = 4
    #: How long a Swift or TypeScript place's line may be, shown as its name.
    shown_line: int = 72


class StructureSettings(SettingsGroup):
    """The structure measures' thresholds and the names they read."""
    #: A duplicated block is at least this many significant lines (plan §6.3, step 5) ...
    window: int = 6
    #: ... and at least this many tokens, so a run of one-word lines is not a copy.
    min_tokens: int = 30
    #: How much of an expression a finding quotes.
    quoted: int = 60
    #: A duplicated block, or a repeated constant, names at most this many of the other places it occurs.
    partners: int = 3
    #: The folders whose `versions/` folder holds a migration's revisions, which its tool writes
    #: (`Source.is_revision`).
    migration_folders: frozenset[str] = frozenset({"migrations", "alembic"})
    #: The folder of a migration's revisions, below one of `migration_folders`.
    migration_versions: str = "versions"
    #: The qualified names a model descends from. A first-party subclass of a model is a model.
    model_roots: frozenset[str] = frozenset({
        "pydantic.BaseModel", "pydantic.main.BaseModel", "pydantic.RootModel",
        "pydantic.root_model.RootModel", "typing.TypedDict", "typing_extensions.TypedDict",
        "typing.NamedTuple", "typing_extensions.NamedTuple"})
    #: The qualified names an enum descends from.
    enum_roots: frozenset[str] = frozenset({"enum.Enum", "enum.StrEnum", "enum.IntEnum", "enum.Flag", "enum.IntFlag"})
    #: The classes written in lower case that a fixed value is built with; any other class is in CapWords (PEP 8).
    lower_case_types: frozenset[str] = frozenset({
        "builtins.frozenset", "builtins.set", "builtins.tuple", "builtins.list", "builtins.dict", "builtins.bytes",
        "builtins.int", "builtins.float", "builtins.complex", "builtins.str", "builtins.bool", "builtins.range",
        "datetime.timedelta", "datetime.date", "datetime.datetime", "datetime.time", "datetime.timezone"})
    template_fill: str = "${"
    #: In Swift and TypeScript, what a subscript's `[` follows: the end of an expression. A word after which `[` opens a
    #: list instead is no end of one.
    ends_an_expression: frozenset[str] = frozenset({")", "]", "?", "!"})
    opens_a_list_after: frozenset[str] = frozenset({"return", "in", "of", "case", "yield", "await", "throw", "else",
        "typeof", "void", "new", "try", "as", "is", "extends", "keyof", "satisfies"})
    builtin_prefix: str = "builtins."
    #: Plan §6.3, step 5: a window with none of these is data, not code. `=` counts only as an
    #: assignment (outside any bracket), so a table of calls with keyword arguments stays data.
    logic_words: frozenset[str] = frozenset({"if", "for", "while", "return", "await", "raise", "try", "with", "yield",
        "match", "case", "else", "elif", "except", "catch"})
    logic_operators: frozenset[str] = frozenset({"+=", "=>"})
    assignment: str = "="
    string_token: str = "S"
    number_token: str = "N"
    #: The most lines a function's body runs to before it is long.
    long_functions_most: int = 25
    #: The histogram's bins, each by the most lines it holds; a last bin holds every longer function.
    long_functions_bins: tuple[int, ...] = (5, 10, 15, 25, 50, 100)
    #: The smallest number, and the fewest characters of text, that do not repeat by coincidence.
    repeated_constants_large: int = 10_000
    repeated_constants_long: int = 6
    #: In Swift and TypeScript, the operators that take something on their other side: one that ends a line, or
    #: begins the next, carries the statement over the line break.
    carries_on: frozenset[str] = frozenset({"=", ",", ".", "?.", "+", "-", "*", "/", "|", "&", "||", "&&", "??", ":",
        "=>", "?"})


class LanguageSettings(SettingsGroup):
    """One language the linter reads: what every language says of itself, and all that the code which is no one
    language's reads of it. A language's own group adds the words and choices only its own readers read."""
    #: The files measured as the language, by suffix.
    suffixes: tuple[str, ...]
    #: The other suffixes its code is written under: read as the language where a change is read, never measured.
    also_code: tuple[str, ...] = ()
    #: What its test runner calls a test, as patterns of the file's name. None, and every file of the language under
    #: a folder a repository names as its tests is one.
    tests: tuple[str, ...] = ()
    #: Its other tests, their helpers and their folders, as patterns.
    also_tests: tuple[str, ...] = ()
    #: Its files that only declare what other code holds, with no code of their own, as patterns: left out by
    #: default.
    declarations: tuple[str, ...] = ()
    #: The names a call of which builds a regex from its first argument, the pattern.
    regex_constructors: tuple[str, ...] = ()

    @property
    def code(self) -> tuple[str, ...]:
        """Every suffix its code is written under."""
        return (*self.suffixes, *self.also_code)

    @property
    def every_test(self) -> tuple[str, ...]:
        """Every pattern a test of it, or a test's helper, is named by."""
        return (*self.tests, *self.also_tests)


class PythonSettings(LanguageSettings):
    """Python: read through its syntax tree (`ast`)."""
    #: The suffix of a module's file.
    module: str = ".py"
    suffixes: tuple[str, ...] = (module,)
    tests: tuple[str, ...] = ("test_*.py",)
    also_tests: tuple[str, ...] = ("*_test.py", "conftest.py")
    #: The file that makes a folder a package.
    package: str = "__init__.py"
    #: What a component of it leaves out, as patterns of the whole path: its tests and their helpers, and its
    #: migrations.
    component_left_out: tuple[str, ...] = ("*/tests/*", "*/test_*.py", "*/conftest.py", "*/migrations/*")
    #: The functions a catch-all raises through by name (`CatchAll.LOUD`): `typing.assert_never`. A `raise` statement
    #: is read from the syntax tree; any other function that raises is not known.
    raising: frozenset[str] = frozenset({"assert_never"})
    #: What a union of types is written with besides `|`: `Union[A, B]`, and `Optional[A]`, which is `A | None`.
    union_makers: frozenset[str] = frozenset({"Union"})
    optional_makers: frozenset[str] = frozenset({"Optional"})
    #: What holds values where a type is expected (`Literal["a", "b"]`), and what holds one type and then notes on
    #: it (`Annotated[A, note]`).
    value_types: frozenset[str] = frozenset({"Literal"})
    noted_types: frozenset[str] = frozenset({"Annotated"})
    #: What marks an assignment as a type's other name (`Either: TypeAlias = A | B`). The syntax tree's node for a
    #: `type` statement has the same name.
    alias_mark: str = "TypeAlias"


class SwiftSettings(LanguageSettings):
    """Swift: read through its tokens."""
    suffixes: tuple[str, ...] = (".swift",)
    also_tests: tuple[str, ...] = ("Tests/", "*Tests.swift")
    regex_constructors: tuple[str, ...] = ("Regex", "NSRegularExpression")
    #: Its words for a function (only `func` is followed by a name) and for a type.
    functions: frozenset[str] = frozenset({"func", "init", "deinit", "subscript"})
    types: frozenset[str] = frozenset({"class", "struct", "enum", "actor", "extension", "protocol"})
    #: The words that may stand before a declaration's keyword, besides its attributes.
    modifiers: frozenset[str] = frozenset({"public", "package", "internal", "open", "private", "fileprivate", "final",
        "nonisolated", "static", "lazy", "dynamic", "override", "mutating", "nonmutating", "indirect", "convenience",
        "required", "weak", "unowned", "optional"})
    #: What opens and closes a string of several lines.
    block_string: str = '"""'
    #: How many tokens a `for` loop's pattern, or a closure's signature before its `in`, is read over.
    signature_reach: int = 64
    #: The keyword a closed set is declared again with (`enum Label: String { … }`).
    set_keyword: str = "enum"
    #: The words a stored property is declared with, and those that make a member its type's own, not each value's.
    storing: frozenset[str] = frozenset({"let", "var"})
    own: frozenset[str] = frozenset({"static", "class"})
    #: What a default is written as when it says that nothing is given, besides empty text.
    nothing: frozenset[str] = frozenset({"nil", "[]", "[:]"})
    #: The words after which a value is no longer the literal alone (`"post" as NSString`), and the builtins that
    #: make a collection of the one display they are handed.
    value_ends: frozenset[str] = frozenset({"as"})
    collection_makers: frozenset[str] = frozenset({"Set", "Array"})
    #: The word an enumeration's cases are declared with: one that carries a value has `(` after its name.
    case_word: str = "case"
    #: In a type's heading, the token after which it lists what it descends from, and the word that ends the list.
    bases_after: str = ":"
    bases_until: str = "where"
    #: What makes a type a data model: the protocols it is coded from and to outside data by, and SwiftData's macro.
    model_roots: frozenset[str] = frozenset({"Codable", "Decodable", "Encodable"})
    model_marks: frozenset[str] = frozenset({"Model"})
    #: The members of a data model that are run for it: by a coder (`encode(to:)`), and by Swift's own protocols
    #: for hashing and printing (`hash(into:)`, `description`).
    model_runs: frozenset[str] = frozenset({"encode", "hash", "description", "debugDescription"})
    #: The words that begin a stored property's observers: a `var` whose braces hold one is not computed.
    observers: frozenset[str] = frozenset({"didSet", "willSet"})
    #: Where Apple's Swift OpenAPI generator puts each closed set: the OpenAPI document's `components.schemas`, as
    #: `Components.Schemas.<Set>`.
    generated_sets: tuple[str, ...] = ("Components", "Schemas")
    #: The words a block follows with nothing between; of them, the loop whose condition follows its block.
    blocks: frozenset[str] = frozenset({"do", "repeat", "defer"})
    repeats: str = "repeat"
    #: The statement that leaves its scope unless its condition holds, and the word its block follows.
    leaving: str = "guard"
    unless: str = "else"
    #: What stands for no value.
    absent: frozenset[str] = frozenset({"nil"})
    #: The type that only says what other types hold: its body has no code.
    bodiless: str = "protocol"
    #: The marks a line of the compiler's own, and a declaration's attribute, begin with.
    directive: str = "#"
    attribute: str = "@"
    #: The word that may stand before a declaration in a function, besides `modifiers`.
    concurrent: str = "async"
    #: The word that ends a loop's pattern, and a closure's parameters.
    pattern_end: str = "in"


class TypeScriptSettings(LanguageSettings):
    """TypeScript: read through its tokens."""
    suffixes: tuple[str, ...] = (".ts", ".tsx")
    also_code: tuple[str, ...] = (".js", ".mjs")
    tests: tuple[str, ...] = ("*.test.ts", "*.test.tsx")
    also_tests: tuple[str, ...] = ("__tests__/", "*.spec.ts", "*.spec.tsx")
    #: Its type declaration files.
    declarations: tuple[str, ...] = ("*.d.ts",)
    regex_constructors: tuple[str, ...] = ("RegExp",)
    #: The word that declares a function, its name after it.
    functions: frozenset[str] = frozenset({"function"})
    #: The other suffixes an import's specifier may leave off: tried after `suffixes` and before `also_code`,
    #: TypeScript's own order.
    also_resolved: tuple[str, ...] = (".d.ts", ".mts")
    #: The web's one path alias (`tsconfig.json` `paths`), and what it stands for.
    alias: str = "@/"
    #: Its words for a type.
    types: frozenset[str] = frozenset({"class", "interface", "enum"})
    #: The keywords that open a top-level statement: where one declaration's text ends at the latest, when it has no
    #: semicolon.
    statements: frozenset[str] = frozenset({"export", "import", "type", "const", "let", "var", "function", "interface",
        "class", "enum", "declare", "async"})
    statement_end: str = ";"
    #: The declarations whose text can hold a closed set's members.
    holding: frozenset[str] = frozenset({"type", "const", "let", "var", "enum"})
    #: Its reserved and contextual keywords. One is a name where it is a member's: after an access, or before a
    #: key's colon.
    keywords: frozenset[str] = frozenset({
        "abstract", "as", "async", "await", "break", "case", "catch", "class", "const", "continue", "debugger",
        "declare", "default", "delete", "do", "else", "enum", "export", "extends", "false", "finally", "for", "from",
        "function", "if", "implements", "import", "in", "infer", "instanceof", "interface", "is", "keyof", "let",
        "namespace", "new", "null", "of", "private", "protected", "public", "readonly", "return", "satisfies", "static",
        "super", "switch", "this", "throw", "true", "try", "type", "typeof", "undefined", "unique", "var", "void",
        "while", "with", "yield"})
    #: The words after which a `(` opens a condition, not a declaration's parameters.
    conditions: frozenset[str] = frozenset({"if", "for", "while", "switch", "catch", "with"})
    #: The words that declare a variable: a bracket after one takes a value apart.
    declaring: frozenset[str] = frozenset({"const", "let", "var"})
    #: The words whose `{` holds a shape or a list of names, where nothing is given a default.
    shapes: frozenset[str] = frozenset({"interface", "type", "enum", "namespace", "declare"})
    #: What a default is written as when it says that nothing is given, besides empty text.
    nothing: frozenset[str] = frozenset({"null", "undefined", "[]", "{}", "new Map()", "new Set()", "new Array()"})
    #: The words after which a value is no longer the literal alone (`[".ts"] as const`), and the builtins that make
    #: a collection of the one display they are handed (`new Set([".ts"])`).
    value_ends: frozenset[str] = frozenset({"as", "satisfies"})
    collection_makers: frozenset[str] = frozenset({"Set"})
    #: The word a type is given another name with (`type Either = A | B`), and what a name is followed by where
    #: it may be left out or is surely given (`a?: A`, `a!: A`).
    alias_word: str = "type"
    name_marks: frozenset[str] = frozenset({"?", "!"})
    #: In a union, what stands for no value (`A | null` is an `A` that may be missing), and the words that are
    #: values where a type is expected.
    absent: frozenset[str] = frozenset({"null", "undefined"})
    truths: frozenset[str] = frozenset({"true", "false"})
    #: Reading back from a `|`: the keywords a type may be written with, the operators a type is written with
    #: (the arrow of a function's type among them), and those one member of a union is written with. Any other
    #: keyword or operator is a value's.
    type_words: frozenset[str] = frozenset({"abstract", "false", "infer", "is", "keyof", "new", "null", "readonly",
        "this", "true", "typeof", "undefined", "unique", "void"})
    arrow: str = "=>"
    type_marks: frozenset[str] = frozenset({",", "|", "&", arrow, "(", "[", "<", ".", "-"})
    member_marks: frozenset[str] = frozenset({"&", ".", "-"})
    #: The tokens after which a `{` may open a type written in braces; after any other it opens a body.
    shape_after: frozenset[str] = frozenset({":", "=", "|", "&", ",", "<", "(", "["})
    #: What ends the part of a list that a `:` is read back through for a condition's `?`.
    choice_ends: frozenset[str] = frozenset({",", ";"})
    #: The words a type that holds a method's body is declared with; in its heading, the word after which it lists
    #: what it descends from, and the word that ends the list.
    holding_methods: frozenset[str] = frozenset({"class"})
    bases_after: str = "extends"
    bases_until: str = "implements"
    #: The words that may stand before `class`, and before a class's member.
    class_words: frozenset[str] = frozenset({"export", "default", "abstract", "declare"})
    member_words: frozenset[str] = frozenset({"public", "private", "protected", "static", "readonly", "async",
        "override", "abstract", "declare", "accessor", "get", "set"})
    #: The libraries whose decorators make a class a data model: it is validated, transformed or stored by them.
    model_modules: frozenset[str] = frozenset({"class-validator", "class-transformer", "typeorm"})
    #: The members of a data model that are run for it: its constructor, and what JavaScript itself calls.
    model_runs: frozenset[str] = frozenset({"constructor", "toJSON", "toString", "valueOf"})
    #: Where openapi-typescript puts each closed set: the OpenAPI document's `components.schemas`, so the set's own
    #: type is `components['schemas']['<Set>']`.
    generated_sets: str = "schemas"
    #: The words a block follows with nothing between; of them, the loop whose condition follows its block.
    blocks: frozenset[str] = frozenset({"try", "do"})
    repeats: str = "do"
    #: The type that only says what other types hold: its body has no code.
    bodiless: str = "interface"
    #: The words before which a name with brackets is no function's head: a class's parent called for, a case.
    no_head_after: frozenset[str] = frozenset({"extends", "case", "new"})
    #: What a template literal opens with.
    template: str = "`"
    #: The word a statement that only mentions a name may begin with.
    discards: str = "void"
    #: The word that waits, which may stand between a loop's word and its brackets.
    waits: str = "await"


ANNOTATIONS = AnnotationsSettings()
CHANGE_FILES = ChangeFilesSettings()
COUPLING = CouplingSettings()
DICTIONARIES = DictionariesSettings()
PROFILE = ProfileSettings()
PYTHON = PythonSettings()
READING = ReadingSettings()
READING_ORDER = ReadingOrderSettings()
REGEXES = RegexesSettings()
REPRESENTATIONS = RepresentationsSettings()
SECURITY = SecuritySettings()
SOURCES = SourcesSettings()
SOURCE_GRAPH = SourceGraphSettings()
SPREAD = SpreadSettings()
STRUCTURE = StructureSettings()
SWIFT = SwiftSettings()
TYPESCRIPT = TypeScriptSettings()
