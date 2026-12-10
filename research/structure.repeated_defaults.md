# `structure.repeated_defaults`: the research

What the number is, why it is counted, the published work it rests on with the passages, the work that argues
against it, what other tools already do, and how it is read in each language. Every passage quoted here was read on
the page named beside it; what could not be read on a publisher's or an author's page is at the end, and is not
relied on.

## What is counted

A default is a value the code writes for a name, to be used when nothing is handed in.

Let `D` be every default found in the files read. Each `d` in `D` has a name `n(d)`, a value `v(d)` and a place
(a file and a line). Two defaults are the same when their names are equal and their values compare equal. The
places that give the same default are one group:

    G(n, v) = { d in D : n(d) = n and v(d) = v }

The number is the places in every group of two or more:

    structure.repeated_defaults = sum of |G(n, v)| over every (n, v) with |G(n, v)| >= 2

A file's share is its places. A default given in `k` places takes `k` edits to change and counts `k`. Given in
one place it takes one edit and counts 0.

Values are compared as `structure.repeated_constants` compares them: `30` and `3 * 10` are equal, and two places
that both write `timeout=TIMEOUT` are equal. A text, a number and a truth value compare by what they are worth in
every language, so `days = 30` in a Python function, a TypeScript class and a Swift struct is one group of three.

Not counted: a default that says nothing is given (`None`, `null`, `undefined`, `nil`, empty text, an empty
collection), and a default that is behaviour (an arrow function, a closure).

## Why it is counted

1. **A default is one decision.** "When nobody says, a page has 50 rows" is a single fact about the system. The
   DRY principle is about exactly that: "Every piece of knowledge must have a single, unambiguous, authoritative
   representation within a system" (Thomas and Hunt, source 1).
2. **Written in `k` places, it takes `k` edits to change, and each has to be found.** "If you need to change the
   duplicated code, you have to find and catch each duplication" (Fowler and Beck, source 2, Duplicated Code).
   Their smell for the edit itself is Shotgun Surgery: "every time you make a change, you have to make a lot of
   little edits to a lot of different classes", and "When the changes are all over the place, they are hard to
   find, and it's easy to miss an important change."
3. **A missed place leaves two answers.** After one of `k` places is missed, which default applies depends on the
   path a call takes. This has been counted for configuration defaults in four large systems: of 151 places that
   reused an existing configuration parameter, 29 were inconsistent with the earlier use, 3 of the 29 in the default
   value; and 19 of 81 changes to a default were made because the code and the manual disagreed (Zhang and others,
   source 5). One of the issues that study cites is titled "The default values for many configuration items in the
   code are not consistent with hbase-default.xml" and lists 13 options (source 6).
4. **Copies that must change together do drift.** In five systems, 52% of the groups of duplicated code had been
   changed inconsistently, 28% of those by accident, and half of the accidental ones were faults (Juergens and
   others, source 3; the figures are below). That study is of duplicated code, not of repeated values: it is cited
   for the mechanism, and no study of repeated literals or defaults could be read (see the end).
5. **The name is part of the key, on purpose.** Two places that write `0` are not one decision. The same book
   that states DRY says of two functions with the same body: "The code is the same, but the knowledge they
   represent is different. ... That's a coincidence, not a duplication" (source 1). The same name with the same
   default is the nearest a reader of syntax gets to "the same knowledge". The same value under any name is
   `structure.repeated_constants`.

### Why the advice is stricter than "name the constant"

The remedy the published work gives for a repeated literal is to name it: Fowler's Replace Magic Literal (source 2),
and "Connascence of meaning can be improved to connascence of name by moving the 'magic values' to named constants"
(source 7). That makes a change of the *value* one edit. It leaves `k` places that each decide that the name has
a default and which one it is: to make the value required, or to give one caller another default, is still `k`
edits, and every one of the `k` functions can still be called without the value. So this number counts two places
that both write `timeout=TIMEOUT`, and its advice is to give the default once, where the value comes in from
outside, and have everything below take it as a required argument. This step is this repository's own reasoning: no
published work read here says it, and the passages above support the weaker remedy.

