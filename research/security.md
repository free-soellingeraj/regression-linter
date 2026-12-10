# `security.*`: the research

What the numbers are, why they are counted, the published work they rest on, the published work that limits them,
what other tools do and why none is used, and how each language is read. Every passage quoted here was read on the
page named beside it; what could not be read is at the end, and is not relied on.

One thing is said first. These are counts, to set a change beside its base. They are not findings. A reader that
follows a value within one file, with no parser for two of its three languages, misses flows and reports some that
are not there. To find vulnerabilities, run one of the engines named under "What other tools do".

## What is counted

An act is one of six things a program does that a value from outside it must not decide: `run` a program,
`evaluate` code or build objects from data, `write` a file, `query` a database with a statement that is not
written out, `draw` markup or a link, and turn a certificate check off (`unverified`).

For an act `a`, let `S(a)` be the sites: the calls and assignments that do it directly. Let `place(s)` be the
outermost function or method that holds site `s`, the code of a file outside any function being one place.

    security.<a>_sites  = | S(a) |                              never judged
    security.<a>_places = | { place(s) : s in S(a) } |          judged, lower is better

An origin is where a value comes into the program from: the network, a file, the environment, the command line,
standard input, a request. Within one file, a slot is a name, a field, or what a function hands back, and
`given(t)` is everything a slot `t` is ever given. The origins that reach a slot are the least sets with

    reach(t) = { o : o is given to t directly } ∪ ⋃ { reach(u) : u in given(t) }

and for a site `s`, `handed(s)` is what the act is handed there. Then

    security.<a>_flows = | { (place(s), o) : s in S(a), o in reach(handed(s)) } |      judged, lower is better

There are none for `unverified`, which is handed nothing. `security.flows_from_<origin>` counts the same flows by
where they start, and is not judged. `security.<language>.sites`, `.places` and `.flows` are each language's
share of all the acts together, judged as the numbers they are shares of.

Two numbers are judged because there are two things to bring down. The flows are where an outside value does
reach a dangerous act. The places are how many times the program has written that act out directly: with one gate
for an act the number is 1, and each place over that is somewhere a check has to be remembered again.

## Why it is counted, and what it rests on

**The flows are a named problem.** Livshits and Lam (source 1) call it "the tainted object propagation problem"
and give its three parts: where the data comes in, where it must not arrive, and how it travels. "Source
descriptors of the form < m, n, p > specify ways in which user-provided data can enter the program." The origins
here are their sources, the acts their sinks, and the slots of a file their derivations. Perl's own manual states
the rule in a sentence, and lists the same origins (source 2): "you may not use data derived from outside your
program to affect something else outside your program--at least, not by accident. All command line arguments,
environment variables, locale information ..., results of certain system calls".

**The acts are the catalogued weaknesses.** Each is an entry of MITRE's Common Weakness Enumeration (source 3).
The one they all come under is CWE-74, which the flows are named for (`Antipattern.INJECTION`): "The product
constructs all or part of a command, data structure, or record using externally-influenced input from an
upstream component, but it does not neutralize or incorrectly neutralizes special elements that could modify how
it is parsed or interpreted when it is sent to a downstream component."

| Act | Entry | Its description |
|---|---|---|
| `run` | CWE-78 | "The product constructs all or part of an OS command using externally-influenced input from an upstream component" |
| `evaluate` | CWE-94, CWE-502 | "The product constructs all or part of a code segment using externally-influenced input"; "The product deserializes untrusted data without sufficiently ensuring that the resulting data will be valid." |
| `write` | CWE-22 | "The product uses external input to construct a pathname that is intended to identify a file or directory" |
| `query` | CWE-89 | "The product constructs all or part of an SQL command using externally-influenced input from an upstream component" |
| `draw` | CWE-79 | "The product does not neutralize or incorrectly neutralizes user-controllable input before it is placed in output that is used as a web page that is served to other users." |
| `unverified` | CWE-295 | its title: "Improper Certificate Validation" |

**The places count opportunities, not bugs.** Howard, Pincus and Wing (source 4): "Rather than count bugs at the
code level or count vulnerability reports at the system level, we count a system's attack opportunities."
Manadhata and Wing (source 5), who made it a metric: "Intuitively, the larger the attack surface, the more likely
the system will be attacked". Their surface is counted where data comes in: "A direct entry point of the system s
is a method m of s such that (a) the user U can invoke m". The places here are their idea taken to the other end
of the path, the methods where the dangerous act is done. It is named as the numbers' source for the idea. No
published metric was found that counts exactly this.

