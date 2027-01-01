
    // ---- std/phone ----
    // The build puts this part behind std/ui.js for programs that use std/phone. What the browser view has itself is
    // taken from there; for the rest an app asks its shell with prompt(), which answers at once.

    {
      const agent = globalThis.navigator?.userAgent ?? "", own = agent.match(/\/LycheePhone[^/\s]*/)?.[0];
      const order = (...f) => own ? prompt("lychee:phone", f.map(encodeURIComponent).join(";")) ?? "" : "";
      const where = p => [p.coords.latitude, p.coords.longitude, p.coords.accuracy].join(";");
      const lost = e => ["", "it is not allowed", "the phone does not know where it is", "there was no answer in time"][e.code] || e.message;
      const visible = () => document.visibilityState === "visible";
      const quiet = async run => { try { await run(); } catch {} };
      let light = false, lock;
      // The browser lets the screen go dark again after each change to another page.
      const keep = () => quiet(async () => { if (light && visible()) lock = await navigator.wakeLock.request("screen"); if (!light) await lock?.release(); });
      const file = (name, type, data) => new File([Uint8Array.from(atob(data), c => c.charCodeAt(0))], name, { type });
      const phone = (globalThis.lychee ??= {}).phone = {
        order,
        can: what => own ? /^(share|buzz|awake)$/.test(what) || own.split("-").includes(what)
          : what === "share" ? !!navigator.share : what === "buzz" ? !!navigator.vibrate : what === "awake" ? !!navigator.wakeLock : what === "place" && !!navigator.geolocation,
        share: (title, text) => own ? order("share", title, text) : void quiet(() => navigator.share({ title, text })),
        file: (name, kind, data) => own ? order("file", name, kind, data) : void quiet(() => navigator.share({ files: [file(name, kind, data)] })),
        awake(on) {
          if (own) return order("awake", on);
          document.onvisibilitychange = keep;
          light = on === "1";
          keep();
        },
        buzz: kind => own ? order("buzz", kind) : void navigator.vibrate?.({ light: 10, heavy: 40, yes: [15, 60, 15], no: [40, 60, 40] }[kind] ?? 10),
        place: wait => new Promise((yes, no) => navigator.geolocation.getCurrentPosition(p => yes(where(p)), e => no(new Error(lost(e))), { enableHighAccuracy: true, timeout: +wait })),
        follow: name => navigator.geolocation.watchPosition(p => phone[name](where(p)), e => phone[name](lost(e)), { enableHighAccuracy: true }),
        unfollow: id => navigator.geolocation.clearWatch(+id),
        behind: ms => order("background", ms),
        front: () => document.addEventListener("visibilitychange", () => phone.shown(visible() ? "1" : "")),
      };
    }
