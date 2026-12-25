    // ---- std/ui ----
    // The build puts this part into the loader of programs that import std/ui. std/ui_draw.lych says what the
    // letters mean.

    const page = { entry: 0, event: null, busy: false, answer: "", bodies: [], nodes: new Map(), work: new Map(), late: [], fresh: [], selects: new Set() };
    let policy;
    const safe = html => {
      if (globalThis.trustedTypes && !policy) policy = trustedTypes.createPolicy("lychee", { createHTML: s => s });
      return policy ? policy.createHTML(html) : html;
    };
    const parsed = html => { const t = document.createElement("template"); t.innerHTML = safe(html); return t.content; };

    // The elements of a shape and the ways to its parts.
    function shape(html) {
      const body = parsed(html), spots = [];
      (function walk(node, way) {
        node.childNodes.forEach((c, k) => {
          const to = [...way, k], names = c.nodeType === 1 && c.getAttribute("ly");
          if (c.nodeType === 8) spots.push({ to });
          if (names) { c.removeAttribute("ly"); for (const name of names.split(" ")) spots.push({ to, name }); }
          walk(c, to);
        });
      })(body, []);
      return { body, spots, focus: html.includes(" autofocus") };
    }

    // Every element of a node: what its parts show stands between the first and the last.
    function each({ first, last }, f) {
      for (let n = first; n;) { const then = n === last ? null : n.nextSibling; f(n); n = then; }
    }
    const spot = (up, part, next) => next ? page.nodes.get(next).first : page.nodes.get(up).parts[part].node;
    function add(id, body, spots, up, part, next) {
      const parts = spots.map(s => ({ name: s.name, node: s.to.reduce((n, k) => n.childNodes[k], body) }));
      // What a part shows stands before its comment, so a node cannot begin with one.
      if (!body.firstChild || body.firstChild.nodeType === 8) body.prepend("");
      page.nodes.set(id, { first: body.firstChild, last: body.lastChild, parts });
      spot(up, part, next).before(body);
    }

    const field = n => /^(INPUT|TEXTAREA|SELECT)$/.test(n.nodeName);
    function set(p, v) {
      const n = p.node;
      if (!p.name) { if (p.text) p.text.data = v; else n.before(p.text = new Text(v)); }
      // Last, when a <select> has its options; and only a new value, which moves the cursor.
      else if (p.name === "value" && field(n)) { n.lyValue = v; if (n.nodeName === "SELECT") page.selects.add(n); page.late.push(() => { if (n.value !== v) n.value = v; }); }
      else if (p.name === "style") n.style.cssText = v;
      else n.setAttribute(p.name, v);
    }
    function flag(p, on) {
      if (p.name === "checked") p.node.lyChecked = on;
      if (/^(checked|selected|indeterminate|muted)$/.test(p.name)) page.late.push(() => { p.node[p.name] = on; });
      else p.node.toggleAttribute(p.name, on);
    }
    function clear(p) {
      if (!p.name) { if (p.text) p.text.remove(); p.text = null; }
      else if (p.name === "value" && field(p.node)) { set(p, ""); p.node.lyValue = undefined; }
      else if (p.name === "style") p.node.style.cssText = "";
      else if (!p.name.startsWith("on")) p.node.removeAttribute(p.name);
    }

    function patch(f) {
      let k = 1;
      const num = () => +f[k++], part = () => page.nodes.get(num()).parts[num()];
      while (k < f.length) {
        switch (f[k++]) {
          case "T": page.bodies[num()] = shape(f[k++]); break;
          case "N": {
            const id = num(), s = page.bodies[num()];
            add(id, document.importNode(s.body, true), s.spots, num(), num(), num());
            if (s.focus) page.fresh.push(page.nodes.get(id));
            break;
          }
          case "R": add(num(), document.importNode(parsed(f[k++]), true), [], num(), num(), num()); break;
          case "M": { const n = page.nodes.get(num()), at = spot(num(), num(), num()); each(n, e => at.before(e)); break; }
          case "D": { const id = num(); each(page.nodes.get(id), e => e.remove()); page.nodes.delete(id); break; }
          case "G": page.nodes.delete(num()); break;
          case "V": set(part(), f[k++]); break;
          case "F": flag(part(), f[k++] === "1"); break;
          case "X": clear(part()); break;
          case "E": listen(f[k], f[k + 1]); k += 2; break;
        }
      }
      for (const run of page.late.splice(0)) run();
      // The options of a <select> may have come, gone or changed after its value.
      for (const n of page.selects) {
        if (!n.isConnected || n.lyValue === undefined) page.selects.delete(n);
        else if (n.value !== n.lyValue) n.value = n.lyValue;
      }
      for (const node of page.fresh.splice(0)) each(node, n => {
        const el = n.nodeType === 1 && (n.matches("[autofocus]") ? n : n.querySelector("[autofocus]"));
        if (el) el.focus();
      });
    }

    // What a handler gets: the value of a field, "true" or "" of a box, the fields of a form, the name of a key.
    function told(e, n) {
      if (e.type === "submit") return new URLSearchParams(new FormData(n, e.submitter)).toString();
      if (e.type.startsWith("key")) return (e.ctrlKey ? "Ctrl+" : "") + (e.altKey ? "Alt+" : "") + (e.metaKey ? "Meta+" : "") + (e.shiftKey && e.key.length > 1 ? "Shift+" : "") + e.key;
      if (e.type === "toggle") return n.open ? "true" : "";
      if (e.type === "input" || e.type === "change") n = e.target;
      if (n.type === "checkbox") return n.checked ? "true" : "";
      return field(n) || n.nodeName === "BUTTON" ? n.value : "";
    }
    function listen(id, k) {
      const p = page.nodes.get(+id).parts[k];
      if (p.on) return;
      const run = e => {
        // The page changes, and the browser reports what follows from it, such as the loss of the focus.
        if (page.busy) return queueMicrotask(() => run(e));
        const n = p.node;
        if (e.isComposing && e.type.startsWith("key")) return;
        if (e.type === "submit" || (e.type === "click" && n.nodeName === "A" && !e.ctrlKey && !e.metaKey)) e.preventDefault();
        page.event = e;
        fire(+id * 1024 + +k, told(e, n));
        page.event = null;
        // The view decides: what was typed and not taken goes away.
        const t = e.target;
        if (e.type === "input" || e.type === "change") {
          if (t.lyValue !== undefined && t.value !== t.lyValue) t.value = t.lyValue;
          if (t.lyChecked !== undefined && t.checked !== t.lyChecked) t.checked = t.lyChecked;
        }
      };
      p.on = run;
      p.node.addEventListener(p.name.slice(2), run);
    }

    // Calls __ui_event.
    function fire(id, v) {
      if (ended) return;
      const n = keep(v), f = () => exports.table.get(page.entry)(BigInt(id), BigInt(n), 0n);
      const code = crew ? crew.called(unit, f) : enter(f);
      if (code !== undefined) own.finish(code);
    }

    // `a.b.c` of the page: the object and the name in it. With `make`, objects on the way are made.
    function named(name, make) {
      const way = name.split("."), last = way.pop();
      let at = globalThis;
      for (const w of way) at = at[w] ?? (make ? at[w] = {} : undefined);
      return [at, last];
    }
    const call = ([name, ...args]) => {
      const [at, last] = named(name), found = at === undefined || at === null ? undefined : at[last];
      if (typeof found === "function") return at[last](...args);
      if (found === undefined || args.length) throw new Error("the page has no " + (args.length ? "function " : "") + name);
      return found;
    };
    const plain = v => v === undefined || v === null ? "" : typeof v === "object" ? JSON.stringify(v) : String(v);

    // A piece of work with an answer later: done(status, text) ends it.
    async function work(id, run) {
      const stop = new AbortController(), say = (status, text) => { if (page.work.has(id)) fire(-id, status + "\0" + text); };
      page.work.set(id, () => stop.abort());
      let last;
      try { last = await run(stop.signal, text => say(-1, text)); } catch (e) { last = [0, String(e && e.message || e)]; }
      say(...last);
      page.work.delete(id);
    }

    const orders = {
      patch(f) { page.busy = true; try { patch(f); } finally { page.busy = false; } },
      mount([, id, place]) {
        const el = document.querySelector(place), node = new Comment("");
        if (!el) throw new Error("mount: no element matches " + place);
        el.replaceChildren(new Text(""), node);
        page.nodes.set(+id, { first: el.firstChild, last: node, parts: [{ node }] });
        callbacks++;
        if (crew) crew.events();
      },
      request([, id, method, url, body, stream, headers]) {
        work(+id, async (signal, piece) => {
          const r = await fetch(url, { method, signal, headers: JSON.parse(headers), body: body || undefined });
          if (!stream || !r.ok) return [r.status, await r.text()];
          const from = r.body.getReader(), text = new TextDecoder();
          for (let p; !(p = await from.read()).done;) piece(text.decode(p.value, { stream: true }));
          return [r.status, ""];
        });
      },
      ask([, id, ...f]) { work(+id, async () => [200, plain(await call(f))]); },
      timer([, id, ms, again]) {
        const t = again ? setInterval(() => fire(-id, ""), +ms) : setTimeout(() => { page.work.delete(+id); fire(-id, ""); }, +ms);
        page.work.set(+id, () => { clearInterval(t); clearTimeout(t); });
      },
      stop([, id]) { const end = page.work.get(+id); page.work.delete(+id); if (end) end(); },
      call: ([, ...f]) => call(f),
      give([, id, name]) {
        const [at, last] = named(name, true);
        at[last] = v => { page.answer = ""; fire(-id, plain(v)); return page.answer; };
        callbacks++;
      },
      answer([, text]) { page.answer = text; },
      prevent() { if (page.event) page.event.preventDefault(); },
      place() {
        if (!page.watch) globalThis.addEventListener("hashchange", page.watch = () => fire(0, ""));
        return location.hash.slice(1);
      },
      go([, place]) { location.hash = place; },
    };
    js.ui = (p, n, entry) => {
      page.entry = entry;
      const f = decoder.decode(bytes(p, n)).split("\0");
      f.pop();
      return keep(orders[f[0]](f));
    };

