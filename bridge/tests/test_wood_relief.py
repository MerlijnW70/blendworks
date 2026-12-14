import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy
import numpy
from mathutils import Vector

from harness import run
from relief_helpers import (BAND, CIRCLE, DEPTH, TOP, face_kinds, face_normals, field_for, grid, heights, inside, levels, local_points, luminance_variances,
                            panel, soundness, top, world_points)

from blendworks_bridge.packs.products.wood_grain import grain_coordinates

MOTIFS = ("rosette", "tudor_rose", "acanthus", "frieze")
WALL, GROUND, MODELLED = 2, 3, 1


def carve(bridge, motif, **args):
    return bridge.ok("wood_relief", name=args.pop("name", "panel"), field=args.pop("field", field_for(motif)), depth=args.pop("depth", DEPTH), motif=motif, **args)


def wall_angles(name):
    mesh = bpy.data.objects[name].data
    areas = numpy.array([polygon.area for polygon in mesh.polygons])
    normals = face_normals(name)[(face_kinds(name) == WALL) & (areas >= 1e-8)]
    return numpy.degrees(numpy.arccos(numpy.clip(numpy.abs(normals[:, 2]), 0.0, 1.0)))


def test_every_motif_is_set_in_grounded_and_modelled_in_levels(bridge):
    for motif in MOTIFS:
        bridge.ok("new_scene")
        panel(bridge)
        before = world_points("panel")
        report = carve(bridge, motif, seed=3)
        relief = report["relief"]
        assert relief["motif"] == motif and report["closed"] and soundness("panel") == (True, 0), (motif, soundness("panel"))
        kinds = face_kinds("panel")
        sizes = numpy.array([len(polygon.vertices) - 2 for polygon in bpy.data.objects["panel"].data.polygons])
        assert relief["triangles"] == int(sizes[kinds > 0].sum()) and 0 < relief["triangles"] <= 120000, (motif, relief["triangles"])
        after = world_points("panel")
        assert after[:, 2].max() <= before[:, 2].max() + 1e-9 and relief["highest"] <= 0.0
        assert DEPTH < relief["deepest"] <= DEPTH + 0.0003 and relief["ground_off"] <= 0.0003, relief
        angles = wall_angles("panel")
        assert len(angles) > 100 and angles.min() > 80.0 and abs(relief["least_wall_angle"] - angles.min()) < 0.05, (motif, angles.min(), relief["least_wall_angle"])
        assert angles.min() < 86.0
        found = heights("panel", grid(motif))
        shares = levels(found)
        assert min(shares) > 0.03, (motif, shares)
        assert relief["undercut"].startswith("relief is carved without undercut") and relief["gouge"] == {"sweep": 3, "width": 0.012, "radius": 0.01754}
        assert all(name in " ".join(relief["source"].values()) for name in ("Pye", "Bridgewater", "Onians"))
        outside = ~inside(motif, before[:, :2], -0.001) | (before[:, 2] < before[:, 2].max() - 0.0001)
        kept = {tuple(numpy.round(point, 9)) for point in after}
        assert all(tuple(numpy.round(point, 9)) in kept for point in before[outside]), motif
        new = after[face_vertices("panel", kinds > 0)]
        assert inside(motif, new[:, :2], -0.0012).all(), motif
        carved, around = luminance_variances(bridge, "panel", motif, f"relief_{motif}.png")
        assert carved >= 4.0 * around, (motif, carved, around)


def face_vertices(name, chosen):
    mesh = bpy.data.objects[name].data
    return sorted({index for polygon, flag in zip(mesh.polygons, chosen) if flag for index in polygon.vertices})


def test_the_centre_stands_highest_and_rings_step_up(bridge):
    bridge.ok("new_scene")
    panel(bridge)
    carve(bridge, "rosette", rings=3, petals=10, centre="dome")
    centre = heights("panel", [(0.0, 0.0)])[0]
    rings = [numpy.nanmedian(heights("panel", [(radius * math.cos(a), radius * math.sin(a)) for a in numpy.linspace(0.0, math.tau, 90)]))
             for radius in (0.085, 0.06, 0.04)]
    assert centre > max(rings) and rings[0] < rings[1] < rings[2], (centre, rings)
    assert centre > -0.1 * DEPTH


def ground_heights(name, depth=DEPTH):
    points = world_points(name)[face_vertices(name, face_kinds(name) == GROUND)]
    return points[:, 2] - top(name) + depth


def troughs(name, x, low, high):
    found = heights(name, [(x, y) for y in numpy.arange(low, high, 0.0002)])
    found = found[~numpy.isnan(found)]
    return int(((found[1:-1] < found[:-2]) & (found[1:-1] < found[2:])).sum())


