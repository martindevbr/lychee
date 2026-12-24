// Runs the playground of a built site in a browser without a window: every example with Run, a
// check with errors, tests, endless loops with Stop, also in a thread, connections that stop, a
// browser that starts no workers for threads, and what it costs to load.
//
//   node tests/tools/play.mjs _site [--json file] [--compare file] [--slow] [--program file]
//
// --program runs that file as well and gives its time.
// --json writes the outputs, --compare checks them against those of another site, --slow makes
// the browser share one processor with three busy programs (Windows and Linux with taskset).
// Uses Chrome, Chromium or Edge, whichever is found (BROWSER names another), with a profile of
// its own, and a server on 127.0.0.1 that compresses as GitHub Pages does. Without a browser it
// says so and succeeds.
import { spawn } from "node:child_process";
import fs from "node:fs";
import http from "node:http";
import os from "node:os";
import path from "node:path";
import { gzipSync } from "node:zlib";

const argv = process.argv.slice(2);
const option = (name) => { const k = argv.indexOf(name); return k < 0 ? null : argv.splice(k, 2)[1]; };
const flag = (name) => { const k = argv.indexOf(name); if (k >= 0) argv.splice(k, 1); return k >= 0; };
const jsonFile = option("--json"), compareFile = option("--compare"), slow = flag("--slow");
const program = option("--program");
const site = path.resolve(argv[0] || "_site");
const problems = [];
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

function browser() {
  const names = [process.env.BROWSER, "google-chrome", "chromium", "chromium-browser", "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe", "C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe"];
  for (const n of names.filter(Boolean)) {
    if (path.isAbsolute(n) ? fs.existsSync(n) : false) return n;
    for (const d of (process.env.PATH || "").split(path.delimiter)) if (fs.existsSync(path.join(d, n))) return path.join(d, n);
  }
  return null;
}

const TYPES = { ".html": "text/html", ".js": "text/javascript", ".css": "text/css", ".wasm": "application/wasm", ".png": "image/png" };
const packed = new Map();
let sent = 0;
// Pages below a path /fault-NAME/ get what a bad connection or browser gives.
const FAULTS = {
  // The first answer stops in the middle, without an error.
  "compiler": { stops: "compiler.wasm" },
  "worker": { stops: "worker.js" },
  "loader": { stops: "loader.js" },
  // One request fails, as when no connection is made.
  "worker-fails": { fails: "worker.js" },
  "loader-fails": { fails: "loader.js" },
  "compiler-fails": { fails: "compiler.wasm" },
  "loader-gone": { missing: "loader.js" },
  "no-threads": { change: ["worker.js", (s) => `globalThis.Worker = class { postMessage() {} terminate() {} };\n${s}`] },
};
const stopped = new Set();
const server = http.createServer((req, res) => {
  const [, fault, where] = /^(?:\/fault-([a-z-]+))?(\/.*)$/.exec(decodeURIComponent(new URL(req.url, "http://x").pathname));
  let file = path.join(site, where);
  if (fs.existsSync(file) && fs.statSync(file).isDirectory()) file = path.join(file, "index.html");
  if (!file.startsWith(site) || !fs.existsSync(file)) { res.writeHead(404); res.end(); return; }
  if (!packed.has(file)) packed.set(file, gzipSync(fs.readFileSync(file)));
  const wrong = FAULTS[fault] || {}, name = path.basename(file);
  if (wrong.missing === name) { res.writeHead(404); res.end(); return; }
  if (wrong.fails === name && !stopped.has(fault)) { stopped.add(fault); req.socket.destroy(); return; }
  if (wrong.stops === name && !stopped.has(fault)) {
    stopped.add(fault);
    const all = packed.get(file);
    res.writeHead(200, { "content-type": TYPES[path.extname(file)], "content-encoding": "gzip", "content-length": all.length, "cache-control": "max-age=600" });
    res.write(all.subarray(0, all.length >> 1));
    return;
  }
  if (wrong.change?.[0] === name) { res.writeHead(200, { "content-type": TYPES[".js"] }); res.end(wrong.change[1](fs.readFileSync(file, "utf8"))); return; }
  res.writeHead(200, { "content-type": TYPES[path.extname(file)] || "application/octet-stream", "content-encoding": "gzip", "cache-control": "max-age=600" });
  res.end(packed.get(file));
  sent += packed.get(file).length;
});

