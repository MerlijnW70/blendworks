import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy
import numpy
from mathutils import Vector

from harness import run
from carving_compose_helpers import board_plan, clean_outcome, make_board, mesh_problems, run_call, sequence, sound, unchanged_outside, vertices

PANEL = {"species": "beech", "cut": "flat_sawn", "seed": 5, "width": 0.36, "thickness": 0.032, "start": [-0.26, 0.0, 0.016], "end": [0.26, 0.0, 0.016],
         "up": [0.0, 0.0, 1.0]}
TOP = 0.032
TEETH = {"kind": "border", "motif": "teeth", "start": [-0.23, 0.158], "end": [0.23, 0.158], "width": 0.014, "pitch": 0.014}
DIAMONDS = {"kind": "border", "motif": "diamonds", "start": [-0.23, -0.158], "end": [0.23, -0.158], "width": 0.014, "pitch": 0.014}
SIDES = [{"kind": "border", "motif": "stars", "start": [x, -0.135], "end": [x, 0.135], "width": 0.014, "pitch": 0.014} for x in (-0.238, 0.238)]
SWIRL = {"kind": "rosette", "style": "swirl", "centre": [0.17, -0.083], "radius": 0.05, "points": 12}
ROSE = {"kind": "tracery", "pattern": "rose", "centre": [0.12, 0.07], "radius": 0.06, "foils": 8}
ACANTHUS = {"field": {"shape": "circle", "centre": [-0.1, 0.0], "radius": 0.105}, "depth": 0.009, "motif": "acanthus"}
TUDOR = {"field": {"shape": "circle", "centre": [0.07, -0.085], "radius": 0.045}, "depth": 0.006, "motif": "tudor_rose"}
STAR = {"kind": "rosette", "style": "star", "centre": [0.185, -0.09], "radius": 0.03, "points": 12}
SMALL_SWIRL = {"kind": "rosette", "style": "swirl", "centre": [0.195, -0.01], "radius": 0.025, "points": 10}
SQUARE = [[-0.03, -0.03], [0.03, -0.03], [0.03, 0.03], [-0.03, 0.03]]
GENERATED = range(5)


def panel(bridge, name="panel", finish=False):
    bridge.ok("wood_stock", name=name, **PANEL)
    if finish:
        bridge.ok("wood_finish", names=[name], finish="oil")
    return bpy.data.objects[name]


def box(centre, radius, grow=0.0):
    return ((centre[0] - radius - grow, centre[1] - radius - grow), (centre[0] + radius + grow, centre[1] + radius + grow))


def band(element):
    (x0, y0), (x1, y1) = element["start"], element["end"]
    half = element["width"] / 2.0
    return ((min(x0, x1) - half, min(y0, y1) - half), (max(x0, x1) + half, max(y0, y1) + half))


def field_box(args):
    field = args["field"]
    if field["shape"] == "circle":
        return box(field["centre"], field["radius"])
    (x0, y0), (x1, y1) = field["corners"]
    return ((min(x0, x1), min(y0, y1)), (max(x0, x1), max(y0, y1)))


def chips(elements, **args):
    return ("wood_chip_carve", dict(elements=elements, **args), [band(item) if item["kind"] == "border" else box(item["centre"], item["radius"]) for item in elements])


def relief(args):
    return ("wood_relief", args, [field_box(args)])


def pierce(openings):
    return ("wood_pierce", {"openings": openings}, [box(item["centre"], item["radius"], 0.002) if item["kind"] == "tracery" else
                                                     (tuple(numpy.min(item["points"], axis=0) - 0.002), tuple(numpy.max(item["points"], axis=0) + 0.002)) for item in openings])


def carve_all(bridge, name, calls):
    for call in calls:
        outcome = run_call(bridge, name, call)
        assert outcome["ok"] and clean_outcome(outcome), (call[0], call[1], outcome)


def top_height(name, points):
    obj = bpy.data.objects[name]
    inverse = obj.matrix_world.inverted()
    found = []
    for x, y in points:
        origin, direction = inverse @ Vector((x, y, 1.0)), (inverse.to_3x3() @ Vector((0.0, 0.0, -1.0))).normalized()
        hit, location, _, _ = obj.ray_cast(origin, direction)
        found.append((obj.matrix_world @ location).z if hit else numpy.nan)
    return numpy.array(found)


