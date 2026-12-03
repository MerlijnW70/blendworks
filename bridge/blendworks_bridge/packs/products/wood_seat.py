import math
import random

import numpy
from mathutils import Matrix

from ...core.meshdata import MeshData
from .prop_shapes import board, densified
from .wood_grain import transported_frames

RINGS = 34
OUTLINE_STEP = 0.01
TOOLS = {
    "travisher": {"lane": 0.034, "stroke": (0.06, 0.12), "depth": 0.00025,
                  "source": "travisher sole about 30-40 mm across leaves shallow scoops 0.1-0.3 mm deep along the hollow (Galbert, Chairmaker's Notebook, 2015)"},
    "adze": {"lane": 0.05, "stroke": (0.03, 0.06), "depth": 0.0012, "source": "adze cuts 40-60 mm wide and short, about a millimetre deep, before the travisher (Langsner 1997)"},
    "scraper": {"lane": 0.03, "stroke": (0.08, 0.12), "depth": 0.0, "source": "a card scraper takes the facets off"},
}
SADDLE_SOURCE = ("sit bones 0.12-0.13 m apart (Pheasant, Bodyspace, 1996) about 0.14 m in front of the seat back; Windsor saddles 19-25 mm deep with a pommel "
                 "between the thighs and the front rolled down (Galbert 2015; Langsner, The Chairmaker's Workshop, 1997)")
SIT_BONE_HALF = 0.064
SIT_BONE_FROM_BACK = 0.14


def board_matrix(frame):
    path = numpy.asarray(frame["path"], dtype=float)
    tangent, side, normal = transported_frames(path, frame["up"])[0]
    middle = (path[0] + path[-1]) / 2.0
    return Matrix(((tangent[0], side[0], normal[0], middle[0]), (tangent[1], side[1], normal[1], middle[1]),
                   (tangent[2], side[2], normal[2], middle[2]), (0.0, 0.0, 0.0, 1.0)))


def sawn_board(frame, outline, edge):
    thickness = frame["section"].get("thickness", frame["thickness"])
    data = board([tuple(point) for point in outline], thickness, edge)
    return data.transform(board_matrix(frame) @ Matrix.Translation((0.0, 0.0, -thickness / 2.0)))


