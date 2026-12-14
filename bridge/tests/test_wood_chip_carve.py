import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bmesh
import bpy
import numpy as np

from harness import run
from chip_carve_helpers import (CHIP_COUNTS, ELEMENTS, KNIFE, angle_between, board, by_apex, carve, components, facing_luminance, faces, mean_normal, near,
                                png_pixels, points, polar, top_faces, two_sides, walls)

from blendworks_bridge.core.topology import manifold_report
from blendworks_bridge.packs.products.wood_grain import grain_coordinates

SWIRL = ((0.083, 0.0), 0.041)
STRAIGHT_CHIPS = sum(CHIP_COUNTS) - CHIP_COUNTS[5]
LIGHT_SPREAD = 1.08
FREE_CHIP = [[0.0, -0.01], [0.016, 0.0], [0.0, 0.01]]
AGE_LAYERS = ("wear", "grime", "patina", "abrasion", "scuff", "dust")


def test_a_studio_board_shows_every_element_as_knife_cut_facets(bridge):
    bridge.ok("new_scene")
    board(bridge, "board")
    report = carve(bridge, "board")
    elements = report["carving"]["elements"]
    assert [entry["chips"] for entry in elements] == CHIP_COUNTS, elements
    assert all(entry["angle"] == KNIFE and entry["angles"] == [KNIFE, KNIFE] for entry in elements), elements
    chosen, co = walls("board")
    straight = [face for face in chosen if not near(face, *SWIRL)]
    groups = by_apex(straight, co)
    assert len(groups) == STRAIGHT_CHIPS and all(len(group) == 3 for group in groups.values()), (len(groups), STRAIGHT_CHIPS)
    for group in groups.values():
        assert all(abs(polar(face["normal"]) - KNIFE) < 0.01 for face in group), [polar(face["normal"]) for face in group]
        assert min(angle_between(a["normal"], b["normal"]) for a in group for b in group if a is not b) > 20.0
    swirls = components([face for face in chosen if near(face, *SWIRL)])
    assert len(swirls) == CHIP_COUNTS[5]
    for group in swirls:
        first, second = two_sides(group)
        assert first and second and angle_between(mean_normal(first), mean_normal(second)) > 60.0
        assert all(abs(polar(face["normal"]) - KNIFE) < 1.0 for face in group), sorted(polar(face["normal"]) for face in group)[:3]
    bridge.ok("photo_studio", names=["board"], view="front", elevation=55.0, fill=0.95)
    bridge.ok("render_final", path="carved.png", camera="studio_camera", width=640, height=480, samples=32, device="cpu", preview=False)
    pixels = png_pixels(os.path.join(bridge.workspace, "carved.png"))
    large = [face for face in straight if face["area"] > 1.5e-5]
    seen = facing_luminance(pixels, bpy.data.objects["studio_camera"], large, co)
    assert len(seen) == 4 and max(seen.values()) > LIGHT_SPREAD * min(seen.values()), seen


def plane_height(name, x, y):
    top, co = top_faces(name)
    face = max(top, key=lambda entry: entry["area"])
    normal, point = face["normal"], co[face["verts"][0]]
    return point[2] - (normal[0] * (x - point[0]) + normal[1] * (y - point[1])) / normal[2]


def uv_loops(name, indices):
    mesh = bpy.data.objects[name].data
    layer = mesh.uv_layers.active.data
    flat, uv = [], []
    for index in indices:
        for loop in mesh.polygons[index].loop_indices:
            flat.append(tuple(mesh.vertices[mesh.loops[loop].vertex_index].co)[:2])
            uv.append(tuple(layer[loop].uv))
    return np.array(flat), np.array(uv)


def uv_map(name, indices):
    flat, uv = uv_loops(name, indices)
    design = np.column_stack([flat, np.ones(len(flat))])
    mapping = np.linalg.lstsq(design, uv, rcond=None)[0]
    assert np.abs(design @ mapping - uv).max() < 1e-5
    return mapping


