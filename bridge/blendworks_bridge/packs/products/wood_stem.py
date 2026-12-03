import math
import random

import numpy

LOBES = {2: (0.03, 0.08), 3: (0.015, 0.045), 4: (0.008, 0.025), 5: (0.005, 0.015)}
LOBE_SWAY = (0.6, 1.5)
LOBE_DRIFT = 3.0
LOBE_SWELL = 0.8
LOBE_SOURCE = ("estimate: hardwood stems are out of round by several per cent, mostly oval with three- to five-lobed parts from reaction wood, root "
               "buttresses and the flutes of walnut and elm, and the lobes drift and swell along the stem (after stem cross-sections in Husch, Beers and "
               "Kershaw, Forest Mensuration, 2003)")
SWELLINGS_PER_METRE = (1.2, 2.6)
SWELLING_HEIGHT = (0.04, 0.12)
SWELLING_LENGTH = (0.1, 0.25)
SWELLING_SPREAD = (2.0, 6.0)
BRANCH_ANGLE = (50.0, 75.0)
BRANCH_RADIUS = (0.006, 0.018)
BRANCH_REACH = (0.35, 1.0)
SWELLING_SOURCE = ("estimate: every branch the stem carried leaves a knot running from the pith up and out at 50-75 degrees to the axis, and the wood "
                   "that grew over it swells the surface by 4-12 per cent over 20-50 cm; branches self-prune, so a knot ends where the stem grew over "
                   "the stub (Hoadley, Understanding Wood, 2000; Panshin and de Zeeuw, Textbook of Wood Technology, 1980)")
BUTT_CHANCE = 0.7
BUTT_FLARE = (0.15, 0.4)
FLARE_LENGTH = (0.3, 0.6)
STUMP = (0.2, 0.5)
FLARE_SOURCE = ("butt logs flare towards the root: the stump is 15-40 % wider than the stem a metre up and the swelling fades over half a metre "
                "(Husch, Beers and Kershaw, Forest Mensuration, 2003, on butt swell; estimates of the decay length); table slabs come mostly from butt logs, the widest and most figured part of the stem (estimate after slab sawyers)")
SWEEP = (0.004, 0.012)
SWEEP_SOURCE = ("sawlogs bow sideways: 2-7 cm of sweep over a 2.5 m log is common and graded down only beyond that (Rast, Sonderman and Gammon, A Guide "
                "to Hardwood Log Grading, USDA Forest Service NE-GTR-1, 1973); the bow grows with the square of the length")
TAPER = (0.005, 0.025)
STEM_SOURCES = (LOBE_SOURCE, SWELLING_SOURCE, FLARE_SOURCE, SWEEP_SOURCE)
SCALE_ANGLES = 72
SCALE_STEP = 0.01
RING_FOLLOW = 1.0
KNOT_GRAIN_REACH = 2.6
KNOT_GRAIN_LIFT = 1.4
FAR = 1.0
LIVE_TOLERANCE = 0.0008


def stem_spec(length, seed):
    rng = random.Random(f"stem:{seed}")
    lobes = [[k, rng.uniform(*span), rng.uniform(0.0, math.tau), rng.uniform(-LOBE_DRIFT, LOBE_DRIFT), rng.uniform(*LOBE_SWAY), rng.uniform(0.0, math.tau)]
             for k, span in LOBES.items()]
    top = rng.choice((-1.0, 1.0))
    butt = rng.random() < BUTT_CHANCE
    stump = rng.uniform(*STUMP)
    flare = [rng.uniform(*BUTT_FLARE), rng.uniform(*FLARE_LENGTH), stump] if butt else [0.0, 1.0, 0.0]
    reach = length + 0.4
    count = max(1, int(round(reach * rng.uniform(*SWELLINGS_PER_METRE))))
    swellings = []
    for _ in range(count):
        swellings.append({"along": rng.uniform(-0.2, length + 0.2), "angle": rng.uniform(0.0, math.tau), "height": rng.uniform(*SWELLING_HEIGHT),
                          "length": rng.uniform(*SWELLING_LENGTH), "spread": rng.uniform(*SWELLING_SPREAD), "rise": math.radians(rng.uniform(*BRANCH_ANGLE)),
                          "knot": rng.uniform(*BRANCH_RADIUS), "reach": rng.uniform(*BRANCH_REACH)})
    turn = rng.uniform(0.0, math.tau)
    sag = rng.uniform(*SWEEP) * length * length
    return {"lobes": lobes, "swellings": swellings, "flare": flare, "top": top, "length": length, "taper": rng.uniform(*TAPER),
            "sweep": [sag * math.cos(turn), sag * math.sin(turn)], "scale": 1.0}


def height_of(stem, along):
    along = numpy.asarray(along, dtype=float)
    return along if stem["top"] > 0 else stem["length"] - along