def smoothstep(a, b, x):
    t = numpy.clip((x - a) / (b - a), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def saddle_depth(points, rim, bounds, carve):
    (low_x, low_y), (high_x, high_y) = bounds
    x, y = points[:, 0], points[:, 1]
    back = high_y if carve["front"] == "-y" else low_y
    toward_back = 1.0 if carve["front"] == "-y" else -1.0
    sit_y = back - toward_back * SIT_BONE_FROM_BACK
    depth = carve["depth"]
    bowls = numpy.maximum(*[numpy.exp(-((x - side * SIT_BONE_HALF) ** 2) / (2 * 0.062 ** 2) - ((y - sit_y) ** 2) / (2 * 0.085 ** 2)) for side in (-1.0, 1.0)])
    front_y = low_y if carve["front"] == "-y" else high_y
    frontness = smoothstep(0.0, 1.0, (sit_y - y) * toward_back / max(abs(sit_y - front_y), 1e-6))
    thighs = numpy.exp(-((numpy.abs(x) - SIT_BONE_HALF * 1.6) ** 2) / (2 * 0.06 ** 2)) * frontness * 0.55
    pommel = numpy.exp(-(x ** 2) / (2 * 0.03 ** 2)) * frontness
    shape = numpy.maximum(bowls, thighs) * (1.0 - 0.75 * pommel)
    deck = smoothstep(0.0, carve["deck"], rim)
    front_roll = carve["front_drop"] * frontness ** 3 * (1.0 - 0.6 * pommel)
    return depth * shape * numpy.maximum(deck, frontness ** 2) + front_roll * (1.0 - deck * 0.2)


def dish_depth(share, carve):
    s = smoothstep(carve["deck"], 1.0, share)
    return carve["depth"] * numpy.sin(s * math.pi / 2.0)


def carve_depth(points, share, bounds, carve):
    if carve.get("shape", "saddle") == "dish":
        return dish_depth(share, carve)
    return saddle_depth(points, share, bounds, carve)


def tool_marks(points, depth_map, tool, seed):
    spec = TOOLS[tool]
    if spec["depth"] <= 0.0:
        return numpy.zeros(len(points))
    rng = random.Random(f"carve:{seed}")
    lane = spec["lane"]
    shift = rng.uniform(0.0, lane)
    x, y = points[:, 0] + shift, points[:, 1]
    bend = 0.006 * numpy.sin(y * 18.0 + rng.uniform(0.0, math.tau))
    index = numpy.floor((x + bend) / lane)
    across = ((x + bend) / lane) - index - 0.5
    phases = numpy.array([rng.uniform(0.0, 1.0) for _ in range(400)])
    lengths = numpy.array([rng.uniform(*spec["stroke"]) for _ in range(400)])
    key = (index.astype(int) % 400)
    stroke = (y / lengths[key] + phases[key]) % 1.0
    scoop = (1.0 - (2.0 * across) ** 2) * (0.55 + 0.45 * numpy.sin(math.pi * stroke))
    carved = smoothstep(0.0005, 0.003, depth_map)
    return spec["depth"] * scoop * carved


def outline_rings(outline, count):
    loop = numpy.asarray(densified([tuple(p) for p in outline] + [tuple(outline[0])], OUTLINE_STEP)[:-1], dtype=float)
    centre = loop.mean(axis=0)
    fractions = 1.0 - (numpy.arange(count) / count) ** 1.15
    return [centre + (loop - centre) * f for f in fractions], centre, 1.0 - fractions


def carved_board(frame, outline, carve, seed):
    thickness = frame["section"].get("thickness", frame["thickness"])
    top_z, bottom_z = thickness / 2.0, -thickness / 2.0
    edge, bevel = carve["edge"], carve["bevel"]
    rings, centre, rim = outline_rings(outline, RINGS)
    span = numpy.asarray(outline, dtype=float)
    bounds = (span.min(axis=0), span.max(axis=0))
    radius = float(numpy.mean(numpy.linalg.norm(rings[0] - centre, axis=1)))
    inner = [centre + (rings[0] - centre) * (1.0 - edge / radius)] + rings[1:]
    grid = numpy.concatenate(inner + [centre[None, :]])
    rim_share = numpy.concatenate([numpy.full(len(r), share) for r, share in zip(inner, rim)] + [numpy.array([1.0])])
    depth = carve_depth(grid, rim_share, bounds, carve)
    heights = top_z - depth - tool_marks(grid, depth, carve["tool"], seed)
    data = MeshData()
    size = len(rings[0])
    top = [data.vertex((p[0], p[1], h)) for p, h in zip(grid, heights)]
    lip = [data.vertex((p[0], p[1], heights[i] - edge)) for i, p in enumerate(rings[0])]
    wall_z = bottom_z + thickness * carve["bevel_height"]
    wall = [data.vertex((p[0], p[1], min(wall_z, heights[i] - edge * 1.5))) for i, p in enumerate(rings[0])]
    span_y = max(bounds[1][1] - bounds[0][1], 1e-6)
    backness = (rings[0][:, 1] - bounds[0][1]) / span_y if carve["front"] == "-y" else (bounds[1][1] - rings[0][:, 1]) / span_y
    inset = bevel * (1.0 - (1.0 - carve.get("back_bevel", 1.0)) * smoothstep(0.45, 0.85, backness))
    under = centre + (rings[0] - centre) * (1.0 - inset / radius)[:, None]
    floor = [data.vertex((p[0], p[1], bottom_z)) for p in under]
    middle = data.vertex((centre[0], centre[1], bottom_z))
    for ring in range(len(inner) - 1):
        a, b = ring * size, (ring + 1) * size
        for k in range(size):
            n = (k + 1) % size
            data.face([top[a + k], top[a + n], top[b + n], top[b + k]], island=0)
    last = (len(inner) - 1) * size
    for k in range(size):
        n = (k + 1) % size
        data.face([top[last + k], top[last + n], top[-1]], island=0)
        data.face([lip[k], lip[n], top[n], top[k]], island=1)
        data.face([wall[k], wall[n], lip[n], lip[k]], island=1)
        data.face([floor[k], floor[n], wall[n], wall[k]], island=1)
        data.face([middle, floor[n], floor[k]], island=2)
    return data.transform(board_matrix(frame))
