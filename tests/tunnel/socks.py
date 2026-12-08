"""A tiny SOCKS5 server for the test: CONNECT only, logs what it is asked for."""

import contextlib
import socket
import struct
import threading


def pump(a, b):
    try:
        while d := a.recv(65536):
            b.sendall(d)
    except OSError:
        pass
    finally:
        for s in (a, b):
            with contextlib.suppress(OSError):
                s.shutdown(socket.SHUT_RDWR)


def handle(c):
    try:
        c.recv(262)
        c.sendall(b"\x05\x00")
        _v, cmd, _r, at = c.recv(4)
        if at == 3:
            host = c.recv(c.recv(1)[0]).decode()
        elif at == 1:
            host = socket.inet_ntoa(c.recv(4))
        else:
            host = socket.inet_ntop(socket.AF_INET6, c.recv(16))
        port = struct.unpack("!H", c.recv(2))[0]
        print(f"SOCKS cmd={cmd} atyp={at} {host}:{port}", flush=True)
        if cmd != 1:
            c.sendall(b"\x05\x07\x00\x01" + bytes(6))
            c.close()
            return
        u = socket.create_connection((host, port), timeout=20)
        c.sendall(b"\x05\x00\x00\x01" + bytes(6))
        threading.Thread(target=pump, args=(c, u), daemon=True).start()
        pump(u, c)
    except Exception as e:  # noqa: BLE001
        print("SOCKS error", e, flush=True)


s = socket.socket()
s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
s.bind(("127.0.0.1", 1080))
s.listen(64)
while True:
    conn, _ = s.accept()
    threading.Thread(target=handle, args=(conn,), daemon=True).start()
