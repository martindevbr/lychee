// The home page: the opening, the lanes and the bars that are drawn when they come into view,
// and the programs that run, whose text becomes an editor. The page is complete without this file.
import { Editor, Runner, codeLink } from "./lychee.js";
import { Output, execute } from "./output.js";
import "./copy.js";

const runner = new Runner("");

for (const host of document.querySelectorAll("[data-program]")) {
  const place = host.querySelector(".runner-code");
  const box = host.querySelector(".output");
  const button = host.querySelector(".run");
  // The editor takes the room that the text had, so nothing moves.
  place.style.height = `${place.offsetHeight}px`;
  const lanes = host.parentNode.querySelector("#lanes");
  live({ place, box, button, open: host.querySelector(".open"), text: place.textContent, lanes });
}

// Makes an editor of `place` and lets `button` run what is in it. Gives the function that runs it.
function live({ place, box, button, open, text, lanes, brief }) {
  const editor = new Editor(place, text, { onRun: () => go(), lineNumbers: false });
  const out = new Output(box, editor, { brief });
  let running = false;
  const go = async () => {
    if (running) return runner.stop();
    // One worker for all programs of the page: another one that runs is ended first.
    if (runner.busy) runner.stop();
    running = true;
    button.textContent = "Stop";
    const measured = lanes && measure(lanes, out);
    await execute(runner, editor, out, "run", "", []);
    measured?.();
    running = false;
    button.textContent = "Run";
  };
  button.onclick = go;
  open.onclick = async (e) => {
    e.preventDefault();
    location.href = await codeLink("", editor.value);
  };
  return go;
}

// ---- one program at a time ----

// Without this file they stand below each other. The editors above have taken their heights already.
function tabs() {
  const list = document.querySelector(".tabs"), panels = [...document.querySelectorAll("[data-tab]")];
  const choose = (n, focus) => {
    panels.forEach((p, k) => { p.hidden = k !== n; });
    [...list.children].forEach((b, k) => { b.ariaSelected = k === n; b.tabIndex = k === n ? 0 : -1; });
    if (focus) list.children[n].focus();
  };
  panels.forEach((panel, n) => {
    const b = document.createElement("button");
    Object.assign(b, { type: "button", role: "tab", id: `tab-${n}`, textContent: panel.dataset.tab, onclick: () => choose(n) });
    b.setAttribute("role", "tab");
    b.setAttribute("aria-controls", panel.id = `program-${n}`);
    panel.setAttribute("role", "tabpanel");
    panel.setAttribute("aria-labelledby", b.id);
    list.append(b);
  });
  list.onkeydown = (e) => {
    const step = { ArrowRight: 1, ArrowLeft: -1 }[e.key], at = [...list.children].indexOf(e.target);
    if (step && at >= 0) { e.preventDefault(); choose((at + step + panels.length) % panels.length, true); }
  };
  list.hidden = false;
  choose(0);
}
tabs();

const still = matchMedia("(prefers-reduced-motion: reduce)");
const page = document.documentElement.classList;

// ---- the opening ----

