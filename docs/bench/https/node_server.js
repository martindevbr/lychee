// node node_server.js PORT CERT KEY: the same answers as /bench of tests/tools/tls_server.lych,
// with Node's https module (OpenSSL), one process per processor as with http_serve.
const cluster = require("cluster"), fs = require("fs"), https = require("https"), os = require("os");
const [port, cert, key] = process.argv.slice(2);
if (cluster.isPrimary) {
	for (let i = 0; i < os.cpus().length; i++) cluster.fork();
} else {
	const options = { cert: fs.readFileSync(cert), key: fs.readFileSync(key), minVersion: "TLSv1.3", ciphers: "TLS_AES_128_GCM_SHA256" };
	https.createServer(options, (req, res) => {
		res.writeHead(200, { "Content-Type": "text/plain", "Content-Length": 5 });
		res.end("hello");
	}).listen(+port, "127.0.0.1");
}
