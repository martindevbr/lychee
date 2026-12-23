// Threads and channels of a WebAssembly program made by Lychee. `lychee build --target wasm` puts
// this file before std/os_wasm.js, only for programs that call spawn.
//
// Each thread is an instance of the module with its own memory. Several take turns inside one
// Web Worker (or one worker thread of node); different workers run at the same time. No memory
// is shared between them, so a page needs no special headers. The hub, in the place where main
// runs, has the channels: it gets every message and says who may go on.
//
// A program that waits returns to JavaScript with thr_state 1, and is called again with 2
// (std/os_wasm_threads.lych). An option of LYCHEE for this file: `threads`, the most workers (0:
// all threads take turns with main; without it, one less than the processor has cores).
//
// A unit is one instance: { thread, exports, top, enter, finish, mem, bytes }, where top is the
// call that is running or waits, and enter calls something and reports errors.
"use strict";
globalThis.LYCHEE_THREADS = function threads(c) {
  // c: { start, source, node, hello } in a worker, and { module, options, own, most, cores, main } else.
  const WAIT = -3, TIMEOUT = -2, CLOSED = -1;
  const now = () => performance.now();
  const forever = ms => Number(ms) > 1e12;
  const { node } = c;

  // First in, first out. (shift() of an array moves all that is behind when there is much.)
  class Queue {
    constructor() { this.list = []; this.head = 0; }
    get length() { return this.list.length - this.head; }
    push(x) { this.list.push(x); }
    shift() {
      const x = this.list[this.head];
      this.list[this.head++] = undefined;
      if (this.head > 1000 && this.head * 2 > this.list.length) { this.list.splice(0, this.head); this.head = 0; }
      return x;
    }
  }

  // ---- taking turns ----

  const ready = new Queue();
  // Waits with an end, in no order: there are few.
  let timers = [];
  let running = false, sleeper = 0, over = false, starting = 0;
  // setTimeout of a page takes 4 ms at least, a message to itself does not.
  const hop = new MessageChannel();
  hop.port1.onmessage = () => { if (node) hop.port1.unref(); due(); pump(); };
  if (node) hop.port1.unref();
  const later = () => { if (node) hop.port1.ref(); hop.port2.postMessage(0); };

  function timer(ms, f) {
    const x = { at: now() + Math.max(Number(ms), 0), f };
    timers.push(x);
    return () => { timers = timers.filter(y => y !== x); };
  }
  function due() {
    const t = now(), late = timers.filter(x => x.at <= t);
    if (late.length === 0) return;
    timers = timers.filter(x => x.at > t);
    for (const x of late.sort((a, b) => a.at - b.at)) x.f();
  }

  // Runs what can run, and every few milliseconds lets the messages of other workers in.
  function pump() {
    if (running || over) return;
    running = true;
    const start = now();
    while (!over) {
      if (ready.length === 0) break;
      step(ready.shift());
      if (now() - start > 8) break;
    }
    running = false;
    if (over) return;
    clearTimeout(sleeper);
    if (door.stay) door.stay();
    if (ready.length) { later(); return; }
    if (timers.length) {
      const ms = Math.min(...timers.map(x => x.at)) - now();
      if (ms <= 0) later(); else sleeper = setTimeout(() => { due(); pump(); }, Math.ceil(ms));
    } else if (door.stuck && starting === 0) door.stuck();
  }

  // Calls an instance for the first time or once more, until it waits again or is over.
  function step(u) {
    const state = u.exports.thr_state;
    if (u.parked) state.value = 2n;
    u.parked = false;
    u.running = true;
    const code = u.enter(u.top);
    u.running = false;
    if (over) return;
    if (code === undefined && state.value === 1n) { state.value = 0n; u.parked = true; return; }
    u.top = null;
    u.finish(code);
  }

  // JavaScript calls into the program: a function given to js_on. While main waits this is fine,
  // but only one of the two can wait.
  function called(u, f) {
    const code = u.enter(f);
    const state = u.exports.thr_state;
    if (code === undefined && !over && state.value === 1n) {
      state.value = 0n;
      if (u.top) { c.main.report("trap: a function called by JavaScript cannot wait here: the program itself runs or waits\n"); c.main.stop(2); return undefined; }
      u.top = f;
      u.parked = true;
    }
    setTimeout(pump, 0);
    return code;
  }

  function wake(u, result, data) {
    u.value = result;
    u.data = data;
    ready.push(u);
  }

  // Numbers of threads and channels: each worker makes its own. An odd channel has a limit.
  const number = c.hello ? c.hello.number : 0;
  let made = number * 0x400000, channels = number * 2 ** 40;
  const cores = c.hello ? c.hello.cores : c.cores;

  // The functions that the module of a unit imports.
  function calls(u) {
    return {
      new(cap) {
        channels += 2;
        if (cap < 0n) return BigInt(channels);
        const id = channels + (cap > 0n ? 1 : 0);
        door.open(id, Number(cap));
        return BigInt(id);
      },
      hold(id) { door.hold(Number(id)); },
      drop(id) { door.drop(Number(id)); },
      close(id) { door.close(Number(id)); },
      send(id, p, n, where, size) { return door.send(u, Number(id), u.bytes(p, n).slice(), () => new TextDecoder().decode(u.bytes(where, size))) ?? WAIT; },
      recv(id, ms) { return door.recv(u, Number(id), Number(ms)) ?? WAIT; },
      take(p) { u.bytes(p, u.data.length).set(u.data); u.data = null; },
      select(p, n, ms) {
        const ids = [];
        for (let k = 0; k < n; k++) ids.push(Number(u.mem().getBigUint64(p + k * 8, true)));
        return door.select(u, ids, Number(ms)) ?? WAIT;
      },
      spawn(f, kind, d, defs, p, n) {
        made++;
        door.spawn(made, [f, kind, d, defs].map(BigInt), u.bytes(p, n).slice());
        return made;
      },
      join(t) { return door.join(u, t) ?? WAIT; },
      sleep(ms) { timer(ms, () => wake(u, 0)); return WAIT; },
      stdin(p, n) {
        if (u.read) return u.read(p, n);
        u.into = p;
        return door.stdin(u, n) ?? WAIT;
      },
      done(live) { u.live = Number(live); },
      leaks: () => door.leaks(),
      cpus: () => cores,
      result() {
        if (u.into) u.bytes(u.into, u.value).set(u.data);
        u.into = 0;
        return u.value;
      },
    };
  }

  const cannot = e => `error: a thread cannot run: ${e.message || (e.type ? "its worker cannot be loaded" : e)}\n`;
  // A new thread here: an instance that gets the packed argument.
  function begin(thread, args, data, options) {
    starting++;
    c.start({
      ...options, thread, crew,
      begun(u) {
        starting--;
        if (options.unit) options.unit(u);
        const at = Number(u.exports.thr_inbox(BigInt(data.length)));
        u.bytes(at, data.length).set(data);
        run(u, () => u.exports.thr_main(...args));
      },
    }).catch(e => { if (!over) { c.main.report(cannot(e)); options.stop(1); } });
  }
  function run(u, f) {
    u.top = f;
    ready.push(u);
    pump();
  }

  // ---- the hub ----

  function makeHub() {
    const chans = new Map(), alive = new Map(), workers = [];
    let leaked = 0, events = false;
    const { main, most } = c;
    const chan = id => {
      let x = chans.get(id);
      if (!x) chans.set(id, x = { cap: 0, list: new Queue(), refs: 1, closed: false, takers: new Set(), senders: new Queue() });
      return x;
    };
    // Whoever asked is here or in a worker.
    const answer = (u, result, data) => { if (u.away) u.away(result, data); else wake(u, result, data); };
    // A wait: `look` tries again and gives the answer, or null. Without a message until ms the
    // answer is `none`.
    function wait(u, list, ms, look, none) {
      const w = {
        look() { const r = look(); if (r) w.end(r); },
        end(r) { stop(); for (const x of list) x.takers.delete(w); answer(u, ...r); },
      };
      const stop = forever(ms) ? () => { } : timer(ms, () => w.end(look() || [none]));
      for (const x of list) x.takers.add(w);
      return null;
    }
    const changed = x => { for (const w of [...x.takers]) if (x.takers.has(w)) w.look(); };
    const hub = {
      open(id, cap) { chan(id).cap = cap; },
      hold(id) { chan(id).refs++; },
      drop(id) { if (--chan(id).refs <= 0) chans.delete(id); },
      close(id) {
        const x = chan(id);
        x.closed = true;
        while (x.senders.length) answer(x.senders.shift().u, CLOSED);
        changed(x);
      },
      send(u, id, data) {
        const x = chan(id);
        if (x.closed) return CLOSED;
        if (x.cap && x.list.length >= x.cap) { x.senders.push({ u, data }); return null; }
        x.list.push(data);
        changed(x);
        return 0;
      },
      recv(u, id, ms) {
        const x = chan(id);
        const look = () => {
          if (x.list.length === 0) return x.closed ? [CLOSED] : null;
          const data = x.list.shift();
          // Room for one that waited to send.
          if (x.senders.length) { const s = x.senders.shift(); x.list.push(s.data); answer(s.u, 0); }
          return [data.length, data];
        };
        const r = look();
        if (!r) return wait(u, [x], ms, look, TIMEOUT);
        u.data = r[1];
        return r[0];
      },
      select(u, ids, ms) {
        const list = ids.map(chan);
        const look = () => { const k = list.findIndex(x => x.list.length || x.closed); return k < 0 ? null : [k]; };
        const r = look();
        return r ? r[0] : wait(u, list, ms, look, -1);
      },
      join(u, t) {
        if (!alive.has(t)) return 0;
        alive.set(t, u);
        return null;
      },
      ended(t, live) {
        leaked += live;
        const u = alive.get(t);
        alive.delete(t);
        if (u) answer(u, 0);
      },
      spawn(t, args, data) {
        alive.set(t, null);
        if (most === 0) { begin(t, args, data, { ...c.own, stop: main.stop, ended: u => hub.ended(u.thread, u.live) }); return; }
        // The worker with the fewest threads, or a new one before two have to share.
        let w = null;
        for (const x of workers) if (!w || x.count < w.count) w = x;
        if (!w || (w.count > 0 && workers.length < most)) workers.push(w = employ(workers.length + 1));
        w.count++;
        w.post({ thread: t, args, data });
      },
      leaks: () => leaked,
      events() { events = true; },
      // node stays while the program waits, and not for threads that go on after main.
      stay() { if (node) for (const w of workers) w.hold(main.waits()); },
      // Nobody here can run and no time ends a wait. When nothing can come from outside either,
      // the program would stand still for good.
      stuck() {
        if (events || alive.size === 0 && !main.waits() || workers.some(w => w.count > w.idle)) return;
        main.flush();
        main.report("trap: every thread is waiting for another one (deadlock)\n");
        main.stop(2);
      },
      end() {
        over = true;
        clearTimeout(sleeper);
        hop.port1.close();
        for (const w of workers) w.end();
      },
    };

    // A worker, and the hub's side of what its threads ask for.
    function employ(k) {
      const w = { count: 0, idle: 0 };
      const failed = e => { if (over) return; main.report(cannot(e)); main.stop(1); };
      // Nobody says so when a worker never starts. These are seconds in which messages could come:
      // while main computes, none is counted.
      let left = 30;
      const watch = () => timer(1000, () => { if (--left) here = watch(); else failed("its worker does not start"); });
      let here = watch();
      function heard(m) {
        if (over) return;
        if (m.op === "here") here();
        else if (m.op === "ended") { w.count--; hub.ended(...m.args); }
        else if (m.op === "write") main.write(...m.args);
        else if (m.op === "exit") main.stop(m.args[0]);
        else if (m.from === undefined && m.op !== "send") hub[m.op](...m.args);
        else if (m.from === undefined) {
          if (hub.send(null, ...m.args) === CLOSED) { main.report(`trap: send on a closed channel at ${m.where}\n`); main.stop(2); }
        } else {
          w.idle++;
          const u = { away(result, data) { w.idle--; w.post({ wake: m.from, result, data }); } };
          const r = m.op === "stdin" ? main.input(m.args[0]) : hub[m.op](u, ...m.args);
          if (r instanceof Uint8Array) u.away(r.length, r); else if (r !== null) u.away(r, u.data);
        }
        if (!over) pump();
      }
      const hello = { number: k, module: c.module, options: c.options, cores };
      const text = `globalThis.LYCHEE = { library: true };\nglobalThis.LYCHEE_THREADS = ${threads};\n(${c.source})();\n`;
      if (node) {
        const x = new node.Worker(`${text}const node = require("node:worker_threads");\nLYCHEE_THREADS({ start: LYCHEE.start, node, hello: node.workerData });`, { eval: true, workerData: hello });
        x.on("message", heard);
        x.on("error", failed);
        w.post = m => x.postMessage(m);
        w.end = () => { x.terminate(); };
        w.hold = on => { if (on) x.ref(); else x.unref(); };
      } else {
        const url = URL.createObjectURL(new Blob([`${text}onmessage = e => { LYCHEE_THREADS({ start: LYCHEE.start, hello: e.data }); };`], { type: "text/javascript" }));
        const x = new Worker(url);
        x.onmessage = e => heard(e.data);
        x.onerror = e => { e.preventDefault(); failed(e); };
        x.postMessage(hello);
        w.post = m => x.postMessage(m);
        w.end = () => { x.terminate(); URL.revokeObjectURL(url); };
      }
      return w;
    }
    return hub;
  }

  // ---- a worker ----

  // What stands for the hub in a worker. Questions wait for an answer. A send to a channel
  // without a limit does not: only an error can come of it, which ends the program.
  function makeDoor(post) {
    const tell = op => (...args) => post({ op, args });
    const ask = op => (u, ...args) => { post({ op, args, from: u.thread }); return null; };
    return {
      open: tell("open"), hold: tell("hold"), drop: tell("drop"), close: tell("close"), spawn: tell("spawn"), events: tell("events"),
      recv: ask("recv"), select: ask("select"), join: ask("join"), stdin: ask("stdin"),
      send(u, id, data, where) {
        if (id % 2) { post({ op: "send", args: [id, data], from: u.thread }); return null; }
        post({ op: "send", args: [id, data], where: where() });
        return 0;
      },
      leaks: () => 0,
    };
  }

  function work() {
    const post = node ? m => node.parentPort.postMessage(m) : m => postMessage(m);
    const units = new Map();
    const stop = code => { over = true; post({ op: "exit", args: [code] }); };
    c.main = { stop, report: text => post({ op: "write", args: [2, text] }) };
    const options = {
      unit: u => units.set(u.thread, u),
      ...c.hello.options, wasm: c.hello.module, away: true, node, stop,
      write: (fd, text) => post({ op: "write", args: [fd, text] }),
      ended(u) { units.delete(u.thread); post({ op: "ended", args: [u.thread, u.live] }); },
    };
    const heard = m => {
      if (m.thread !== undefined) begin(m.thread, m.args, m.data, options);
      else { wake(units.get(m.wake), m.result, m.data); pump(); }
    };
    if (node) node.parentPort.on("message", heard); else onmessage = e => heard(e.data);
    post({ op: "here" });
    return makeDoor(post);
  }

  const door = c.hello ? work() : makeHub();
  const crew = { calls, run, called, events: () => door.events(), end: () => door.end && door.end() };
  return crew;
};
