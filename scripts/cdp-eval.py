#!/usr/bin/env python3
"""Evaluates an expression in the running HandCode renderer over the DevTools protocol."""
from __future__ import annotations

import importlib.util
import json
import os
import sys

_spec = importlib.util.spec_from_file_location(
    "capture_cdp", os.path.join(os.path.dirname(os.path.abspath(__file__)), "capture-cdp.py")
)
_mod = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_mod)
CDP = _mod.CDP
find_target = _mod.find_target


def main() -> None:
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 9333
    expr = sys.argv[2] if len(sys.argv) > 2 else "document.title"
    title_filter = sys.argv[3] if len(sys.argv) > 3 else None

    target = find_target(port, title_filter)
    cdp = CDP(target["webSocketDebuggerUrl"])
    cdp.connect()
    try:
        result = cdp.send(
            "Runtime.evaluate",
            {"expression": expr, "returnByValue": True, "awaitPromise": True},
        )
        res = result.get("result", {}).get("result", {})
        if "value" in res:
            value = res["value"]
            print(json.dumps(value, indent=2) if not isinstance(value, str) else value)
        else:
            print(json.dumps(result, indent=2)[:2000])
    finally:
        cdp.close()


if __name__ == "__main__":
    main()
