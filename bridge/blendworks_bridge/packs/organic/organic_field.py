import math
import time

import numpy

from ...core.errors import bad_args
from . import organic_native, organic_reference, organic_reference_mesh
from .limits_organic import DEFAULT_CLEARANCE, MOST_VOXELS
from .organic_ops import compiled
from .organic_local import block_ops, planned_blocks
from .organic_neighbours import clip_reports, room_field
from .organic_records import DISPLACE, LOCK_RECORD, REPORT_FIELDS, REPORT_RECORD, Grid, Work
from .organic_refine import detailed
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
        ops, shapes, _, _ = compiled(self.envelope, rough, self.operations)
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

    def run(self, locks=(), neighbours=()):
        grid, out = self.grid()
        engine = organic_native if self.engine == "kernels" else organic_reference
        envelope = self.timed("envelope", lambda: engine.envelope_field(grid, self.envelope.vertices, self.envelope.triangles))
        self.envelope.use_field(grid, envelope)
        inward = self.settings.get("max_in")
        inward = IN_SHARE * self.envelope.depth() if inward is None else inward
        ops, shapes, placed, faces = compiled(self.envelope, grid.step, self.operations)
        margin = self.settings["lock_margin"]
        transition = max(2.0 * grid.step, margin)
        rows = numpy.array([[*point[:3], margin, *point[3:6]] for point in locks] + [[*keep["at"], keep["radius"], 0.0, 0.0, 0.0] for keep in self.settings.get("keep", [])], dtype=float).reshape(-1, LOCK_RECORD)
        limits = numpy.array([out, inward, transition])
        self.neighbours = list(neighbours)
        clearance = self.settings.get("clearance", DEFAULT_CLEARANCE)
        blocks = self.blocks(ops, shapes, grid)
        local = sorted(index for block in blocks for index in block.operations)
        part = [index for index in range(len(ops)) if index not in local]
        room, nearest, reached = self.timed("neighbours", lambda: room_field(engine, grid, self.neighbours, clearance))
        self.reached = reached
        work = Work(ops[part], shapes, rows, limits, room, nearest, len(self.neighbours))
        field, part_report = self.timed("operations", lambda: engine.finish_field(grid, envelope, work))
        report = numpy.zeros((len(ops), work.width))
        report[part] = part_report
        steps = [grid.step] * len(ops)
        self.timed("local", lambda: [self.local_field(engine, block, ops, shapes, rows, limits, grid, report, steps) for block in blocks])
        vertices, triangles = self.timed("mesh", lambda: self.meshed(grid, field))
        vertices, triangles = self.timed("detail", lambda: detailed(vertices, triangles, grid, field, blocks))
        return {"grid": grid, "envelope": envelope, "field": field, "vertices": vertices, "triangles": triangles, "report": report, "placed": placed, "faces": faces,
                "steps": steps, "blocks": blocks, "neighbours": self.neighbours, "clearance": clearance,
                "limits": {"max_out": out, "max_in": inward, "lock_margin": margin, "lock_transition": transition}, "locks": len(rows)}

    def blocks(self, ops, shapes, grid):
        if not self.settings.get("local_fields", True):
            return []
        low, high = self.envelope.bounds()
        return planned_blocks(self.operations, ops, shapes, grid, float((high - low).max()))

    def local_field(self, engine, block, ops, shapes, locks, limits, grid, report, steps):
        block.envelope = engine.envelope_field(block.grid, self.envelope.vertices, self.envelope.triangles)
        rows, owners = block_ops(block, ops, shapes, grid.step)
        room, nearest, _ = room_field(engine, block.grid, self.neighbours, self.settings.get("clearance", DEFAULT_CLEARANCE))
        block.fine, block_report = engine.finish_field(block.grid, block.envelope, Work(rows, shapes, locks, limits, room, nearest, len(self.neighbours)))
        shared = [row for row, owner in enumerate(owners) if owner not in block.operations]
        base = engine.finish_field(block.grid, block.envelope, Work(rows[shared], shapes, locks, limits, room, nearest, len(self.neighbours)))[0]
        block.detail = block.fine - base
        for row, owner in enumerate(owners):
            if owner in block.operations:
                report[owner] = block_report[row]
                steps[owner] = block.step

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


def op_reports(operations, result):
    report, placed, limits = result["report"], result["placed"], result["limits"]
    rows = []
    for index, (op, row) in enumerate(zip(operations, report)):
        step = result["steps"][index]
        entry = {"index": index, "kind": op["kind"], **{name: int(row[k]) if name.startswith("voxels") else round(float(row[k]) * 1000.0, 3) for k, name in enumerate(REPORT_FIELDS)}}
        entry["growth_mm"], entry["cut_mm"] = entry.pop("growth"), entry.pop("cut")
        clipped = []
        if row[2] > 0:
            clipped.append({"by": "lock", "voxels": int(row[2]), "meaning": "part of the change reached a locked connection region and was undone there"})
        if row[3] > limits["max_out"] + step / 2.0:
            clipped.append({"by": "max_out", "beyond_mm": round((row[3] - limits["max_out"]) * 1000.0, 3), "meaning": "the change reached further out than max_out; it was cut off there"})
        if row[4] > limits["max_in"] + step / 2.0:
            clipped.append({"by": "max_in", "beyond_mm": round((row[4] - limits["max_in"]) * 1000.0, 3), "meaning": "the change cut deeper than max_in; it was filled back there"})
        clipped += clip_reports(row, result["steps"][index], result["neighbours"], REPORT_RECORD)
        entry["clipped"] = clipped
        if row[5] == 0:
            entry["warning"] = "the operation changed no voxel: it lies outside the part or is smaller than the voxel size"
        entry["voxel_mm"] = round(result["steps"][index] * 1000.0, 4)
        entry["side"] = {"asked": op.get("side", "outer"), **({"along": [float(value) for value in op["along"]]} if "along" in op else {}), "faces": result["faces"][index]}
        entry["placed"] = {key: [round(float(value), 5) for value in point] if hasattr(point, "__len__") else point for key, point in placed[index].items()}
        rows.append(entry)
    return rows


def local_reports(blocks):
    return [{"operations": block.operations, "voxels": list(block.grid.size), "voxel_mm": round(block.step * 1000.0, 4)} for block in blocks]
