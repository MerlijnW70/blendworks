"""Builds one seeded variant of every prop family, exports each to .glb and writes the asset spec the family generates for it.

Run: blender -b --factory-startup --python test/fixtures/props/prop_assets.py -- <out dir> [seed]"""

import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "..", "bridge"))

from blendworks_bridge.core import Handler
from blendworks_bridge.packs.products.prop_standards import TYPES


def main():
    rest = sys.argv[sys.argv.index("--") + 1:]
    out = os.path.abspath(rest[0])
    seed = int(rest[1]) if len(rest) > 1 else 1
    os.makedirs(out, exist_ok=True)
    handler = Handler(out, allow_python=False, desktop=False)

    def cmd(name, /, **args):
        reply = handler.handle({"cmd": name, "args": args})
        if not reply["ok"]:
            raise RuntimeError(f"{name}: {reply['error']['message']}")
        return reply["result"]

    written = {}
    for kind in TYPES:
        cmd("new_scene")
        stem = kind.replace("/", "-")
        result = cmd("prop_family", family=kind, name=stem.split("-")[1], seed=seed)
        cmd("export", path=f"{stem}.glb", names=[part["name"] for part in result["parts"]])
        with open(os.path.join(out, f"{stem}.spec.json"), "w", encoding="utf-8") as handle:
            json.dump(result["spec"], handle, indent=1)
        written[kind] = {"asset": f"{stem}.glb", "spec": f"{stem}.spec.json", "parts": len(result["parts"]), "triangles": result["triangles"]}
    with open(os.path.join(out, "props.json"), "w", encoding="utf-8") as handle:
        json.dump(written, handle, indent=1)


main()
