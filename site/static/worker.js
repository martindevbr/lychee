// Compiles and runs one program, away from the page, so that an endless loop holds up nothing
// but this worker, which Stop ends.
//
// compiler.wasm is the compiler written in Lychee, compiled by itself (compiler/playground.lych).
// It turns main.lych into a WebAssembly module, which then runs here. A program that needs what
// WebAssembly lacks, such as threads, goes to the interpreter instead (interpreter.js).

globalThis.LYCHEE = { library: true };
importScripts("loader.js", "files.js");

// The exit code of the compiler for such a program.
const NEEDS_INTERPRETER = 3;

let compiler = null;
let gotInterpreter = null;

// Output goes to the page in batches.
let pending = { out: "", err: "" };
let lastFlush = 0;

function flush() {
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
  const code = await start(compiler, files, { args: [cmd], write: (fd, s) => said.push([fd, s]) });
  const module = files.get("main.wasm");
  if (code === 1 || (code === 0 && cmd === "check")) {
    for (const [fd, s] of said) write(fd, s);
    return { code };
  }
  if (code === 0 && module) return { code: await start(module, new MemoryFiles(), { stdin, write }) };
  // Threads and the like. Also a program too deep for the stack of a worker to compile.
  if (code !== NEEDS_INTERPRETER) console.warn(said.map((x) => x[1]).join(""));
  const interpreter = await new Promise((resolve) => {
    gotInterpreter = resolve;
    postMessage({ type: "interpreter" });
  });
  if (!globalThis.interpret) importScripts("interpreter.js");
  return { code: interpret(interpreter, cmd, source, stdin), interpreted: true };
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
  else if (data.type === "interpreter") gotInterpreter(data.module);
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
