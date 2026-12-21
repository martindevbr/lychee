import { createServer, IncomingMessage, ServerResponse } from "node:http";

const escapeHtml = (s: string): string =>
  s.replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]!);

let hits = 0;

createServer((req: IncomingMessage, res: ServerResponse) => {
  hits++;
  const url = new URL(req.url ?? "/", "http://localhost");
  if (url.pathname === "/") {
    const name = url.searchParams.get("name") ?? "world";
    res.writeHead(200, { "Content-Type": "text/html" });
    res.end(`<h1>Hello, ${escapeHtml(name)}!</h1>`);
  } else if (url.pathname === "/api/hits") {
    res.writeHead(200, { "Content-Type": "application/json" });
    res.end(JSON.stringify({ hits }));
  } else {
    res.writeHead(404, { "Content-Type": "text/plain" });
    res.end("not found");
  }
}).listen(8080);