def ring_troughs(name, radius):
    found = heights(name, [(radius * math.cos(a), radius * math.sin(a)) for a in numpy.linspace(0.0, math.tau, 2400, endpoint=False)])
    return int(((found < numpy.roll(found, 1)) & (found <= numpy.roll(found, -1))).sum())


def test_the_ground_and_the_facets_follow_the_tools(bridge):
    found = {}
    for ground, width in (("gouged", 0.008), ("gouged", 0.02), ("punched", 0.012), ("smooth", 0.012)):
        bridge.ok("new_scene")
        panel(bridge, finish=False)
        report = carve(bridge, "rosette", scale=0.1, rings=1, petals=8, ground=ground, gouge={"sweep": 3, "width": width})
        values = ground_heights("panel")
        found[(ground, width)] = (values, troughs("panel", 0.075, -0.05, 0.05), ring_troughs("panel", 0.032), report["relief"])
    smooth = found[("smooth", 0.012)][0]
    assert smooth.max() - smooth.min() < 5e-5 and found[("smooth", 0.012)][3]["ground_off"] < 1e-5, (smooth.min(), smooth.max())
    for key, least in ((("gouged", 0.008), 0.0005), (("gouged", 0.02), 0.0005), (("punched", 0.012), 0.0002)):
        values, relief = found[key][0], found[key][3]
        assert relief["ground_off"] <= 0.0003 and least < values.max() - values.min() <= 0.0006 + 5e-5, (key, values.min(), values.max(), relief["ground_off"])
    assert found[("gouged", 0.008)][1] > 1.4 * found[("gouged", 0.02)][1] > 0, (found[("gouged", 0.008)][1], found[("gouged", 0.02)][1])
    assert found[("gouged", 0.008)][2] > found[("gouged", 0.02)][2] >= 8, (found[("gouged", 0.008)][2], found[("gouged", 0.02)][2])
    punched = world_points("panel")
    assert found[("punched", 0.012)][1] > 40
    assert found[("punched", 0.012)][3]["source"]["grounding"].startswith("a background punch")
    assert len(punched) > 0


def test_punched_cells_are_a_millimetre_and_a_half(bridge):
    bridge.ok("new_scene")
    panel(bridge, finish=False)
    carve(bridge, "rosette", scale=0.1, rings=1, petals=8, ground="punched")
    found = heights("panel", [(0.075 + x, 0.0) for x in numpy.arange(0.0, 0.015, 0.0001)])
    lows = numpy.nonzero((found[1:-1] < found[:-2]) & (found[1:-1] <= found[2:]))[0]
    assert abs(numpy.median(numpy.diff(lows)) * 0.0001 - 0.0015) < 0.0002, numpy.diff(lows)


def test_the_same_seed_repeats_and_another_varies(bridge):
    made = []
    for seed in (5, 5, 6):
        bridge.ok("new_scene")
        panel(bridge, finish=False)
        carve(bridge, "acanthus", seed=seed, leaves=5, lobes=3)
        made.append(local_points("panel"))
    assert made[0].shape == made[1].shape and numpy.abs(made[0] - made[1]).max() <= 1e-9
    assert made[0].shape != made[2].shape or numpy.abs(made[0] - made[2]).max() > 1e-4


def test_out_of_range_motifs_and_caps_are_refused_with_the_limit(bridge):
    bridge.ok("new_scene")
    panel(bridge, finish=False)
    assert "depth" in bridge.refuse("wood_relief", "bad_args", name="panel", field=CIRCLE, depth=0.0)
    assert "4" in bridge.refuse("wood_relief", "bad_args", name="panel", field=CIRCLE, rings=5)
    assert "4" in bridge.refuse("wood_relief", "bad_args", name="panel", field=CIRCLE, petals=3)
    assert "8" in bridge.refuse("wood_relief", "bad_args", name="panel", field=CIRCLE, motif="acanthus", leaves=9)
    assert "400000" in bridge.refuse("wood_relief", "bad_args", name="panel", field=CIRCLE, triangles=400001)
    message = bridge.refuse("wood_relief", "bad_args", name="panel", field=CIRCLE, depth=0.0125)
    assert "40%" in message and "11.7 mm" in message, message
    message = bridge.refuse("wood_relief", "bad_args", name="panel", field={"shape": "circle", "centre": [0.0, 0.0], "radius": 0.05}, scale=0.12)
    overflow = float(message.split("overflows its field by ")[1].split(" m")[0])
    assert 0.005 < overflow < 0.02, message
    message = bridge.refuse("wood_relief", "bad_args", name="panel", field=CIRCLE, motif="acanthus", triangles=5000)
    assert "cap of 5000" in message, message
    capped = carve(bridge, "rosette", triangles=30000)
    assert capped["relief"]["triangles"] <= 30000 and capped["relief"]["triangle_cap"] == 30000


