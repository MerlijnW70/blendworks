import math
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bmesh
import bpy
import numpy
from mathutils.bvhtree import BVHTree

from harness import run
from blendworks_bridge.core.topology import manifold_report
from blendworks_bridge.packs.products.carving_common.tidy import tidy
from carving_joinery_helpers import (BLOCK, CASING, LOCK, RAIL, STILE, THICKNESS, build_casing, build_door, door_plan, frame_border, front_face, local_points, manifold,
                                     panels_of)

ROSETTE = {"kind": "rosette", "style": "star", "centre": [0.0, 0.0], "radius": 0.025, "points": 10}
CUTS = ("flat_sawn", "quarter_sawn", "rift_sawn")
SPECIES = ("oak", "beech", "walnut", "ash")
DOORS = range(2)
CASINGS = (1, 6)


def sound(name):
    report = manifold(name)
    return report["manifold"] and report["open_edges"] == 0 and report["pinched_vertices"] == 0


def board(bridge, name, centre, direction, up, length, width=0.11, thickness=THICKNESS, species="oak", cut="quarter_sawn", seed=1):
    centre, direction = numpy.asarray(centre, dtype=float), numpy.asarray(direction, dtype=float)
    start, end = centre - direction * length / 2.0, centre + direction * length / 2.0
    bridge.ok("wood_stock", name=name, species=species, cut=cut, seed=seed, width=width, thickness=thickness, start=list(start), end=list(end), up=list(up))
    return bpy.data.objects[name]


def unit(rng):
    vector = numpy.array([rng.gauss(0.0, 1.0) for _ in range(3)])
    return vector / numpy.linalg.norm(vector)


def across(direction, rng):
    other = unit(rng)
    other = other - direction * float(other @ direction)
    return other / numpy.linalg.norm(other)


def test_fresh_boards_are_flat_wherever_they_lie(bridge):
    rng = random.Random(11)
    for index in range(8):
        bridge.ok("new_scene")
        direction = unit(rng)
        up = across(direction, rng)
        reach = rng.uniform(0.0, 9.5)
        centre = unit(rng) * reach
        length = rng.uniform(0.3, 2.4)
        board(bridge, "b", centre, direction, up, length, species=rng.choice(SPECIES), cut=rng.choice(CUTS), seed=rng.randint(0, 999))
        for face in ("top", "bottom"):
            element = dict(ROSETTE, centre=[rng.uniform(-length / 2.0 + 0.04, length / 2.0 - 0.04), 0.0])
            report = bridge.ok("wood_chip_carve", name="b", face=face, elements=[element], seed=rng.randint(0, 99))
            assert report["closed"] and report["carving"]["elements"][0]["chips"] == 30, (index, face, report["carving"])
        assert sound("b"), (index, manifold("b"))


def test_the_same_board_far_apart_takes_the_same_chips(bridge):
    carved = []
    for centre in ([0.0, 0.0, 0.0], [6.1, -7.3, 2.9], [-8.6, 4.4, -1.7]):
        bridge.ok("new_scene")
        board(bridge, "b", centre, [0.0, 0.0, 1.0], [0.0, -1.0, 0.0], 2.1, seed=7)
        before = {tuple(point) for point in local_points("b")}
        bridge.ok("wood_chip_carve", name="b", elements=[ROSETTE, dict(ROSETTE, centre=[0.9, 0.0], style="swirl")], hand=3.0, seed=4)
        carved.append(numpy.array([point for point in local_points("b") if tuple(point) not in before]))
    for other in carved[1:]:
        assert other.shape == carved[0].shape and numpy.abs(other - carved[0]).max() <= 1e-6, numpy.abs(other - carved[0]).max()


def test_a_face_cut_by_joints_elsewhere_is_still_flat_where_the_chips_go(bridge):
    bridge.ok("new_scene")
    board(bridge, "stile", [0.0, 0.0, 1.05], [0.0, 0.0, 1.0], [0.0, -1.0, 0.0], 2.1)
    board(bridge, "rail", [0.33, 0.0, 1.0], [1.0, 0.0, 0.0], [0.0, -1.0, 0.0], 0.55, width=0.2)
    bridge.ok("wood_joint", kind="square", host="stile", member="rail", end="start", depth=0.06, fit=True)
    board(bridge, "panel", [0.33, 0.0, 1.55], [0.0, 0.0, 1.0], [0.0, -1.0, 0.0], 0.88, width=0.5, thickness=0.016)
    bridge.ok("wood_joint", kind="groove", host="stile", member="panel")
    for name, element in (("stile", dict(ROSETTE, centre=[0.5, 0.0])), ("rail", ROSETTE), ("panel", dict(ROSETTE, radius=0.015))):
        report = bridge.ok("wood_chip_carve", name=name, elements=[element])
        assert report["closed"] and sound(name), name