## The work that argues the other way

Bettenburg and others (source 4) looked at the same question at the level of releases and found "only 1% to 3%
of inconsistent changes to clones introduce software defects, as opposed to substantially higher percentages
reported by other studies" ("between 1.26% (6 defects out of 462 inconsistent changes) and 3.23% (2 defects out
of 62 inconsistent changes)"). Most inconsistencies were fixed before a release.

So the number is held as a cost of change and a risk of drift, not as a count of faults. It is judged (lower is
better) because every place is an edit the next change needs, which is true whether or not a fault ever ships.

## Sources

1. Thomas and Hunt, *The Pragmatic Programmer*, 20th Anniversary Edition, Addison-Wesley (2019), Topic 9, "DRY: The
   Evils of Duplication", Tip 15. Read in the publisher's extract of the chapter,
   <https://media.pragprog.com/titles/tpp20/dry.pdf>, and its list of tips, <https://pragprog.com/tips/>.
   - "Every piece of knowledge must have a single, unambiguous, authoritative representation within a system."
   - "DRY is about the duplication of knowledge, of intent. It's about expressing the same thing in two different
     places, possibly in two totally different ways."
   - The test it gives: "when some single facet of the code has to change, do you find yourself making that change
     in multiple places, and in multiple different formats?"
   - This is the metric's `source`: the number counts the representations of one piece of knowledge, a name's
     default.
2. Fowler, with Beck, *Refactoring: Improving the Design of Existing Code*, 2nd edition, Addison-Wesley (2018),
   chapter 3, "Bad Smells in Code". Read in the publisher's sample of the chapter:
   Duplicated Code, <https://www.informit.com/articles/article.aspx?p=2952392&seqNum=2>, and Shotgun Surgery,
   <https://www.informit.com/articles/article.aspx?p=2952392&seqNum=8>. Replace Magic Literal is in the book's
   catalogue, <https://refactoring.com/catalog/replaceMagicLiteral.html>, which shows the name and one example
   (`9.81` becomes `STANDARD_GRAVITY`) and no prose.
3. Juergens, Deissenboeck, Hummel and Wagner, "Do Code Clones Matter?", 31st International Conference on Software
   Engineering (2009), pages 485 to 495, <https://doi.org/10.1109/ICSE.2009.5070547>. Read in the authors' own
   posting, <https://arxiv.org/abs/1701.05472>.
   - "we not only found that inconsistent changes to clones are very frequent but also identified a significant
     number of faults induced by such changes."
   - Its Table 2, summed over the five systems, with the ratios the paper reports:

     | | groups | ratio |
     |---|---|---|
     | clone groups, `C` | 1427 | |
     | changed inconsistently, `IC` | 724 | `IC / C` = 0.52 |
     | inconsistent by accident, `UIC` | 203 | `UIC / IC` = 0.28 |
     | faulty, `F` | 107 | `F / UIC` = 0.50, `F / IC` = 0.15 |

   - "nearly every second unintentionally inconsistent change to a clone leads to a fault."
4. Bettenburg, Shang, Ibrahim, Adams, Zou and Hassan, "An Empirical Study on Inconsistent Changes to Code Clones at
   Release Level", 16th Working Conference on Reverse Engineering (2009), pages 85 to 94,
   <https://doi.org/10.1109/WCRE.2009.51>. Read on a co-author's page,
   <https://ece.uwaterloo.ca/~wshang/pubs/bettenburg-wcre09.pdf>. Quoted above; it is the counter-evidence.