def shape(stem, theta, along):
    theta, along = numpy.broadcast_arrays(numpy.asarray(theta, dtype=float), numpy.asarray(along, dtype=float))
    lobed = numpy.ones_like(theta)
    for k, amount, phase, drift, sway, sway_phase in stem["lobes"]:
        swell = 1.0 + LOBE_SWELL * numpy.sin(math.tau * along / sway + sway_phase)
        lobed = lobed + amount * swell * numpy.cos(k * theta + phase + drift * along)
    height = height_of(stem, along)
    amount, decay, stump = stem["flare"]
    flared = 1.0 + amount * numpy.exp(-(numpy.maximum(height, 0.0) + stump) / max(decay, 1e-3))
    bumps = numpy.ones_like(theta)
    for swelling in stem["swellings"]:
        facing = numpy.maximum(numpy.cos(theta - swelling["angle"]), 0.0) ** swelling["spread"]
        bumps = bumps + swelling["height"] * facing * numpy.exp(-((along - swelling["along"]) / swelling["length"]) ** 2)
    tapered = 1.0 - stem["taper"] * height
    return lobed * flared * bumps * tapered


def scaled_stem(stem):
    theta = numpy.linspace(0.0, math.tau, SCALE_ANGLES, endpoint=False)
    along = numpy.linspace(0.0, stem["length"], max(2, int(math.ceil(stem["length"] / SCALE_STEP)) + 1))
    grid_theta, grid_along = numpy.meshgrid(theta, along)
    return dict(stem, scale=1.0 / float(shape(stem, grid_theta, grid_along).max()))


def stem_radius(stem, radius, theta, along):
    return radius * stem["scale"] * shape(stem, theta, along)


def sweep_offset(stem, along):
    along = numpy.asarray(along, dtype=float)
    length = max(stem["length"], 1e-6)
    t = along / length
    bow = 4.0 * t * (1.0 - t)
    return numpy.stack([bow * stem["sweep"][0], bow * stem["sweep"][1]], axis=-1)


def turned(stem, delta):
    cos, sin = math.cos(delta), math.sin(delta)
    su, sv = stem["sweep"]
    return dict(stem, lobes=[[k, a, phase + k * delta, drift, sway, p] for k, a, phase, drift, sway, p in stem["lobes"]],
                swellings=[dict(s, angle=s["angle"] - delta) for s in stem["swellings"]], sweep=[su * cos + sv * sin, -su * sin + sv * cos])


def branches(stem, radius):
    out = []
    for swelling in stem["swellings"]:
        surface = radius * stem["scale"] * (1.0 + swelling["height"])
        rise = swelling["rise"]
        start = swelling["along"] - stem["top"] * surface / math.tan(rise)
        direction = numpy.array([stem["top"] * math.cos(rise), math.sin(rise) * math.cos(swelling["angle"]), math.sin(rise) * math.sin(swelling["angle"])])
        out.append({"start": numpy.array([start, 0.0, 0.0]), "direction": direction, "reach": surface * swelling["reach"] / math.sin(rise),
                    "radius": swelling["knot"], "surface": surface / math.sin(rise)})
    return out


def knot_field(stem, radius, coords):
    points = numpy.asarray(coords, dtype=float)
    best = numpy.full(len(points), numpy.inf)
    offsets = numpy.full((len(points), 3), FAR)
    sizes = numpy.zeros(len(points))
    for branch in branches(stem, radius):
        relative = points - branch["start"]
        t = relative @ branch["direction"]
        inside = (t > 0.0) & (t < branch["reach"])
        offset = relative - t[:, None] * branch["direction"][None, :]
        distance = numpy.linalg.norm(offset, axis=1)
        size = branch["radius"] * numpy.clip(t / branch["surface"], 0.15, 1.0)
        closer = inside & (distance / numpy.maximum(size, 1e-6) < best)
        best = numpy.where(closer, distance / numpy.maximum(size, 1e-6), best)
        offsets[closer] = offset[closer]
        sizes[closer] = size[closer]
    return offsets, sizes


def ring_coordinates(stem, radius, coords):
    coords = numpy.asarray(coords, dtype=float)
    along, u, v = coords[:, 0], coords[:, 1], coords[:, 2]
    distance = numpy.hypot(u, v)
    theta = numpy.arctan2(v, u)
    local = stem_radius(stem, radius, theta, along)
    ratio = radius / numpy.maximum(local, 1e-6)
    reach = numpy.clip(distance / numpy.maximum(local, 1e-6), 0.0, 1.0) * RING_FOLLOW
    factor = 1.0 + (ratio - 1.0) * reach
    offsets, sizes = knot_field(stem, radius, coords)
    near = numpy.linalg.norm(offsets, axis=1) / numpy.maximum(sizes * KNOT_GRAIN_REACH, 1e-6)
    lift = numpy.where(sizes > 0.0, sizes * KNOT_GRAIN_LIFT * numpy.exp(-near * near), 0.0)
    scaled = numpy.maximum(distance * factor - lift, 0.0)
    unit = scaled / numpy.maximum(distance, 1e-9)
    live = (distance >= local - LIVE_TOLERANCE).astype(float)
    return numpy.stack([along, u * unit, v * unit], axis=1), offsets, sizes, live
