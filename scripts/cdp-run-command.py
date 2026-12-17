#!/usr/bin/env python3
"""Runs a workbench command through the Command Palette and reports what the
resulting view shows.

Used to inspect built-in extension state (for example "Developer: Show Running
Extensions") without depending on internal renderer APIs.
"""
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

_VKC = {c: ord(c.upper()) for c in "abcdefghijklmnopqrstuvwxyz"}
_VKC[" "] = 32
_VKC["Enter"] = 13
_VKC["Escape"] = 27
_VKC["Backspace"] = 8


def key(cdp, code: str, key_name: str, text: str | None = None, modifiers: int = 0) -> None:
    payload = {
        "type": "keyDown",
        "key": key_name,
        "code": code,
        "modifiers": modifiers,
        "windowsVirtualKeyCode": _VKC.get(key_name, 0),
        "nativeVirtualKeyCode": _VKC.get(key_name, 0),
    }
    if text is not None:
        payload["text"] = text
    if key_name == "Enter":
        payload["text"] = "\r"
        payload["unmodifiedText"] = "\r"
    cdp.send("Input.dispatchKeyEvent", payload)
    cdp.send("Input.dispatchKeyEvent", {"type": "keyUp", "key": key_name, "code": code, "modifiers": modifiers})


def type_text(cdp, text: str) -> None:
    for ch in text:
        code = f"Key{ch.upper()}" if ch.isalpha() else "Space"
        key(cdp, code, ch, text=ch)
        time.sleep(0.02)


def main() -> None:
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 9333
    command = sys.argv[2] if len(sys.argv) > 2 else "Developer: Show Running Extensions"
    filter_text = sys.argv[3] if len(sys.argv) > 3 else "handcode"
    wait = float(sys.argv[4]) if len(sys.argv) > 4 else 2.5

    target = find_target(port, None)
    cdp = CDP(target["webSocketDebuggerUrl"])
    cdp.connect()
    try:
        # Make sure no quick input is open before we drive the palette.
        key(cdp, "Escape", "Escape")
        time.sleep(0.4)
        key(cdp, "KeyP", "p", modifiers=10)
        time.sleep(0.7)
        type_text(cdp, command)
        time.sleep(1.0)
        key(cdp, "Enter", "Enter")
        time.sleep(wait)

        expr = """
        (() => {
          const rows = Array.from(document.querySelectorAll('.monaco-list-row'));
          const out = [];
          for (const r of rows) {
            const t = (r.textContent || '').trim();
            if (t) out.push(t);
          }
          return JSON.stringify({
            title: document.title,
            rowCount: out.length,
            matching: out.filter(t => t.toLowerCase().includes('%s')).slice(0, 40),
            first: out.slice(0, 25),
          });
        })()
        """ % filter_text.lower()
        result = cdp.send(
            "Runtime.evaluate",
            {"expression": expr, "returnByValue": True, "awaitPromise": True},
        )
        res = result.get("result", {}).get("result", {})
        value = res.get("value")
        if isinstance(value, str):
            try:
                print(json.dumps(json.loads(value), indent=2))
            except json.JSONDecodeError:
                print(value)
        else:
            print(json.dumps(result, indent=2)[:3000])
    finally:
        cdp.close()


if __name__ == "__main__":
    main()
