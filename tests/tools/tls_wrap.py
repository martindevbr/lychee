"""Certificates and client sockets for the tools that test https (Python standard library)."""
import os
import re
import ssl

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
# The context of wrap(), None while the tests run over plain http.
CONTEXT = None


def fixtures(folder):
    """Writes the certificates and keys of tests/tls_server.lych as name.pem files."""
    text = open(os.path.join(ROOT, "tests", "tls_server.lych"), encoding="utf-8").read()
    for name, pem in re.findall(r'const (\w+) = "(-----BEGIN [^"]*)"', text):
        with open(os.path.join(folder, name.lower() + ".pem"), "w", newline="\n") as f:
            f.write(pem + "\n")


def context(folder, **kw):
    c = ssl.create_default_context(cafile=os.path.join(folder, "cert.pem"), **kw)
    c.load_verify_locations(os.path.join(folder, "cert384.pem"))
    c.load_verify_locations(os.path.join(folder, "rsa2048_cert.pem"))
    c.set_alpn_protocols(["http/1.1"])
    return c


def use_tls(folder):
    """From now on wrap() speaks TLS. Returns what to add to the environment of the server."""
    global CONTEXT
    fixtures(folder)
    CONTEXT = context(folder)
    return {"TLS_CERT": os.path.join(folder, "cert.pem"), "TLS_KEY": os.path.join(folder, "key.pem")}


def wrap(sock):
    return CONTEXT.wrap_socket(sock, server_hostname="localhost") if CONTEXT else sock
