# `structure.model_methods`: the research

What the number is, why it is counted, the published work for it, the published work against it (there is more of
that), what other tools count, and how it is read in each language. Every passage quoted here was read on the page
named beside it. A book's passage was read in Google Books' index of the named volume, which shows the sentence
and not the page around it; what could not be read at all is at the end, and is not relied on.

## What is counted

A data model is a type a framework reads from, and writes to, data outside the program: a pydantic model, a class
a validation or storage library decorates, a type that is `Codable`.

Let `M` be the data models in the files read. For a model `m`, let `methods(m)` be the functions written in its
body (and, in Swift, in each extension of it), and `run(m)` the ones the framework or the language itself calls:
validators, serializers, coding, constructors, and the language's own protocol methods (`__str__`, `toJSON`,
`hash(into:)`).

    structure.model_methods = sum over m in M of | methods(m) - run(m) |

A file's share is the methods written in it. Beside the whole, never judged, is the split by how each method is
declared: `.method`, `.property`, `.classmethod`, `.staticmethod`.

This is a known measure, restricted. Chidamber and Kemerer's Weighted Methods per Class (source 8) is

    WMC = c1 + c2 + ... + cn        for a class with methods M1 ... Mn of complexity c1 ... cn

and "If all method complexities are considered to be unity, then WMC = n, the number of methods." The number here
is unit-weight WMC, taken over the data models only, less what is run for them. It is also the top of the fraction
that Lanza and Marinescu's Weight of a Class is (source 6): the methods of a class that are neither accessors nor
constructors.

## Why it is counted

The published work is split on this, and the larger share of the smell literature is on the other side (next
section). The number exists because of a design rule this repository's owner holds: a data model holds data, and
what acts on it lives in a class and a module of its own. The reasoning for the rule:

1. **A data model is a schema.** Its framework's own description is of a declaration, not of an object with
   behaviour: "Models are simply classes which inherit from BaseModel and define fields as annotated attributes",
   and "You can think of models as similar to structs in languages like C, or as the requirements of a single
   endpoint in an API" (pydantic, source 9). What the framework runs on a model is declared on the model because
   the framework needs it there. Nothing else needs to be.
2. **A class that is both is the worst of both.** Martin (source 1) separates the two kinds: "Objects hide their
   data behind abstractions and expose functions that operate on that data. Data structure expose their data and
   have no meaningful functions." A class with public data and significant methods is his hybrid: "unfortunate
   hybrid structures that are half object and half data structure. They have functions that do significant things,
   and they also have either public variables or public accessors and mutators". "They are the worst of both
   worlds. Avoid creating them." A data model's fields are public by construction, so every method on one that does
   significant work makes it this.
3. **His remedy is the rule.** Of a record class that has grown business methods: "The solution, of course, is to
   treat the Active Record as a data structure and to create separate objects that contain the business rules and
   that hide their internal data" (source 1).
4. **Behaviour kept apart can be reused and changed apart.** "Data structures expose data and have no significant
   behavior. This makes it easy to add new behaviors to existing data structures" (source 1). Sharvit's first
   principle of data-oriented programming is the same separation: "Separate code from data in a way that the code
   resides in functions whose behavior does not depend on data that is encapsulated in the function's context"
   (source 2). Goetz, for Java: "Data-oriented programming encourages us to model data as (immutable) data, and
   keep the code that embodies the business logic of how we act on that data separately" (source 3).
5. **Every importer of the schema pays for the method.** A method on the model brings what it needs (a client, a
   formatter, a clock) into the module every reader of the schema imports, and gives the schema reasons to change
   that are not its shape. This step is this repository's own reasoning; no work read here measures it.

## The work that argues the other way

- **Fowler calls the opposite an anti-pattern.** "Anemic Domain Model" (source 4): "This is one of those
  anti-patterns that's been around for quite a long time", and "The fundamental horror of this anti-pattern is
  that it's so contrary to the basic idea of object-oriented design; which is to combine data and process
  together." His Domain Model is "An object model of the domain that incorporates both behavior and data", and
  "Tell, Don't Ask" starts from the same point (source 4).
- **Data Class is a named smell, and its cure is to add behaviour.** Fowler and Beck (source 5): "These are
  classes that have fields, getting and setting methods for the fields, and nothing else", and in the second
  edition "Data classes are often a sign of behavior in the wrong place, which means you can make big progress by
  moving it from the client into the data class itself."
