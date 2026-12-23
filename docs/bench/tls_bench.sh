#!/bin/sh
# HTTPS client measurements on Linux against `openssl s_server` with a test root.
# Build the client first: lychee build --target linux docs/bench/https_get.lych
# Then: sh docs/bench/tls_bench.sh docs/bench/https_get
set -e
# The server is held to X25519, so that both clients do the same key exchange: OpenSSL 3.5 adds
# ML-KEM otherwise.
client=$(realpath "$1")
dir=$(mktemp -d)
cd "$dir"
openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:P-256 -nodes -keyout ca.key -out ca.pem -days 2 -subj /CN=BenchRoot -addext keyUsage=critical,keyCertSign,cRLSign 2>/dev/null
for kind in ec rsa; do
	if [ $kind = ec ]; then opt="ec -pkeyopt ec_paramgen_curve:P-256"; else opt="rsa:2048"; fi
	openssl req -newkey $opt -nodes -keyout $kind.key -out $kind.csr -subj /CN=localhost 2>/dev/null
	printf 'subjectAltName=DNS:localhost\nbasicConstraints=CA:FALSE\n' > ext.txt
	openssl x509 -req -in $kind.csr -CA ca.pem -CAkey ca.key -CAcreateserial -out $kind.pem -days 2 -extfile ext.txt 2>/dev/null
done
head -c 20000000 /dev/urandom > big.bin
echo small > small.txt
export SSL_CERT_FILE="$dir/ca.pem"
for kind in ec rsa; do
	for suite in TLS_CHACHA20_POLY1305_SHA256 TLS_AES_128_GCM_SHA256; do
		openssl s_server -quiet -accept 8443 -cert $kind.pem -key $kind.key -WWW -tls1_3 -groups X25519 -ciphersuites $suite > /dev/null 2>&1 &
		pid=$!
		sleep 0.5
		echo "== $kind key, $suite"
		echo "lychee handshakes:"; "$client" https://localhost:8443/small.txt 200
		echo "python handshakes:"; python3 "$OLDPWD/docs/bench/https_get.py" https://localhost:8443/small.txt 200
		echo "lychee 20 MB:"; "$client" https://localhost:8443/big.bin 1
		echo "python 20 MB:"; python3 "$OLDPWD/docs/bench/https_get.py" https://localhost:8443/big.bin 1
		kill $pid
		wait $pid 2>/dev/null || true
	done
done
rm -rf "$dir"
