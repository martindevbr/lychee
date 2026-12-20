// Lychee for VS Code: starts `lychee lsp` and connects it to the editor.
//
// VS Code has no language client built in, and this extension has no npm dependencies,
// so this file is a small client of its own: it frames JSON-RPC messages on the server's
// stdin and stdout and turns the answers into VS Code objects.
"use strict";

const vscode = require("vscode");
const cp = require("child_process");

const SELECTOR = { language: "lychee" };

/** One running server process. */
class Connection {
	constructor(command, log, onNotification, onExit) {
		this.log = log;
		this.nextId = 1;
		this.pending = new Map();
		this.buffer = Buffer.alloc(0);
		this.proc = cp.spawn(command, ["lsp"], { stdio: ["pipe", "pipe", "pipe"] });
		this.proc.stdout.on("data", (chunk) => this.receive(chunk, onNotification));
		this.proc.stderr.on("data", (chunk) => log.append(chunk.toString()));
		this.proc.on("error", (err) => {
			log.appendLine("cannot start " + command + ": " + err.message);
			onExit(err);
		});
		this.proc.on("exit", (code) => {
			for (const p of this.pending.values()) p.reject(new Error("the Lychee server stopped"));
			this.pending.clear();
			onExit(code);
		});
	}

	receive(chunk, onNotification) {
		this.buffer = Buffer.concat([this.buffer, chunk]);
		for (;;) {
			const end = this.buffer.indexOf("\r\n\r\n");
			if (end < 0) return;
			const header = this.buffer.slice(0, end).toString("ascii");
			const m = /Content-Length:\s*(\d+)/i.exec(header);
			const length = m ? parseInt(m[1], 10) : 0;
			if (this.buffer.length < end + 4 + length) return;
			const body = this.buffer.slice(end + 4, end + 4 + length).toString("utf8");
			this.buffer = this.buffer.slice(end + 4 + length);
			let msg;
			try {
				msg = JSON.parse(body);
			} catch (e) {
				this.log.appendLine("bad message from the server: " + e.message);
				continue;
			}
			if (msg.id !== undefined && msg.method === undefined) {
				const p = this.pending.get(msg.id);
				if (!p) continue;
				this.pending.delete(msg.id);
				if (msg.error) p.reject(new Error(msg.error.message));
				else p.resolve(msg.result);
			} else if (msg.method) {
				onNotification(msg.method, msg.params);
			}
		}
	}

	write(msg) {
		msg.jsonrpc = "2.0";
		const body = Buffer.from(JSON.stringify(msg), "utf8");
		this.proc.stdin.write("Content-Length: " + body.length + "\r\n\r\n");
		this.proc.stdin.write(body);
	}

	request(method, params) {
		const id = this.nextId++;
		return new Promise((resolve, reject) => {
			this.pending.set(id, { resolve, reject });
			this.write({ id, method, params });
		});
	}

	notify(method, params) {
		this.write({ method, params });
	}

	stop() {
		const p = this.request("shutdown", null).catch(() => {});
		return p.then(() => {
			this.notify("exit", null);
			setTimeout(() => this.proc.kill(), 1000);
		});
	}
}

// ---- conversions between the protocol and VS Code ----

const pos = (p) => new vscode.Position(p.line, p.character);
const range = (r) => new vscode.Range(pos(r.start), pos(r.end));
const lspPos = (p) => ({ line: p.line, character: p.character });
const lspRange = (r) => ({ start: lspPos(r.start), end: lspPos(r.end) });
const location = (l) => new vscode.Location(vscode.Uri.parse(l.uri), range(l.range));
const docId = (doc) => ({ uri: doc.uri.toString() });
const at = (doc, p) => ({ textDocument: docId(doc), position: lspPos(p) });

function markdown(text) {
	if (!text) return undefined;
	return new vscode.MarkdownString(typeof text === "string" ? text : text.value);
}

function textEdit(e) {
	return new vscode.TextEdit(range(e.range), e.newText);
}

