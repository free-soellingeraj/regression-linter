// THE PRIVACY PART'S TYPESCRIPT FACTS: read by the project's own TypeScript compiler, never run.
//
//   node privacy_facts.mjs < asked.json   →   facts as JSON on stdout
//
// Run by `regression_linter/quality/privacy.py` (`TypeScriptReading`) in the project's folder, which is where the
// project's `typescript` is loaded from. What it is handed, on its standard input (`TsAsked`): the personal models'
// file, the file whose type aliases carry their names, the type names that say nothing, the files to read, the files
// never to open, and every word it decides by (the closed sets of `privacy.py`, so that no word is written twice).
// Nothing here decides what is allowed.
//
// PERSONAL is a type, never a name: a type the generated file names for a personal model (one with a personal
// field), or one holding such a type in a union, an array, a property or a generic's constraint. A file HOLDS
// personal data when any expression in it has such a type; in such a file a value whose type says nothing is
// personal too.
//
// A SINK is a call shape: a network call (`fetch`), a new connection (`new WebSocket`), a beacon; a console call; the
// browser's storage, and a write to an IndexedDB object store; a posted message. Each is keyed by its file, its
// enclosing function (`Class.method`, a named function, a const's arrow), and its line.
//
// IT FLOWS when an argument or the receiver is personal: of a personal type, a personal field of a personal value (a
// field the model keeps is not), a name initialised from a personal value, or anything built from one, except a
// length, a truth value or a `typeof`.
//
// A FILE THE REPOSITORY LEAVES OUT IS NEVER OPENED: the compiler's host answers that it does not exist, even where a
// file read imports it, so its types are unknown, as an unresolved import's are.
import fs from "node:fs";
import path from "node:path";
import { createRequire } from "node:module";

const asked = JSON.parse(fs.readFileSync(0, "utf8"));
const words = asked.words;
const ts = createRequire(path.join(process.cwd(), "package.json"))(words.typescript ?? "typescript");
const personal = JSON.parse(fs.readFileSync(asked.personal, "utf8"));
/** Each personal model by name, with its personal and its kept fields: only a model with a personal field. */
const models = new Map(personal.models.filter((m) => m.personal.length > 0).map((m) => [m.name, m]));

const NETWORK_CALLS = new Set(words.network_calls);
const NETWORK_NEW = new Set(words.network_new);
const STORAGE_NAMES = new Set(words.storage);
const STORE_WRITES = new Set(words.store_writes);
const OPAQUE = new Set(words.opaque);
const BROWSER = words.browser;
const SINK = words.sinks;
const UNTYPED = new Set(asked.untyped);
const UNTYPED_FLAGS = ts.TypeFlags.Any | ts.TypeFlags.Unknown;
const refused = new Set(asked.refused.map((file) => path.resolve(file)));
const files = asked.files.map((file) => path.resolve(file));
const generated = path.resolve(asked.generated);

const options = { allowJs: false, jsx: ts.JsxEmit.Preserve, strict: true, noEmit: true,
  target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.ESNext, moduleResolution: ts.ModuleResolutionKind.Bundler,
  lib: ["lib.es2022.d.ts", "lib.dom.d.ts"], skipLibCheck: true };
const host = ts.createCompilerHost(options);
const open = (file) => !refused.has(path.resolve(file));
const { fileExists, readFile, getSourceFile } = host;
host.fileExists = (file) => open(file) && fileExists.call(host, file);
host.readFile = (file) => (open(file) ? readFile.call(host, file) : undefined);
host.getSourceFile = (file, ...rest) => (open(file) ? getSourceFile.call(host, file, ...rest) : undefined);
const program = ts.createProgram(files.filter(open), options, host);
const checker = program.getTypeChecker();

/** Each personal model's type, by identity: the generated alias of its name. A generated model is often
 *  `Readonly<{...}>`, so the type a value carries is named `Readonly`, never the model; the type itself is the same
 *  object wherever the alias is used. */
const byType = new Map();
const out = { files: [], holders: [], sinks: [], personal: [], declared: [] };
for (const source of program.getSourceFiles()) {
  if (path.resolve(source.fileName) !== generated) continue;
  const declared = [];
  for (const statement of source.statements) {
    if (ts.isTypeAliasDeclaration(statement) || ts.isInterfaceDeclaration(statement)
        || ts.isClassDeclaration(statement) || ts.isEnumDeclaration(statement)) {
      if (statement.name) declared.push(statement.name.text);
    }
    if (ts.isTypeAliasDeclaration(statement) && models.has(statement.name.text)) {
      byType.set(checker.getTypeAtLocation(statement.name), statement.name.text);
      out.personal.push({ path: path.resolve(source.fileName), name: statement.name.text });
    }
  }
  if (out.personal.length) {
    out.declared.push(...declared.map((name) => ({ path: path.resolve(source.fileName), name })));
  }
}

let untypedIsPersonal = false;

/** The personal model a type is, or holds in a union, an array, a property or a generic's constraint; the untyped
 *  marker when `untypedIsPersonal`; null for none. */
function modelOf(type, depth = 0) {
  if (!type || depth > 3) return null;
  if (byType.has(type)) return byType.get(type);
  const name = type.aliasSymbol?.name ?? type.getSymbol()?.name;
  if (name && models.has(name)) return name;
  if (untypedIsPersonal && ((name && UNTYPED.has(name)) || (type.flags & UNTYPED_FLAGS))) return "<untyped>";
  const constraint = type.flags & ts.TypeFlags.Instantiable ? checker.getBaseConstraintOfType(type) : undefined;
  const element = checker.getIndexTypeOfType(type, ts.IndexKind.Number);
  const properties = type.flags & ts.TypeFlags.Object && !element
    ? checker.getPropertiesOfType(type).map((p) => checker.getTypeOfSymbol(p)) : [];
  for (const part of [...(type.isUnionOrIntersection() ? type.types : []), constraint, element,
    ...(type.aliasTypeArguments ?? []), ...properties]) {
    const found = part && part !== type ? modelOf(part, depth + 1) : null;
    if (found) return found;
  }
  return null;
}

