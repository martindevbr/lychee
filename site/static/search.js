// The search over the documentation. Its index, search.json (made by site/search.lych), is
// loaded when the search is first opened.
const ROOT = document.documentElement.dataset.root || "./";
const MOST = 30;

const button = document.querySelector(".find");

let dialog, input, list, index, chosen = -1;

const esc = (s) => s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
// The anchors of site/markdown/markdown.lych.
const slug = (s) => s.trim().toLowerCase().replace(/[^\p{L}\p{N}_\- ]/gu, "").replace(/ /g, "-");

async function load() {
  const r = await fetch(`${ROOT}static/search.json`);
  if (!r.ok) throw new Error(String(r.status));
  const d = await r.json();
  d.words = d.words.split(" ");
  return d;
}

// Sections that have every word of the query; the last word may be unfinished.
function find(query) {
  const words = query.toLowerCase().match(/[a-z0-9_]{2,}/g) || [];
  if (!words.length) return [];
  let found = null;
  for (const w of words) {
    const score = new Map();
    index.words.forEach((known, k) => {
      if (!known.startsWith(w)) return;
      const weight = known === w ? 3 : 1;
      let at = 0;
      for (const step of index.in[k].split(" ")) {
        // A dot after the number: the section has the word three times or more.
        at += parseInt(step, 10);
        score.set(at, Math.max(score.get(at) || 0, weight + (step.endsWith(".") ? 3 : 0)));
      }
    });
    if (found) for (const [s, v] of found) score.has(s) ? score.set(s, score.get(s) + v) : 0;
    if (found) for (const s of score.keys()) if (!found.has(s)) score.delete(s);
    found = score;
  }
  // 1 when the text has the word, less when one of its words only begins with it.
  const has = (text, w) => {
    const all = text.split(/[^a-z0-9_]+/);
    return all.includes(w) ? 1 : all.some((x) => x.startsWith(w)) ? 0.4 : 0;
  };
  const rank = ([s, v]) => {
    const [page, , heading] = index.sections[s];
    const title = index.pages[page][1].toLowerCase(), head = heading.toLowerCase();
    for (const w of words) {
      v += 5 * has(head, w);
      v += (heading ? 2 : 5) * has(title, w);
    }
    // What a reader looks up comes before measurements, plans and history.
    if (/^(tour|spec|reference|modules|tutorial|install|ai-agents|limits)/.test(index.pages[page][0])) v += 4;
    return [s, v];
  };
  return [...found].map(rank).sort((a, b) => b[1] - a[1] || a[0] - b[0]).map(([s]) => s);
}

function mark(text, words) {
  const at = new RegExp(`(${words.map((w) => w.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")).join("|")})`, "gi");
  return text.split(at).map((part, k) => (k % 2 ? `<mark>${esc(part)}</mark>` : esc(part))).join("");
}

function show() {
  if (!index) return;
  const query = input.value.trim();
  const found = find(query);
  chosen = found.length ? 0 : -1;
  const words = query.toLowerCase().match(/[a-z0-9_]{2,}/g) || [];
  list.innerHTML = found.slice(0, MOST).map((s, k) => {
    const [page, anchor, heading, start] = index.sections[s];
    const [name, title] = index.pages[page];
    const hash = heading ? `#${encodeURIComponent(anchor || slug(heading))}` : "";
    return `<li role="option" id="hit-${k}" aria-selected="${k === chosen}"><a tabindex="-1" href="${ROOT}docs/${name}.html${hash}"><b>${mark(heading || title, words)}</b>${heading ? ` <span>${esc(title)}</span>` : ""}<small>${mark(start, words)}</small></a></li>`;
  }).join("");
  dialog.querySelector(".found").textContent = !words.length ? "" : found.length ? "" : `Nothing in the documentation has “${query}”.`;
  select(chosen);
  list.scrollTop = 0;
}

function select(k) {
  list.children[chosen]?.setAttribute("aria-selected", "false");
  chosen = k;
  const li = list.children[k];
  li?.setAttribute("aria-selected", "true");
  li?.scrollIntoView({ block: "nearest" });
  li ? input.setAttribute("aria-activedescendant", li.id) : input.removeAttribute("aria-activedescendant");
}

function open() {
  if (!dialog) {
    dialog = document.createElement("dialog");
    dialog.className = "search";
    dialog.setAttribute("aria-label", "Search the documentation");
    dialog.innerHTML = '<form method="dialog"><input type="search" placeholder="A function, a module, an error" aria-label="Search the documentation" autocomplete="off" spellcheck="false" role="combobox" aria-expanded="true" aria-controls="hits"><button>Close</button></form><p class="found" role="status"></p><ul id="hits" role="listbox" aria-label="Sections"></ul>';
    document.body.append(dialog);
    input = dialog.querySelector("input");
    list = dialog.querySelector("ul");
    input.addEventListener("input", show);
    input.addEventListener("keydown", (e) => {
      const n = list.children.length;
      if (e.key === "ArrowDown" || e.key === "ArrowUp") {
        e.preventDefault();
        if (n) select((chosen + (e.key === "ArrowDown" ? 1 : n - 1)) % n);
      } else if (e.key === "Enter") {
        e.preventDefault();
        list.children[chosen]?.querySelector("a").click();
      }
    });
    dialog.addEventListener("click", (e) => {
      // Beside the box, or on a result, which may be on this very page.
      if (e.target === dialog || e.target.closest("a")) dialog.close();
    });
  }
  if (!index) {
    load().then((d) => { index = d; show(); }, () => {
      dialog.querySelector(".found").textContent = "The index did not load. Close the search and open it again.";
    });
  }
  dialog.showModal();
  input.select();
}

button.onclick = open;
addEventListener("keydown", (e) => {
  const writing = e.target.closest?.("input, textarea, select, [contenteditable]");
  if ((e.key === "/" && !writing && !e.ctrlKey && !e.metaKey && !e.altKey) || (e.key === "k" && (e.ctrlKey || e.metaKey) && !writing)) {
    e.preventDefault();
    if (!dialog?.open) open();
  }
});
