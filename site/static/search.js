// Opens the search over the documentation. The search itself is a program in Lychee
// (site/browser/search.lych), which is loaded with its index when it is first opened, or already
// when the pointer comes to its button. Until then the box is there, and takes what is typed.
const ROOT = document.documentElement.dataset.root || "./";
const button = document.querySelector(".find");
let dialog, loaded;

function load() {
  if (loaded) return;
  loaded = true;
  dialog = document.createElement("dialog");
  dialog.className = "search";
  dialog.setAttribute("aria-label", "Search the documentation");
  dialog.innerHTML = '<form method="dialog"><input type="search" placeholder="A function, a module, an error" aria-label="Search the documentation" autocomplete="off" spellcheck="false" role="combobox" aria-expanded="true" aria-controls="hits"><button>Close</button></form><p class="found" role="status"></p><ul id="hits" role="listbox" aria-label="Sections"></ul>' + `<p class="made">This search is a <a href="${ROOT}#search-program">program in Lychee</a>.</p>`;
  document.body.append(dialog);
  // Beside the box, or on a result, which may be on this very page.
  dialog.onclick = (e) => { if (e.target === dialog || e.target.closest("a")) dialog.close(); };
  // Before the program is there, Enter would close the box.
  dialog.querySelector("input").onkeydown = (e) => { if (e.key === "Enter") e.preventDefault(); };
  globalThis.searchIndex = fetch(`${ROOT}static/search.txt`).then((r) => (r.ok ? r.text() : ""));
  // Compiled while it arrives, beside the loader that starts it.
  const url = `${ROOT}static/search.wasm`;
  const program = WebAssembly.compileStreaming(fetch(url)).catch(() => url);
  globalThis.LYCHEE = { library: true };
  const run = document.createElement("script");
  run.src = `${ROOT}static/run.js`;
  run.onload = async () => LYCHEE.start({ wasm: await program });
  run.onerror = () => { dialog.querySelector(".found").textContent = "The search did not load. Reload the page to try again."; };
  document.head.append(run);
}

function open() {
  load();
  dialog.showModal();
  dialog.querySelector("input").select();
}

button.onclick = open;
for (const b of document.querySelectorAll(".open-search")) b.onclick = open;
button.onpointerenter = load;
addEventListener("keydown", (e) => {
  const writing = e.target.closest?.("input, textarea, select, [contenteditable]");
  if ((e.key === "/" && !writing && !e.ctrlKey && !e.metaKey && !e.altKey) || (e.key === "k" && (e.ctrlKey || e.metaKey) && !writing)) {
    e.preventDefault();
    if (!dialog?.open) open();
  }
});
