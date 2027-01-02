// Each way has its name as the path of the address. `closed-trial://way/NAME` from outside chooses one, so that nobody touches the page.
const AT = 'https://example.com/';
const say = text => console.log('TRIAL ' + text);
const add = (tag, more) => document.body.appendChild(Object.assign(document.createElement(tag), more));
const ways = {
  link: (name = 'link') => add('a', { href: AT + name }).click(),
  blank: () => add('a', { href: AT + 'blank', target: '_blank' }).click(),
  window: () => { open(AT + 'window'); },
  location: () => { location = AT + 'location'; },
  replace: () => { location.replace(AT + 'replace'); },
  refresh: () => document.head.appendChild(Object.assign(document.createElement('meta'), { httpEquiv: 'refresh', content: `0;url=${AT}refresh` })),
  form: () => add('form', { action: AT + 'form' }).submit(),
  download: () => add('a', { href: AT + 'download', download: 'x.txt' }).click(),
  frame: () => add('iframe', { src: AT + 'frame' }),
  moved: () => add('iframe', { srcdoc: `<script>top.location = '${AT}moved'</script>` }),
  mail: () => { location = 'mailto:a@example.com?subject=mail'; },
  mailframe: () => add('iframe', { src: 'mailto:a@example.com?subject=mailframe' }),
  call: () => { location = 'tel:+15550100'; },
  intent: () => { location = `intent://example.com/intent#Intent;scheme=https;action=android.intent.action.VIEW;S.browser_fallback_url=${encodeURIComponent(AT + 'fallback')};end`; },
  market: () => { location = 'market://details?id=example'; },
  other: () => { location = 'lychee-nobody://example'; },
  worker: () => navigator.serviceWorker.register('worker.js').then(() => say('worker there'), e => say('worker refused')),
  again: () => { setInterval(() => ways.link('again?' + Date.now()), 100); },
  named: () => { setInterval(() => { location = 'https://bank.com@example.com/named?secret'; }, 100); },
};

// How long the view itself counts a touch.
function measure() {
  const from = performance.now();
  const turn = setInterval(() => {
    if (navigator.userActivation.isActive) return;
    clearInterval(turn);
    say(`a touch counted ${Math.round((performance.now() - from) / 100) / 10} s`);
  }, 50);
}

addEventListener('hashchange', () => {
  const name = location.hash.replace('#/way/', '');
  if (ways[name]) { ways[name](); say('tried ' + name); }
});
say('begins');
