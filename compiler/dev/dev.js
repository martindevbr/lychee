// The page under `lychee dev`: it loads again when a new version runs, and shows the errors of one that does not
// build. It asks the server that passes the program's pages on (compiler/dev/front.lych), not the program.
(() => {
  const mine = new URL(document.currentScript.src).searchParams.get("v");
  let serial = -1, box = null;
  const seen = () => document.hidden ? new Promise(go => document.addEventListener("visibilitychange", go, { once: true })) : null;
  function show(text) {
    if (!text) { if (box) { box.remove(); box = null; } return; }
    if (!box) {
      box = document.createElement("div");
      box.attachShadow({ mode: "open" }).innerHTML = "<style>pre{position:fixed;inset:auto 0 0 0;max-height:60vh;overflow:auto;margin:0;padding:16px 20px;box-sizing:border-box;z-index:2147483647;background:#1b1113;color:#ffd9d9;border-top:3px solid #ff5d5d;font:14px/1.5 ui-monospace,Consolas,monospace;white-space:pre-wrap;overflow-wrap:anywhere}</style><pre role=alert></pre>";
      document.documentElement.append(box);
    }
    box.shadowRoot.querySelector("pre").textContent = text;
  }
  (async () => {
    for (;;) {
      await seen();
      try {
        const now = await (await fetch("/__lychee_dev.json?after=" + serial)).json();
        serial = now.serial;
        if (now.version !== mine) { location.reload(); return; }
        show(now.text);
      } catch (e) {
        await new Promise(go => setTimeout(go, 400));
      }
    }
  })();
})();
