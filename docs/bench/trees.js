// The same work as trees.lych. A leaf is null. node trees.js
function makeTree(d) {
  if (d === 0) return null;
  return { left: makeTree(d - 1), right: makeTree(d - 1) };
}

function count(t) {
  if (t === null) return 1;
  return 1 + count(t.left) + count(t.right);
}

let total = 0;
for (let i = 0; i < 40; i++) {
  const t = makeTree(16);
  total += count(t);
}
console.log(total);
