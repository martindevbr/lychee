// The same work as words.lych. node words.js
const words = ["alpha", "beta", "gamma", "delta", "epsilon", "zeta", "eta", "theta"];
const counts = new Map();
let total = 0;
for (let i = 0; i < 300000; i++) {
  const line = `${words[i % 8]} ${words[(i * 7) % 8]} ${i % 100} ${words[Math.floor(i / 3) % 8]}`;
  for (const w of line.split(" ")) {
    counts.set(w, (counts.get(w) ?? 0) + 1);
    total += w.toUpperCase().length;
  }
}
console.log(total, counts.size, counts.get("alpha"));