def test_each_chip_is_three_planar_walls_meeting_under_the_incentre(bridge):
    bridge.ok("new_scene")
    board(bridge, "b")
    before = points("b")
    top_before = sum(face["area"] for face in top_faces("b")[0])
    mapping = uv_map("b", [face["index"] for face in top_faces("b")[0]])
    report = carve(bridge, "b", [{"kind": "chip", "corners": FREE_CHIP}], angle=60.0)
    a, b, c = (np.array(corner) for corner in FREE_CHIP)
    sides = [np.linalg.norm(b - c), np.linalg.norm(c - a), np.linalg.norm(a - b)]
    centre = (sides[0] * a + sides[1] * b + sides[2] * c) / sum(sides)
    area = abs(np.cross(b - a, c - a)) / 2.0
    depth = 2.0 * area / sum(sides) * math.tan(math.radians(60.0))
    assert abs(report["carving"]["elements"][0]["deepest"] - depth) < 2e-5, report["carving"]
    chosen, co = walls("b")
    (apex, group), = by_apex(chosen, co).items()
    assert len(group) == 3
    normal = max(top_faces("b")[0], key=lambda face: face["area"])["normal"]
    expected = np.array([centre[0], centre[1], plane_height("b", *centre)]) - normal * depth
    assert np.abs(co[apex] - expected).max() < 1e-6, (co[apex], expected)
    found, co = faces("b")
    for face in found:
        corners = co[face["verts"]]
        assert np.abs((corners - corners[0]) @ face["normal"]).max() < 1e-6
        assert face["area"] > 1e-12
    top_after = sum(face["area"] for face in top_faces("b")[0])
    assert abs(top_before - top_after - area) < 2e-8, (top_before - top_after, area)
    outside = [point for point in before if np.linalg.norm(point[:2] - centre) > 0.02]
    assert all(np.linalg.norm(co - point, axis=1).min() < 1e-9 for point in outside)
    assert not any(bpy.data.objects["b"].data.polygons[face["index"]].use_smooth for face in top_faces("b")[0])
    carved = [face["index"] for face in top_faces("b")[0] + chosen]
    flat, uv = uv_loops("b", carved)
    assert np.abs(np.column_stack([flat, np.ones(len(flat))]) @ mapping - uv).max() < 1e-5
    mesh = bmesh.new()
    mesh.from_mesh(bpy.data.objects["b"].data)
    closed = manifold_report(mesh)
    shortest = min(edge.calc_length() for edge in mesh.edges)
    mesh.free()
    assert closed["manifold"] and shortest > 1e-7 and report["closed"], closed


def test_overlapping_deep_or_joint_reaching_chips_are_refused(bridge):
    bridge.ok("new_scene")
    board(bridge, "b")
    clash = [ELEMENTS[0], {"kind": "chip", "corners": [[0.0, 0.08], [0.01, 0.09], [0.0, 0.095]]}]
    message = bridge.refuse("wood_chip_carve", "bad_args", name="b", elements=clash)
    assert "elements[0] (border) and elements[1] (chip) overlap" in message, message
    deep = bridge.refuse("wood_chip_carve", "bad_args", name="b", elements=[ELEMENTS[0], {"kind": "chip", "corners": [[-0.03, -0.03], [0.03, 0.0], [-0.03, 0.03]]}])
    assert "elements[1] (chip)" in deep and "45%" in deep, deep
    assert bridge.call("wood_chip_carve", name="b", elements=[{"kind": "chip", "corners": [[-0.0075, -0.0085], [0.0075, 0.0], [-0.0075, 0.0085]]}], hand=0.0)["ok"]
    bridge.ok("new_scene")
    board(bridge, "b")
    bridge.ok("wood_stock", name="rail", species="beech", cut="riven", start=[0.0, -0.3, 0.0125], end=[0.0, -0.1, 0.0125], width=0.02, thickness=0.02, seed=2)
    bridge.ok("wood_joint", kind="round", host="b", member="rail", depth=0.05, diameter=0.012, fit=True)
    socket = bridge.refuse("wood_chip_carve", "bad_args", name="b", elements=[{"kind": "chip", "corners": [[-0.006, -0.09], [0.006, -0.09], [0.0, -0.078]]}])
    assert "elements[0] (chip) reaches a socket" in socket, socket
    above = [{"kind": "chip", "corners": [[-0.004, -0.084], [0.004, -0.084], [0.0, -0.077]]}]
    assert bridge.call("wood_chip_carve", name="b", elements=above, hand=0.0)["ok"]


