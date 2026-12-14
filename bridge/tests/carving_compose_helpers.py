import math
import random

import bmesh
import bpy
import numpy

from blendworks_bridge.packs.materials.timber_species import SPECIES
from blendworks_bridge.packs.modelling.mesh_laws import mesh_laws

CUTS = ("riven", "flat_sawn", "quarter_sawn", "rift_sawn", "slab")
PATTERNS = ("trefoil", "quatrefoil", "cinquefoil", "wheel", "rose")
RELIEFS = ("rosette", "tudor_rose", "acanthus", "frieze")
STYLES = ("star", "compass", "swirl")
BORDERS = ("teeth", "diamonds", "stars")
EDGE_ROOM = 0.012
CELL_GAP = 0.012
LEAST_CELL = 0.03


def board_plan(rng):
    length = rng.uniform(0.1, 1.2)
    width = rng.uniform(0.05, 0.6)
    thickness = rng.uniform(0.012, 0.08)
    stock = {"species": rng.choice(sorted(SPECIES)), "cut": rng.choice(CUTS), "seed": rng.randint(0, 1000), "width": width, "thickness": thickness,
             "start": [-length / 2.0, 0.0, thickness / 2.0], "end": [length / 2.0, 0.0, thickness / 2.0], "up": [0.0, 0.0, 1.0]}
    corner = rng.choice((0.0, 0.0, min(length, width) * 0.12))
    joint = rng.random() < 0.3 and thickness >= 0.02
    return {"stock": stock, "length": length, "width": width, "thickness": thickness, "corner": corner, "joint": joint}


def sawn_outline(plan):
    half_l, half_w, cut = plan["length"] / 2.0 - 0.002, plan["width"] / 2.0 - 0.002, plan["corner"]
    return [[-half_l + cut, -half_w], [half_l - cut, -half_w], [half_l, -half_w + cut], [half_l, half_w - cut], [half_l - cut, half_w], [-half_l + cut, half_w],
            [-half_l, half_w - cut], [-half_l, -half_w + cut]]


def make_board(bridge, name, plan):
    bridge.ok("wood_stock", name=name, **plan["stock"])
    if plan["corner"] > 0.0:
        bridge.ok("wood_saw", name=name, outline=sawn_outline(plan), edge=0.0015)
    if plan["joint"]:
        front, middle = -plan["width"] / 2.0, plan["thickness"] / 2.0
        rail = f"{name}_rail"
        bridge.ok("wood_stock", name=rail, species="beech", cut="riven", start=[0.0, front - 0.2, middle], end=[0.0, front + 0.001, middle], width=0.012, thickness=0.012, seed=2)
        reply = bridge.call("wood_joint", kind="round", host=name, member=rail, depth=min(0.02, plan["width"] / 3.0), diameter=min(0.01, plan["thickness"] * 0.4), fit=True)
        plan["joint"] = reply["ok"]
    return bpy.data.objects[name]


def cells(plan, rng):
    room_l = plan["length"] / 2.0 - EDGE_ROOM - plan["corner"]
    room_w = plan["width"] / 2.0 - EDGE_ROOM - plan["corner"] * 0.5
    if room_l * 2.0 < LEAST_CELL or room_w * 2.0 < LEAST_CELL:
        return []
    columns = max(1, min(6, int(room_l * 2.0 / rng.uniform(0.07, 0.2))))
    rows = max(1, min(4, int(room_w * 2.0 / rng.uniform(0.07, 0.2))))
    step_x, step_y = room_l * 2.0 / columns, room_w * 2.0 / rows
    made = []
    for column in range(columns):
        for row in range(rows):
            low = (-room_l + column * step_x + CELL_GAP / 2.0, -room_w + row * step_y + CELL_GAP / 2.0)
            high = (low[0] + step_x - CELL_GAP, low[1] + step_y - CELL_GAP)
            if min(high[0] - low[0], high[1] - low[1]) < LEAST_CELL:
                continue
            if plan["joint"] and low[0] < 0.03 and high[0] > -0.03 and low[1] < -plan["width"] / 2.0 + 0.05:
                continue
            made.append((low, high))
    rng.shuffle(made)
    return made


def chip_element(cell, rng):
    (x0, y0), (x1, y1) = cell
    centre = ((x0 + x1) / 2.0, (y0 + y1) / 2.0)
    half = min(x1 - x0, y1 - y0) / 2.0
    kind = rng.choice(("border", "rosette", "rosette", "chip"))
    if kind == "rosette":
        return {"kind": "rosette", "style": rng.choice(STYLES), "centre": list(centre), "radius": half * rng.uniform(0.5, 0.95), "points": rng.randint(6, 24),
                "rings": rng.randint(1, 2), "turn": rng.uniform(-90.0, 90.0)}
    if kind == "chip":
        size = half * rng.uniform(0.3, 0.9)
        turn = rng.uniform(0.0, math.tau)
        corners = [[centre[0] + size * math.cos(turn + k * math.tau / 3.0), centre[1] + size * math.sin(turn + k * math.tau / 3.0)] for k in range(3)]
        return {"kind": "chip", "corners": corners}
    width = min(half, rng.uniform(0.006, 0.018))
    pitch = width * rng.uniform(0.8, 1.6)
    along_x = x1 - x0 >= y1 - y0
    span = (x1 - x0 if along_x else y1 - y0) / 2.0 - width
    if span * 2.0 < pitch:
        return {"kind": "rosette", "style": "star", "centre": list(centre), "radius": half * 0.8, "points": 8}
    start = [centre[0] - span, centre[1]] if along_x else [centre[0], centre[1] - span]
    end = [centre[0] + span, centre[1]] if along_x else [centre[0], centre[1] + span]
    return {"kind": "border", "motif": rng.choice(BORDERS), "start": start, "end": end, "width": width, "pitch": pitch}


