// The same work as numbers.lych. node numbers.js
function fib(n) {
  if (n < 2) return n;
  return fib(n - 1) + fib(n - 2);
}

console.log(fib(38));
const xs = new Array(5000000).fill(0);
for (let i = 0; i < xs.length; i++) xs[i] = (i * 7) % 1000;
let total = 0;
for (let r = 0; r < 20; r++) {
  for (const x of xs) total += x;
}
console.log(total);
