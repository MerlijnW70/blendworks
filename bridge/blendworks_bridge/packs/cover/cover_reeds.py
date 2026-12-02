"""Reed geometry: each shoot a culm with alternate leaves at its nodes and, when flowering, a nodding plume."""

import math

import numpy

from .cover_form import plant_height
from .cover_mesh import NEVER_DRY, ElementMesh, rotate_about, unit

REED_FORM = {
    "culm_share": 0.45, "leaf_length": 0.22, "first_leaf": 0.12, "last_leaf": 0.78, "leaf_angle": (25.0, 50.0), "plume_length": 0.16,
    "plume_branches": 7, "branch_angle": 28.0, "plume_width": 3.0, "plume_nod": 35.0,
    "source": ("Phragmites australis: culms 4-10 mm thick against leaf blades 10-40 mm wide, blades 20-50 cm long on the middle and upper "
               "nodes, spreading 25-50 degrees and drooping at the tip, panicle 15-40 cm long, nodding (Haslam 1972, Journal of Ecology 60; "
               "Clayton 1967; Stace 2019, New Flora of the British Isles)"),
}
CULM_SEGMENTS = 4
LEAF_SEGMENTS = 3
BRANCH_SEGMENTS = 2
DEAD_FROM = -1.0


def culm_triangles():
    return 2 * (2 * CULM_SEGMENTS)


def leaf_triangles():
    return 2 * LEAF_SEGMENTS - 1


def plume_triangles():
    return REED_FORM["plume_branches"] * (2 * BRANCH_SEGMENTS - 1)


def shoot_triangles(leaves, plume):
    return culm_triangles() + leaves * leaf_triangles() + (plume_triangles() if plume else 0)


def heading_vector(heading, theta):
    return numpy.array([math.sin(theta) * math.cos(heading), math.sin(theta) * math.sin(heading), math.cos(theta)])


def bent_line(start, heading, lean, bend, length, segments, power=1.7):
    points, tangents = [numpy.asarray(start, dtype=float)], []
    for index in range(segments):
        middle = (index + 0.5) / segments
        theta = min(lean + bend * middle**power, 0.95 * math.pi)
        tangents.append(heading_vector(heading, theta))
        points.append(points[-1] + length / segments * tangents[-1])
    node_tangents = [tangents[0]] + [unit(tangents[index - 1] + tangents[index]) for index in range(1, segments)] + [tangents[-1]]
    return points, node_tangents


def strip(mesh, points, tangents, heading, widths, phase, dry, turn=0.0, start_fraction=0.0, span=1.0):
    across = numpy.array([-math.sin(heading), math.cos(heading), 0.0])
    left, right, fractions = [], [], []
    last = len(points) - 1
    for index, (point, tangent) in enumerate(zip(points, tangents)):
        fraction = index / last
        height = start_fraction + span * fraction
        wind = (fraction, phase, height * height, height)
        if widths[index] <= 0.0:
            tip = mesh.vertex(point, wind, phase, dry)
            left.append(tip)
            right.append(tip)
        else:
            side = rotate_about(across, tangent, turn)
            side = unit(side - tangent * numpy.dot(side, tangent))
            left.append(mesh.vertex(point - side * 0.5 * widths[index], wind, phase, dry))
            right.append(mesh.vertex(point + side * 0.5 * widths[index], wind, phase, dry))
        fractions.append(fraction)
    mesh.quad_strip(left, right, (0.0, 1.0), fractions)


def leaf_width(width, fraction):
    return width * math.sin(math.pi * min(0.98, 0.12 + 0.88 * fraction) ** 0.7) * (1.0 - fraction) ** 0.35 if fraction < 1.0 else 0.0


def add_leaf(mesh, base, culm_heading, side, height, p, rng, phase, dry, at):
    heading = culm_heading + side * math.pi + rng.normal(0.0, 0.35)
    angle = math.radians(rng.uniform(*REED_FORM["leaf_angle"]))
    length = REED_FORM["leaf_length"] * height * rng.uniform(0.75, 1.15) * (1.0 - 0.6 * max(0.0, at - 0.55))
    droop = p["curvature"] * 0.5 * math.pi * rng.uniform(0.7, 1.4)
    points, tangents = bent_line(base, heading, angle, droop, length, LEAF_SEGMENTS, power=1.3)
    width = p["width"]
    strip(mesh, points, tangents, heading, [leaf_width(width, index / LEAF_SEGMENTS) for index in range(LEAF_SEGMENTS + 1)], phase, dry,
          turn=rng.uniform(-0.3, 0.3), start_fraction=at, span=length / height)


