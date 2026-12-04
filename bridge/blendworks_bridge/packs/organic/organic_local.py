import math
from dataclasses import dataclass

import numpy

from .limits_organic import MOST_VOXELS
from .organic_reference import op_bounds
from .organic_records import SMOOTH, Grid

LOCAL_KINDS = ("ridge", "relief", "groove", "socket", "bulge", "pinch")
DETAIL_VOXELS = 3.0
LOCAL_GAIN = 0.75
LOCAL_SHARE = 0.5
SEAM_STEPS = 2.0
GUARD_STEPS = 3
MOST_SMOOTH_ROUNDS = 200
BUDGET_ROUNDS = 32
LEAST_DETAIL = 1e-5


def peak(op, name):
    return op[name] * max(op.get(f"{name}_profile", [1.0]))


def detail_size(op):
    kind = op["kind"]
    if kind == "groove":
        return min(peak(op, "width"), peak(op, "depth"))
    if kind in ("ridge", "relief"):
        return min(peak(op, "width"), peak(op, "height"))
    if kind == "socket":
        return min(min(op.get("radii", [op["radius"]])), op["depth"])
    return min(op["radius"], op["amount"])


def default_voxel(op):
    return max(detail_size(op) / DETAIL_VOXELS, LEAST_DETAIL)


def reach_of(op):
    kind = op["kind"]
    if kind == "groove":
        return peak(op, "depth")
    if kind in ("ridge", "relief"):
        return peak(op, "height")
    if kind == "socket":
        return op["depth"]
    return op["amount"]


@dataclass
class Block:
    low: numpy.ndarray
    high: numpy.ndarray
    step: float
    operations: list
    reach: float
    grid: Grid = None
    seam: float = 0.0
    fine: numpy.ndarray = None
    envelope: numpy.ndarray = None
    detail: numpy.ndarray = None

    def box(self, margin):
        return self.low - margin, self.high + margin


def overlapping(a, b, margin):
    return bool(numpy.all(a.low - margin <= b.high + margin) and numpy.all(b.low - margin <= a.high + margin))


def merged(blocks, margin):
    blocks = list(blocks)
    joined = True
    while joined:
        joined = False
        for i in range(len(blocks)):
            for j in range(i + 1, len(blocks)):
                if overlapping(blocks[i], blocks[j], margin):
                    a, b = blocks[i], blocks.pop(j)
                    blocks[i] = Block(numpy.minimum(a.low, b.low), numpy.maximum(a.high, b.high), min(a.step, b.step), sorted(a.operations + b.operations), max(a.reach, b.reach))
                    joined = True
                    break
            if joined:
                break
    return blocks


def gridded(block, coarse_step):
    seam = SEAM_STEPS * coarse_step
    pad = seam + GUARD_STEPS * block.step
    low, high = block.box(pad)
    size = tuple(int(math.ceil((high[axis] - low[axis]) / block.step)) + 1 for axis in range(3))
    block.grid = Grid(tuple(float(value) for value in low), float(block.step), size)
    block.seam = seam
    return block


def candidates(operations, ops, shapes, coarse, longest):
    found = []
    for index, op in enumerate(operations):
        if op["kind"] not in LOCAL_KINDS:
            continue
        step = float(op.get("voxel", default_voxel(op)))
        if step >= LOCAL_GAIN * coarse.step:
            continue
        low, high = op_bounds(ops[index], shapes.reshape(-1), step)
        if float((high - low).max()) > LOCAL_SHARE * longest:
            continue
        found.append(Block(numpy.asarray(low), numpy.asarray(high), step, [index], reach_of(op) + float(ops[index][1])))
    return found


def within_budget(blocks, coarse, scale):
    blocks = [gridded(Block(b.low, b.high, b.step * scale, b.operations, b.reach), coarse.step) for b in blocks]
    blocks = [b for b in blocks if b.step < LOCAL_GAIN * coarse.step]
    return blocks, coarse.count + sum(b.grid.count for b in blocks)


def planned_blocks(operations, ops, shapes, coarse, longest):
    found = merged(candidates(operations, ops, shapes, coarse, longest), SEAM_STEPS * coarse.step)
    scale = 1.0
    for _ in range(BUDGET_ROUNDS):
        blocks, total = within_budget(found, coarse, scale)
        if total <= MOST_VOXELS:
            return blocks
        scale *= (total / MOST_VOXELS) ** (1.0 / 3.0) * 1.02
    return []


def block_ops(block, ops, shapes, coarse_step):
    low, high = block.grid.origin, numpy.asarray(block.grid.origin) + block.step * (numpy.asarray(block.grid.size) - 1)
    rows, owners = [], []
    for index, op in enumerate(ops):
        op_low, op_high = op_bounds(op, shapes.reshape(-1), block.step)
        if numpy.any(op_high < low) or numpy.any(op_low > high):
            continue
        for row in scaled_smooth(op, coarse_step, block.step):
            rows.append(row)
            owners.append(index)
    return numpy.array(rows, dtype=numpy.float64).reshape(-1, ops.shape[1]), owners


def scaled_smooth(op, coarse_step, step):
    if op[0] != SMOOTH:
        return [op]
    rounds = int(round(op[9] * (coarse_step / step) ** 2))
    rows = []
    while rounds > 0:
        row = op.copy()
        row[9] = min(rounds, MOST_SMOOTH_ROUNDS)
        rounds -= int(row[9])
        rows.append(row)
    return rows
