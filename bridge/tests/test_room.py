"""Rooms from floor plans: closed walls meeting at corners, openings cut through, partitions shared, inside and outside
faces, floors and ceilings apart, and every default dimension inside the range of its cited standard."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy
from mathutils import Vector

from harness import run

from blendworks_bridge.packs.interiors import building_standards
from blendworks_bridge.packs.interiors.commands.room import STANDARD_KEYS

PLANS = [{"name": "Living", "plan": [[0.0, 0.0], [5.0, 0.0], [5.0, 4.0], [0.0, 4.0]]},
         {"name": "Hall", "plan": [[5.0, 0.0], [7.0, 0.0], [7.0, 4.0], [5.0, 4.0]]}]
OPENINGS = [{"name": "w", "at": [2.5, 0.0]}, {"name": "d", "kind": "door", "at": [5.0, 2.0]}]


def house(bridge, **extra):
    return bridge.ok("room", rooms=PLANS, openings=OPENINGS, **extra)


def hits(name, origin, direction, reach=1.5):
    scene = bpy.context.scene
    depsgraph = bpy.context.evaluated_depsgraph_get()
    hit, _, _, _, obj, _ = scene.ray_cast(depsgraph, Vector(origin), Vector(direction), distance=reach)
    return hit and obj is not None and (name is None or obj.name == name)


def test_walls_are_closed_and_openings_go_through(bridge):
    result = house(bridge)
    assert result["manifold"], result
    walls = result["walls"]
    assert not hits(None, (2.5, -1.0, 1.5), (0.0, 1.0, 0.0)), "the window opening is not cut through"
    assert hits(walls, (1.0, -1.0, 1.5), (0.0, 1.0, 0.0)), "the wall beside the window is missing"
    assert hits(walls, (2.5, -1.0, 0.5), (0.0, 1.0, 0.0)), "the wall under the window sill is missing"
    assert not hits(None, (4.0, 2.0, 1.0), (1.0, 0.0, 0.0)), "the doorway in the partition is not cut through"
    assert hits(walls, (4.0, 2.0, 2.3), (1.0, 0.0, 0.0)), "the wall above the door is missing"


def test_corners_meet_and_partitions_are_shared(bridge):
    result = house(bridge)
    living = result["rooms"]["Living"]
    kinds = [wall["kind"] for wall in living["walls"]]
    assert kinds.count("partition") == 1 and kinds.count("outside") == 3, kinds
    assert abs(living["clear_area"] - (5.0 - 0.15 - 0.05) * (4.0 - 0.3)) < 1e-6, living
    walls = result["walls"]
    for corner in ((-0.14, -0.14), (7.14, 4.14), (5.0, -0.14)):
        assert hits(walls, (corner[0], corner[1], 5.0), (0.0, 0.0, -1.0), 3.0), f"no wall at the corner {corner}"
    assert not hits(walls, (-0.16, -0.16, 5.0), (0.0, 0.0, -1.0), 3.0)


def test_inside_and_outside_faces_take_their_own_materials(bridge):
    result = house(bridge)
    obj = bpy.data.objects[result["walls"]]
    names = [slot.material.name for slot in obj.material_slots]
    assert names == ["Living_wall", "Hall_wall", "House_facade"], names
    used = {}
    for polygon in obj.data.polygons:
        if abs(polygon.normal.z) < 0.1:
            used.setdefault(names[polygon.material_index], []).append(polygon)
    living_faces = [p for p in used["Living_wall"] if 0.1 < p.center.x < 4.9 and 0.1 < p.center.y < 3.9]
    assert living_faces, "no inner face of the living room"
    outside = [p for p in used["House_facade"] if p.center.y < -0.14]
    assert outside and all(p.normal.y < -0.9 for p in outside if abs(p.normal.y) > 0.5)


def test_floor_and_ceiling_are_separate_objects(bridge):
    result = house(bridge)
    for name, room in result["rooms"].items():
        floor, ceiling = bpy.data.objects[room["floor"]], bpy.data.objects[room["ceiling"]]
        assert floor is not ceiling and floor.data is not ceiling.data
        assert max(v.co.z for v in floor.data.vertices) <= 1e-6
        assert min(v.co.z for v in ceiling.data.vertices) >= building_standards.value("ceiling_height") - 1e-6


def test_default_dimensions_lie_in_the_cited_ranges(bridge):
    for key, entry in building_standards.STANDARDS.items():
        assert entry.low <= entry.default <= entry.high, key
        assert entry.source, key
    result = house(bridge)
    window, door = result["openings"]["w"], result["openings"]["d"]
    assert building_standards.within("window_sill", window["sill"]) and building_standards.within("window_width", window["width"])
    assert building_standards.within("door_width", door["width"]) and building_standards.within("door_height", door["height"])
    for key in STANDARD_KEYS:
        assert key in result["standards"] and result["standards"][key]["source"]


def test_openings_that_do_not_fit_are_refused(bridge):
    bridge.refuse("room", "bad_args", rooms=PLANS, openings=[{"name": "w", "at": [2.5, 0.0], "width": 6.0}])
    bridge.refuse("room", "bad_args", rooms=PLANS, openings=[{"name": "w", "at": [2.5, 2.0]}])
    bridge.refuse("room", "bad_args", rooms=PLANS, openings=[{"name": "w", "at": [2.5, 0.0], "sill": 2.0}])
    bridge.refuse("room", "bad_args", rooms=[{"name": "A", "plan": [[0.0, 0.0], [1.0, 0.0], [2.0, 0.0]]}])


run(globals())