5. Zhang, He, Legunsen, Li, Dong and Xu, "An Evolutionary Study of Configuration Design and Implementation in Cloud
   Systems", 43rd International Conference on Software Engineering (2021), pages 188 to 200,
   <https://doi.org/10.1109/ICSE43902.2021.00029>. Read in the authors' preprint, <https://arxiv.org/abs/2102.07052>.
   - What it studied: "1178 configuration-related commits from a 2.5 year version-control history of four
     large-scale, actively-maintained open-source cloud systems (HDFS, HBase, Spark, and Cassandra)."
   - "19.2% (29/151) parameter reuses had such inconsistencies", sorted by where the inconsistency was, one class
     being "default values (3/29), e.g., HBase-21809".
   - "56 commits that changed 81 default values", of which the ones made in answer to a reported issue include
     "inconsistencies with user manual (38.0%, 19/50)".
6. Apache HBase, issue HBASE-18662 (2017), fixed in 2.0.0: "The default values for many configuration items in the
   code are not consistent with hbase-default.xml". <https://issues.apache.org/jira/browse/HBASE-18662>. One
   project's record of the thing this number counts, after it had drifted.
7. connascence.io, "Connascence of Meaning", <https://connascence.io/meaning.html>. A secondary site with no
   author named; the idea is Page-Jones's (see the end). "Connascence of meaning is when multiple components must
   agree on the meaning of particular values", and "If that value changes in one place, it must also change in
   another."
8. Li, Lu, Myagmar and Zhou, "CP-Miner: A Tool for Finding Copy-paste and Related Bugs in Operating System Code",
   6th Symposium on Operating Systems Design and Implementation (2004), pages 289 to 302. Abstract read on the
   publisher's page,
   <https://www.usenix.org/conference/osdi-04/cp-miner-tool-finding-copy-paste-and-related-bugs-operating-system-code>:
   "CP-Miner has detected 28 copy-paste related bugs in the latest version of Linux and 23 in FreeBSD." A second
   study, by another method, that copies changed unevenly are faults in shipped code.

Two works often cited on configuration were read and do not say that defaults repeat or disagree, so they are not
cited for it: Xu and others, "Do Not Blame Users for Misconfigurations" (2013), whose inconsistencies are of case
and of units, and Xu and others, "Hey, You Have Given Me Too Many Knobs!" (2015), which is about users who keep a
default. Rabkin's dissertation (University of California, Berkeley, technical report UCB/EECS-2012-67, 2012,
<https://digicoll.lib.berkeley.edu/record/137492/files/EECS-2012-67.pdf>) says where defaults live, which is what
makes them repeat: each read of an option "takes the name of an option as parameter and optionally a default value
to be used if the option is not set", and "references to configuration options are scattered throughout the code."
It does not say that one option is read with two defaults.

## What other tools already count

No shipped rule was found that flags the same default for the same name in more than one place. The existing rules
flag a literal or duplicated lines, and none is keyed on a name and its default:

| Rule | What it says | Read on |
|---|---|---|
| Sonar S1192, string literals should not be duplicated | "Duplicated string literals make the process of refactoring complex and error-prone, as any change would need to be propagated on all occurrences." | the rule's text in <https://github.com/SonarSource/sonar-python> |
| PMD AvoidDuplicateLiterals | "Code containing duplicate String literals can usually be improved by declaring the String as a constant field." | <https://docs.pmd-code.org/latest/pmd_rules_java_errorprone.html> |
| ESLint no-magic-numbers | "'Magic numbers' are numbers that occur multiple times in code without an explicit meaning." Its option `ignoreDefaultValues` exempts defaults. | <https://eslint.org/docs/latest/rules/no-magic-numbers> |
| SwiftLint no_magic_numbers | "Magic numbers should be replaced by named constants"; a property's default is among its examples that do not trigger. | <https://realm.github.io/SwiftLint/no_magic_numbers.html> |
| Checkstyle MultipleStringLiterals | "Checks for multiple occurrences of the same string literal within a single file." | <https://checkstyle.org/checks/coding/multiplestringliterals.html> |
| goconst | "Find repeated strings that could be replaced by a constant." | <https://github.com/jgautheron/goconst> |
| pylint duplicate-code (R0801) | "Indicates that a set of similar lines has been detected among multiple file." | <https://pylint.readthedocs.io/en/stable/user_guide/messages/refactor/duplicate-code.html> |
| Dart avoid_redundant_argument_values | "DON'T pass an argument that matches the corresponding parameter's default value." Calls, not declarations. | <https://dart.dev/tools/linter-rules/avoid_redundant_argument_values> |

