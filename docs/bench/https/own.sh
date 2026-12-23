#!/bin/sh
# A new HTTPS connection for each request with Lychee on both sides, on Linux: the client
# fresh.lych against the server tests/tools/tls_server.lych (TLS 1.3, X25519, a P-256 key,
# a chain of two certificates that the client checks in full each time). Nothing is remembered
# between connections. tls_bench.sh has the same client against `openssl s_server`.
#
#   sh docs/bench/https/own.sh target/release/lychee [rounds]
set -e
export LYCHEE_HOST=127.0.0.1
lychee=$(realpath "$1") root=$(cd "$(dirname "$0")/../../.." && pwd) rounds=${2:-7}
dir=$(mktemp -d)
"$lychee" build "$root/docs/bench/https/fresh.lych" -o "$dir/fresh" > /dev/null
"$lychee" build "$root/tests/tools/tls_server.lych" -o "$dir/server" > /dev/null
cd "$dir"
openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:P-256 -nodes -keyout ca.key -out ca.pem -days 2 -subj /CN=BenchRoot -addext keyUsage=critical,keyCertSign,cRLSign 2> /dev/null
openssl req -newkey ec -pkeyopt ec_paramgen_curve:P-256 -nodes -keyout ec.key -out ec.csr -subj /CN=localhost 2> /dev/null
printf 'subjectAltName=DNS:localhost\nbasicConstraints=CA:FALSE\n' > ext.txt
openssl x509 -req -in ec.csr -CA ca.pem -CAkey ca.key -CAcreateserial -out ec.pem -days 2 -extfile ext.txt 2> /dev/null
export SSL_CERT_FILE="$dir/ca.pem"
./server 18444 0 ec.pem ec.key > log 2>&1 &
pid=$!
trap 'kill $pid; rm -rf "$dir"' EXIT
sleep 1
# The kernel counts the connections opened, so that a kept one cannot pass for a new one.
opened() { awk '/^Tcp:/ && $6 ~ /^[0-9]+$/ {print $6}' /proc/net/snmp; }
before=$(opened)
for i in $(seq "$rounds"); do ./fresh https://localhost:18444/bench 1000; done
echo "$(($(opened) - before)) connections opened for $((rounds * 1001)) requests"