def test_chips_follow_a_face_that_departs_from_a_plane(bridge):
    bridge.ok("new_scene")
    board(bridge, "bowed", [0.0, 0.0, 0.0175], [1.0, 0.0, 0.0], [0.0, 0.0, 1.0], 1.8, width=0.2)
    form = [[x, 0.0, 0.0175 + 0.004 * (1.0 - (x / 0.9) ** 2)] for x in numpy.linspace(-0.9, 0.9, 25)]
    bridge.ok("wood_bend", name="bowed", form=form)
    obj = bpy.data.objects["bowed"]
    mesh = obj.data
    surface = BVHTree.FromPolygons([vertex.co.copy() for vertex in mesh.vertices], [tuple(polygon.vertices) for polygon in mesh.polygons])
    before = {tuple(vertex.co) for vertex in mesh.vertices}
    elements = [dict(ROSETTE, centre=[x, 0.0], radius=0.04, points=12) for x in (-0.6, 0.0, 0.6)]
    report = bridge.ok("wood_chip_carve", name="bowed", elements=elements, hand=0.0)
    assert report["closed"] and sound("bowed")
    rims = [vertex.co for vertex in mesh.vertices if tuple(vertex.co) not in before and surface.find_nearest(vertex.co)[3] < 1e-3]
    assert len(rims) == 108 and max(surface.find_nearest(point)[3] for point in rims) < 2e-6, len(rims)


def stile_and_rail(bridge, across_thickness=None):
    bridge.ok("new_scene")
    board(bridge, "stile", [0.0, 0.0, 0.0175], [1.0, 0.0, 0.0], [0.0, 0.0, 1.0], 0.6)
    board(bridge, "rail", [0.0, -0.2525, 0.0175], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0], 0.395, width=0.08)
    args = {"across_width": 0.06} if across_thickness is None else {"across_width": 0.06, "across_thickness": across_thickness}
    return bridge.ok("wood_joint", kind="square", host="stile", member="rail", depth=0.06, fit=True, **args)


def test_a_groove_runs_through_mortises_with_their_tenons_in_place(bridge):
    widths = []
    for order in (("groove",), ("square", "groove"), ("groove", "square")):
        bridge.ok("new_scene")
        board(bridge, "stile", [0.0, 0.0, 1.0], [0.0, 0.0, 1.0], [0.0, -1.0, 0.0], 2.0)
        board(bridge, "rail", [0.3275, 0.0, 1.0], [1.0, 0.0, 0.0], [0.0, -1.0, 0.0], 0.545, width=0.15)
        board(bridge, "panel", [0.3, 0.0, 1.0], [0.0, 0.0, 1.0], [0.0, -1.0, 0.0], 1.4, width=0.4, thickness=0.016)
        reports = {}
        for kind in order:
            member = "rail" if kind == "square" else "panel"
            args = {"end": "start", "depth": 0.06, "across_width": 0.1, "across_thickness": 0.012, "fit": True} if kind == "square" else {}
            reports[kind] = bridge.ok("wood_joint", kind=kind, host="stile", member=member, **args)
        groove = reports["groove"]
        widths.append(groove["width"])
        assert groove["depth"] == 0.01 and abs(groove["width"] - 0.016) < 0.001 and groove["width"] == widths[0], (order, groove)
        for name in ("stile", "rail", "panel"):
            assert sound(name), (order, name, manifold(name))
        if "square" in reports:
            square = reports["square"]
            assert (square["across_width"], square["across_thickness"], square["tenon_length"]) == (0.1, 0.012, 0.06), square
            tenon = [point for point in local_points("rail") if point[0] < -0.2725 + 0.001]
            assert tenon and min(point[0] for point in tenon) < -0.2725 - 0.05, order