- **The metrics literature detects the same smell.** Lanza and Marinescu (source 6): "Data Classes ... are 'dumb'
  data holders without complex functionality but other classes strongly rely on them. The lack of functionally
  relevant methods may indicate that related data and behavior are not kept in one place". PMD ships it as the
  rule `DataClass`: "The lack of functionality may indicate that their behaviour is defined elsewhere, which is a
  sign of poor data-behaviour proximity." pylint's `too-few-public-methods` leans the same way.
- **Sharvit names the costs of his own principle** (source 2): "There is no control on what code can access what
  data", and more entities to keep.

How the two sides meet, as far as the sources themselves say:

- Fowler's objection is about the *domain* model. Of the object that carries data across a boundary he says
  something else: a Data Transfer Object is "An object that carries data between processes in order to reduce the
  number of method calls", and "Usually an assembler is used on the server side to transfer data between the DTO
  and any domain objects" (source 4): the behaviour is in another class. He also says where behaviour does not
  belong: "The logic that should be in a domain object is domain logic - validations, calculations, business
  rules", and putting "data source or presentation logic in a domain object" is "orthogonal to my view of anemia".
- The second edition of *Refactoring* adds an exception to Data Class: "one of the best exceptions is a record
  that's being used as a result record from a distinct function invocation" (source 5).
- Goetz: "The techniques of OOP and data-oriented programming are not at odds; they are different tools for
  different granularities and situations" (source 3).

So the rule is defensible for models that cross a boundary, which is what this number reads, and it is a choice,
not a settled finding. A repository whose design is a rich domain model built on these classes will see a high
number and may rightly leave it.

## What has been measured

No study was found that measures methods on data models against faults or effort. What exists is on the smell the
other side names:

- Sjøberg, Yamashita, Anda, Mockus and Dybå (source 7) had six developers maintain four systems and measured the
  effort against twelve smells, Data Class among them ("Classes with only data fields and/or access methods").
  "None of the 12 investigated smells was significantly associated with increased effort after we adjusted for
  file size and the number of changes", and "the 12 types of code smells turned out to be harmless with respect to
  effort." Data-only classes were not shown to cost anything.
- Arcelli Fontana and others (source 7) class data-only classes a framework imposes as false positives of the
  smell: of entity and transfer classes, "while they represent Data Classes, they serve the purpose of providing
  object-oriented access to the data model."
- Khomh and others (source 7) found that "classes participating in antipatterns are more change- and fault-prone
  than others", but Data Class is not among the thirteen they studied.

This weakens the case against data-only models. It is not evidence that methods on models cost anything, and the
number is held on the reasoning above.

## Sources

1. Martin, *Clean Code: A Handbook of Agile Software Craftsmanship*, Prentice Hall (2008), chapter 6, "Objects and
   Data Structures" (its sections "Data/Object Anti-Symmetry" and "Data Transfer Objects" are in the publisher's
   contents, <https://www.informit.com/store/clean-code-a-handbook-of-agile-software-craftsmanship-9780132350884>).
   Passages read in Google Books' index of the volume, <https://books.google.com/books?id=hjEFCAAAQBAJ>. This is
   the metric's `source`. The same author on his own site, "Classes vs. Data Structures" (2019),
   <https://blog.cleancoder.com/uncle-bob/2019/06/16/ObjectsAndDataStructures.html>: "A Data Structure is a set of
   data elements operated upon by implied functions", and "DTOs are data structures."
2. Sharvit, *Data-Oriented Programming*, Manning (2022), <https://www.manning.com/books/data-oriented-programming>.
   The principle read in the author's excerpt of the book,
   <https://blog.klipse.tech/databook/2022/06/22/separate-code-from-data.html>.
3. Goetz, "Data Oriented Programming in Java", InfoQ (2022),
   <https://www.infoq.com/articles/data-oriented-programming-java/>.
4. Fowler, on his own site: "Anemic Domain Model" (2003), <https://martinfowler.com/bliki/AnemicDomainModel.html>;
   "Domain Model", <https://martinfowler.com/eaaCatalog/domainModel.html>; "Data Transfer Object",
   <https://martinfowler.com/eaaCatalog/dataTransferObject.html>; "Tell, Don't Ask" (2013),
   <https://martinfowler.com/bliki/TellDontAsk.html>. The catalogue pages are of *Patterns of Enterprise
   Application Architecture*, Addison-Wesley (2002).
5. Fowler, with Beck, *Refactoring: Improving the Design of Existing Code*, Addison-Wesley, chapter 3, "Bad Smells
   in Code", Data Class: first edition (1999) and second (2018). Read in Google Books' index of each,
   <https://books.google.com/books?id=HmrDHwgkbPsC> and <https://books.google.com/books?id=2H1_DwAAQBAJ>.