function workspaceEdit(we) {
	const out = new vscode.WorkspaceEdit();
	for (const uri of Object.keys((we && we.changes) || {})) {
		for (const e of we.changes[uri]) out.replace(vscode.Uri.parse(uri), range(e.range), e.newText);
	}
	return out;
}

function diagnostic(d) {
	const out = new vscode.Diagnostic(range(d.range), d.message, vscode.DiagnosticSeverity.Error);
	out.code = d.code;
	out.source = d.source || "lychee";
	return out;
}

function completionItem(it) {
	// The protocol counts kinds from 1, VS Code from 0.
	const out = new vscode.CompletionItem(it.label, (it.kind || 1) - 1);
	out.detail = it.detail;
	out.documentation = markdown(it.documentation);
	out.sortText = it.sortText;
	out.filterText = it.filterText;
	if (it.insertText !== undefined) out.insertText = it.insertTextFormat === 2 ? new vscode.SnippetString(it.insertText) : it.insertText;
	if (it.textEdit) {
		out.range = range(it.textEdit.range);
		out.insertText = it.textEdit.newText;
	}
	if (it.additionalTextEdits) out.additionalTextEdits = it.additionalTextEdits.map(textEdit);
	return out;
}

function documentSymbol(s) {
	const out = new vscode.DocumentSymbol(s.name, s.detail || "", s.kind - 1, range(s.range), range(s.selectionRange));
	out.children = (s.children || []).map(documentSymbol);
	return out;
}

function signatureHelp(h) {
	if (!h) return undefined;
	const out = new vscode.SignatureHelp();
	out.signatures = h.signatures.map((s) => {
		const info = new vscode.SignatureInformation(s.label, markdown(s.documentation));
		info.parameters = (s.parameters || []).map((p) => new vscode.ParameterInformation(p.label));
		return info;
	});
	out.activeSignature = h.activeSignature || 0;
	out.activeParameter = h.activeParameter || 0;
	return out;
}

// ---- the extension ----

let conn = null;
let restarts = 0;