def test_the_carved_part_keeps_its_grain_frame_joints_and_finish(bridge):
    bridge.ok("new_scene")
    obj = board(bridge, "b", finish="wax")
    frame, material = obj["wood_frame"], obj.data.materials[0].name
    count = len(obj.data.vertices)
    report = carve(bridge, "b", ELEMENTS[3:4])
    assert obj["wood_frame"] == frame and obj.data.materials[0].name == material and json.loads(frame)["finish"] == "wax"
    local = np.array([tuple(vertex.co) for vertex in obj.data.vertices])
    grain = np.array([tuple(item.vector) for item in obj.data.attributes["grain"].data])
    fibre = np.array([tuple(item.vector) for item in obj.data.attributes["fibre"].data])
    expected, _ = grain_coordinates(local, json.loads(frame))
    assert len(local) > count and np.abs(grain - expected).max() < 1e-5 and np.all(fibre[:, 0] > 0.999)
    assert report["grain"]["species"] == "beech" and report["closed"] and report["volume"] < 0.3 * 0.2 * 0.025
    assert {"knife", "border", "rosette", "swirl"} <= set(report["source"])
    assert "Barton" in report["source"]["knife"]["source"] and "Moor" in report["source"]["knife"]["source"] and report["source"]["knife"]["angle"] == KNIFE
    bridge.ok("wood_finish", names=["b"], finish="lacquer")
    bridge.ok("wood_stock", name="leg", species="beech", cut="riven", start=[0.1, 0.06, -0.4], end=[0.1, 0.06, 0.0], width=0.03, thickness=0.03, seed=3)
    bridge.ok("wood_assemble", names=["b", "leg"], name="stool")
    assert bridge.ok("wood_age", names=["stool"], years=20, dents=False)["parts"]["b"]["dust"]["max"] > 0.0


def age_values(obj):
    return {name: np.array([item.value for item in obj.data.attributes[name].data]) for name in AGE_LAYERS}


def test_chip_walls_are_fresh_wood_under_old_wear(bridge):
    bridge.ok("new_scene")
    obj = board(bridge, "b")
    bridge.ok("wood_age", names=["b"], years=40, dents=False, contacts=[{"kind": "hand", "point": [-0.083, 0.0, 0.025], "radius": 0.06, "per_day": 20}])
    old, before = age_values(obj), np.array([tuple(vertex.co) for vertex in obj.data.vertices])
    carve(bridge, "b", ELEMENTS[3:4])
    new = age_values(obj)
    local = np.array([tuple(vertex.co) for vertex in obj.data.vertices])
    match = [int(np.argmin(np.linalg.norm(before - point, axis=1))) if np.linalg.norm(before - point, axis=1).min() < 1e-9 else -1 for point in local]
    kept = np.array([index for index, found in enumerate(match) if found >= 0])
    made = np.array([index for index, found in enumerate(match) if found < 0])
    top = before[:, 2].max()
    deep, rim = made[local[made, 2] < top - 0.001], made[local[made, 2] > top - 0.0001]
    assert len(deep) == CHIP_COUNTS[3] and len(deep) + len(rim) == len(made) and len(kept) > 0
    assert old["grime"].max() > 0.1
    for name in AGE_LAYERS:
        assert np.all(new[name][deep] == 0.0) and np.allclose(new[name][kept], old[name][[match[index] for index in kept]], atol=1e-6), name
    assert new["grime"][rim].max() > 0.5 * old["grime"].max() and new["grime"][rim].max() <= old["grime"].max() + 1e-6
    bridge.ok("wood_age", names=["b"], years=40, dents=False)
    assert age_values(obj)["dust"][deep].min() > 0.0


