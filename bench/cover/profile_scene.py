"""Runs one showcase scene and records how long each bridge command takes (wall and process time), with a cProfile of
ground_cover and meadow_fields unless BLENDWORKS_TIMING_ONLY is 1.

Run: blender -b --factory-startup --python bench/cover/profile_scene.py -- <checkout> <scene script> <out dir> <smoke|final>"""
import cProfile
import json
import os
import runpy
import sys
import time

WATCHED = ("ground_cover", "meadow_fields")


def main():
    checkout, script, out, profile = sys.argv[sys.argv.index("--") + 1:][:4]
    sys.path.insert(0, os.path.join(checkout, "bridge"))
    sys.path.insert(0, os.path.join(checkout, "docs", "examples"))
    from blendworks_bridge import Handler

    watched = () if os.environ.get("BLENDWORKS_TIMING_ONLY") == "1" else WATCHED
    profiles = {name: cProfile.Profile() for name in watched}
    times = []
    original = Handler.handle

    def handle(self, request):
        name = request.get("cmd")
        wall, process = time.perf_counter(), time.process_time()
        if name in profiles:
            profiles[name].enable()
        try:
            return original(self, request)
        finally:
            if name in profiles:
                profiles[name].disable()
            times.append((name, round(time.perf_counter() - wall, 3), round(time.process_time() - process, 3)))

    Handler.handle = handle
    os.makedirs(out, exist_ok=True)
    sys.argv = [script, "--", out, "--profile", profile]
    started = time.perf_counter()
    runpy.run_path(script, run_name="__main__")
    total = time.perf_counter() - started
    tag = f"{os.path.splitext(os.path.basename(script))[0]}-{profile}"
    with open(os.path.join(out, f"{tag}.json"), "w", encoding="utf-8") as handle_file:
        json.dump({"total": total, "commands": times}, handle_file)
    for name, profiled in profiles.items():
        if any(entry[0] == name for entry in times):
            profiled.dump_stats(os.path.join(out, f"{tag}-{name}.prof"))
    print("PROFILED", tag, round(total, 1))


main()
