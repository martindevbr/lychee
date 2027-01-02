// Syntax colouring and a small code editor for Lychee, shared by every page.
// No dependencies: the editor is a textarea over a coloured <pre> with the same metrics.

const KEYWORDS = new Set(["fn", "struct", "enum", "match", "extern", "import", "const", "global", "test", "if", "else",
  "while", "for", "in", "return", "break", "continue", "fail", "catch", "or", "var", "as", "assert", "defer", "errdefer"]);
const TYPES = new Set(["int", "float", "byte", "bool", "str", "chan", "map", "i32", "f32", "u8", "i8", "u16", "i16", "u32", "wchar", "ptr"]);
const CONSTS = new Set(["true", "false", "none"]);

function esc(s) {
  return s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
}

function span(cls, text) {
  return `<span class="t-${cls}">${esc(text)}</span>`;
}

// Returns HTML for Lychee source. Strings may span lines and hold ${...} with code inside.
export function highlight(src) {
  let out = "";
  let i = 0;
  const n = src.length;
  let prevWord = "";
  // Stack of open interpolations: the brace depth inside each.
  const interp = [];

  function stringBody() {
    // i is just after the opening quote; returns when the string closes or an interpolation opens.
    let start = i;
    while (i < n) {
      const c = src[i];
      if (c === "\\") {
        if (i > start) out += span("str", src.slice(start, i));
        out += span("esc", src.slice(i, i + 2));
        i += 2;
        start = i;
        continue;
      }
      if (c === "$" && src[i + 1] === "{") {
        if (i > start) out += span("str", src.slice(start, i));
        out += span("punc", "${");
        i += 2;
        interp.push(0);
        return false;
      }
      if (c === '"') {
        out += span("str", src.slice(start, i + 1));
        i++;
        return true;
      }
      i++;
    }
    if (i > start) out += span("str", src.slice(start, i));
    return true;
  }

  while (i < n) {
    const c = src[i];
    if (c === "/" && src[i + 1] === "/") {
      let e = src.indexOf("\n", i);
      if (e < 0) e = n;
      out += span("com", src.slice(i, e));
      i = e;
      continue;
    }
    if (c === '"') {
      out += '<span class="t-str">"</span>';
      i++;
      stringBody();
      continue;
    }
    if (interp.length && (c === "{" || c === "}")) {
      if (c === "{") {
        interp[interp.length - 1]++;
      } else if (interp[interp.length - 1] === 0) {
        interp.pop();
        out += span("punc", "}");
        i++;
        stringBody();
        continue;
      } else {
        interp[interp.length - 1]--;
      }
      out += esc(c);
      i++;
      continue;
    }
    if (c === "'") {
      const m = /^'(?:\\.|[^'\\\n])'/.exec(src.slice(i, i + 6));
      if (m) {
        out += span("str", m[0]);
        i += m[0].length;
        continue;
      }
    }
    if (/[0-9]/.test(c)) {
      const m = /^(?:0[xX][0-9a-fA-F_]+|\d[\d_]*(?:\.\d[\d_]*)?(?:[eE][+-]?\d+)?)/.exec(src.slice(i));
      out += span("num", m[0]);
      i += m[0].length;
      continue;
    }
    if (/[A-Za-z_]/.test(c)) {
      const m = /^[A-Za-z_]\w*/.exec(src.slice(i));
      const w = m[0];
      const after = src.slice(i + w.length, i + w.length + 2);
      let cls = null;
      if (KEYWORDS.has(w) || (w === "type" && (i === 0 || src[i - 1] === "\n") && /^ [A-Z]/.test(after))) cls = "kw";
      else if (CONSTS.has(w)) cls = "const";
      else if (TYPES.has(w) && !after.startsWith("(")) cls = "type";
      else if (prevWord === "fn" || prevWord === "struct" || prevWord === "enum") cls = "def";
      else if (/^[A-Z]/.test(w)) cls = "type";
      else if (after.startsWith("(") || after.startsWith("[")) cls = after.startsWith("(") ? "call" : null;
      out += cls ? span(cls, w) : esc(w);
      prevWord = w;
      i += w.length;
      continue;
    }
    if (c === "?" || c === "!") {
      const op = src[i + 1] === "=" && c === "!" ? "!=" : c;
      out += span(op === "!=" ? "op" : "prop", op);
      i += op.length;
      continue;
    }
    if (c === ":" && src[i + 1] === "=") {
      out += span("op", ":=");
      i += 2;
      continue;
    }
    if (c === "=" && src[i + 1] === ">") {
      out += span("op", "=>");
      i += 2;
      continue;
    }
    if (c !== " " && c !== "\t" && c !== "\n") prevWord = c === "(" || c === "[" ? prevWord : "";
    out += esc(c);
    i++;
  }
  return out;
}

