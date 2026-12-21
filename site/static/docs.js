// Colours the Lychee code blocks of a page and gives the complete programs a link to the
// playground. Also marks the section of the page being read in the table of contents.
import { highlight, looksLikeLychee, codeLink } from "./lychee.js";

const ROOT = document.documentElement.dataset.root || "./";

for (const code of document.querySelectorAll("pre > code")) {
  const pre = code.parentElement;
  const lang = (/language-(\w+)/.exec(code.className) || [])[1];
  const text = code.textContent;
  const isLychee = lang === "lychee" || (!lang && looksLikeLychee(text));
  if (!isLychee || pre.classList.contains("plain")) continue;
  code.innerHTML = highlight(text.replace(/\n$/, ""));
  pre.classList.add("lychee");
  if (/\bfn main\(\)/.test(text) && pre.closest(".doc")) {
    const a = document.createElement("a");
    a.className = "try";
    a.textContent = "Run in the playground";
    a.href = `${ROOT}play/`;
    a.onclick = async (e) => {
      e.preventDefault();
      location.href = await codeLink(ROOT, text);
    };
    pre.append(a);
  }
}

for (const pre of document.querySelectorAll("pre.copy")) {
  const b = document.createElement("button");
  b.className = "copy-btn";
  b.type = "button";
  b.textContent = "Copy";
  b.onclick = async () => {
    try {
      await navigator.clipboard.writeText(pre.querySelector("code").textContent.trim());
      b.textContent = "Copied";
    } catch {
      b.textContent = "Select and copy";
    }
    setTimeout(() => (b.textContent = "Copy"), 1800);
  };
  pre.append(b);
}

const toc = document.querySelector(".toc");
if (toc && "IntersectionObserver" in window) {
  const links = new Map([...toc.querySelectorAll("a")].map((a) => [decodeURIComponent(a.hash.slice(1)), a]));
  const seen = new Set();
  const obs = new IntersectionObserver(
    (entries) => {
      for (const e of entries) (e.isIntersecting ? seen.add(e.target.id) : seen.delete(e.target.id));
      let first = null;
      for (const h of heads) if (seen.has(h.id)) {
        first = h.id;
        break;
      }
      if (!first) return;
      for (const a of links.values()) a.classList.remove("here");
      links.get(first)?.classList.add("here");
    },
    { rootMargin: "0px 0px -70% 0px" },
  );
  const heads = [...document.querySelectorAll(".doc h2[id], .doc h3[id]")].filter((h) => links.has(h.id));
  for (const h of heads) obs.observe(h);
}
