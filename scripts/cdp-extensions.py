#!/usr/bin/env python3
"""Reports the HandCode extension registry state from the running workbench.

Reaches into the workbench's extension service through the AMD loader that the
desktop renderer exposes, then reports each runner command and whether the
extension is enabled, valid and activated.
"""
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

EXPR = r"""
(async () => {
  const req = ['vs/platform/extensionManagement/common/extensionManagement'];
  let services;
  try {
    const mods = await new Promise((resolve, reject) => {
      const vs = window.require;
      if (!vs) { reject(new Error('no window.require')); return; }
      const results = {};
      let pending = req.length;
      req.forEach(id => {
        vs([id], (...args) => { results[id] = args; if (--pending === 0) resolve(results); }, (e) => { if (--pending === 0) reject(e); });
      });
    });
    services = mods;
  } catch (e) {
    return JSON.stringify({ error: String(e) });
  }

  const extMgmt = services['vs/platform/extensionManagement/common/extensionManagement'];
  if (!extMgmt) { return JSON.stringify({ error: 'no extMgmt module' }); }

  const out = { modules: Object.keys(services) };
  try {
    const registry = extMgmt.ExtensionManagementService;
    out.hasService = !!registry;
  } catch (e) {
    out.err2 = String(e);
  }
  return JSON.stringify(out);
})()
"""


def main() -> None:
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 9333
    target = find_target(port, None)
    cdp = CDP(target["webSocketDebuggerUrl"])
    cdp.connect()
    try:
        result = cdp.send(
            "Runtime.evaluate",
            {"expression": EXPR, "returnByValue": True, "awaitPromise": True},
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