// True when a code block of the docs is Lychee rather than a shell command or output.
export function looksLikeLychee(text) {
  return /(^|\n)\s*(fn |struct |enum |import "|test "|\w+ := )/.test(text) || /\bfn\s*\(/.test(text);
}

// ---- links to the playground ----

async function deflate(text) {
  const bytes = new TextEncoder().encode(text);
  if (typeof CompressionStream === "undefined") return "t" + b64(bytes);
  const cs = new Blob([bytes]).stream().pipeThrough(new CompressionStream("deflate-raw"));
  return "z" + b64(new Uint8Array(await new Response(cs).arrayBuffer()));
}

async function inflate(s) {
  const bytes = unb64(s.slice(1));
  if (s[0] === "t") return new TextDecoder().decode(bytes);
  const ds = new Blob([bytes]).stream().pipeThrough(new DecompressionStream("deflate-raw"));
  return new TextDecoder().decode(await new Response(ds).arrayBuffer());
}

function b64(bytes) {
  let s = "";
  for (let i = 0; i < bytes.length; i += 0x8000) s += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
  return btoa(s).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

function unb64(s) {
  const bin = atob(s.replace(/-/g, "+").replace(/_/g, "/"));
  const out = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i);
  return out;
}

export async function codeLink(root, text) {
  return `${root}play/#code=${await deflate(text)}`;
}

export async function codeFromHash() {
  const m = /[#&]code=([A-Za-z0-9_-]+)/.exec(location.hash);
  if (!m) return null;
  try {
    return await inflate(m[1]);
  } catch {
    return null;
  }
}

// ---- editor ----

export class Editor {
  constructor(host, text, { onRun, lineNumbers = true } = {}) {
    this.host = host;
    host.classList.add("editor");
    host.innerHTML = `<div class="ed-gutter" aria-hidden="true"></div><div class="ed-body"><pre class="ed-view" aria-hidden="true"><code></code></pre><textarea spellcheck="false" autocapitalize="off" autocomplete="off" autocorrect="off" aria-label="Lychee source"></textarea></div>`;
    this.gutter = host.querySelector(".ed-gutter");
    if (!lineNumbers) this.gutter.remove();
    this.view = host.querySelector("code");
    this.pre = host.querySelector("pre");
    this.ta = host.querySelector("textarea");
    this.marks = new Map();
    this.onRun = onRun;
    this.listeners = [];
    this.ta.value = text;
    this.ta.addEventListener("input", () => this.changed());
    this.ta.addEventListener("scroll", () => this.sync());
    this.ta.addEventListener("keydown", (e) => this.key(e));
    this.changed();
  }

  get value() {
    return this.ta.value;
  }

  set value(t) {
    this.ta.value = t;
    this.ta.selectionStart = this.ta.selectionEnd = 0;
    this.ta.scrollTop = 0;
    this.changed();
  }

  onChange(f) {
    this.listeners.push(f);
  }

  changed() {
    this.marks.clear();
    this.render();
    for (const f of this.listeners) f(this.value);
  }

  render() {
    // A trailing newline needs a character after it to take up a line in the <pre>.
    this.view.innerHTML = highlight(this.ta.value) + "\n";
    if (this.gutter.isConnected) {
      const lines = this.ta.value.split("\n").length;
      let g = "";
      for (let k = 1; k <= lines; k++) {
        const m = this.marks.get(k);
        g += m ? `<span class="ln mark" title="${esc(m)}">${k}</span>` : `<span class="ln">${k}</span>`;
      }
      this.gutter.innerHTML = g;
    }
    this.sync();
  }

  sync() {
    this.pre.scrollTop = this.ta.scrollTop;
    this.pre.scrollLeft = this.ta.scrollLeft;
    if (this.gutter.isConnected) this.gutter.scrollTop = this.ta.scrollTop;
  }

  // Marks lines that have a diagnostic: Map of line number to message.
  mark(lines) {
    this.marks = lines;
    this.render();
  }

  goto(line, col = 1) {
    const rows = this.ta.value.split("\n");
    let at = 0;
    for (let k = 0; k < line - 1 && k < rows.length; k++) at += rows[k].length + 1;
    at += Math.max(0, col - 1);
    this.ta.focus();
    this.ta.setSelectionRange(at, at);
    const lh = parseFloat(getComputedStyle(this.ta).lineHeight) || 20;
    const want = (line - 1) * lh;
    if (want < this.ta.scrollTop || want > this.ta.scrollTop + this.ta.clientHeight - 2 * lh) {
      this.ta.scrollTop = Math.max(0, want - this.ta.clientHeight / 3);
    }
  }

  key(e) {
    const ta = this.ta;
    if ((e.ctrlKey || e.metaKey) && e.key === "Enter") {
      e.preventDefault();
      if (this.onRun) this.onRun();
      return;
    }
    if (e.key === "Escape") {
      // Leaves the editor, so that Tab moves focus again.
      ta.blur();
      return;
    }
    const { selectionStart: s, selectionEnd: t, value: v } = ta;
    const lineStart = v.lastIndexOf("\n", s - 1) + 1;
    if (e.key === "Tab") {
      e.preventDefault();
      if (s === t && !e.shiftKey) {
        this.insert("\t");
        return;
      }
      // Indent or outdent every selected line.
      const end = t > s && v[t - 1] === "\n" ? t - 1 : t;
      const block = v.slice(lineStart, end);
      const lines = block.split("\n");
      const changed = lines.map((l) => (e.shiftKey ? l.replace(/^(\t| {1,4})/, "") : "\t" + l)).join("\n");
      ta.setSelectionRange(lineStart, end);
      document.execCommand("insertText", false, changed) || this.replaceRange(lineStart, end, changed);
      ta.setSelectionRange(lineStart, lineStart + changed.length);
      return;
    }
    if (e.key === "Enter" && !e.shiftKey && !e.altKey) {
      e.preventDefault();
      const indent = /^[\t ]*/.exec(v.slice(lineStart, s))[0];
      const before = v.slice(lineStart, s).trimEnd();
      const opens = before.endsWith("{") || before.endsWith("(") || before.endsWith("[");
      const closes = /^[\t ]*[}\])]/.test(v.slice(t, v.indexOf("\n", t) < 0 ? v.length : v.indexOf("\n", t)));
      if (opens && closes) {
        this.insert("\n" + indent + "\t" + "\n" + indent);
        const at = s + 1 + indent.length + 1;
        ta.setSelectionRange(at, at);
        return;
      }
      this.insert("\n" + indent + (opens ? "\t" : ""));
      return;
    }
    if ((e.key === "}" || e.key === ")" || e.key === "]") && s === t) {
      const head = v.slice(lineStart, s);
      if (/^\t+$/.test(head)) {
        e.preventDefault();
        ta.setSelectionRange(s - 1, s);
        this.insert(e.key);
      }
    }
  }

  insert(text) {
    const ta = this.ta;
    // execCommand keeps the browser's undo history; the fallback does not.
    if (!document.execCommand("insertText", false, text)) {
      this.replaceRange(ta.selectionStart, ta.selectionEnd, text);
    }
  }

  // Makes the edits of the compiler, the last first. It counts columns in bytes.
  apply(edits) {
    const at = (line, col) => {
      const rows = this.value.split("\n");
      const before = new TextDecoder().decode(new TextEncoder().encode(rows[line - 1]).subarray(0, col - 1));
      return rows.slice(0, line - 1).reduce((n, row) => n + row.length + 1, before.length);
    };
    this.ta.focus({ preventScroll: true });
    for (const e of [...edits].sort((a, b) => b.line - a.line || b.col - a.col)) {
      this.ta.setSelectionRange(at(e.line, e.col), at(e.end_line, e.end_col));
      this.insert(e.text);
    }
  }

  replaceRange(a, b, text) {
    const ta = this.ta;
    ta.value = ta.value.slice(0, a) + text + ta.value.slice(b);
    ta.setSelectionRange(a + text.length, a + text.length);
    this.changed();
  }
}

