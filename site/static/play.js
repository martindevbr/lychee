// The playground page.
import { Editor, Runner, codeFromHash, codeLink } from "./lychee.js";
import { Output, execute } from "./output.js";

const ROOT = document.documentElement.dataset.root || "./";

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
    // An example that reads input shows it.
    showInput(!!ex.stdin);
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
    setTimeout(() => (note.textContent = ""), 2500);
  };
  const toggle = btn("stdin-toggle");
  const showInput = (open) => {
    btn("stdin-box").hidden = !open;
    toggle.setAttribute("aria-expanded", open);
  };
  toggle.onclick = () => {
    showInput(btn("stdin-box").hidden);
    if (!btn("stdin-box").hidden) stdin.focus();
  };
  if (pick.value && start.stdin) {
    stdin.value = start.stdin;
    showInput(true);
  }
}

playground();
