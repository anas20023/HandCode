#!/usr/bin/env python3
"""Captures a screenshot of the running HandCode window over the DevTools protocol.

The Electron window is composited by the GPU, so neither `CopyFromScreen` nor
`PrintWindow` can read it back -- both produce a black image. The DevTools
protocol asks the renderer for the pixels it actually drew, which works.
"""
from __future__ import annotations

import base64
import json
import os
import struct
import sys
import urllib.request
import urllib.error


def find_target(port: int, want_title: str | None) -> dict:
    with urllib.request.urlopen(f"http://127.0.0.1:{port}/json/list", timeout=15) as r:
        targets = json.load(r)
    pages = [t for t in targets if t.get("type") == "page"]
    if not pages:
        raise SystemExit("no page target found")
    if want_title:
        for t in pages:
            if want_title.lower() in (t.get("title") or "").lower():
                return t
    return pages[0]


class CDP:
    def __init__(self, ws_url: str) -> None:
        self.ws = ws_url
        self._id = 0

    def connect(self) -> None:
        # Minimal RFC6455 client: handshake, then text frames only.
        import base64 as b64
        import os
        import socket
        import struct

        assert self.ws.startswith("ws://")
        rest = self.ws[5:]
        hostport, _, path = rest.partition("/")
        host, _, port = hostport.partition(":")
        self.sock = socket.create_connection((host, int(port or 80)), timeout=30)
        key = b64.b64encode(os.urandom(16)).decode()
        req = (
            f"GET /{path} HTTP/1.1\r\n"
            f"Host: {hostport}\r\n"
            "Upgrade: websocket\r\n"
            "Connection: Upgrade\r\n"
            f"Sec-WebSocket-Key: {key}\r\n"
            "Sec-WebSocket-Version: 13\r\n\r\n"
        )
        self.sock.sendall(req.encode())
        buf = b""
        while b"\r\n\r\n" not in buf:
            chunk = self.sock.recv(4096)
            if not chunk:
                raise SystemExit("websocket handshake failed")
            buf += chunk
        self.rest = buf.split(b"\r\n\r\n", 1)[1]

    def _recv(self, n: int) -> bytes:
        while len(self.rest) < n:
            chunk = self.sock.recv(65536)
            if not chunk:
                raise SystemExit("websocket closed")
            self.rest += chunk
        out, self.rest = self.rest[:n], self.rest[n:]
        return out

    def send(self, method: str, params: dict | None = None) -> dict:
        self._id += 1
        payload = json.dumps({"id": self._id, "method": method, "params": params or {}})
        data = payload.encode()
        header = bytearray([0x81])
        mask = os.urandom(4)
        n = len(data)
        if n < 126:
            header.append(0x80 | n)
        elif n < 65536:
            header.append(0x80 | 126)
            header += struct.pack(">H", n)
        else:
            header.append(0x80 | 127)
            header += struct.pack(">Q", n)
        header += mask
        masked = bytes(b ^ mask[i % 4] for i, b in enumerate(data))
        self.sock.sendall(bytes(header) + masked)

        while True:
            b0, b1 = self._recv(2)
            opcode = b0 & 0x0F
            length = b1 & 0x7F
            if length == 126:
                length = struct.unpack(">H", self._recv(2))[0]
            elif length == 127:
                length = struct.unpack(">Q", self._recv(8))[0]
            payload_bytes = self._recv(length)
            if opcode == 0x1:
                msg = json.loads(payload_bytes)
                if msg.get("id") == self._id:
                    return msg
            elif opcode == 0x8:
                raise SystemExit("websocket closed by peer")

    def close(self) -> None:
        try:
            self.sock.close()
        except OSError:
            pass


def main() -> None:
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 9333
    out = sys.argv[2] if len(sys.argv) > 2 else "hc-cdp.png"
    title_filter = sys.argv[3] if len(sys.argv) > 3 else None

    target = find_target(port, title_filter)
    cdp = CDP(target["webSocketDebuggerUrl"])
    cdp.connect()
    try:
        cdp.send("Page.enable")
        cdp.send("Runtime.enable")
        result = cdp.send("Page.captureScreenshot", {"format": "png", "captureBeyondViewport": False})
        data = result.get("result", {}).get("data")
        if not data:
            raise SystemExit(f"no screenshot data: {result}")
        with open(out, "wb") as f:
            f.write(base64.b64decode(data))
        print(f"saved {out} ({target.get('title')})")
    finally:
        cdp.close()


if __name__ == "__main__":
    main()