// ---- running programs ----

// A connection can fail, or stop in the middle without an error, and the browser then waits for
// ever. So what failed, or is not here after this many milliseconds, is asked for once more; of
// two requests the first to be done counts, and after some tries the reader gets a message.
const PATIENCE = 8000;

// Compiled modules, by file: a worker that Stop ended is replaced without loading them again.
const modules = new Map();

async function compiled(url, signal) {
  const res = await fetch(url, { signal });
  if (!res.ok) throw new Error(`cannot load the compiler (${res.status})`);
  if (WebAssembly.compileStreaming && res.headers.get("content-type") === "application/wasm") return WebAssembly.compileStreaming(res);
  return WebAssembly.compile(await res.arrayBuffer());
}

// Loads it past the cache, which may wait for the first request. It is given up when nothing
// comes for a while, and not when a slow connection takes long.
async function compiledAgain(url) {
  const gone = new AbortController();
  let timer = 0;
  const wait = () => {
    clearTimeout(timer);
    timer = setTimeout(() => gone.abort(new Error("cannot load the compiler: the connection does not answer")), 2 * PATIENCE);
  };
  try {
    wait();
    const res = await fetch(url, { signal: gone.signal, cache: "reload" });
    if (!res.ok) throw new Error(`cannot load the compiler (${res.status})`);
    const parts = [];
    for (const from = res.body.getReader(); ;) {
      const { done, value } = await from.read();
      if (done) break;
      parts.push(value);
      wait();
    }
    return await WebAssembly.compile(await new Blob(parts).arrayBuffer());
  } finally {
    clearTimeout(timer);
  }
}

