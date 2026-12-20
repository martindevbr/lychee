// N sequential GET requests over std::net::TcpStream, with only what the benchmark server
// needs: Content-Length bodies and Connection: close. Rust's standard library has no HTTP
// client, so this is a minimal one written for the measurement.
//   rustc -C opt-level=3 docs/bench/http_get.rs -o target/http_get.exe
//   target/http_get.exe 8099 10000
use std::io::{Read, Write};
use std::net::TcpStream;
use std::time::Instant;

fn main() {
    let a: Vec<String> = std::env::args().collect();
    let port: u16 = a[1].parse().unwrap();
    let n: usize = a[2].parse().unwrap();
    let t = Instant::now();
    let mut conn: Option<TcpStream> = None;
    let mut buf: Vec<u8> = Vec::with_capacity(65536);
    let mut total = 0;
    for _ in 0..n {
        if conn.is_none() {
            let s = TcpStream::connect(("127.0.0.1", port)).unwrap();
            s.set_nodelay(true).unwrap();
            conn = Some(s);
            buf.clear();
        }
        let s = conn.as_mut().unwrap();
        s.write_all(b"GET / HTTP/1.1\r\nHost: 127.0.0.1\r\nUser-Agent: rust\r\nAccept: */*\r\n\r\n").unwrap();
        let mut chunk = [0u8; 65536];
        let head_end = loop {
            if let Some(i) = buf.windows(4).position(|w| w == b"\r\n\r\n") {
                break i + 4;
            }
            let k = s.read(&mut chunk).unwrap();
            assert!(k > 0);
            buf.extend_from_slice(&chunk[..k]);
        };
        let head = String::from_utf8_lossy(&buf[..head_end]).to_lowercase();
        let len: usize = head.split("content-length:").nth(1).unwrap().split("\r\n").next().unwrap().trim().parse().unwrap();
        let close = head.contains("connection: close");
        while buf.len() < head_end + len {
            let k = s.read(&mut chunk).unwrap();
            assert!(k > 0);
            buf.extend_from_slice(&chunk[..k]);
        }
        total += len;
        buf.drain(..head_end + len);
        if close {
            conn = None;
        }
    }
    let ms = t.elapsed().as_secs_f64() * 1000.0;
    println!("{} requests, {} bytes, {:.0} ms, {:.1} us per request", n, total, ms, ms * 1000.0 / n as f64);
}