def test_only_a_flat_face_is_carved(bridge):
    bridge.ok("new_scene")
    bridge.ok("wood_stock", name="spindle", species="ash", cut="riven", start=[0, 0, 0], end=[0, 0, 0.4], width=0.04, thickness=0.04, seed=1)
    bridge.ok("wood_turn", name="spindle", profile="spindle", diameter=0.035, seed=1)
    turned = bridge.refuse("wood_chip_carve", "bad_args", name="spindle", elements=[ELEMENTS[6]])
    assert "top face of spindle is not flat" in turned, turned
    board(bridge, "bent", y=0.5, finish=None)
    form = [[0.3 * math.sin(t), 0.5, 0.2 - 0.3 * math.cos(t)] for t in np.linspace(-0.5, 0.5, 20)]
    bridge.ok("wood_bend", name="bent", form=form)
    assert "top face of bent is not flat" in bridge.refuse("wood_chip_carve", "bad_args", name="bent", elements=[ELEMENTS[6]])
    outline = [[0.14 * math.cos(t), 0.09 * math.sin(t)] for t in np.linspace(0.0, 2 * math.pi, 40, endpoint=False)]
    board(bridge, "seat", y=-0.5, finish=None)
    bridge.ok("wood_saw", name="seat", outline=outline)
    bridge.ok("wood_carve", name="seat", shape="dish", depth=0.008)
    assert "top face of seat is not flat" in bridge.refuse("wood_chip_carve", "bad_args", name="seat", elements=[{"kind": "chip", "corners": FREE_CHIP}])


def test_elements_past_the_outline_are_refused(bridge):
    bridge.ok("new_scene")
    board(bridge, "b")
    long = dict(ELEMENTS[0], start=[-0.16, 0.085])
    message = bridge.refuse("wood_chip_carve", "bad_args", name="b", elements=[ELEMENTS[6], long])
    assert "elements[1] (border) runs past the outline of the top face of b" in message, message
    edge = bridge.refuse("wood_chip_carve", "bad_args", name="b", elements=[{"kind": "chip", "corners": [[0.0, 0.09], [0.01, 0.0995], [-0.01, 0.0995]]}])
    assert "elements[0] (chip) runs past" in edge, edge
    board(bridge, "round", y=0.4, finish=None)
    bridge.ok("wood_saw", name="round", outline=[[0.09 * math.cos(t), 0.09 * math.sin(t)] for t in np.linspace(0.0, 2 * math.pi, 48, endpoint=False)])
    corner = bridge.refuse("wood_chip_carve", "bad_args", name="round", elements=[{"kind": "rosette", "centre": [0.07, 0.06], "radius": 0.015, "points": 8}])
    assert "elements[0] (rosette) runs past" in corner, corner
    assert bridge.call("wood_chip_carve", name="round", elements=[{"kind": "rosette", "centre": [0.0, 0.0], "radius": 0.03, "points": 8}])["ok"]


def test_limits_and_missing_fields_are_refused(bridge):
    bridge.ok("new_scene")
    board(bridge, "b")
    rosette = {"kind": "rosette", "centre": [0.0, 0.0], "radius": 0.03}
    assert "wood_chip_points_min" in bridge.refuse("wood_chip_carve", "bad_args", name="b", elements=[dict(rosette, points=2)])
    assert "limit wood_chip_points:" in bridge.refuse("wood_chip_carve", "bad_args", name="b", elements=[dict(rosette, points=49)])
    assert "wood_chip_angle_min" in bridge.refuse("wood_chip_carve", "bad_args", name="b", elements=[rosette], angle=40.0)
    assert "at least 1" in bridge.refuse("wood_chip_carve", "bad_args", name="b", elements=[])
    assert "wood_chip_elements" in bridge.refuse("wood_chip_carve", "bad_args", name="b", elements=[ELEMENTS[6]] * 201)
    assert "args.elements[0].start is required for a border" in bridge.refuse("wood_chip_carve", "bad_args", name="b", elements=[{"kind": "border", "end": [0, 0]}])
    assert "corners lie on one line" in bridge.refuse("wood_chip_carve", "bad_args", name="b", elements=[{"kind": "chip", "corners": [[0, 0], [0.01, 0], [0.02, 0]]}])
    short = {"kind": "border", "start": [0.0, 0.0], "end": [0.005, 0.0]}
    assert "shorter than one pitch" in bridge.refuse("wood_chip_carve", "bad_args", name="b", elements=[short])
    assert "args.elements[0].centre is required for a rosette" in bridge.refuse("wood_chip_carve", "bad_args", name="b", elements=[{"kind": "rosette", "radius": 0.01}])


