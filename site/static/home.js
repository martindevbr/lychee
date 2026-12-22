// The programs of the home page that run: the text on the page becomes an editor.
import { Editor, Runner, codeLink } from "./lychee.js";
import { Output, execute } from "./output.js";
import "./copy.js";

for (const host of document.querySelectorAll("[data-program]")) {
  const place = host.querySelector(".runner-code");
  const box = host.querySelector(".output");
  const button = host.querySelector(".run");
  // The editor takes the room that the text had, so nothing moves.
  place.style.height = `${place.offsetHeight}px`;
  const editor = new Editor(place, place.textContent, { onRun: () => go(), lineNumbers: false });
  const out = new Output(box, editor);
  const runner = new Runner("");
  let running = false;
  const go = async () => {
    if (running) return runner.stop();
    running = true;
    button.textContent = "Stop";
    await execute(runner, editor, out, "run", "", []);
    running = false;
    button.textContent = "Run";
  };
  button.onclick = go;
  host.querySelector(".open").onclick = async (e) => {
    e.preventDefault();
    location.href = await codeLink("", editor.value);
  };
}