6. Lanza and Marinescu, *Object-Oriented Metrics in Practice*, Springer (2006),
   <https://doi.org/10.1007/3-540-39538-5>. Read in Google Books' index, <https://books.google.com/books?id=gdLbgnaMaa0C>.
   Its Weight of a Class as PMD implements it: "Number of 'functional' public methods divided by the total number
   of public methods. Our definition of 'functional method' excludes constructors, getters, and setters."
   <https://docs.pmd-code.org/latest/pmd_rules_java_design.html> (the rule `DataClass`).
7. The studies:
   - Sjøberg, Yamashita, Anda, Mockus and Dybå, "Quantifying the Effect of Code Smells on Maintenance Effort", IEEE
     Transactions on Software Engineering 39(8) (2013), pages 1144 to 1156, <https://doi.org/10.1109/TSE.2012.89>.
     Read in the authors' accepted manuscript,
     <https://web-backend.simula.no/sites/default/files/publications/Simula.simula.1460.pdf>.
   - Arcelli Fontana, Dietrich, Walter, Yamashita and Zanoni, "Antipattern and Code Smell False Positives:
     Preliminary Conceptualization and Classification", SANER (2016), pages 609 to 613,
     <https://doi.org/10.1109/SANER.2016.84>. Read at <https://ir.cwi.nl/pub/25394/paper.pdf>.
   - Khomh, Di Penta, Guéhéneuc and Antoniol, "An Exploratory Study of the Impact of Antipatterns on Class Change-
     and Fault-Proneness", Empirical Software Engineering 17(3) (2012), pages 243 to 275,
     <https://doi.org/10.1007/s10664-011-9171-y>. Read at <https://swat.polymtl.ca/~foutsekh/docs/Prop-EMSE.pdf>.
8. Chidamber and Kemerer, "A Metrics Suite for Object Oriented Design", IEEE Transactions on Software Engineering
   20(6) (1994), pages 476 to 493, <https://doi.org/10.1109/32.295895>. Read in the scan on the second author's
   page, <https://sites.pitt.edu/~ckemerer/CK%20research%20papers/MetricForOOD_ChidamberKemerer94.pdf>, page 482.
   Its reason for the measure: "The number of methods and the complexity of methods involved is a predictor of how
   much time and effort is required to develop and maintain the class."
9. pydantic's documentation, "Models", <https://pydantic.dev/docs/validation/latest/concepts/models/>. The same
   page allows what this number counts: "Any custom methods or attributes will also be inherited."

## What other tools count

| Rule | What it says | Which way |
|---|---|---|
| detekt (Kotlin) `DataClassContainsFunctions` | "This rule reports functions inside data classes which have not been marked as a conversion function. Data classes should mainly be used to store data." Off by default; `conversionFunctionPrefix` exempts `to...`. <https://detekt.dev/docs/rules/style/> | this number's; the nearest thing to it |
| eslint-plugin-functional `no-mixed-types` | "This rule enforces that an aliased type literal or an interface only has one type of members, eg. only data properties or only functions." <https://github.com/eslint-functional/eslint-plugin-functional/blob/main/docs/rules/no-mixed-types.md> | this number's, for TypeScript's shapes |
| PMD `DataClass` | flags a class with many public fields and accessors and few methods of its own | the other |
| pylint `too-few-public-methods` (R0903) | "Used when class has too few public methods, so be sure it's really worth it." <https://pylint.readthedocs.io/en/stable/user_guide/messages/refactor/too-few-public-methods.html> | the other |

No rule of pylint, flake8 or ruff that flags a method on a pydantic model was found in the searches made.

## How it is read in each language

One reader for each language, kept by language in `regression_linter.quality.structure_ratchet.MODELS`. The tests are
`tests/test_model_methods.py`.

### Python (`PythonModels`, by the syntax tree)

A data model is a class that descends from pydantic's `BaseModel` or `RootModel`, through any number of the
repository's own classes. Run for it, and not counted:

| What | What pydantic's reference says |
|---|---|
| `@field_validator`, `@model_validator` | "Before validators: run before Pydantic's internal parsing and validation"; "After validators: run after the whole model has been validated." <https://pydantic.dev/docs/validation/latest/concepts/validators/> |
| `@field_serializer`, `@model_serializer` | "Decorator that enables custom field serialization." <https://pydantic.dev/docs/validation/latest/api/pydantic/functional_serializers/> |
| `@computed_field` | "Decorator to include property and cached_property when serializing models or dataclasses." <https://pydantic.dev/docs/validation/latest/api/pydantic/fields/> |
| `model_post_init` | "Override this method to perform additional initialization after __init__ and model_construct." <https://pydantic.dev/docs/validation/latest/api/pydantic/base_model/> |
| a dunder (`__str__`) | Python's own |

