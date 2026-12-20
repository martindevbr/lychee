// The same as parallel.lych: primes below 10 million by trial division, split over threads.
// rustc -C opt-level=3 parallel.rs; parallel [threads]

const LIMIT: i64 = 10_000_000;
const SLICES: i64 = 64;

fn is_prime(n: i64) -> bool {
    if n < 2 {
        return false;
    }
    if n % 2 == 0 {
        return n == 2;
    }
    let mut d = 3;
    while d * d <= n {
        if n % d == 0 {
            return false;
        }
        d += 2;
    }
    true
}

fn work(first: i64, step: i64) -> i64 {
    let mut count = 0;
    let mut s = first;
    while s < SLICES {
        for n in s * LIMIT / SLICES..(s + 1) * LIMIT / SLICES {
            if is_prime(n) {
                count += 1;
            }
        }
        s += step;
    }
    count
}

fn main() {
    let cpus = std::thread::available_parallelism().map(|n| n.get()).unwrap_or(1) as i64;
    let threads: i64 = std::env::args().nth(1).and_then(|a| a.parse().ok()).unwrap_or(cpus);
    let (tx, rx) = std::sync::mpsc::channel();
    for t in 0..threads {
        let tx = tx.clone();
        std::thread::spawn(move || tx.send(work(t, threads)).unwrap());
    }
    let total: i64 = (0..threads).map(|_| rx.recv().unwrap()).sum();
    println!("{}", total);
}
