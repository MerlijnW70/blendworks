import math
import random

from mathutils import Vector

from .prop_shapes import aligned, fillet, turned

TURNING_SEGMENTS = 32
HAND_ERROR = 0.025
DETAIL_ROUND = 0.1
DETAIL_ROUND_SOURCE = "a skew and a spindle gouge leave beads, rings and coves crisp, their quirks and fillets rounded only 1-3 mm (Raffan, Turning Wood, 2008); here a tenth of the largest radius"
TURNINGS = {
    "vase_ring_taper": {
        "stations": [(0.0, 0.5), (0.34, 0.82), (0.36, 0.74), (0.385, 0.98), (0.41, 0.74), (0.45, 0.6), (0.66, 1.0), (0.83, 0.52), (0.87, 0.78), (0.91, 0.62), (1.0, 0.66)],
        "source": "Philadelphia baluster leg: taper, ring, vase and collar at the heights of Pesuit 2005 figs. 1, 11, 12, read off the photographs; the neck under the vase and the collar's neck are about half the vase, the foot half of it (De Young sack-back, 1780-1800)",
    },
    "bamboo": {
        "stations": [(0.0, 0.72), (0.3, 0.86), (0.31, 0.74), (0.33, 0.86), (0.64, 0.95), (0.65, 0.8), (0.67, 0.95), (1.0, 1.0)],
        "source": "bamboo-turned Windsor leg with scored nodes at thirds (Evans, American Windsor Chairs, 1996)",
    },
    "swelled": {
        "stations": [(0.0, 0.62), (0.3, 0.88), (0.5, 1.0), (0.7, 0.88), (1.0, 0.62)],
        "source": "swelled side stretcher and rung, thickest at the middle where it bends most (Langsner, The Chairmaker's Workshop, 1997)",
    },
    "medial": {
        "stations": [(0.0, 0.55), (0.3, 0.76), (0.4, 0.92), (0.42, 0.82), (0.5, 1.0), (0.58, 0.82), (0.6, 0.92), (0.7, 0.76), (1.0, 0.55)],
        "source": "Windsor medial stretcher with a central bulb between rings (Pesuit 2005 fig. 1, De Young sack-back)",
    },
    "baluster_post": {
        "stations": [(0.0, 0.62), (0.12, 0.66), (0.16, 0.85), (0.2, 0.66), (0.45, 1.0), (0.72, 0.56), (0.8, 0.72), (0.86, 0.58), (1.0, 0.55)],
        "source": "Windsor arm post: a small vase between rings (Pesuit 2005 figs. 1, 26)",
    },
    "spindle": {
        "stations": [(0.0, 0.62), (0.3, 1.0), (0.65, 0.86), (1.0, 0.58)],
        "source": "Windsor back spindle swelling a third of the way up, tapering to the bow (Galbert, Chairmaker's Notebook, 2015)",
    },
    "post": {
        "stations": [(0.0, 0.92), (0.9, 1.0), (0.93, 1.0), (0.945, 0.72), (0.965, 1.02), (0.985, 0.9), (1.0, 0.45)],
        "source": "post-and-rung chair post, near cylindrical, with a turned ball finial on the back posts (Alexander, Make a Chair from a Tree, 1978; proportions estimated)",
    },
    "cylinder": {"stations": [(0.0, 1.0), (1.0, 1.0)], "source": "straight cylinder"},
}


def stations_of(name, stations):
    if stations:
        return [(float(t), float(r)) for t, r in stations]
    if name not in TURNINGS:
        raise ValueError(f"no turning {name}; use one of {', '.join(TURNINGS)} or give stations")
    return TURNINGS[name]["stations"]


def hand_turned(stations, seed):
    rng = random.Random(f"turning:{seed}")
    return [(t, r * (1.0 + rng.uniform(-HAND_ERROR, HAND_ERROR))) for t, r in stations]


def turning_profile(stations, length, radius):
    points = [(0.0, 0.0)]
    for t, r in stations:
        points.append((max(r * radius, 1e-4), t * length))
    points.append((0.0, length))
    radii = [0.0] + [min(radius * DETAIL_ROUND, length * 0.02)] * len(stations) + [0.0]
    radii[1] = radii[-2] = min(radius * 0.08, 0.0015)
    return fillet(points, radii, closed=False)


def turned_between(start, end, diameter, stations, seed, segments=TURNING_SEGMENTS):
    a, b = Vector(start), Vector(end)
    length = (b - a).length
    if length <= 0.0:
        raise ValueError("a turning needs two different ends")
    profile = turning_profile(hand_turned(stations, seed), length, diameter / 2.0)
    return aligned(turned(profile, segments), a, b)


def faceted(data, start, end, up, spans):
    a, b = Vector(start), Vector(end)
    axis = (b - a).normalized()
    length = (b - a).length
    normal = Vector(up) - axis * Vector(up).dot(axis)
    normal = normal.normalized() if normal.length > 1e-9 else axis.orthogonal().normalized()
    side = axis.cross(normal)
    for index, vertex in enumerate(data.verts):
        offset = Vector(vertex) - a
        along = offset.dot(axis)
        radial = offset - axis * along
        if radial.length < 1e-9:
            continue
        for low, high, sides in spans:
            if low * length - 1e-9 <= along <= high * length + 1e-9:
                sector = math.tau / sides
                angle = math.atan2(radial.dot(side), radial.dot(normal))
                local = (angle + sector / 2.0) % sector - sector / 2.0
                data.verts[index] = a + axis * along + radial / math.cos(local)
                break
    return data