The nearest things:

- A proposal that was never built: Dart SDK issue 58702, `no_redundant_default_values`, still open. "DON'T declare
  parameters with default values that match existing defaults. Declarations that repeat default values are
  redundant and unnecessary. In keeping with the DRY principle, redundant default values should be left off." Its
  examples are a subclass's constructor that repeats its superclass's default.
  <https://github.com/dart-lang/sdk/issues/58702>
- A test one project wrote for itself: Apache Hadoop's `TestConfigurationFieldsBase`, a "Base class for comparing
  fields in one or more Configuration classes against a corresponding .xml file". It keeps both copies of every
  default and checks that they agree, where this number counts the second copy.
  <https://github.com/apache/hadoop/blob/trunk/hadoop-common-project/hadoop-common/src/test/java/org/apache/hadoop/conf/TestConfigurationFieldsBase.java>

## How it is read in each language

One reader for each language, kept by language in `regression_linter.quality.structure_ratchet.DEFAULTS`. Each reads
what its language's own reference calls a default. The tests are `tests/test_repeated_defaults.py`.

### Python (`PythonDefaults`, by the syntax tree)

| A default given by | Example | What the reference says |
|---|---|---|
| a parameter | `def read(path, encoding="utf-8")` | "For a parameter with a default value, the corresponding argument may be omitted from a call, in which case the parameter's default value is substituted." <https://docs.python.org/3/reference/compound_stmts.html> |
| a field | `encoding: str = "utf-8"`, `Field(default="utf-8")`, `field(default_factory=Clock)` | "default: If provided, this will be the default value for this field." <https://docs.python.org/3/library/dataclasses.html> |
| a read by a key | `raw.get("encoding", "utf-8")`, `.pop`, `.setdefault` | "Return the value for key if key is in the dictionary, else default." <https://docs.python.org/3/library/stdtypes.html> |
| | `getattr(raw, "encoding", "utf-8")` | "If the named attribute does not exist, default is returned if provided". <https://docs.python.org/3/library/functions.html> |
| | `os.getenv("ENCODING", "utf-8")` | "Return the value of the environment variable key as a string if it exists, or default if it doesn't." <https://docs.python.org/3/library/os.html> |
| a command's option | `add_argument("--encoding", default="utf-8")` | "The default keyword argument of add_argument() specifies what value should be used if the command-line argument is not present." <https://docs.python.org/3/library/argparse.html> |

### TypeScript (`TypeScriptDefaults`, by tokens)

| A default given by | Example | What the reference says |
|---|---|---|
| a parameter, a parameter property | `send(order, days = 30)`, `constructor(private days = 30)` | "You can also provide a parameter default". <https://www.typescriptlang.org/docs/handbook/2/functions.html> |
| a class's property | `days = 30;` | "Fields can also have initializers; these will run automatically when the class is instantiated". <https://www.typescriptlang.org/docs/handbook/2/classes.html> |
| what a declaration takes apart | `const { days = 30 } = order` | "Each destructured property can have a default value. The default value is used when the property is not present, or has value undefined." <https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Operators/Destructuring> |
| `??` after a name or a read by a key | `order.days ?? 30`, `env["REGION"] ?? "eu"` | "You can think of this feature - the ?? operator - as a way to 'fall back' to a default value when dealing with null or undefined." <https://www.typescriptlang.org/docs/handbook/release-notes/typescript-3-7.html> |
| a schema's field, a `default` key | `days: z.number().default(30)`, `days: { type: Number, default: 30 }`, `.option("days", { default: 30 })` | the libraries' own convention; no language reference |

### Swift (`SwiftDefaults`, by tokens)

