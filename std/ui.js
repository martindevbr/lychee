    // ---- std/ui ----
    // The build puts this part into the loader of programs that import std/ui. std/ui_draw.lych says what the
    // letters mean.

    const page = { entry: 0, event: null, busy: false, answer: "", bodies: [], raw: new Map(), nodes: new Map(), work: new Map(), late: [], fresh: [], apart: [], selects: new Set() };
    let policy;
    const safe = (text, kind) => {
      if (globalThis.trustedTypes && !policy) policy = trustedTypes.createPolicy("lychee", { createHTML: s => s, createScriptURL: s => s });
      return policy ? policy[kind](text) : text;
    };
    const parsed = html => { const t = document.createElement("template"); t.innerHTML = safe(html, "createHTML"); return t.content; };

    // The elements of a shape and the ways to its parts. Each mark has the number of its part, so a value goes to
    // its own place or, when the browser has dropped or doubled a mark, nowhere.
    function shape(html) {
      const body = parsed(html), spots = [];
      let left = html.split("\x01").length - 1;
      const mark = (to, text) => {
        const [, k, name] = /^\x01(\d+):?(.*)/.exec(text);
        left = spots[k] ? NaN : left - 1;
        spots[k] = { to, name };
      };
      (function walk(node, way) {
        node.childNodes.forEach((c, k) => {
          const to = [...way, k], names = c.nodeType === 1 && c.getAttribute("ly");
          if (c.nodeType === 8) mark(to, c.data);
          if (names) { c.removeAttribute("ly"); for (const name of names.split(" ")) mark(to, name); }
          walk(c, to);
        });
      })(body, []);
      if (left !== 0) throw new Error("html: the browser reads this text in another way than it is written: " + html);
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
      const at = spot(up, part, next);
      // What comes into the document comes whole, when it has all its parts.
      if (at.isConnected) page.apart.push(() => at.before(body)); else at.before(body);
    }
    const join = () => { for (const run of page.apart.splice(0)) run(); };

    // An address that would run code is not put into the page. std/ui.lych has the same rules for html_text.
    function address(n, name, v) {
      const loads = /^(src|srcset|poster)$/.test(name) && !/^(iframe|frame|embed)$/.test(n.localName);
      // A file that the link gives away, of a type that is no page if somebody opens it all the same.
      const gives = name === "href" && n.localName === "a" && n.hasAttribute("download");
      const parts = name === "srcset" ? v.split(",") : name === "values" ? v.split(";") : [v];
      return parts.some(s => {
        const scheme = /^[^:/?#]*:/.exec(s);
        return scheme && !/^(https?|mailto|tel):$/i.test(scheme[0].replace(/[\0- ]/g, "")) && !(loads && /^[\0- ]*(data:image\/|blob:)/.test(s)) && !(gives && /^data:(text\/(plain|csv)|application\/(json|octet-stream))[;,]/.test(s));
      }) ? "#blocked" : v;
    }

    const field = n => /^(INPUT|TEXTAREA|SELECT)$/.test(n.nodeName);
    function show(n) {
      if (n.lyNumber) return showNumber(n);
      const v = n.lyValue ?? "";
      if (n.value !== v || n.selectedIndex < 0) n.value = v;
    }
    function set(p, v) {
      const n = p.node, number = /^\+[+.v]/.test(p.name);
      if (number) v = numbered(n, p.name, v);
      if (!p.name) { if (p.text) p.text.data = v; else n.before(p.text = new Text(v)); }
      // Last, when a <select> has its options; and only a new value, which moves the cursor.
      else if (/^\W*value$/.test(p.name) && field(n)) {
        n.lyValue = v;
        if (n.nodeName === "SELECT") page.selects.add(n);
        page.late.push(() => show(n));
      }
      else if (p.name === "+checked") page.late.push(() => { n.checked = n.value === v; });
      else if (p.name === "style") n.style.cssText = v;
      else if (!number) {
        if (/^(href|action|formaction|src|srcset|poster|data|values|to|from|by)$/i.test(p.name)) v = address(n, p.name.toLowerCase(), v);
        n.setAttribute(p.name, /^(embed|object)$/.test(n.localName) ? safe(v, "createScriptURL") : v);
      }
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
          case "R": {
            // Often the same, such as an icon in each line.
            const id = num(), html = f[k++];
            if (page.raw.size > 99) page.raw.clear();
            if (!page.raw.has(html)) page.raw.set(html, parsed(html));
            add(id, document.importNode(page.raw.get(html), true), [], num(), num(), num());
            break;
          }
          case "M": { join(); const n = page.nodes.get(num()), at = spot(num(), num(), num()); each(n, e => at.before(e)); break; }
          case "D": { const id = num(); each(page.nodes.get(id), e => e.remove()); page.nodes.delete(id); break; }
          case "G": page.nodes.delete(num()); break;
          case "V": set(part(), f[k++]); break;
          case "F": flag(part(), f[k++] === "1"); break;
          case "X": clear(part()); break;
          case "E": listen(f[k], f[k + 1]); k += 2; break;
        }
      }
      join();
      for (const run of page.late.splice(0)) run();
      // The options of a <select> may have come, gone or changed after its value.
      for (const n of page.selects) {
        if (!n.isConnected || n.lyValue === undefined) page.selects.delete(n);
        else show(n);
      }
      for (const node of page.fresh.splice(0)) each(node, n => {
        const el = n.nodeType === 1 && (n.matches("[autofocus]") ? n : n.querySelector("[autofocus]"));
        if (el) el.focus();
      });
    }

    // What a handler gets: the value of a field, "true" or "" of a box, the fields of a form, the name of a key.
    function told(e, n) {
      if (e.type === "submit") {
        const d = new FormData(n, e.submitter);
        // A number goes as the program writes it, not as somebody typed it.
        const next = {};
        for (const f of n.elements) if (f.lyNumber && f.value.trim() && !f.disabled) {
          // Several fields may have the same name, and stand here in the order of the page.
          const all = d.getAll(f.name), at = all.indexOf(f.value, next[f.name]);
          if (at < 0) continue;
          all[at] = check(f) ?? "0";
          next[f.name] = at + 1;
          d.delete(f.name);
          for (const v of all) d.append(f.name, v);
        }
        return new URLSearchParams(d).toString();
      }
      if (e.type.startsWith("key")) return (e.ctrlKey ? "Ctrl+" : "") + (e.altKey ? "Alt+" : "") + (e.metaKey ? "Meta+" : "") + (e.shiftKey && e.key.length > 1 ? "Shift+" : "") + e.key;
      if (e.type === "toggle") return n.open ? "true" : "";
      if (e.type === "input" || e.type === "change") n = e.target;
      if (n.type === "checkbox") return n.checked ? "true" : "";
      if (n.lyNumber) return check(n) ?? "0";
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
        // Also in a form with `novalidate`.
        if (e.type === "submit" && !e.submitter?.formNoValidate && [...n.elements].some(f => f.lyNumber && check(f) === null)) return void n.reportValidity();
        page.event = e;
        fire(+id * 1024 + +k, told(e, n));
        page.event = null;
        // The view decides: what was typed and not taken goes away.
        const t = e.target;
        if (e.type === "input" || e.type === "change") {
          if (t.lyValue !== undefined) show(t);
          if (t.lyChecked !== undefined && t.checked !== t.lyChecked) t.checked = t.lyChecked;
        }
      };
      p.on = run;
      p.node.addEventListener(p.name.slice(2), run);
    }

    // Calls __ui_event.
    function fire(id, v) {
      if (ended) return;
      const n = keep(v);
      again(() => exports.table.get(page.entry)(BigInt(id), BigInt(n), 0n));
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
        stays();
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
        stays();
      },
      // The parts of a JSON text for __short_dyn_decode of std/ui_short.lych. Numbers stay as they are written.
      json([, text]) {
        try {
          JSON.parse(text);
          const out = [""];
          let deep = 0;
          for (const [t] of text.matchAll(/"[^"\\]*(?:\\.[^"\\]*)*"|[[\]{}]|[^\s,:[\]{}"]+/g)) {
            if (/^[[{]/.test(t) && ++deep > 500) throw new Error("nested too deeply");
            if (/^[\]}]/.test(t)) deep--;
            out.push(t[0] === '"' ? "3" + (t.includes("\\") ? JSON.parse(t) : t.slice(1, -1))
              : { "[": 4, "{": 5, "]": 6, "}": 6, true: "1true", false: "1false", null: "0null" }[t] ?? "2" + t.replace(/\.0+$/, ""));
          }
          const all = out.join("");
          let code = 0;
          while (all.includes(String.fromCharCode(code))) code++;
          if (code > 31 || /\p{Cs}/u.test(all)) throw new Error("a text with codes that are none");
          out.push("");
          return out.join(String.fromCharCode(code));
        } catch (e) { return "!" + e.message; }
      },
      answer([, text]) { page.answer = text; },
      valid([, place]) { return typeof fit !== "function" || fit(place) ? "1" : ""; },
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