function personalExpr(node, seen = new Set()) {
  if (!node || seen.has(node)) return false;
  seen.add(node);
  if (ts.isParenthesizedExpression(node) || ts.isAwaitExpression(node) || ts.isAsExpression(node)
      || ts.isNonNullExpression(node) || ts.isSpreadElement(node)) return personalExpr(node.expression, seen);
  if (ts.isTypeOfExpression(node) || ts.isLiteralExpression(node) || node.kind === ts.SyntaxKind.TrueKeyword
      || node.kind === ts.SyntaxKind.FalseKeyword || node.kind === ts.SyntaxKind.NullKeyword) return false;
  if (ts.isPropertyAccessExpression(node)) {
    if (OPAQUE.has(node.name.text)) return false;
    const owner = modelOf(checker.getTypeAtLocation(node.expression));
    if (owner && models.has(owner)) return !models.get(owner).kept.includes(node.name.text);
    if (modelOf(checker.getTypeAtLocation(node))) return true;
    return personalExpr(node.expression, seen);
  }
  if (modelOf(checker.getTypeAtLocation(node))) return true;
  if (ts.isIdentifier(node)) {
    const symbol = checker.getSymbolAtLocation(node);
    for (const declaration of symbol?.declarations ?? []) {
      if (ts.isVariableDeclaration(declaration) && declaration.initializer
          && declaration.getSourceFile() === node.getSourceFile()) {
        if (personalExpr(declaration.initializer, seen)) return true;
      }
    }
    return false;
  }
  if (ts.isCallExpression(node)) {
    const callee = node.expression;
    if (ts.isIdentifier(callee) && callee.text === BROWSER.BOOLEAN) return false;
    return node.arguments.some((a) => personalExpr(a, seen))
      || (ts.isPropertyAccessExpression(callee) && personalExpr(callee.expression, seen));
  }
  let found = false;
  ts.forEachChild(node, (child) => { found ||= personalExpr(child, seen); });
  return found;
}

/** The enclosing function's name: `Class.method`, a function's name, a const's arrow; the module's name for none. */
function siteOf(node) {
  const parts = [];
  for (let at = node.parent; at; at = at.parent) {
    if ((ts.isFunctionDeclaration(at) || ts.isClassDeclaration(at) || ts.isMethodDeclaration(at)) && at.name) {
      parts.unshift(at.name.getText());
    } else if ((ts.isArrowFunction(at) || ts.isFunctionExpression(at)) && ts.isVariableDeclaration(at.parent)) {
      parts.unshift(at.parent.name.getText());
    } else if (ts.isConstructorDeclaration(at)) {
      parts.unshift("constructor");
    }
  }
  return parts.length ? parts.join(".") : words.module;
}

function sinkOf(node) {
  if (ts.isNewExpression(node) && ts.isIdentifier(node.expression) && NETWORK_NEW.has(node.expression.text)) {
    return SINK.NETWORK;
  }
  if (!ts.isCallExpression(node)) return null;
  const callee = node.expression;
  if (ts.isIdentifier(callee)) {
    if (callee.text === BROWSER.POST_MESSAGE) return SINK.POST_MESSAGE;    // a Worker's own global
    return NETWORK_CALLS.has(callee.text) ? SINK.NETWORK : null;
  }
  if (!ts.isPropertyAccessExpression(callee)) return null;
  const method = callee.name.text;
  const owner = callee.expression.getText();
  if (owner === BROWSER.CONSOLE) return SINK.LOG;
  if (owner === BROWSER.NAVIGATOR && method === BROWSER.SEND_BEACON) return SINK.NETWORK;
  if (STORAGE_NAMES.has(owner) || owner === BROWSER.COOKIE) return SINK.BROWSER_STORAGE;
  if (method === BROWSER.POST_MESSAGE) return SINK.POST_MESSAGE;
  if (STORE_WRITES.has(method)
      && checker.getTypeAtLocation(callee.expression).getSymbol()?.name === BROWSER.OBJECT_STORE) {
    return SINK.BROWSER_STORAGE;
  }
  return null;
}

const asked_files = new Set(files);
for (const source of program.getSourceFiles()) {
  const file = path.resolve(source.fileName);
  if (!asked_files.has(file)) continue;
  out.files.push(file);
  // First: does the file hold a personal type? Untyped values count only once it does.
  untypedIsPersonal = false;
  let holds = false;
  const holding = (node) => {
    if (!holds && ts.isExpression(node) && modelOf(checker.getTypeAtLocation(node))) holds = true;
    if (!holds) ts.forEachChild(node, holding);
  };
  holding(source);
  untypedIsPersonal = holds;
  const visit = (node) => {
    const sink = sinkOf(node);
    if (sink) {
      const line = source.getLineAndCharacterOfPosition(node.getStart()).line + 1;
      const receiver = ts.isPropertyAccessExpression(node.expression) ? node.expression.expression : null;
      const flows = (node.arguments ?? []).some((a) => personalExpr(a)) || (receiver !== null && personalExpr(receiver));
      out.sinks.push({ path: file, site: siteOf(node), sink, line, flows });
    }
    ts.forEachChild(node, visit);
  };
  visit(source);
  if (holds) out.holders.push(file);
}
process.stdout.write(JSON.stringify(out) + "\n");
