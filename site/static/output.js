// Runs a program and shows what it prints, for the playground and the programs of the home page.
import { DIAG, PLACE } from "./lychee.js";

const MAX_OUT = 400000;

function esc(s) {
  return s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
}

// Writes the output of a run into `box`, turning places in main.lych into links that move
// the cursor there, and returns the lines that have a diagnostic.
export class Output {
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
      return `<div class="diag"><a href="#" data-line="${ln}" data-col="${col}" class="where">main.lych:${ln}:${col}</a> <span class="code">${codeId}</span> <span class="msg">${esc(msg)}</span>${fix ? `<div class="fix"><span class="fix-label">fix:</span> ${esc(fix)}</div>` : ""}</div>`;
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
  const t = `${r.ms} ms`;
  if (cmd === "check") return r.code === 0 ? [`no errors · ${t}`, "good"] : [`errors · ${t}`, "bad"];
  if (r.code === 0) return [`exit 0 · ${t}`, "good"];
  if (r.code === 2) return [`stopped by a runtime error, exit 2 · ${t}`, "bad"];
  return [`exit ${r.code} · ${t}`, "bad"];
}

export async function execute(runner, editor, out, cmd, stdin, buttons) {
  out.clear();
  for (const b of buttons) b.disabled = true;
  const stop = buttons.stop;
  if (stop) stop.hidden = false;
  out.box.classList.add("busy");
  const r = await runner.run(cmd, editor.value, stdin, (kind, text) => out.write(kind, text));
  out.box.classList.remove("busy");
  out.end();
  const [text, cls] = describe(cmd, r);
  if (cmd === "check" && r.code === 0 && !out.box.textContent.trim()) out.box.innerHTML = "";
  out.status(text, cls);
  editor.mark(out.marks);
  for (const b of buttons) b.disabled = false;
  if (stop) stop.hidden = true;
}