// The rind opens, the program is typed, the compiler refuses it and names the change, the change
// is made, and it runs. All text is on the page from the start and is only uncovered, so nothing
// moves out of its place. Every part is an animation with its own delay: pausing pauses them all.
function opening() {
  const fruit = document.querySelector(".fruit");
  const button = fruit.querySelector(".replay");
  const lines = [...fruit.querySelectorAll(".fruit-code code")];
  const [first, error, fix, second, printed] = fruit.querySelectorAll(".fruit-said > div");
  const wrong = fruit.querySelector(".wrong"), change = wrong.querySelector("ins");
  let parts = [];

  const show = (el, frames, delay, duration, easing = "ease-out", more = {}) =>
    parts.push(el.animate(frames, { delay, duration, easing, fill: "backwards", ...more }));
  const type = (el, at, each) => {
    const n = el.textContent.length;
    show(el, { clipPath: ["inset(-9px 100% -9px -9px)", "inset(-9px -9px -9px -9px)"] }, at, n * each, `steps(${n})`);
    return at + n * each;
  };
  const appear = (el, at) => show(el, { opacity: [0, 1] }, at, 140);

  const play = async () => {
    page.remove("opening", "playing");
    // The peel begins again.
    void fruit.offsetWidth;
    page.add("opening", "playing");
    run();
  };
  const run = async () => {
    try { sessionStorage.peeled = 1; } catch {}
    page.add("playing");
    parts = fruit.getAnimations({ subtree: true });
    let at = 750;
    for (const line of lines) at = type(line, at, 11) + 35;
    at = type(first, at + 300, 16);
    const refused = at + 200;
    appear(error, refused);
    appear(fix, refused + 450);
    const repaired = refused + 1900;
    show(wrong, { opacity: [0, 1, 1, 0], offset: [0, 0.08, 0.92, 1] }, refused, repaired - refused, "linear", { pseudoElement: "::before" });
    show(change, { opacity: [0, 1], transform: ["scale(1.9)", "none"] }, repaired, 260, "cubic-bezier(0.2, 0.7, 0.2, 1)");
    at = type(second, repaired + 550, 16);
    appear(printed, at + 200);
    button.hidden = false;
    button.textContent = "Pause";
    const mine = parts;
    await Promise.allSettled(mine.map((a) => a.finished));
    if (parts !== mine) return;
    parts = [];
    page.remove("opening", "playing");
    button.textContent = "Play again";
  };
  button.onclick = () => {
    if (!parts.length) return play();
    const go = parts.some((a) => a.playState === "paused");
    for (const a of parts) if (a.playState !== "finished") go ? a.play() : a.pause();
    button.textContent = go ? "Pause" : "Continue";
  };
  // The program of the fruit becomes one to write in, with its mistake back in it.
  const own = fruit.querySelector(".own");
  own.hidden = false;
  own.onclick = () => {
    clearTimeout(window.lycheeOpens);
    const mine = parts;
    parts = [];
    for (const a of mine) a.cancel();
    page.remove("opening", "playing");
    button.remove();
    const place = fruit.querySelector(".fruit-code"), box = fruit.querySelector(".fruit-said");
    fruit.classList.add("live");
    box.classList.add("output");
    live({ place, box, button: own, open: fruit.querySelector(".fruit-acts a"), text: place.dataset.source, brief: true })();
  };
  if (page.contains("opening")) {
    // On a phone the fruit is further down: it opens when it is reached.
    clearTimeout(window.lycheeOpens);
    new IntersectionObserver((entries, seen) => {
      if (!entries.some((e) => e.isIntersecting)) return;
      seen.disconnect();
      if (page.contains("opening") && button.isConnected) run();
    }, { threshold: 0.45 }).observe(fruit);
  } else button.hidden = still.matches;
  still.addEventListener("change", () => {
    if (still.matches) for (const a of parts) a.finish();
    if (!parts.length) page.remove("opening");
    button.hidden = still.matches;
  });
}
opening();

// ---- drawn when it comes into view ----

// Only what lies below the window is taken back first, so nobody sees it disappear.
function drawn(elements, share) {
  if (still.matches) return;
  const seen = new IntersectionObserver((entries) => {
    for (const e of entries) if (e.isIntersecting) {
      e.target.classList.add("drawn");
      e.target.classList.remove("armed");
      seen.unobserve(e.target);
    }
  }, { threshold: share });
  for (const el of elements) if (el.getBoundingClientRect().top > innerHeight) {
    el.classList.add("armed");
    seen.observe(el);
  }
}
const groups = [...document.querySelectorAll(".chart tbody")];
for (const g of groups) g.querySelectorAll("i").forEach((bar, n) => bar.style.setProperty("--n", n));
drawn(groups, 0.5);

// ---- the lanes, measured ----

// Reads the lines "threads: 2 ... ms: 41" of the running program: the lanes of the threads that
// work move, and stop at the length of the time they took. The longest time is the whole width.
function measure(figure, out) {
  const rows = [...figure.querySelectorAll(".lane-group")], times = new Map();
  // As they were: a run that gives no times leaves the lanes as it found them.
  const before = figure.cloneNode(true).querySelectorAll(".lane-group");
  let text = "";
  const draw = (over) => {
    const most = Math.max(...times.values());
    rows.forEach((row, k) => {
      const ms = times.get(row.dataset.threads);
      const working = !over && ms === undefined && k === times.size;
      row.classList.remove("armed", "drawn");
      row.classList.toggle("timed", ms !== undefined);
      row.classList.toggle("working", working);
      row.classList.toggle("waiting", ms === undefined && !working);
      row.querySelector(".took").textContent = ms === undefined ? (working ? "working" : "") : `${ms} ms`;
      if (ms !== undefined) row.style.setProperty("--part", most ? ms / most : 1);
    });
  };
  const write = out.write;
  out.write = function (kind, piece) {
    text += piece;
    const known = times.size;
    for (const [, n, ms] of text.matchAll(/^threads: (\d+) .*ms: (\d+)$/gm)) times.set(n, +ms);
    if (times.size !== known) draw(false);
    write.call(this, kind, piece);
  };
  draw(false);
  return () => {
    out.write = write;
    if (times.size === rows.length) return draw(true);
    rows.forEach((row, k) => row.replaceWith(before[k]));
    for (const row of before) row.classList.remove("armed");
  };
}
