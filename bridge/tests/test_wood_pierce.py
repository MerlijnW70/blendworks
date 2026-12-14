import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy
import numpy

from harness import run
from pierce_helpers import THICK, attribute, outline_distance, face_normals, face_points, opening_area, panel, section_area, see_through
from blendworks_bridge.packs.products.tracery.curves import CHORD_ERROR, at, loop_area, offset_loop, polygon
from blendworks_bridge.packs.products.tracery.patterns import foiled, tracery
from blendworks_bridge.packs.products.wood_grain import grain_coordinates

PATTERNS = ("trefoil", "quatrefoil", "cinquefoil", "wheel", "rose")
EDGES = ("square", "chamfer", "moulded")


def ring(pattern, radius=0.13, foils=8, cusp=0.0015, bar=None, centre=(0.0, 0.0)):
    opening = {"kind": "tracery", "centre": list(centre), "radius": radius, "pattern": pattern, "foils": foils, "cusp": cusp}
    if bar is not None:
        opening["bar"] = bar
    return opening


def square(x, y, half):
    return {"kind": "outline", "points": [[x - half, y - half], [x + half, y - half], [x + half, y + half], [x - half, y + half]]}


def test_foils_are_struck_from_circles_on_the_half_radius(bridge):
    for count in (3, 4, 5):
        loop = foiled([0.01, -0.02], 0.1, count, 0.0, math.pi / 2.0)
        arcs = [piece for piece in loop if piece["kind"] == "arc"]
        assert len(arcs) == count
        for piece in arcs:
            assert abs(piece["radius"] - 0.05) < 1e-12
            assert abs(numpy.linalg.norm(piece["centre"] - [0.01, -0.02]) - 0.05) < 1e-12
            cusp = numpy.linalg.norm(at(piece, 0.0) - [0.01, -0.02])
            assert abs(cusp - 0.1 * math.cos(math.pi / count)) < 1e-9, cusp
        points = polygon(loop)
        assert -CHORD_ERROR <= numpy.linalg.norm(points - [0.01, -0.02], axis=1).max() - 0.1 <= 1e-12
        shoelace = 0.5 * numpy.sum(points[:, 0] * numpy.roll(points[:, 1], -1) - numpy.roll(points[:, 0], -1) * points[:, 1])
        assert loop_area(loop) > 0.0 and abs(shoelace - loop_area(loop)) / loop_area(loop) < 0.002, (shoelace, loop_area(loop))
    rounded = foiled([0.0, 0.0], 0.1, 4, 0.002, 0.0)
    tips = [piece for piece in rounded if piece["kind"] == "arc" and piece["sweep"] < 0.0]
    assert len(tips) == 4 and all(abs(piece["radius"] - 0.002) < 1e-12 for piece in tips)


def test_arcs_are_sampled_within_a_tenth_of_a_millimetre(bridge):
    worst = 0.0
    for pattern in PATTERNS:
        for _, loop in tracery({"pattern": pattern, "foils": 6, "centre": [0.0, 0.0], "radius": 0.2, "bar": 0.012, "cusp": 0.0015}):
            points = polygon(loop)
            following = numpy.roll(points, -1, axis=0)
            for piece in loop:
                if piece["kind"] != "arc":
                    continue
                on = numpy.abs(numpy.linalg.norm(points - piece["centre"], axis=1) - piece["radius"]) < 1e-9
                pairs = on & numpy.roll(on, -1)
                if pairs.any():
                    middles = (points[pairs] + following[pairs]) / 2.0
                    worst = max(worst, float(numpy.max(piece["radius"] - numpy.linalg.norm(middles - piece["centre"], axis=1))))
    assert 0.5 * CHORD_ERROR < worst <= CHORD_ERROR + 1e-12, worst


