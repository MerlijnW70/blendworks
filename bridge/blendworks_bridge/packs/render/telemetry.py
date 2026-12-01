"""Stage telemetry: wall time, CPU time, peak memory and scene size of each build and render stage, written as JSON."""

import json
import os
import time

from . import process_memory, scene_counts

STAGES = ("terrain", "fields", "scatter", "trees", "forest", "liquids", "sky", "materials", "render")
SCRIPT = "script"
SCENE = "scene"
RESET_COMMAND = "new_scene"
PACK_STAGES = {"terrain": "terrain", "rocks": "terrain", "cover": "fields", "trees": "trees", "forest": "forest",
               "liquids": "liquids", "sky": "sky", "materials": "materials", "render": "camera"}
COMMAND_STAGES = {"scatter": "scatter", "instances": "scatter", "ground_cover": "scatter", "ground_element": "scatter",
                  "shore_stones": "scatter", "compose_camera": "camera", "distant_land": "terrain", "render_final": "render",
                  "render_preview": "render"}
SUFFIX = ".telemetry.json"
KEPT_OPEN = 64
KEPT_EVENTS = 20000
SLOWEST_COMMANDS = 12
GAP_SECONDS = 0.0005
ZERO_COUNTS = {"objects": 0, "instances": 0, "triangles": 0}


def pack_of(command):
    module = command.run.__module__
    return module.split(".packs.")[1].split(".")[0] if ".packs." in module else SCENE


def stage_of(command):
    return COMMAND_STAGES.get(command.name) or PACK_STAGES.get(pack_of(command)) or pack_of(command)


def clock():
    resident, peak = process_memory.resident_and_peak()
    return {"wall": time.perf_counter(), "cpu": time.process_time(), "resident": resident, "peak": peak}


class Recorder:
    def __init__(self, counter=scene_counts.scene_counts):
        self.counter = counter
        self.events = []
        self.reset_at = 0
        self.last = clock()
        self.counting_seconds = 0.0
        self.last_count_seconds = 0.0

    def count_scene(self):
        started = time.perf_counter()
        try:
            counts = self.counter()
        except (RuntimeError, ReferenceError, AttributeError):
            counts = None
        self.last_count_seconds = time.perf_counter() - started
        self.counting_seconds += self.last_count_seconds
        return counts

    def last_built(self):
        return next((event for event in reversed(self.events) if event["stage"] != SCRIPT), None)

    def close_run(self, next_stage):
        built = self.last_built()
        if built is not None and built["scene"] is None and built["stage"] != next_stage and built["wall"] >= self.last_count_seconds:
            built["scene"] = self.count_scene()

    def gap(self, now):
        if now["wall"] - self.last["wall"] > GAP_SECONDS:
            self.append(SCRIPT, SCRIPT, self.last, now, mutated=True)

    def begin(self, command):
        stage = stage_of(command)
        self.gap(clock())
        self.close_run(stage)
        return {"command": command.name, "stage": stage, "started": clock()}

    def end(self, command, token, ok=True):
        if token is None:
            return None
        finished = clock()
        if command.name == RESET_COMMAND:
            self.reset_at = len(self.events)
        self.append(command.name, token["stage"], token["started"], finished, command.mutates, ok)
        self.last = clock()
        return self.events[-1]

    def append(self, name, stage, started, finished, mutated, ok=True):
        if len(self.events) >= KEPT_EVENTS:
            dropped = len(self.events) - KEPT_EVENTS + 1
            del self.events[:dropped]
            self.reset_at = max(0, self.reset_at - dropped)
        self.events.append({"command": name, "stage": stage, "ok": ok, "mutated": mutated,
                            "wall": finished["wall"] - started["wall"], "cpu": finished["cpu"] - started["cpu"],
                            "peak_before": started["peak"], "peak_after": finished["peak"], "resident_after": finished["resident"],
                            "scene": None})

    def summary(self, since_reset=False):
        events = self.events[self.reset_at:] if since_reset else list(self.events)
        built = self.last_built()
        if built is not None and built["scene"] is None:
            built["scene"] = self.count_scene()
        return summarise(events, self.counting_seconds)

    def write_next_to(self, path, since_reset=True):
        target = os.path.splitext(path)[0] + SUFFIX
        with open(target, "w", encoding="utf-8") as handle:
            json.dump(self.summary(since_reset), handle, indent=1)
        return target