def test_a_field_off_the_face_or_on_a_curved_face_is_refused(bridge):
    bridge.ok("new_scene")
    panel(bridge, finish=False)
    message = bridge.refuse("wood_relief", "bad_args", name="panel", field={"shape": "rect", "corners": [[-0.1, -0.1], [0.1, 0.14]]})
    assert "outline" in message and "top" in message, message
    message = bridge.refuse("wood_relief", "bad_args", name="panel", field={"shape": "rect", "corners": [[-0.1, -0.1], [0.1, 0.1245]]})
    assert "outline" in message, message
    bridge.ok("wood_stock", name="seat", species="elm", cut="flat_sawn", start=[-0.25, 1, 0.42], end=[0.25, 1, 0.42], width=0.4, thickness=0.05, up=[0, 0, 1], seed=1)
    bridge.ok("wood_saw", name="seat", outline=[[0.22 * math.cos(a), 0.18 * math.sin(a)] for a in numpy.linspace(0.0, math.tau, 48, endpoint=False)])
    assert "outline" in bridge.refuse("wood_relief", "bad_args", name="seat", field={"shape": "circle", "centre": [0.17, 0.1], "radius": 0.05}, depth=0.006)
    bridge.ok("wood_relief", name="seat", field={"shape": "circle", "centre": [0.0, 0.0], "radius": 0.08}, depth=0.006, rings=1, petals=8)
    bridge.ok("wood_stock", name="carved", species="elm", cut="flat_sawn", start=[-0.25, 2, 0.42], end=[0.25, 2, 0.42], width=0.4, thickness=0.05, up=[0, 0, 1], seed=1)
    bridge.ok("wood_saw", name="carved", outline=[[0.22 * math.cos(a), 0.18 * math.sin(a)] for a in numpy.linspace(0.0, math.tau, 48, endpoint=False)])
    bridge.ok("wood_carve", name="carved", depth=0.02, seed=1)
    message = bridge.refuse("wood_relief", "bad_args", name="carved", field={"shape": "circle", "centre": [0.0, 0.0], "radius": 0.08}, depth=0.006)
    assert "top face is not flat" in message, message
    bridge.ok("wood_stock", name="leg", species="beech", cut="riven", start=[0, 3, 0], end=[0, 3, 0.4], width=0.05, thickness=0.05, seed=2)
    bridge.ok("wood_turn", name="leg", profile="cylinder", diameter=0.045, seed=2)
    message = bridge.refuse("wood_relief", "bad_args", name="leg", face="front", field={"shape": "rect", "corners": [[-0.05, -0.01], [0.05, 0.01]]}, depth=0.003)
    assert "front face is not flat" in message, message
    bridge.ok("wood_stock", name="hoop", species="ash", cut="riven", start=[-0.4, 4, 0], end=[0.4, 4, 0], width=0.06, thickness=0.02, up=[0, 0, 1], seed=3)
    bridge.ok("wood_bend", name="hoop", form=[[0.8 / math.pi * math.cos(a), 4.0, 0.8 / math.pi * math.sin(a)] for a in numpy.linspace(math.pi, 0.0, 25)])
    message = bridge.refuse("wood_relief", "bad_args", name="hoop", field={"shape": "rect", "corners": [[-0.15, -0.02], [0.15, 0.02]]}, depth=0.004)
    assert "not flat" in message, message


