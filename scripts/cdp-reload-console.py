#!/usr/bin/env python3
"""Reloads the HandCode workbench page and records every console message and error.

The workbench entry point runs before the DevTools protocol is attached, so the
failure that leaves the window blank has already happened by the time a client
connects. Reloading the page re-runs it with the listener in place.
"""
from __future__ import annotations

import importlib.util
import json
import os
import struct
import sys
import time

_spec = importlib.util.spec_from_file_location(
    "capture_cdp", os.path.join(os.path.dirname(os.path.abspath(__file__)), "capture-cdp.py")
)
_mod = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_mod)
CDP = _mod.CDP
find_target = _mod.find_target


def read_frame(cdp) -> dict | None:
    """Reads one websocket frame and returns the decoded message, if any."""
    try:
        b0, b1 = cdp._recv(2)
    except Exception:
        return None
    opcode = b0 & 0x0F
    length = b1 & 0x7F
    if length == 126:
        length = struct.unpack(">H", cdp._recv(2))[0]
    elif length == 127:
        length = struct.unpack(">Q", cdp._recv(8))[0]
    payload = cdp._recv(length)
    if opcode != 0x1:
        return None
    try:
        return json.loads(payload)
    except json.JSONDecodeError:
        return None


def main() -> None:
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 9335
    seconds = float(sys.argv[2]) if len(sys.argv) > 2 else 20.0
    title_filter = sys.argv[3] if len(sys.argv) > 3 else None

    target = find_target(port, title_filter)
    cdp = CDP(target["webSocketDebuggerUrl"])
    cdp.connect()
    try:
        cdp.send("Runtime.enable")
        cdp.send("Log.enable")
        cdp.send("Page.enable")

        # Install a handler that survives the reload, so an error thrown while
        # the workbench bundle evaluates is caught even if it happens before
        # the DevTools protocol is attached to the new execution context.
        cdp.send(
            "Page.addScriptToEvaluateOnNewDocument",
            {
                "source": (
                    "window.__hcErrors = [];"
                    "window.addEventListener('error', function (e) {"
                    "  window.__hcErrors.push(String(e.message) + ' @ ' + e.filename + ':' + e.lineno);"
                    "});"
                    "window.addEventListener('unhandledrejection', function (e) {"
                    "  window.__hcErrors.push('unhandled rejection: ' + String(e.reason && e.reason.stack || e.reason));"
                    "});"
                )
            },
        )
        cdp.send("Page.reload", {"ignoreCache": True})

        deadline = time.time() + seconds
        cdp.sock.settimeout(1.0)
        while time.time() < deadline:
            msg = read_frame(cdp)
            if msg is None:
                continue
            method = msg.get("method", "")
            if method == "Runtime.consoleAPICalled":
                args = msg.get("params", {}).get("args", [])
                text = " ".join(str(a.get("value", a.get("description", ""))) for a in args)
                print(f"[console.{msg['params'].get('type')}] {text[:400]}")
            elif method == "Runtime.exceptionThrown":
                det = msg.get("params", {}).get("exceptionDetails", {})
                text = det.get("exception", {}).get("description") or det.get("text", "")
                print(f"[exception] {text[:800]}")
                for frame in det.get("stackTrace", {}).get("callFrames", [])[:6]:
                    print(f"    at {frame.get('functionName')} {frame.get('url')}:{frame.get('lineNumber')}")
            elif method == "Log.entryAdded":
                entry = msg.get("params", {}).get("entry", {})
                print(f"[log.{entry.get('level')}] {entry.get('text', '')[:400]}")
    finally:
        cdp.close()


if __name__ == "__main__":
    main()