def test_wheel_mouchettes_turn_one_way_with_a_bar_between_their_flanks(bridge):
    lights = tracery({"pattern": "wheel", "foils": 8, "centre": [0.0, 0.0], "radius": 0.13, "bar": 0.008, "cusp": 0.0015})
    assert [name for name, _ in lights][:2] == ["centre", "mouchette 0"] and len(lights) == 9
    mouchettes = [loop for name, loop in lights if name.startswith("mouchette")]
    turn = math.tau / 8.0
    rotation = numpy.array([[math.cos(turn), -math.sin(turn)], [math.sin(turn), math.cos(turn)]])
    for first, second in zip(mouchettes, mouchettes[1:]):
        assert abs(loop_area(first) - loop_area(second)) < 1e-12
        assert numpy.abs(polygon(first) @ rotation.T - polygon(second)).max() < 1e-9
    for k, loop in enumerate(mouchettes):
        arcs = sorted(loop, key=lambda piece: piece["radius"])
        head, inside, outside = arcs[0], arcs[1], arcs[2]
        assert abs(numpy.linalg.norm(head["centre"]) + head["radius"] - 0.122) < 1e-9
        follower = mouchettes[(k + 1) % 8]
        concave = [piece for piece in follower if piece["sweep"] < 0.0][0]
        assert numpy.linalg.norm(concave["centre"] - inside["centre"]) < 1e-9 and abs(concave["radius"] - inside["radius"] - 0.008) < 1e-9
        assert outside["sweep"] < 0.0 < inside["sweep"] and head["sweep"] > 0.0
        span = polygon(loop)
        reach = numpy.linalg.norm(span, axis=1)
        tail, tip = span[numpy.argmin(reach)], span[numpy.argmax(reach)]
        assert numpy.cross(tail, tip) > 0.0
    centre = polygon(lights[0][1])
    assert numpy.linalg.norm(centre, axis=1).max() < min(numpy.linalg.norm(polygon(loop), axis=1).min() for loop in mouchettes) - 0.008 + 1e-6


def test_rose_lights_have_trefoil_heads_and_mouchettes_in_the_spandrels(bridge):
    lights = dict(tracery({"pattern": "rose", "foils": 6, "centre": [0.0, 0.0], "radius": 0.13, "bar": 0.008, "cusp": 0.0}))
    assert sorted(lights) == sorted(["centre"] + [f"light {k}" for k in range(6)] + [f"spandrel {k}" for k in range(6)])
    light = lights["light 0"]
    foils = [piece for piece in light if piece["kind"] == "arc" and piece["sweep"] > 0.0]
    width = max(piece["radius"] for piece in foils) * 2.0
    assert sum(abs(piece["radius"] - width / 4.0) < 1e-12 for piece in foils) == 3
    assert sum(piece["kind"] == "line" for piece in light) == 2
    for k in range(6):
        spandrel = lights[f"spandrel {k}"]
        head = max((piece for piece in spandrel if piece["kind"] == "arc" and piece["sweep"] > 0.0), key=lambda piece: abs(piece["sweep"]))
        assert abs(numpy.linalg.norm(head["centre"]) + head["radius"] - 0.122) < 1e-9
    assert all(numpy.linalg.norm(polygon(loop), axis=1).max() <= 0.122 + 1e-9 for loop in lights.values())


def test_offsets_meet_in_sharp_mitres_at_the_cusps(bridge):
    loop = foiled([0.0, 0.0], 0.1, 4, 0.001, 0.0)
    pieces, starts = offset_loop(loop, 0.002)
    assert [piece is None for piece in pieces] == [False, True] * 4
    foils = [piece for piece in pieces if piece is not None]
    assert all(abs(piece["radius"] - 0.052) < 1e-12 for piece in foils)
    mitre = starts[1]
    for piece in (pieces[0], pieces[2]):
        assert abs(numpy.linalg.norm(mitre - piece["centre"]) - 0.052) < 1e-9
    inner, _ = offset_loop(loop, 0.0005)
    assert all(piece is not None for piece in inner) and abs(inner[1]["radius"] - 0.0005) < 1e-12
    notch = [[0, 0], [3, 0], [3, 3], [2, 3], [1.6, 1.5], [1.4, 1.5], [1, 3], [0, 3]]
    lines = [{"kind": "line", "start": numpy.array(a, dtype=float), "end": numpy.array(b, dtype=float)} for a, b in zip(notch, notch[1:] + notch[:1])]
    grown, corners = offset_loop(lines, 0.3)
    assert grown[4] is None and all(piece is not None for k, piece in enumerate(grown) if k != 4)
    direction = numpy.array([-0.4, -1.5]) / math.hypot(0.4, 1.5)
    shifted = numpy.array([1.6, 1.5]) + numpy.array([direction[1], -direction[0]]) * 0.3
    meet = shifted + direction * (1.5 - shifted[0]) / direction[0]
    assert numpy.abs(corners[4] - meet).max() < 1e-12 and numpy.abs(corners[5] - meet).max() < 1e-12, (corners[4], meet)
    outline = [{"kind": "line", "start": numpy.array(a, dtype=float), "end": numpy.array(b, dtype=float)} for a, b in (([0, 0], [1, 0]), ([1, 0], [1, 1]), ([1, 1], [0, 1]), ([0, 1], [0, 0]))]
    grown, corners = offset_loop(outline, 0.1)
    assert numpy.abs(numpy.array(corners) - [[-0.1, -0.1], [1.1, -0.1], [1.1, 1.1], [-0.1, 1.1]]).max() < 1e-12