def test_a_groove_that_cannot_be_cut_is_refused_with_its_reason(bridge):
    bridge.ok("new_scene")
    board(bridge, "stile", [0.0, 0.0, 1.0], [0.0, 0.0, 1.0], [0.0, -1.0, 0.0], 2.0)
    board(bridge, "rail", [0.3275, 0.0, 1.0], [1.0, 0.0, 0.0], [0.0, -1.0, 0.0], 0.545, width=0.15)
    bridge.ok("wood_joint", kind="square", host="stile", member="rail", end="start", depth=0.06, fit=True)
    board(bridge, "panel", [0.4, 0.0, 1.0], [0.0, 0.0, 1.0], [0.0, -1.0, 0.0], 1.4, width=0.4, thickness=0.016)
    reply = bridge.call("wood_joint", kind="groove", host="stile", member="panel")
    assert reply["error"]["detail"]["code"] == "geometry" and reply["error"]["detail"]["got"]["short_mm"] > 140.0, reply["error"]
    assert "the panel's edge does not reach stile" in reply["error"]["message"], reply["error"]


def test_a_relief_field_is_measured_to_the_mortise_itself(bridge):
    stile_and_rail(bridge, across_thickness=0.025)
    field = {"shape": "rect", "corners": [[0.0315, -0.03], [0.09, 0.03]]}
    message = bridge.refuse("wood_relief", "bad_args", name="stile", field=field, depth=0.006, motif="rosette")
    assert "reaches the square joint between stile and rail: it comes within 1.5 mm" in message, message
    report = bridge.ok("wood_relief", name="stile", field=dict(field, corners=[[0.032, -0.03], [0.09, 0.03]]), depth=0.006, motif="rosette")
    assert report["closed"] and sound("stile")


def test_a_field_crossing_a_mortise_or_on_a_copy_is_refused(bridge):
    stile_and_rail(bridge, across_thickness=0.025)
    across = bridge.refuse("wood_relief", "bad_args", name="stile", field={"shape": "rect", "corners": [[-0.05, -0.004], [0.05, 0.004]]}, depth=0.006, motif="rosette")
    assert "reaches the square joint between stile and rail: it comes within 0.0 mm" in across, across
    bridge.ok("duplicate", name="stile", new_name="copy", offset=[0.0, 0.0, 0.5])
    near = bridge.refuse("wood_relief", "bad_args", name="copy", field={"shape": "rect", "corners": [[0.0315, -0.03], [0.09, 0.03]]}, depth=0.006, motif="rosette")
    assert "reaches the square joint between copy and rail: it comes within 1.5 mm" in near, near


def test_a_joint_kept_as_a_point_is_measured_from_its_mouth(bridge):
    bridge.ok("new_scene")
    board(bridge, "top", [0.0, 0.0, 0.0175], [1.0, 0.0, 0.0], [0.0, 0.0, 1.0], 0.6, width=0.2)
    board(bridge, "post", [0.0, 0.0, 0.085], [0.0, 0.0, -1.0], [1.0, 0.0, 0.0], 0.1, width=0.02, thickness=0.02)
    bridge.ok("wood_joint", kind="butt", host="top", member="post")
    near = bridge.refuse("wood_relief", "bad_args", name="top", field={"shape": "rect", "corners": [[0.0015, -0.05], [0.09, 0.05]]}, depth=0.006, motif="rosette")
    assert "reaches the butt joint between top and post: it comes within 1.5 mm" in near, near
    assert bridge.ok("wood_relief", name="top", field={"shape": "rect", "corners": [[0.0025, -0.05], [0.09, 0.05]]}, depth=0.006, motif="rosette")["closed"]


def test_a_housing_across_a_face_leaves_both_sides_flat(bridge):
    bridge.ok("new_scene")
    board(bridge, "side", [0.0, 0.0, 0.0125], [1.0, 0.0, 0.0], [0.0, 0.0, 1.0], 0.6, width=0.2, thickness=0.025)
    board(bridge, "shelf", [0.1, 0.0, 0.1245], [0.0, 0.0, 1.0], [1.0, 0.0, 0.0], 0.2, width=0.2, thickness=0.018)
    bridge.ok("wood_joint", kind="housing", host="side", member="shelf", end="start")
    over = bridge.refuse("wood_chip_carve", "bad_args", name="side", elements=[dict(ROSETTE, centre=[0.1, 0.0], radius=0.02)])
    assert "elements[0] (rosette)" in over, over
    for x in (-0.15, 0.2):
        report = bridge.ok("wood_chip_carve", name="side", elements=[dict(ROSETTE, centre=[x, 0.0], radius=0.02)])
        assert report["closed"] and sound("side"), x


def test_tidying_never_reuses_an_edge_that_crosses_an_ngon(bridge):
    bm = bmesh.new()
    try:
        a, b, c, d = (bm.verts.new(point) for point in ((0.0, 0.0, 0.0), (0.1, 0.05, 0.0), (0.0, 0.1, 0.0), (-0.1, 0.05, 0.0)))
        bm.faces.new((a, b, c, d))
        bm.faces.new((a, c, b))
        bm.faces.new((a, d, c))
        tidy(bm, set())
        assert manifold_report(bm)["manifold"] and len(bm.faces) == 4 and all(len(face.verts) == 3 for face in bm.faces)
    finally:
        bm.free()


