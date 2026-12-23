// The contents list of a page follows the reading.
import "./copy.js";

const toc = document.getElementById("toc");
const menu = document.getElementById("menu");

// The current page is in view in a long menu, without moving the page itself.
const here = menu?.querySelector("[aria-current]");
if (here && here.offsetTop > menu.clientHeight - 80) menu.scrollTop = here.offsetTop - menu.clientHeight / 3;

if (toc) {
  const links = [...toc.querySelectorAll("a")];
  const heads = links.map((a) => document.getElementById(decodeURIComponent(a.hash.slice(1))));
  let current = null;
  const follow = () => {
    // The last heading above the upper third of the window; at the end of the page, the last one.
    const line = innerHeight / 3;
    let k = heads.findLastIndex((h) => h && h.getBoundingClientRect().top < line);
    if (scrollY > 0 && scrollY + innerHeight >= document.documentElement.scrollHeight - 2) k = heads.length - 1;
    const a = links[k] ?? null;
    if (a === current) return;
    current?.removeAttribute("aria-current");
    current = a;
    if (!a) return;
    a.setAttribute("aria-current", "true");
    const top = a.offsetTop, room = toc.clientHeight;
    if (top < toc.scrollTop + 40 || top > toc.scrollTop + room - 60) toc.scrollTop = top - room / 2;
  };
  let asked = false;
  addEventListener("scroll", () => {
    if (asked) return;
    asked = true;
    requestAnimationFrame(() => {
      asked = false;
      follow();
    });
  }, { passive: true });
  follow();
  // A choice closes the list where it lies over the page.
  toc.addEventListener("click", (e) => {
    if (e.target.closest("a") && toc.matches(":popover-open")) toc.hidePopover();
  });
}
