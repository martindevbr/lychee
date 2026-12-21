// Runs the Lychee compiler, built for wasm32-wasip1, on one file kept in memory.
// The compiler checks the program and, for `run` and `test`, interprets it (src/interp.rs).
// This file supplies the WASI calls it makes: arguments, clocks, random bytes, standard
// streams and reading main.lych. Output goes to the page in small batches while it runs.

let modulePromise = null;

const E = { SUCCESS: 0, BADF: 8, INVAL: 28, ISDIR: 31, NOENT: 44, NOSYS: 52, NOTDIR: 54 };

class Exit {
  constructor(code) {
    this.code = code;
  }
}

function load(url) {
  modulePromise = (async () => {
    const res = await fetch(url);
    if (!res.ok) throw new Error(`cannot load the compiler (${res.status})`);
    if (WebAssembly.compileStreaming && res.headers.get("content-type") === "application/wasm") {
      return WebAssembly.compileStreaming(res);
    }
    return WebAssembly.compile(await res.arrayBuffer());
  })();
}

onmessage = async ({ data }) => {
  if (data.type === "load") {
    load(data.wasm);
    return;
  }
  if (data.type !== "run") return;
  let mod;
  try {
    mod = await modulePromise;
  } catch (e) {
    postMessage({ type: "fatal", text: String(e.message || e) });
    return;
  }
  const t0 = performance.now();
  const code = run(mod, data.cmd, data.code, data.stdin || "");
  postMessage({ type: "exit", code, ms: Math.round(performance.now() - t0) });
};