def test_a_rail_field_well_clear_of_its_tenons_is_carved(bridge):
    for clear in (0.06, 0.09):
        bridge.ok("new_scene")
        board(bridge, "stile", [0.0, 0.0, 1.05], [0.0, 0.0, 1.0], [0.0, -1.0, 0.0], 2.1)
        board(bridge, "other", [0.79, 0.0, 1.05], [0.0, 0.0, 1.0], [0.0, -1.0, 0.0], 2.1)
        board(bridge, "rail", [0.395, 0.0, 1.0], [1.0, 0.0, 0.0], [0.0, -1.0, 0.0], 0.68, width=0.2)
        for host, end in (("stile", "start"), ("other", "end")):
            bridge.ok("wood_joint", kind="square", host=host, member="rail", end=end, depth=0.06, fit=True)
        x = 0.34 - clear - 0.06
        for centre in ([x, 0.0], [-x, 0.0]):
            report = bridge.ok("wood_relief", name="rail", field={"shape": "circle", "centre": centre, "radius": 0.06}, depth=0.006, motif="rosette")
            assert report["closed"] and sound("rail"), (clear, centre)


def test_chips_are_measured_to_the_mortise_beside_them(bridge):
    stile_and_rail(bridge, across_thickness=0.025)
    height = 0.02 * math.sqrt(3.0) / 2.0
    for edge, toward, carved in ((0.032, 1.0, True), (-0.0315, -1.0, False)):
        corners = [[edge, -0.01], [edge, 0.01], [edge + toward * height, 0.0]]
        reply = bridge.call("wood_chip_carve", name="stile", elements=[{"kind": "chip", "corners": corners}], angle=60.0, hand=0.0)
        if carved:
            assert reply["ok"] and reply["result"]["carving"]["elements"][0]["deepest"] > 0.009 and sound("stile"), reply.get("error")
        else:
            assert "elements[0] (chip) reaches a socket, mortise or tenon of stile: it comes within 1.5 mm of the square joint" in reply["error"]["message"], reply["error"]


def test_long_parts_take_friezes_and_chip_bands_without_breaking(bridge):
    for seed in CASINGS:
        rng = random.Random(seed)
        bridge.ok("new_scene")
        length = rng.uniform(1.9, 2.4)
        centre = [rng.uniform(-8.0, 8.0), rng.uniform(-8.0, 8.0), rng.uniform(0.0, 3.0)]
        up = rng.choice((-1.0, 1.0))
        board(bridge, "casing", [centre[0], centre[1], centre[2] + length / 2.0], [0.0, 0.0, 1.0], [0.0, up, 0.0], length, width=CASING, thickness=0.022,
              species=rng.choice(SPECIES), cut=rng.choice(CUTS), seed=seed)
        face = "top" if up < 0.0 else "bottom"
        half = rng.uniform(0.15, 0.5)
        middle = rng.uniform(-length / 2.0 + half + 0.05, length / 2.0 - half - 0.05)
        relief = bridge.ok("wood_relief", name="casing", face=face, field={"shape": "rect", "corners": [[middle - half, -0.03], [middle + half, 0.03]]}, depth=0.006,
                           motif="frieze", seed=seed, triangles=400000)
        assert relief["closed"] and sound("casing"), (seed, manifold("casing"))
        band = [{"kind": "border", "motif": "teeth", "start": [-length / 2.0 + 0.05, 0.035], "end": [length / 2.0 - 0.05, 0.035], "width": 0.008, "pitch": 0.008}]
        chips = bridge.ok("wood_chip_carve", name="casing", face=face, elements=band)
        assert chips["closed"] and sound("casing"), (seed, manifold("casing"))


