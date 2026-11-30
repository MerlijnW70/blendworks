"""Times the calls bench/cover/capture.py saved, each on its own saved scene, with a checkout's bridge: the fastest of
`repeats` runs per call, and a cProfile of one more run unless BLENDWORKS_TIMING_ONLY is 1. Each call's result also
carries a digest of the scene it left (scene_digest), so two checkouts can be shown to build the same data.

Run: blender -b --factory-startup --python bench/cover/replay.py -- <checkout> <capture dir> <out json> [repeats]"""
import cProfile
import hashlib
import json
import os
import sys
import tempfile
import time


def scene_digest(bpy):
    """sha256 over every object's name, type, world matrix and, for meshes, each attribute's raw values."""
    import numpy

    digest = hashlib.sha256()
    for obj in sorted(bpy.context.scene.objects, key=lambda item: item.name):
        digest.update(f"{obj.name}|{obj.type}|".encode())
        digest.update(numpy.array(obj.matrix_world, dtype=numpy.float32).tobytes())
        if obj.type != "MESH":
            continue
        mesh = obj.data
        for attribute in sorted(mesh.attributes, key=lambda item: item.name):
            if attribute.name.startswith("."):
                continue
            field = "vector" if attribute.data_type in ("FLOAT_VECTOR", "FLOAT2") else "color" if "COLOR" in attribute.data_type else "value"
            width = {"FLOAT_VECTOR": 3, "FLOAT2": 2, "FLOAT_COLOR": 4, "BYTE_COLOR": 4, "QUATERNION": 4, "FLOAT4X4": 16}.get(attribute.data_type, 1)
            if attribute.data_type in ("QUATERNION", "FLOAT4X4"):
                field = "value"
            values = numpy.zeros(len(attribute.data) * width, dtype=numpy.float64)
            try:
                attribute.data.foreach_get(field, values)
            except (TypeError, RuntimeError, AttributeError):
                continue
            digest.update(f"{attribute.name}|{attribute.domain}|".encode())
            digest.update(values.tobytes())
    return digest.hexdigest()


def main():
    given = sys.argv[sys.argv.index("--") + 1:]
    checkout, folder, out = given[:3]
    repeats = int(given[3]) if len(given) > 3 else 3
    sys.path.insert(0, os.path.join(checkout, "bridge"))
    import bpy
    from blendworks_bridge.core import Handler

    with open(os.path.join(folder, "calls.json"), encoding="utf-8") as handle:
        calls = json.load(handle)
    results = []
    for index, call in enumerate(calls):
        runs = []
        for attempt in range(repeats + (0 if os.environ.get("BLENDWORKS_TIMING_ONLY") == "1" else 1)):
            bpy.ops.wm.open_mainfile(filepath=os.path.join(folder, call["blend"]))
            handler = Handler(tempfile.mkdtemp(prefix="cover-replay-"), allow_python=False, desktop=False)
            profiled = attempt == repeats
            profile = cProfile.Profile() if profiled else None
            started = time.perf_counter()
            if profile is not None:
                profile.enable()
            reply = handler.handle({"cmd": call["cmd"], "args": call["args"]})
            if profile is not None:
                profile.disable()
                profile.dump_stats(f"{os.path.splitext(out)[0]}-{index}-{call['cmd']}.prof")
            else:
                runs.append(time.perf_counter() - started)
            if not reply["ok"]:
                raise RuntimeError(f"{call['cmd']}: {reply['error']['message']}")
        results.append({"cmd": call["cmd"], "fastest": round(min(runs), 3), "runs": [round(value, 3) for value in runs], "scene_digest": scene_digest(bpy)})
    with open(out, "w", encoding="utf-8") as handle:
        json.dump(results, handle, indent=1)
    print("REPLAYED", json.dumps(results))


main()