def test_a_square_cut_has_plumb_walls_and_leaves_the_board_alone(bridge):
    bridge.ok("new_scene")
    board = panel(bridge, "panel")
    twin = panel(bridge, "twin", x=0.5)
    before = face_points(board)
    frame, finish = board["wood_frame"], {key: str(list(value) if hasattr(value, "to_list") else value) for key, value in board.items()}
    result = bridge.ok("wood_pierce", name="panel", openings=[ring("quatrefoil")])
    pierce = result["pierce"]
    assert result["closed"] and pierce["openings"][0]["lights"] == 1 and pierce["openings"][0]["bar"] == round(0.13 * 0.06, 5), pierce["openings"]
    assert board["wood_frame"] == frame and all(str(list(board[key]) if hasattr(board[key], "to_list") else board[key]) == value for key, value in finish.items()), finish
    points, normals = face_points(board), face_normals(board)
    reach = numpy.linalg.norm(points[:, :2], axis=1)
    kept = before[numpy.linalg.norm(before[:, :2], axis=1) > 0.125]
    now = {tuple(numpy.round(point, 9)) for point in points}
    missing = [point for point in kept if tuple(numpy.round(point, 9)) not in now]
    assert not missing, (len(missing), len(kept), missing[:3])
    centres = numpy.array([points[list(polygon.vertices)].mean(axis=0) for polygon in board.data.polygons])
    walls = (numpy.linalg.norm(centres[:, :2], axis=1) < 0.125) & (numpy.abs(normals[:, 2]) < 0.9)
    assert walls.sum() > 50 and numpy.abs(normals[walls, 2]).max() < math.sin(math.radians(0.1)), (walls.sum(), numpy.abs(normals[walls, 2]).max())
    areas = numpy.array([polygon.area for polygon in board.data.polygons])
    assert areas.min() > 1e-12 and reach.max() > 0.15, (areas.min(), reach.max())
    measured = opening_area(board, twin)
    assert abs(measured - pierce["area"]) / pierce["area"] < 0.01, (measured, pierce["area"])
    grain, fibre = attribute("panel", "grain"), attribute("panel", "fibre")
    expected, _ = grain_coordinates(numpy.array([tuple(vertex.co) for vertex in board.data.vertices]), json.loads(frame))
    assert numpy.abs(grain - expected).max() < 1e-5 and numpy.all(numpy.abs(fibre[:, 0]) > 0.999), numpy.abs(grain - expected).max()
    assert len(board.data.vertices) > len(before), (len(board.data.vertices), len(before))


def test_chamfers_and_hollows_widen_the_opening_at_the_face(bridge):
    for edge, front, back in (("chamfer", 0.002, 0.002), ("moulded", 0.002, 0.0)):
        bridge.ok("new_scene")
        board = panel(bridge, "panel")
        twin = panel(bridge, "twin", x=0.5)
        result = bridge.ok("wood_pierce", name="panel", openings=[ring("quatrefoil", cusp=0.001)], edge=edge, size=0.002)
        assert result["pierce"]["edge"]["kind"] == edge and result["pierce"]["edge"]["size"] == 0.002 and result["pierce"]["edge"]["source"]
        assert abs(opening_area(board, twin) - result["pierce"]["area"]) / result["pierce"]["area"] < 0.01
        loop = foiled([0.0, 0.0], 0.13 - 0.0078, 4, 0.001, math.pi / 2.0)
        wall = polygon(loop)
        points, normals = face_points(board), face_normals(board)
        for sign, size in ((1.0, front), (-1.0, back)):
            flat = set()
            for polygon_, normal in zip(board.data.polygons, normals):
                if normal[2] * sign > 0.999:
                    flat.update(polygon_.vertices)
            rim = points[sorted(flat)]
            rim = rim[numpy.linalg.norm(rim[:, :2], axis=1) < 0.125]
            assert len(rim) > 40, (edge, sign, len(rim))
            distance = outline_distance(rim[:, :2], wall)
            assert abs(numpy.median(distance) - size) < 0.0001, (edge, sign, numpy.median(distance))
            assert numpy.mean(numpy.abs(distance - size) < 0.00015) > 0.9, (edge, sign)
        if edge == "moulded":
            ledge = [point for point in points if abs(outline_distance(point[None, :2], wall)[0] - 0.002) < 0.00005 and 0.0003 < points[:, 2].max() - point[2] < 0.0007]
            assert len(ledge) > 20, len(ledge)
        mitre = offset_loop(loop, 0.002)[1][1]
        top = points[[k for polygon_, normal in zip(board.data.polygons, normals) if normal[2] > 0.999 for k in polygon_.vertices]]
        assert numpy.linalg.norm(top[:, :2] - mitre, axis=1).min() < 0.0002, edge


