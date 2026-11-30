"""The surroundings of a house are laid out on the side its windows face: the house across the street stands there,
facing back with windows and a roof, and a house without an outside window is refused."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy

from harness import run

from blendworks_bridge.packs.interiors import interior_exterior

PLAN = [{"name": "Den", "plan": [[0.0, 0.0], [4.0, 0.0], [4.0, 3.0], [0.0, 3.0]]}]


def test_the_layout_faces_the_windows(bridge):
    record = {"openings": {"w": {"kind": "window", "exterior": True, "inward": [-1.0, 0.0]}},
              "rooms": {"Den": {"plan": [[0.0, 0.0], [4.0, 0.0], [4.0, 3.0], [0.0, 3.0]]}}}
    direction, corners = interior_exterior.outlook(record)
    assert direction == (1.0, 0.0)
    origin, along, width = interior_exterior.frame(direction, corners)
    assert origin == (4.0, 1.5) and abs(width - 3.0) < 1e-9
    spots = interior_exterior.hedge(origin, direction, along, width, 6.0)
    assert len(spots) >= 3 and all(9.7 < x < 10.3 for x, _ in spots)


def test_the_house_across_the_street_faces_back(bridge):
    bridge.ok("room", rooms=PLAN, openings=[{"name": "w", "at": [4.0, 1.5], "width": 1.0}])
    result = bridge.ok("surroundings", walls="House_walls", hedge=0.0, trees=0, lawn=False, street=15.0, seed=1)
    assert result["facing"] == [1.0, 0.0], result
    across = result["neighbour"]
    walls = bpy.data.objects[across["walls"]]
    xs = [(walls.matrix_world @ v.co).x for v in walls.data.vertices]
    assert 18.0 < min(xs) < 19.2, min(xs)
    assert across["windows"] >= 4 and bpy.data.objects[across["roof"]].dimensions.z > 2.0
    assert "House_walls_land" in bpy.data.objects and "House_walls_ground" in bpy.data.objects
    assert all(polygon.normal.z > 0.99 for polygon in bpy.data.objects["House_walls_ground"].data.polygons), "the ground faces down"


def test_a_house_with_no_outside_window_is_refused(bridge):
    bridge.ok("room", rooms=PLAN, openings=[])
    bridge.refuse("surroundings", "bad_args", walls="House_walls", lawn=False)


run(globals())
