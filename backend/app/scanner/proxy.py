"""Local forward proxy that carries all browser traffic during a scan.

Checking addresses here covers redirects and subresources, and connecting to the
address that was checked prevents DNS rebinding.
"""

import select
import socket
import threading
from contextlib import suppress
from socketserver import BaseRequestHandler, ThreadingTCPServer
from urllib.parse import urlsplit, urlunsplit

from app.errors import BlockedAddress, PageUnreachable, ScanError
from app.scanner.guard import resolve

CONNECT_TIMEOUT = 10
HOP_HEADERS = (b"connection:", b"proxy-connection:", b"keep-alive:")


class _Server(ThreadingTCPServer):
    daemon_threads = True
    block_on_close = False


class FilteringProxy:
    def __init__(self, allow_private: bool):
        self.allow_private = allow_private
        self.failures: dict[tuple[str, int], ScanError] = {}
        self._closing = threading.Event()

    def __enter__(self) -> "FilteringProxy":
        proxy = self

        class Handler(BaseRequestHandler):
            def handle(self):
                with suppress(OSError, ValueError):
                    proxy._handle(self.request)

        self._server = _Server(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self._server.server_address[1]}"
        threading.Thread(target=self._server.serve_forever, daemon=True).start()
        return self

    def __exit__(self, *exc_info) -> None:
        self._closing.set()
        self._server.shutdown()
        self._server.server_close()

    def blocked_hosts(self) -> list[str]:
        return sorted(
            f"{host}:{port}"
            for (host, port), error in list(self.failures.items())
            if isinstance(error, BlockedAddress)
        )

    def _handle(self, client: socket.socket) -> None:
        client.settimeout(CONNECT_TIMEOUT)
        buffer = b""
        while b"\r\n\r\n" not in buffer:
            data = client.recv(65536)
            if not data or len(buffer) > 65536:
                return
            buffer += data
        head, body = buffer.split(b"\r\n\r\n", 1)
        request_line, *headers = head.split(b"\r\n")
        method, target, version = request_line.decode("latin-1").split(" ", 2)

        tunnel = method == "CONNECT"
        parts = urlsplit(f"//{target}" if tunnel else target)
        port = parts.port or (443 if tunnel else 80)
        try:
            upstream = self._connect(parts.hostname or "", port)
        except ScanError as error:
            self.failures[(parts.hostname or "", port)] = error
            status = "403 Forbidden" if isinstance(error, BlockedAddress) else "502 Bad Gateway"
            client.sendall(
                f"HTTP/1.1 {status}\r\nContent-Length: 0\r\nConnection: close\r\n\r\n".encode()
            )
            return
        self.failures.pop((parts.hostname, port), None)

        with upstream:
            if tunnel:
                client.sendall(b"HTTP/1.1 200 Connection established\r\n\r\n")
                upstream.sendall(body)
            else:
                self._forward_request(client, upstream, method, parts, version, headers, body)
            # A plain HTTP connection serves one request, so that every new
            # destination is checked. More data from the client closes it.
            self._relay(client, upstream, forward_client=tunnel)

    def _connect(self, host: str, port: int) -> socket.socket:
        for address in resolve(host, port, self.allow_private):
            with suppress(OSError):
                return socket.create_connection((address, port), CONNECT_TIMEOUT)
        raise PageUnreachable(f"Could not connect to '{host}' on port {port}.")

    def _forward_request(self, client, upstream, method, parts, version, headers, body):
        path = urlunsplit(("", "", parts.path or "/", parts.query, ""))
        kept = [h for h in headers if not h.lower().startswith(HOP_HEADERS)]
        lines = [f"{method} {path} {version}".encode("latin-1"), *kept, b"Connection: close"]
        upstream.sendall(b"\r\n".join(lines) + b"\r\n\r\n" + body)

        length = next(
            (int(h.split(b":")[1]) for h in kept if h.lower().startswith(b"content-length:")),
            0,
        )
        remaining = length - len(body)
        while remaining > 0:
            data = client.recv(min(remaining, 65536))
            if not data:
                return
            upstream.sendall(data)
            remaining -= len(data)

    def _relay(self, client, upstream, forward_client: bool) -> None:
        peers = {client: upstream, upstream: client}
        while not self._closing.is_set():
            readable, _, _ = select.select(list(peers), [], [], 0.2)
            for source in readable:
                if source is client and not forward_client:
                    return
                data = source.recv(65536)
                if not data:
                    return
                peers[source].sendall(data)
