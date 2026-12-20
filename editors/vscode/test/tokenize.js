// Optional check with the real TextMate engine (the one VS Code uses).
//
// Install the two packages OUTSIDE this repository, then point NODE_PATH at them:
//   mkdir /tmp/lychee-tm && cd /tmp/lychee-tm && npm init -y && npm i vscode-textmate vscode-oniguruma
//   NODE_PATH=/tmp/lychee-tm/node_modules node editors/vscode/test/tokenize.js file.lych [more.lych]
//
// Prints each token as: line:start-end  text  scopes. With --check it prints nothing
// but a summary, and exits 1 if any token carries an invalid.illegal scope or a rule
// is still open at the end of a file.
const fs = require("fs");
const path = require("path");
const textmate = require("vscode-textmate");
const oniguruma = require("vscode-oniguruma");

const args = process.argv.slice(2);
const check = args.includes("--check");
const files = args.filter((a) => a !== "--check");
if (files.length === 0) {
	console.error("usage: node tokenize.js [--check] file.lych ...");
	process.exit(2);
}

const wasmPath = require.resolve("vscode-oniguruma/release/onig.wasm");
const wasm = fs.readFileSync(wasmPath).buffer;
const onigLib = oniguruma.loadWASM(wasm).then(() => ({
	createOnigScanner: (patterns) => new oniguruma.OnigScanner(patterns),
	createOnigString: (s) => new oniguruma.OnigString(s),
}));

const registry = new textmate.Registry({
	onigLib,
	loadGrammar: async (scopeName) => {
		if (scopeName !== "source.lychee") return null;
		const p = path.join(__dirname, "..", "syntaxes", "lychee.tmLanguage.json");
		return textmate.parseRawGrammar(fs.readFileSync(p, "utf8"), p);
	},
});

registry.loadGrammar("source.lychee").then((grammar) => {
	let problems = 0;
	for (const file of files) {
		const lines = fs.readFileSync(file, "utf8").split(/\r?\n/);
		let state = textmate.INITIAL;
		lines.forEach((line, i) => {
			const r = grammar.tokenizeLine(line, state);
			for (const t of r.tokens) {
				const text = line.slice(t.startIndex, t.endIndex);
				if (t.scopes.some((s) => s.startsWith("invalid.illegal"))) {
					problems++;
					console.log(`${file}:${i + 1} invalid token ${JSON.stringify(text)}`);
				}
				if (!check) {
					console.log(`${i + 1}:${t.startIndex}-${t.endIndex}\t${JSON.stringify(text)}\t${t.scopes.slice(1).join(" ")}`);
				}
			}
			state = r.ruleStack;
		});
		if (state.depth > 1) {
			problems++;
			console.log(`${file}: rule left open at end of file`);
		}
	}
	console.log(problems === 0 ? "OK" : `${problems} problem(s)`);
	process.exit(problems === 0 ? 0 : 1);
});
