// A Copy button for the blocks that are there to be copied.
for (const pre of document.querySelectorAll("pre.copy")) {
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
  pre.append(b);
}
