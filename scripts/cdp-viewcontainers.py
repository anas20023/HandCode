#!/usr/bin/env python3
"""Reports view containers that are registered as views but have no location.

The workbench Activity Bar walks every registered view and asks the views service
whether it is visible. `viewsService.getActiveViewPaneContainer()` resolves the
container location through the view containers registry. A container that was
registered only as a view (never through `registerViewContainer`) has no
location, and the lookup returns `undefined` instead of `null`, which the
upstream guard does not catch. The lookup then asserts and the Activity Bar
discovery aborts.

This script lists the containers that are missing a location, so the offending
extension contribution can be identified.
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
  const req = ['vs/workbench/common/views'];
  let mods;
  try {
    mods = await new Promise((resolve, reject) => {
      const vs = window.require;
      if (!vs) { reject(new Error('no window.require')); return; }
      const results = {};
      let pending = req.length;
      req.forEach(id => {
        vs([id], (...args) => { results[id] = args; if (--pending === 0) resolve(results); }, (e) => { if (--pending === 0) reject(e); });
      });
    });
  } catch (e) {
    return JSON.stringify({ error: String(e) });
  }

  const viewsMod = mods['vs/workbench/common/views'];
  if (!viewsMod) { return JSON.stringify({ error: 'no views module' }); }

  const containersRegistry = viewsMod.Extensions.ViewContainersRegistry;
  const viewsRegistry = viewsMod.Extensions.ViewsRegistry;

  const locations = [];
  for (const loc of [0, 1, 2]) {
    for (const vc of containersRegistry.getViewContainers(loc)) {
      locations.push({ id: vc.id, location: loc, title: String(vc.title && vc.title.original) });
    }
  }

  // The views registry keeps its own list of containers. Anything in there that
  // is missing from the location map is the offender.
  const viewsRegistryImpl = viewsRegistry.getViewContainer
    ? viewsRegistry
    : null;

  const registeredViews = [];
  const containersSeen = new Map();
  try {
    const all = viewsRegistry.all || [];
    for (const vc of all) {
      containersSeen.set(vc.id, { id: vc.id, title: String(vc.title && vc.title.original) });
    }
  } catch (e) { /* fall through */ }

  const locationIds = new Set(locations.map(l => l.id));
  const missing = [];
  for (const [id, info] of containersSeen) {
    if (!locationIds.has(id)) {
      missing.push(info);
    }
  }

  return JSON.stringify({
    locations,
    containersSeenCount: containersSeen.size,
    missingLocation: missing,
    hasViewsRegistryImpl: !!viewsRegistryImpl,
  });
})()
"""


def main() -> None:
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 9342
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
                value = json.loads(value)
            except json.JSONDecodeError:
                pass
        print(json.dumps(value, indent=2))
    finally:
        cdp.close()


if __name__ == "__main__":
    main()
