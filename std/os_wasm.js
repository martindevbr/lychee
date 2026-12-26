// Runs a WebAssembly program made by Lychee, in a browser and in node. `lychee build --target
// wasm` writes this file next to the program: name.wasm and name.js.
//
//   <script src="name.js"></script>      in a page; output goes to the element with the id
//                                        "output" if there is one, else to the console
//   node name.js arguments               on a computer, with files, through node:wasi
//
// Before the script, a page or a worker may set LYCHEE = { wasm, args, env, stdin, write, exit }:
// the address or the bytes of the module, a list of texts, an object, a text, a function
// (fd, text) for output, and a function (code) called when the program ends. More of them:
// `imports` for `extern` functions, and `wasi`, a function of ({ mem, bytes, base }) that returns calls
// of WASI to use instead of the ones here (base), for files. With LYCHEE = { library: true } nothing
// runs; LYCHEE.start(options) then runs a program, any number of times, and gives the promise of
// its exit code. `js: false` keeps programs from running JavaScript. A program with threads has
// std/os_wasm_threads.js in front of this file; `threads` is an option for it.
(function loader() {
  "use strict";
  const decoder = new TextDecoder();
  const encoder = new TextEncoder();
  // What proc_exit throws to leave the program.
  class Exit { constructor(code) { this.code = code; } }

  // ---- stack traces ----
  // The engine knows the calls that led to an error, as numbers of functions and offsets in the
  // module. The compiler wrote the names and the lines into two custom sections.

  function reader(buffer) {
    const b = new Uint8Array(buffer);
    let at = 0;
    const num = () => {
      let v = 0, scale = 1, c;
      do { c = b[at++]; v += (c & 127) * scale; scale *= 128; } while (c > 127);
      return v;
    };
    const text = () => { const n = num(); at += n; return decoder.decode(b.subarray(at - n, at)); };
    return { num, text, byte: () => b[at++] };
  }

  function read(module) {
    const names = new Map(), places = new Map();
    const [n] = WebAssembly.Module.customSections(module, "name");
    if (n) {
      const r = reader(n);
      r.byte(); r.num();
      for (let k = r.num(); k > 0; k--) { const f = r.num(); names.set(f, r.text()); }
    }
    const [s] = WebAssembly.Module.customSections(module, "lychee");
    if (s) {
      const r = reader(s);
      const files = Array.from({ length: r.num() }, r.text);
      // Functions that were copied into others: the call that each replaced, and the copy around it.
      const copied = Array.from({ length: r.num() }, r.text), copies = [null];
      const place = (file, line) => line ? files[file] + ":" + line : "";
      for (let k = r.num(); k > 0; k--) { const name = copied[r.num()], up = r.num(), file = r.num(); copies.push({ name, up: copies[up], place: place(file, r.num()) }); }
      for (let k = r.num(); k > 0; k--) {
        r.num();
        let at = 0;
        for (let c = r.num(); c > 0; c--) { at += r.num(); const file = r.num(), line = r.num(); places.set(at, { place: place(file, line >> 1), copy: line & 1 ? copies[r.num()] : null }); }
      }
    }
    return { names, places };
  }

  // The functions of the program in the text of a stack, innermost first: [name, offset].
  function frames(info, stack) {
    const out = [];
    for (const m of String(stack).matchAll(/wasm-function\[(\d+)\](?::0x([0-9a-f]+))?/g)) {
      out.push([info.names.get(+m[1]) || "?", m[2] ? parseInt(m[2], 16) : -1]);
    }
    return out;
  }

  // The lines that __trace of the prelude writes in a native program.
  function trace(info, list) {
    let out = "", last = "", same = 0, shown = 0, hidden = 0;
    const more = (n, what) => { if (n) out += "  ... " + n + what; };
    // One line for each call, those of the copies that a call stands in first.
    const calls = [];
    for (const [name, at] of list) {
      const site = info.places.get(at);
      // The call of a loop that the compiler made a function of its own.
      if (site && !site.place && !site.copy) continue;
      let place = site && site.place;
      for (let c = site && site.copy; c; c = c.up) { calls.push([c.name, place]); place = c.place; }
      calls.push([name, place]);
    }
    for (const [name, place] of calls) {
      let line = "  at " + name.split("(")[0].replace(/'/g, "");
      if (name.startsWith("__lambda")) line = "  at function literal";
      else if (name.startsWith("__test_")) line = "  at test";
      else if (name.startsWith("__")) continue;
      if (place) line += " (" + place + ")";
      if (shown === 40) hidden++;
      else if (line === last) same++;
      else {
        more(same, " more frames of the line above\n");
        same = 0;
        last = line;
        out += line + "\n";
        shown++;
      }
    }
    more(same, " more frames of the line above\n");
    more(hidden, " more frames\n");
    return out;
  }

  // ---- a program ----

  // Of each module once: every thread asks.
  const known = new WeakMap();
  function sections(module) {
    if (!known.has(module)) known.set(module, read(module));
    return known.get(module);
  }

  // One run of a program with the options `own`.
  function program(own, node) {
    let exports, info, callbacks = 0, ended = false, report;
    // The threads that take turns here and the instance of this program among them, when it has any.
    let crew = own.crew, unit;
    const mem = () => new DataView(exports.memory.buffer);
    const bytes = (p, n) => new Uint8Array(exports.memory.buffer, p >>> 0, n >>> 0);

    // proc_exit. After the report of an error comes the stack, which the program cannot see.
    function exit(code) {
      const list = frames(info, new Error().stack);
      const from = list.findIndex(f => f[0] === "__trap" || f[0] === "__main_failed");
      if (from >= 0) report(trace(info, list.slice(from + 1)));
      // The end of main: only functions of the runtime are left, and they return. Then the program
      // stays while something of js_on may still call it.
      const over = !own.crew && code === 0 && list.every(f => f[0] === "exit" || f[0].startsWith("__"));
      ended = !over || callbacks === 0;
      if (node && ended && !own.crew) process.exit(code);
      if (!over) throw new Exit(code);
    }

    // Runs something that enters the program. The code it ended with, or undefined when it is
    // still there.
    function enter(f) {
      try {
        f();
      } catch (e) {
        if (e instanceof Exit) return e.code;
        ended = true;
        const list = frames(info, e && e.stack);
        let what = e instanceof RangeError ? "stack overflow" : "invalid memory access";
        if (!(e instanceof RangeError) && !(e instanceof WebAssembly.RuntimeError)) what = "JavaScript: " + e;
        try { exports.flush(); } catch { }
        const inner = trace(info, list.slice(0, 1)) || trace(info, list);
        report("trap: " + what + (inner ? " in " + inner.slice(5).split(/[\n ]/)[0] : "") + "\n" + trace(info, list));
        return 2;
      }
    }

    // Something will call the program later: it stays after main.
    const stays = () => { callbacks++; if (crew) crew.events(); };
    // Enters the program again for that.
    function again(f) {
      const code = crew ? crew.called(unit, f) : enter(f);
      if (code !== undefined) own.finish(code);
    }

    // ---- threads ----

    const uses = (module, name) => WebAssembly.Module.imports(module).some(i => i.name === name || i.module === name);

    // Whether a program can ask for a file.
    const files = module => WebAssembly.Module.imports(module).some(i => i.name.startsWith("path_"));

    // The imports for a program with threads, with `how` to run them when this instance is main.
    function threads(module, how) {
      if (!uses(module, "lychee_threads")) return {};
      // Input comes from here, or in a worker of a page through the hub.
      unit = { thread: own.thread, mem, bytes, enter, read: own.away ? own.read && ((p, n) => own.read(bytes(p, n))) : (p, n) => own.read(bytes(p, n)), top: null, parked: false };
      unit.finish = code => {
        if (!own.crew) { if (code || callbacks === 0) crew.end(); own.finish(code || 0); }
        else if (code === undefined) own.ended(unit);
        else own.stop(code);
      };
      if (!crew) {
        const h = how();
        const main = {
          report, write: own.write || h.write, input: h.input,
          waits: () => !!unit.top,
          flush: () => exports.flush(),
          stop(code) { ended = true; crew.end(); own.finish(code); },
        };
        const options = { js: own.js, args: own.args, env: own.env, file: own.file };
        crew = LYCHEE_THREADS({ start: o => program(o, o.node).start(), source: loader, node, module, options, own: { ...own, wasm: module, node }, most: own.threads ?? Math.max(h.most, 0), cores: h.cores, main });
      }
      return { lychee_threads: crew.calls(unit) };
    }

    // Starts it. The promise of the exit code, when this is main.
    function live(start) {
      unit.exports = exports;
      if (own.begun) return own.begun(unit);
      return new Promise(done => {
        const finish = own.finish;
        own.finish = code => { finish(code); done(code); };
        crew.run(unit, start);
      });
    }

    // ---- std/js ----

    const compiled = new Map();
    let answer = new Uint8Array(0);
    const keep = v => {
      if (v === undefined || v === null) v = "";
      answer = encoder.encode(typeof v === "object" ? JSON.stringify(v) : String(v));
      return answer.length;
    };
    const js = {
      // Runs JavaScript as the body of a function of (a, back): a has the texts, back(text)
      // calls the Lychee function of js_on. The result waits in `answer` for take.
      run(code, size, args, count, entry, handler) {
        const src = decoder.decode(bytes(code, size));
        const a = [];
        for (let k = 0; k < count; k++) a.push(decoder.decode(bytes(mem().getUint32(args + k * 16, true), mem().getUint32(args + k * 16 + 8, true))));
        let f = compiled.get(src);
        if (!f) compiled.set(src, f = new Function("a", "back", src));
        let back;
        if (entry) {
          stays();
          back = v => {
            if (ended) return;
            const n = keep(v);
            again(() => exports.table.get(entry)(BigInt(handler), BigInt(n), 0n));
          };
        }
        return keep(f(a, back));
      },
      take(p) { bytes(p, answer.length).set(answer); },
    };

    // ---- a browser ----

    // The part of WASI that a page can answer. There are no files: opening one fails.
    function browser() {
      const args = ["main", ...(own.args || [])].map(s => encoder.encode(s + "\0"));
      const env = Object.entries(own.env || {}).map(([k, v]) => encoder.encode(k + "=" + v + "\0"));
      // Shared by the threads.
      const input = own.input || (own.input = { bytes: encoder.encode(own.stdin || ""), read: 0 });
      const text = [new TextDecoder(), new TextDecoder(), new TextDecoder()];
      let line = "";
      const write = own.write = own.write || ((fd, s) => {
        const box = typeof document === "object" && document.getElementById("output");
        if (box) { box.append(s); return; }
        line += s;
        const n = line.lastIndexOf("\n");
        if (n >= 0) { (fd === 2 ? console.error : console.log)(line.slice(0, n)); line = line.slice(n + 1); }
      });
      report = s => write(2, s);
      const sizes = list => (count, size) => {
        mem().setUint32(count, list.length, true);
        mem().setUint32(size, list.reduce((n, s) => n + s.length, 0), true);
        return 0;
      };
      const fill = list => (at, p) => {
        for (const s of list) { mem().setUint32(at, p, true); bytes(p, s.length).set(s); at += 4; p += s.length; }
        return 0;
      };
      const now = id => BigInt(Math.round((id === 0 ? Date.now() : performance.now()) * 1000)) * 1000n;
      const EBADF = 8, ENOSYS = 52;
      const wasi = {
        args_sizes_get: sizes(args), args_get: fill(args),
        environ_sizes_get: sizes(env), environ_get: fill(env),
        clock_time_get(id, _, p) { mem().setBigUint64(p, now(id), true); return 0; },
        random_get(p, n) { crypto.getRandomValues(bytes(p, n)); return 0; },
        proc_exit: exit,
        fd_write(fd, iov, n, out) {
          if (fd !== 1 && fd !== 2) return EBADF;
          let done = 0;
          for (let k = 0; k < n; k++) {
            const size = mem().getUint32(iov + k * 8 + 4, true);
            write(fd, text[fd].decode(bytes(mem().getUint32(iov + k * 8, true), size).slice(), { stream: true }));
            done += size;
          }
          mem().setUint32(out, done, true);
          return 0;
        },
        fd_read(fd, iov, n, out) {
          if (fd !== 0) return EBADF;
          const part = input.bytes.subarray(input.read, input.read + mem().getUint32(iov + 4, true));
          bytes(mem().getUint32(iov, true), part.length).set(part);
          input.read += part.length;
          mem().setUint32(out, part.length, true);
          return 0;
        },
        // A page cannot wait without keeping the processor busy. A worker can.
        poll_oneoff(sub, _, n, out) {
          const ms = Number(mem().getBigUint64(sub + 24, true)) / 1e6;
          const end = performance.now() + ms;
          try { Atomics.wait(new Int32Array(new SharedArrayBuffer(4)), 0, 0, ms); } catch { }
          while (performance.now() < end) { }
          mem().setUint32(out, 1, true);
          return 0;
        },
      };
      for (const n of ["fd_prestat_get", "fd_prestat_dir_name", "fd_close", "fd_fdstat_get", "fd_filestat_get", "fd_seek", "fd_sync", "fd_pread", "fd_pwrite", "fd_readdir", "fd_filestat_set_size"]) wasi[n] = () => EBADF;
      for (const n of ["path_open", "path_unlink_file", "path_create_directory", "path_remove_directory", "path_rename", "path_filestat_get"]) wasi[n] = () => ENOSYS;
      return Object.assign(wasi, own.wasi && own.wasi({ mem, bytes, base: { ...wasi } }));
    }

    async function inBrowser(here) {
      let source = own.wasm || here.replace(/\.js([?#].*)?$/, ".wasm");
      if (typeof source === "string" || source instanceof URL) source = await (await fetch(source)).arrayBuffer();
      const module = source instanceof WebAssembly.Module ? source : await WebAssembly.compile(source);
      info = sections(module);
      const wasi = browser();
      own.finish = code => { if (own.exit) own.exit(code); };
      const some = n => { const { input } = own, part = input.bytes.slice(input.read, input.read + n); input.read += part.length; return part; };
      if (!own.away) own.read = own.read || (b => { const part = some(b.length); b.set(part); return part.length; });
      const turns = threads(module, () => ({
        // Functions of the page cannot go to a worker, so files or `imports` of its own keep the threads here.
        most: typeof Worker === "undefined" || own.imports || (own.wasi && files(module)) ? 0 : navigator.hardwareConcurrency - 1,
        cores: navigator.hardwareConcurrency,
        input: some,
      }));
      const instance = await WebAssembly.instantiate(module, { wasi_snapshot_preview1: wasi, lychee: own.js === false ? {} : js, ...turns, ...own.imports });
      exports = instance.exports;
      if (crew) return live(() => exports._start());
      const code = enter(() => exports._start()) || 0;
      own.finish(code);
      return code;
    }

    // ---- node ----

    // fd_readdir, which node's WASI does not have on Windows. It gives a descriptor and not a
    // path, so path_open notes the path of every directory it opens.
    function listing(wasi, fs, roots) {
      const dirs = new Map();
      return {
        path_open(dir, flags, p, n, oflags, rights, inherit, fdflags, out) {
          const path = decoder.decode(bytes(p, n));
          const r = wasi.path_open(dir, flags, p, n, oflags, rights, inherit, fdflags, out);
          if (r === 0 && oflags & 2) dirs.set(mem().getUint32(out, true), roots[dir - 3] + "/" + path);
          return r;
        },
        fd_readdir(fd, p, size, cookie, out) {
          const list = fs.readdirSync(dirs.get(fd), { withFileTypes: true });
          const all = new Uint8Array(size + 4096), view = new DataView(all.buffer);
          let at = 0;
          for (let k = Number(cookie); k < list.length && at < size; k++) {
            const name = encoder.encode(list[k].name);
            view.setBigUint64(at, BigInt(k + 1), true);
            view.setUint32(at + 16, name.length, true);
            all[at + 20] = list[k].isDirectory() ? 3 : 4;
            all.set(name, at + 24);
            at += 24 + name.length;
          }
          at = Math.min(at, size);
          bytes(p, at).set(all.subarray(0, at));
          mem().setUint32(out, at, true);
          return 0;
        },
      };
    }

    // Reads standard input into bytes. Windows makes an error of the end of a pipe.
    const fromNode = fs => b => {
      try { return fs.readSync(0, b); } catch (e) { if (e.code === "EOF") return 0; throw e; }
    };

    // A pipe that is full takes a part of a text, or nothing: with threads node opens it so.
    const pause = () => Atomics.wait(new Int32Array(new SharedArrayBuffer(4)), 0, 0, 2);
    const toNode = fs => (fd, text) => {
      let left = encoder.encode(text);
      while (left.length) {
        try { left = left.subarray(fs.writeSync(fd, left)); } catch (e) {
          if (e.code !== "EAGAIN") throw e;
          pause();
        }
      }
    };

    async function inNode() {
      const fs = await import("node:fs");
      // Threads without files: a WASI of node takes a millisecond to make.
      if (own.crew && !files(own.wasm)) {
        own.write = toNode(fs);
        own.env = process.env;
        own.read = fromNode(fs);
        return inBrowser("");
      }
      const path = await import("node:path");
      const os = await import("node:os");
      // node warns that its WASI is experimental.
      const warn = process.emitWarning;
      process.emitWarning = (w, ...rest) => { if (!String(w).includes("WASI")) warn.call(process, w, ...rest); };
      const { WASI } = await import("node:wasi");
      const file = own.file = own.file || process.argv[1].replace(/\.js$/, "") + ".wasm";
      const args = own.args = own.args || process.argv.slice(2);
      // The program sees the files of the computer, as a native one does. On Windows there is one
      // directory at the top for each drive that is named somewhere.
      const calls = {}, preopens = { ".": process.cwd() };
      if (process.platform === "win32") {
        for (const p of [process.cwd(), os.tmpdir(), os.homedir(), ...args]) {
          if (/^[a-z]:/i.test(p)) preopens[p[0].toUpperCase() + ":/"] = p[0].toUpperCase() + ":/";
        }
      } else {
        preopens["/"] = "/";
      }
      const wasi = new WASI({ version: "preview1", args: [path.basename(file), ...args], env: process.env, preopens });
      if (process.platform === "win32") Object.assign(calls, listing(wasi.wasiImport, fs, Object.values(preopens)));
      report = s => toNode(fs)(2, s);
      // Each call goes through a function of JavaScript: called directly from a program, those of
      // node 20 can crash it after a garbage collection.
      const direct = Object.fromEntries(Object.entries(wasi.wasiImport).map(([k, f]) => [k, (...a) => f(...a)]));
      direct.fd_write = (...a) => {
        let r;
        // 6 is EAGAIN
        while ((r = wasi.wasiImport.fd_write(...a)) === 6) pause();
        return r;
      };
      const module = own.wasm instanceof WebAssembly.Module ? own.wasm : await WebAssembly.compile(fs.readFileSync(file));
      info = sections(module);
      own.read = fromNode(fs);
      const cores = os.availableParallelism ? os.availableParallelism() : os.cpus().length;
      const turns = threads(module, () => ({
        most: own.imports ? 0 : cores - 1,
        cores,
        write: toNode(fs),
      }));
      const instance = await WebAssembly.instantiate(module, { wasi_snapshot_preview1: { ...direct, ...calls, proc_exit: exit }, lychee: js, ...turns, ...own.imports });
      exports = instance.exports;
      own.finish = code => { if (ended) process.exit(code); process.exitCode = code; };
      if (crew) {
        // It wants the memory, and an entry to call: ours can be left and called again.
        wasi.start({ exports: { memory: exports.memory, _start() { } } });
        return live(() => exports._start());
      }
      own.finish(enter(() => wasi.start(instance)) || 0);
    }

    return { start: () => (node ? inNode() : inBrowser(globalThis.document && document.currentScript ? document.currentScript.src : String(globalThis.location))) };
  }

  // All the calls in the stack of an error, for the ones of the engine as well.
  Error.stackTraceLimit = Infinity;
  const page = globalThis.LYCHEE || {};
  // `node` is its module for threads there.
  if (page.library) page.start = own => program(own, own.node).start();
  else if (typeof process === "object" && process.versions && process.versions.node) import("node:worker_threads").then(node => program(page, node).start());
  else program(page, null).start();
})();