def test_the_same_seed_cuts_the_same_chips(bridge):
    shapes = []
    for seed in (7, 7, 8):
        bridge.ok("new_scene")
        obj = board(bridge, "b", finish=None)
        bridge.ok("wood_chip_carve", name="b", elements=ELEMENTS, seed=seed)
        shapes.append(np.array([tuple(vertex.co) for vertex in obj.data.vertices]))
    assert shapes[0].shape == shapes[1].shape and np.abs(shapes[0] - shapes[1]).max() <= 1e-9
    assert shapes[0].shape == shapes[2].shape and np.abs(shapes[0] - shapes[2]).max() > 1e-5


def rosette_area(chosen):
    return sum(face["area"] for face in chosen if any(near(face, element["centre"], element["radius"] + 1e-3) for element in ELEMENTS[3:6]))


def socket_points(name):
    co = points(name)
    return co[(np.abs(co[:, 0]) < 0.012) & (co[:, 1] > -0.1) & (co[:, 1] < -0.04) & (co[:, 2] < 0.022)]


def test_joints_and_chips_keep_each_other(bridge):
    bridge.ok("new_scene")
    board(bridge, "b")
    carve(bridge, "b", ELEMENTS[3:6])
    chosen, co = walls("b")
    apexes = co[list(by_apex([face for face in chosen if not near(face, *SWIRL)], co))]
    bridge.ok("wood_stock", name="rail", species="beech", cut="riven", start=[0.0, -0.3, 0.0125], end=[0.0, -0.1, 0.0125], width=0.02, thickness=0.02, seed=2)
    bridge.ok("wood_joint", kind="round", host="b", member="rail", depth=0.05, diameter=0.012, fit=True)
    after = points("b")
    assert all(np.linalg.norm(after - apex, axis=1).min() < 1e-7 for apex in apexes)
    assert abs(rosette_area(walls("b")[0]) - rosette_area(chosen)) < 1e-9
    assert len(socket_points("b")) > 8
    bridge.ok("new_scene")
    board(bridge, "c")
    bridge.ok("wood_stock", name="rail", species="beech", cut="riven", start=[0.0, -0.3, 0.0125], end=[0.0, -0.1, 0.0125], width=0.02, thickness=0.02, seed=2)
    bridge.ok("wood_joint", kind="round", host="c", member="rail", depth=0.05, diameter=0.012, fit=True)
    socket, joints = socket_points("c"), bpy.data.objects["c"]["wood_joints"]
    carve(bridge, "c", ELEMENTS[3:6])
    kept = points("c")
    assert len(socket) > 8 and all(np.linalg.norm(kept - point, axis=1).min() < 1e-9 for point in socket)
    assert bpy.data.objects["c"]["wood_joints"] == joints and "rail" in joints


SMALL = [[0.016, -0.004], [0.024, -0.004], [0.02, 0.004]]
REVERSED = {"top": ((0, 0, 0.025), (-1, 0, 0), (0, -1, 0), (0, 0, -1)), "bottom": ((0, 0, 0.0), (-1, 0, 0), (0, -1, 0), (0, 0, 1)),
            "front": ((0, -0.1, 0.0125), (-1, 0, 0), (0, 0, 1), (0, 1, 0)), "back": ((0, 0.1, 0.0125), (-1, 0, 0), (0, 0, 1), (0, -1, 0)),
            "start": ((0.15, 0, 0.0125), (0, -1, 0), (0, 0, 1), (-1, 0, 0)), "end": ((-0.15, 0, 0.0125), (0, -1, 0), (0, 0, 1), (1, 0, 0))}


