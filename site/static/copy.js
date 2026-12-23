// A Copy button for the blocks that are there to be copied, and for the code of the documents,
// where it stands outside the part that scrolls.
for (const pre of document.querySelectorAll(".doc pre")) if (!pre.parentElement.matches(".program")) {
  const box = document.createElement("div");
  box.className = "program";
  pre.replaceWith(box);
  box.append(pre);
}
for (const pre of document.querySelectorAll("pre.copy, .doc .program > pre")) {
  const b = document.createElement("button");
  b.type = "button";
  b.textContent = "Copy";
  b.onclick = async () => {
    try {
      await navigator.clipboard.writeText(pre.querySelector("code").textContent.trim());
      b.textContent = "Copied";
    } catch {
      getSelection().selectAllChildren(pre.querySelector("code"));
      b.textContent = "Selected";
    }
    setTimeout(() => (b.textContent = "Copy"), 1800);
  };
  pre.matches(".copy") ? pre.append(b) : pre.before(b);
}
