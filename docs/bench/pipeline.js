// The same work as pipeline.lych, in the usual JavaScript style. node pipeline.js
// The seed product does not fit in a double, so it is taken modulo 2^32 with Math.imul,
// which gives the same value modulo 2^31 as the 64-bit arithmetic of the other versions.

function best(xs, better) {
  let b = xs[0];
  for (const x of xs) {
    if (better(x, b)) b = x;
  }
  return b;
}

const n = 2000000;
const orders = [];
let seed = 7;
for (let i = 0; i < n; i++) {
  seed = (Math.imul(seed, 1103515245) + 12345) & 0x7fffffff;
  orders.push({ id: i, price: seed % 1000, qty: Math.floor(seed / 1000) % 10 });
}
const limit = 500;
const big = orders.filter((o) => o.price > limit);
const totals = big.map((o) => o.price * o.qty);
const total = totals.reduce((acc, t) => acc + t, 0);
big.sort((x, y) => x.price - y.price);
const top = best(big, (x, y) => x.qty * x.price > y.qty * y.price);
const p = { a: big.length, b: total };
console.log(p.a, p.b, big[0].price, big[big.length - 1].price, top.id);
