use std::io::{BufRead, BufReader, Write};
use std::net::{TcpListener, TcpStream};

fn escape(s: &str) -> String {
    s.replace('&', "&amp;").replace('<', "&lt;").replace('>', "&gt;").replace('"', "&quot;")
}

fn query_get(query: &str, key: &str) -> Option<String> {
    query.split('&').find_map(|pair| {
        let (k, v) = pair.split_once('=')?;
        if k == key { Some(v.replace('+', " ")) } else { None }
    })
}

fn send(stream: &mut TcpStream, status: &str, content_type: &str, body: &str) -> std::io::Result<()> {
    write!(
        stream,
        "HTTP/1.1 {}\r\nContent-Type: {}\r\nContent-Length: {}\r\nConnection: close\r\n\r\n{}",
        status,
        content_type,
        body.len(),
        body
    )
}

fn main() -> std::io::Result<()> {
    let listener = TcpListener::bind("0.0.0.0:8080")?;
    let mut hits: u64 = 0;
    for stream in listener.incoming() {
        let mut stream = match stream {
            Ok(s) => s,
            Err(_) => continue,
        };
        let mut line = String::new();
        if BufReader::new(&stream).read_line(&mut line).is_err() {
            continue;
        }
        let target = line.split(' ').nth(1).unwrap_or("/");
        let (path, query) = target.split_once('?').unwrap_or((target, ""));
        hits += 1;
        let _ = match path {
            "/" => {
                let name = query_get(query, "name").unwrap_or_else(|| "world".to_string());
                send(&mut stream, "200 OK", "text/html", &format!("<h1>Hello, {}!</h1>", escape(&name)))
            }
            "/api/hits" => send(&mut stream, "200 OK", "application/json", &format!("{{\"hits\":{}}}", hits)),
            _ => send(&mut stream, "404 Not Found", "text/plain", "not found"),
        };
    }
    Ok(())
}