def test_layouts_that_leave_too_little_wood_are_refused_by_name(bridge):
    bridge.ok("new_scene")
    panel(bridge, "panel")
    message = bridge.refuse("wood_pierce", "bad_args", name="panel", openings=[square(0.0, 0.0, 0.02), square(0.01, 0.0, 0.02)])
    assert "opening 0 and opening 1 overlap" in message, message
    message = bridge.refuse("wood_pierce", "bad_args", name="panel", openings=[square(-0.03, 0.0, 0.02), square(0.012, 0.0, 0.02)])
    assert "opening 0 and opening 1 leave 2.0 mm" in message and "3.0 mm bar" in message, message
    message = bridge.refuse("wood_pierce", "bad_args", name="panel", openings=[square(-0.025, 0.0, 0.02), square(0.025, 0.0, 0.02)], edge="chamfer", size=0.008)
    assert "chamfer" in message and "opening 0 and opening 1" in message, message
    message = bridge.refuse("wood_pierce", "bad_args", name="panel", openings=[square(0.0, 0.14, 0.02)])
    assert "opening 0 crosses the board's outline" in message
    message = bridge.refuse("wood_pierce", "bad_args", name="panel", openings=[ring("quatrefoil", radius=0.152)])
    assert "the board's edge" in message and "bar" in message, message
    message = bridge.refuse("wood_pierce", "bad_args", name="panel", openings=[{"kind": "outline", "points": [[0, 0], [0.05, 0.05], [0.05, 0], [0, 0.05]]}])
    assert "crosses itself" in message
    assert "needs points" in bridge.refuse("wood_pierce", "bad_args", name="panel", openings=[{"kind": "outline"}])
    assert "needs centre, radius" in bridge.refuse("wood_pierce", "bad_args", name="panel", openings=[{"kind": "tracery", "pattern": "rose"}])
    assert "thick" in bridge.refuse("wood_pierce", "bad_args", name="panel", openings=[square(0.0, 0.0, 0.02)], edge="moulded", size=0.018)
    bridge.ok("wood_saw", name="panel", outline=[[-0.15, -0.15], [0.15, -0.15], [0.15, 0.0], [-0.15, 0.0]])
    message = bridge.refuse("wood_pierce", "bad_args", name="panel", openings=[square(0.0, 0.06, 0.02)])
    assert "crosses the board's outline" in message
    bridge.ok("wood_pierce", name="panel", openings=[square(0.0, -0.07, 0.02)])
    message = bridge.refuse("wood_pierce", "bad_args", name="panel", openings=[square(0.0, -0.07, 0.01)])
    assert "an existing opening 0" in message
    message = bridge.refuse("wood_pierce", "bad_args", name="panel", openings=[square(0.042, -0.07, 0.02)])
    assert "opening 0 and an existing opening 0 leave 2.0 mm" in message, message
    assert "leaves no room" in bridge.refuse("wood_pierce", "bad_args", name="panel", openings=[ring("trefoil", radius=0.005, centre=(0.0, -0.12), bar=0.003)])
    assert "opening 0: 12 lights leave no room for the mouchettes" in bridge.refuse("wood_pierce", "bad_args", name="panel", openings=[ring("rose", radius=0.02, foils=12, centre=(0.0, -0.12))])


