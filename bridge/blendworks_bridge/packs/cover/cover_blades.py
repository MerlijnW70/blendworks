"""Grass blade geometry for ground cover: triangles, widths, shapes and clumps."""

import math

import numpy

from .cover_mesh import NEVER_DRY, ElementMesh, rotate_about, segments_for, unit

MAX_BLADE_SEGMENTS = 8
BASE_ROUNDING = 0.08
BEND_POWER = 1.7
CULM_HEIGHT = (1.15, 1.5)
CULM_WIDTH = 0.35
CULM_LEAN = 0.4
CULM_BEND = 0.25
HEAD_SHARE = 0.2
HEAD_WIDTH = 2.6
HEAD_DRY_FROM = 0.45


def blade_triangles(segments, folded):
    return 4 * segments - 2 if folded else 2 * segments - 1


def blade_plan(p, budget):
    folded = p["fold"] > 0.0
    blades = p["blades"]
    heads = p.get("seed_heads", 0.0)
    segments = segments_for(budget, blades, lambda count: blade_triangles(count, folded) + heads * culm_triangles(count), 1, MAX_BLADE_SEGMENTS)
    if segments is None and folded:
        folded = False
        segments = segments_for(budget, blades, lambda count: blade_triangles(count, False) + heads * culm_triangles(count), 1, MAX_BLADE_SEGMENTS)
    if segments is None:
        segments = 1
        blades = max(1, budget // blade_triangles(1, folded))
    return blades, segments, folded


TAPER_POWER = 1.15


def blade_width(p, fraction):
    rounding = min(1.0, 0.55 + fraction / BASE_ROUNDING * 0.45)
    return p["width"] * (1.0 - p["taper"] * fraction**TAPER_POWER) * rounding


def blade_shape(p, rng):
    radius = p["spread"] * math.sqrt(rng.uniform())
    angle = rng.uniform(0.0, 2.0 * math.pi)
    root = numpy.array([radius * math.cos(angle), radius * math.sin(angle), 0.0])
    outward = radius / p["spread"] if p["spread"] > 0 else rng.uniform()
    heading = angle + rng.normal(0.0, 0.5)
    lean = math.radians(p["lean"]) * (0.25 + 0.75 * outward) * rng.uniform(0.6, 1.2)
    height = rng.uniform(p["height"][0], p["height"][1])
    bend = p["curvature"] * 0.5 * math.pi * rng.uniform(0.5, 1.3) * (0.6 + 0.6 * height / p["height"][1])
    twist = math.radians(p["twist"]) * rng.uniform(-1.0, 1.0)
    phase = rng.uniform()
    dry = 1.0 - rng.uniform(p["dry_length"][0], p["dry_length"][1]) if rng.uniform() < p["dry_tips"] else NEVER_DRY
    return root, heading, lean, bend, height, twist, phase, dry


def centreline(root, heading, lean, bend, height, segments):
    points = [root]
    tangents = []
    step = height / segments
    for index in range(segments):
        middle = (index + 0.5) / segments
        theta = min(lean + bend * middle**BEND_POWER, 0.47 * math.pi)
        direction = numpy.array([math.sin(theta) * math.cos(heading), math.sin(theta) * math.sin(heading), math.cos(theta)])
        tangents.append(direction)
        points.append(points[-1] + step * direction)
    node_tangents = [tangents[0]] + [unit(tangents[index - 1] + tangents[index]) for index in range(1, segments)] + [tangents[-1]]
    return points, node_tangents


def add_blade(mesh, p, rng, segments, folded):
    root, heading, lean, bend, height, twist, phase, dry = blade_shape(p, rng)
    points, tangents = centreline(root, heading, lean, bend, height, segments)
    across = numpy.array([-math.sin(heading), math.cos(heading), 0.0])
    left, middle, right, fractions = [], [], [], []
    for index, (point, tangent) in enumerate(zip(points, tangents)):
        fraction = index / segments
        fractions.append(fraction)
        wind_middle = (0.0, phase, fraction * fraction, fraction)
        if index == segments:
            tip = mesh.vertex(point, wind_middle, phase, dry)
            left.append(tip)
            right.append(tip)
            middle.append(tip)
            continue
        side = rotate_about(across, tangent, twist * fraction)
        side = unit(side - tangent * numpy.dot(side, tangent))
        face_normal = unit(numpy.cross(side, tangent))
        half = 0.5 * blade_width(p, fraction)
        wind_edge = (fraction, phase, fraction * fraction, fraction)
        left.append(mesh.vertex(point - side * half, wind_edge, phase, dry))
        right.append(mesh.vertex(point + side * half, wind_edge, phase, dry))
        if folded:
            middle.append(mesh.vertex(point - face_normal * half * p["fold"], wind_middle, phase, dry))
    if folded:
        mesh.quad_strip(left, middle, (0.0, 0.5), fractions)
        mesh.quad_strip(middle, right, (0.5, 1.0), fractions)
    else:
        mesh.quad_strip(left, right, (0.0, 1.0), fractions)


def culm_shape(p, rng):
    """A flowering stem: taller and narrower than the leaves, nearly straight, dry from below the seed head up."""
    root, heading, lean, bend, height, twist, phase, _ = blade_shape(p, rng)
    height = min(height * rng.uniform(*CULM_HEIGHT), 1.5 * p["height"][1])
    return root, heading, lean * CULM_LEAN, bend * CULM_BEND, height, twist, phase, HEAD_DRY_FROM


def head_width(p, fraction):
    if fraction < 1.0 - HEAD_SHARE:
        return p["width"] * CULM_WIDTH
    along = (fraction - (1.0 - HEAD_SHARE)) / HEAD_SHARE
    return p["width"] * CULM_WIDTH * HEAD_WIDTH * math.sin(math.pi * min(0.999, 0.15 + 0.85 * along))


def add_culm(mesh, p, rng, segments):
    """A seed head on its stem: a narrow strip whose top HEAD_SHARE swells into the spikelets, crossed there by a second
    strip so the head reads from every side."""
    root, heading, lean, bend, height, twist, phase, dry = culm_shape(p, rng)
    points, tangents = centreline(root, heading, lean, bend, height, segments)
    across = numpy.array([-math.sin(heading), math.cos(heading), 0.0])
    for turn, first in ((0.0, 0), (0.5 * math.pi, max(1, int(round(segments * (1.0 - HEAD_SHARE)))))):
        left, right, fractions = [], [], []
        for index in range(first, segments + 1):
            fraction = index / segments
            fractions.append(fraction)
            wind = (fraction, phase, fraction * fraction, fraction)
            if index == segments:
                tip = mesh.vertex(points[index], wind, phase, dry)
                left.append(tip)
                right.append(tip)
                continue
            side = rotate_about(across, tangents[index], turn)
            side = unit(side - tangents[index] * numpy.dot(side, tangents[index]))
            half = 0.5 * head_width(p, fraction)
            left.append(mesh.vertex(points[index] - side * half, wind, phase, dry))
            right.append(mesh.vertex(points[index] + side * half, wind, phase, dry))
        mesh.quad_strip(left, right, (0.0, 1.0), [(value - fractions[0]) / max(1e-9, 1.0 - fractions[0]) for value in fractions])


def culm_triangles(segments):
    return blade_triangles(segments, False) + blade_triangles(max(1, segments - max(1, int(round(segments * (1.0 - HEAD_SHARE))))), False)


def blade_clump(p, rng, budget):
    blades, segments, folded = blade_plan(p, budget)
    mesh = ElementMesh()
    spare = budget - blades * blade_triangles(segments, folded)
    culms = 0
    for _ in range(blades):
        add_blade(mesh, p, rng, segments, folded)
    for _ in range(blades):
        if p.get("seed_heads", 0.0) > 0.0 and rng.uniform() < p["seed_heads"] and spare >= culm_triangles(segments):
            add_culm(mesh, p, rng, segments)
            spare -= culm_triangles(segments)
            culms += 1
    return mesh, {"blades": blades, "segments": segments, "folded": folded, "seed_heads": culms}


def card_plan(budget):
    for planes, rows in ((3, 3), (3, 2), (2, 2), (2, 1), (1, 1)):
        if planes * rows * 2 <= budget:
            return planes, rows
    return 1, 1


def blade_cards(p, rng, budget):
    planes, rows = card_plan(budget)
    tallest = p["height"][1]
    reach = math.sin(min(math.radians(p["lean"]) + p["curvature"] * 0.5 * math.pi * 0.6, 0.5 * math.pi))
    width = max(2.0 * p["spread"] + 1.2 * tallest * reach, 0.45 * tallest)
    mesh = ElementMesh()
    start = rng.uniform(0.0, math.pi)
    for plane in range(planes):
        angle = start + plane * math.pi / planes
        along = numpy.array([math.cos(angle), math.sin(angle), 0.0])
        facing = numpy.array([-math.sin(angle), math.cos(angle), 0.0])
        phase = rng.uniform()
        sway = rng.choice([-1.0, 1.0]) * p["curvature"] * 0.12 * tallest
        left, right, fractions = [], [], []
        for row in range(rows + 1):
            fraction = row / rows
            centre = facing * sway * fraction * fraction + numpy.array([0.0, 0.0, tallest * fraction * (1.0 - 0.08 * p["curvature"] * fraction)])
            wind = (0.0, phase, fraction * fraction, fraction)
            left.append(mesh.vertex(centre - along * 0.5 * width, wind, phase))
            right.append(mesh.vertex(centre + along * 0.5 * width, wind, phase))
            fractions.append(fraction)
        mesh.quad_strip(left, right, (0.0, 1.0), fractions)
    return mesh, {"planes": planes, "rows": rows, "card_width": round(width, 6)}
