"""Runs a showcase scene and saves the scene just before each ground_cover and meadow_fields call, with the call, so
bench/cover/replay.py can time the same calls on the same input with any checkout.

Run: blender -b --factory-startup --python bench/cover/capture.py -- <checkout> <scene script> <out dir> <smoke|final>"""
import json
import os
import runpy
import sys

WATCHED = ("ground_cover", "meadow_fields")
LAST = "ground_cover"


class Captured(Exception):
    """Raised after the scene's ground cover: what follows is rendering, which the bench does not time."""


def main():
    checkout, script, out, profile = sys.argv[sys.argv.index("--") + 1:][:4]
    sys.path.insert(0, os.path.join(checkout, "bridge"))
    sys.path.insert(0, os.path.join(checkout, "docs", "examples"))
    import bpy
    from blendworks_bridge import Handler

    os.makedirs(out, exist_ok=True)
    original = Handler.handle
    calls = []

    def handle(self, request):
        name = request.get("cmd")
        if name in WATCHED:
            blend = os.path.join(out, f"call-{len(calls)}.blend")
            bpy.ops.wm.save_as_mainfile(filepath=blend, copy=True, compress=False)
            calls.append({"cmd": name, "args": request.get("args", {}), "blend": os.path.basename(blend)})
        reply = original(self, request)
        if name == LAST:
            raise Captured()
        return reply

    Handler.handle = handle
    sys.argv = [script, "--", out, "--profile", profile]
    try:
        runpy.run_path(script, run_name="__main__")
    except Captured:
        pass
    with open(os.path.join(out, "calls.json"), "w", encoding="utf-8") as handle_file:
        json.dump(calls, handle_file, indent=1)
    print("CAPTURED", len(calls))


main()
