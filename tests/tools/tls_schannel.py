"""A handshake of SChannel, the TLS of Windows, that leaves X25519 out, for tls_check.py.

Windows Server 2022 and 2025 offer P-384 and P-256 only. A program can ask the same of any
Windows for its own connections (TLS_PARAMETERS of SCH_CREDENTIALS), so no setting of the system
is touched. The certificate is not looked at: this is about the key exchange.
"""
import ctypes as C
import socket
import struct


class Text(C.Structure):
    _fields_ = [("size", C.c_ushort), ("room", C.c_ushort), ("text", C.c_wchar_p)]


class Crypto(C.Structure):
    _fields_ = [("usage", C.c_int), ("name", Text), ("modes", C.c_ulong), ("mode", C.c_void_p), ("least", C.c_ulong), ("most", C.c_ulong)]


class Parameters(C.Structure):
    _fields_ = [("alpns", C.c_ulong), ("alpn", C.c_void_p), ("protocols", C.c_ulong), ("count", C.c_ulong), ("crypto", C.POINTER(Crypto)), ("flags", C.c_ulong)]


class Credentials(C.Structure):
    _fields_ = [("version", C.c_ulong), ("format", C.c_ulong), ("certs", C.c_ulong), ("cert", C.c_void_p), ("root", C.c_void_p), ("mappers", C.c_ulong), ("mapper", C.c_void_p), ("life", C.c_ulong), ("flags", C.c_ulong), ("count", C.c_ulong), ("tls", C.POINTER(Parameters))]


class Buffer(C.Structure):
    _fields_ = [("size", C.c_ulong), ("kind", C.c_ulong), ("data", C.c_void_p)]


class Buffers(C.Structure):
    _fields_ = [("version", C.c_ulong), ("count", C.c_ulong), ("list", C.POINTER(Buffer))]


def offer(record):
    """supported_groups and the groups with a key, of a ClientHello in one record."""
    at = 43 + 1 + record[43]
    at += 2 + struct.unpack(">H", record[at:at + 2])[0]
    at += 1 + record[at] + 2
    groups, keys = [], []
    while at + 4 <= len(record):
        kind, n = struct.unpack(">HH", record[at:at + 4])
        body = record[at + 4:at + 4 + n]
        at += 4 + n
        if kind == 10:
            groups = list(struct.unpack(">%dH" % (n // 2 - 1), body[2:]))
        while kind == 51 and len(body) > 2:
            group, m = struct.unpack(">HH", body[2:6])
            keys.append(group)
            body = body[4 + m:]
    return groups, keys


def handshake(port):
    """(groups, keys, result): result is "done", or the reason why not."""
    sspi = C.windll.secur32
    name = "curve25519"
    without = Crypto(0, Text(len(name) * 2, len(name) * 2 + 2, name), 0, None, 0, 0)
    tls = Parameters(0, None, 0, 1, C.pointer(without), 0)
    # Version 5; no default certificate, no check of the server's, strong ciphers only.
    cred = Credentials(5, 0, 0, None, None, 0, None, 0, 8 | 16 | 0x400000, 1, C.pointer(tls))
    handle, context, when, attr = (C.c_void_p * 2)(), (C.c_void_p * 2)(), C.c_longlong(), C.c_ulong()
    r = sspi.AcquireCredentialsHandleW(None, "Microsoft Unified Security Protocol Provider", 2, None, C.byref(cred), None, None, handle, C.byref(when)) & 0xFFFFFFFF
    if r:
        return [], [], "no credentials: %#x" % r
    data, groups, keys, first = b"", [], [], True
    with socket.create_connection(("127.0.0.1", port), 10) as s:
        while True:
            out = Buffer(0, 2, None)
            outs = Buffers(0, 1, C.pointer(out))
            raw = C.create_string_buffer(data, len(data) or 1)
            into = (Buffer * 2)(Buffer(len(data), 2, C.cast(raw, C.c_void_p)), Buffer(0, 0, None))
            ins = Buffers(0, 2, into)
            r = sspi.InitializeSecurityContextW(handle, None if first else context, "localhost", 0xC11C, 0, 0, None if first else C.byref(ins), 0, context if first else None, C.byref(outs), C.byref(attr), C.byref(when)) & 0xFFFFFFFF
            if r != 0x80090318:
                if out.data:
                    said = C.string_at(out.data, out.size)
                    if first:
                        groups, keys = offer(said)
                    s.sendall(said)
                    sspi.FreeContextBuffer(C.c_void_p(out.data))
                # What was not used comes again with what follows.
                data = data[len(data) - into[1].size:] if not first and into[1].kind == 5 else b""
                first = False
                if r == 0:
                    return groups, keys, "done"
                if r != 0x90312:
                    return groups, keys, "%#x" % r
                if data:
                    continue
            more = s.recv(65536)
            if not more:
                return groups, keys, "closed"
            data += more
