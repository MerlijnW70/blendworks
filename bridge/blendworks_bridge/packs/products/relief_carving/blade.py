import math
from dataclasses import dataclass

import numpy

from .booleans import MODELLED, WALL
from .limits import FACET_DEPTH

DENSE = 240
OUTLINE_SAMPLES = 48
COLUMNS_PER_FACET = 3
TURN_STEP = math.radians(10.0)
LEAST_ROWS = 6


@dataclass
class Blade:
    start: tuple
    angle: float
    length: float
    width: float
    base_z: float
    crest_z: float
    tip_z: float
    crest_at: float = 0.5
    widest_at: float = 0.55
    tip: str = "round"
    curl: float = 1.8
    crown: float = 0.35
    bend: float = 0.0
    floor_z: float = -1.0
    ceiling_z: float = 0.0
    base_round: bool = True


@dataclass
class Tooling:
    gouge_radius: float
    gouge_width: float
    step: float
    draft: float
    bottom_z: float
    ground_z: float
    turn: float = TURN_STEP


def spine(blade, u):
    direction = numpy.array([math.cos(blade.angle), math.sin(blade.angle)])
    side = numpy.array([-direction[1], direction[0]])
    centre = numpy.asarray(blade.start, dtype=float)[None, :] + numpy.outer(u * blade.length, direction) + numpy.outer(blade.bend * blade.length * u * u, side)
    tangent = direction[None, :] * blade.length + numpy.outer(2.0 * blade.bend * blade.length * u, side)
    tangent = tangent / numpy.linalg.norm(tangent, axis=1)[:, None]
    normal = numpy.stack([-tangent[:, 1], tangent[:, 0]], axis=1)
    return centre, normal


def half_width(blade, u):
    u = numpy.asarray(u, dtype=float)
    rise = numpy.clip(u / blade.widest_at, 0.0, 1.0)
    base = numpy.sin(rise * math.pi / 2.0) ** (0.6 if blade.base_round else 1.0)
    fall = numpy.clip((u - blade.widest_at) / (1.0 - blade.widest_at), 0.0, 1.0)
    tip = numpy.sqrt(numpy.clip(1.0 - fall * fall, 0.0, 1.0)) if blade.tip == "round" else (1.0 - fall) ** 0.85
    return blade.width * numpy.where(u <= blade.widest_at, base, tip)


def centre_height(blade, u):
    u = numpy.asarray(u, dtype=float)
    rise = blade.crest_z - (blade.crest_z - blade.base_z) * (1.0 - numpy.clip(u / blade.crest_at, 0.0, 1.0)) ** 2
    fall = blade.crest_z - (blade.crest_z - blade.tip_z) * numpy.clip((u - blade.crest_at) / (1.0 - blade.crest_at), 0.0, 1.0) ** blade.curl
    return numpy.where(u <= blade.crest_at, rise, fall)


def outline_points(blade):
    u = numpy.linspace(0.0, 1.0, OUTLINE_SAMPLES)
    centre, normal = spine(blade, u)
    width = half_width(blade, u)[:, None]
    return numpy.concatenate([centre + normal * width, (centre - normal * width)[::-1]])


def facet_count(blade, tooling):
    return max(1, int(round(2.0 * blade.width / tooling.gouge_width)))


def surface(blade, tooling, u, w):
    z = centre_height(blade, u)
    rise = numpy.maximum(z - blade.floor_z, 0.0)
    z = z - blade.crown * rise * w * w
    facets = facet_count(blade, tooling)
    span = 2.0 * half_width(blade, u) / facets
    position = (w + 1.0) / 2.0 * facets
    offset = (position - numpy.floor(numpy.minimum(position, facets - 1e-9)) - 0.5) * span
    radius = tooling.gouge_radius
    edge = numpy.minimum(span / 2.0, radius * 0.999)
    cut = numpy.sqrt(numpy.maximum(radius * radius - offset * offset, 0.0)) - numpy.sqrt(radius * radius - edge * edge)
    deepest = radius - numpy.sqrt(radius * radius - edge * edge)
    cut = cut * numpy.minimum(1.0, FACET_DEPTH / numpy.maximum(deepest, 1e-12))
    return numpy.clip(z - numpy.maximum(cut, 0.0), blade.floor_z, blade.ceiling_z)