def carve_door(bridge, plan, parts, casing, relief):
    face = front_face(plan)
    inner = plan["width"] / 2.0 - STILE
    calls = []
    for name, (low, high) in panels_of(plan).items():
        half_x, half_y = (high - low) / 2.0 - 0.03, inner - 0.03
        calls.append(("wood_chip_carve", parts["panels"][name], {"elements": frame_border(half_x, half_y), "angle": 50.0}))
        radius = min(half_x, half_y) - 0.03
        if relief:
            motif = "acanthus" if name == "upper" else "tudor_rose"
            calls.append(("wood_relief", parts["panels"][name], {"field": {"shape": "circle", "centre": [0.0, 0.0], "radius": radius}, "depth": 0.006, "motif": motif}))
        else:
            calls.append(("wood_chip_carve", parts["panels"][name], {"elements": [dict(ROSETTE, radius=min(radius, 0.06), points=24, rings=2)], "angle": 45.0}))
    calls.append(("wood_chip_carve", parts["rails"]["top"], {"elements": [{"kind": "border", "motif": "diamonds", "start": [-inner + 0.03, 0.0], "end": [inner - 0.03, 0.0],
                                                                          "width": 0.02, "pitch": 0.02}], "angle": 55.0}))
    calls.append(("wood_relief", parts["rails"]["lock"], {"field": {"shape": "rect", "corners": [[-0.18, -LOCK / 2.0 + 0.04], [0.18, LOCK / 2.0 - 0.04]]}, "depth": 0.006,
                                                         "motif": "frieze"}))
    for side in casing["sides"]:
        length = plan["height"]
        calls.append(("wood_relief", side, {"field": {"shape": "rect", "corners": [[-0.25, -0.025], [0.25, 0.025]]}, "depth": 0.006, "motif": "frieze"}))
        calls.append(("wood_chip_carve", side, {"elements": [{"kind": "border", "motif": "teeth", "start": [-length / 2.0 + 0.05, 0.035], "end": [-0.3, 0.035],
                                                              "width": 0.008, "pitch": 0.008}]}))
    for block in casing["blocks"]:
        if relief:
            calls.append(("wood_relief", block, {"field": {"shape": "circle", "centre": [0.0, 0.0], "radius": BLOCK / 2.0 - 0.012}, "depth": 0.006, "motif": "rosette"}))
        else:
            calls.append(("wood_chip_carve", block, {"elements": [dict(ROSETTE, radius=BLOCK / 2.0 - 0.015, style="compass", points=12)], "angle": 45.0}))
    for tool, name, args in calls:
        reply = bridge.call(tool, name=name, face=face, **args)
        assert reply["ok"], (plan, tool, name, args, reply.get("error"))
        assert reply["result"]["closed"] and sound(name), (plan, tool, name, manifold(name))
    return calls


def test_generated_doors_and_casings_carve_on_every_part(bridge):
    for seed in DOORS:
        plan = door_plan(random.Random(seed))
        bridge.ok("new_scene")
        parts = build_door(bridge, plan)
        casing = build_casing(bridge, plan)
        calls = carve_door(bridge, plan, parts, casing, relief=False)
        carved = {name for _, name, _ in calls}
        assert set(parts["panels"].values()) | {parts["rails"]["top"], parts["rails"]["lock"]} | set(casing["sides"]) | set(casing["blocks"]) <= carved
        for name in list(parts["panels"].values()) + parts["stiles"] + list(parts["rails"].values()):
            assert sound(name), (seed, name, manifold(name))


def test_an_oak_door_renders_under_a_raking_light(bridge):
    plan = {"centre": [0.0, 0.0, 0.0], "up": -1.0, "width": 0.9, "height": 2.1, "species": "oak", "cut": "quarter_sawn", "seed": 3}
    bridge.ok("new_scene")
    parts = build_door(bridge, plan)
    casing = build_casing(bridge, plan)
    carve_door(bridge, plan, parts, casing, relief=True)
    names = parts["stiles"] + list(parts["rails"].values()) + list(parts["panels"].values()) + casing["sides"] + [casing["head"]] + casing["blocks"]
    bridge.ok("wood_finish", names=names, finish="oil")
    studio = bridge.ok("photo_studio", names=names, view="front", elevation=5.0, fill=0.9, ratio=8.0)
    bridge.ok("add_light", type="area", name="raking", location=[-1.2, -0.25, 1.9], target=[0.0, 0.0, 1.05], energy=studio["lights"]["studio_key"] * 0.25, size=0.6)
    bridge.ok("render_final", path="carved_door.png", camera="studio_camera", width=480, height=800, samples=24, device="cpu", preview=False)
    path = os.path.join(bridge.workspace, "carved_door.png")
    image = bpy.data.images.load(path)
    try:
        pixels = numpy.array(image.pixels[:]).reshape(image.size[1], image.size[0], 4)[:, :, :3].mean(axis=2)
    finally:
        bpy.data.images.remove(image)
    assert os.path.getsize(path) > 100_000 and pixels.std() > 0.05, pixels.std()


run(globals())
