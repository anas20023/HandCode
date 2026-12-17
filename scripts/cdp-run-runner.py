#!/usr/bin/env python3
"""Drives the running HandCode app: opens a file, runs a HandCode command and
reports the integrated terminal output plus any notification that appeared.

The workbench is driven through real key events so the same code path a student
would use is exercised.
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
_VKC.update({" ": 32, "Enter": 13, "Escape": 27, "Backspace": 8, ".": 190, "/": 191})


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
        if ch.isalpha():
            key(cdp, f"Key{ch.upper()}", ch, text=ch)
        elif ch == " ":
            key(cdp, "Space", " ", text=" ")
        elif ch == ".":
            key(cdp, "Period", ".", text=".")
        elif ch == "/":
            key(cdp, "Slash", "/", text="/")
        else:
            key(cdp, "Unidentified", ch, text=ch)
        time.sleep(0.02)


def open_palette(cdp, commands: bool) -> None:
    """Opens the command palette (commands=True) or the file quick open."""
    # Close whatever quick input is open first.
    for _ in range(3):
        key(cdp, "Escape", "Escape")
        time.sleep(0.25)
    # Ctrl+Shift+P is the command palette, Ctrl+P is the file quick open.
    key(cdp, "KeyP", "p", modifiers=10 if commands else 2)
    time.sleep(0.7)


def evaluate(cdp, expr: str):
    result = cdp.send(
        "Runtime.evaluate",
        {"expression": expr, "returnByValue": True, "awaitPromise": True},
    )
    res = result.get("result", {}).get("result", {})
    value = res.get("value")
    if isinstance(value, str):
        try:
            return json.loads(value)
        except json.JSONDecodeError:
            return value
    return value if value is not None else result


def main() -> None:
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 9333
    filename = sys.argv[2] if len(sys.argv) > 2 else "hello.c"
    command = sys.argv[3] if len(sys.argv) > 3 else "HandCode: Run Active File"
    settle = float(sys.argv[4]) if len(sys.argv) > 4 else 6.0

    target = find_target(port, None)
    cdp = CDP(target["webSocketDebuggerUrl"])
    cdp.connect()
    try:
        # Open the file through the quick open dialog.
        open_palette(cdp, commands=False)
        type_text(cdp, filename)
        time.sleep(1.2)
        quick = evaluate(
            cdp,
            """
            (() => {
              const rows = Array.from(document.querySelectorAll('.quick-input-list .monaco-list-row'))
                .map(r => (r.textContent || '').trim()).filter(Boolean);
              const input = document.querySelector('.quick-input-widget .input');
              return JSON.stringify({ value: input ? input.value : null, rows: rows.slice(0, 10) });
            })()
            """,
        )
        print("quick-open:", json.dumps(quick))
        rows = quick.get("rows", []) if isinstance(quick, dict) else []
        if not any(filename in r for r in rows):
            print("ERROR: quick open did not offer", filename)
            return
        key(cdp, "Enter", "Enter")
        time.sleep(2.5)

        opened = evaluate(
            cdp,
            """
            (() => {
              const tabs = Array.from(document.querySelectorAll('.tabs-container .tab'))
                .map(t => (t.getAttribute('aria-label') || t.textContent || '').trim())
                .filter(Boolean);
              return JSON.stringify({ title: document.title, tabs });
            })()
            """,
        )
        print("opened:", json.dumps(opened))

        tabs = opened.get("tabs", []) if isinstance(opened, dict) else []
        if not any(filename in t for t in tabs):
            print("ERROR: file did not open, tabs =", tabs)
            return

        # Run the requested command through the command palette.
        open_palette(cdp, commands=True)
        type_text(cdp, command)
        time.sleep(1.2)
        palette = evaluate(
            cdp,
            """
            (() => {
              const rows = Array.from(document.querySelectorAll('.quick-input-list .monaco-list-row'))
                .map(r => (r.textContent || '').trim()).filter(Boolean);
              const input = document.querySelector('.quick-input-widget .input');
              return JSON.stringify({ value: input ? input.value : null, rows: rows.slice(0, 10) });
            })()
            """,
        )
        print("palette:", json.dumps(palette))
        prows = palette.get("rows", []) if isinstance(palette, dict) else []
        if not any(command.split(":")[-1].strip() in r for r in prows):
            print("ERROR: command not offered:", command)
            return
        key(cdp, "Enter", "Enter")
        time.sleep(settle)

        state = evaluate(
            cdp,
            """
            (() => {
              const term = document.querySelector('.terminal');
              const rows = term ? Array.from(term.querySelectorAll('.xterm-rows > div')) : [];
              const lines = rows.map(d => d.textContent || '');
              const altRows = term
                ? Array.from(term.querySelectorAll('div.xterm-accessibility-tree [role="listitem"], .xterm-accessibility-tree span'))
                    .map(d => (d.textContent || '').trim())
                : [];
              const notifs = Array.from(document.querySelectorAll('.notifications-toasts .notification-list-item-message, .monaco-notification-message'))
                .map(n => (n.textContent || '').trim())
                .filter(Boolean);
              const terminalTabs = Array.from(document.querySelectorAll('.tabs-container .tab'))
                .map(t => (t.getAttribute('aria-label') || t.textContent || '').trim())
                .filter(Boolean);
              return JSON.stringify({
                terminalPresent: !!term,
                terminalRowCount: rows.length,
                terminalLines: lines.filter(l => l.trim()).slice(-40),
                accessibilityText: altRows.filter(l => l.trim()).slice(-40),
                notifications: notifs,
                tabs: terminalTabs,
              });
            })()
            """,
        )
        print("state:", json.dumps(state, indent=2))
    finally:
        cdp.close()


if __name__ == "__main__":
    main()
