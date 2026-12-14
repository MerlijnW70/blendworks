import math
import random

import numpy

from .booleans import GROUND, WALL
from .limits import PUNCH_CELL, PUNCH_DEPTH, SCALLOP_DEPTH, STROKE_LENGTH, SWEEP_ARC

LIFT = 0.002
SINK = 0.002
GROUND_SAMPLES = 8
ENTRY_SHARE = 0.25
EXIT_SHARE = 0.6
ROW_SHARE = 0.8
STEP_SHARE = 0.55
JITTER = 0.1
STROKE_TURN = math.radians(6.0)


def gouge_radius(gouge):
    return gouge["width"] / (2.0 * math.sin(math.radians(SWEEP_ARC[gouge["sweep"]]) / 2.0))


def prism(field, depth, draft, bottom):
    slope = math.tan(math.radians(draft))
    top = field.outline(LIFT * slope)
    low = field.outline(-(depth + bottom) * slope)
    count = len(top)
    verts = numpy.concatenate([numpy.column_stack([top, numpy.full(count, LIFT)]), numpy.column_stack([low, numpy.full(count, -depth - bottom)])])
    faces = [tuple(range(count)), tuple(count + index for index in reversed(range(count)))]
    for index in range(count):
        following = (index + 1) % count
        faces.append((index, count + index, count + following, following))
    return verts, faces, [GROUND, GROUND] + [WALL] * count


def scoops(field, depth, gouge, seed):
    radius = gouge_radius(gouge)
    spacing = min(gouge["width"], 2.0 * math.sqrt(2.0 * radius * SCALLOP_DEPTH))
    low, high = field.bounds(depth + 2.0 * SINK)
    rng = random.Random(f"ground:{seed}")
    length = sum(STROKE_LENGTH) / 2.0 * gouge["width"]
    made = []
    for row, y in enumerate(numpy.arange(low[1] - spacing, high[1] + spacing, spacing * ROW_SHARE)):
        for x in numpy.arange(low[0] - length + (row % 2) * length * STEP_SHARE / 2.0, high[0] + length, length * STEP_SHARE):
            made.append((x + rng.uniform(-JITTER, JITTER) * length, y + rng.uniform(-JITTER, JITTER) * spacing, rng.uniform(-STROKE_TURN, STROKE_TURN),
                         rng.uniform(*STROKE_LENGTH) * gouge["width"]))
    return made, radius, spacing


def scallops(field, depth, gouge, seed, detail):
    made, radius, spacing = scoops(field, depth, gouge, seed)
    low, high = field.bounds(depth + 2.0 * SINK)
    step = spacing / GROUND_SAMPLES * detail
    xs = numpy.arange(low[0], high[0] + step, step)
    ys = numpy.arange(low[1], high[1] + step, step)

    def height(x, y):
        cut = numpy.zeros(len(ys) * len(xs))
        for cx, cy, turn, length in made:
            reach = length / 2.0
            columns = slice(max(0, int((cx - reach - xs[0]) / step)), max(0, int((cx + reach - xs[0]) / step) + 2))
            rows = slice(max(0, int((cy - reach - ys[0]) / step)), max(0, int((cy + reach - ys[0]) / step) + 2))
            gx, gy = numpy.meshgrid(xs[columns], ys[rows])
            if not gx.size:
                continue
            dx, dy = gx - cx, gy - cy
            along = dx * math.cos(turn) + dy * math.sin(turn)
            across = -dx * math.sin(turn) + dy * math.cos(turn)
            travelled = along + reach
            ramp = numpy.clip(travelled / (ENTRY_SHARE * length), 0.0, 1.0) * numpy.sqrt(numpy.clip((2.0 * reach - travelled) / (2.0 * reach * EXIT_SHARE), 0.0, 1.0))
            arc = SCALLOP_DEPTH - (radius - numpy.sqrt(numpy.maximum(radius * radius - across * across, 0.0)))
            index = (numpy.arange(len(ys))[rows][:, None] * len(xs) + numpy.arange(len(xs))[columns][None, :]).ravel()
            cut[index] = numpy.maximum(cut[index], (ramp * numpy.maximum(arc, 0.0)).ravel())
        return -depth + SCALLOP_DEPTH / 2.0 - cut

    return xs, ys, height, False


def punched(field, depth):
    low, high = field.bounds(depth + 2.0 * SINK)
    xs = numpy.arange(low[0], high[0] + PUNCH_CELL, PUNCH_CELL)
    ys = numpy.arange(low[1], high[1] + PUNCH_CELL, PUNCH_CELL)

    def height(x, y):
        return -depth + PUNCH_DEPTH / 2.0 + numpy.zeros_like(x)

    return xs, ys, height, True


def slab(xs, ys, height, centred, floor):
    gx, gy = numpy.meshgrid(xs, ys)
    nx, ny = len(xs), len(ys)
    top = numpy.column_stack([gx.ravel(), gy.ravel(), height(gx.ravel(), gy.ravel())])
    faces = []
    extra = []
    for j in range(ny - 1):
        for i in range(nx - 1):
            a, b, c, d = j * nx + i, j * nx + i + 1, (j + 1) * nx + i + 1, (j + 1) * nx + i
            if centred:
                middle = len(top) + len(extra)
                extra.append(((xs[i] + xs[i + 1]) / 2.0, (ys[j] + ys[j + 1]) / 2.0, 0.0))
                faces += [(a, b, middle), (b, c, middle), (c, d, middle), (d, a, middle)]
            else:
                faces += [(a, b, c), (a, c, d)] if (i + j) % 2 == 0 else [(a, b, d), (b, c, d)]
    if extra:
        extra = numpy.array(extra)
        extra[:, 2] = top[0, 2] - PUNCH_DEPTH
        top = numpy.concatenate([top, extra])
    ring = [index for index in range(nx)] + [j * nx + nx - 1 for j in range(1, ny)] + [(ny - 1) * nx + i for i in reversed(range(nx - 1))] + [j * nx for j in reversed(range(1, ny - 1))]
    base = len(top)
    bottom = numpy.column_stack([top[ring, 0], top[ring, 1], numpy.full(len(ring), floor)])
    count = len(ring)
    for index in range(count):
        following = (index + 1) % count
        faces.append((ring[following], ring[index], base + index, base + following))
    faces.append(tuple(base + index for index in reversed(range(count))))
    return numpy.concatenate([top, bottom]), faces, [GROUND] * len(faces)


def ground_solid(field, depth, ground, gouge, seed, detail):
    if ground == "smooth":
        return None
    xs, ys, height, centred = scallops(field, depth, gouge, seed, detail) if ground == "gouged" else punched(field, depth)
    return slab(xs, ys, height, centred, -depth - 2.0 * SINK)