def test_limits_and_parts_that_cannot_be_pierced_are_refused(bridge):
    bridge.ok("new_scene")
    panel(bridge, "panel")
    for opening, limit in ((ring("wheel", foils=2), "wood_tracery_foils_min"), (ring("rose", foils=13), "wood_tracery_foils"), (ring("rose", bar=0.002), "wood_pierce_bar_min")):
        assert limit in bridge.refuse("wood_pierce", "bad_args", name="panel", openings=[opening])
    assert "wood_pierce_openings" in bridge.refuse("wood_pierce", "bad_args", name="panel", openings=[square(0.0, 0.0, 0.001)] * 201)
    assert "openings" in bridge.refuse("wood_pierce", "bad_args", name="panel", openings=[])
    bridge.ok("wood_stock", name="leg", species="ash", cut="riven", start=[0, 1, 0], end=[0, 1, 0.4], width=0.04, thickness=0.04, seed=1)
    bridge.ok("wood_turn", name="leg", profile="cylinder")
    assert "turned" in bridge.refuse("wood_pierce", "bad_args", name="leg", openings=[square(0.0, 0.0, 0.005)])
    bridge.ok("wood_stock", name="slab", species="elm", cut="slab", start=[-0.3, 2, 0], end=[0.3, 2, 0], width=0.3, thickness=0.04, seed=1)
    assert "slab" in bridge.refuse("wood_pierce", "bad_args", name="slab", openings=[square(0.0, 0.0, 0.01)])
    bridge.ok("wood_stock", name="hoop", species="ash", cut="riven", start=[-0.65, 3, 0], end=[0.65, 3, 0], width=0.1, thickness=0.01, seed=3)
    bridge.ok("wood_bend", name="hoop", form=[[0.4 * math.cos(a), 3.0, 0.4 * math.sin(a)] for a in numpy.linspace(0.0, math.pi, 30)])
    assert "bent" in bridge.refuse("wood_pierce", "bad_args", name="hoop", openings=[square(0.0, 0.0, 0.01)])


def test_short_grain_bars_across_the_fibres_are_fragile(bridge):
    bridge.ok("new_scene")
    panel(bridge, "panel")
    result = bridge.ok("wood_pierce", name="panel", openings=[square(-0.035, -0.07, 0.03), square(0.035, -0.07, 0.03), square(-0.07, 0.03, 0.03), square(-0.07, 0.102, 0.03)])
    fragile = result["pierce"]["fragile"]
    pairs = [entry["between"] for entry in fragile]
    assert ["opening 0", "opening 1"] in pairs and ["opening 2", "opening 3"] not in pairs, pairs
    narrow = result["pierce"]["narrowest_bar"]
    assert narrow["between"] == ["opening 0", "opening 1"] and abs(narrow["width"] - 0.01) < 1e-6 and narrow["across_grain"]
    assert "Pye" in result["pierce"]["source"]["short_grain"] and "Bond" not in result["pierce"]["source"]["short_grain"]
    assert all(entry["width"] < 3.0 * THICK for entry in fragile)


def test_sockets_are_kept_clear_and_the_part_stays_a_wood_part(bridge):
    bridge.ok("new_scene")
    bridge.ok("wood_stock", name="top", species="oak", cut="flat_sawn", start=[-0.15, 0, 0.4], end=[0.15, 0, 0.4], width=0.3, thickness=0.02, up=[0, 0, 1], seed=2)
    bridge.ok("wood_stock", name="post", species="beech", cut="riven", start=[0.08, 0.08, 0.0], end=[0.08, 0.08, 0.41], width=0.03, thickness=0.03, seed=2)
    bridge.ok("wood_turn", name="post", profile="cylinder", diameter=0.025)
    bridge.ok("wood_joint", kind="round", host="top", member="post", end="end", through=True)
    message = bridge.refuse("wood_pierce", "bad_args", name="top", openings=[square(0.08, 0.05, 0.015)])
    assert "reaches the round joint with post" in message, message
    message = bridge.refuse("wood_pierce", "bad_args", name="top", openings=[square(0.08, 0.08, 0.04)])
    assert "reaches the round joint with post" in message, message
    joints = bpy.data.objects["top"]["wood_joints"]
    result = bridge.ok("wood_pierce", name="top", openings=[ring("quatrefoil", radius=0.06, centre=(-0.06, -0.05))], edge="chamfer")
    assert bpy.data.objects["top"]["wood_joints"] == joints and result["closed"]
    bridge.ok("wood_stock", name="peg", species="beech", cut="riven", start=[-0.08, 0.1, 0.0], end=[-0.08, 0.1, 0.41], width=0.03, thickness=0.03, seed=4)
    bridge.ok("wood_turn", name="peg", profile="cylinder", diameter=0.02)
    bridge.ok("wood_joint", kind="round", host="top", member="peg", end="end", through=True)
    bridge.ok("wood_finish", names=["top", "post", "peg"], finish="oil")
    bridge.ok("wood_pierce", name="top", openings=[square(0.07, -0.09, 0.01)])
    top = bpy.data.objects["top"]
    assert len(top.data.materials) == 1 and top.data.materials[0].name.startswith("timber_oak") and {polygon.material_index for polygon in top.data.polygons} == {0}
    bridge.ok("wood_assemble", name="table", names=["top", "post", "peg"])


