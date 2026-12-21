// The same as parallel.lych: primes below 10 million by trial division, split over worker
// threads (node:worker_threads). node parallel.js [threads]
const { Worker, isMainThread, parentPort, workerData } = require("node:worker_threads");
const os = require("node:os");

const LIMIT = 10000000;
const SLICES = 64;

function isPrime(n) {
  if (n < 2) return false;
  if (n % 2 === 0) return n === 2;
  for (let d = 3; d * d <= n; d += 2) {
    if (n % d === 0) return false;
  }
  return true;
}

function work(first, step) {
  let count = 0;
  for (let s = first; s < SLICES; s += step) {
    const end = Math.floor(((s + 1) * LIMIT) / SLICES);
    for (let n = Math.floor((s * LIMIT) / SLICES); n < end; n++) {
      if (isPrime(n)) count++;
    }
  }
  return count;
}

if (isMainThread) {
  const threads = process.argv[2] ? parseInt(process.argv[2], 10) : os.availableParallelism();
  let total = 0;
  let done = 0;
  for (let t = 0; t < threads; t++) {
    const w = new Worker(__filename, { workerData: { first: t, step: threads } });
    w.on("message", (count) => {
      total += count;
      if (++done === threads) console.log(total);
    });
  }
} else {
  parentPort.postMessage(work(workerData.first, workerData.step));
}
