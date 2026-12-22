// The playground page, and the small runnable editors on the home page.
import { Editor, Runner, DIAG, PLACE, codeFromHash, codeLink } from "./lychee.js";

const ROOT = document.documentElement.dataset.root || "./";
const MAX_OUT = 400000;

function esc(s) {
  return s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
}

// Writes the output of a run into `box`, turning places in main.lych into links that move
// the cursor there, and returns the lines that have a diagnostic.
class Output {
  constructor(box, editor) {
    this.box = box;
    this.editor = editor;
    this.size = 0;
    this.cut = false;
    this.marks = new Map();
    this.carry = { out: "", err: "" };
    box.addEventListener("click", (e) => {
      const a = e.target.closest("[data-line]");
      if (!a) return;
      e.preventDefault();
      this.editor.goto(+a.dataset.line, +(a.dataset.col || 1));
    });
  }

  clear() {
    this.box.innerHTML = "";
    this.size = 0;
    this.cut = false;
    this.marks = new Map();
    this.carry = { out: "", err: "" };
  }

  line(kind, text) {
    const d = DIAG.exec(text);
    if (d) {
      const [, ln, col, codeId, msg, fix] = d;
      if (!this.marks.has(+ln)) this.marks.set(+ln, msg);
      return `<div class="diag"><a href="#" data-line="${ln}" data-col="${col}" class="where">main.lych:${ln}:${col}</a> <span class="code">${codeId}</span> <span class="msg">${esc(msg)}</span>${fix ? `<div class="fix"><span class="fix-label">fix</span> ${esc(fix)}</div>` : ""}</div>`;
    }
    const html = esc(text).replace(PLACE, (m, ln) => `<a href="#" data-line="${ln}" class="where">${m}</a>`);
    return `<span class="${kind}">${html}</span>\n`;
  }

  // Text arrives in pieces; only whole lines are parsed, so the rest waits for the next one.
  write(kind, text) {
    if (this.cut) return;
    this.size += text.length;
    if (this.size > MAX_OUT) {
      this.cut = true;
      this.box.insertAdjacentHTML("beforeend", `<span class="note">The output stops here: more than ${MAX_OUT / 1000} KB.</span>\n`);
      return;
    }
    const all = this.carry[kind] + text;
    const parts = all.split("\n");
    this.carry[kind] = parts.pop();
    if (parts.length) this.box.insertAdjacentHTML("beforeend", parts.map((l) => this.line(kind, l)).join(""));
    this.box.scrollTop = this.box.scrollHeight;
  }

  end() {
    for (const k of ["out", "err"]) {
      if (this.carry[k]) this.box.insertAdjacentHTML("beforeend", this.line(k, this.carry[k]));
      this.carry[k] = "";
    }
  }

  status(text, cls = "") {
    this.box.insertAdjacentHTML("beforeend", `<div class="status ${cls}">${esc(text)}</div>`);
    this.box.scrollTop = this.box.scrollHeight;
  }
}

function describe(cmd, r) {
  if (r.stopped) return ["stopped", "bad"];
  const t = `${r.ms} ms${r.interpreted ? " · interpreted" : ""}`;
  if (cmd === "check") return r.code === 0 ? [`no errors · ${t}`, "good"] : [`errors · ${t}`, "bad"];
  if (r.code === 0) return [`exit 0 · ${t}`, "good"];
  if (r.code === 2) return [`stopped by a runtime error, exit 2 · ${t}`, "bad"];
  return [`exit ${r.code} · ${t}`, "bad"];
}

async function execute(runner, editor, out, cmd, stdin, buttons) {
  out.clear();
  for (const b of buttons) b.disabled = true;
  const stop = buttons.stop;
  if (stop) stop.hidden = false;
  const r = await runner.run(cmd, editor.value, stdin, (kind, text) => out.write(kind, text));
  out.end();
  const [text, cls] = describe(cmd, r);
  if (cmd === "check" && r.code === 0 && !out.box.textContent.trim()) out.box.innerHTML = "";
  out.status(text, cls);
  editor.mark(out.marks);
  for (const b of buttons) b.disabled = false;
  if (stop) stop.hidden = true;
}

// ---- the playground page ----

async function playground() {
  const examples = JSON.parse(document.getElementById("examples").textContent);
  const pick = document.getElementById("example");
  for (const ex of examples) pick.add(new Option(ex.title, ex.id));
  const saved = localStorage.getItem("lychee.play");
  const fromLink = await codeFromHash();
  const first = new URLSearchParams(location.search).get("example");
  let start = examples[0];
  if (first) start = examples.find((e) => e.id === first) || start;

  const runner = new Runner(ROOT);
  runner.start();
  const btn = (id) => document.getElementById(id);
  const buttons = [btn("run"), btn("check"), btn("test")];
  buttons.stop = btn("stop");
  const stdin = btn("stdin");
  const editor = new Editor(document.getElementById("editor"), fromLink ?? (first ? start.code : saved ?? start.code), {
    onRun: () => go("run"),
  });
  const out = new Output(document.getElementById("output"), editor);
  if (!fromLink && (first || saved === null)) pick.value = start.id;
  else pick.value = "";

  const go = (cmd) => execute(runner, editor, out, cmd, stdin.value, buttons);
  btn("run").onclick = () => go("run");
  btn("check").onclick = () => go("check");
  btn("test").onclick = () => go("test");
  btn("stop").onclick = () => runner.stop();
  pick.onchange = () => {
    const ex = examples.find((e) => e.id === pick.value);
    if (!ex) return;
    editor.value = ex.code;
    stdin.value = ex.stdin || "";
    out.clear();
    history.replaceState(null, "", `?example=${ex.id}`);
  };
  let timer = 0;
  editor.onChange((text) => {
    clearTimeout(timer);
    timer = setTimeout(() => localStorage.setItem("lychee.play", text), 300);
    if (pick.value && examples.find((e) => e.id === pick.value)?.code !== text) pick.value = "";
  });
  btn("share").onclick = async () => {
    const url = new URL(await codeLink(ROOT, editor.value), location.href).href;
    history.replaceState(null, "", url);
    const note = btn("shared");
    try {
      await navigator.clipboard.writeText(url);
      note.textContent = "Link copied";
    } catch {
      note.textContent = "Link in the address bar";
    }
    note.hidden = false;
    setTimeout(() => (note.hidden = true), 2500);
  };
  const toggle = btn("stdin-toggle");
  toggle.onclick = () => {
    const open = document.body.classList.toggle("with-stdin");
    toggle.setAttribute("aria-expanded", open);
    if (open) stdin.focus();
  };
  if (start.stdin && !fromLink) stdin.value = start.stdin;
}

// ---- runnable samples on the home page ----

function samples() {
  for (const host of document.querySelectorAll("[data-sample]")) {
    const src = host.querySelector("script[type='text/plain']").textContent.replace(/^\n/, "");
    const box = host.querySelector(".sample-out");
    const runBtn = host.querySelector(".run");
    const editor = new Editor(host.querySelector(".sample-editor"), src, { onRun: () => go(), lineNumbers: false });
    const out = new Output(box, editor);
    let runner = null;
    const go = async () => {
      runner ??= new Runner(ROOT);
      box.hidden = false;
      await execute(runner, editor, out, "run", "", [runBtn]);
    };
    runBtn.onclick = go;
    host.querySelector(".open").onclick = async (e) => {
      e.preventDefault();
      location.href = await codeLink(ROOT, editor.value);
    };
  }
}

if (document.getElementById("editor")) playground();
samples();
