// Files in memory for a WebAssembly program of Lychee: the calls of WASI that std/os_wasm_files.lych
// makes. The program starts in /home/lychee and sees the whole tree.

class MemoryFiles {
  constructor() {
    // Full path to a file ({ data, size, time, id }) or a directory ({ dir: true, id }).
    this.tree = new Map();
    this.ids = 0;
    for (const d of ["/", "/home", "/home/lychee", "/tmp"]) this.tree.set(d, { dir: true, id: ++this.ids });
  }

  // The file at a path of the program's directory.
  put(name, data) {
    this.tree.set("/home/lychee/" + name, { data, size: data.length, time: Date.now(), id: ++this.ids });
  }

  get(name) {
    const f = this.tree.get("/home/lychee/" + name);
    return f && !f.dir ? f.data.subarray(0, f.size) : null;
  }

  // For the option `wasi` of the loader.
  calls({ mem, bytes, base }) {
    const OK = 0, BADF = 8, EXIST = 20, INVAL = 28, ISDIR = 31, NOENT = 44, NOTDIR = 54, NOTEMPTY = 55;
    const files = this;
    const { tree } = files;
    const dec = new TextDecoder();
    const enc = new TextEncoder();
    const roots = [["/home/lychee", "."], ["/", "/"]];
    // Descriptor to { node, pos, append }. 3 and 4 are the directories given at the start.
    const open = new Map();
    let next = 5;

    const path = (dir, p, n) => {
      const parts = [];
      for (const s of (roots[dir - 3][0] + "/" + dec.decode(bytes(p, n))).split("/")) {
        if (s === "..") parts.pop();
        else if (s !== "" && s !== ".") parts.push(s);
      }
      return "/" + parts.join("/");
    };
    const parent = (full) => full.slice(0, full.lastIndexOf("/")) || "/";
    const under = (full) => {
      const at = full === "/" ? "/" : full + "/";
      return [...tree.keys()].filter((k) => k !== full && k.startsWith(at));
    };
    const stat = (node, out) => {
      bytes(out, 64).fill(0);
      const m = mem();
      m.setBigUint64(out + 8, BigInt(node.id), true);
      m.setUint8(out + 16, node.dir ? 3 : 4);
      m.setBigUint64(out + 24, 1n, true);
      m.setBigUint64(out + 32, BigInt(node.size || 0), true);
      m.setBigUint64(out + 48, BigInt(node.time || 0) * 1000000n, true);
      return OK;
    };
    const resize = (node, size) => {
      if (size > node.data.length) {
        const more = new Uint8Array(Math.max(size, node.data.length * 2, 256));
        more.set(node.data.subarray(0, node.size));
        node.data = more;
      } else if (size < node.size) {
        node.data.fill(0, size, node.size);
      }
      node.size = size;
      node.time = Date.now();
    };
    // The parts of memory of a read or a write.
    const parts = (iov, n) => Array.from({ length: n }, (_, k) => bytes(mem().getUint32(iov + 8 * k, true), mem().getUint32(iov + 8 * k + 4, true)));
    const read = (node, iov, n, at, out) => {
      let done = 0;
      for (const b of parts(iov, n)) {
        const piece = node.data.subarray(Math.min(at + done, node.size), Math.min(at + done + b.length, node.size));
        b.set(piece);
        done += piece.length;
      }
      mem().setUint32(out, done, true);
      return done;
    };
    const write = (node, iov, n, at, out) => {
      let done = 0;
      for (const b of parts(iov, n)) {
        if (at + done + b.length > node.size) resize(node, at + done + b.length);
        node.data.set(b, at + done);
        done += b.length;
      }
      node.time = Date.now();
      mem().setUint32(out, done, true);
      return done;
    };
    // Runs f with the file of a descriptor.
    const file = (fd, f) => {
      const o = open.get(fd);
      if (!o) return BADF;
      return o.node.dir ? ISDIR : f(o);
    };

    return {
      fd_prestat_get(fd, out) {
        if (!roots[fd - 3]) return BADF;
        mem().setUint32(out, 0, true);
        mem().setUint32(out + 4, roots[fd - 3][1].length, true);
        return OK;
      },
      fd_prestat_dir_name(fd, p, n) {
        if (!roots[fd - 3]) return BADF;
        bytes(p, n).set(enc.encode(roots[fd - 3][1]).subarray(0, n));
        return OK;
      },
      path_open(dir, _follow, p, n, oflags, _rights, _inherit, fdflags, out) {
        const full = path(dir, p, n);
        let node = tree.get(full);
        if (oflags & 2 && node && !node.dir) return NOTDIR;
        if (node && oflags & 4) return EXIST;
        if (!node) {
          if (!(oflags & 1) || !tree.get(parent(full))?.dir) return NOENT;
          node = { data: new Uint8Array(0), size: 0, time: Date.now(), id: ++files.ids };
          tree.set(full, node);
        }
        if (node.dir && oflags & 9) return ISDIR;
        if (oflags & 8) resize(node, 0);
        open.set(next, { node, pos: 0, append: (fdflags & 1) !== 0, full });
        mem().setUint32(out, next++, true);
        return OK;
      },
      fd_close: (fd) => (open.delete(fd) ? OK : BADF),
      fd_sync: (fd) => (open.has(fd) ? OK : BADF),
      fd_read(fd, iov, n, out) {
        if (fd < 3) return base.fd_read(fd, iov, n, out);
        return file(fd, (o) => { o.pos += read(o.node, iov, n, o.pos, out); return OK; });
      },
      fd_write(fd, iov, n, out) {
        if (fd < 3) return base.fd_write(fd, iov, n, out);
        return file(fd, (o) => {
          if (o.append) o.pos = o.node.size;
          o.pos += write(o.node, iov, n, o.pos, out);
          return OK;
        });
      },
      fd_pread: (fd, iov, n, at, out) => file(fd, (o) => { read(o.node, iov, n, Number(at), out); return OK; }),
      fd_pwrite: (fd, iov, n, at, out) => file(fd, (o) => { write(o.node, iov, n, Number(at), out); return OK; }),
      fd_filestat_set_size: (fd, size) => file(fd, (o) => { resize(o.node, Number(size)); return OK; }),
      fd_filestat_get(fd, out) {
        const o = open.get(fd);
        return o ? stat(o.node, out) : BADF;
      },
      path_filestat_get(dir, _follow, p, n, out) {
        const node = tree.get(path(dir, p, n));
        return node ? stat(node, out) : NOENT;
      },
      path_unlink_file(dir, p, n) {
        const full = path(dir, p, n);
        if (!tree.has(full)) return NOENT;
        if (tree.get(full).dir) return ISDIR;
        tree.delete(full);
        return OK;
      },
      path_create_directory(dir, p, n) {
        const full = path(dir, p, n);
        if (tree.has(full)) return EXIST;
        if (!tree.get(parent(full))?.dir) return NOENT;
        tree.set(full, { dir: true, id: ++files.ids });
        return OK;
      },
      path_remove_directory(dir, p, n) {
        const full = path(dir, p, n);
        if (!tree.has(full)) return NOENT;
        if (!tree.get(full).dir) return NOTDIR;
        if (under(full).length) return NOTEMPTY;
        tree.delete(full);
        return OK;
      },
      path_rename(dir, p, n, dir2, p2, n2) {
        const from = path(dir, p, n);
        const to = path(dir2, p2, n2);
        const node = tree.get(from);
        if (!node || !tree.get(parent(to))?.dir) return NOENT;
        if (from === to) return OK;
        if (to.startsWith(from + "/")) return INVAL;
        const there = tree.get(to);
        if (there && there.dir) return node.dir ? NOTEMPTY : ISDIR;
        if (there && node.dir) return NOTDIR;
        for (const k of [from, ...under(from)]) {
          tree.set(to + k.slice(from.length), tree.get(k));
          tree.delete(k);
        }
        return OK;
      },
      fd_readdir(fd, p, size, cookie, out) {
        const o = open.get(fd);
        if (!o) return BADF;
        if (!o.node.dir) return NOTDIR;
        const cut = o.full === "/" ? 1 : o.full.length + 1;
        const names = under(o.full).filter((k) => !k.slice(cut).includes("/"));
        const all = new Uint8Array(size + 4096);
        const view = new DataView(all.buffer);
        let at = 0;
        for (let k = Number(cookie); k < names.length && at < size; k++) {
          const name = enc.encode(names[k].slice(cut)).subarray(0, 4000);
          view.setBigUint64(at, BigInt(k + 1), true);
          view.setUint32(at + 16, name.length, true);
          all[at + 20] = tree.get(names[k]).dir ? 3 : 4;
          all.set(name, at + 24);
          at += 24 + name.length;
        }
        at = Math.min(at, size);
        bytes(p, at).set(all.subarray(0, at));
        mem().setUint32(out, at, true);
        return OK;
      },
    };
  }
}
