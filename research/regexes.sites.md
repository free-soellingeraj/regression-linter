# `regexes.sites`: the research

What the number is, why each site is named by a key, the published work for it and against it, and how it is read
in each language. Every passage quoted here was read on the page named beside it; what could not be read is at the
end, and is not relied on.

## What is counted

A site is a place a program hands a pattern to a regex engine. For a file `f`:

    sites(f) = |{ c in calls(f) : c hands a pattern to a regex engine }|
    regexes.sites = sum over files f read of sites(f)

and each site `s` is named by its key,

    key(s) = path(s) "::" qualname(s) "::" func(s) "::" cut(pattern(s)) [ "#" n ]

where `qualname` is the chain of named blocks around the call (`<module>` when there is none), `func` the engine's
entry point, `cut` the pattern cut to `key_pattern_chars` characters with a digest of the whole after it, and `#n`
told apart the n-th site of a file whose key is the same as an earlier one's. No line is in it.

## Why each site is named

The count says how many patterns a file hands to an engine; it cannot say which one is new, or which one a person
has already judged. A repository that keeps its own word on each site (that this one parses a defined format, that
one judges what a person meant) needs a name for each site that is the same from one run to the next while the
lines above it move. That is what a key is: the file, the function, the engine and the pattern. A pattern that
changes is a new key, and so a new site to judge, which is right, since the old judgement was of the old pattern.

The package writes the keys and keeps no judgement: the data says which sites there are, and a repository holds
whatever it says of each against them.

## Sources

- OASIS, Static Analysis Results Interchange Format (SARIF) Version 2.1.0, §1.2 Terminology,
  https://docs.oasis-open.org/sarif/sarif/v2.1.0/sarif-v2.1.0.html (read on the page): a fingerprint is a "stable
  value that can be used by a result management system to uniquely identify a result over time, even if a relevant
  artifact is modified". Why: the key is that, for a regex site: a name that holds while the file it is in changes.
- MDN, `RegExp()` constructor, https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Global_Objects/RegExp/RegExp
  (read on the page): its syntax is `new RegExp(pattern)`, `new RegExp(pattern, flags)`, `RegExp(pattern)`,
  `RegExp(pattern, flags)`, and `pattern` is "The text of the regular expression." Why: a call of `RegExp`, with or
  without `new`, is a TypeScript site, its first argument the pattern.
- Swift Evolution, SE-0354 Regex Literals, https://github.com/swiftlang/swift-evolution/blob/main/proposals/0354-regex-literals.md
  (read on the page): "A regex literal may be written using `/.../` delimiters", and "we propose the extended literal
  `#/.../#`". Why: Swift writes a pattern as a literal too, which the count does not read yet (Limits).
- The other way: the same proposal, "Ambiguity with Infix Operators": "There is a minor ambiguity when infix operators
  are used with regex literals", "When used without whitespace, e.g `x+/y/`, the expression will be treated as using
  an infix operator `+/`", and "A `/.../` regex literal will be parsed when an opening `/` is encountered in
  expression position". And MDN, Lexical grammar, "Regular expression literals",
  https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Lexical_grammar (read on the page): "Regular
  expression literals are enclosed by two forward slashes (`/`). The lexer consumes all characters up to the next
  unescaped forward slash or the end of the line, unless the forward slash appears within a character class (`[]`)."
  Why it bears: both say that a literal is told from a division by where it stands among the tokens, which the one
  tokenizer here does not weigh; counting a literal by its slashes alone would count divisions, so the literal is
  left out rather than guessed.

## How it is read in each language

### Python (by the syntax tree)

A call of `re`'s or `regex`'s pattern functions through any alias, or a name imported from one, and a SQLAlchemy
column's regex operator. A pattern that is a constant (of the module, of the enclosing function, or of another module
of the tree it is imported from, followed `resolve_depth` imports deep) is read as its text; anything else is kept as
its source in angle brackets.

### TypeScript (by tokens)

A call of `RegExp` (with or without `new`), the constructor MDN names. A first argument that is one text literal is
read as its text; a template that fills in a value, or any other expression, is kept as written. The named blocks are
those `function`, `class`, `interface` and `enum` open.

### Swift (by tokens)

A call of `Regex` or `NSRegularExpression`, a `pattern:` label passed over. A text literal, Swift's `#"…"#` and three
quotes included, is read as its text; one that fills in a value (`\(…)`) is kept as written. The named blocks are
those `func`, `init`, `deinit`, `subscript` and the type declarations open.

## Limits

- A regex literal (`/…/` in TypeScript and Swift, `#/…/#` in Swift) is not counted (above).
- A method written without a declaring word (a TypeScript class's `read() { … }`, an arrow function bound to a name)
  opens no named block: its sites are named by the block around it, and told apart by `#n` where they share a key.
- A Python constant is followed only into a module the part reads: one imported from a file left out is named as
  imported.

## Could not verify

- Apple's own reference pages for `Regex` and `NSRegularExpression` were not read; the Swift constructors counted are
  named from the language's evolution proposals and the type's name alone, and no claim here rests on their pages.
- The bodies of SARIF's §3.27.16 `fingerprints` and §3.27.17 `partialFingerprints` were past what could be read of the
  page; only the definition in §1.2 is relied on.