def row_positions(blade, tooling):
    u = numpy.linspace(0.0, 1.0, DENSE)
    z = centre_height(blade, u)
    width = half_width(blade, u)
    ds = blade.length / (DENSE - 1)
    slope = numpy.arctan2(numpy.gradient(z), ds)
    flare = numpy.arctan2(numpy.gradient(width), ds)
    turning = numpy.abs(numpy.gradient(slope)) + numpy.abs(numpy.gradient(flare))
    density = ds / tooling.step + turning / tooling.turn
    measure = numpy.concatenate([[0.0], numpy.cumsum((density[1:] + density[:-1]) / 2.0)])
    count = max(LEAST_ROWS, int(math.ceil(measure[-1])))
    targets = numpy.linspace(0.0, measure[-1], count + 2)[1:-1]
    return numpy.interp(targets, measure, u)


def blade_mesh(blade, tooling):
    rows = row_positions(blade, tooling)
    columns = COLUMNS_PER_FACET * facet_count(blade, tooling)
    w = numpy.linspace(-1.0, 1.0, columns + 1)
    centre, normal = spine(blade, rows)
    width = half_width(blade, rows)
    flat = centre[:, None, :] + normal[:, None, :] * (width[:, None, None] * w[None, :, None])
    heights = surface(blade, tooling, numpy.repeat(rows, columns + 1), numpy.tile(w, len(rows))).reshape(len(rows), columns + 1)
    ends, _ = spine(blade, numpy.array([0.0, 1.0]))
    pole_z = surface(blade, tooling, numpy.array([0.0, 1.0]), numpy.zeros(2))
    top = numpy.concatenate([numpy.column_stack([flat.reshape(-1, 2), heights.ravel()]), numpy.column_stack([ends, pole_z])])
    return closed_relief(top, len(rows), columns, tooling)


def grid_index(row, column, columns):
    return row * (columns + 1) + column


def closed_relief(top, rows, columns, tooling):
    first, last = rows * (columns + 1), rows * (columns + 1) + 1
    triangles = []
    for row in range(rows - 1):
        for column in range(columns):
            a, b = grid_index(row, column, columns), grid_index(row, column + 1, columns)
            c, d = grid_index(row + 1, column + 1, columns), grid_index(row + 1, column, columns)
            triangles += [(a, b, c), (a, c, d)]
    for column in range(columns):
        triangles.append((first, grid_index(0, column + 1, columns), grid_index(0, column, columns)))
        triangles.append((last, grid_index(rows - 1, column, columns), grid_index(rows - 1, column + 1, columns)))
    triangles = [oriented_up(top, triangle) for triangle in triangles]
    ring = [first] + [grid_index(row, 0, columns) for row in range(rows)] + [last] + [grid_index(row, columns, columns) for row in reversed(range(rows))]
    return walled(top, triangles, ring, tooling)


def oriented_up(points, triangle):
    a, b, c = (points[index] for index in triangle)
    area = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
    return triangle if area > 0.0 else (triangle[0], triangle[2], triangle[1])


def outward_normals(ring_points):
    following = numpy.roll(ring_points, -1, axis=0)
    previous = numpy.roll(ring_points, 1, axis=0)
    tangent = following - previous
    normal = numpy.stack([tangent[:, 1], -tangent[:, 0]], axis=1)
    return normal / numpy.maximum(numpy.linalg.norm(normal, axis=1), 1e-15)[:, None]


def signed_area(points):
    x, y = points[:, 0], points[:, 1]
    return 0.5 * float(numpy.sum(x * numpy.roll(y, -1) - numpy.roll(x, -1) * y))


def walled(top, triangles, ring, tooling):
    if signed_area(top[ring, :2]) < 0.0:
        ring = list(reversed(ring))
    rim = top[ring]
    slope = math.tan(math.radians(tooling.draft))
    normals = outward_normals(rim[:, :2])
    foot = numpy.column_stack([rim[:, :2] + normals * (numpy.maximum(rim[:, 2] - tooling.bottom_z, 0.0) * slope)[:, None], numpy.full(len(ring), tooling.bottom_z)])
    grounded = rim[:, :2] + normals * (numpy.maximum(rim[:, 2] - tooling.ground_z, 0.0) * slope)[:, None]
    base = len(top)
    faces = [tuple(triangle) for triangle in triangles]
    count = len(ring)
    for index in range(count):
        following = (index + 1) % count
        faces.append((ring[index], base + index, base + following))
        faces.append((ring[index], base + following, ring[following]))
    faces.append(tuple(base + index for index in reversed(range(count))))
    kinds = [MODELLED] * len(triangles) + [WALL] * (2 * count) + [MODELLED]
    return numpy.concatenate([top, foot]), faces, kinds, grounded
