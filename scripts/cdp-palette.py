#!/usr/bin/env python3
"""Opens the Command Palette in the running HandCode window and reports which
commands match a search term.

The palette is driven with real key events (CDP Input.dispatchKeyEvent) so the
workbench sees the same input path a user would.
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


def key(cdp, code: str, key_name: str, text: str | None = None) -> None:
    payload = {
        "type": "keyDown",
        "key": key_name,
        "code": code,
        "windowsVirtualKeyCode": _VKC.get(key_name, 0),
        "nativeVirtualKeyCode": _VKC.get(key_name, 0),
    }
    if text is not None:
        payload["text"] = text
    cdp.send("Input.dispatchKeyEvent", payload)
    cdp.send("Input.dispatchKeyEvent", {"type": "keyUp", "key": key_name, "code": code})


_VKC = {
    "a": 65, "b": 66, "c": 67, "d": 68, "e": 69, "f": 70, "g": 71, "h": 72,
    "i": 73, "j": 74, "k": 75, "l": 76, "m": 77, "n": 78, "o": 79, "p": 80,
    "q": 81, "r": 82, "s": 83, "t": 84, "u": 85, "v": 86, "w": 87, "x": 88,
    "y": 89, "z": 90, " ": 32, "Backspace": 8, "Enter": 13, "Escape": 27,
}


def type_text(cdp, text: str) -> None:
    for ch in text:
        key(cdp, f"Key{ch.upper()}" if ch.isalpha() else "Space", ch, text=ch)
        time.sleep(0.03)


def main() -> None:
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 9333
    search = sys.argv[2] if len(sys.argv) > 2 else "HandCode"
    wait = float(sys.argv[3]) if len(sys.argv) > 3 else 1.5

    target = find_target(port, None)
    cdp = CDP(target["webSocketDebuggerUrl"])
    cdp.connect()
    try:
        # Ctrl+Shift+P opens the command palette.
        cdp.send(
            "Input.dispatchKeyEvent",
            {
                "type": "keyDown", "key": "p", "code": "KeyP",
                "modifiers": 10,  # Ctrl(2) + Shift(8)
                "windowsVirtualKeyCode": 80, "nativeVirtualKeyCode": 80,
            },
        )
        cdp.send(
            "Input.dispatchKeyEvent",
            {"type": "keyUp", "key": "p", "code": "KeyP", "modifiers": 10},
        )
        time.sleep(0.8)
        type_text(cdp, search)
        time.sleep(wait)

        expr = """
        (() => {
          const rows = Array.from(document.querySelectorAll('.quick-input-list .monaco-list-row'));
          const labels = rows.map(r => (r.textContent || '').trim()).filter(Boolean);
          const input = document.querySelector('.quick-input-widget .input');
          return JSON.stringify({
            paletteOpen: !!document.querySelector('.quick-input-widget.visible'),
            inputValue: input ? input.value : null,
            count: labels.length,
            labels: labels.slice(0, 40),
          });
        })()
        """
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