def runs(events):
    found = []
    for event in events:
        if found and found[-1][0] == event["stage"]:
            found[-1][1].append(event)
        else:
            found.append((event["stage"], [event]))
    return found


def known_counts(events):
    return next((event["scene"] for event in reversed(events) if event["scene"] is not None), None)


def summarise(events, counting_seconds=0.0):
    stages = {}
    before = dict(ZERO_COUNTS)
    for stage, members in runs(events):
        entry = stages.setdefault(stage, {"stage": stage, "wall_seconds": 0.0, "cpu_seconds": 0.0, "peak_memory_mb": 0.0, "memory_rise_mb": 0.0,
                                          "objects": 0, "instances": 0, "triangles": 0, "added": dict(ZERO_COUNTS), "commands": 0})
        for event in members:
            entry["wall_seconds"] += event["wall"]
            entry["cpu_seconds"] += event["cpu"]
            entry["peak_memory_mb"] = max(entry["peak_memory_mb"], process_memory.mebibytes(event["peak_after"]))
            entry["memory_rise_mb"] += process_memory.mebibytes(max(0, event["peak_after"] - event["peak_before"]))
            entry["commands"] += 0 if stage == SCRIPT else 1
        after = before if stage == SCRIPT else (known_counts(members) or before)
        for key in ZERO_COUNTS:
            entry[key] = after[key]
            entry["added"][key] += after[key] - before[key]
        before = after
    ordered = sorted(stages.values(), key=lambda entry: (entry["stage"] not in STAGES, STAGES.index(entry["stage"]) if entry["stage"] in STAGES else 0, -entry["wall_seconds"]))
    for entry in ordered:
        entry["wall_seconds"] = round(entry["wall_seconds"], 3)
        entry["cpu_seconds"] = round(entry["cpu_seconds"], 3)
        entry["memory_rise_mb"] = round(entry["memory_rise_mb"], 1)
    final = known_counts(events) or dict(ZERO_COUNTS)
    totals = {"wall_seconds": round(sum(event["wall"] for event in events), 3), "cpu_seconds": round(sum(event["cpu"] for event in events), 3),
              "peak_memory_mb": max([entry["peak_memory_mb"] for entry in ordered] or [0.0]), **final}
    return {"stages": ordered, "totals": totals, "commands": slowest(events), "counting_seconds": round(counting_seconds, 3)}


def slowest(events):
    grouped = {}
    for event in events:
        if event["stage"] == SCRIPT:
            continue
        entry = grouped.setdefault(event["command"], {"command": event["command"], "stage": event["stage"], "calls": 0, "wall_seconds": 0.0, "cpu_seconds": 0.0})
        entry["calls"] += 1
        entry["wall_seconds"] += event["wall"]
        entry["cpu_seconds"] += event["cpu"]
    ordered = sorted(grouped.values(), key=lambda entry: -entry["wall_seconds"])[:SLOWEST_COMMANDS]
    for entry in ordered:
        entry["wall_seconds"] = round(entry["wall_seconds"], 3)
        entry["cpu_seconds"] = round(entry["cpu_seconds"], 3)
    return ordered


SESSION = Recorder()
OPEN = []


def begin_command(command):
    OPEN.append(SESSION.begin(command))
    del OPEN[:-KEPT_OPEN]


def opened(name):
    for index in range(len(OPEN) - 1, -1, -1):
        if OPEN[index]["command"] == name:
            return OPEN.pop(index)
    return None


def end_command(command, result, context):
    token = opened(command.name)
    SESSION.end(command, token)
    files = result.get("files") if command.policy.renders and isinstance(result, dict) else None
    main = (files.get("png") or files.get("exr")) if isinstance(files, dict) else None
    if main and token is not None:
        workspace = context.workspace
        result["telemetry"] = workspace.relative(SESSION.write_next_to(workspace.resolve(main)))
