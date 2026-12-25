// Runs extension.js against the real `lychee lsp` with a stand-in for the `vscode` module,
// so the client can be tested without VS Code. From the repository root, after
// `lychee run tools/build.lych`:
//
//   node editors/vscode/test/client_test.js [path/to/lychee]
"use strict";

const fs = require("fs");
const path = require("path");
const Module = require("module");

const root = path.resolve(__dirname, "..", "..", "..");
const exe =
	process.argv[2] ||
	["lychee.exe", "lychee"].map((n) => path.join(root, "target", "release", n)).find((p) => fs.existsSync(p));
if (!exe) {
	console.error("build the compiler first: lychee run tools/build.lych");
	process.exit(2);
}

// ---- a small part of the VS Code API ----

class Position {
	constructor(line, character) {
		this.line = line;
		this.character = character;
	}
}
class Range {
	constructor(start, end) {
		this.start = start;
		this.end = end;
	}
}
class Uri {
	constructor(s) {
		this.s = s;
	}
	static parse(s) {
		return new Uri(s);
	}
	toString() {
		return this.s;
	}
}
const providers = {};
const handlers = {};
const collections = [];
const register = (name) => (selector, provider) => {
	providers[name] = provider;
	return { dispose() {} };
};
const on = (name) => (fn) => {
	handlers[name] = fn;
	return { dispose() {} };
};
const vscode = {
	Position,
	Range,
	Uri,
	Location: class {
		constructor(uri, range) {
			this.uri = uri;
			this.range = range;
		}
	},
	Hover: class {
		constructor(contents, range) {
			this.contents = contents;
			this.range = range;
		}
	},
	MarkdownString: class {
		constructor(value) {
			this.value = value;
		}
	},
	SnippetString: class {
		constructor(value) {
			this.value = value;
		}
	},
	TextEdit: class {
		constructor(range, newText) {
			this.range = range;
			this.newText = newText;
		}
	},
	CompletionItem: class {
		constructor(label, kind) {
			this.label = label;
			this.kind = kind;
		}
	},
	CompletionList: class {
		constructor(items, isIncomplete) {
			this.items = items;
			this.isIncomplete = isIncomplete;
		}
	},
	SignatureHelp: class {},
	SignatureInformation: class {
		constructor(label, documentation) {
			this.label = label;
			this.documentation = documentation;
		}
	},
	ParameterInformation: class {
		constructor(label) {
			this.label = label;
		}
	},
	DocumentSymbol: class {
		constructor(name, detail, kind, range, selectionRange) {
			Object.assign(this, { name, detail, kind, range, selectionRange });
		}
	},
	WorkspaceEdit: class {
		constructor() {
			this.edits = [];
		}
		replace(uri, range, newText) {
			this.edits.push({ uri: uri.toString(), range, newText });
		}
	},
	CodeAction: class {
		constructor(title, kind) {
			this.title = title;
			this.kind = kind;
		}
	},
	CodeActionKind: { QuickFix: "quickfix" },
	Diagnostic: class {
		constructor(range, message, severity) {
			Object.assign(this, { range, message, severity });
		}
	},
	DiagnosticSeverity: { Error: 0 },
	languages: {
		createDiagnosticCollection() {
			const c = {
				map: new Map(),
				set(uri, d) {
					this.map.set(uri.toString(), d);
				},
				clear() {
					this.map.clear();
				},
				dispose() {},
			};
			collections.push(c);
			return c;
		},
		registerHoverProvider: register("hover"),
		registerDefinitionProvider: register("definition"),
		registerReferenceProvider: register("references"),
		registerCompletionItemProvider: register("completion"),
		registerSignatureHelpProvider: register("signature"),
		registerDocumentSymbolProvider: register("symbols"),
		registerRenameProvider: register("rename"),
		registerCodeActionsProvider: register("actions"),
	},
	workspace: {
		textDocuments: [],
		getConfiguration: () => ({ get: (k, d) => (k === "path" ? exe : d) }),
		onDidOpenTextDocument: on("open"),
		onDidChangeTextDocument: on("change"),
		onDidSaveTextDocument: on("save"),
		onDidCloseTextDocument: on("close"),
		onDidChangeConfiguration: on("config"),
	},
	window: {
		createOutputChannel: () => ({ append: (s) => process.stderr.write(s), appendLine: (s) => console.error(s), dispose() {} }),
		showErrorMessage: (m) => console.error("error message: " + m),
	},
	commands: {
		registerCommand: (name, fn) => {
			handlers[name] = fn;
			return { dispose() {} };
		},
		executeCommand: (name) => handlers[name](),
	},
};