function moduleOf(url) {
  if (!modules.has(url)) {
    const m = new Promise((ok, no) => {
      const first = new AbortController();
      let second = null;
      const again = () => second ??= compiledAgain(url).catch(() => compiledAgain(url)).then(ok, no).finally(() => first.abort());
      const late = setTimeout(again, PATIENCE);
      compiled(url, first.signal).then(ok, again).finally(() => clearTimeout(late));
    });
    modules.set(url, m);
    // A failed download is tried again at the next run.
    m.catch(() => modules.delete(url));
  }
  return modules.get(url);
}

// One worker that compiles and runs; a stopped run throws it away and starts another.
export class Runner {
  constructor(root) {
    this.root = root;
    this.worker = null;
    this.busy = null;
    // The promise of the worker, which has the compiler then.
    this.ready = null;
  }

  start() {
    if (!this.worker) {
      this.ready = Promise.all([this.employ(0), moduleOf(`${this.root}static/compiler.wasm`)]).then(([w, module]) => {
        w.postMessage({ type: "compiler", module });
        return w;
      });
      // The next run begins anew.
      const ready = this.ready;
      ready.catch(() => { if (!this.busy && this.ready === ready) this.stop(); });
    }
    return this.ready;
  }

  // The promise of a worker that has said its first word.
  employ(tries) {
    return new Promise((ok, no) => {
      const w = new Worker(`${this.root}static/worker.js${tries ? `?try=${tries}` : ""}`);
      this.worker = w;
      const again = (e) => {
        clearTimeout(late);
        if (this.worker !== w) return;
        w.terminate();
        if (tries === 2) no(new Error(`cannot start the playground: ${e?.message || "its files do not load"}`));
        else setTimeout(() => { if (this.worker === w) ok(this.employ(tries + 1)); }, 300 * tries);
      };
      const late = setTimeout(again, PATIENCE * (tries + 1));
      w.onmessage = () => { clearTimeout(late); ok(w); };
      // A file did not come: the browser says so here and nowhere else.
      w.onerror = again;
    });
  }

  // cmd: "run", "check" or "test". on(kind, text) receives "out" and "err", or
  // "mistakes" with the list of them, and "wait" and "ready" when the compiler is not there yet.
  run(cmd, code, stdin, on) {
    if (this.busy) this.stop();
    const ready = this.start();
    return new Promise((resolve) => {
      const busy = this.busy = { resolve, on };
      const failed = (e) => {
        clearTimeout(soon);
        if (this.busy !== busy) return;
        on("ready");
        on("err", `${e.message || e}\n`);
        this.busy = null;
        this.stop();
        resolve({ code: -1, ms: 0 });
      };
      const late = setTimeout(() => { if (this.busy === busy) on("err", "Still loading the compiler.\n"); }, PATIENCE);
      const soon = setTimeout(() => { if (this.busy === busy) on("wait"); }, 200);
      ready.then((w) => {
        clearTimeout(soon);
        if (this.busy === busy) on("ready");
        if (this.busy !== busy) return;
        w.onmessage = ({ data }) => {
          if (data.type === "out" || data.type === "err") on(data.type, data.text);
          else if (data.type === "mistakes") on(data.type, data.mistakes);
          else if (data.type === "exit") {
            this.busy = null;
            resolve(data);
          } else if (data.type === "fatal") {
            on("err", data.text + "\n");
            this.busy = null;
            resolve({ code: -1, ms: 0 });
          }
        };
        // An error that nobody caught there: no answer comes any more.
        w.onerror = failed;
        w.postMessage({ type: "run", cmd, code, stdin });
      }).catch(failed).finally(() => clearTimeout(late));
    });
  }

  stop() {
    if (this.worker) this.worker.terminate();
    this.worker = null;
    if (this.busy) {
      this.busy.resolve({ code: null, stopped: true, ms: 0 });
      this.busy = null;
    }
  }
}

// Runtime reports name a line as "(main.lych:12)" or "at main.lych:12".
export const PLACE = /main\.lych:(\d+)/g;