def test_age_lays_dust_on_the_upward_walls(bridge):
    bridge.ok("new_scene")
    board = panel(bridge, "panel")
    bridge.ok("wood_pierce", name="panel", openings=[ring("wheel")], edge="square")
    bridge.ok("wood_finish", names=["panel"], finish="oil")
    bridge.ok("wood_age", names=["panel"], years=40, dents=False, only_given=True)
    dust = attribute("panel", "dust")
    points = face_points(board)
    world = numpy.array([tuple((board.matrix_world.to_3x3() @ vertex.normal).normalized()) for vertex in board.data.vertices])
    inside = numpy.linalg.norm(points[:, :2], axis=1) < 0.12
    up, down = inside & (world[:, 2] > 0.5), inside & (world[:, 2] < -0.5)
    assert up.sum() > 10 and down.sum() > 10, (up.sum(), down.sum())
    assert dust[up].mean() > 1.25 * dust[down].mean(), (dust[up].mean(), dust[down].mean())


def test_the_same_call_gives_the_same_mesh(bridge):
    meshes = []
    for _ in range(2):
        bridge.ok("new_scene")
        board = panel(bridge, "panel")
        bridge.ok("wood_pierce", name="panel", openings=[ring("rose", foils=7), square(0.138, 0.0, 0.004)], edge="moulded")
        meshes.append(numpy.array([tuple(vertex.co) for vertex in board.data.vertices]))
    assert meshes[0].shape == meshes[1].shape and numpy.abs(meshes[0] - meshes[1]).max() <= 1e-9


def test_every_pattern_and_edge_lets_the_backdrop_through(bridge):
    bridge.ok("new_scene")
    names, areas, twins = [], {}, {}
    for row, edge in enumerate(EDGES):
        for column, pattern in enumerate(PATTERNS):
            name = f"{pattern}_{edge}"
            board = panel(bridge, name, x=(column - 2) * 0.36, z=0.2 + (2 - row) * 0.36, seed=row * 5 + column)
            twin = panel(bridge, f"twin_{name}", x=(column - 2) * 0.36, z=-2.0 - row * 0.4, seed=row * 5 + column)
            result = bridge.ok("wood_pierce", name=name, openings=[ring(pattern)], edge=edge)
            pierce = result["pierce"]
            assert pierce["source"]["bar"] and "Bond" in pierce["openings"][0]["source"] and pierce["edge"]["source"]
            measured = opening_area(board, twin)
            assert abs(measured - pierce["area"]) / pierce["area"] < 0.01, (name, measured, pierce["area"])
            areas[name] = pierce["area"]
            names.append(name)
            twins[name] = twin
    for twin in twins.values():
        bpy.data.objects.remove(twin, do_unlink=True)
    bridge.ok("wood_finish", names=names, finish="oil")
    bpy.context.scene.render.resolution_x, bpy.context.scene.render.resolution_y, bpy.context.scene.render.resolution_percentage = 1500, 900, 100
    bridge.ok("photo_studio", names=names, view="front", elevation=0.0, fill=0.9, backdrop="light_grey", lens=400)
    camera = bpy.data.objects["studio_camera"]
    result = bridge.ok("render_final", path="tracery.png", camera="studio_camera", width=1500, height=900, samples=4, denoise=False, preview=False, passes=["object_id"],
                       checks="report", time_limit=120)
    assert os.path.isfile(os.path.join(bridge.workspace, "tracery.png"))
    seen = see_through(bridge, result, camera, names, (1500, 900))
    for name in names:
        assert abs(seen[name] - areas[name]) / areas[name] < 0.05, (name, seen[name], areas[name])


run(globals())