const load = Module._load;
Module._load = function (request, parent, isMain) {
	if (request === "vscode") return vscode;
	return load.apply(this, arguments);
};

// ---- the test ----

let failed = 0;
function check(cond, what) {
	console.log((cond ? "ok   " : "FAIL ") + what);
	if (!cond) failed++;
}

function fileUri(p) {
	let s = path.resolve(p).replace(/\\/g, "/");
	if (!s.startsWith("/")) s = "/" + s;
	return "file://" + s.replace(/ /g, "%20");
}

function at(text, needle, offset) {
	const i = text.indexOf(needle) + (offset || 0);
	const before = text.slice(0, i);
	const line = before.split("\n").length - 1;
	return new Position(line, i - (before.lastIndexOf("\n") + 1));
}

const wait = (cond, ms) =>
	new Promise((resolve) => {
		const t0 = Date.now();
		const tick = () => (cond() || Date.now() - t0 > ms ? resolve(cond()) : setTimeout(tick, 20));
		tick();
	});

async function main() {
	const ext = require(path.join(root, "editors", "vscode", "extension.js"));
	const context = { subscriptions: [] };
	ext.activate(context);
	const file = path.join(root, "tests", "lsp", "main.lych");
	let text = fs.readFileSync(file, "utf8").replace(/\r\n/g, "\n");
	const doc = { uri: Uri.parse(fileUri(file)), languageId: "lychee", version: 1, getText: () => text };
	// The server is started; give it the document as VS Code would.
	await new Promise((r) => setTimeout(r, 300));
	handlers.open(doc);
	const diags = collections[0].map;
	check(await wait(() => diags.has(doc.uri.toString()), 5000), "diagnostics arrive");
	check(diags.get(doc.uri.toString()).length === 0, "no errors in a correct file");

	const h = await providers.hover.provideHover(doc, at(text, "total(items)"));
	check(h && h.contents.value.includes("fn total(items []Item) int"), "hover");
	const d = await providers.definition.provideDefinition(doc, at(text, "double(n)"));
	check(d && d.uri.toString().endsWith("lib.lych") && d.range.start.line === 1, "definition");
	const refs = await providers.references.provideReferences(doc, at(text, "qty int"), { includeDeclaration: true });
	check(refs.length === 3, "references");
	const syms = await providers.symbols.provideDocumentSymbols(doc);
	check(syms.map((s) => s.name).join(",") === "LIMIT,Item,Shape,total,area,main" && syms[1].children.length === 2, "document symbols");
	const prep = await providers.rename.prepareRename(doc, at(text, "total(items)"));
	check(prep.placeholder === "total", "prepare rename");
	const we = await providers.rename.provideRenameEdits(doc, at(text, "total(items)"), "sum_all");
	check(we.edits.length === 2 && we.edits.every((e) => e.newText === "sum_all"), "rename");

	// Typing: an incremental change, as VS Code reports it.
	const old = "n := total(items)";
	const start = at(text, old, 5);
	text = text.replace(old, "n := totl(items)");
	doc.version = 2;
	handlers.change({ document: doc, contentChanges: [{ range: new Range(start, new Position(start.line, start.character + 5)), text: "totl" }] });
	check(await wait(() => (diags.get(doc.uri.toString()) || []).length === 1, 5000), "an error appears after a change");
	const err = diags.get(doc.uri.toString())[0];
	check(err.code === "E011" && err.message.includes("fix: did you mean `total`?"), "the error has its fix");
	const acts = await providers.actions.provideCodeActions(doc, err.range, { diagnostics: [err] });
	check(acts.length === 1 && acts[0].edit.edits[0].newText === "total" && acts[0].diagnostics.length === 1, "quick fix");

	const sig = await providers.signature.provideSignatureHelp(doc, at(text, "double(n)", 7));
	check(sig && sig.signatures[0].label === "fn double(x int) int" && sig.signatures[0].parameters[0].label[0] === 10, "signature help");
	const comp = await providers.completion.provideCompletionItems(doc, at(text, "println(len(text)", 0));
	const labels = comp.items.map((i) => i.label);
	check(["items", "n", "text", "total", "println", "Item"].every((l) => labels.includes(l)), "completion");
	const snippet = comp.items.find((i) => i.kind === 14);
	check(!snippet, "the server leaves snippets to the extension's own snippet file");

	await ext.deactivate();
	console.log(failed ? failed + " failed" : "all passed");
	process.exit(failed ? 1 : 0);
}

main().catch((e) => {
	console.error(e);
	process.exit(1);
});