Kinds: a plain `def`; `@property` (and a setter, a deleter, `cached_property`); `@classmethod`; `@staticmethod`.

### TypeScript (`TypeScriptModels`, by tokens)

A data model is a class with a decorator of a model library on it or on one of its members, and a class that
extends one. The libraries are `TYPESCRIPT.model_modules`, by the module a decorator is imported from:

| Library | What its own page says a class is to it |
|---|---|
| class-validator | "Create your class and put some validation decorators on the properties you want to validate". <https://github.com/typestack/class-validator> |
| class-transformer | "Class-transformer allows you to transform plain object to some instance of class and versa." <https://github.com/typestack/class-transformer> |
| TypeORM | "Entity is a class that maps to a database table". <https://typeorm.io/docs/entity/entities/> |

NestJS's transfer objects are these classes: "A DTO is an object that defines the shape of data sent over the
network. You could define the DTO schema using TypeScript interfaces or plain classes, but classes are the
recommended choice." <https://docs.nestjs.com/controllers>

Run for it, and not counted: a member one of those libraries' decorators is on (TypeORM's listeners: "Any of your
entities can have methods with custom logic that listen to specific entity events",
<https://typeorm.io/docs/listeners-and-subscribers/>); the constructor; `toJSON`, `toString` and `valueOf`, which
JavaScript calls. Kinds: a method; `get` and `set` (property); `static` (staticmethod).

These libraries do not all agree with the rule. class-transformer's own example gives its `User` class `getName()`
and `isAdult()`. TypeORM documents both styles, and of the one this number favours says "In data mapper your
entities are very dumb - they just define their properties and may have some 'dummy' methods."
<https://typeorm.io/docs/guides/active-record-data-mapper/>

### Swift (`SwiftModels`, by tokens)

A data model is a type that conforms to `Codable`, `Decodable` or `Encodable` ("A type that can convert itself
into and out of an external representation", <https://developer.apple.com/documentation/swift/codable>), or
carries SwiftData's `@Model` ("Converts a Swift class into a stored model that's managed by SwiftData",
<https://developer.apple.com/documentation/swiftdata/model()>); a type that descends from one, or conforms to a
protocol that does; and every extension of one, in any file.

Run for it, and not counted: `init` (so `init(from:)`, "Creates a new instance by decoding from the given
decoder"), `deinit` and `subscript`; `encode(to:)` ("Encodes this value into the given encoder"); `hash(into:)`,
`description`, `debugDescription` and operators, which Swift's own protocols call; the nested `CodingKeys`, which
is no method. Kinds: `func` (method); a computed `var` (property); `class func` (classmethod); `static func`
(staticmethod).

## Limits

- **Python reads pydantic only.** A dataclass, an attrs class and an ORM's model are not read.
- **TypeScript reads classes only.** An interface, an object type and a zod schema hold no method's body, so they
  are not counted. eslint-plugin-functional's rule above counts a method member of an interface; here that would
  count every component's props that take a callback, which are no data model.
- **A property that holds a function is not counted** (`send = () => { ... }` in a TypeScript class).
- **The TypeScript libraries are a list of three.** A class another library reads is not seen until its module is
  added to `TYPESCRIPT.model_modules`.
- **Swift models are told by name.** Two types of one name in two modules are one, and a `typealias` of protocols
  is not followed.
- **Swift will run high.** Most value types of a Swift app are `Codable`, and the language's own style puts
  computed properties on them. The split by kind is there so the properties can be read apart from the methods.
- **TypeScript and Swift are read by tokens, not parsed.**
- **Whether a constructor counts is a choice.** A named constructor (`Order.of(row)`, a classmethod) is counted
  and shown as its own kind; the language's own constructor is not.

## Could not verify

- The page numbers of the book passages: Google Books shows the sentence, not the page.
- Lanza and Marinescu's thresholds for Data Class (their FEW, MANY, HIGH), and Marinescu's paper that first gave
  the detection strategy ("Detection Strategies: Metrics-Based Rules for Detecting Design Flaws", 2004): the record
  only.
- Li and Shatnawi, "An Empirical Study of the Bad Smells and Class Error Probability in the Post-Release
  Object-Oriented System Evolution" (2007): its finding on Data Class is known only as Sjøberg and others report
  it.
- Hickey, "Simple Made Easy" (2011): only a third party's transcript could be read, so it is not cited.
