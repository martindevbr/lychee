// The end of name.trace.js, which std/ui_load.js loads after an error in a page. The build puts the part of
// std/os_wasm.js about stack traces before it, and behind it `sections`, a module that has only the names and
// places of the program, as base64.
const decoder = new TextDecoder();

// The report of an error: what the program has said already, or `what`, and the calls in the stack.
export default (what, stack) => {
  const info = read(new WebAssembly.Module(Uint8Array.from(atob(sections), c => c.charCodeAt(0))));
  const list = frames(info, stack);
  if (!what) {
    const from = list.findIndex(f => f[0] === "__trap" || f[0] === "__main_failed");
    return from < 0 ? "" : trace(info, list.slice(from + 1));
  }
  const inner = trace(info, list.slice(0, 1)) || trace(info, list);
  return what + (inner ? " in " + inner.slice(5).split(/[\n ]/)[0] : "") + "\n" + trace(info, list);
};
