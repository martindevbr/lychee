// The loader of a page of std/ui: `lychee build --target wasm` writes it as name.js next to name.wasm, without the
// comments and with std/ui.js inside. <script src="name.js"></script> runs the program.
//
// It has only what a page needs; std/os_wasm.js is the one for every other program. Before it, a page may set
// LYCHEE = { wasm, args, env, stdin, write, exit, imports, wasi }, as for that one (docs/WASM.md). The names and
// lines of a stack trace are in name.trace.js, which is loaded after an error.
(() => {
    "use strict";
    const own = { ...globalThis.LYCHEE };
    const here = document.currentScript ? document.currentScript.src.replace(/[?#].*$/, "").replace(/\.js$/, "") : "";
    const decoder = new TextDecoder(), encoder = new TextEncoder();
    // What proc_exit throws to leave the program.
    class Exit { constructor(code) { this.code = code; } }
    Error.stackTraceLimit = Infinity;

    let exports, callbacks = 0, ended = false;
    const mem = () => new DataView(exports.memory.buffer);
    const bytes = (p, n) => new Uint8Array(exports.memory.buffer, p >>> 0, n >>> 0);

    const lines = ["", "", ""];
    const write = own.write || ((fd, s) => {
      const box = document.getElementById("output");
      if (box) return box.append(s);
      const all = (lines[fd] + s).split("\n");
      lines[fd] = all.pop();
      if (all.length) (fd === 2 ? console.error : console.log)(all.join("\n"));
    });

    // Writes the report of an error, when the names have come. `what` is "" when the program has said it.
    function report(what, stack) {
      const plain = () => what && what + "\n";
      import(here + ".trace.js").then(m => m.default(what, String(stack)), plain).then(s => write(2, s));
    }
    const end = code => { ended = true; if (own.exit) own.exit(code); };

    // Runs something that enters the program.
    function enter(f) {
      try {
        f();
      } catch (e) {
        if (!(e instanceof Exit)) {
          report("trap: " + (e instanceof RangeError ? "stack overflow" : e instanceof WebAssembly.RuntimeError ? "invalid memory access" : "JavaScript: " + e), e && e.stack);
          e = new Exit(2);
        }
        end(e.code);
      }
    }
    const again = enter;
    const stays = () => { callbacks++; };

    // ---- std/js ----

    const compiled = new Map();
    const space = new Uint8Array(30000);
    let answer = space;
    const keep = v => {
      if (v === undefined || v === null) v = "";
      v = typeof v === "object" ? JSON.stringify(v) : String(v);
      answer = v.length > 9999 ? encoder.encode(v) : space.subarray(0, encoder.encodeInto(v, space).written);
      return answer.length;
    };
    const js = {
      // As in std/os_wasm.js.
      run(code, size, args, count, entry, handler) {
        const src = decoder.decode(bytes(code, size)), a = [];
        for (let k = 0; k < count; k++) a.push(decoder.decode(bytes(mem().getUint32(args + k * 16, true), mem().getUint32(args + k * 16 + 8, true))));
        if (!compiled.has(src)) compiled.set(src, new Function("a", "back", src));
        if (entry) stays();
        return keep(compiled.get(src)(a, entry ? v => {
          if (ended) return;
          const n = keep(v);
          again(() => exports.table.get(entry)(BigInt(handler), BigInt(n), 0n));
        } : undefined));
      },
      take(p) { bytes(p, answer.length).set(answer); },
    };

    // ---- a browser ----
    // The part of WASI that a page can answer. Files do not open.
    const texts = list => {
      const all = list.map(s => encoder.encode(s + "\0"));
      return [(count, size) => {
        mem().setUint32(count, all.length, true);
        mem().setUint32(size, all.reduce((n, s) => n + s.length, 0), true);
        return 0;
      }, (at, p) => {
        for (const s of all) { mem().setUint32(at, p, true); bytes(p, s.length).set(s); at += 4; p += s.length; }
        return 0;
      }];
    };
    const [args_sizes_get, args_get] = texts(["main", ...(own.args || [])]);
    const [environ_sizes_get, environ_get] = texts(Object.entries(own.env || {}).map(e => e.join("=")));
    const said = [decoder, new TextDecoder(), new TextDecoder()];
    let input = encoder.encode(own.stdin || "");
    const wasi = {
      args_sizes_get, args_get, environ_sizes_get, environ_get,
      clock_time_get(id, _, p) { mem().setBigUint64(p, BigInt(Math.round((id ? performance.now() : Date.now()) * 1000)) * 1000n, true); return 0; },
      random_get(p, n) { crypto.getRandomValues(bytes(p, n)); return 0; },
      proc_exit(code) {
        if (code) report("", new Error().stack);
        throw new Exit(code);
      },
      fd_write(fd, iov, n, out) {
        if (fd !== 1 && fd !== 2) return 8;
        let done = 0;
        for (; n--; iov += 8) {
          const size = mem().getUint32(iov + 4, true);
          write(fd, said[fd].decode(bytes(mem().getUint32(iov, true), size), { stream: true }));
          done += size;
        }
        mem().setUint32(out, done, true);
        return 0;
      },
      fd_read(fd, iov, n, out) {
        if (fd) return 8;
        const part = input.subarray(0, mem().getUint32(iov + 4, true));
        input = input.subarray(part.length);
        bytes(mem().getUint32(iov, true), part.length).set(part);
        mem().setUint32(out, part.length, true);
        return 0;
      },
      // A page cannot wait without keeping the processor busy.
      poll_oneoff(sub, _, n, out) {
        for (const over = performance.now() + Number(mem().getBigUint64(sub + 24, true)) / 1e6; performance.now() < over;);
        mem().setUint32(out, 1, true);
        return 0;
      },
    };
    if (own.wasi) Object.assign(wasi, own.wasi({ mem, bytes, base: { ...wasi } }));
    const calls = new Proxy(wasi, { get: (all, name) => all[name] || (() => name.startsWith("fd_") ? 8 : 52) });

    (async () => {
      const imports = { wasi_snapshot_preview1: calls, lychee: js, ...own.imports };
      let from = own.wasm || here + ".wasm";
      if (typeof from === "string" || from instanceof URL) {
        from = await fetch(from);
        // Compiles while it comes, when the server says that it is WebAssembly.
        if (/^application\/wasm/.test(from.headers.get("Content-Type"))) from = await WebAssembly.compileStreaming(from);
        else from = await from.arrayBuffer();
      }
      const made = await WebAssembly.instantiate(from, imports);
      exports = (made.instance || made).exports;
      enter(() => exports._start());
      if (!ended && !callbacks) end(0);
    })();
})();