def add_plume(mesh, top, tangent, heading, height, p, rng, phase):
    nod = heading + rng.normal(0.0, 0.3)
    length = REED_FORM["plume_length"] * height * rng.uniform(0.8, 1.2)
    start_theta = math.acos(max(-1.0, min(1.0, tangent[2])))
    branches = REED_FORM["plume_branches"]
    rachis, rachis_tangents = bent_line(top, nod, start_theta, math.radians(REED_FORM["plume_nod"]) * rng.uniform(0.8, 1.4), length, branches, power=1.2)
    width = p["width"] * REED_FORM["plume_width"] * 0.5
    for index in range(branches):
        along = index / branches
        direction = rachis_tangents[index]
        theta = math.acos(max(-1.0, min(1.0, direction[2])))
        side = rng.choice((-1.0, 1.0))
        branch_heading = nod + side * rng.uniform(0.2, 0.9)
        spread = math.radians(REED_FORM["branch_angle"]) * rng.uniform(0.4, 1.0)
        branch_length = length * (0.55 - 0.35 * along) * rng.uniform(0.8, 1.2)
        points, tangents = bent_line(rachis[index], branch_heading, theta + spread, 0.5 * spread, branch_length, BRANCH_SEGMENTS, power=1.0)
        strip(mesh, points, tangents, branch_heading, [width * 0.6, width, 0.0], phase, DEAD_FROM, turn=rng.uniform(0.0, math.pi),
              start_fraction=1.0, span=0.0)


def add_shoot(mesh, p, rng, plume):
    radius = p["spread"] * math.sqrt(rng.uniform())
    angle = rng.uniform(0.0, 2.0 * math.pi)
    root = numpy.array([radius * math.cos(angle), radius * math.sin(angle), 0.0])
    heading = angle + rng.normal(0.0, 0.6)
    height = plant_height(p, rng)
    lean = math.radians(p["lean"]) * rng.uniform(0.3, 1.0)
    bend = 0.25 * lean
    points, tangents = bent_line(root, heading, lean, bend, height, CULM_SEGMENTS, power=2.0)
    phase = rng.uniform()
    dead = rng.uniform() < p.get("dead", 0.0)
    culm_dry = DEAD_FROM if dead else NEVER_DRY
    diameter = p["width"] * REED_FORM["culm_share"]
    widths = [diameter * (1.0 - 0.45 * index / CULM_SEGMENTS) for index in range(CULM_SEGMENTS + 1)]
    for turn in (0.0, 0.5 * math.pi):
        strip(mesh, points, tangents, heading, widths, phase, culm_dry, turn=turn)
    shed = p.get("shed", 0.0) if dead else 0.0
    nodes = p.get("leaves", 8)
    for node in range(nodes):
        at = REED_FORM["first_leaf"] + (REED_FORM["last_leaf"] - REED_FORM["first_leaf"]) * node / max(1, nodes - 1)
        if dead and rng.uniform() < shed:
            continue
        index = min(CULM_SEGMENTS - 1, int(at * CULM_SEGMENTS))
        local = at * CULM_SEGMENTS - index
        base = points[index] * (1.0 - local) + points[index + 1] * local
        leaf_dry = DEAD_FROM if dead else (1.0 - rng.uniform(*p["dry_length"]) if rng.uniform() < p["dry_tips"] else NEVER_DRY)
        add_leaf(mesh, base, heading, node % 2, height, p, rng, phase, leaf_dry, at)
    if plume:
        add_plume(mesh, points[-1], tangents[-1], heading, height, p, rng, phase)


def reed_clump(p, rng, budget):
    mesh = ElementMesh()
    leaves = max(0, min(p.get("leaves", 8), (budget - culm_triangles()) // leaf_triangles()))
    plumes, shoots = 0, 0
    for _ in range(p["blades"]):
        plume = p.get("seed_heads", 0.0) > 0.0 and rng.uniform() < p["seed_heads"]
        plume = plume and mesh.triangles + shoot_triangles(leaves, True) <= budget
        if mesh.triangles + shoot_triangles(leaves, plume) > budget:
            break
        add_shoot(mesh, dict(p, leaves=leaves), rng, plume)
        plumes += int(plume)
        shoots += 1
    return mesh, {"blades": shoots, "shoots": shoots, "leaves_per_shoot": leaves, "plumes": plumes}
