// HTTP/1.1 keep-alive load generator, Rust standard library only.
//
//   rustc -C opt-level=3 load.rs
//   load 127.0.0.1:8080 64 10 /
//
// Opens the given number of connections, one thread each, and sends GET requests on each
// one as fast as the server answers them, for the given number of seconds after one second
// of warm-up. Prints requests per second and the median and 99th percentile latency.
// (A version that drove several non-blocking connections per thread was slower on both
// Windows and Linux: a failed read costs a system call.)

use std::io::{Read, Write};
use std::net::TcpStream;
use std::sync::atomic::{AtomicBool, AtomicU64, Ordering};
use std::sync::Arc;
use std::time::{Duration, Instant};

fn find(hay: &[u8], needle: &[u8]) -> Option<usize> {
    hay.windows(needle.len()).position(|w| w == needle)
}

fn content_length(head: &[u8]) -> usize {
    const NAME: &[u8] = b"content-length:";
    let Some(i) = head.windows(NAME.len()).position(|w| w.eq_ignore_ascii_case(NAME)) else { return 0 };
    let mut n = 0;
    for &c in &head[i + NAME.len()..] {
        match c {
            b'0'..=b'9' => n = n * 10 + (c - b'0') as usize,
            b' ' | b'\t' => {}
            _ => break,
        }
    }
    n
}

fn worker(addr: String, path: String, run: Arc<AtomicBool>, count: Arc<AtomicU64>, errors: Arc<AtomicU64>) -> Vec<u32> {
    let req = format!("GET {} HTTP/1.1\r\nHost: {}\r\n\r\n", path, addr);
    let mut lat = Vec::new();
    let mut buf = vec![0u8; 65536];
    'outer: while run.load(Ordering::Relaxed) {
        let mut s = match TcpStream::connect(&addr) {
            Ok(s) => s,
            Err(_) => {
                errors.fetch_add(1, Ordering::Relaxed);
                std::thread::sleep(Duration::from_millis(10));
                continue;
            }
        };
        let _ = s.set_nodelay(true);
        let mut have = 0;
        while run.load(Ordering::Relaxed) {
            let t0 = Instant::now();
            if s.write_all(req.as_bytes()).is_err() {
                errors.fetch_add(1, Ordering::Relaxed);
                continue 'outer;
            }
            // Read one complete response: the head, then Content-Length bytes.
            let total;
            loop {
                if let Some(h) = find(&buf[..have], b"\r\n\r\n") {
                    let n = h + 4 + content_length(&buf[..h]);
                    if have >= n {
                        total = n;
                        break;
                    }
                }
                if have == buf.len() {
                    buf.resize(buf.len() * 2, 0);
                }
                match s.read(&mut buf[have..]) {
                    Ok(0) | Err(_) => {
                        errors.fetch_add(1, Ordering::Relaxed);
                        continue 'outer;
                    }
                    Ok(k) => have += k,
                }
            }
            buf.copy_within(total..have, 0);
            have -= total;
            count.fetch_add(1, Ordering::Relaxed);
            lat.push(t0.elapsed().as_micros() as u32);
        }
    }
    lat
}

fn main() {
    let a: Vec<String> = std::env::args().collect();
    let addr = a.get(1).cloned().unwrap_or("127.0.0.1:8080".into());
    let conns: usize = a.get(2).and_then(|x| x.parse().ok()).unwrap_or(64);
    let secs: u64 = a.get(3).and_then(|x| x.parse().ok()).unwrap_or(10);
    let path = a.get(4).cloned().unwrap_or("/".into());
    let run = Arc::new(AtomicBool::new(true));
    let count = Arc::new(AtomicU64::new(0));
    let errors = Arc::new(AtomicU64::new(0));
    let threads: Vec<_> = (0..conns)
        .map(|_| {
            let (addr, path, run, count, errors) = (addr.clone(), path.clone(), run.clone(), count.clone(), errors.clone());
            std::thread::spawn(move || worker(addr, path, run, count, errors))
        })
        .collect();
    std::thread::sleep(Duration::from_secs(1));
    let c0 = count.load(Ordering::Relaxed);
    let t0 = Instant::now();
    std::thread::sleep(Duration::from_secs(secs));
    let c1 = count.load(Ordering::Relaxed);
    let dt = t0.elapsed().as_secs_f64();
    run.store(false, Ordering::Relaxed);
    let mut lat: Vec<u32> = Vec::new();
    for t in threads {
        lat.extend(t.join().unwrap_or_default());
    }
    lat.sort_unstable();
    let pct = |p: f64| if lat.is_empty() { 0 } else { lat[((lat.len() - 1) as f64 * p) as usize] };
    println!(
        "{} connections, {:.0} requests/s, latency p50 {} us, p99 {} us, errors {}",
        conns,
        (c1 - c0) as f64 / dt,
        pct(0.5),
        pct(0.99),
        errors.load(Ordering::Relaxed)
    );
}