**One gate is the oldest advice there is.** Anderson (source 6), of the mechanism that checks: "B) The reference
validation mechanism must always be invoked. C) The reference validation mechanism must be small enough to be
subject to analysis and tests to assure that it is correct." Saltzer and Schroeder (source 7): "Economy of
mechanism: Keep the design as simple and small as possible", and "Complete mediation: Every access to every object
must be checked for authority." OWASP's checklist (source 8) says it of code: "Use a centralized input validation
routine for the whole application", and "Use a single site-wide component to check access authorization." A check
written in one place can be invoked always and read whole; the same act written out in twelve functions cannot.

## The work that limits it, and argues the other way

- **A reader like this one misses things.** Livshits and Lam (source 1), of tools before theirs: "previous
  practical tools are typically unsound ... As a result, they can miss important vulnerabilities in programs."
  This is one of those. Schwartz, Avgerinos and Brumley (source 9) name both faults: a taint analysis "can miss
  the information flow from a source to a sink, which we call undertainting", and overtainting "will typically
  result in reporting an attack when no attack occurred." It does both. It undertaints across files. It overtaints
  because a name keeps every value it is ever given, in no order, and because in TypeScript and Swift a value
  carries every name its expression mentions.
- **A value can decide without being handed over.** Sabelfeld and Myers (source 10): "Implicit flows signal
  information through the control structure of a program." They are not followed here, and by choice: a
  comparison stops a value, so that an outside value choosing among written-out ones is no flow. That is the fix
  the advice asks for, and it is also a way to hide one.
- **The best number of places is not always one.** OWASP on commands (source 11): "avoid calling OS commands
  directly. Built-in library functions are a very good alternative to OS Commands, as they cannot be manipulated
  to perform tasks other than those it is intended to do." A gate around running a program is second best to not
  running one. The number falls either way.
- **Opportunities are not harm.** Sources 4 and 5 weigh each entry by the damage it allows and the access it
  needs. Nothing is weighed here: a place that writes a log file counts as one that writes anywhere.

## What other tools do, and why none is used

`rlint` has to run on any tree with nothing built, no account and no network, in three languages, and print the
same on every machine. The engines read for this:

| Engine | What its own pages say | Why not here |
|---|---|---|
| Semgrep | Its propagators "only work intraprocedurally, that is, within a function or method." The free edition is "Limited to single-function analysis"; following a value across functions and files is the paid product's, Semgrep Code: "A SAST scanner that uses cross-file (interfile) and cross-function (intrafile) analysis for improved results over Semgrep Community Edition." | the free engine stops at a function's edge, in each of the three languages |
| CodeQL | It lists all three languages, and its global data flow follows a value between functions. Swift needs the "Swift compiler". Its licence allows analysis "only with an Open Source Codebase". Its default looks at "remote sources of untrusted data"; local ones ("command-line arguments, environment variables, file systems, and databases") are an option. | needs a build for Swift, and its licence does not allow analysing a codebase that is not open source |
| Bandit | "Bandit processes each file, builds an AST from it, and runs appropriate plugins against the AST nodes." | Python alone, and site by site: it follows no value |

Each of them is more exact than this reader where it runs. What none gives is the two counts for one tree, in the
three languages, with nothing to install.

## How it is read in each language

One reader for each language, kept by language in `READERS` (`regression_linter/quality/security.py`), each with its own
fixture and tests in `tests/test_security.py`. The words each looks for are its group in `SECURITY`
(`regression_linter/settings.py`).

| Language | Read by | Examples of what an act is | Examples of an origin | What its own documentation says |
|---|---|---|---|---|
| Python (`PythonFile`) | its syntax tree; a call by the name the file's imports give it | `subprocess.run`, `eval`, `pickle.loads`, `open(path, "w")`, `.execute`, `flask.Markup`, `verify=False` | `sys.argv`, `os.environ`, `input`, `.read_text`, `flask.request` | "The pickle module is not secure. Only unpickle data you trust." <https://docs.python.org/3/library/pickle.html> |
| TypeScript (`TypeScriptFile`) | its tokens, with no parser | `child_process.exec`, `eval`, `fs.writeFile`, `.query`, `.innerHTML =`, `dangerouslySetInnerHTML`, `rejectUnauthorized: false` | `process.argv`, `process.env`, `fetch`, `location.search` | Node: "Never pass unsanitized user input to this function. Any input containing shell metacharacters may be used to trigger arbitrary command execution." <https://nodejs.org/api/child_process.html>; React, of `dangerouslySetInnerHTML`: "This should be used with extreme caution!" <https://react.dev/reference/react-dom/components/common> |
| Swift (`SwiftFile`) | its tokens, with no parser, comments and the text of strings gone | `Process.run`, `NSExpression(format:`, `.createFile(atPath:`, `sqlite3_exec`, `.loadHTMLString`, `URLCredential(trust:` | `CommandLine.arguments`, `ProcessInfo.processInfo.environment`, `readLine`, `URLSession` | no page of Apple's was read for this; CodeQL's help for Swift says it of the act: "Constructing a system command with unsanitized user input is dangerous" <https://codeql.github.com/codeql-query-help/swift/swift-command-line-injection/> |

