// Compiles and runs one program, away from the page, so that an endless loop holds up nothing
// but this worker, which Stop ends.
//
// compiler.wasm is the compiler written in Lychee, compiled by itself (compiler/playground.lych).
// It turns main.lych into a WebAssembly module, which then runs here. The threads of a program
// get workers of their own, which end with this one (std/os_wasm_threads.js).

globalThis.LYCHEE = { library: true };
// A second try of the page has an address of its own, and so do its files.
importScripts(`loader.js${location.search}`, `files.js${location.search}`);

let compiler = null;

// Output goes to the page in batches.
let pending = { out: "", err: "" };
let lastFlush = 0;
let later = 0;

function flush() {
  clearTimeout(later);
  later = 0;
  for (const k of ["out", "err"]) {
    if (pending[k]) postMessage({ type: k, text: pending[k] });
    pending[k] = "";
  }
  lastFlush = performance.now();
}

function write(fd, text) {
  const k = fd === 2 ? "err" : "out";
  // The order between the two streams is kept.
  if (pending[k === "err" ? "out" : "err"]) flush();
  pending[k] += text;
  if (performance.now() - lastFlush > 30 || pending[k].length > 65536) flush();
  // While all threads wait, this worker is free to do it.
  else if (!later) later = setTimeout(flush, 30);
}

function start(wasm, files, options) {
  const wasi = (host) => ({
    ...files.calls(host),
    poll_oneoff(...a) {
      flush();
      return host.base.poll_oneoff(...a);
    },
  });
  return LYCHEE.start({ wasm, wasi, js: false, ...options });
}

async function run(cmd, source, stdin) {
  const files = new MemoryFiles();
  files.put("main.lych", new TextEncoder().encode(source));
  let said = [];
  const code = await start(compiler, files, { args: [cmd, "json"], write: (fd, s) => said.push([fd, s]) });
  const module = files.get("main.wasm");
  if (cmd !== "check" && code === 0 && module) return { code: await start(module, new MemoryFiles(), { stdin, write }) };
  // A line for each mistake, with the edits that repair it; anything else is text.
  const mistakes = [];
  for (const line of said.map(([, s]) => s).join("").split("\n")) {
    if (line.startsWith('{"file":')) mistakes.push(JSON.parse(line));
    else if (line && line !== "ok") write(2, `${line}\n`);
  }
  if (mistakes.length) postMessage({ type: "mistakes", mistakes });
  return { code };
}

// The engine compiles a function of the compiler when it is first called. A small program,
// while the visitor still reads, makes the first run as fast as the next ones.
let used = false;
function warmUp() {
  if (used) return;
  const files = new MemoryFiles();
  files.put("main.lych", new TextEncoder().encode('struct A { xs []str }\nfn main() { a := A{}; append(a.xs, "x"); for x in a.xs { println("${x} ${len(a.xs) * 2}") } }\n'));
  start(compiler, files, { args: ["run"], write() {} });
}

onmessage = async ({ data }) => {
  if (data.type === "compiler") {
    compiler = data.module;
    setTimeout(warmUp, 200);
  }
  else if (data.type === "run") {
    used = true;
    const t0 = performance.now();
    try {
      const r = await run(data.cmd, data.code, data.stdin || "");
      flush();
      postMessage({ type: "exit", ...r, ms: Math.round(performance.now() - t0) });
    } catch (e) {
      flush();
      postMessage({ type: "fatal", text: String((e && e.message) || e) });
    }
  }
};

// The page sends nothing before this, and begins again with another worker when it does not come.
postMessage({ type: "here" });
