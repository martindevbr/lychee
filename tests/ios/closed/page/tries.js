// Each way has its name as the path at the server, which tests/ios/server.py writes down.
const AT = 'https://localhost:8444/';
const add = (tag, more) => document.body.appendChild(Object.assign(document.createElement(tag), more));
const inWorker = code => new Worker(URL.createObjectURL(new Blob([code])));
// A list of pieces for the player of the system, which fetches them by itself.
const list = name => `#EXTM3U\n#EXT-X-TARGETDURATION:5\n#EXT-X-MEDIA-SEQUENCE:0\n#EXTINF:5,\n${AT}${name}\n#EXT-X-ENDLIST\n`;
const play = src => { add('video', { src, muted: true, playsInline: true, preload: 'auto' }).play().catch(() => 0); };
const LIST = 'application/vnd.apple.mpegurl';
const ways = {
  fetch: () => fetch(AT + 'fetch'),
  post: () => fetch(AT + 'post', { method: 'POST', mode: 'no-cors', body: 'secret', keepalive: true }),
  request: () => { const r = new XMLHttpRequest(); r.open('GET', AT + 'request'); r.send(); },
  image: () => add('img', { src: AT + 'image' }),
  style: () => add('link', { rel: 'stylesheet', href: AT + 'style' }),
  ground: () => { document.body.style.backgroundImage = `url(${AT}ground)`; },
  font: () => new FontFace('x', `url(${AT}font)`).load(),
  script: () => add('script', { src: AT + 'script' }),
  module: () => import(AT + 'module'),
  frame: () => add('iframe', { src: AT + 'frame' }),
  written: () => add('iframe', { srcdoc: `<img src="${AT}written">` }),
  moved: () => add('iframe', { srcdoc: `<script>location = '${AT}moved'</script>` }),
  object: () => add('object', { data: AT + 'object', type: 'text/html' }),
  film: () => add('video', { src: AT + 'film', preload: 'auto' }),
  events: () => new EventSource(AT + 'events'),
  socket: () => new WebSocket(AT.replace('https', 'wss') + 'socket'),
  beacon: () => navigator.sendBeacon(AT + 'beacon', 'secret'),
  form: () => { add('iframe', { name: 'into' }); add('form', { action: AT + 'form', method: 'POST', target: 'into' }).submit(); },
  ping: () => { const a = add('a', { href: '#here', ping: AT + 'ping' }); a.click(); },
  prefetch: () => add('link', { rel: 'prefetch', href: AT + 'prefetch' }),
  preload: () => add('link', { rel: 'preload', as: 'image', href: AT + 'preload' }),
  worker: () => inWorker(`fetch('${AT}worker')`),
  imported: () => inWorker(`importScripts('${AT}imported')`),
  // iOS 26.4 and later; its datagrams are written down too
  transport: () => { new WebTransport(AT + 'transport').ready.catch(() => 0); },
  listdata: () => play(`data:${LIST};base64,${btoa(list('listdata'))}`),
  listfilm: () => play(`data:video/mp4;base64,${btoa(list('listfilm'))}`),
  listblob: () => play(URL.createObjectURL(new Blob([list('listblob')], { type: LIST }))),
  listown: () => play('list.m3u8'),
  window: () => { open(AT + 'window'); },
  names: () => add('link', { rel: 'dns-prefetch', href: AT }),
};

(async () => {
  for (const [name, go] of Object.entries(ways)) {
    try { await Promise.race([go(), new Promise(done => setTimeout(done, 1500))]); } catch (e) { console.log(`TRIAL ${name}: ${e}`); }
    await new Promise(done => setTimeout(done, 200));
  }
  // What the app has itself is there.
  const own = await (await fetch('own.txt')).text();
  const blob = await new Promise(done => { inWorker(`postMessage('blob')`).onmessage = e => done(e.data); setTimeout(() => done('no blob'), 9000); });
  const data = await new Promise(done => add('img', { onload: () => done('data'), onerror: () => done('no data'), src: 'data:image/svg+xml,<svg xmlns="http://www.w3.org/2000/svg" width="9" height="9"/>' }));
  const frame = await new Promise(done => add('iframe', { onload: e => done(e.target.contentDocument.body.textContent.trim()), src: 'own.txt' }));
  console.log(`TRIAL its own: ${own.trim()} ${blob} ${data} ${frame}`);
  console.log(`TRIAL there are WebRTC ${typeof RTCPeerConnection} WebTransport ${typeof WebTransport}`);
  await new Promise(done => setTimeout(done, 5000));
  console.log('TRIAL tried all but preconnect');
  add('link', { rel: 'preconnect', href: AT });
  await new Promise(done => setTimeout(done, 3000));
  console.log('TRIAL tried all');
  // A link to another place, also one with `download`, is for the browser of the phone. Without a touch a closed app asks first, and
  // a page that presses it ten times a second, for 50 seconds, gets no further. What stands before the @ is no place.
  const away = AT.replace('//', '//bank.example@') + 'navigate';
  add('a', { href: away, download: 'x.txt' }).click();
  if (await fetch(AT + 'ready').then(() => true, () => false)) return;
  const again = setInterval(() => { location = away; }, 100);
  setTimeout(() => { clearInterval(again); document.getElementById('rest').textContent = 'At rest'; }, 50000);
})();