def test_chips_hold_along_the_long_edges_of_a_wide_board(bridge):
    for elements, angle in (([TEETH], 65.0), ([DIAMONDS], 65.0), ([SWIRL], 55.0), ([TEETH, DIAMONDS] + SIDES + [SWIRL], 60.0)):
        bridge.ok("new_scene")
        panel(bridge)
        report = bridge.ok("wood_chip_carve", name="panel", elements=elements, angle=angle, hand=0.0)
        assert report["closed"] and sound("panel"), (elements, mesh_problems("panel"))
        assert sum(entry["chips"] for entry in report["carving"]["elements"]) >= len(elements)


def test_a_large_acanthus_and_a_default_frieze_fit_their_fields(bridge):
    bridge.ok("new_scene")
    panel(bridge)
    report = bridge.ok("wood_relief", name="panel", **ACANTHUS)
    assert report["closed"] and sound("panel"), mesh_problems("panel")
    assert report["relief"]["deepest"] > 0.009 and report["relief"]["scale"] > 0.18, report["relief"]
    square = {"shape": "rect", "corners": [[0.08, -0.06], [0.2, 0.06]]}
    frieze = bridge.ok("wood_relief", name="panel", field=square, depth=0.006, motif="frieze")
    assert frieze["closed"] and sound("panel") and frieze["relief"]["elements"] > 0, mesh_problems("panel")
    assert frieze["relief"]["scale"] < 0.12 * 0.92, frieze["relief"]
    bridge.ok("new_scene")
    panel(bridge)
    message = bridge.refuse("wood_relief", "bad_args", name="panel", triangles=5000, **ACANTHUS)
    assert "cap of 5000" in message, message


def test_the_tools_compose_in_any_order_and_keep_earlier_carving(bridge):
    calls = [pierce([ROSE]), relief(ACANTHUS), relief(TUDOR), chips([TEETH, DIAMONDS]), chips(SIDES), chips([STAR, SMALL_SWIRL], angle=55.0)]
    for order in ((0, 1, 2, 3, 4, 5), (5, 2, 4, 1, 3, 0)):
        bridge.ok("new_scene")
        panel(bridge)
        for index in order:
            before = vertices("panel")
            outcome = run_call(bridge, "panel", calls[index])
            assert outcome["ok"] and not any(outcome["problems"].values()), (order, index, outcome)
            assert unchanged_outside(before, vertices("panel"), calls[index][2]), (order, index)


def test_carving_that_overlaps_earlier_carving_is_refused(bridge):
    bridge.ok("new_scene")
    panel(bridge)
    carve_all(bridge, "panel", [relief(TUDOR), pierce([ROSE]), chips([STAR])])
    before = vertices("panel")
    free = {"kind": "rosette", "style": "star", "centre": [-0.15, 0.0], "radius": 0.02, "points": 8}
    clash = bridge.refuse("wood_chip_carve", "bad_args", name="panel", elements=[free, {"kind": "rosette", "style": "star", "centre": [0.07, -0.05], "radius": 0.02, "points": 8}])
    assert "elements[1] (rosette)" in clash and "carving already there" in clash, clash
    over = bridge.refuse("wood_relief", "bad_args", name="panel", field={"shape": "circle", "centre": [0.2, -0.09], "radius": 0.03}, depth=0.006)
    assert "overlaps carving already cut into the top face" in over, over
    through = bridge.refuse("wood_pierce", "bad_args", name="panel", openings=[{"kind": "tracery", "pattern": "trefoil", "centre": [0.07, -0.085], "radius": 0.03}])
    assert "opening 0" in through and "carving already cut into the top face" in through, through
    below = bridge.refuse("wood_pierce", "bad_args", name="panel", openings=[{"kind": "outline", "points": [[0.0, -0.11], [0.023, -0.11], [0.023, -0.09], [0.0, -0.09]]}])
    assert "opening 0" in below and "carving already cut" in below, below
    assert numpy.array_equal(before, vertices("panel"))