| A default given by | Example | What the reference says |
|---|---|---|
| a parameter of a `func`, an `init` or a `subscript` | `func send(to carrier: String = "post")` | "If a default value is defined, you can omit that parameter when calling the function." <https://docs.swift.org/swift-book/documentation/the-swift-programming-language/functions/> |
| a stored property | `var days = 30` | "You specify a default property value by assigning an initial value to the property when it's defined." <https://docs.swift.org/swift-book/documentation/the-swift-programming-language/initialization/> |
| `??` after a name or a read by a key | `order.days ?? 30`, `defaults.string(forKey: "carrier") ?? "post"` | "The nil-coalescing operator (a ?? b) unwraps an optional a if it contains a value, or returns a default value b if a is nil." <https://docs.swift.org/swift-book/documentation/the-swift-programming-language/basicoperators/> |
| a dictionary read | `counts["post", default: 0]` | "Accesses the value with the given key, falling back to the given default value if the key isn't found." <https://developer.apple.com/documentation/swift/dictionary/subscript(_:default:)> |

What a text is, in Swift. The tokens are read by one tokenizer for TypeScript and Swift, and Swift has two texts
that C's rules do not end, so each is read as one text by Swift's own rule (*The Swift Programming Language*,
"Lexical Structure", <https://docs.swift.org/swift-book/documentation/the-swift-programming-language/lexicalstructure/>):

- "A multiline string literal is surrounded by three double quotation marks", and "Unlike a single-line string
  literal, a multiline string literal can contain unescaped double quotation marks (\"), carriage returns, and line
  feeds."
- "A string delimited by extended delimiters is a sequence of characters surrounded by quotation marks and a
  balanced set of one or more number signs (#)."

Why it bears: before this was read so, a text of several lines was read as code. A usage text that showed
`days: Int = 30` gave `days` a default that no code gives, and every quotation mark inside it began or ended a text
in the wrong place. A text is compared by what it says, whatever delimits it: `"post"`, `#"post"#` and
`"""post"""` are one default. TypeScript's text of several lines, the template literal, was already one token, and
Python is read by its own parser, so the fault was Swift's alone.

## Limits

- **Same name, different default is not counted.** `limit=50` in one place and `limit=200` in another may be a
  default that has already drifted, or two decisions. Syntax cannot tell, so the number leaves it out.
- **The same value handed at many calls is not counted.** `open(path, encoding="utf-8")` written 50 times is an
  argument, not a default.
- **A name is compared as written.** `page_size` in Python and `pageSize` in TypeScript are two names.
- **`||` is not read.** JavaScript's older way to fall back (`port || 3000`) is also its ordinary "or"; only `??`,
  which exists to give a default, is read. Mozilla's reference warns of the difference: "If you use this operator
  to provide a default value to some variable, be aware that any falsy value will not be used."
  <https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Operators/Logical_OR>
- **TypeScript and Swift are read by tokens, not parsed.** A declaration whose header breaks over lines before its
  `{` is not read. Two of Swift's rules are not followed. A text inside a value written into a text
  (`"\(carrier ?? "post")"`) ends the outer text early, so that one line is read wrongly. And a comment inside a
  comment ends the outer one early, though the reference says "Nesting multiline comments is allowed, but the
  comment markers must be balanced" (the same page).
- **Small values meet by chance.** `count = 0` in two unrelated classes is counted. The name keeps most of these
  apart; it does not keep all of them apart.

## Could not verify

- Page-Jones, "Comparing Techniques by Means of Encapsulation and Connascence", Communications of the ACM 35(9)
  (1992), pages 147 to 151, <https://doi.org/10.1145/130994.131004>: the record is in the DOI registry, but the
  publisher's page could not be read, so his own definitions are not quoted and source 7 stands in for them.
- The first edition (1999) of *The Pragmatic Programmer*: the wording is verified for the 2019 edition only.
- A study of repeated literals or magic numbers as such: none could be read.
- Krinke, "A Study of Consistent and Inconsistent Changes to Code Clones" (2007): the record only.