// A connection to the DevTools of the browser.
class Tools {
  constructor(url) {
    this.ws = new WebSocket(url);
    this.waiting = new Map();
    this.id = 0;
    this.ws.onmessage = ({ data }) => {
      const m = JSON.parse(data);
      if (m.id) { const [ok, no] = this.waiting.get(m.id); this.waiting.delete(m.id); m.error ? no(new Error(m.error.message)) : ok(m.result); }
      else if (m.method === "Runtime.exceptionThrown") problems.push(`an exception in the page: ${m.params.exceptionDetails.exception?.description || m.params.exceptionDetails.text}`);
    };
    this.open = new Promise((ok, no) => { this.ws.onopen = ok; this.ws.onerror = no; });
  }
  send(method, params = {}, sessionId) {
    const id = ++this.id;
    return new Promise((ok, no) => { this.waiting.set(id, [ok, no]); this.ws.send(JSON.stringify({ id, method, params, sessionId })); });
  }
}

async function main() {
  const exe = browser();
  if (!exe) { console.log("no browser found: nothing tested"); return; }
  await new Promise((r) => server.listen(0, "127.0.0.1", r));
  const root = `http://127.0.0.1:${server.address().port}/`;
  const profile = fs.mkdtempSync(path.join(os.tmpdir(), "lychee-play-"));
  const flags = ["--headless=new", "--disable-gpu", "--no-first-run", "--no-sandbox", "--remote-debugging-port=0", `--user-data-dir=${profile}`, "about:blank"];
  const burners = [];
  let child;
  if (!slow) child = spawn(exe, flags, { stdio: "ignore" });
  else {
    // Everything on processor 0. The children of the browser inherit it.
    const one = (cmd, args) => os.platform() === "win32"
      ? spawn("powershell", ["-NoProfile", "-Command", `$me=[Diagnostics.Process]::GetCurrentProcess(); $me.ProcessorAffinity=1; & '${cmd}' ${args.map((a) => `'${a}'`).join(" ")} | Out-Null`], { stdio: "ignore" })
      : spawn("taskset", ["-c", "0", cmd, ...args], { stdio: "ignore" });
    // They end by themselves.
    for (let k = 0; k < 3; k++) burners.push(one(process.execPath, ["-e", `const t=Date.now()+110000;while(Date.now()<t);process.pid`]));
    child = one(exe, flags);
  }
  const results = {};
  let tools;
  try {
    const portFile = path.join(profile, "DevToolsActivePort");
    for (let k = 0; !fs.existsSync(portFile) || !fs.readFileSync(portFile, "utf8").includes("/"); k++) { if (k > 600) throw new Error("the browser does not start"); await sleep(100); }
    const [port, where] = fs.readFileSync(portFile, "utf8").split("\n");
    tools = new Tools(`ws://127.0.0.1:${port}${where.trim()}`);
    await tools.open;
    const visit = async (url, f) => {
      const { targetId } = await tools.send("Target.createTarget", { url: "about:blank" });
      const { sessionId } = await tools.send("Target.attachToTarget", { targetId, flatten: true });
      await tools.send("Runtime.enable", {}, sessionId);
      await tools.send("Page.enable", {}, sessionId);
      await tools.send("Emulation.setDeviceMetricsOverride", { width: 1280, height: 800, deviceScaleFactor: 1, mobile: false }, sessionId);
      const page = {
        js: async (expression) => {
          const r = await tools.send("Runtime.evaluate", { expression, awaitPromise: true, returnByValue: true }, sessionId);
          if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text);
          return r.result.value;
        },
        until: async (expression, ms = 60000) => {
          const end = Date.now() + ms;
          while (Date.now() < end) { if (await page.js(expression).catch(() => false)) return true; await sleep(20); }
          return false;
        },
        press: (id) => page.js(`document.getElementById(${JSON.stringify(id)}).click()`),
        // Presses a button and gives the output with its last line, without the time.
        run: async (id, ms) => {
          await page.js("document.getElementById('output').innerHTML = ''");
          const t = Date.now();
          await page.press(id);
          if (!await page.until("!!document.querySelector('#output .status:not(.wait)')", ms)) return { text: "no end", ms: Date.now() - t };
          return { text: (await page.js("document.getElementById('output').innerText")).replace(/ · \d+ ms/, ""), ms: Date.now() - t };
        },
        shot: async (file) => fs.writeFileSync(file, Buffer.from((await tools.send("Page.captureScreenshot", {}, sessionId)).data, "base64")),
      };
      await tools.send("Page.navigate", { url: root + url }, sessionId);
      await page.until("document.readyState === 'complete' && !!document.querySelector('#editor *, main')");
      const value = await f(page);
      await tools.send("Target.closeTarget", { targetId });
      return value;
    };

    // The first visit: nothing is in the cache.
    const examples = await visit("play/", async (page) => {
      const list = await page.js("JSON.parse(document.getElementById('examples').textContent).map(e => e.id)");
      const first = await page.run("run");
      const size = sent;
      const again = await page.run("run");
      results.load = { kb: Math.round(size / 1000), first: first.ms, again: again.ms };
      if (process.env.PLAY_SHOT) await page.shot(process.env.PLAY_SHOT);
      return list;
    });
    const times = {};
    const say = (k) => console.log(`  ${String(times[k]).padStart(6)}  ${k}`);
    console.log(`first load ${results.load.kb} KB compressed, first run done after ${results.load.first} ms, second ${results.load.again} ms`);
    for (const id of examples) {
      await visit(`play/?example=${id}`, async (page) => {
        // As long as it takes to read a line.
        await sleep(slow ? 3000 : 700);
        for (const cmd of ["check", "run", ...(id === "tests" ? ["test"] : [])]) {
          const r = await page.run(cmd);
          results[`${id} ${cmd}`] = r.text;
          times[`${id} ${cmd}`] = r.ms;
          say(`${id} ${cmd}`);
        }
        if (id === "mistakes") {
          results["mistakes links"] = await page.js("document.querySelectorAll('#output .diag a[data-line]').length + ' ' + document.querySelectorAll('#output .fix').length");
        }
        if (id === "mistakes-bill") {
          // The edits of the compiler, made with one button, and the program runs.
          await page.run("run");
          await page.js("document.querySelector('#output [data-fix=all]').click()");
          await page.until("document.querySelector('#output .status:not(.wait)')?.textContent.startsWith('exit 0')", 10000);
          results["repaired"] = await page.js("document.getElementById('output').innerText.split('\\n')[0]");
        }
        if (id === "hello") {
          // An endless loop: the page answers, Stop ends it, and the next run works.
          await page.js("document.querySelector('#editor textarea').focus()");
          await page.js(`(() => { const t = document.querySelector('#editor textarea'); t.value = 'fn main() {\\n\\tprintln("on")\\n\\tsleep(1)\\n\\tx := 0\\n\\twhile true { x = (x + 1) % 7 }\\n}\\n'; t.dispatchEvent(new Event('input', { bubbles: true })); })()`);
          await page.js("document.getElementById('output').innerHTML = ''");
          await page.press("run");
          const shown = await page.until("document.getElementById('output').innerText.includes('on')", 60000);
          const t = Date.now();
          const frames = await page.js("new Promise(r => { let n = 0; const t = performance.now(); const f = () => { n++; performance.now() - t < 1000 ? requestAnimationFrame(f) : r(n); }; requestAnimationFrame(f); })");
          const running = await page.js("!document.querySelector('#output .status:not(.wait)') && !document.getElementById('stop').hidden");
          await page.press("stop");
          const stopped = await page.until("document.querySelector('#output .status:not(.wait)')?.textContent === 'stopped'", 5000);
          results["endless loop"] = `${shown ? "output shown" : "no output"}, ${running ? "running" : "not running"}, ${stopped ? "stopped" : "not stopped"}, Run is ${await page.js("document.getElementById('run').disabled") ? "off" : "on"}`;
          times["frames in a second of the endless loop"] = frames;
          say("frames in a second of the endless loop");
          await page.js(`(() => { const t = document.querySelector('#editor textarea'); t.value = 'fn main() { println(6 * 7) }\\n'; t.dispatchEvent(new Event('input', { bubbles: true })); })()`);
          results["after Stop"] = (await page.run("run")).text;
          // The same in a thread, which has a worker of its own.
          await page.js(`(() => { const t = document.querySelector('#editor textarea'); t.value = 'fn spin(c chan int) {\\n\\tsend(c, 1)\\n\\tx := 0\\n\\twhile true { x = (x + 1) % 7 }\\n}\\nfn main() {\\n\\tc := make(chan int)\\n\\tspawn(spin, c)\\n\\tprintln(recv(c) or 0)\\n\\tsleep(1)\\n\\trecv(c) or 0\\n}\\n'; t.dispatchEvent(new Event('input', { bubbles: true })); })()`);
          await page.js("document.getElementById('output').innerHTML = ''");
          await page.press("run");
          const said = await page.until("document.getElementById('output').innerText.startsWith('1')", 10000);
          // Seconds of the processor that the pages took in one second: the thread takes all of it.
          const used = async () => {
            const sum = async () => (await tools.send("SystemInfo.getProcessInfo")).processInfo.filter((x) => x.type === "renderer").reduce((n, x) => n + x.cpuTime, 0);
            const t = Date.now(), before = await sum();
            await sleep(1000);
            return (await sum() - before) / ((Date.now() - t) / 1000);
          };
          await sleep(3000);
          const busy = await used();
          await page.press("stop");
          // A browser gives a worker two seconds to end by itself.
          await sleep(3000);
          const after = await used();
          times["processor % of an endless thread"] = Math.round(busy * 100);
          times["processor % after Stop"] = Math.round(after * 100);
          say("processor % of an endless thread");
          say("processor % after Stop");
          results["endless thread"] = `${said ? "output shown" : "no output: " + await page.js("document.getElementById('output').innerText")}, ${after < busy / 3 ? "over" : "goes on"} after Stop`;
        }
      });
    }
    // The program of the opening: its mistake, the repair, the result.
    await visit("", async (page) => {
      await page.until("!document.querySelector('.own').hidden");
      await page.js("document.querySelector('.own').click()");
      await page.until("!!document.querySelector('.fruit-said [data-fix]') && !!document.querySelector('.fruit-said .status:not(.wait)')");
      await page.js("document.querySelector('.fruit-said [data-fix]').click()");
      await page.until("document.querySelector('.fruit-said .status:not(.wait)')?.textContent.startsWith('exit 0')", 10000);
      results["opening repaired"] = await page.js("document.querySelector('.fruit-said').innerText.split('\\n')[0]");
    });
    // The search, a program in Lychee, typed into before it is there.
    await visit("docs/", async (page) => {
      await page.js("document.querySelector('.find').click(); document.querySelector('.search input').value = 'json_decode'");
      await page.until("!!document.querySelector('#hits a')", 20000);
      results["search"] = await page.js("document.querySelectorAll('#hits li').length > 5 && [...document.querySelectorAll('#hits a')].slice(0, 6).some(a => a.hash === '#stdjson') ? 'found' : 'not found'");
      results["search nothing"] = await page.js("(() => { const i = document.querySelector('.search input'); i.value = 'qqqq'; i.dispatchEvent(new Event('input')); return document.querySelector('.found').textContent; })()");
    });
    // All at once: each waits for seconds.
    await Promise.all(Object.keys(FAULTS).map((fault) => visit(`fault-${fault}/play/?example=threads`, async (page) => {
      const r = await page.run("run", 100000);
      times[`fault ${fault}`] = r.ms;
      say(`fault ${fault}`);
      const want = {
        "compiler": /exit 0$/, "worker": /exit 0$/, "loader": /exit 0$/,
        "worker-fails": /exit 0$/, "loader-fails": /exit 0$/, "compiler-fails": /exit 0$/,
        "loader-gone": /cannot start the playground: [^]*exit -1$/,
        "no-threads": /error: a thread cannot run: its worker does not start\n[^]*exit 1$/,
      }[fault];
      if (!want.test(r.text)) problems.push(`fault ${fault}: ${r.text}`);
    })));
    if (program) await visit("play/", async (page) => {
      await page.js(`(() => { const t = document.querySelector('#editor textarea'); t.value = ${JSON.stringify(fs.readFileSync(program, "utf8"))}; t.dispatchEvent(new Event('input', { bubbles: true })); })()`);
      const r = await page.run("run", 100000);
      results.program = r.text;
      times.program = r.ms;
      say("program");
    });
    results.times = times;
    await tools.send("Browser.close").catch(() => {});
  } finally {
    if (child.exitCode === null) child.kill();
    for (const b of burners) b.kill();
    server.close();
    server.closeAllConnections();
  }
  if (jsonFile) fs.writeFileSync(jsonFile, JSON.stringify(results, null, 1));
  const { load: _load, times: _times, ...texts } = results;
  for (const [k, v] of Object.entries(texts)) if (/no end|fatal/.test(v)) problems.push(`${k}: ${v}`);
  if (texts["endless loop"] !== "output shown, running, stopped, Run is on") problems.push(`endless loop: ${texts["endless loop"]}`);
  if (texts["endless thread"] !== "output shown, over after Stop") problems.push(`endless thread: ${texts["endless thread"]}`);
  if (!texts["after Stop"].startsWith("42")) problems.push(`after Stop: ${texts["after Stop"]}`);
  for (const [k, want] of Object.entries({ "repaired": "with tax: 480", "opening repaired": "50", "search": "found", "search nothing": "Nothing in the documentation has “qqqq”." })) if (texts[k] !== want) problems.push(`${k}: ${texts[k]}`);
  // A site from before ran some programs in an interpreter, and said so.
  if (compareFile) {
    const other = JSON.parse(fs.readFileSync(compareFile, "utf8"));
    const plain = (s) => String(s).replace(" · interpreted", "");
    for (const k of Object.keys(texts)) if (k in other && plain(texts[k]) !== plain(other[k])) problems.push(`${k} differs:\n--- this site\n${texts[k]}\n--- the other\n${other[k]}`);
  }
  // The browser may still write to its profile.
  for (let k = 0; k < 20; k++) { try { fs.rmSync(profile, { recursive: true, force: true }); break; } catch { await sleep(300); } }
  console.log(problems.length ? problems.join("\n") : `${Object.keys(texts).length} results as expected in ${path.basename(exe)}`);
  process.exit(problems.length ? 1 : 0);
}

main();
