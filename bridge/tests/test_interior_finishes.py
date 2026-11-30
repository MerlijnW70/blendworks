"""Floor, wall and trim finishes: staggered planks with no lined-up joints, parquet and tiles covering the room,
skirting along every wall that stops at doorways, wall finishes that age, and wear driven by use."""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy

from harness import run

from blendworks_bridge.packs.interiors import floor_patterns, room_plan

PLANS = [{"name": "Living", "plan": [[0.0, 0.0], [5.0, 0.0], [5.0, 4.0], [0.0, 4.0]]},
         {"name": "Hall", "plan": [[5.0, 0.0], [7.0, 0.0], [7.0, 4.0], [5.0, 4.0]]}]
OPENINGS = [{"name": "w", "at": [2.5, 0.0]}, {"name": "d", "kind": "door", "at": [5.0, 2.0]}]
CLEAR = (5.0 - 0.15 - 0.05) * (4.0 - 0.3)


def shell(bridge, age=0.35):
    bridge.ok("room", rooms=PLANS, openings=OPENINGS, age=age)
    return "House_walls"


def test_planks_are_staggered_and_not_aligned(bridge):
    rows = floor_patterns.plank_rows((0.0, 0.0, 5.0, 4.0), 0.18, (1.08, 1.8), 0.3, 7)
    assert len(rows) >= 20
    for before, after in zip(rows, rows[1:]):
        for joint in after["joints"]:
            assert all(abs(joint - other) >= 0.3 for other in before["joints"]), (after["row"], joint, before["joints"])
    for first, third in zip(rows, rows[2:]):
        assert all(abs(a - b) >= 0.3 for a in first["joints"] for b in third["joints"])
    walls = shell(bridge)
    result = bridge.ok("floor_finish", walls=walls, room="Living", pattern="planks")
    assert result["rows"] >= 20 and result["elements"] > result["rows"]
    assert CLEAR * 0.97 < result["covered_area"] < CLEAR, result["covered_area"]


def test_parquet_and_tiles_cover_the_room_without_overlap(bridge):
    outline = [(0.0, 0.0), (2.4, 0.0), (2.4, 2.3), (0.0, 2.3)]
    for pattern, params in (("herringbone", {"width": 0.07, "length": 0.42}), ("chevron", {"width": 0.09, "length": 0.5}),
                            ("tiles", {"size": 0.3, "offset": 0.5})):
        laid = floor_patterns.lay(outline, pattern, dict(params, angle=15.0, joint=0.0, stagger=0.3, seed=0, start=[0.0, 0.0]))
        area = sum(room_plan.signed_area(element["polygon"]) for element in laid)
        assert abs(area - 2.4 * 2.3) < 1e-4, (pattern, area)
    walls = shell(bridge)
    result = bridge.ok("floor_finish", walls=walls, room="Hall", pattern="tiles", material="slate")
    assert result["joint"] >= 0.003 and result["covered_area"] < (2.0 - 0.2) * 3.7


def test_skirting_follows_every_wall_segment_and_stops_at_doorways(bridge):
    walls = shell(bridge)
    bridge.ok("door", walls=walls, opening="d")
    result = bridge.ok("trim", walls=walls, room="Living")
    skirting = bpy.data.objects[result["skirting"]["name"]]
    assert min(v.co.z for v in skirting.data.vertices) < 0.001 and max(v.co.z for v in skirting.data.vertices) > 0.1
    runs = [[tuple(point) for point in path] for path in result["skirting"]["paths"]]
    clear = [(0.15, 0.15), (4.95, 0.15), (4.95, 3.85), (0.15, 3.85)]
    for a, b in room_plan.wall_segments(clear):
        for step in range(1, 40):
            point = (a[0] + (b[0] - a[0]) * step / 40.0, a[1] + (b[1] - a[1]) * step / 40.0)
            in_doorway = abs(point[0] - 4.95) < 1e-6 and abs(point[1] - 2.0) < 0.885 / 2.0 + 0.07
            near = min(room_plan.distance_to_outline(point, run + run[::-1][1:-1]) if len(run) > 2 else room_plan.distance_to_outline(point, run) for run in runs)
            assert (near < 1e-6) != in_doorway, (point, near, in_doorway)
    perimeter = sum(math.dist(a, b) for a, b in room_plan.wall_segments(clear))
    assert abs(result["skirting"]["length"] - (perimeter - 0.885 - 0.14)) < 0.05, result["skirting"]


def test_walls_age_with_cracks_ghosts_and_grime(bridge):
    walls = shell(bridge, age=0.0)
    new = bridge.ok("wall_finish", walls=walls, room="Living", kind="paint")
    new_nodes = len(bpy.data.materials["Living_wall"].node_tree.nodes)
    old = bridge.ok("wall_finish", walls=walls, room="Living", kind="paint", age=0.95)
    old_nodes = len(bpy.data.materials["Living_wall"].node_tree.nodes)
    assert new["cracks"] == 0 and old["cracks"] > 0, (new, old)
    assert old["door_zones"] == 1 and old_nodes > new_nodes
    paper = bridge.ok("wall_finish", walls=walls, room="Hall", kind="wallpaper", pattern="diamonds")
    assert paper["material"] == "Hall_wall"
    tiles = bridge.ok("wall_finish", walls=walls, room="Hall", kind="tiles", tile_height=1.2)
    assert tiles["tile_count"] > 50
    top = max(v.co.z for v in bpy.data.objects[tiles["tiles"]].data.vertices)
    assert abs(top - 1.2) < 0.01


def test_floor_wear_follows_the_walking_lines(bridge):
    walls = shell(bridge)
    bridge.ok("add_primitive", type="cube", name="Table", size=1.0, location=[2.0, 2.0, 0.4])
    result = bridge.ok("floor_finish", walls=walls, room="Living", furniture=["Table"])
    lines = result["walking_lines"]
    assert any(abs(line[0][0] - (5.0 - 0.05 - 0.5)) < 0.02 and tuple(line[-1]) == (2.0, 2.0) for line in lines), lines
    old = bridge.ok("floor_finish", walls=walls, room="Living", age=0.9)
    assert old["lifted"] > 0 and old["joint"] > result["joint"]
    fresh = bridge.ok("floor_finish", walls=walls, room="Living", age=0.0)
    assert fresh["lifted"] == 0


def test_finishes_refuse_rooms_and_materials_that_do_not_exist(bridge):
    walls = shell(bridge)
    bridge.refuse("floor_finish", "bad_args", walls=walls, room="Attic")
    bridge.refuse("floor_finish", "bad_args", walls=walls, room="Living", pattern="tiles", material="oak")
    bridge.refuse("wall_finish", "bad_args", walls=walls, room="Attic")
    bridge.refuse("wall_finish", "bad_args", walls=walls, room="Living", kind="tiles", tile_height=3.0)
    bridge.refuse("trim", "bad_args", walls=walls, room="Attic")
    bridge.refuse("trim", "bad_args", walls=walls, room="Living", furniture=["Nothing"])


run(globals())
