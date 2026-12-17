#!/usr/bin/env python3
"""Prints the console output and page errors of the running HandCode renderer."""
from __future__ import annotations

import importlib.util
import json
import os
import sys
import time

_spec = importlib.util.spec_from_file_location(
    "capture_cdp", os.path.join(os.path.dirname(os.path.abspath(__file__)), "capture-cdp.py")
)
_mod = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_mod)
CDP = _mod.CDP
find_target = _mod.find_target


def main() -> None:
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 9334
    seconds = float(sys.argv[2]) if len(sys.argv) > 2 else 5.0
    title_filter = sys.argv[3] if len(sys.argv) > 3 else None

    target = find_target(port, title_filter)
    cdp = CDP(target["webSocketDebuggerUrl"])
    cdp.connect()
    try:
        cdp.send("Runtime.enable")
        cdp.send("Log.enable")
        cdp.send("Page.enable")
        deadline = time.time() + seconds
        while time.time() < deadline:
            cdp.send("Runtime.evaluate", {"expression": "1", "returnByValue": True})
    finally:
        pass

    # Drain whatever the socket still holds.
    cdp.sock.settimeout(2.0)
    try:
        while True:
            chunk = cdp.sock.recv(65536)
            if not chunk:
                break
            cdp.rest += chunk
    except Exception:
        pass

    print("--- buffered frames ---")
    print(cdp.rest.decode("utf-8", "replace")[:8000])
    cdp.close()


if __name__ == "__main__":
    main()
