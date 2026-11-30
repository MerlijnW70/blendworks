"""Where walls age: hairline cracks from the corners of openings and along the ceiling, grime beside doors at hand
height, scuffs at chair-back height, dust in corners and along the ceiling, and clean ghosts of pictures that hung."""

import math
import random

from . import interior_age, interior_masks, room_plan

CRACK_WIDTH = 0.0005
CRACK_ANGLE = (40.0, 65.0)
CRACK_LENGTH = (0.12, 0.55)
HAND_BAND = (0.85, 1.45)
HAND_REACH = 0.3
CHAIR_BAND = (0.68, 0.9)
FURNITURE_REACH = 0.8
PICTURE_CENTRE = 1.5
PICTURE_SIZES = ((0.35, 0.8), (0.3, 0.65))
SHORTEST_PICTURE_WALL = 1.6
FACE_OFFSET = 0.002


def discoloured(colour, age):
    """Paint yellows and greys over the years from smoke, cooking and light: the blue channel drops most."""
    grime = interior_age.amount("grime", age)
    return [value * (1.0 - 0.06 * grime - shift * grime) for value, shift in zip(colour, (0.0, 0.02, 0.08))]


def wall_faces(room, record):
    """Each inner wall face of a room: start, end, the inward normal and the opening records on it."""
    clear = room["clear"]
    faces = []
    for a, b in room_plan.wall_segments(clear):
        (ux, uy), length = room_plan.direction(a, b)
        if length < 1e-6:
            continue
        faces.append({"a": a, "b": b, "along": (ux, uy), "inward": (-uy, ux), "length": length})
    return faces


def openings_of(record, name):
    return [o for o in record["openings"].values() if name in (o["room"], o["neighbour"])]


def face_point(opening, name, along, up):
    """A point on the room side face of the wall around an opening, `along` from its centre and `up` from the floor."""
    sign = 1.0 if opening["room"] == name else -1.0
    depth = sign * (opening["thickness"] / 2.0 + FACE_OFFSET)
    x = opening["centre"][0] + opening["direction"][0] * along + opening["inward"][0] * depth
    y = opening["centre"][1] + opening["direction"][1] * along + opening["inward"][1] * depth
    return (x, y, up)


def crack_path(generator, start, sign, opening, name, height_cap):
    angle = math.radians(generator.uniform(*CRACK_ANGLE))
    length = generator.uniform(*CRACK_LENGTH)
    steps = 5
    points = [start]
    a, u = start
    for _ in range(steps):
        a += sign * length / steps * math.cos(angle) * generator.uniform(0.6, 1.3)
        u += length / steps * math.sin(angle) * generator.uniform(0.6, 1.3)
        points.append((a, min(u, height_cap)))
    return [face_point(opening, name, pa, pu) for pa, pu in points]


def cracks(record, name, age, seed):
    """Shrinkage and settlement cracks start at the re-entrant corners of openings, where stress concentrates, and run
    diagonally up and away; their number per corner grows with age."""
    generator = random.Random(seed)
    count = interior_age.cracks_per_corner(age)
    found = []
    for opening in openings_of(record, name):
        top = opening["sill"] + opening["height"]
        corners = [(-opening["width"] / 2.0, top, -1.0), (opening["width"] / 2.0, top, 1.0)]
        if opening["sill"] > 0.0:
            corners += [(-opening["width"] / 2.0, opening["sill"], -1.0), (opening["width"] / 2.0, opening["sill"], 1.0)]
        for along, up, sign in corners:
            for _ in range(count):
                if generator.random() > 0.55:
                    continue
                downward = up < top
                path = crack_path(generator, (along, up), sign, opening, name, record["height"])
                if downward:
                    path = [(x, y, up - (z - up)) for x, y, z in path]
                found.append({"points": path, "width": CRACK_WIDTH * (0.7 + 0.6 * generator.random())})
    return found


def ghosts(room, record, name, age, seed):
    """Pictures that hung long leave the paint behind them unfaded: rectangles centred at gallery height on walls long
    enough and free of openings, more of them the older the room."""
    generator = random.Random(seed + 101)
    share = interior_age.amount("ghosts", age)
    found = []
    openings = openings_of(record, name)
    for face in wall_faces(room, record):
        if face["length"] < SHORTEST_PICTURE_WALL or generator.random() > share:
            continue
        mid = ((face["a"][0] + face["b"][0]) / 2.0, (face["a"][1] + face["b"][1]) / 2.0)
        shift = generator.uniform(-0.25, 0.25) * (face["length"] - 1.0)
        centre = (mid[0] + face["along"][0] * shift + face["inward"][0] * FACE_OFFSET,
                  mid[1] + face["along"][1] * shift + face["inward"][1] * FACE_OFFSET, PICTURE_CENTRE)
        if any(math.dist(centre[:2], o["centre"]) < o["width"] / 2.0 + 0.6 for o in openings):
            continue
        width, height = generator.uniform(*PICTURE_SIZES[0]), generator.uniform(*PICTURE_SIZES[1])
        found.append({"centre": centre, "along": face["along"], "width": width, "height": height})
    return found


