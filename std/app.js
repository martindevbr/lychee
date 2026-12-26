    // ---- std/app ----
    // The build puts this part behind std/ui.js in programs that import std/app. std/app_wires.lych has the numbers.

    const app = { to: 0, socket: null };
    // To the function of the program: what happened, and the bytes of a message.
    const heard = (kind, data = new Uint8Array(0)) => {
      if (ended || !app.to) return;
      answer = new Uint8Array(data.length + 1);
      answer[0] = kind;
      answer.set(data, 1);
      again(() => exports.table.get(page.entry)(BigInt(-app.to), BigInt(answer.length), 0n));
    };
    // localStorage holds texts: a letter for each byte.
    const letters = b => { let s = ""; for (let i = 0; i < b.length; i += 8192) s += String.fromCharCode(...b.subarray(i, i + 8192)); return s; };
    const kept = "lychee ";
    // Changes that wait for a connection: they stay when all else is forgotten.
    const waits = "lychee later ";
    // So does this one: without it somebody has deleted the data of the browser (std/app_later.lych).
    const store = "lychee here";
    const forget = but => { for (const k of Object.keys(localStorage)) if (k.startsWith(kept) && k !== but && k !== store && !k.startsWith(waits)) localStorage.removeItem(k); };
    const app_does = {
      1() {
        const s = app.socket = new WebSocket(location.origin.replace(/^http/, "ws") + "/app/wire");
        s.binaryType = "arraybuffer";
        const mine = (kind, data) => { if (app.socket === s) heard(kind, data); };
        s.onopen = () => mine(1);
        s.onmessage = e => mine(2, new Uint8Array(e.data));
        s.onclose = e => mine(3, encoder.encode(e.code));
      },
      2(b) { if (app.socket.readyState === 1) app.socket.send(b); },
      3() { const s = app.socket; app.socket = null; if (s) s.close(); },
      4(b) {
        const at = b.indexOf(0), put = () => { localStorage.setItem(kept + letters(b.subarray(0, at)), letters(b.subarray(at + 1))); return new Uint8Array(1); };
        try { return put(); } catch { try { forget(kept + "me"); return put(); } catch { /* no room, or no storage: then nothing is there without a network */ } }
      },
      5(b) {
        let s = null;
        try { s = localStorage.getItem(kept + letters(b)); } catch { /* no storage */ }
        return s === null ? undefined : Uint8Array.from(s, c => c.charCodeAt(0));
      },
      6() { try { forget(); } catch { /* no storage */ } },
      7() { app_does[3](); location.reload(); },
      8() { try { if (!sessionStorage.lychee) { sessionStorage.lychee = 1; app_does[7](); } } catch { /* no storage */ } },
      9() {
        try { sessionStorage.removeItem("lychee"); } catch { /* no storage */ }
        // The files of the page for a start without a network. An app for a phone has them already, and no manifest.
        if (navigator.serviceWorker && document.querySelector("link[rel=manifest]")) navigator.serviceWorker.register("/app.js").catch(() => {});
      },
      10(b) { try { localStorage.removeItem(kept + letters(b)); } catch { /* no storage */ } },
      11() { try { return encoder.encode(Object.keys(localStorage).filter(k => k.startsWith(waits)).map(k => k.slice(kept.length)).join("\n")); } catch { /* no storage */ } },
      12(b) { document.documentElement.lang = letters(b); },
      // From the start, also while nobody is signed in.
      13(b) {
        app.to = +letters(b);
        const back = () => { if (!document.hidden) heard(4); };
        addEventListener("online", back);
        document.addEventListener("visibilitychange", back);
        // A choice in the menu, or a tap beside it, closes the menu.
        addEventListener("click", e => { const m = document.querySelector(".app-menu[open]"); if (m && !e.target.closest("summary")) m.open = false; });
        // Another page of this browser: somebody else may have signed in there.
        addEventListener("storage", e => { if (e.key === kept + "me") heard(5); });
      },
    };
    js.app = (kind, p, n) => {
      answer = app_does[kind](bytes(p, n).slice()) || new Uint8Array(0);
      return answer.length;
    };