def test_joints_and_carving_keep_each_other(bridge):
    bridge.ok("new_scene")
    panel(bridge)
    bridge.ok("wood_stock", name="spindle", species="ash", cut="riven", start=[0.04, 0.04, 0.03], end=[0.04, 0.04, 0.3], width=0.02, thickness=0.02, seed=4)
    bridge.ok("wood_turn", name="spindle", profile="cylinder", diameter=0.018, seed=4)
    bridge.ok("wood_joint", kind="round", host="panel", member="spindle", end="start", depth=0.015)
    message = bridge.refuse("wood_relief", "bad_args", name="panel", field=CIRCLE)
    assert "reaches the round joint between panel and spindle" in message, message
    socket = heights("panel", [(0.04, 0.04)])
    report = bridge.ok("wood_relief", name="panel", field={"shape": "circle", "centre": [-0.04, -0.03], "radius": 0.06}, rings=1, petals=8)
    assert report["closed"] and numpy.allclose(heights("panel", [(0.04, 0.04)]), socket)
    assert "round:panel:spindle" in bpy.data.objects["panel"]["wood_joints"]
    bridge.ok("new_scene")
    panel(bridge)
    carve(bridge, "rosette", field={"shape": "circle", "centre": [0.0, 0.0], "radius": 0.06}, rings=2, petals=10)
    samples = grid("rosette", 0.004)
    samples = samples[numpy.hypot(samples[:, 0], samples[:, 1]) < 0.058]
    carved = heights("panel", samples)
    front = float(world_points("panel")[:, 1].min())
    bridge.ok("wood_stock", name="rail", species="beech", cut="riven", start=[0.0, -0.4, 0.012], end=[0.0, front, 0.012], width=0.02, thickness=0.02, seed=5)
    bridge.ok("wood_turn", name="rail", profile="cylinder", diameter=0.016, seed=5)
    short = bridge.call("wood_joint", kind="round", host="panel", member="rail", end="end", depth=0.02)
    if not short["ok"]:
        rail = bpy.data.objects["rail"]
        bridge.ok("transform", name="rail", location=list(rail.location + Vector((0.0, short["error"]["detail"]["got"]["gap_mm"] / 1000.0, 0.0))))
        bridge.ok("wood_joint", kind="round", host="panel", member="rail", end="end", depth=0.02)
    assert numpy.abs(heights("panel", samples) - carved).max() < 1e-6
    assert soundness("panel")[0]


def test_a_carved_part_stays_a_wood_part(bridge):
    bridge.ok("new_scene")
    panel(bridge)
    obj = bpy.data.objects["panel"]
    frame, finish = obj["wood_frame"], json.loads(obj["wood_frame"]).get("finish")
    carve(bridge, "rosette", rings=2, petals=12)
    assert obj["wood_frame"] == frame and json.loads(obj["wood_frame"]).get("finish") == finish
    points = local_points("panel")
    expected, fibres = grain_coordinates(points, json.loads(frame))
    stored = numpy.array([tuple(item.vector) for item in obj.data.attributes["grain"].data])
    assert numpy.abs(stored - expected).max() < 1e-5
    normals = face_normals("panel")[face_kinds("panel") == WALL]
    assert (numpy.abs(normals[:, 0]) > 0.9).sum() > 10
    assert obj.data.materials[0].name.startswith("timber_beech_oil") and len(obj.data.materials) == 1
    bridge.ok("wood_finish", names=["panel"], finish="wax")
    aged = bridge.ok("wood_age", names=["panel"], years=60, dents=False, only_given=True,
                     contacts=[{"kind": "hand", "point": [0.0, 0.0, TOP], "radius": 0.06}])
    assert aged["parts"]["panel"]
    world = world_points("panel")
    dust = numpy.array([item.value for item in obj.data.attributes["dust"].data])
    wear = numpy.array([item.value for item in obj.data.attributes["wear"].data])
    ground = face_vertices("panel", face_kinds("panel") == GROUND)
    high = numpy.nonzero(world[:, 2] > world[:, 2].max() - 0.25 * DEPTH)[0]
    assert dust[ground].mean() > dust[high].mean() and wear[high].mean() > wear[ground].mean(), (dust[ground].mean(), dust[high].mean())
    assert bridge.ok("wood_assemble", name="piece", names=["panel"], uv=False)


def test_each_face_of_the_grain_frame_takes_a_panel(bridge):
    bridge.ok("new_scene")
    bridge.ok("wood_stock", name="beam", species="oak", cut="quarter_sawn", start=[-0.2, 0, 0.05], end=[0.2, 0, 0.05], width=0.1, thickness=0.1, up=[0, 0, 1], seed=1)
    small = {"shape": "circle", "centre": [0.0, 0.0], "radius": 0.035}
    bounds = world_points("beam")
    for face, axis, level in (("front", 1, bounds[:, 1].min()), ("back", 1, bounds[:, 1].max()), ("bottom", 2, bounds[:, 2].min()), ("end", 0, bounds[:, 0].max())):
        report = bridge.ok("wood_relief", name="beam", face=face, field=small, depth=0.004, rings=1, petals=6, centre="dome")
        assert report["relief"]["face"] == face
        world = world_points("beam")[face_vertices("beam", face_kinds("beam") > 0)]
        span = world[:, axis].max() - world[:, axis].min()
        nearest = numpy.abs(world[:, axis] - level).min()
        assert 0.004 < span < 0.0055 and nearest < 0.002, (face, span, nearest)


run(globals())
