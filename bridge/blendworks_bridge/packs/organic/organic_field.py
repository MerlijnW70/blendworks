import math
import time

import numpy

from ...core.errors import bad_args
from . import organic_native, organic_reference, organic_reference_mesh
from .limits_organic import MOST_VOXELS
from .organic_ops import compiled
from .organic_records import DISPLACE, LOCK_RECORD, REPORT_FIELDS, Grid, Work
from .organic_surface import Envelope

GUARD_VOXELS = 4
OUT_SHARE = 0.35
IN_SHARE = 0.5
SLACK_SHARE = 0.05
ENGINES = ("auto", "kernels", "python")


def engine_of(requested):
    if requested == "python":
        return "python"
    if organic_native.core() is not None:
        return "kernels"
    if requested == "kernels":
        raise RuntimeError("the native kernel library with the organic kernels is not built; run npm run build")
    return "python"


def planned(low, high, resolution, padding):
    extent = numpy.asarray(high, dtype=float) - numpy.asarray(low, dtype=float)
    longest = float(extent.max())
    step = (longest + 2.0 * padding) / (resolution - 1 - 2 * GUARD_VOXELS)
    pad = padding + GUARD_VOXELS * step
    size = tuple(int(math.ceil((extent[axis] + 2.0 * pad) / step)) + 1 for axis in range(3))
    return Grid(tuple(float(value) for value in numpy.asarray(low) - pad), float(step), size)


def default_out(envelope, max_out):
    low, high = envelope.bounds()
    return max_out if max_out is not None else OUT_SHARE * float((high - low).max())


class Finish:
    def __init__(self, vertices, triangles, operations, settings):
        self.envelope = Envelope(vertices, triangles)
        self.operations = operations
        self.settings = settings
        self.engine = engine_of(settings.get("engine", "auto"))
        self.seconds = {}

    def timed(self, name, work):
        began = time.process_time()
        result = work()
        self.seconds[name] = round(time.process_time() - began, 3)
        return result

    def grid(self):
        low, high = self.envelope.bounds()
        out = default_out(self.envelope, self.settings.get("max_out"))
        rough = float((high - low).max()) / self.settings["resolution"]
        ops, shapes, _ = compiled(self.envelope, rough, self.operations)
        slack = SLACK_SHARE * float((high - low).max())
        for op in ops:
            if op[0] == DISPLACE:
                reach = abs(op[8]) + op[7]
                box = (op[4:7] - reach, op[4:7] + reach)
            else:
                box = organic_reference.op_bounds(op, shapes.reshape(-1), rough)
            low = numpy.minimum(low, numpy.maximum(box[0] - slack, low - out))
            high = numpy.maximum(high, numpy.minimum(box[1] + slack, high + out))
        grid = planned(low, high, self.settings["resolution"], 0.0)
        if grid.count > MOST_VOXELS:
            fits = int(self.settings["resolution"] * (MOST_VOXELS / grid.count) ** (1.0 / 3.0))
            raise bad_args(f"resolution {self.settings['resolution']} makes a field of {grid.count} voxels, more than {int(MOST_VOXELS)}; use at most {fits} for this part")
        return grid, out

    def run(self, locks=()):
        grid, out = self.grid()
        engine = organic_native if self.engine == "kernels" else organic_reference
        envelope = self.timed("envelope", lambda: engine.envelope_field(grid, self.envelope.vertices, self.envelope.triangles))
        self.envelope.use_field(grid, envelope)
        inward = self.settings.get("max_in")
        inward = IN_SHARE * self.envelope.depth() if inward is None else inward
        ops, shapes, placed = compiled(self.envelope, grid.step, self.operations)
        margin = self.settings["lock_margin"]
        transition = max(2.0 * grid.step, margin)
        rows = numpy.array([[*point[:3], margin, *point[3:6]] for point in locks] + [[*keep["at"], keep["radius"], 0.0, 0.0, 0.0] for keep in self.settings.get("keep", [])], dtype=float).reshape(-1, LOCK_RECORD)
        work = Work(ops, shapes, rows, numpy.array([out, inward, transition]))
        field, report = self.timed("operations", lambda: engine.finish_field(grid, envelope, work))
        vertices, triangles = self.timed("mesh", lambda: self.meshed(grid, field))
        return {"grid": grid, "envelope": envelope, "field": field, "vertices": vertices, "triangles": triangles, "report": report, "placed": placed,
                "limits": {"max_out": out, "max_in": inward, "lock_margin": margin, "lock_transition": transition}, "locks": len(rows)}

    def meshed(self, grid, field):
        if self.engine == "python":
            return organic_reference_mesh.iso_mesh(grid, field)
        crossing = crossing_cubes(field)
        return organic_native.iso_mesh(grid, field, max(64, 7 * crossing), max(64, 12 * crossing))


def crossing_cubes(field):
    inside = field < 0.0
    corners = [inside[z:z + inside.shape[0] - 1, y:y + inside.shape[1] - 1, x:x + inside.shape[2] - 1] for z in (0, 1) for y in (0, 1) for x in (0, 1)]
    count = sum(corner.astype(numpy.int8) for corner in corners)
    return int(((count > 0) & (count < 8)).sum())


def op_reports(operations, report, placed, limits, step):
    rows = []
    for index, (op, row) in enumerate(zip(operations, report)):
        entry = {"index": index, "kind": op["kind"], **{name: int(row[k]) if name.startswith("voxels") else round(float(row[k]) * 1000.0, 3) for k, name in enumerate(REPORT_FIELDS)}}
        entry["growth_mm"], entry["cut_mm"] = entry.pop("growth"), entry.pop("cut")
        clipped = []
        if row[2] > 0:
            clipped.append({"by": "lock", "voxels": int(row[2]), "meaning": "part of the change reached a locked connection region and was undone there"})
        if row[3] > limits["max_out"] + step / 2.0:
            clipped.append({"by": "max_out", "beyond_mm": round((row[3] - limits["max_out"]) * 1000.0, 3), "meaning": "the change reached further out than max_out; it was cut off there"})
        if row[4] > limits["max_in"] + step / 2.0:
            clipped.append({"by": "max_in", "beyond_mm": round((row[4] - limits["max_in"]) * 1000.0, 3), "meaning": "the change cut deeper than max_in; it was filled back there"})
        entry["clipped"] = clipped
        if row[5] == 0:
            entry["warning"] = "the operation changed no voxel: it lies outside the part or is smaller than the voxel size"
        entry["placed"] = {key: [round(float(value), 5) for value in point] if hasattr(point, "__len__") else point for key, point in placed[index].items()}
        rows.append(entry)
    return rows