def test_every_face_of_the_part_takes_chips_in_its_own_coordinates(bridge):
    bridge.ok("new_scene")
    bridge.ok("wood_stock", name="b", start=[0.15, 0.0, 0.0125], end=[-0.15, 0.0, 0.0125], seed=1, species="beech", cut="flat_sawn", width=0.2, thickness=0.025,
              up=[0, 0, 1])
    a, b, c = (np.array(corner) for corner in SMALL)
    sides = [np.linalg.norm(b - c), np.linalg.norm(c - a), np.linalg.norm(a - b)]
    centre = (sides[0] * a + sides[1] * b + sides[2] * c) / sum(sides)
    for face, (origin, u, v, inward) in REVERSED.items():
        before = points("b")
        report = bridge.ok("wood_chip_carve", name="b", face=face, elements=[{"kind": "chip", "corners": SMALL}], hand=0.0)
        after = points("b")
        made = np.array([point for point in after if np.linalg.norm(before - point, axis=1).min() > 1e-9])
        assert len(made) == 4, (face, len(made))
        apex = made[np.argmax(made @ np.array(inward, dtype=float))]
        relative = apex - np.array(origin)
        assert abs(relative @ np.array(u) - centre[0]) < 1e-4 and abs(relative @ np.array(v) - centre[1]) < 1e-4, (face, relative)
        rim = np.array([point for point in made if point is not apex and np.abs(point - apex).max() > 0.0])
        normal = np.cross(rim[1] - rim[0], rim[2] - rim[0])
        depth = abs((apex - rim[0]) @ normal) / np.linalg.norm(normal)
        assert abs(depth - report["carving"]["elements"][0]["deepest"]) < 1e-5 and report["carving"]["face"] == face, (face, depth)


def test_the_hand_strays_within_the_knife_limits(bridge):
    bridge.ok("new_scene")
    board(bridge, "b", finish=None)
    fine = {"kind": "border", "motif": "stars", "start": [-0.1, 0.0], "end": [0.1, 0.0], "width": 0.006, "pitch": 0.006}
    steep = bridge.ok("wood_chip_carve", name="b", elements=[fine], angle=80.0, hand=5.0)["carving"]["elements"][0]
    assert steep["angles"][1] == 80.0 and 75.0 <= steep["angles"][0] < 79.0 and steep["angle"] < 80.0, steep
    flat = bridge.ok("wood_chip_carve", name="b", elements=[dict(fine, start=[-0.1, 0.03], end=[0.1, 0.03])], angle=45.0, hand=5.0)["carving"]["elements"][0]
    assert flat["angles"][0] == 45.0 and 46.0 < flat["angles"][1] <= 50.0, flat
    plain = bridge.ok("wood_chip_carve", name="b", elements=[{"kind": "chip", "corners": [[x, y - 0.04] for x, y in SMALL]}])["carving"]["elements"][0]
    assert plain["angle"] != KNIFE and abs(plain["angle"] - KNIFE) <= 1.5, plain


def test_a_chip_over_a_socket_mouth_in_the_face_is_refused(bridge):
    bridge.ok("new_scene")
    board(bridge, "b")
    bridge.ok("wood_stock", name="leg", species="beech", cut="riven", start=[0.05, 0.04, -0.3], end=[0.05, 0.04, 0.03], width=0.03, thickness=0.03, seed=3)
    bridge.ok("wood_joint", kind="round", host="b", member="leg", through=True, diameter=0.016)
    over = [{"kind": "chip", "corners": [[0.045, 0.035], [0.06, 0.04], [0.045, 0.05]]}]
    message = bridge.refuse("wood_chip_carve", "bad_args", name="b", elements=over)
    assert "elements[0] (chip) reaches a socket, mortise or tenon cut into the top face of b" in message, message
    inside = [{"kind": "chip", "corners": [[0.048, 0.038], [0.052, 0.04], [0.048, 0.042]]}]
    assert "reaches a socket" in bridge.refuse("wood_chip_carve", "bad_args", name="b", elements=inside)
    assert bridge.call("wood_chip_carve", name="b", elements=[{"kind": "chip", "corners": SMALL}])["ok"]


run(globals())
