// Runs a program and shows what it prints, for the playground and the programs of the home page.
import { PLACE } from "./lychee.js";

const MAX_OUT = 400000;

function esc(s) {
  return s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
}

// Writes the output of a run into `box`, turning places in main.lych into links that move
// the cursor there, and returns the lines that have a diagnostic.
export class Output {
  // brief: of several remedies only the first, which is the one that Apply makes.
  constructor(box, editor, { brief = false } = {}) {
    this.box = box;
    this.editor = editor;
    this.brief = brief;
    // Runs the program again, after an edit was applied.
    this.again = null;
    this.size = 0;
    this.cut = false;
    this.marks = new Map();
    this.carry = { out: "", err: "" };
    box.addEventListener("click", (e) => {
      const change = e.target.closest("[data-fix]");
      if (change) {
        const edits = change.dataset.fix === "all" ? this.mistakes.flatMap((m) => m.edits || []) : this.mistakes[change.dataset.fix].edits;
        // Of a program that was changed since, only a new run knows the places.
        if (this.editor.value === this.source) this.editor.apply(edits);
        this.again?.();
        // Out of the text again: a phone would show its keyboard.
        return this.box.focus({ preventScroll: true });
      }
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
    const html = esc(text).replace(PLACE, (m, ln) => `<a href="#" data-line="${ln}" class="where">${m}</a>`);
    return `<span class="${kind}">${html}</span>\n`;
  }

  // What the compiler refused, each with its remedy and, where it knows the edit, a button for it.
  refuse(mistakes) {
    this.mistakes = mistakes;
    const html = mistakes.map((m, k) => {
      const mine = m.file === "main.lych", place = `${m.file}:${m.line}:${m.col}`;
      if (mine && !this.marks.has(m.line)) this.marks.set(m.line, m.message);
      const first = m.fix.split(", ");
      const fix = this.brief && m.edits && first.length > 1 ? `${first[0]}, …` : m.fix;
      const button = m.edits ? ` <button type="button" data-fix="${k}" aria-label="Apply the fix of line ${m.line}">Apply</button>` : "";
      return `<div class="diag">${mine ? `<a href="#" data-line="${m.line}" data-col="${m.col}" class="where">${place}</a>` : place} <span class="code">${m.code}</span> <span class="msg">${esc(m.message)}</span>${fix ? `<div class="fix"><span><span class="fix-label">fix:</span> ${esc(fix)}</span>${button}</div>` : ""}</div>`;
    });
    const known = mistakes.filter((m) => m.edits).length;
    if (known > 1) html.push(`<button type="button" class="all" data-fix="all">Apply all ${known}</button>`);
    this.box.insertAdjacentHTML("beforeend", html.join(""));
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
  out.source = editor.value;
  out.again = () => execute(runner, editor, out, cmd, stdin, buttons);
  for (const b of buttons) b.disabled = true;
  const stop = buttons.stop;
  if (stop) stop.hidden = false;
  out.box.classList.add("busy");
  const r = await runner.run(cmd, editor.value, stdin, (kind, what) => {
    if (kind === "mistakes") out.refuse(what);
    else if (kind === "wait") out.box.insertAdjacentHTML("beforeend", '<span class="status wait">Loading the compiler. That happens once.</span>');
    else if (kind === "ready") out.box.querySelector(".wait")?.remove();
    else out.write(kind, what);
  });
  out.box.classList.remove("busy");
  out.end();
  const [text, cls] = describe(cmd, r);
  if (cmd === "check" && r.code === 0 && !out.box.textContent.trim()) out.box.innerHTML = "";
  out.status(text, cls);
  editor.mark(out.marks);
  for (const b of buttons) b.disabled = false;
  if (stop) stop.hidden = true;
}
