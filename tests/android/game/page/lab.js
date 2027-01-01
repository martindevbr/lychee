// What a game needs of the browser view, for tests/android/game/app.lych.
globalThis.lab = {
  // Whether sound runs without a touch, and how late it comes, in milliseconds.
  async sound() {
    const c = new AudioContext({ latencyHint: "interactive" });
    await Promise.race([c.resume(), new Promise(f => setTimeout(f, 3000))]);
    const o = c.createOscillator();
    o.connect(c.destination);
    o.start();
    o.stop(c.currentTime + 0.1);
    return c.state + " " + Math.round((c.baseLatency + (c.outputLatency || 0)) * 1000);
  },
  drawn() {
    const gl = board.getContext("webgl2");
    if (!gl) return "no";
    gl.clearColor(0, 1, 0, 1);
    gl.clear(gl.COLOR_BUFFER_BIT);
    const p = new Uint8Array(4);
    gl.readPixels(0, 0, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, p);
    return String(p);
  },
  async gpu() {
    if (!navigator.gpu) return "no";
    return await navigator.gpu.requestAdapter() ? "yes" : "no adapter";
  },
  // The sound and the live picture, asked for at once by two parts of the page.
  async live() {
    const get = async what => {
      const s = await navigator.mediaDevices.getUserMedia(what);
      return s.getTracks().map(t => { const all = t.kind + " " + t.readyState; t.stop(); return all; }).join();
    };
    return (await Promise.all([get({ audio: true }), get({ video: true })])).join(" + ");
  },
  // Calls lab.at with the place of each finger that comes, and how many there are.
  touch() { look.onclick = () => lab.look(); board.addEventListener("pointerdown", e => lab.at(`${Math.round(e.clientX)} ${Math.round(e.clientY)} ${e.pointerType}`)); },
};
