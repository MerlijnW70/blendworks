import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "..", "bridge"))

import bpy

from blendworks_bridge.core import Handler

SLACK = 0.002
LAYOUTS = {"inline-4": {}, "v8": {"layout": "v", "cylinders": 8, "displacement": 5.0}}
PARTS = {"inline-4": ["block", "head_1", "crankshaft", "piston_1", "rod_1", "camshaft_1_intake", "valve_1_intake_1", "spring_1_intake_1", "oil_pan",
                      "cam_cover_1", "exhaust_manifold_1", "intake_manifold", "flywheel", "chain_1_1", "head_bolt_1"],
         "v8": ["block", "crankshaft", "head_2", "intake_manifold"]}


def main():
    rest = sys.argv[sys.argv.index("--") + 1:]
    out = os.path.abspath(rest[0])
    os.makedirs(out, exist_ok=True)
    handler = Handler(out, allow_python=False, desktop=False)

    def cmd(name, /, **args):
        reply = handler.handle({"cmd": name, "args": args})
        if not reply["ok"]:
            raise RuntimeError(f"{name}: {reply['error']['message']}")
        return reply["result"]

    written = {}
    for stem, layout in LAYOUTS.items():
        cmd("new_scene")
        report = cmd("engine", name="engine", **layout)
        for part in PARTS[stem]:
            obj = bpy.data.objects[f"engine_{part}"]
            asset = f"{stem}-{part}"
            cmd("export", path=f"{asset}.glb", names=[obj.name], animation="none")
            corners = [obj.matrix_world @ vertex.co for vertex in obj.data.vertices]
            extent = [max(c[index] for c in corners) - min(c[index] for c in corners) for index in range(3)]
            triangles = sum(len(polygon.vertices) - 2 for polygon in obj.data.polygons)
            spec = {"name": f"engine {part} ({stem})", "format": "glb", "size": {axis: [round(extent[index] - SLACK, 4), round(extent[index] + SLACK, 4)]
                    for index, axis in enumerate("xyz")}, "manifold": True, "triangles": {"max": triangles + 1}, "uv": {"required": True, "maxOverlap": 0.01},
                    "materials": {"min": 1, "max": len(obj.data.materials)}, "views": ["three-quarter"]}
            with open(os.path.join(out, f"{asset}.spec.json"), "w", encoding="utf-8") as handle:
                json.dump(spec, handle, indent=1)
            written[asset] = {"asset": f"{asset}.glb", "spec": f"{asset}.spec.json", "triangles": triangles}
    with open(os.path.join(out, "engines.json"), "w", encoding="utf-8") as handle:
        json.dump(written, handle, indent=1)


if __name__ == "__main__":
    main()
