// The same server as server.lych in Rust, standard library only.
//
//   rustc -C opt-level=3 server.rs
//   server 8080 [threads]
//
// A pool of threads accept on the shared listening socket. Each one serves its connection
// with keep-alive until the client closes it, then accepts the next. The pool has a fixed
// size (128 by default), larger than the number of connections of the load test, so no
// connection waits for a busy thread; this is the plain way to write it without crates.

use std::collections::HashMap;
use std::io::{BufRead, BufReader, Read, Write};
use std::net::{TcpListener, TcpStream};

struct Request {
    method: String,
    path: String,
    query: String,
    headers: HashMap<String, String>,
    body: Vec<u8>,
}

fn handle(req: &Request) -> (u16, &'static str, String) {
    match req.path.as_str() {
        "/" => (200, "text/plain", "hello".to_string()),
        "/json" => (200, "application/json", format!("{{\"method\":\"{}\",\"query\":\"{}\"}}", req.method, req.query)),
        _ => (404, "text/plain", format!("no page {} ({} headers, {} bytes)", req.path, req.headers.len(), req.body.len())),
    }
}

fn serve(stream: TcpStream) -> std::io::Result<()> {
    stream.set_nodelay(true)?;
    let mut out = stream.try_clone()?;
    let mut r = BufReader::new(stream);
    let mut line = String::new();
    loop {
        line.clear();
        if r.read_line(&mut line)? == 0 {
            return Ok(());
        }
        let mut parts = line.split_whitespace();
        let method = parts.next().unwrap_or("").to_string();
        let target = parts.next().unwrap_or("/");
        let (path, query) = match target.find('?') {
            Some(i) => (target[..i].to_string(), target[i + 1..].to_string()),
            None => (target.to_string(), String::new()),
        };
        let mut keep = !line.contains("HTTP/1.0");
        let mut headers = HashMap::new();
        loop {
            let mut h = String::new();
            if r.read_line(&mut h)? == 0 {
                return Ok(());
            }
            let h = h.trim_end();
            if h.is_empty() {
                break;
            }
            if let Some((k, v)) = h.split_once(':') {
                let k = k.trim().to_ascii_lowercase();
                let v = v.trim().to_string();
                if k == "connection" {
                    keep = !v.eq_ignore_ascii_case("close");
                }
                headers.insert(k, v);
            }
        }
        let need: usize = headers.get("content-length").and_then(|v| v.parse().ok()).unwrap_or(0);
        let mut body = vec![0; need];
        r.read_exact(&mut body)?;
        let req = Request { method, path, query, headers, body };
        let (status, ctype, text) = handle(&req);
        let reason = if status == 200 { "OK" } else { "Not Found" };
        let mut resp = format!("HTTP/1.1 {} {}\r\nContent-Type: {}\r\nContent-Length: {}\r\n", status, reason, ctype, text.len());
        if !keep {
            resp.push_str("Connection: close\r\n");
        }
        resp.push_str("\r\n");
        resp.push_str(&text);
        out.write_all(resp.as_bytes())?;
        if !keep {
            return Ok(());
        }
    }
}

fn main() {
    let a: Vec<String> = std::env::args().collect();
    let port = a.get(1).cloned().unwrap_or("8080".into());
    let n: usize = a.get(2).and_then(|x| x.parse().ok()).unwrap_or(128);
    let listener = TcpListener::bind(format!("127.0.0.1:{}", port)).expect("bind");
    let threads: Vec<_> = (0..n)
        .map(|_| {
            let l = listener.try_clone().expect("clone");
            std::thread::spawn(move || loop {
                if let Ok((s, _)) = l.accept() {
                    let _ = serve(s);
                }
            })
        })
        .collect();
    for t in threads {
        let _ = t.join();
    }
}