function run(mod, cmd, source, stdinText) {
  const enc = new TextEncoder();
  const dec = new TextDecoder();
  const files = new Map([["main.lych", enc.encode(source)]]);
  const args = ["lychee", cmd, "main.lych"];
  const env = [];
  const stdin = enc.encode(stdinText);
  let stdinAt = 0;
  // fd 3 is the preopened root directory; files opened later get 4 and up.
  const fds = new Map([[3, { dir: true }]]);
  let nextFd = 4;
  let pending = { out: "", err: "" };
  let lastFlush = performance.now();
  let instance;

  const flush = () => {
    for (const k of ["out", "err"]) {
      if (pending[k]) {
        postMessage({ type: k, text: pending[k] });
        pending[k] = "";
      }
    }
    lastFlush = performance.now();
  };
  const mem = () => new DataView(instance.exports.memory.buffer);
  const bytes = () => new Uint8Array(instance.exports.memory.buffer);
  const str = (p, n) => dec.decode(bytes().subarray(p, p + n));
  const norm = (p) => p.replace(/^(\.?\/)+/, "");

  const writeStrings = (list, ptrs, buf) => {
    const m = mem();
    const b = bytes();
    for (const s of list) {
      const e = enc.encode(s + "\0");
      m.setUint32(ptrs, buf, true);
      b.set(e, buf);
      ptrs += 4;
      buf += e.length;
    }
    return E.SUCCESS;
  };
  const sizes = (list, countPtr, sizePtr) => {
    const m = mem();
    m.setUint32(countPtr, list.length, true);
    m.setUint32(sizePtr, list.reduce((a, s) => a + enc.encode(s).length + 1, 0), true);
    return E.SUCCESS;
  };
  const filestat = (ptr, type, size) => {
    const m = mem();
    for (let k = 0; k < 64; k += 8) m.setBigUint64(ptr + k, 0n, true);
    m.setUint8(ptr + 16, type);
    m.setBigUint64(ptr + 24, 1n, true);
    m.setBigUint64(ptr + 32, BigInt(size), true);
  };

  const wasi = {
    args_sizes_get: (c, s) => sizes(args, c, s),
    args_get: (p, b) => writeStrings(args, p, b),
    environ_sizes_get: (c, s) => sizes(env, c, s),
    environ_get: (p, b) => writeStrings(env, p, b),
    clock_time_get(id, _precision, out) {
      const ns = id === 0 ? BigInt(Date.now()) * 1000000n : BigInt(Math.round(performance.now() * 1e6));
      mem().setBigUint64(out, ns, true);
      return E.SUCCESS;
    },
    random_get(p, n) {
      const b = bytes();
      for (let k = 0; k < n; k += 65536) crypto.getRandomValues(b.subarray(p + k, p + Math.min(n, k + 65536)));
      return E.SUCCESS;
    },
    fd_write(fd, iovs, n, written) {
      const m = mem();
      let total = 0;
      let text = "";
      for (let k = 0; k < n; k++) {
        const p = m.getUint32(iovs + 8 * k, true);
        const len = m.getUint32(iovs + 8 * k + 4, true);
        text += str(p, len);
        total += len;
      }
      if (fd === 1) pending.out += text;
      else if (fd === 2) pending.err += text;
      else return E.BADF;
      m.setUint32(written, total, true);
      if (performance.now() - lastFlush > 30 || pending.out.length + pending.err.length > 65536) flush();
      return E.SUCCESS;
    },
    fd_read(fd, iovs, n, read) {
      const m = mem();
      let total = 0;
      for (let k = 0; k < n; k++) {
        const p = m.getUint32(iovs + 8 * k, true);
        const len = m.getUint32(iovs + 8 * k + 4, true);
        let src, at;
        if (fd === 0) {
          src = stdin;
          at = stdinAt;
        } else {
          const f = fds.get(fd);
          if (!f || f.dir) return E.BADF;
          src = f.data;
          at = f.pos;
        }
        const k2 = Math.min(len, src.length - at);
        bytes().set(src.subarray(at, at + k2), p);
        if (fd === 0) stdinAt += k2;
        else fds.get(fd).pos += k2;
        total += k2;
        if (k2 < len) break;
      }
      m.setUint32(read, total, true);
      return E.SUCCESS;
    },
    fd_close(fd) {
      if (fd > 3) fds.delete(fd);
      return E.SUCCESS;
    },
    fd_fdstat_get(fd, p) {
      const m = mem();
      const type = fd <= 2 ? 2 : fds.get(fd)?.dir ? 3 : fds.has(fd) ? 4 : -1;
      if (type < 0) return E.BADF;
      m.setUint8(p, type);
      m.setUint16(p + 2, 0, true);
      m.setBigUint64(p + 8, 0xffffffffffffffffn, true);
      m.setBigUint64(p + 16, 0xffffffffffffffffn, true);
      return E.SUCCESS;
    },
    fd_filestat_get(fd, p) {
      if (fd <= 2) filestat(p, 2, 0);
      else if (fds.get(fd)?.dir) filestat(p, 3, 0);
      else if (fds.has(fd)) filestat(p, 4, fds.get(fd).data.length);
      else return E.BADF;
      return E.SUCCESS;
    },
    fd_prestat_get(fd, p) {
      if (fd !== 3) return E.BADF;
      const m = mem();
      m.setUint32(p, 0, true);
      m.setUint32(p + 4, 1, true);
      return E.SUCCESS;
    },
    fd_prestat_dir_name(fd, p, n) {
      if (fd !== 3) return E.BADF;
      if (n >= 1) bytes()[p] = 47;
      return E.SUCCESS;
    },
    path_open(dirfd, _flags, p, n, oflags, _rb, _ri, _fdflags, out) {
      const name = norm(str(p, n));
      if (name === "" || name === ".") {
        const fd = nextFd++;
        fds.set(fd, { dir: true });
        mem().setUint32(out, fd, true);
        return E.SUCCESS;
      }
      if (oflags & 2) return E.NOTDIR;
      const data = files.get(name);
      if (!data) return E.NOENT;
      const fd = nextFd++;
      fds.set(fd, { data, pos: 0 });
      mem().setUint32(out, fd, true);
      return E.SUCCESS;
    },
    path_filestat_get(_fd, _flags, p, n, out) {
      const name = norm(str(p, n));
      if (name === "" || name === ".") filestat(out, 3, 0);
      else if (files.has(name)) filestat(out, 4, files.get(name).length);
      else return E.NOENT;
      return E.SUCCESS;
    },
    poll_oneoff(subs, events, n, count) {
      // Only clock subscriptions, from sleep(): wait them out. A worker may block.
      const m = mem();
      let wait = 0;
      for (let k = 0; k < n; k++) {
        const s = subs + 48 * k;
        if (m.getUint8(s + 8) === 0) {
          const ns = Number(m.getBigUint64(s + 24, true));
          const abs = m.getUint16(s + 40, true) & 1;
          wait = Math.max(wait, abs ? ns / 1e6 - performance.now() : ns / 1e6);
        }
      }
      flush();
      const until = performance.now() + Math.min(wait, 10000);
      while (performance.now() < until) {}
      for (let k = 0; k < n; k++) {
        const e = events + 32 * k;
        m.setBigUint64(e, m.getBigUint64(subs + 48 * k, true), true);
        m.setUint16(e + 8, 0, true);
        m.setUint8(e + 10, 0);
      }
      m.setUint32(count, n, true);
      return E.SUCCESS;
    },
    sched_yield: () => E.SUCCESS,
    proc_exit(code) {
      throw new Exit(code);
    },
  };
  const imports = {
    wasi_snapshot_preview1: new Proxy(wasi, {
      get: (t, k) => t[k] || (() => E.NOSYS),
    }),
  };

  let code = 0;
  try {
    instance = new WebAssembly.Instance(mod, imports);
    instance.exports._start();
  } catch (e) {
    if (e instanceof Exit) code = e.code;
    else {
      pending.err += `\nlychee: the compiler stopped: ${e && e.message ? e.message : e}\n`;
      code = 101;
    }
  }
  flush();
  return code;
}