function activate(context) {
	const log = vscode.window.createOutputChannel("Lychee");
	const diags = vscode.languages.createDiagnosticCollection("lychee");
	context.subscriptions.push(log, diags);

	const sendOpen = (doc) => {
		if (!conn || doc.languageId !== "lychee") return;
		conn.notify("textDocument/didOpen", { textDocument: { uri: doc.uri.toString(), languageId: "lychee", version: doc.version, text: doc.getText() } });
	};

	const start = () => {
		const config = vscode.workspace.getConfiguration("lychee");
		if (config.get("server.enable", true) === false) return;
		const command = config.get("path", "lychee") || "lychee";
		const c = new Connection(
			command,
			log,
			(method, params) => {
				if (method === "textDocument/publishDiagnostics") diags.set(vscode.Uri.parse(params.uri), params.diagnostics.map(diagnostic));
				else if (method === "window/logMessage") log.appendLine(params.message);
			},
			(code) => {
				if (conn !== c) return;
				conn = null;
				diags.clear();
				if (code !== 0 && restarts < 3) {
					restarts++;
					log.appendLine("the Lychee server stopped (" + code + "); starting it again");
					setTimeout(start, 500);
				} else if (code !== 0) {
					vscode.window.showErrorMessage("The Lychee language server stopped. Check the `lychee.path` setting, then run `Lychee: Restart Language Server`.");
				}
			}
		);
		conn = c;
		c.request("initialize", { processId: process.pid, rootUri: null, capabilities: {}, initializationOptions: { snippets: false } })
			.then(() => {
				c.notify("initialized", {});
				for (const doc of vscode.workspace.textDocuments) sendOpen(doc);
			})
			.catch((e) => log.appendLine("initialize failed: " + e.message));
	};

	// Requests made before the server answers `initialize` wait in the server's input.
	const ask = (method, params) => (conn ? conn.request(method, params) : Promise.resolve(null));

	context.subscriptions.push(
		vscode.workspace.onDidOpenTextDocument(sendOpen),
		vscode.workspace.onDidChangeTextDocument((e) => {
			if (!conn || e.document.languageId !== "lychee" || e.contentChanges.length === 0) return;
			conn.notify("textDocument/didChange", {
				textDocument: { uri: e.document.uri.toString(), version: e.document.version },
				contentChanges: e.contentChanges.map((ch) => ({ range: lspRange(ch.range), text: ch.text })),
			});
		}),
		vscode.workspace.onDidSaveTextDocument((doc) => {
			if (conn && doc.languageId === "lychee") conn.notify("textDocument/didSave", { textDocument: docId(doc) });
		}),
		vscode.workspace.onDidCloseTextDocument((doc) => {
			if (conn && doc.languageId === "lychee") conn.notify("textDocument/didClose", { textDocument: docId(doc) });
		}),
		vscode.languages.registerHoverProvider(SELECTOR, {
			provideHover: (doc, p) =>
				ask("textDocument/hover", at(doc, p)).then((h) => (h ? new vscode.Hover(markdown(h.contents), h.range ? range(h.range) : undefined) : undefined)),
		}),
		vscode.languages.registerDefinitionProvider(SELECTOR, {
			provideDefinition: (doc, p) => ask("textDocument/definition", at(doc, p)).then((l) => (l ? location(l) : undefined)),
		}),
		vscode.languages.registerReferenceProvider(SELECTOR, {
			provideReferences: (doc, p, ctx) =>
				ask("textDocument/references", Object.assign(at(doc, p), { context: { includeDeclaration: ctx.includeDeclaration } })).then((ls) => (ls || []).map(location)),
		}),
		vscode.languages.registerCompletionItemProvider(
			SELECTOR,
			{
				provideCompletionItems: (doc, p) =>
					ask("textDocument/completion", at(doc, p)).then((r) => (r ? new vscode.CompletionList(r.items.map(completionItem), !!r.isIncomplete) : undefined)),
			},
			".",
			'"'
		),
		vscode.languages.registerSignatureHelpProvider(SELECTOR, { provideSignatureHelp: (doc, p) => ask("textDocument/signatureHelp", at(doc, p)).then(signatureHelp) }, "(", ","),
		vscode.languages.registerDocumentSymbolProvider(SELECTOR, {
			provideDocumentSymbols: (doc) => ask("textDocument/documentSymbol", { textDocument: docId(doc) }).then((ss) => (ss || []).map(documentSymbol)),
		}),
		vscode.languages.registerRenameProvider(SELECTOR, {
			prepareRename: (doc, p) =>
				ask("textDocument/prepareRename", at(doc, p)).then((r) => {
					if (!r) throw new Error("This name cannot be renamed.");
					return { range: range(r.range), placeholder: r.placeholder };
				}),
			provideRenameEdits: (doc, p, newName) => ask("textDocument/rename", Object.assign(at(doc, p), { newName })).then(workspaceEdit),
		}),
		vscode.languages.registerCodeActionsProvider(
			SELECTOR,
			{
				provideCodeActions: (doc, r, ctx) =>
					ask("textDocument/codeAction", { textDocument: docId(doc), range: lspRange(r), context: { diagnostics: [] } }).then((acts) =>
						(acts || []).map((a) => {
							const out = new vscode.CodeAction(a.title, vscode.CodeActionKind.QuickFix);
							out.edit = workspaceEdit(a.edit);
							out.isPreferred = !!a.isPreferred;
							out.diagnostics = ctx.diagnostics.filter((d) => (a.diagnostics || []).some((x) => x.code === d.code && x.range.start.line === d.range.start.line));
							return out;
						})
					),
			},
			{ providedCodeActionKinds: [vscode.CodeActionKind.QuickFix] }
		),
		vscode.commands.registerCommand("lychee.restartServer", () => {
			restarts = 0;
			const old = conn;
			conn = null;
			diags.clear();
			(old ? old.stop() : Promise.resolve()).then(start);
		}),
		vscode.workspace.onDidChangeConfiguration((e) => {
			if (e.affectsConfiguration("lychee")) vscode.commands.executeCommand("lychee.restartServer");
		})
	);
	start();
}

function deactivate() {
	const old = conn;
	conn = null;
	return old ? old.stop() : undefined;
}

module.exports = { activate, deactivate };