In every language a value is followed the same way (`Reading`): through assignments, calls of the file's own
functions, what they hand back, and the fields of its classes.

## Sources

| # | Work | Read at |
|---|---|---|
| 1 | Livshits and Lam, "Finding Security Vulnerabilities in Java Applications with Static Analysis", USENIX Security Symposium (2005) | <https://www.usenix.org/legacy/event/sec05/tech/full_papers/livshits/livshits_html/index.html> |
| 2 | Perl documentation, `perlsec` | <https://perldoc.perl.org/perlsec> |
| 3 | MITRE, Common Weakness Enumeration, entries 22, 74, 78, 79, 89, 94, 295 and 502 | <https://cwe.mitre.org/data/definitions/78.html>, and the same address for each number |
| 4 | Howard, Pincus and Wing, "Measuring Relative Attack Surfaces" | an author's copy, <https://www.cs.cmu.edu/~wing/publications/Howard-Wing03.pdf> |
| 5 | Manadhata and Wing, "An Attack Surface Metric", Carnegie Mellon University technical report CMU-CS-05-155 (2005) | the university's archive, <http://reports-archive.adm.cs.cmu.edu/anon/2005/CMU-CS-05-155.pdf> |
| 6 | Anderson, "Computer Security Technology Planning Study", volume II (1972) | <https://csrc.nist.gov/files/pubs/conference/1998/10/08/proceedings-of-the-21st-nissc-1998/final/docs/early-cs-papers/ande72.pdf> |
| 7 | Saltzer and Schroeder, "The Protection of Information in Computer Systems", section "Basic Principles of Information Protection" | the first author's web edition, <https://web.mit.edu/Saltzer/www/publications/protection/Basic.html> |
| 8 | OWASP, "Secure Coding Practices Quick Reference Guide", checklist | <https://owasp.org/www-project-secure-coding-practices-quick-reference-guide/stable-en/02-checklist/05-checklist> |
| 9 | Schwartz, Avgerinos and Brumley, "All You Ever Wanted to Know About Dynamic Taint Analysis and Forward Symbolic Execution (but might have been afraid to ask)" | an author's copy, <https://users.ece.cmu.edu/~aavgerin/papers/Oakland10.pdf> |
| 10 | Sabelfeld and Myers, "Language-Based Information-Flow Security" | an author's copy, <https://www.cs.cornell.edu/andru/papers/jsac/sm-jsac03.pdf> |
| 11 | OWASP, "OS Command Injection Defense Cheat Sheet" | <https://cheatsheetseries.owasp.org/cheatsheets/OS_Command_Injection_Defense_Cheat_Sheet.html> |
| 12 | Semgrep's documentation: taint mode, the languages of the community edition, and the two editions compared | <https://semgrep.dev/docs/writing-rules/data-flow/taint-mode/overview>, <https://semgrep.dev/docs/semgrep-ce-languages>, <https://semgrep.dev/docs/semgrep-pro-vs-oss> |
| 13 | CodeQL: its licence, its languages, and its threat models | <https://raw.githubusercontent.com/github/codeql-cli-binaries/main/LICENSE.md>, <https://codeql.github.com/docs/codeql-overview/supported-languages-and-frameworks/>, <https://docs.github.com/en/code-security/code-scanning/creating-an-advanced-setup-for-code-scanning/customizing-your-advanced-setup-for-code-scanning> |
| 14 | Bandit's documentation | <https://bandit.readthedocs.io/en/latest/> |

## Limits

- **One file at a time.** A value that leaves a file through a call of another file's function is lost, and a
  value that arrives through one starts from nothing.
- **No order.** A name that is cleaned and then used counts as the name ever was.
- **TypeScript and Swift are read by tokens.** A value there carries every name its expression mentions.
- **The words are a list.** An act done through a library the list does not have is not seen, and neither is a
  call reached by another name. A repository's own gate is not known to be one: it is counted as a place like any
  other, which is what makes the number 1 and not 0.
- **A flow is a path the reader can see, not a proof.** A value checked in a way the reader does not recognise
  still counts, and one laundered through a comparison does not.
- **A place is a function.** Two different acts of one kind in one function are one place, and a gate that is a
  class of three methods is three.

## Could not verify

- The journals and years of sources 4, 7, 9 and 10: each was read in its author's copy, which was checked to be
  the paper named; the publisher's record was not read, so only the title and the authors are given.
- Pysa, the taint analysis of the Pyre type checker: its pages were fetched, and nothing in what was saved says in
  a sentence which languages it reads, so it is left out of the table.
- Python's own "Security Considerations" for `subprocess`, and any page of Apple's on `Process`: not read to the
  point of quoting.
- The description of CWE-295 was not captured whole; the entry is given by its title and not quoted further.