def test_carving_next_to_an_opening_keeps_its_bar(bridge):
    bridge.ok("new_scene")
    panel(bridge)
    carve_all(bridge, "panel", [pierce([{"kind": "outline", "points": SQUARE}])])
    near = dict(TEETH, start=[-0.03, 0.0335 + 0.007], end=[0.03, 0.0335 + 0.007], width=0.014, pitch=0.014)
    too_near = dict(near, start=[-0.03, 0.031 + 0.007], end=[0.03, 0.031 + 0.007])
    message = bridge.refuse("wood_chip_carve", "bad_args", name="panel", elements=[too_near])
    assert "elements[0] (border)" in message and "pierced opening" in message and "3.0 mm" in message, message
    field = {"shape": "rect", "corners": [[-0.05, -0.0335], [0.05, -0.09]]}
    close = {"shape": "rect", "corners": [[-0.05, -0.0315], [0.05, -0.09]]}
    message = bridge.refuse("wood_relief", "bad_args", name="panel", field=close, depth=0.006)
    assert "pierced opening" in message, message
    side = {"kind": "rosette", "style": "star", "centre": [0.0535, 0.0], "radius": 0.02, "points": 8}
    carve_all(bridge, "panel", [chips([near]), relief({"field": field, "depth": 0.006, "motif": "rosette"}), chips([side])])
    loose = bridge.refuse("wood_pierce", "bad_args", name="panel", openings=[{"kind": "tracery", "pattern": "wheel", "centre": [0.15, 0.1], "radius": 0.05, "foils": 3}])
    assert "opening 0" in loose and "past its" in loose, loose
    bar = top_height("panel", [(0.0, 0.0317), (0.0, -0.0317), (0.0317, 0.0)])
    assert numpy.allclose(bar, top_height("panel", [(-0.2, 0.0)])[0], atol=2e-5), bar


def test_two_fields_two_millimetres_apart_keep_the_wood_between(bridge):
    bridge.ok("new_scene")
    panel(bridge)
    left = {"field": {"shape": "rect", "corners": [[-0.15, -0.08], [-0.001, 0.08]]}, "depth": 0.008, "motif": "rosette"}
    right = {"field": {"shape": "rect", "corners": [[0.001, -0.08], [0.15, 0.08]]}, "depth": 0.008, "motif": "tudor_rose"}
    carve_all(bridge, "panel", [relief(left), relief(right)])
    between = top_height("panel", [(0.0, y) for y in numpy.linspace(-0.07, 0.07, 15)])
    level = top_height("panel", [(0.2, 0.0)])[0]
    assert numpy.allclose(between, level, atol=2e-5), between
    sides = top_height("panel", [(-0.003, 0.075), (0.003, 0.075)])
    assert numpy.all(sides < level - 0.007), sides


def test_the_same_calls_give_the_same_mesh(bridge):
    calls = [chips([TEETH, SWIRL], angle=55.0, hand=4.0, seed=3), pierce([ROSE]), relief(dict(TUDOR, seed=7))]
    meshes = []
    for _ in range(2):
        bridge.ok("new_scene")
        panel(bridge)
        carve_all(bridge, "panel", calls)
        meshes.append(vertices("panel"))
    assert meshes[0].shape == meshes[1].shape and numpy.abs(meshes[0] - meshes[1]).max() <= 1e-9


def test_generated_boards_and_layouts_carve_or_refuse_cleanly(bridge):
    carved = refused = 0
    for seed in GENERATED:
        rng = random.Random(seed)
        bridge.ok("new_scene")
        plan = board_plan(rng)
        make_board(bridge, f"board{seed}", plan)
        for call in sequence(plan, rng)[:4]:
            outcome = run_call(bridge, f"board{seed}", call)
            assert clean_outcome(outcome), (seed, plan, call, outcome)
            carved += outcome["ok"]
            refused += not outcome["ok"]
    assert carved >= 8 and refused >= 1, (carved, refused)


def test_a_carved_panel_renders_under_a_raking_light(bridge):
    bridge.ok("new_scene")
    panel(bridge, finish=True)
    carve_all(bridge, "panel", [pierce([ROSE]), relief(ACANTHUS), relief(TUDOR), chips([TEETH, DIAMONDS] + SIDES), chips([STAR, SMALL_SWIRL], angle=55.0)])
    bridge.ok("photo_studio", names=["panel"], view="front", elevation=60.0, fill=0.95, ratio=8.0)
    bridge.ok("add_light", type="area", name="raking", location=[-0.9, 0.25, 0.09], target=[0.0, 0.0, TOP], energy=20.0, size=0.4)
    bridge.ok("render_final", path="carved_panel.png", camera="studio_camera", width=800, height=600, samples=32, device="cpu", preview=False)
    path = os.path.join(bridge.workspace, "carved_panel.png")
    image = bpy.data.images.load(path)
    try:
        pixels = numpy.array(image.pixels[:]).reshape(image.size[1], image.size[0], 4)[:, :, :3].mean(axis=2)
    finally:
        bpy.data.images.remove(image)
    assert os.path.getsize(path) > 100_000 and pixels.std() > 0.05, pixels.std()


run(globals())