def door_zones(record, name):
    zones = []
    for opening in openings_of(record, name):
        if opening["kind"] == "window":
            continue
        centre = face_point(opening, name, 0.0, 0.0)
        zones.append({"centre": centre, "along": opening["direction"], "half_width": opening["width"] / 2.0 + HAND_REACH})
    return zones


def age_walls(material, room, record, name, age, seed, colour, furniture=()):
    grime = interior_age.amount("grime", age)
    dirty = {"paint": {"color": [value * 0.9 for value in colour], "finish": "satin", "substrate": "undercoat"}}
    zones = door_zones(record, name)
    sheen = {"paint": {"color": colour, "finish": "satin", "substrate": "undercoat"}}
    interior_masks.layer(material, sheen, lambda graph: interior_masks.breakup(graph, graph.value(1.0), 2.5, 0.6, seed + 6), 0.35 * grime)

    def hands(graph):
        total = None
        for zone in zones:
            mask = interior_masks.box_mask(graph, zone["centre"], zone["along"], HAND_BAND, zone["half_width"], 0.05, 0.15)
            total = mask if total is None else graph.math("MAXIMUM", total, mask)
        return interior_masks.breakup(graph, total, 2.0, 0.3, seed + 1)

    if zones:
        interior_masks.layer(material, dirty, hands, 0.45 * grime, kind="contact")
    height = record["height"]

    backs = [(x, y, (CHAIR_BAND[0] + CHAIR_BAND[1]) / 2.0) for x, y in furniture]

    def chairs(graph):
        near = interior_masks.points_mask(graph, backs, FURNITURE_REACH)
        z = graph.node("ShaderNodeSeparateXYZ", {"Vector": interior_masks.position(graph)}).outputs["Z"]
        band = graph.math("MULTIPLY", graph.map_range(z, CHAIR_BAND[0], CHAIR_BAND[0] + 0.03), graph.map_range(z, CHAIR_BAND[1] - 0.03, CHAIR_BAND[1], 1.0, 0.0))
        return interior_masks.breakup(graph, graph.math("MULTIPLY", near, band), 9.0, 0.35, seed + 2)

    if backs:
        interior_masks.layer(material, {"rubber": {}}, chairs, 0.3 * interior_age.amount("scratches", age), kind="contact")
    dust = interior_age.amount("dust", age)

    def corners(graph):
        z = graph.node("ShaderNodeSeparateXYZ", {"Vector": interior_masks.position(graph)}).outputs["Z"]
        ceiling = graph.map_range(z, height - 0.12, height - 0.005, 0.0, 1.0, "SMOOTHSTEP")
        return interior_masks.breakup(graph, ceiling, 1.5, 0.4, seed + 3)

    soiled = {"paint": {"color": [value * 0.93 for value in colour], "finish": "matte", "substrate": "undercoat"}}
    interior_masks.layer(material, soiled, corners, min(1.0, 0.8 * dust))
    pictures = ghosts(room, record, name, age, seed)
    if pictures:
        faded = {"concrete": {"color": [min(1.0, value * 1.06) for value in colour], "variation": 0.02, "pores": 0.0, "roughness": 0.85}}

        def clean(graph):
            total = None
            for picture in pictures:
                low, high = PICTURE_CENTRE - picture["height"] / 2.0, PICTURE_CENTRE + picture["height"] / 2.0
                mask = interior_masks.box_mask(graph, picture["centre"], picture["along"], (low, high), picture["width"] / 2.0, 0.05, 0.035)
                total = mask if total is None else graph.math("MAXIMUM", total, mask)
            return interior_masks.breakup(graph, total, 2.5, 0.25, seed + 4)

        interior_masks.layer(material, faded, clean, 0.35 * min(1.0, 0.3 + interior_age.amount("ghosts", age)))
    lines = cracks(record, name, age, seed)
    if lines:
        interior_masks.layer(material, {"paint": {"color": [value * 0.5 for value in colour], "finish": "matte", "substrate": "undercoat"}},
                             lambda graph: interior_masks.crack_mask(graph, lines, seed), 1.0, kind="relief")
    return {"cracks": len(lines), "picture_ghosts": len(pictures), "door_zones": len(zones)}