def relief_args(cell, rng, thickness):
    (x0, y0), (x1, y1) = cell
    centre = [(x0 + x1) / 2.0, (y0 + y1) / 2.0]
    motif = rng.choice(RELIEFS)
    depth = rng.uniform(0.006, max(0.006, min(0.012, thickness * 0.38)))
    if motif == "frieze" or rng.random() < 0.3:
        field = {"shape": "rect", "corners": [[x0, y0], [x1, y1]]}
    else:
        field = {"shape": "circle", "centre": centre, "radius": min(x1 - x0, y1 - y0) / 2.0}
    return {"field": field, "depth": depth, "motif": motif, "seed": rng.randint(0, 1000)}


def pierce_opening(cell, rng):
    (x0, y0), (x1, y1) = cell
    centre = [(x0 + x1) / 2.0, (y0 + y1) / 2.0]
    radius = min(x1 - x0, y1 - y0) / 2.0 - 0.004
    if rng.random() < 0.3:
        sides = rng.randint(3, 9)
        turn = rng.uniform(0.0, math.tau)
        return {"kind": "outline", "points": [[centre[0] + radius * math.cos(turn + k * math.tau / sides), centre[1] + radius * math.sin(turn + k * math.tau / sides)]
                                              for k in range(sides)]}
    return {"kind": "tracery", "pattern": rng.choice(PATTERNS), "centre": centre, "radius": radius, "foils": rng.randint(3, 10)}


def sequence(plan, rng):
    spare = cells(plan, rng)
    calls = []
    while spare and len(calls) < 6:
        tool = rng.choice(("wood_chip_carve", "wood_relief", "wood_pierce"))
        if tool == "wood_relief":
            cell = spare.pop()
            calls.append(("wood_relief", relief_args(cell, rng, plan["thickness"]), [cell]))
            continue
        count = min(len(spare), rng.randint(1, 3))
        taken = [spare.pop() for _ in range(count)]
        if tool == "wood_pierce":
            calls.append(("wood_pierce", {"openings": [pierce_opening(cell, rng) for cell in taken]}, taken))
        else:
            calls.append(("wood_chip_carve", {"elements": [chip_element(cell, rng) for cell in taken], "angle": rng.uniform(45.0, 70.0)}, taken))
    return calls


def mesh_problems(name):
    mesh = bpy.data.objects[name].data
    laws = mesh_laws(mesh)
    bm = bmesh.new()
    try:
        bm.from_mesh(mesh)
        pinched = sum(1 for vert in bm.verts if not vert.is_manifold)
    finally:
        bm.free()
    return {"open": laws["open_edges"], "shared": laws["overshared_edges"], "flipped": laws["flipped_edges"], "pinched": pinched, "degenerate": laws["degenerate_faces"]}


def sound(name):
    return not any(mesh_problems(name).values())


def vertices(name):
    obj = bpy.data.objects[name]
    points = numpy.empty(len(obj.data.vertices) * 3)
    obj.data.vertices.foreach_get("co", points)
    matrix = numpy.array(obj.matrix_world)
    return points.reshape(-1, 3) @ matrix[:3, :3].T + matrix[:3, 3]


def outside(points, boxes, grow):
    keep = numpy.ones(len(points), dtype=bool)
    for (x0, y0), (x1, y1) in boxes:
        keep &= ~((points[:, 0] > x0 - grow) & (points[:, 0] < x1 + grow) & (points[:, 1] > y0 - grow) & (points[:, 1] < y1 + grow))
    return points[keep]


def unchanged_outside(before, after, boxes, grow=0.004):
    return set(map(tuple, outside(before, boxes, grow).tolist())) == set(map(tuple, outside(after, boxes, grow).tolist()))


def run_call(bridge, name, call):
    tool, args, boxes = call
    before = vertices(name)
    reply = bridge.call(tool, name=name, **args)
    if not reply["ok"]:
        return {"tool": tool, "ok": False, "code": reply["error"]["code"], "message": reply["error"]["message"]}
    return {"tool": tool, "ok": True, "problems": mesh_problems(name), "kept": unchanged_outside(before, vertices(name), boxes)}


def clean_outcome(outcome):
    if outcome["ok"]:
        return not any(outcome["problems"].values()) and outcome["kept"]
    return outcome["code"] == "bad_args"
